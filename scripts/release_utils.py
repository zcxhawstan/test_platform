#!/usr/bin/env python3
"""发布包校验与安全解压辅助（仅标准库，可用系统 python3 运行）。

子命令:
    verify <ARTIFACT_DIR> <SHA>   校验发布包，stdout 输出包内归档文件名
    extract <ARCHIVE> <DEST_DIR>  安全解压 tar.gz（拒绝路径逃逸/链接/设备文件）

发布包契约（由 CI 产出并已校验 SHA）:
    ARTIFACT_DIR/
      release.json             {"sha": "...", "archive": "test_platform-<sha>.tar.gz"}
      SHA256SUMS               sha256sum 格式，至少包含 archive 与 release.json 两行
      test_platform-<sha>.tar.gz
"""

import hashlib
import json
import os
import sys
import tarfile


class ArtifactError(Exception):
    pass


def _fail(msg):
    raise ArtifactError(msg)


def verify(artifact_dir, sha):
    """校验发布包；返回归档文件名（仅纯文件名，已确保位于 artifact_dir 内）。"""
    artifact_dir = os.path.abspath(artifact_dir)
    if not os.path.isdir(artifact_dir):
        _fail(f"发布包目录不存在: {artifact_dir}")

    release_json_path = os.path.join(artifact_dir, "release.json")
    sums_path = os.path.join(artifact_dir, "SHA256SUMS")
    if not os.path.isfile(release_json_path):
        _fail("缺少 release.json")
    if not os.path.isfile(sums_path):
        _fail("缺少 SHA256SUMS")

    with open(release_json_path, encoding="utf-8") as f:
        meta = json.load(f)
    if not isinstance(meta, dict):
        _fail('release.json 必须为对象')
    if meta.get("sha") != sha:
        _fail(f"release.json.sha={meta.get('sha')!r} 与请求的 SHA={sha!r} 不一致")

    archive_name = meta.get("archive") or ""
    if (
        not isinstance(archive_name, str)
        or not archive_name
        or os.path.basename(archive_name) != archive_name
        or archive_name in (".", "..")
    ):
        _fail(f"release.json.archive 非法（必须是包内纯文件名）: {archive_name!r}")
    archive_path = os.path.join(artifact_dir, archive_name)
    if not os.path.isfile(archive_path):
        _fail(f"归档文件不存在: {archive_path}")

    # SHA256SUMS 行必须是 "hex  纯文件名"，禁止路径成分
    entries = {}
    with open(sums_path, encoding="utf-8") as f:
        for line_no, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                _fail(f"SHA256SUMS 第{line_no}行格式非法: {line!r}")
            digest, name = parts[0].lower(), parts[1].strip().lstrip("*")
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                _fail(f"SHA256SUMS 第{line_no}行摘要非法: {digest!r}")
            if (
                os.path.basename(name) != name
                or name in (".", "..")
                or name.startswith("/")
            ):
                _fail(f"SHA256SUMS 第{line_no}行含路径成分（疑似逃逸）: {name!r}")
            entries[name] = digest

    # SHA256SUMS 无法自校验（自哈希不可能），只强制覆盖归档与 release.json
    for required in (archive_name, "release.json"):
        if required not in entries:
            _fail(f"SHA256SUMS 缺少对 {required} 的校验项")

    for name, expected in entries.items():
        path = os.path.join(artifact_dir, name)
        if not os.path.isfile(path):
            _fail(f"SHA256SUMS 引用的文件不存在: {name}")
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            _fail(f"SHA256 校验失败: {name}")
    return archive_name


def _validate_members(tf, dest_real):
    dest_with_sep = dest_real + os.sep
    for m in tf.getmembers():
        if m.name.startswith("/") or ".." in m.name.split("/"):
            _fail(f"归档成员路径非法: {m.name!r}")
        if m.issym() or m.islnk():
            _fail(f"归档包含链接成员，已拒绝: {m.name!r}")
        if not (m.isfile() or m.isdir()):
            _fail(f"归档包含非普通文件，已拒绝: {m.name!r}")
        target = os.path.realpath(os.path.join(dest_real, m.name))
        if target != dest_real and not target.startswith(dest_with_sep):
            _fail(f"归档成员路径逃逸: {m.name!r} -> {target}")
        yield m


def extract(archive_path, dest_dir):
    """安全解压 tar.gz 到 dest_dir（dest_dir 必须已存在且为空目录由调用方保证）。"""
    archive_path = os.path.abspath(archive_path)
    dest_dir = os.path.abspath(dest_dir)
    if not os.path.isfile(archive_path):
        _fail(f"归档不存在: {archive_path}")
    if os.path.realpath(archive_path).startswith(os.path.realpath(dest_dir) + os.sep):
        _fail('归档不能位于解压目录内')
    if os.path.isdir(dest_dir) and os.listdir(dest_dir):
        _fail('解压目录必须为空，拒绝覆盖已有文件')
    os.makedirs(dest_dir, exist_ok=True)
    dest_real = os.path.realpath(dest_dir)
    with tarfile.open(archive_path, "r:gz") as tf:
        members = list(_validate_members(tf, dest_real))
        try:
            tf.extractall(dest_dir, members=members, filter="data")
        except TypeError:
            # Python < 3.12 无 filter 参数；成员已逐一校验
            tf.extractall(dest_dir, members=members)
    return len(members)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    try:
        if cmd == "verify" and len(argv) == 4:
            print(verify(argv[2], argv[3]))
            return 0
        if cmd == "extract" and len(argv) == 4:
            n = extract(argv[2], argv[3])
            print(f"extracted {n} members")
            return 0
    except (ArtifactError, OSError, ValueError, tarfile.TarError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
