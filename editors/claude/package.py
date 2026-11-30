"""Build the Claude Code plugin package of WinRecoveryProjectLinter from this source tree.

The package is the engine (bin/wrp-lint.mjs ships as scripts/wrp-lint.mjs, the Claude plugin script
directory), its sources, adapters, configuration, licenses and skills, plus the Claude-only files in
editors/claude/overlay. The plugin version always equals package.json. The zip is deterministic.

Usage: python -I -B editors/claude/package.py --out <destination>.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

EDITOR = Path(__file__).resolve().parent
ROOT = EDITOR.parents[1]
OVERLAY = EDITOR / "overlay"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)

# Source members copied as they are.
TOP_FILES = ("LICENSE", "PRIVACY.md", "TERMS.md", "THIRD-PARTY-NOTICES.md", "npm-shrinkwrap.json", "package-lock.json")
TREES = ("adapters", "config", "licenses", "skills", "src")
EXCLUDED = {"config/native-package.json"}
EXTRA = ("assets/logo.png",)
CLI = ("bin/wrp-lint.mjs", "scripts/wrp-lint.mjs")

# The Claude package runs the CLI from scripts/; every reference must move with it.
CLI_REWRITES = {
    "npm-shrinkwrap.json": ('"wrp-lint": "bin/wrp-lint.mjs"', '"wrp-lint": "scripts/wrp-lint.mjs"', 1),
    "package-lock.json": ('"wrp-lint": "bin/wrp-lint.mjs"', '"wrp-lint": "scripts/wrp-lint.mjs"', 1),
    "skills/lint-project/SKILL.md": ('"<plugin-directory>/bin/wrp-lint.mjs"', '"<plugin-directory>/scripts/wrp-lint.mjs"', 2),
    "skills/setup-linters/SKILL.md": ('"<plugin-directory>/bin/wrp-lint.mjs"', '"<plugin-directory>/scripts/wrp-lint.mjs"', 1),
}
PACKAGE_FILES = ["scripts", "src", "adapters", "config", "skills", "commands", ".claude-plugin", "assets", "licenses",
                 "README.md", "LICENSE", "THIRD-PARTY-NOTICES.md", "PRIVACY.md", "TERMS.md"]


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def members() -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for name in TOP_FILES + EXTRA:
        out[name] = (ROOT / name).read_bytes()
    for tree in TREES:
        for path in sorted((ROOT / tree).rglob("*")):
            rel = path.relative_to(ROOT).as_posix()
            if path.is_file() and rel not in EXCLUDED:
                out[rel] = path.read_bytes()
    out[CLI[1]] = (ROOT / CLI[0]).read_bytes()
    for name, (old, new, count) in CLI_REWRITES.items():
        content = out[name].decode("utf-8")
        if content.count(old) != count:
            raise SystemExit(f"Review the Claude adaptation of {name}: expected {count} occurrence(s) of {old}")
        out[name] = content.replace(old, new).encode("utf-8")
    package = json.loads(text(ROOT / "package.json"))
    package["bin"] = {"wrp-lint": CLI[1]}
    package["scripts"] = {"check": f"node --check {CLI[1]}"}
    package["files"] = PACKAGE_FILES
    out["package.json"] = (json.dumps(package, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    for path in sorted(OVERLAY.rglob("*")):
        if path.is_file():
            out[path.relative_to(OVERLAY).as_posix()] = path.read_bytes()
    manifest = json.loads(text(OVERLAY / ".claude-plugin/plugin.json"))
    manifest["version"] = package["version"]
    out[".claude-plugin/plugin.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return out


def build(destination: Path) -> dict:
    files = members()
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Stored, like the native package, so the bytes do not depend on the zlib version.
    with zipfile.ZipFile(destination, mode="x", compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = (0o755 if name == CLI[1] else 0o644) << 16
            archive.writestr(info, files[name])
    return {"version": json.loads(files[".claude-plugin/plugin.json"])["version"], "files": len(files),
            "path": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(build(parser.parse_args().out)))
