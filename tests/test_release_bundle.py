import io
import json
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts import package_release


def test_release_excludes_local_data_and_binds_sha(tmp_path):
    sha = 'a' * 40
    (tmp_path / 'frontend/dist').mkdir(parents=True)
    (tmp_path / 'frontend/dist/index.html').write_text('built')
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name in ['manage.py', '.env', '.env.production', 'db.sqlite3', '.claude/private.txt', 'users/views.py']:
            item = tarfile.TarInfo(name)
            item.size = 4
            archive.addfile(item, io.BytesIO(b'data'))
    with patch.object(package_release, 'ROOT', tmp_path), patch.object(package_release.subprocess, 'check_output', side_effect=[sha, buffer.getvalue()]):
        package_release.package_release(sha, tmp_path / 'bundle')
    bundle = tmp_path / 'bundle'
    with tarfile.open(bundle / 'source.tar.gz') as archive:
        assert set(archive.getnames()) == {'manage.py', 'users/views.py', 'frontend/dist/index.html'}
    assert json.loads((bundle / 'release.json').read_text())['sha'] == sha
    assert len((bundle / 'SHA256SUMS').read_text().splitlines()) == 2


def test_release_rejects_wrong_checkout(tmp_path):
    with patch.object(package_release.subprocess, 'check_output', return_value='b' * 40):
        with pytest.raises(ValueError, match='不一致'):
            package_release.package_release('a' * 40, tmp_path / 'bundle')
    assert not (tmp_path / 'bundle').exists()
