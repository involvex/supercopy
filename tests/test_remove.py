"""Tests for SuperRemove (permanent delete) and related helpers."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import supercopy  # noqa: E402


def _write(p: Path, data: bytes = b"hello") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_is_filesystem_root():
    assert supercopy.is_filesystem_root("C:\\")
    assert supercopy.is_filesystem_root("C:/")
    assert not supercopy.is_filesystem_root("C:\\Users")
    assert not supercopy.is_filesystem_root(str(Path.cwd()))


def test_remove_file(tmp_path: Path):
    target = _write(tmp_path / "gone.txt", b"bye")
    code = supercopy.main_remove(["--remove", str(target), "--quiet"])
    assert code == 0
    assert not target.exists()


def test_remove_nested_tree(tmp_path: Path):
    _write(tmp_path / "tree" / "a" / "f.txt", b"1")
    _write(tmp_path / "tree" / "b" / "g.txt", b"2")
    (tmp_path / "tree" / "empty").mkdir(parents=True)
    tree = tmp_path / "tree"
    code = supercopy.main_remove(["--remove", str(tree), "--quiet"])
    assert code == 0
    assert not tree.exists()


def test_remove_dry_run_keeps_files(tmp_path: Path):
    target = _write(tmp_path / "keep.txt", b"x")
    code = supercopy.main_remove(
        ["--remove", str(target), "--dry-run", "--quiet"]
    )
    assert code == 0
    assert target.exists()


def test_remove_root_exits_2():
    code = supercopy.main_remove(["--remove", "C:\\", "--quiet"])
    assert code == 2


def test_remove_no_paths_exits_2():
    code = supercopy.main_remove(["--remove"])
    assert code == 2


def test_remove_exclude_glob(tmp_path: Path):
    keep = _write(tmp_path / "dir" / "keep.txt", b"1")
    drop = _write(tmp_path / "dir" / "drop.tmp", b"2")
    code = supercopy.main_remove(
        ["--remove", str(tmp_path / "dir"), "--exclude", "*.txt", "--quiet"]
    )
    assert code == 0
    assert keep.exists()
    assert not drop.exists()
    # Root remains because keep.txt was excluded from delete
    assert (tmp_path / "dir").is_dir()


def test_remove_json_summary(tmp_path: Path, capsys):
    target = _write(tmp_path / "a.txt", b"xyz")
    code = supercopy.main_remove(["--remove", str(target), "--json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out.strip())
    assert data["ok"] is True
    assert data["mode"] == "remove"
    assert data["deleted"] == 1
    assert data["bytes"] == 3
    assert not target.exists()


def test_remove_readonly_file(tmp_path: Path):
    target = _write(tmp_path / "ro.txt", b"locked-attr")
    os.chmod(target, 0o444)
    code = supercopy.main_remove(["--remove", str(target), "--quiet"])
    assert code == 0
    assert not target.exists()


def test_remove_completion_includes_sprm(capsys):
    code = supercopy.main_remove(["--remove", "completion", "powershell"])
    assert code == 0
    out = capsys.readouterr().out
    assert "sprm" in out
    assert "superremove" in out


def test_same_volume_helper(tmp_path: Path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    _write(a)
    assert supercopy.same_volume(str(a), str(b))


def test_remove_include_glob(tmp_path: Path):
    keep = _write(tmp_path / "dir" / "keep.bin", b"1")
    drop = _write(tmp_path / "dir" / "drop.txt", b"2")
    code = supercopy.main_remove(
        ["--remove", str(tmp_path / "dir"), "--include", "*.txt", "--quiet"]
    )
    assert code == 0
    assert keep.exists()
    assert not drop.exists()
    assert (tmp_path / "dir").is_dir()
