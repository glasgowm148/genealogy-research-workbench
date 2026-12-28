"""Check the two release archives against tracked inputs without extracting them."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import tarfile
import tomllib
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "genealogy_research_workbench"


def check_files(kind, paths, expected, metadata):
    files = set(paths)
    if len(paths) != len(files):
        raise ValueError(f"{kind} contains duplicate paths")
    unexpected = files - expected - metadata
    if unexpected:
        # A private filename may itself be sensitive. Keep it out of CI logs.
        raise ValueError(f"{kind} contains {len(unexpected)} unexpected files")
    if missing := expected - files:
        raise ValueError(f"{kind} is missing {', '.join(sorted(missing)[:5])}")
    print(f"Verified {len(expected)} tracked files in the {kind}")


def check(dist: Path):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    stem = f"{PACKAGE}-{version}"
    tracked = set(subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z"], text=True, timeout=30
    ).split("\0"))
    package = {p for p in tracked if p.startswith("src/genealogy/")}
    source = package | {p for p in tracked if p.startswith(("examples/", "docs/", "tests/", "tools/"))}
    source.update({"AGENTS.md", "LICENSE", "Makefile", "NOTICES.md", "README.md", "CHANGELOG.md",
                   ".gitignore", "MANIFEST.in", "pyproject.toml"})
    with tarfile.open(dist / (stem + ".tar.gz")) as tar:
        files = []
        for member in tar:
            if member.isdir():
                continue
            if not member.isfile() or not member.name.startswith(stem + "/"):
                raise ValueError("Invalid source distribution member")
            files.append(member.name.removeprefix(stem + "/"))
    metadata = {"PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt", "requires.txt", "top_level.txt"}
    check_files("source archive", files, source, {"PKG-INFO", "setup.cfg"} |
                {f"src/{PACKAGE}.egg-info/{name}" for name in metadata})

    with zipfile.ZipFile(dist / (stem + "-py3-none-any.whl")) as wheel:
        if wheel.testzip():
            raise ValueError("Damaged wheel")
        metadata = {"licenses/LICENSE", "licenses/NOTICES.md", "METADATA", "WHEEL",
                    "entry_points.txt", "top_level.txt", "RECORD"}
        check_files("wheel", wheel.namelist(), {p.removeprefix("src/") for p in package},
                    {f"{stem}.dist-info/{name}" for name in metadata})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    check(parser.parse_args().dist)
