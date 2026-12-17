"""
Logging middleware.
"""

import json
import time
import traceback
from django.utils.deprecation import MiddlewareMixin
from django.contrib.auth import get_user_model
from .models import OperationLog, ErrorLog
from .services import LogService

User = get_user_model()

# 请求/响应记录大小上限（字节）：超过则截断，防止大文件/大响应撑爆日志表
MAX_BODY_BYTES = 64 * 1024
MAX_PARAMS_BYTES = 8 * 1024

# 敏感键名（大小写不敏感，子串匹配）：命中即脱敏，避免密码/令牌/密钥明文落库
SENSITIVE_KEY_PARTS = (
    'password', 'passwd', 'token', 'secret', 'api_key', 'apikey',
    'authorization', 'credential', 'private_key', 'access_key', 'cookie',
)
MASKED_VALUE = '******'


def mask_sensitive(value):
    """递归脱敏：dict逐键判断、list逐项下钻、其余原样返回"""
    if isinstance(value, dict):
        masked = {}
        for key, val in value.items():
            key_lower = str(key).lower()
            if any(part in key_lower for part in SENSITIVE_KEY_PARTS):
                masked[key] = MASKED_VALUE
            else:
                masked[key] = mask_sensitive(val)
        return masked
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value


def _json_size(data):
    return len(json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'))


class LoggingMiddleware(MiddlewareMixin):

    def process_request(self, request):
        request.start_time = time.time()
        return None

    def process_response(self, request, response):
        if hasattr(request, 'start_time'):
            execution_time = (time.time() - request.start_time) * 1000

            if request.path.startswith('/api/') and request.method in ['GET', 'POST', 'PUT', 'DELETE', 'PATCH']:
                try:
                    user = request.user if request.user.is_authenticated else None

                    # Token认证（DRF默认）在响应阶段才填充request.user，
                    # 此处已处于响应阶段，普通用户与管理员均能取到并记录
                    if user and not request.path.startswith('/api/logs/'):
                        module = self._get_module_from_path(request.path)
                        action = self._get_action_from_method(request.method)

                        log_data = {
                            'user': user,
                            'action': action,
                            'module': module,
                            'description': f'{action} {request.path}',
                            'request_method': request.method,
                            'request_url': request.path,
                            'request_params': self._get_request_params(request),
                            'request_body': self._get_request_body(request),
                            'response_status': response.status_code,
                            'response_body': self._get_response_body(response),
                            'ip_address': self._get_client_ip(request),
                            'user_agent': request.META.get('HTTP_USER_AGENT', ''),
                            'execution_time': execution_time
                        }

                        LogService.create_operation_log(log_data)
                except Exception as e:
                    pass

        return response

    def process_exception(self, request, exception):
        if request.path.startswith('/api/'):
            try:
                user = request.user if request.user.is_authenticated else None

                log_data = {
                    'level': 'error',
                    'module': self._get_module_from_path(request.path),
                    'message': str(exception),
                    'traceback': traceback.format_exc(),
                    'request_url': request.path,
                    'request_params': self._get_request_params(request),
                    'user': user,
                    'ip_address': self._get_client_ip(request)
                }

                LogService.create_error_log(log_data)
            except Exception as e:
                pass

        return None

    def _get_module_from_path(self, path):
        if '/auth/' in path:
            return 'user'
        elif '/testcases/' in path:
            return 'test_case'
        elif '/testplans/' in path:
            return 'test_plan'
        elif '/defects/' in path:
            return 'defect'
        elif '/apitest/' in path:
            return 'api_test'
        elif '/environments/' in path:
            return 'environment'
        else:
            return 'system'

    def _get_action_from_method(self, method):
        action_map = {
            'GET': 'query',
            'POST': 'create',
            'PUT': 'update',
            'PATCH': 'update',
            'DELETE': 'delete'
        }
        return action_map.get(method, 'query')

    def _get_request_params(self, request):
        """查询参数：脱敏并限制大小"""
        try:
            params = mask_sensitive(dict(request.GET))
            if _json_size(params) > MAX_PARAMS_BYTES:
                return {'truncated': True, 'reason': '查询参数超过大小限制'}
            return params
        except Exception:
            return {}

    def _get_request_body(self, request):
        """请求体：跳过流式/文件类请求，脱敏并限制大小"""
        try:
            content_type = request.content_type or ''
            # 流式 incoming 或 multipart 文件上传不读取：读body会阻塞流/占内存
            if getattr(request, 'streaming', False):
                return {'skipped': True, 'reason': 'streaming request'}
            if 'multipart/' in content_type:
                return {'skipped': True, 'reason': 'multipart upload'}
            if 'application/json' not in content_type:
                return {}
            raw_body = request.body
            if len(raw_body) > MAX_BODY_BYTES:
                return {'truncated': True, 'reason': '请求体超过大小限制'}
            body = json.loads(raw_body.decode('utf-8'))
            body = mask_sensitive(body)
            if _json_size(body) > MAX_BODY_BYTES:
                return {'truncated': True, 'reason': '请求体超过大小限制'}
            return body
        except Exception:
            return {}

    def _get_response_body(self, response):
        """响应体：跳过流式响应，脱敏并限制大小"""
        try:
            # FileResponse/StreamingHttpResponse无content属性或为流式，不读取
            if getattr(response, 'streaming', False):
                return {'skipped': True, 'reason': 'streaming response'}
            if not hasattr(response, 'content'):
                return {}
            content_type = response.get('Content-Type', '')
            if 'application/json' not in content_type:
                return {}
            if len(response.content) > MAX_BODY_BYTES:
                return {'truncated': True, 'reason': '响应体超过大小限制'}
            body = json.loads(response.content.decode('utf-8'))
            body = mask_sensitive(body)
            if _json_size(body) > MAX_BODY_BYTES:
                return {'truncated': True, 'reason': '响应体超过大小限制'}
            return body
        except Exception:
            return {}

    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
