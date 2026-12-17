#!/bin/bash
# 测试平台 WSL 裸机应用层启停脚本（无 systemd 环境）
# 用法: wsl_deploy.sh {start|stop|restart|status}
#
# 职责边界：只管理应用层（gunicorn / celery worker / celery beat）。
# 不负责启动 MySQL/Redis——它们是独立系统服务，由管理员自行维护（WSL 无 systemd 时手工 sudo service mysql start 等）。
# 本脚本不使用 pkill 模糊匹配；停止仅针对 pidfile 中且工作目录归属正确的进程。
#
# 可配置环境变量:
#   TP_APP_DIR    应用目录（默认：项目根，即本脚本所在 scripts/ 的上级）
#   TP_VENV_DIR   venv 目录（默认 $HOME/test_platform_venv）
#   TP_STATE_DIR  状态目录（默认 /tmp/test_platform_pids）：pidfile 与日志
#   TP_PORT       服务端口（默认 8000）
set -uo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BASE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"   # 项目根（此前误指向 scripts/，已修正）

TP_APP_DIR="${TP_APP_DIR:-$BASE_DIR}"
TP_VENV_DIR="${TP_VENV_DIR:-$HOME/test_platform_venv}"
TP_STATE_DIR="${TP_STATE_DIR:-/tmp/test_platform_pids}"
TP_PORT="${TP_PORT:-8000}"
VENV_BIN="$TP_VENV_DIR/bin"
PID_DIR="$TP_STATE_DIR"
LOG_DIR="$TP_STATE_DIR"

mkdir -p "$PID_DIR"

fail() { echo "[FAIL] $*" >&2; exit 1; }

# pidfile 中进程存活且 cwd 归属正确才视为托管中；否则返回对应错误码
pid_alive_in() { # $1=pidfile $2=expected_cwd
    local pid cwd
    [ -f "$1" ] || return 1
    pid="$(cat "$1" 2>/dev/null)" || return 1
    case "$pid" in ''|*[!0-9]*) return 1 ;; esac
    [ -d "/proc/$pid" ] || return 1
    cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null)" || return 1
    [ "$cwd" = "$2" ] || return 2
    echo "$pid"
}

gunicorn_running() { pid_alive_in "$PID_DIR/gunicorn.pid" "$TP_APP_DIR" >/dev/null 2>&1; }

# 首次接管防护：从未由 pidfile 托管过时，若目标端口已被外来进程监听，拒绝并给手工迁移指引
takeover_guard() {
    [ -f "$PID_DIR/gunicorn.pid" ] && return 0
    command -v ss >/dev/null || fail "首次接管需要 ss 命令检查端口占用（iproute2），请先安装"
    local listeners pids pid cwd
    listeners="$(ss -ltnp 2>/dev/null | grep -E "[:.]$TP_PORT[[:space:]]" || true)"
    pids="$(printf '%s\n' "$listeners" | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u)"
    [ -n "$listeners" ] && [ -z "$pids" ] && fail "端口 $TP_PORT 已占用但无法读取 PID，拒绝接管"
    for pid in $pids; do
        [ -d "/proc/$pid" ] || continue
        cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null || true)"
        [ "$cwd" = "$TP_APP_DIR" ] && continue
        cat >&2 <<EOF
[FAIL] 端口 $TP_PORT 被未被本脚本托管的进程监听（PID=$pid cwd=$cwd）。
拒绝自动接管。请手工迁移：
  1. 在旧服务目录内 kill 其主进程 PID（不要 pkill 模糊匹配）
  2. 确认端口释放：ss -ltnp | grep $TP_PORT
  3. 重新执行本命令
EOF
        exit 1
    done
}

health_http() { curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$TP_PORT/health/ready/" 2>/dev/null; }

stop_service() { # $1=pidfile $2=名称
    local rc pid
    rc="$(pid_alive_in "$1" "$TP_APP_DIR")" || rc=$?
    case "$rc" in
        1) echo "[--] $2 未在运行"; return 0 ;;
        2) fail "$2 的 PID 归属校验失败（cwd 不在 $TP_APP_DIR），拒绝停止；请人工核查" ;;
    esac
    pid="$rc"
    kill "$pid" 2>/dev/null || true
    for _ in $(seq 1 20); do [ -d "/proc/$pid" ] || break; sleep 0.5; done
    if [ -d "/proc/$pid" ] && [ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" = "$TP_APP_DIR" ]; then
        kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$1"
    echo "[OK] $2 已停止"
}

do_start() {
    [ -x "$VENV_BIN/gunicorn" ] || fail "venv 不存在或缺少 gunicorn: $VENV_BIN（先按 DEPLOYMENT.md 初始化）"
    takeover_guard
    echo "[--] MySQL/Redis 由系统服务独立管理，本脚本不负责启动"

    if gunicorn_running; then
        echo "[OK] gunicorn 已在运行"
    else
        echo "[..] 启动 gunicorn :$TP_PORT ..."
        ( cd "$TP_APP_DIR" && nohup "$VENV_BIN/gunicorn" Django.wsgi:application \
            --bind "0.0.0.0:$TP_PORT" --workers 3 --daemon \
            --pid "$PID_DIR/gunicorn.pid" \
            --error-logfile "$LOG_DIR/gunicorn_err.log" \
            --access-logfile "$LOG_DIR/gunicorn_acc.log" ) >/dev/null 2>&1 || fail "gunicorn 启动失败"
        for _ in $(seq 1 30); do [ "$(health_http)" = "200" ] && break; sleep 1; done
        [ "$(health_http)" = "200" ] || fail "gunicorn /health/ready/ 未返回 200，请查 $LOG_DIR/gunicorn_err.log"
        gunicorn_running || fail "gunicorn PID 不存在或归属不正确"
        echo "[OK] gunicorn 已启动（/health/ready/ -> 200）"
    fi

    if pid_alive_in "$PID_DIR/celery-worker.pid" "$TP_APP_DIR" >/dev/null 2>&1; then
        echo "[OK] celery worker 已在运行"
    else
        echo "[..] 启动 celery worker ..."
        ( cd "$TP_APP_DIR" && nohup "$VENV_BIN/celery" -A Django worker --loglevel=info \
            --pidfile "$PID_DIR/celery-worker.pid" > "$LOG_DIR/celery_worker.log" 2>&1 & )
        sleep 5
        pid_alive_in "$PID_DIR/celery-worker.pid" "$TP_APP_DIR" >/dev/null 2>&1 \
            && echo "[OK] celery worker 已启动" \
            || { echo "[FAIL] celery worker 启动失败，请查 $LOG_DIR/celery_worker.log"; return 1; }
    fi

    if pid_alive_in "$PID_DIR/celery-beat.pid" "$TP_APP_DIR" >/dev/null 2>&1; then
        echo "[OK] celery beat 已在运行"
    else
        echo "[..] 启动 celery beat ..."
        ( cd "$TP_APP_DIR" && nohup "$VENV_BIN/celery" -A Django beat --loglevel=info \
            --pidfile "$PID_DIR/celery-beat.pid" > "$LOG_DIR/celery_beat.log" 2>&1 & )
        sleep 3
        pid_alive_in "$PID_DIR/celery-beat.pid" "$TP_APP_DIR" >/dev/null 2>&1 \
            && echo "[OK] celery beat 已启动" \
            || { echo "[FAIL] celery beat 启动失败，请查 $LOG_DIR/celery_beat.log"; return 1; }
    fi
    echo ""
    echo "启动完成。访问: http://localhost:$TP_PORT"
}

do_stop() {
    stop_service "$PID_DIR/gunicorn.pid"      "gunicorn"
    stop_service "$PID_DIR/celery-worker.pid" "celery worker"
    stop_service "$PID_DIR/celery-beat.pid"   "celery beat"
    echo "已停止应用层服务（MySQL/Redis 保持运行）"
}

do_status() {
    local rc code
    echo "应用目录: $TP_APP_DIR（venv: $TP_VENV_DIR）"
    rc="$(pid_alive_in "$PID_DIR/gunicorn.pid" "$TP_APP_DIR")" || rc=$?
    case "$rc" in
        1) echo "gunicorn:      未运行" ;;
        2) echo "gunicorn:      异常（PID 目录归属不符）" ;;
        *) echo "gunicorn:      运行中 PID=$rc" ;;
    esac
    pid_alive_in "$PID_DIR/celery-worker.pid" "$TP_APP_DIR" >/dev/null 2>&1 \
        && echo "celery worker: 运行中" || echo "celery worker: 未运行"
    pid_alive_in "$PID_DIR/celery-beat.pid" "$TP_APP_DIR" >/dev/null 2>&1 \
        && echo "celery beat:   运行中" || echo "celery beat:   未运行"
    code="$(health_http)"
    echo "GET /health/ready/: HTTP ${code:-无响应}"
}

case "${1:-}" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart) do_stop; sleep 2; do_start ;;
    status)  do_status ;;
    *)
        echo "用法: $0 {start|stop|restart|status}"
        exit 1
        ;;
esac
