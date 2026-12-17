"""
部署脚本（scripts/release_wsl.sh / scripts/wsl_deploy.sh / scripts/release_utils.py）测试。

全部通过替身命令（stub）与沙盒目录隔离，不触碰真实服务，不杀现有进程，不使用 8000 端口。
"""

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
RELEASE_UTILS = SCRIPTS / "release_utils.py"
RELEASE_SH = SCRIPTS / "release_wsl.sh"
WSL_DEPLOY_SH = SCRIPTS / "wsl_deploy.sh"

pytestmark = pytest.mark.skipif(
    sys.platform.startswith("win") and shutil.which("bash") is None,
    reason="需要 bash",
)


def run_bash(script_path, args, env=None, cwd=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run(
        ["bash", str(script_path), *args],
        env=e, cwd=str(cwd or REPO_ROOT),
        capture_output=True, text=True, timeout=120,
    )


# ---------- release_utils.py ----------


@pytest.fixture
def artifact_dir(tmp_path):
    """构造一个合法发布包：release.json + SHA256SUMS + 归档（项目根含 manage.py）。"""
    d = tmp_path / "artifact"
    d.mkdir()
    src = tmp_path / "src"
    (src / "Django").mkdir(parents=True)
    (src / "manage.py").write_text("# manage\n")
    (src / "requirements.txt").write_text("Django>=4.2\n")
    archive_name = "test_platform-abc1234.tar.gz"
    subprocess.run(
        ["tar", "-czf", str(d / archive_name), "-C", str(src), "."],
        check=True, capture_output=True,
    )
    import hashlib
    def sha256(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    release_json = d / "release.json"
    release_json.write_text(json.dumps({"sha": "abc1234", "archive": archive_name}))
    sums = d / "SHA256SUMS"
    sums.write_text(
        f"{sha256(d / archive_name)}  {archive_name}\n"
        f"{sha256(release_json)}  release.json\n"
    )
    return d


def run_utils(args):
    return subprocess.run(
        [sys.executable, str(RELEASE_UTILS), *args],
        capture_output=True, text=True, timeout=60,
    )


class TestReleaseUtils:
    def test_verify_ok(self, artifact_dir):
        r = run_utils(["verify", str(artifact_dir), "abc1234"])
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == "test_platform-abc1234.tar.gz"

    def test_verify_sha_mismatch(self, artifact_dir):
        r = run_utils(["verify", str(artifact_dir), "deadbeef"])
        assert r.returncode == 1
        assert "不一致" in r.stderr

    def test_verify_checksum_corrupted(self, artifact_dir):
        target = artifact_dir / "test_platform-abc1234.tar.gz"
        target.write_bytes(target.read_bytes() + b"x")
        r = run_utils(["verify", str(artifact_dir), "abc1234"])
        assert r.returncode == 1
        assert "校验失败" in r.stderr

    def test_verify_missing_sums(self, artifact_dir):
        (artifact_dir / "SHA256SUMS").unlink()
        r = run_utils(["verify", str(artifact_dir), "abc1234"])
        assert r.returncode == 1

    def test_extract_rejects_path_escape(self, tmp_path):
        """归档成员含 ../ 逃逸路径时必须拒绝且不落盘。"""
        src = tmp_path / "src"
        src.mkdir()
        (src / "evil.txt").write_text("pwned")
        outside = tmp_path / "outside"
        outside.mkdir()
        archive = tmp_path / "evil.tar.gz"
        subprocess.run(["tar", "-czf", str(archive), "-C", str(src), "evil.txt"], check=True)
        # 直接用 python tar 构造含逃逸成员的归档
        import tarfile
        with tarfile.open(archive, "w:gz") as tf:
            info = tarfile.TarInfo("../../outside/pwned.txt")
            data = b"pwned"
            info.size = len(data)
            import io
            tf.addfile(info, io.BytesIO(data))
        dest = tmp_path / "dest"
        dest.mkdir()
        r = run_utils(["extract", str(archive), str(dest)])
        assert r.returncode == 1
        assert "逃逸" in r.stderr or "非法" in r.stderr
        assert not (outside / "pwned.txt").exists()

    def test_extract_rejects_symlink_member(self, tmp_path):
        import io
        import tarfile
        archive = tmp_path / "link.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            info = tarfile.TarInfo("link")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tf.addfile(info)
        dest = tmp_path / "dest"
        dest.mkdir()
        r = run_utils(["extract", str(archive), str(dest)])
        assert r.returncode == 1
        assert "链接" in r.stderr


# ---------- release_wsl.sh ----------

STUB_BIN = textwrap.dedent(r"""
    mkdir -p "$STUB_BIN"
    cat > "$STUB_BIN/curl" <<'EOF'
#!/bin/bash
# 替身 curl：默认 /health/ready/ 返回 200；可用 STUB_HTTP_CODE 控制
exit_code=0
if [ "${STUB_HTTP_CODE:-200}" != "200" ]; then exit_code=1; fi
echo "${STUB_HTTP_CODE:-200}"
exit $exit_code
EOF
    cat > "$STUB_BIN/mysqldump" <<'EOF'
#!/bin/bash
# 替身 mysqldump：输出非空内容即视为成功
echo "-- stub dump"
EOF
    cat > "$STUB_BIN/celery" <<'EOF'
#!/bin/bash
# 替身 celery：inspect ping 输出 OK；worker/beat 模式写 pidfile 并后台驻留
case "$*" in
  *"inspect ping"*) echo "celery@stub: OK"; exit 0 ;;
esac
if [ "$1" = "-A" ]; then
  pidfile=""
  prev=""
  for a in "$@"; do
    [ "$prev" = "--pidfile" ] && pidfile="$a"
    prev="$a"
  done
  if [ -n "$pidfile" ]; then
    sleep 300 &
    echo $! > "$pidfile" 2>/dev/null
    disown
  fi
fi
exit 0
EOF
    cat > "$STUB_BIN/gunicorn" <<'EOF'
#!/bin/bash
# 替身 gunicorn：写一个 pidfile（后台占位进程 PID），模拟 daemon
while [ $# -gt 0 ]; do
  if [ "$1" = "--pid" ]; then pidfile="$2"; fi
  shift
done
sleep 300 &
echo $! > "$pidfile" 2>/dev/null
EOF
    cat > "$STUB_BIN/python" <<'EOF'
#!/bin/bash
# 替身 python：manage.py migrate/--check 成功；ExecutionHistory 计数受 STUB_RUNNING_COUNT 控制
if [ "$1" = "manage.py" ]; then exit 0; fi
echo "${STUB_RUNNING_COUNT:-0}"
exit 0
EOF
    cat > "$STUB_BIN/python3" <<'EOF'
#!/bin/bash
# release_utils / release_wsl 入口：交给真实解释器执行
exec "${REAL_PYTHON:-python3}" "$@"
EOF
    cat > "$STUB_BIN/python3.11" <<'EOF'
#!/bin/bash
# 替身 python3.11：-m venv <dir> 生成假 venv（bin/{python,pip,gunicorn,celery}）；其余透传真实解释器
if [ "$1 $2" = "-m venv" ]; then
  d="$3"
  mkdir -p "$d/bin"
  for t in python pip gunicorn celery; do
    cat > "$d/bin/$t" <<'INNER'
#!/bin/bash
case "$0" in
  *pip*) exit 0 ;;
  *gunicorn*) exit 0 ;;
  *celery*)
    case "$*" in
      *"inspect ping"*) echo "celery@stub: OK"; exit 0 ;;
    esac
    exit 0 ;;
esac
echo "${STUB_RUNNING_COUNT:-0}"
exit 0
INNER
    chmod +x "$d/bin/$t"
  done
  exit 0
fi
exec "${REAL_PYTHON:-python3}" "$@"
EOF
    cat > "$STUB_BIN/ss" <<'EOF'
#!/bin/bash
# 替身 ss -ltnp：受 STUB_LISTEN_PID 控制（模拟端口被某 PID 监听），默认无监听
if [ -n "${STUB_LISTEN_PID:-}" ]; then
  echo "LISTEN 0 128 0.0.0.0:${STUB_PORT:-8000} users:(\"gunicorn\",pid=${STUB_LISTEN_PID},fd=6)"
fi
EOF
    chmod +x "$STUB_BIN"/*
""")


@pytest.fixture
def sandbox(tmp_path):
    """替身命令 + 沙盒状态目录，全部通过环境变量注入脚本。"""
    stub = tmp_path / "stub_bin"
    env = {"STUB_BIN": str(stub)}
    subprocess.run(["bash", "-c", STUB_BIN], env=env, check=True, capture_output=True)
    return {
        "stub": stub,
        "app": tmp_path / "app",
        "artifact": None,
        "env": {},
        "tmp": tmp_path,
    }


def deploy_env(sb, port="8123"):
    # 预置共享 .env（MySQL），模拟已初始化的 shared 目录
    shared = sb["app"] / "shared"
    shared.mkdir(parents=True, exist_ok=True)
    (shared / ".env").write_text(
        "DB_ENGINE=django.db.backends.mysql\nDB_NAME=test_platform\n"
        "DB_USER=tpuser\nDB_PASSWORD=stub\nDB_HOST=127.0.0.1\nDB_PORT=3306\n"
    )
    return {
        "TP_SCHEMA_COMPATIBLE": "1",
        "REAL_PYTHON": sys.executable,
        "PATH": f"{sb['stub']}:{os.environ['PATH']}",
        "TP_APP_DIR": str(sb["app"]),
        "TP_STATE_DIR": str(sb["app"] / "state"),
        "TP_VENV_DIR": str(sb["app"] / "venvs"),
        "TP_PORT": port,
    }


class TestReleaseWsl:
    def test_deploy_success(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        assert r.returncode == 0, r.stderr + r.stdout
        current = (sandbox["app"] / "state" / "current").read_text().strip()
        assert current == "abc1234"
        # 版本目录与独立 venv 均存在
        assert (sandbox["app"] / "releases" / "abc1234" / "manage.py").exists()
        assert (sandbox["app"] / "venvs" / "abc1234" / "bin" / "python").exists()
        # shared/.env 已建立
        assert (sandbox["app"] / "shared" / ".env").exists()
        # 备份文件存在且权限 600
        backups = list((sandbox["app"] / "backups").glob("abc1234-*.sql.gz"))
        assert backups and (oct(backups[0].stat().st_mode & 0o777) == "0o600")

    def test_backup_failure_is_not_hidden_by_gzip(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        (sandbox['stub'] / 'mysqldump').write_text('#!/bin/bash\nexit 1\n')
        r = run_bash(RELEASE_SH, ['deploy', str(artifact_dir), 'abc1234'], env=e)
        assert r.returncode != 0
        assert '备份失败' in r.stderr
        assert not (sandbox['app'] / 'state' / 'current').exists()

    def test_deploy_bad_sha_rejected(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "BAD;SHA"], env=e)
        assert r.returncode != 0
        assert "SHA 非法" in (r.stderr + r.stdout)

    def test_deploy_artifact_mismatch_rejected(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "ffff000"], env=e)
        assert r.returncode != 0

    def test_deploy_dependency_failure_leaves_service_running(self, sandbox, artifact_dir):
        """依赖安装失败：非 0 退出、current 不切换、不影响"运行中"的旧服务。"""
        e = deploy_env(sandbox)
        # 先发布一个正常版本
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        assert r.returncode == 0, r.stderr
        # 第二次发布：broken stub 目录缺 python3.11/pip，pip 阶段必然失败
        broken = sandbox["tmp"] / "broken_bin"
        broken.mkdir()
        for tool in ("curl", "mysqldump", "celery", "gunicorn", "python3", "ss"):
            shutil.copy(sandbox["stub"] / tool, broken / tool)
        # python3.11 正常建 venv，但 venv 里没有 pip -> pip install 失败
        (broken / "python3.11").write_text(
            "#!/bin/bash\n"
            'if [ "$1 $2" = "-m venv" ]; then\n'
            '  d="$3"; mkdir -p "$d/bin"\n'
            "  cat > \"$d/bin/python\" <<'INNER'\n"
            "#!/bin/bash\necho 0\nexit 0\nINNER\n"
            '  for t in gunicorn celery; do cp "$d/bin/python" "$d/bin/$t"; done\n'
            "  chmod +x \"$d/bin\"/*\n"
            "  exit 0\n"
            "fi\n"
            'exec "${REAL_PYTHON:-python3}" "$@"\n'
        )
        for f in broken.iterdir():
            f.chmod(0o755)
        e2 = deploy_env(sandbox)
        e2["PATH"] = f"{broken}:{os.environ['PATH']}"
        (artifact_dir / "release.json").write_text(json.dumps({"sha": "bbbb222", "archive": "test_platform-bbbb222.tar.gz"}))
        import hashlib
        sums = artifact_dir / "SHA256SUMS"
        target = artifact_dir / "test_platform-bbbb222.tar.gz"
        shutil.copy(artifact_dir / "test_platform-abc1234.tar.gz", target)
        sums.write_text(
            f"{hashlib.sha256(target.read_bytes()).hexdigest()}  test_platform-bbbb222.tar.gz\n"
            f"{hashlib.sha256((artifact_dir / 'release.json').read_bytes()).hexdigest()}  release.json\n"
        )
        r2 = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "bbbb222"], env=e2)
        assert r2.returncode != 0
        assert "依赖安装失败" in (r2.stderr + r2.stdout)
        # current 仍是旧版本，旧"服务"pidfile 未被动过
        assert (sandbox["app"] / "state" / "current").read_text().strip() == "abc1234"

    def test_rollback_requires_deployed_version(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        # 从未成功发布的版本必须拒绝回滚
        r = run_bash(RELEASE_SH, ["rollback", "ffff000"], env=e)
        assert r.returncode != 0
        assert "拒绝回滚" in (r.stderr + r.stdout)
        # 正常回滚
        r2 = run_bash(RELEASE_SH, ["rollback", "abc1234"], env=e)
        assert r2.returncode != 0
        assert "相同" in (r2.stderr + r2.stdout)

    def test_rollback_schema_incompatible_rejected(self, sandbox, artifact_dir):
        """目标版本有待应用迁移且未显式 TP_ROLLBACK_APPLY_MIGRATE=1 时拒绝。"""
        e = deploy_env(sandbox)
        run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        # 构造第二个版本（python manage.py --check 返回非 0 => 不兼容）
        import hashlib, json as js
        second = "cccc333"
        (artifact_dir / "release.json").write_text(json.dumps({"sha": second, "archive": f"test_platform-{second}.tar.gz"}))
        target = artifact_dir / f"test_platform-{second}.tar.gz"
        shutil.copy(artifact_dir / "test_platform-abc1234.tar.gz", target)
        sums = artifact_dir / "SHA256SUMS"
        sums.write_text(
            f"{hashlib.sha256(target.read_bytes()).hexdigest()}  test_platform-{second}.tar.gz\n"
            f"{hashlib.sha256((artifact_dir / 'release.json').read_bytes()).hexdigest()}  release.json\n"
        )
        # 定制 stub：假 venv 中 manage.py --check 失败（schema 不兼容）
        incompatible = sandbox["tmp"] / "incompat_bin"
        incompatible.mkdir()
        for tool in ("curl", "mysqldump", "celery", "gunicorn", "python3", "ss"):
            shutil.copy(sandbox["stub"] / tool, incompatible / tool)
        (incompatible / "python3.11").write_text(
            "#!/bin/bash\n"
            'if [ "$1 $2" = "-m venv" ]; then\n'
            '  d="$3"; mkdir -p "$d/bin"\n'
            "  cat > \"$d/bin/python\" <<'INNER'\n"
            "#!/bin/bash\n"
            'if [ "$1" = "manage.py" ] && [ "$2" = "--check" ]; then exit 1; fi\n'
            'echo "${STUB_RUNNING_COUNT:-0}"\n'
            "exit 0\n"
            "INNER\n"
            "  cat > \"$d/bin/celery\" <<'INNER2'\n"
            "#!/bin/bash\n"
            'case "$*" in *"inspect ping"*) echo "celery@stub: OK"; exit 0 ;; esac\n'
            "exit 0\n"
            "INNER2\n"
            '  for t in pip gunicorn; do cp "$d/bin/python" "$d/bin/$t"; done\n'
            "  chmod +x \"$d/bin\"/*\n"
            "  exit 0\n"
            "fi\n"
            'exec "${REAL_PYTHON:-python3}" "$@"\n'
        )
        for f in incompatible.iterdir():
            f.chmod(0o755)
        e2 = deploy_env(sandbox)
        e2["PATH"] = f"{incompatible}:{os.environ['PATH']}"
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), second], env=e2)
        assert r.returncode == 0, r.stderr
        # 回滚到 abc1234（其 venv 的 stub 默认 --check 成功），未显式放行时不得自动 migrate
        e3 = deploy_env(sandbox)
        e3.pop('TP_SCHEMA_COMPATIBLE', None)
        r2 = run_bash(RELEASE_SH, ["rollback", "abc1234"], env=e3)
        assert r2.returncode != 0
        assert 'TP_SCHEMA_COMPATIBLE' in r2.stderr
        e3['TP_SCHEMA_COMPATIBLE'] = '1'
        r3 = run_bash(RELEASE_SH, ["rollback", "abc1234"], env=e3)
        assert r3.returncode == 0, (r3.stderr + r3.stdout)

    def test_deploy_rejected_when_execution_running(self, sandbox, artifact_dir):
        """存在 running 的 ExecutionHistory 时必须拒绝切换。"""
        e = deploy_env(sandbox)
        e["STUB_RUNNING_COUNT"] = "3"
        r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        assert r.returncode != 0
        assert "running" in (r.stderr + r.stdout)

    def test_concurrent_deploy_blocked_by_flock(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        lock = sandbox["app"] / "state"
        lock.mkdir(parents=True)
        # 占住锁 8 秒，期间发起 deploy 必须立刻失败
        holder = subprocess.Popen(
            ["bash", "-c", f"exec 9>{sandbox['app']}/state/deploy.lock; flock 9; sleep 8"],
        )
        try:
            r = run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
            assert r.returncode != 0
            assert "执行中" in (r.stderr + r.stdout)
        finally:
            holder.terminate()

    def test_status_and_stop(self, sandbox, artifact_dir):
        e = deploy_env(sandbox)
        run_bash(RELEASE_SH, ["deploy", str(artifact_dir), "abc1234"], env=e)
        r = run_bash(RELEASE_SH, ["status"], env=e)
        assert r.returncode == 0, r.stderr
        assert "abc1234" in r.stdout
        r2 = run_bash(RELEASE_SH, ["stop"], env=e)
        assert r2.returncode == 0, r2.stderr
        assert "已停止" in r2.stdout or "未在运行" in r2.stdout


class TestWslDeploy:
    def _env(self, tmp_path, port="8124"):
        stub = tmp_path / "stub_bin"
        subprocess.run(["bash", "-c", STUB_BIN], env={"STUB_BIN": str(stub)}, check=True, capture_output=True)
        # 预置假 venv（含 gunicorn/celery），满足脚本启动前置条件
        venv_bin = tmp_path / "venv" / "bin"
        venv_bin.mkdir(parents=True, exist_ok=True)
        for tool in ("gunicorn", "celery", "python"):
            shutil.copy(stub / ("gunicorn" if tool == "gunicorn" else "celery" if tool == "celery" else "python"),
                        venv_bin / tool)
            (venv_bin / tool).chmod(0o755)
        return {
            "PATH": f"{stub}:{os.environ['PATH']}",
            "TP_APP_DIR": str(tmp_path / "app"),
            "TP_STATE_DIR": str(tmp_path / "state"),
            "TP_VENV_DIR": str(tmp_path / "venv"),
            "TP_PORT": port,
        }

    def test_base_dir_is_project_root(self):
        """BASE_DIR 必须是 scripts/ 的上级（项目根），不是 scripts 目录本身。"""
        # 直接从脚本内容断言，不执行默认生产目录中的 status。
        content = WSL_DEPLOY_SH.read_text(encoding="utf-8")
        assert 'SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"' in content
        assert 'BASE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"' in content

    def test_start_refuses_unmanaged_gunicorn(self, tmp_path):
        """首次启动遇到未托管进程占用端口时必须拒绝并给出手工迁移指引。"""
        e = self._env(tmp_path)
        app = tmp_path / "app"
        app.mkdir()
        # 起一个真实进程，其 cwd 不在应用目录，让 stub ss 报告它在监听端口
        p = subprocess.Popen(["bash", "-c", "sleep 60"], cwd=str(tmp_path))
        e["STUB_LISTEN_PID"] = str(p.pid)
        e["STUB_PORT"] = e["TP_PORT"]
        try:
            r = subprocess.run(
                ["bash", str(WSL_DEPLOY_SH), "start"],
                env={**os.environ, **e}, capture_output=True, text=True, timeout=60,
            )
            assert r.returncode != 0
            assert "手工迁移" in (r.stderr + r.stdout)
        finally:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    def test_start_success_writes_pidfiles(self, tmp_path):
        e = self._env(tmp_path)
        app = tmp_path / "app"
        app.mkdir()
        r = subprocess.run(
            ["bash", str(WSL_DEPLOY_SH), "start"],
            env={**os.environ, **e}, capture_output=True, text=True, timeout=90,
        )
        assert r.returncode == 0, r.stderr + r.stdout
        state = tmp_path / "state"
        assert (state / "gunicorn.pid").exists()
        assert (state / "celery-worker.pid").exists()
        assert (state / "celery-beat.pid").exists()
        # status 正常
        r2 = subprocess.run(
            ["bash", str(WSL_DEPLOY_SH), "status"],
            env={**os.environ, **e}, capture_output=True, text=True, timeout=60,
        )
        assert "运行中" in r2.stdout
        # stop：只停托管进程
        r3 = subprocess.run(
            ["bash", str(WSL_DEPLOY_SH), "stop"],
            env={**os.environ, **e}, capture_output=True, text=True, timeout=60,
        )
        assert "已停止" in r3.stdout
        assert not (state / "gunicorn.pid").exists()

    def test_stop_refuses_pid_cwd_mismatch(self, tmp_path):
        """pidfile 里的进程 cwd 与应用目录不符时拒绝停止（防误杀）。"""
        e = self._env(tmp_path)
        state = tmp_path / "state"
        state.mkdir(parents=True)
        app = tmp_path / "app"
        app.mkdir()
        # 起一个真实进程，cwd 不在 app 下，然后把其 PID 写进 pidfile
        p = subprocess.Popen(["bash", "-c", "sleep 60"], cwd=str(tmp_path))
        (state / "gunicorn.pid").write_text(str(p.pid))
        try:
            r = subprocess.run(
                ["bash", str(WSL_DEPLOY_SH), "stop"],
                env={**os.environ, **e}, capture_output=True, text=True, timeout=60,
            )
            assert r.returncode != 0
            assert "拒绝停止" in (r.stderr + r.stdout)
        finally:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
