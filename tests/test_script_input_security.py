from unittest.mock import patch

import pytest
from automation.models import Environment
from test_cases.models import TestCase


@pytest.mark.django_db
def test_script_matching_rejects_shell_input_before_connect(authenticated_client, test_user):
    environment = Environment.objects.create(name='safe', created_by=test_user, executor_ip='127.0.0.1', executor_username='tester')
    with patch('automation.services.SSHService.connect') as connect:
        response = authenticated_client.post('/api/testcases/match_scripts/', {
            'environment_id': environment.id,
            'git_repo': 'https://example.invalid/repo.git;invalid',
        }, format='json')
    assert response.status_code == 400
    connect.assert_not_called()


@pytest.mark.django_db
def test_script_candidates_rejects_shell_input(authenticated_client, test_user):
    case = TestCase.create_with_number(module='safe', title='safe', expected_result='ok', created_by=test_user)
    with patch('automation.services.SSHService.connect') as connect:
        response = authenticated_client.get(f'/api/testcases/{case.id}/script_candidates/', {
            'environment_id': 1, 'git_repo': 'https://example.invalid/repo;invalid',
        })
    assert response.status_code == 400
    connect.assert_not_called()
