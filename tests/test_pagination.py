from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from utils.pagination import StandardPagination


def test_pagination_honors_size_and_preserves_drf_contract():
    request = Request(APIRequestFactory().get('/api/items/', {'page_size': 2}))
    pagination = StandardPagination()
    page = pagination.paginate_queryset(list(range(5)), request)
    response = pagination.get_paginated_response(page)
    assert response.data['results'] == [0, 1]
    assert response.data['count'] == 5
    assert 'page=2' in response.data['next']
    assert response.data['previous'] is None


def test_pagination_caps_requested_size():
    request = Request(APIRequestFactory().get('/api/items/', {'page_size': 999}))
    pagination = StandardPagination()
    assert len(pagination.paginate_queryset(list(range(200)), request)) == 100
