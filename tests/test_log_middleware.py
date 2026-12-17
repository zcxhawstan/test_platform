"""
Logging middleware tests.

注：LoggingMiddleware默认未在settings.MIDDLEWARE接线，测试通过override_settings挂载。
"""

import pytest
from django.test import override_settings
from unittest.mock import patch
from logs.models import OperationLog, ErrorLog
from logs.middleware import mask_sensitive

MIDDLEWARE_WITH_LOGGING = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'logs.middleware.LoggingMiddleware',
]


@pytest.mark.django_db
class TestSensitiveMasking:

    def test_mask_password_in_request_body(self, authenticated_client):
        """登录类接口带password的请求体不应明文落库"""
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            authenticated_client.post(
                '/api/auth/users/login/',
                {'username': 'u1', 'password': 'SuperSecret123'},
                format='json'
            )
        log = OperationLog.objects.order_by('-id').first()
        assert log is not None
        assert log.request_body.get('password') == '******'
        assert 'SuperSecret123' not in str(log.request_body)

    def test_mask_nested_and_list_keys(self):
        data = {
            'username': 'u1',
            'config': {'api_key': 'abc', 'db': {'password': 'pw'}},
            'items': [{'token': 'tk'}, {'plain': 'ok'}]
        }
        masked = mask_sensitive(data)
        assert masked['config']['api_key'] == '******'
        assert masked['config']['db']['password'] == '******'
        assert masked['items'][0]['token'] == '******'
        assert masked['items'][1]['plain'] == 'ok'
        assert masked['username'] == 'u1'

    def test_mask_is_case_insensitive(self):
        masked = mask_sensitive({'Password': 'x', 'AUTH_TOKEN': 'y'})
        assert masked['Password'] == '******'
        assert masked['AUTH_TOKEN'] == '******'


@pytest.mark.django_db
class TestLogBodyLimits:

    def test_large_request_body_truncated(self, authenticated_client):
        """超过上限的请求体不落原文，改为截断标记"""
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            authenticated_client.post('/api/apitest/environments/', {
                'name': '大请求体环境', 'base_url': 'http://big.example.com',
                'description': 'x' * (200 * 1024)
            }, format='json')
        log = OperationLog.objects.order_by('-id').first()
        assert log is not None
        assert log.request_body.get('truncated') is True
        assert 'x' * 1000 not in str(log.request_body)

    def test_multipart_request_body_skipped(self, authenticated_client):
        """multipart上传不读取body"""
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            authenticated_client.post(
                '/api/apitest/environments/',
                {'name': 'multipart环境', 'base_url': 'http://mp.example.com'},
                format='multipart'
            )
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert log.request_body.get('skipped') is True

    @override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING)
    def test_json_response_body_logged(self, authenticated_client):
        """正常JSON响应仍记录响应体"""
        authenticated_client.get('/api/apitest/environments/')
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert log.response_body != {}


@pytest.mark.django_db
class TestLogUserScope:

    def test_admin_operations_logged(self, admin_client):
        """管理员操作同样记录（原实现排除superuser导致管理员操作无日志）"""
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            response = admin_client.get('/api/apitest/environments/')
        assert response.status_code == 200
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert log.user is not None

    def test_normal_user_operations_logged(self, authenticated_client):
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            response = authenticated_client.get('/api/apitest/environments/')
        assert response.status_code == 200
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert log.user is not None

    def test_token_user_logged_at_response_stage(self, test_user):
        """Token用户在响应阶段被记录（DRF Token认证在视图层完成，中间件响应阶段读取request.user）"""
        from rest_framework.authtoken.models import Token
        from django.test import Client
        token, _ = Token.objects.get_or_create(user=test_user)
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            client = Client()
            response = client.get(
                '/api/apitest/environments/',
                HTTP_AUTHORIZATION=f'Token {token.key}'
            )
        assert response.status_code == 200
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert log.user_id == test_user.id

    def test_masked_password_never_plaintext_in_log(self, authenticated_client):
        """端到端：带token字段的变量不落明文"""
        with override_settings(MIDDLEWARE=MIDDLEWARE_WITH_LOGGING):
            authenticated_client.post('/api/apitest/environments/', {
                'name': '敏感环境', 'base_url': 'http://sec.example.com',
                'variables': {'db_token': 'real-secret-value'}
            }, format='json')
        log = OperationLog.objects.filter(request_url='/api/apitest/environments/').order_by('-id').first()
        assert log is not None
        assert 'real-secret-value' not in str(log.request_body)
