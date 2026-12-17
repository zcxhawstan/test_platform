import pytest
from test_cases.models import TestCase as Case


@pytest.mark.django_db
def test_anonymous_update_is_unauthorized_not_server_error(api_client, test_user):
    case = Case.create_with_number(module='auth', title='case', expected_result='ok', created_by=test_user)
    response = api_client.patch(f'/api/testcases/{case.id}/', {'title': 'changed'}, format='json')
    assert response.status_code == 401
    case.refresh_from_db()
    assert case.title == 'case'
