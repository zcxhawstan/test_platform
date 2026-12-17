"""
API test service assertion tests (expected_response subset matching, unified request dispatch).
"""

import pytest
from unittest.mock import Mock, patch
from api_test.models import ApiEnvironment, ApiTestCase, ApiTestExecution
from api_test.services import ApiTestService, UnsupportedAssertionError


def make_mock_response(status_code=200, json_body=None):
    response = Mock()
    response.status_code = status_code
    response.headers = {'Content-Type': 'application/json'}
    if json_body is not None:
        response.json.return_value = json_body
        response.text = str(json_body)
    else:
        response.json.side_effect = ValueError('not json')
        response.text = 'plain text'
    return response


@pytest.fixture
def service_user(db):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    return User.objects.create_user(username='service_user', password='x12345678')


@pytest.fixture
def service_env(db, service_user):
    return ApiEnvironment.objects.create(
        name='服务测试环境', base_url='http://test.example.com', created_by=service_user
    )


@pytest.mark.django_db
class TestUnifiedRequestDispatch:

    def _create_case(self, method, env, **overrides):
        defaults = dict(
            name='case', method=method, path='/x', headers={}, params={'a': '1'},
            body={'b': '2'}, environment=env, created_by=env.created_by
        )
        defaults.update(overrides)
        return ApiTestCase.objects.create(**defaults)

    @patch('api_test.services.requests.request')
    def test_get_uses_unified_call_without_body(self, mock_request, service_env):
        case = self._create_case('GET', service_env)
        mock_request.return_value = make_mock_response(200, {'ok': True})

        ApiTestService.execute_test_case(case.id, None)

        args, kwargs = mock_request.call_args
        assert args[0] == 'GET'
        assert kwargs['params'] == {'a': '1'}
        assert 'json' not in kwargs

    @patch('api_test.services.requests.request')
    def test_post_sends_json_body(self, mock_request, service_env):
        case = self._create_case('POST', service_env)
        mock_request.return_value = make_mock_response(200, {'ok': True})

        ApiTestService.execute_test_case(case.id, None)

        args, kwargs = mock_request.call_args
        assert args[0] == 'POST'
        assert kwargs['json'] == {'b': '2'}
        assert kwargs['params'] == {'a': '1'}

    @patch('api_test.services.requests.request')
    def test_delete_no_body(self, mock_request, service_env):
        case = self._create_case('DELETE', service_env)
        mock_request.return_value = make_mock_response(200, {'ok': True})

        ApiTestService.execute_test_case(case.id, None)

        args, kwargs = mock_request.call_args
        assert args[0] == 'DELETE'
        assert 'json' not in kwargs
        assert kwargs['params'] == {'a': '1'}

    @patch('api_test.services.requests.request')
    def test_patch_sends_json_body(self, mock_request, service_env):
        case = self._create_case('PATCH', service_env)
        mock_request.return_value = make_mock_response(200, {'ok': True})

        ApiTestService.execute_test_case(case.id, None)

        args, kwargs = mock_request.call_args
        assert args[0] == 'PATCH'
        assert kwargs['json'] == {'b': '2'}


@pytest.mark.django_db
class TestExpectedResponseSubset:

    def _run(self, service_env, expected_response, actual_json,
             expected_status=200, actual_status=200):
        case = ApiTestCase.objects.create(
            name='case-subset', method='GET', path='/x', headers={}, params={}, body={},
            expected_status_code=expected_status, expected_response=expected_response,
            environment=service_env, created_by=service_env.created_by
        )
        with patch('api_test.services.requests.request') as mock_request:
            mock_request.return_value = make_mock_response(actual_status, actual_json)
            return ApiTestService.execute_test_case(case.id, service_env.created_by)

    def test_empty_expected_response_only_checks_status(self, service_env):
        execution = self._run(service_env, {}, {'anything': 1})
        assert execution.status == 'passed'

    def test_subset_match_passes(self, service_env):
        execution = self._run(service_env, {'data': {'id': 1}}, {'data': {'id': 1, 'extra': 'x'}})
        assert execution.status == 'passed'

    def test_value_mismatch_fails(self, service_env):
        execution = self._run(service_env, {'data': {'id': 2}}, {'data': {'id': 1}})
        assert execution.status == 'failed'
        assert 'id' in execution.error_message

    def test_missing_key_fails(self, service_env):
        execution = self._run(service_env, {'data': {'missing': 1}}, {'data': {'id': 1}})
        assert execution.status == 'failed'
        assert 'missing' in execution.error_message

    def test_nested_list_match(self, service_env):
        execution = self._run(
            service_env,
            {'items': [{'name': 'a'}]},
            {'items': [{'name': 'a', 'other': 1}, {'name': 'b'}]}
        )
        assert execution.status == 'passed'

    def test_non_json_response_with_expected_response_fails(self, service_env):
        execution = self._run(service_env, {'status': 'ok'}, None)
        assert execution.status == 'failed'

    def test_status_mismatch_with_expected_response_both_reported(self, service_env):
        execution = self._run(service_env, {'status': 'ok'}, {'status': 'ok'},
                              expected_status=200, actual_status=404)
        assert execution.status == 'failed'
        assert '状态码不匹配' in execution.error_message


@pytest.mark.django_db
class TestAssertionsRejected:

    def test_assertions_rule_rejected_as_error(self, service_env):
        """assertions DSL未实现：出现即判error且不发起HTTP请求，错误信息可见"""
        case = ApiTestCase.objects.create(
            name='case-assert', method='GET', path='/x', headers={}, params={}, body={},
            assertions=[{'target': '$.status', 'operator': 'eq', 'value': 'ok'}],
            environment=service_env, created_by=service_env.created_by
        )
        with patch('api_test.services.requests.request') as mock_request:
            execution = ApiTestService.execute_test_case(case.id, service_env.created_by)
            # 拒绝执行：不发出HTTP请求
            mock_request.assert_not_called()
        assert execution.status == 'error'
        assert 'assertions' in execution.error_message

    def test_empty_assertions_passes_through(self, service_env):
        case = ApiTestCase.objects.create(
            name='case-assert2', method='GET', path='/x', headers={}, params={}, body={},
            assertions=[], environment=service_env, created_by=service_env.created_by
        )
        with patch('api_test.services.requests.request') as mock_request:
            mock_request.return_value = make_mock_response(200, {'ok': True})
            execution = ApiTestService.execute_test_case(case.id, service_env.created_by)
            mock_request.assert_called_once()
        assert execution.status == 'passed'
