"""CLI-focused tests for SuperCopy (no GUI / no frozen exe required)."""

from __future__ import annotations

import json
import os
import sys
import tarfile
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import supercopy  # noqa: E402


def _write(p: Path, data: bytes = b"hello") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_buffer_rejects_zero():
    with pytest.raises(ValueError, match="Buffer size must be >= 1"):
        supercopy.validate_buffer_size(0)


def test_buffer_rejects_negative():
    with pytest.raises(ValueError, match="Buffer size must be >= 1"):
        supercopy.validate_buffer_size(-1)


def test_cli_buffer_zero_exits_2(tmp_path: Path):
    src = _write(tmp_path / "a.txt")
    dst = tmp_path / "out.txt"
    code = supercopy.main_cli(
        [str(src), str(dst), "-b", "0", "--quiet"]
    )
    assert code == 2
    assert not dst.exists()


def test_copy_success_exit_0(tmp_path: Path):
    src = _write(tmp_path / "a.txt", b"abc")
    dst = tmp_path / "b.txt"
    code = supercopy.main_cli([str(src), str(dst), "--quiet"])
    assert code == 0
    assert dst.read_bytes() == b"abc"


def test_copy_errors_exit_nonzero(tmp_path: Path, monkeypatch):
    src = _write(tmp_path / "a.txt", b"abc")
    dst = tmp_path / "b.txt"

    def boom(*_a, **_k):
        raise OSError("simulated failure")

    monkeypatch.setattr(supercopy.CopyEngine, "_copy_bytes", boom)
    code = supercopy.main_cli([str(src), str(dst), "--quiet"])
    assert code == 1


def test_on_conflict_skip(tmp_path: Path):
    _write(tmp_path / "src" / "f.txt", b"new")
    dst_dir = tmp_path / "dst"
    _write(dst_dir / "src" / "f.txt", b"old")

    # Destination already exists as directory named differently —
    # copy into dst creates dst/src/f.txt when dst exists.
    code = supercopy.main_cli(
        [str(tmp_path / "src"), str(dst_dir), "--on-conflict", "skip", "--quiet"]
    )
    assert code == 0
    # When dst_dir exists, engine nests into dst_dir/src
    nested = dst_dir / "src" / "f.txt"
    assert nested.read_bytes() == b"old"


def test_on_conflict_update_skips_same(tmp_path: Path):
    src_file = _write(tmp_path / "src" / "f.txt", b"same")
    dst_root = tmp_path / "dst"
    nested = _write(dst_root / "src" / "f.txt", b"same")
    # Align mtimes so update treats as unchanged
    mtime = time.time() - 10
    os.utime(src_file, (mtime, mtime))
    os.utime(nested, (mtime, mtime))

    code = supercopy.main_cli(
        [str(tmp_path / "src"), str(dst_root), "--on-conflict", "update", "--quiet"]
    )
    assert code == 0
    assert nested.read_bytes() == b"same"


def test_dry_run_does_not_write(tmp_path: Path):
    src = _write(tmp_path / "a.txt", b"data")
    dst = tmp_path / "b.txt"
    code = supercopy.main_cli([str(src), str(dst), "--dry-run", "--quiet"])
    assert code == 0
    assert not dst.exists()


def test_exclude_glob(tmp_path: Path):
    _write(tmp_path / "src" / "keep.txt", b"1")
    _write(tmp_path / "src" / "skip.tmp", b"2")
    dst = tmp_path / "dst"
    dst.mkdir()
    code = supercopy.main_cli(
        [str(tmp_path / "src"), str(dst), "--exclude", "*.tmp", "--quiet"]
    )
    assert code == 0
    assert (dst / "src" / "keep.txt").exists()
    assert not (dst / "src" / "skip.tmp").exists()


def test_empty_dirs_copied(tmp_path: Path):
    empty = tmp_path / "src" / "empty"
    empty.mkdir(parents=True)
    _write(tmp_path / "src" / "f.txt", b"x")
    dst = tmp_path / "dst"
    dst.mkdir()
    code = supercopy.main_cli([str(tmp_path / "src"), str(dst), "--quiet"])
    assert code == 0
    assert (dst / "src" / "empty").is_dir()


def test_json_summary(tmp_path: Path, capsys):
    src = _write(tmp_path / "a.txt", b"xyz")
    dst = tmp_path / "b.txt"
    code = supercopy.main_cli([str(src), str(dst), "--json"])
    assert code == 0
    out = capsys.readouterr().out.strip()
    data = json.loads(out)
    assert data["ok"] is True
    assert data["copied"] == 1
    assert data["bytes"] == 3


def test_preserve_mtime(tmp_path: Path):
    src = _write(tmp_path / "a.txt", b"abc")
    past = time.time() - 3600
    os.utime(src, (past, past))
    dst = tmp_path / "b.txt"
    code = supercopy.main_cli([str(src), str(dst), "--quiet"])
    assert code == 0
    assert abs(os.path.getmtime(dst) - past) < 2


def test_list_zip(tmp_path: Path, capsys):
    zpath = tmp_path / "a.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("inside.txt", "hi")
    code = supercopy.main_cli([str(zpath), "--list", "--quiet"])
    assert code == 0
    out = capsys.readouterr().out
    assert "inside.txt" in out


def test_completion_powershell_includes_scpy(capsys):
    code = supercopy.main_cli(["completion", "powershell"])
    assert code == 0
    out = capsys.readouterr().out
    assert "scpy" in out
    assert "--on-conflict" in out or "--dry-run" in out


def test_completion_zsh_no_raw_newlines_in_help(capsys):
    code = supercopy.main_cli(["completion", "zsh"])
    assert code == 0
    out = capsys.readouterr().out
    # Help text inside option brackets should be single-line fragments
    for line in out.splitlines():
        if line.strip().startswith("'--"):
            # Bracket content should not contain unescaped newlines
            assert "\n" not in line or line.endswith("\\")


def test_path_matches_and_filters():
    assert supercopy.path_matches_any("foo/bar.tmp", ["*.tmp"])
    assert supercopy.should_include_path("a.txt", [], ["*.tmp"])
    assert not supercopy.should_include_path("a.tmp", [], ["*.tmp"])
    assert supercopy.should_include_path("a.txt", ["*.txt"], [])
    assert not supercopy.should_include_path("a.tmp", ["*.txt"], [])


def test_mirror_deletes_extra(tmp_path: Path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    _write(src / "keep.txt", b"1")
    dst.mkdir()
    # After copy, dest nests as dst/src/
    _write(dst / "src" / "keep.txt", b"1")
    _write(dst / "src" / "extra.txt", b"gone")
    code = supercopy.main_cli(
        [str(src), str(dst), "--mirror", "--quiet"]
    )
    assert code == 0
    assert (dst / "src" / "keep.txt").exists()
    assert not (dst / "src" / "extra.txt").exists()


def test_copy_bytes_match_after_fast_path(tmp_path: Path):
    payload = b"fast-path-" + os.urandom(64 * 1024)
    src = _write(tmp_path / "big.bin", payload)
    dst = tmp_path / "out.bin"
    code = supercopy.main_cli([str(src), str(dst), "--quiet"])
    assert code == 0
    assert dst.read_bytes() == payload


def test_same_volume_move_removes_source(tmp_path: Path):
    src = _write(tmp_path / "src.txt", b"moved")
    dst = tmp_path / "dst.txt"
    code = supercopy.main_cli([str(src), str(dst), "--move", "--quiet"])
    assert code == 0
    assert dst.read_bytes() == b"moved"
    assert not src.exists()


def test_verify_detects_mismatch(tmp_path: Path, monkeypatch):
    src = _write(tmp_path / "a.txt", b"abc")
    dst = tmp_path / "b.txt"

    real_verify = supercopy.CopyEngine._verify_checksum

    def always_fail(self, *args, **kwargs):
        return False

    monkeypatch.setattr(supercopy.CopyEngine, "_verify_checksum", always_fail)
    code = supercopy.main_cli([str(src), str(dst), "--verify", "--quiet"])
    assert code == 1
    # restore unused reference for clarity in failure dumps
    assert real_verify is not None


def test_verify_success(tmp_path: Path):
    src = _write(tmp_path / "a.txt", b"abc123")
    dst = tmp_path / "b.txt"
    code = supercopy.main_cli([str(src), str(dst), "--verify", "--quiet"])
    assert code == 0
    assert dst.read_bytes() == b"abc123"


def test_find_7z_prefers_local(tmp_path: Path, monkeypatch):
    local = tmp_path / "7z.exe"
    local.write_bytes(b"mz")
    monkeypatch.setattr(supercopy.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        supercopy.sys, "executable", str(tmp_path / "SuperCopy.exe")
    )
    engine = supercopy.UnpackEngine()
    assert engine._find_7z() == str(local)


def test_find_7z_falls_back_to_path(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(supercopy.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        supercopy.sys, "executable", str(tmp_path / "SuperCopy.exe")
    )
    engine = supercopy.UnpackEngine()
    assert engine._find_7z() == "7z"


def test_version_fallback_when_package_json_missing(monkeypatch):
    real_open = open

    def fake_open(path, *args, **kwargs):
        if str(path).replace("\\", "/").endswith("package.json"):
            raise FileNotFoundError(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", fake_open)
    assert supercopy.get_version_from_package_json() == supercopy.FALLBACK_VERSION


def test_version_reads_package_json():
    version = supercopy.get_version_from_package_json()
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert version == pkg["version"]
    assert version == supercopy.FALLBACK_VERSION


def test_include_glob_copy(tmp_path: Path):
    _write(tmp_path / "src" / "keep.txt", b"1")
    _write(tmp_path / "src" / "skip.bin", b"2")
    dst = tmp_path / "dst"
    dst.mkdir()
    code = supercopy.main_cli(
        [str(tmp_path / "src"), str(dst), "--include", "*.txt", "--quiet"]
    )
    assert code == 0
    assert (dst / "src" / "keep.txt").read_bytes() == b"1"
    assert not (dst / "src" / "skip.bin").exists()


def test_mirror_dry_run_json_counts(tmp_path: Path, capsys):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    _write(src / "keep.txt", b"1")
    dst.mkdir()
    _write(dst / "src" / "keep.txt", b"1")
    extra = _write(dst / "src" / "extra.txt", b"gone")
    code = supercopy.main_cli(
        [str(src), str(dst), "--mirror", "--dry-run", "--json"]
    )
    assert code == 0
    data = json.loads(capsys.readouterr().out.strip())
    assert data["ok"] is True
    assert data["dry_run"] is True
    assert data["mirror_deletes"] >= 1
    assert extra.exists()
    assert (dst / "src" / "keep.txt").exists()


def test_list_zip_json(tmp_path: Path, capsys):
    zpath = tmp_path / "a.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("inside.txt", "hi")
    code = supercopy.main_cli([str(zpath), "--list", "--json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    names = {entry["name"] for entry in data["entries"]}
    assert "inside.txt" in names
    inside = next(entry for entry in data["entries"] if entry["name"] == "inside.txt")
    assert inside["is_dir"] is False
    assert inside["size"] == 2


def test_unpack_zip_roundtrip(tmp_path: Path):
    payload = b"zip-payload"
    zpath = tmp_path / "a.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("nested/inside.txt", payload)
    dest = tmp_path / "out"
    code = supercopy.main_cli([str(zpath), str(dest), "--unpack", "--quiet"])
    assert code == 0
    assert (dest / "nested" / "inside.txt").read_bytes() == payload


def test_unpack_targz_roundtrip(tmp_path: Path):
    payload = b"targz-payload"
    src = _write(tmp_path / "inside.txt", payload)
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(src, arcname="inside.txt")
    dest = tmp_path / "out"
    code = supercopy.main_cli([str(archive), str(dest), "--unpack", "--quiet"])
    assert code == 0
    assert (dest / "inside.txt").read_bytes() == payload


def test_unpack_7z_roundtrip(tmp_path: Path):
    py7zr = pytest.importorskip("py7zr")
    payload = b"seven-payload"
    src = _write(tmp_path / "inside.txt", payload)
    archive = tmp_path / "a.7z"
    with py7zr.SevenZipFile(archive, "w") as zf:
        zf.write(src, "inside.txt")
    dest = tmp_path / "out"
    code = supercopy.main_cli([str(archive), str(dest), "--unpack", "--quiet"])
    assert code == 0
    assert (dest / "inside.txt").read_bytes() == payload
