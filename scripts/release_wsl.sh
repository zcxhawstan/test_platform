#!/bin/bash
# 测试平台 WSL 裸机发布/回滚脚本（版本目录 + 独立 venv，共享 .env/media，DB/Redis 独立于本脚本）
#
# 用法:
#   release_wsl.sh deploy <ARTIFACT_DIR> <SHA>   # 发布 CI 校验过的发布包
#   release_wsl.sh rollback <SHA>                # 回滚到历史版本（只切代码，不自动动业务库 schema）
#   release_wsl.sh status                        # 当前版本 + 健康
#   release_wsl.sh stop                          # 停本脚本托管的应用层服务（不影响 MySQL/Redis）
#
# 发布包契约（CI 产出，见 DEPLOYMENT.md）:
#   ARTIFACT_DIR/release.json  -> {"sha": "...", "archive": "test_platform-<sha>.tar.gz"}
#   ARTIFACT_DIR/SHA256SUMS    -> 覆盖归档与 release.json 本身
#   归档内容 = 项目根（manage.py、Django/、各 app、requirements.txt、frontend/dist）
#
# 可配置环境变量:
#   TP_APP_DIR    发布根（默认 $BASE_DIR/../test_platform_app），含 releases/ venvs/ shared/ backups/
#   TP_VENV_DIR   venv 根（默认 $TP_APP_DIR/venvs，每版本一个 venv）
#   TP_STATE_DIR  状态目录（默认 $TP_APP_DIR/state）：锁/pid/current/日志
#   TP_PORT       服务端口（默认 8000）
set -uo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BASE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"   # 项目根（脚本在 scripts/ 下）
RELEASE_UTILS="$SCRIPT_DIR/release_utils.py"

TP_APP_DIR="${TP_APP_DIR:-${TP_RELEASE_ROOT:-$(cd "$BASE_DIR/.." && pwd)/test_platform_app}}"
TP_VENV_DIR="${TP_VENV_DIR:-$TP_APP_DIR/venvs}"
TP_STATE_DIR="${TP_STATE_DIR:-$TP_APP_DIR/state}"
TP_PORT="${TP_PORT:-8000}"
RELEASES_DIR="$TP_APP_DIR/releases"
SHARED_DIR="${TP_SHARED_DIR:-$TP_APP_DIR/shared}"
BACKUP_DIR="$TP_APP_DIR/backups"
LOG_DIR="$TP_STATE_DIR/logs"
LOCK_FILE="$TP_STATE_DIR/deploy.lock"
CURRENT_FILE="$TP_STATE_DIR/current"
PID_GUNICORN="$TP_STATE_DIR/gunicorn.pid"
PID_WORKER="$TP_STATE_DIR/celery-worker.pid"
PID_BEAT="$TP_STATE_DIR/celery-beat.pid"

fail() { echo "[FAIL] $*" >&2; exit 1; }
info() { echo "[INFO] $*"; }
ok()   { echo "[OK] $*"; }

usage() {
    sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
}

# SHA 只允许 7-40 位十六进制，杜绝借版本号做路径逃逸
validate_sha() {
    case "${1:-}" in
        ''|*[!0-9a-f]*) fail "SHA 非法（须为 7-40 位小写十六进制）: ${1:-空}" ;;
    esac
    [ "${#1}" -ge 7 ] && [ "${#1}" -le 40 ] || fail "SHA 长度非法: $1"
}

current_sha() { [ -f "$CURRENT_FILE" ] && cat "$CURRENT_FILE" || true; }

release_dir() { echo "$RELEASES_DIR/$1"; }
release_venv() { echo "$TP_VENV_DIR/$1"; }

# 已托管且进程属于指定版本目录，才允许操作其 PID；禁止模糊 pkill
pid_alive_in() { # $1=pidfile $2=expected_cwd
    local pid cwd
    [ -f "$1" ] || return 1
    pid="$(cat "$1" 2>/dev/null)" || return 1
    case "$pid" in ''|*[!0-9]*) return 1 ;; esac
    [ -d "/proc/$pid" ] || return 1
    cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null)" || return 1
    [ "$cwd" = "$2" ] || return 2   # 2=进程在但目录不符（托管失配）
    echo "$pid"
}

stop_service() { # $1=pidfile $2=expected_cwd $3=名称
    local rc pid
    rc="$(pid_alive_in "$1" "$2")" || rc=$?
    case "$rc" in
        1) ok "$3 未在运行"; return 0 ;;
        2) fail "$3 的 PID 归属校验失败（cwd 不在 $2），拒绝停止；请人工核查" ;;
    esac
    pid="$rc"
    kill "$pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
        [ -d "/proc/$pid" ] || break
        sleep 0.5
    done
    if [ -d "/proc/$pid" ] && [ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" = "$2" ]; then
        kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$1"
    ok "$3 已停止"
}

# 首次接管防护：本脚本从未部署过时，若目标端口已被不属于本脚本托管的进程监听，拒绝并给手工迁移指引
takeover_guard() {
    [ -f "$CURRENT_FILE" ] && return 0   # 已托管过，放行
    command -v ss >/dev/null || fail "首次接管需要 ss 命令检查端口占用（iproute2），请先安装"
    local listeners pids pid cwd
    listeners="$(ss -ltnp 2>/dev/null | grep -E "[:.]$TP_PORT[[:space:]]" || true)"
    pids="$(printf '%s\n' "$listeners" | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u)"
    [ -n "$listeners" ] && [ -z "$pids" ] && fail "端口 $TP_PORT 已占用但无法读取 PID，拒绝接管"
    for pid in $pids; do
        [ -d "/proc/$pid" ] || continue
        cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
        case "$cwd" in
            "$RELEASES_DIR"/*) continue ;;      # 本脚本托管的历史实例
        esac
        cat >&2 <<EOF
[FAIL] 端口 $TP_PORT 被未被本脚本托管的进程监听（PID=$pid cwd=$cwd）。
拒绝自动接管。请手工迁移（一次性）：
  1. 备份旧服务数据与 .env/media
  2. 停掉旧实例：在旧服务目录内 kill 其主进程 PID（不要用 pkill 模糊匹配）
  3. 确认端口释放：ss -ltnp | grep $TP_PORT
  4. 重新执行本命令
EOF
        exit 1
    done
}

health_http() {  # 精确 200 才算健康
    curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$TP_PORT/health/ready/" 2>/dev/null
}

worker_ping() {  # celery worker inspect ping
    local sha="$1" out
    out="$(cd "$(release_dir "$sha")" && "$(release_venv "$sha")/bin/celery" -A Django inspect ping -d "celery@$(hostname)" --timeout=10 2>/dev/null)" || return 1
    echo "$out" | grep -q 'pong\|OK'
}

require_venv() { [ -x "$(release_venv "$1")/bin/python" ] || fail "版本 $1 的 venv 不存在: $(release_venv "$1")"; }

# 读取 shared/.env 中的 DB 配置（值不回显、不入日志）
db_backup() { # $1=sha
    local envf="$SHARED_DIR/.env" sha="$1" f
    [ -f "$envf" ] || fail "缺少 shared/.env，拒绝跳过备份"
    local engine name user pw host port
    engine="$(grep -E '^DB_ENGINE=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    [ "$engine" = "django.db.backends.mysql" ] || fail "版本化发布当前要求 MySQL 备份配置，拒绝跳过备份"
    name="$(grep -E '^DB_NAME=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    user="$(grep -E '^DB_USER=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    pw="$(grep -E '^DB_PASSWORD=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    host="$(grep -E '^DB_HOST=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    port="$(grep -E '^DB_PORT=' "$envf" | tail -1 | cut -d= -f2- | tr -d '\"'"'"' \r')"
    host="${host:-127.0.0.1}"; port="${port:-3306}"
    command -v mysqldump >/dev/null || fail "mysqldump 不存在，无法备份"
    mkdir -p "$BACKUP_DIR" || fail "无法创建备份目录"
    f="$BACKUP_DIR/${sha}-$(date +%Y%m%d%H%M%S).sql.gz"
    if MYSQL_PWD="$pw" mysqldump -h"$host" -P"$port" -u"$user" \
        --single-transaction --routines --triggers "$name" 2>"$LOG_DIR/mysqldump.err" \
        | gzip > "$f"; then
        [ -s "$f" ] || fail "备份文件为空，详见 $LOG_DIR/mysqldump.err"
        chmod 600 "$f"
        ok "数据库备份: $f"
    else
        rm -f "$f"
        fail "数据库备份失败，详见 $LOG_DIR/mysqldump.err"
    fi
}

# 存在执行中的自动化任务时拒绝切换，避免杀掉正在跑的 pytest
assert_no_running_execution() { # $1=sha
    local n
    n="$(cd "$(release_dir "$1")" && "$(release_venv "$1")/bin/python" manage.py shell -c \
        "from automation.models import ExecutionHistory; print(ExecutionHistory.objects.filter(status__in=['pending','running']).count())" \
        2>/dev/null | tail -1)" || fail "读取执行状态失败，拒绝切换"
    case "$n" in
        ''|*[!0-9]*) fail "无法确认 ExecutionHistory 运行状态（DB 不可达？），拒绝切换" ;;
        0) ok "无执行中的自动化任务" ;;
        *) fail "存在 $n 条 pending/running 执行，拒绝切换；等待执行完成或通过平台停止并确认进程退出后重试" ;;
    esac
}

link_shared() { # $1=release_dir  把共享 .env / media 以符号链接接入版本目录
    mkdir -p "$SHARED_DIR/media"
    if [ ! -f "$SHARED_DIR/.env" ] && [ -f "$BASE_DIR/.env" ]; then
        cp "$BASE_DIR/.env" "$SHARED_DIR/.env"; chmod 600 "$SHARED_DIR/.env"
        ok "首次发布：已把项目根 .env 复制为共享配置 $SHARED_DIR/.env"
    fi
    [ -f "$SHARED_DIR/.env" ] || fail "缺少共享配置 $SHARED_DIR/.env（参考项目根 .env.example）"
    ln -sfn "$SHARED_DIR/.env"  "$1/.env"
    ln -sfn "$SHARED_DIR/media" "$1/media"
}

start_services() { # $1=sha
    local rd rd_py
    rd="$(release_dir "$1")"; rd_py="$(release_venv "$1")"
    # gunicorn
    ( exec 9>&-; cd "$rd" && nohup "$rd_py/bin/gunicorn" Django.wsgi:application \
        --bind "0.0.0.0:$TP_PORT" --workers 3 --daemon \
        --pid "$PID_GUNICORN" \
        --error-logfile "$LOG_DIR/gunicorn_err.log" \
        --access-logfile "$LOG_DIR/gunicorn_acc.log" ) >/dev/null 2>&1 || return 1
    # celery worker / beat
    ( exec 9>&-; cd "$rd" && nohup "$rd_py/bin/celery" -A Django worker --loglevel=info \
        --pidfile "$PID_WORKER" > "$LOG_DIR/celery_worker.log" 2>&1 & )
    ( exec 9>&-; cd "$rd" && nohup "$rd_py/bin/celery" -A Django beat --loglevel=info \
        --pidfile "$PID_BEAT" > "$LOG_DIR/celery_beat.log" 2>&1 & )
}

switch_to() { # $1=目标 sha（旧服务此时仍在运行或已按需停止）
    local old new_rd
    old="$(current_sha)"
    new_rd="$(release_dir "$1")"
    # 先停旧（精确 PID + cwd 归属校验），再切新
    if [ -n "$old" ]; then
        stop_service "$PID_GUNICORN" "$(release_dir "$old")" "gunicorn(旧)"
        stop_service "$PID_WORKER"   "$(release_dir "$old")" "celery worker(旧)"
        stop_service "$PID_BEAT"     "$(release_dir "$old")" "celery beat(旧)"
    fi
    printf '%s\n' "$1" > "$CURRENT_FILE.tmp" && mv "$CURRENT_FILE.tmp" "$CURRENT_FILE"
    start_services "$1" || return 1
    # 健康门禁：HTTP 精确 200 + worker ping
    for _ in $(seq 1 30); do
        [ "$(health_http)" = "200" ] && break
        sleep 1
    done
    [ "$(health_http)" = "200" ] || { info "新版本就绪检查失败"; return 1; }
    ok "GET /health/ready/ -> 200"
    for _ in $(seq 1 12); do worker_ping "$1" && break; sleep 2; done
    worker_ping "$1" || { info "新版本 worker 检查失败"; return 1; }
    ok "celery worker ping 通过"
    ok "当前版本: $1（旧版 $old 保留于 $RELEASES_DIR，可 rollback）"
}

do_deploy() {
    local artifact="$1" sha="$2" rd
    [ -d "$artifact" ] || fail "发布包目录不存在: $artifact"
    [ "${TP_SCHEMA_COMPATIBLE:-0}" = "1" ] || fail "发布前必须设置 TP_SCHEMA_COMPATIBLE=1 确认迁移与当前运行版本兼容"
    validate_sha "$sha"
    mkdir -p "$TP_STATE_DIR" "$LOG_DIR" "$RELEASES_DIR" "$TP_VENV_DIR"
    exec 9>"$LOCK_FILE"
    flock -n 9 || fail "已有部署/回滚在执行中（$LOCK_FILE）"
    takeover_guard

    # 1) 校验发布包（release.json sha + SHA256SUMS 全量校验，归档路径防逃逸在 extract 阶段）
    local archive
    archive="$(python3 "$RELEASE_UTILS" verify "$artifact" "$sha")" || fail "发布包校验失败（SHA=$sha）"
    ok "发布包校验通过: $artifact/$archive"

    rd="$(release_dir "$sha")"
    [ -e "$rd" ] && fail "版本目录已存在（不覆盖用户文件）: $rd"
    [ -e "$(release_venv "$sha")" ] && fail "版本 venv 已存在: $(release_venv "$sha")"

    # 2) 安全解压（拒绝路径逃逸/链接/设备文件）；失败不影响运行中的服务
    python3 "$RELEASE_UTILS" extract "$artifact/$archive" "$rd" >/dev/null \
        || { fail "解压失败（运行服务未受影响）"; }
    [ -f "$rd/manage.py" ] || fail "归档内容缺少 manage.py，契约不符"
    ok "解压至 $rd"
    link_shared "$rd"

    # 3) 独立 venv + 依赖；任何一步失败都不触碰运行中的服务
    if ! python3.11 -m venv "$(release_venv "$sha")" >>"$LOG_DIR/deploy.log" 2>&1; then
        fail "venv 创建失败，详见 $LOG_DIR/deploy.log（运行服务未受影响）"
    fi
    if ! "$(release_venv "$sha")/bin/pip" install -q -r "$rd/requirements.txt" >>"$LOG_DIR/deploy.log" 2>&1; then
        fail "依赖安装失败，详见 $LOG_DIR/deploy.log（运行服务未受影响）"
    fi
    ok "依赖安装完成"

    # 4) 数据库备份 -> 活动执行检查 -> 单次 migrate（均在切换前）
    db_backup "$sha"
    assert_no_running_execution "$sha"
    if ! ( cd "$rd" && "$(release_venv "$sha")/bin/python" manage.py migrate --noinput ) >>"$LOG_DIR/deploy.log" 2>&1; then
        fail "migrate 失败，详见 $LOG_DIR/deploy.log（运行服务未受影响）"
    fi
    if ! ( cd "$rd" && "$(release_venv "$sha")/bin/python" manage.py collectstatic --noinput ) >>"$LOG_DIR/deploy.log" 2>&1; then
        fail "collectstatic 失败，详见 $LOG_DIR/deploy.log（运行服务未受影响）"
    fi
    ok "migrate + collectstatic 完成"

    local previous
    previous="$(current_sha)"
    if switch_to "$sha"; then
        touch "$rd/.deployed"
    else
        if [ -n "$previous" ] && [ "${TP_SCHEMA_COMPATIBLE:-0}" = "1" ]; then
            info "健康检查失败，按显式 schema 兼容确认切回旧版本"
            switch_to "$previous" || fail "旧版本恢复也失败，需要人工处理"
        else
            info "未确认 schema 兼容，不自动回滚数据库或旧代码"
        fi
        fail "发布健康检查失败，未标记成功"
    fi
}

do_rollback() {
    local sha="$1" old rd
    validate_sha "$sha"
    rd="$(release_dir "$sha")"
    [ -f "$rd/.deployed" ] || fail "版本 $sha 从未由本脚本成功发布过，拒绝回滚"
    require_venv "$sha"
    old="$(current_sha)"
    [ -n "$old" ] || fail "当前无已托管版本，无处回滚"
    [ "$sha" = "$old" ] && fail "目标版本与当前版本相同: $sha"
    exec 9>"$LOCK_FILE"
    flock -n 9 || fail "已有部署/回滚在执行中（$LOCK_FILE）"
    assert_no_running_execution "$old"
    # migrate --check 不能证明旧代码兼容新 schema，必须有发布方显式确认。
    [ "${TP_SCHEMA_COMPATIBLE:-0}" = "1" ] || fail "回滚需要 TP_SCHEMA_COMPATIBLE=1 显式确认 schema 向后兼容"
    if ! ( cd "$rd" && "$(release_venv "$sha")/bin/python" manage.py migrate --check ) >/dev/null 2>&1; then
        fail "目标版本仍有未应用迁移，拒绝回滚；不会自动修改或恢复数据库"
    fi
    switch_to "$sha" || fail "回滚版本健康检查失败"
}

do_stop() {
    local old
    old="$(current_sha)"
    [ -n "$old" ] || fail "当前无本脚本托管的版本（无 $CURRENT_FILE）"
    stop_service "$PID_GUNICORN" "$(release_dir "$old")" "gunicorn"
    stop_service "$PID_WORKER"   "$(release_dir "$old")" "celery worker"
    stop_service "$PID_BEAT"     "$(release_dir "$old")" "celery beat"
    info "MySQL/Redis 保持运行（由系统服务独立管理）"
}

do_status() {
    local old pid code n
    old="$(current_sha)"
    echo "当前版本: ${old:-未托管}"
    if [ -n "$old" ]; then
        pid="$(pid_alive_in "$PID_GUNICORN" "$(release_dir "$old")" 2>/dev/null)"
        case "$pid" in
            ''|1) echo "gunicorn:      未运行" ;;
            2)    echo "gunicorn:      异常（PID 目录归属不符）" ;;
            *)    echo "gunicorn:      运行中 PID=$pid" ;;
        esac
    fi
    code="$(health_http)"
    echo "GET /health/ready/: HTTP ${code:-无响应}"
    if [ -n "$old" ] && require_venv "$old" 2>/dev/null; then
        worker_ping "$old" && echo "celery worker: ping 通过" || echo "celery worker: ping 未通过"
    fi
}

case "${1:-}" in
    deploy)   [ $# -eq 3 ] || usage; do_deploy "$2" "$3" ;;
    rollback) [ $# -eq 2 ] || usage; do_rollback "$2" ;;
    status)   do_status ;;
    stop)     do_stop ;;
    *)        usage ;;
esac
