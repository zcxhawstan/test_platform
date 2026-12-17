import pytest
from scripts.package_release import EXCLUDED


def test_release_excludes_agent_and_editor_state():
    assert '.claude' in EXCLUDED
    assert '.idea' in EXCLUDED
