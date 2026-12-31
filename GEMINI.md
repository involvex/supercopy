# GEMINI.md

## Project Overview

SuperCopy is a Windows CLI-first file utility for multi-threaded copying, archive unpacking, and permanent delete, with an optional GUI.

- **Purpose:** Fast copy/unpack/remove with scripting features (filters, dry-run, JSON, conflict policy).
- **Core Technology:** Python 3.9+
- **GUI Framework:** `customtkinter` (lazy-imported; optional).
- **CLI Engine:** `argparse` + `tqdm`; Bun/Node shims in `bin/supercopy.js` and `bin/superremove.js`.
- **Copy Engine:** `ThreadPoolExecutor`, OS `CopyFile2`, long paths, metadata preserve, retries, mirror/move.
- **Remove Engine:** Permanent unlink (skips Recycle Bin); `superremove` / `sprm`.
- **Unpack Engine:** `zipfile`, `tarfile`, `py7zr`, 7-Zip (`7z.exe` beside the exe when bundled, else PATH) for RAR.
- **Distribution:** `@involvex/supercopy` (npm/Bun) + NSIS installer.

## Directory Structure

- `supercopy.py`: CLI + engines + lazy GUI.
- `bin/supercopy.js`: Bun/Node wrapper → `dist/SuperCopy.exe` (fails fast if missing).
- `bin/superremove.js`: Same exe with `--remove` prepended.
- `tests/test_cli.py`, `tests/test_remove.py`: pytest coverage.
- `build.bat`: `--nopause`, `--cli` (slim build).
- `.npmignore`: publishes `dist/SuperCopy.exe` despite gitignore.
- `package.json`, `requirements.txt`, `installer.nsi`.
- `.github/workflows/ci.yml`: push/PR ruff + pytest.
- `.github/workflows/npm-release.yml`: ruff, pytest, build, NSIS installer, npm + GitHub Release.
- `SuperCopy-Installer.exe` is gitignored; download it from GitHub Releases.

## Building and Running

```shell
bun run build          # full
bun run build:cli      # slim CLI
python supercopy.py C:\src D:\dst --quiet
python supercopy.py --remove C:\scratch\old --quiet
python -m pytest tests -q
```

## Development Conventions

- Prefer CLI reliability (exit codes, stderr errors) over GUI polish.
- Do not load GUI modules on the CLI import path.
- Keep `.npmignore` aligned so published installs include the exe.

## TODO / Future Improvements

- [x] Automated unit tests (`tests/`, `npm test`)
- [x] Add linting for Python (`ruff check`; check-only, not a full reformat)
- [x] Bundle `7z.exe` / `7z.dll` for RAR when 7-Zip is present at build time (bundle-if-present; otherwise install 7-Zip or place the files beside `SuperCopy.exe`)
