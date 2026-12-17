import subprocess
import sys
from automation import task_lock
from automation.tasks import _start_lock_watchdog, _stop_lock_watchdog
from tests.redis_fixture import isolated_redis


def test_running_process_stops_after_shared_stop_request(isolated_redis):
    client, _ = isolated_redis
    task_lock.set_client(client)
    token = task_lock.acquire_task_lock(9, 30)
    process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
    watchdog = _start_lock_watchdog(9, 99, token, 30, process)
    try:
        task_lock.set_stop_flag(9)
        process.wait(timeout=8)
        import psutil
        assert not psutil.pid_exists(process.pid)
        assert client.get('automation:task_lock:9') is not None
    finally:
        _stop_lock_watchdog(watchdog)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        task_lock.release_task_lock(9, token)
        task_lock.set_client(None)
