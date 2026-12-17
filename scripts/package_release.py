"""从受控源文件和本次构建的 dist 生成可校验发布包。"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED = ('.git', '.github', '.claude', '.idea', 'images', 'local_repos', 'media', 'logs_data', 'release-bundle')


def package_release(sha, output):
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('发布 SHA 必须是完整的小写 Git commit SHA')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if sha != head:
        raise ValueError('发布 SHA 与当前检出提交不一致')
    dist = ROOT / 'frontend' / 'dist'
    if not (dist / 'index.html').is_file():
        raise ValueError('缺少本次 CI 构建的前端 dist')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    # git archive 不包含未跟踪配置、数据库或其他运行时文件。
    tracked = subprocess.check_output(['git', 'archive', '--format=tar', sha], cwd=ROOT)
    archive = output / 'source.tar.gz'
    with tarfile.open(fileobj=io.BytesIO(tracked), mode='r:') as source:
        with tarfile.open(archive, 'w:gz') as target:
            for member in source:
                name = member.name
                if name.split('/')[0] in EXCLUDED or name.startswith('.env') or name.endswith('.sqlite3'):
                    continue
                if member.isfile():
                    target.addfile(member, source.extractfile(member))
            for path in sorted(dist.rglob('*')):
                if path.is_file() and not path.is_symlink():
                    target.add(path, arcname=path.relative_to(ROOT).as_posix())
    manifest = {'sha': sha, 'archive': archive.name, 'schema_version': 1}
    (output / 'release.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    checksums = []
    for name in ['source.tar.gz', 'release.json']:
        digest = hashlib.sha256((output / name).read_bytes()).hexdigest()
        checksums.append(f'{digest}  {name}')
    (output / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n', encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--sha', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    package_release(args.sha, args.output)
