"""分布式任务锁与停止标志（Redis 原子操作）

设计要点：
- 锁值不是占位符而是随机 token：只有持有 token 的执行者才能释放/续期，
  防止"失败拿锁请求"或超时后新持有者被旧请求误释放/误续期。
- 释放与续期用 Lua 脚本在 Redis 侧原子完成（比较 token 后才 del/expire）。
- Redis 不可用时抛 TaskLockUnavailable：调用方必须拒绝执行，宁可失败也不能放任并发。
- 停止标志也放 Redis：stop 任务与执行任务可能在不同 worker 进程，
  进程内 dict 跨进程不生效。
"""
import logging
import uuid

from django.conf import settings

logger = logging.getLogger(__name__)

LOCK_KEY_PREFIX = 'automation:task_lock:'
STOP_FLAG_PREFIX = 'automation:task_stop:'
DEFAULT_TTL = 7200
STOP_FLAG_TTL = 7200


class TaskLockUnavailable(Exception):
    """锁服务（Redis）不可用，调用方应拒绝执行"""


_RELEASE_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""

_REFRESH_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('expire', KEYS[1], ARGV[2])
end
return 0
"""

_client = None


def set_client(client):
    """测试注入替身用；传 None 恢复默认按配置创建"""
    global _client
    _client = client


class _LocalBackend:
    """进程内内存后端（仅测试替身：CACHES为LocMemCache时自动启用）

    与Redis语义对齐：set(nx, ex)/get/delete/eval(按token比较后del/expire)。
    生产配置走真实Redis，Redis不可用仍抛TaskLockUnavailable，本类不削弱该原则。
    """

    def __init__(self):
        self._data = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self._data:
            return False
        self._data[key] = value
        return True

    def get(self, key):
        return self._data.get(key)

    def delete(self, key):
        return self._data.pop(key, None) is not None

    def eval(self, script, numkeys, key, *args):
        # 两个脚本：释放（比较token后del）/续期（比较token后重置TTL）
        token = args[0]
        if self._data.get(key) != token:
            return 0
        if 'del' in script:
            del self._data[key]
        else:
            pass  # 内存后端无TTL语义，续期即保留
        return 1


def get_client():
    """获取锁客户端：测试（LocMemCache）用内存后端，生产按缓存配置连Redis"""
    global _client
    if _client is None:
        cache_conf = settings.CACHES.get('default', {})
        if getattr(settings, 'TASK_LOCK_TEST_BACKEND', False):
            _client = _LocalBackend()
            return _client
        location = cache_conf.get('LOCATION')
        if not location:
            raise TaskLockUnavailable('缓存配置缺少LOCATION，任务锁服务不可用')
        import redis as redis_lib
        _client = redis_lib.Redis.from_url(
            location, socket_connect_timeout=3, socket_timeout=3)
    return _client


def acquire_task_lock(task_id, ttl_seconds=DEFAULT_TTL):
    """获取任务锁，成功返回所有权token，已被占用返回None

    Redis不可用时抛 TaskLockUnavailable。
    """
    token = uuid.uuid4().hex
    key = LOCK_KEY_PREFIX + str(task_id)
    try:
        added = get_client().set(key, token, nx=True, ex=ttl_seconds)
    except TaskLockUnavailable:
        raise
    except Exception as e:
        raise TaskLockUnavailable(f'获取任务锁失败: {e}') from e
    return token if added else None


def release_task_lock(task_id, token):
    """释放任务锁（仅持有者token匹配时原子删除），返回是否由本次释放"""
    if not token:
        return False
    key = LOCK_KEY_PREFIX + str(task_id)
    try:
        return bool(get_client().eval(_RELEASE_LUA, 1, key, token))
    except Exception as e:
        logger.warning('释放任务锁失败 task=%s: %s', task_id, e)
        return False


def refresh_task_lock(task_id, token, ttl_seconds=DEFAULT_TTL):
    """续期任务锁（仅持有者token匹配时原子重置TTL），返回是否续期成功

    token不匹配（锁已被抢占/已过期）返回False，调用方据此感知失去所有权。
    """
    if not token:
        return False
    key = LOCK_KEY_PREFIX + str(task_id)
    try:
        return bool(get_client().eval(_REFRESH_LUA, 1, key, token, ttl_seconds))
    except Exception as e:
        logger.warning('续期任务锁失败 task=%s: %s', task_id, e)
        return False


def set_stop_flag(task_id, ttl_seconds=STOP_FLAG_TTL):
    """设置停止标志（Redis共享，跨worker可见，TTL防遗留标志卡死后续执行）"""
    try:
        get_client().set(STOP_FLAG_PREFIX + str(task_id), '1', ex=ttl_seconds)
    except Exception as e:
        raise TaskLockUnavailable(f'写入停止标志失败: {e}') from e


def should_stop(task_id):
    """检查是否收到停止请求（任一worker设置均可读）；Redis异常时按未停止处理"""
    try:
        return bool(get_client().get(STOP_FLAG_PREFIX + str(task_id)))
    except Exception as e:
        logger.warning('读取停止标志失败 task=%s: %s', task_id, e)
        return False


def clear_stop_flag(task_id):
    """清除停止标志（由执行流程结束时清理，stop请求方不清理）"""
    try:
        get_client().delete(STOP_FLAG_PREFIX + str(task_id))
    except Exception as e:
        logger.warning('清除停止标志失败 task=%s: %s', task_id, e)
