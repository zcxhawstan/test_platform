import pytest
from unittest.mock import patch


def test_live_does_not_require_dependencies(client):
    with patch('Django.health.cache.get', side_effect=RuntimeError('private connection')):
        assert client.get('/health/live/').json() == {'status': 'ok'}


@pytest.mark.django_db
def test_ready(client):
    assert client.get('/health/ready/').status_code == 200


@pytest.mark.django_db
def test_ready_failure_is_redacted(client):
    with patch('Django.health.cache.get', side_effect=RuntimeError('private connection')):
        response = client.get('/health/ready/')
    assert response.status_code == 503
    assert response.json() == {'status': 'unavailable'}


def test_health_rejects_writes(client):
    assert client.post('/health/live/').status_code == 405
