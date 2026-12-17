"""真实独立 Redis 上验证锁原子性，不连接业务缓存。"""
import subprocess
import sys
import pytest
from tests.redis_fixture import isolated_redis
from automation import task_lock


@pytest.fixture(autouse=True)
def lock_client(isolated_redis):
    client, url = isolated_redis
    task_lock.set_client(client)
    yield client, url
    task_lock.set_client(None)


def test_lock_token_ownership(lock_client):
    holder = task_lock.acquire_task_lock(1, 60)
    assert holder
    assert task_lock.acquire_task_lock(1, 60) is None
    assert not task_lock.release_task_lock(1, 'other')
    assert not task_lock.refresh_task_lock(1, 'other', 90)
    assert task_lock.refresh_task_lock(1, holder, 90)
    assert lock_client[0].ttl('automation:task_lock:1') > 60
    assert task_lock.release_task_lock(1, holder)


def test_expired_owner_cannot_release_new_owner(lock_client):
    client, _ = lock_client
    first = task_lock.acquire_task_lock(2, 60)
    client.delete('automation:task_lock:2')
    second = task_lock.acquire_task_lock(2, 60)
    assert not task_lock.release_task_lock(2, first)
    assert task_lock.release_task_lock(2, second)


def test_stop_flag_visible_from_another_process(lock_client):
    _, url = lock_client
    subprocess.run([sys.executable, '-c', 'import redis,sys; redis.Redis.from_url(sys.argv[1]).set("automation:task_stop:3", "1", ex=60)', url], check=True)
    assert task_lock.should_stop(3)
    task_lock.clear_stop_flag(3)
    assert not task_lock.should_stop(3)
