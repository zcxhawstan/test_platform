"""独立 Redis 集成夹具；不使用或清空业务缓存。"""
import shutil
import socket
import subprocess
import time

import pytest
import redis


@pytest.fixture
def isolated_redis(tmp_path):
    executable = shutil.which('redis-server')
    if not executable:
        pytest.skip('本机缺少 redis-server，真实 Redis 集成未执行')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([
        executable, '--bind', '127.0.0.1', '--port', str(port),
        '--save', '', '--appendonly', 'no', '--dir', str(tmp_path),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = redis.Redis(host='127.0.0.1', port=port, db=0)
    try:
        for _ in range(100):
            try:
                client.ping()
                break
            except redis.ConnectionError:
                time.sleep(0.05)
        else:
            pytest.fail('独立 Redis 未能启动')
        yield client, f'redis://127.0.0.1:{port}/0'
    finally:
        client.close()
        process.terminate()
        process.wait(timeout=5)
