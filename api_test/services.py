"""
API test service layer.
"""

import requests
import time
from django.db.models import Q
from .models import ApiEnvironment, ApiTestCase, ApiTestExecution

# 只有这些方法携带JSON请求体（与原逐方法实现保持一致：GET/DELETE只发params不发body）
BODY_METHODS = ('POST', 'PUT', 'PATCH')
REQUEST_TIMEOUT = 30


class UnsupportedAssertionError(Exception):
    """assertions字段存在自定义断言规则但平台尚未实现该DSL时抛出，避免静默跳过断言"""
    pass


class ApiTestService:
    @staticmethod
    def get_environment_list(filters=None, search=None, ordering=None):
        queryset = ApiEnvironment.objects.all()
        
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search)
            )
        
        if ordering:
            queryset = queryset.order_by(ordering)
        
        return queryset
    
    @staticmethod
    def get_test_case_list(filters=None, search=None, ordering=None):
        queryset = ApiTestCase.objects.all()
        
        if filters:
            if 'method' in filters:
                queryset = queryset.filter(method=filters['method'])
            if 'environment' in filters:
                queryset = queryset.filter(environment_id=filters['environment'])
        
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search) |
                Q(path__icontains=search)
            )
        
        if ordering:
            queryset = queryset.order_by(ordering)
        
        return queryset
    
    @staticmethod
    def get_execution_list(filters=None, ordering=None):
        queryset = ApiTestExecution.objects.all()
        
        if filters:
            if 'status' in filters:
                queryset = queryset.filter(status=filters['status'])
            if 'test_case' in filters:
                queryset = queryset.filter(test_case_id=filters['test_case'])
        
        if ordering:
            queryset = queryset.order_by(ordering)
        
        return queryset
    
    @staticmethod
    def execute_test_case(test_case_id, user):
        test_case = ApiTestCase.objects.get(id=test_case_id)
        environment = test_case.environment
        
        url = environment.base_url + test_case.path
        headers = {**environment.headers, **test_case.headers}
        
        execution = ApiTestExecution.objects.create(
            test_case=test_case,
            status='running',
            request_url=url,
            request_headers=headers,
            request_body=test_case.body,
            executed_by=user
        )
        
        try:
            start_time = time.time()
            if test_case.assertions:
                raise UnsupportedAssertionError(
                    f'用例配置了assertions断言规则，平台暂不支持该DSL，已拒绝执行以避免误判通过；'
                    f'请改用expected_response或清空assertions（case_id={test_case_id}）'
                )
            response = ApiTestService._send_request(test_case, url, headers)
            response_time = (time.time() - start_time) * 1000
            
            execution.response_status_code = response.status_code
            execution.response_headers = dict(response.headers)
            
            try:
                execution.response_body = response.json()
            except ValueError:
                execution.response_body = {'text': response.text}
            
            execution.response_time = response_time

            # 断言按顺序执行，全部通过才算通过；失败原因写入error_message保持可见
            # （约定：状态码必查；expected_response为响应体递归子集匹配；assertions规则暂不支持，出现即判error）
            status_ok = response.status_code == test_case.expected_status_code
            body_ok, body_error = True, None
            if status_ok and test_case.expected_response:
                body_ok, body_error = ApiTestService._match_subset(execution.response_body, test_case.expected_response)

            if status_ok and body_ok:
                execution.status = 'passed'
            else:
                execution.status = 'failed'
                reasons = []
                if not status_ok:
                    reasons.append(f'状态码不匹配: 预期{test_case.expected_status_code}, 实际{response.status_code}')
                if body_error:
                    reasons.append(body_error)
                execution.error_message = '; '.join(reasons)

            execution.save()

        except UnsupportedAssertionError as e:
            execution.status = 'error'
            execution.error_message = str(e)
            execution.save()
        except Exception as e:
            execution.status = 'error'
            execution.error_message = str(e)
            execution.save()

        return execution

    @staticmethod
    def _send_request(test_case, url, headers):
        """统一发送请求：所有方法都带headers和params，仅POST/PUT/PATCH带JSON body"""
        kwargs = {'headers': headers, 'params': test_case.params, 'timeout': REQUEST_TIMEOUT}
        if test_case.method in BODY_METHODS:
            kwargs['json'] = test_case.body
        return requests.request(test_case.method, url, **kwargs)

    @staticmethod
    def _match_subset(actual, expected, path='$'):
        """递归校验expected是否为actual的子集，返回(是否匹配, 失败原因描述)"""
        if isinstance(expected, dict):
            if not isinstance(actual, dict):
                return False, f'{path} 期望对象, 实际类型为{type(actual).__name__}'
            for key, exp_val in expected.items():
                if key not in actual:
                    return False, f'{path}.{key} 缺失'
                ok, err = ApiTestService._match_subset(actual[key], exp_val, f'{path}.{key}')
                if not ok:
                    return False, err
            return True, None
        if isinstance(expected, list):
            if not isinstance(actual, list):
                return False, f'{path} 期望数组, 实际类型为{type(actual).__name__}'
            for idx, exp_item in enumerate(expected):
                ok, err = ApiTestService._match_subset(actual[idx], exp_item, f'{path}[{idx}]') \
                    if idx < len(actual) else (False, f'{path}[{idx}] 越界')
                if not ok:
                    return False, err
            return True, None
        if isinstance(actual, bool) != isinstance(expected, bool) or actual != expected:
            return False, f'{path} 不匹配: 预期{expected!r}, 实际{actual!r}'
        return True, None

    @staticmethod
    def get_statistics():
        from django.db.models import Count
        stats = ApiTestExecution.objects.aggregate(
            total=Count('id'),
            passed=Count('id', filter=Q(status='passed')),
            failed=Count('id', filter=Q(status='failed')),
            error=Count('id', filter=Q(status='error'))
        )
        return stats
