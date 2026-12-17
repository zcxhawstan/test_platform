"""隔离测试配置：不加载业务 .env，不连接业务数据库或 Redis。"""
import os
from unittest.mock import patch

with patch('dotenv.load_dotenv'), patch.dict(os.environ, {'DEBUG': 'True'}):
    from .settings import *  # noqa: F403

SECRET_KEY = 'isolated-test-key-not-for-deployment'
DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.environ.get('CI_DB_PATH', ':memory:'),
    }
}
if os.environ.get('CI_MYSQL') == '1':
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': 'platform_ci',
        'USER': os.environ.get('CI_DB_USER', 'root'),
        'PASSWORD': os.environ.get('CI_DB_PASSWORD', ''),
        'HOST': '127.0.0.1',
        'PORT': os.environ.get('CI_DB_PORT', '3306'),
        'OPTIONS': {'charset': 'utf8mb4'},
        'TEST': {'NAME': 'test_platform_ci'},
    }
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
TASK_LOCK_TEST_BACKEND = True
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
MEDIA_ROOT = os.environ.get('CI_MEDIA_ROOT', '/tmp/test-platform-ci-media')
