from api_test.services import ApiTestService


def test_json_boolean_does_not_equal_integer():
    assert ApiTestService._match_subset({'ok': 1}, {'ok': True})[0] is False
    assert ApiTestService._match_subset({'ok': True}, {'ok': 1})[0] is False


def test_top_level_array_subset():
    assert ApiTestService._match_subset([{'id': 1, 'name': 'x'}], [{'id': 1}]) == (True, None)
