from unittest.mock import patch

import pytest
from django.db import transaction
from test_cases.models import TestCase as Case


@pytest.mark.django_db
def test_auto_number_collision_retries_without_breaking_outer_transaction(test_user):
    existing = Case.create_with_number(module='race', title='existing', expected_result='ok', created_by=test_user)
    with transaction.atomic(), patch.object(Case, 'next_case_number', side_effect=[existing.case_number, 'test_race_002.py']):
        created = Case.create_with_number(module='race', title='new', expected_result='ok', created_by=test_user)
        assert Case.objects.count() == 2
    assert created.case_number == 'test_race_002.py'


@pytest.mark.django_db
def test_explicit_number_collision_does_not_silently_renumber(test_user):
    existing = Case.create_with_number(module='race', title='existing', expected_result='ok', created_by=test_user)
    with pytest.raises(ValueError, match='已存在'):
        Case.create_with_number(module='race', case_number=existing.case_number, title='duplicate', expected_result='ok', created_by=test_user)
    assert Case.objects.count() == 1
