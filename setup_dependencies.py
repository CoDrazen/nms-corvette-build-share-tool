"""Install the separately distributed, version-pinned beta dependencies."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import sys
import tarfile
import tempfile
import zipfile


PACKAGES = {
    "Windows": {
        "archive": "NMS-CBST_v1.1.0-beta-dependencies-windows-x86_64.zip",
        "sha256": "6576f77750a86e3c6948b53280ce2460a98f2b42cbd9cb2c1205a5496b231f0c",
        "files": ("libNOM.io.cli.exe", "MicrosoftSaveHelper.exe"),
    },
    "Linux": {
        "archive": "NMS-CBST_v1.1.0-beta-dependencies-linux-x86_64.tar.gz",
        "sha256": "a0881086331bb8df83747e83d0ed9dfd80e3bba5108aec511cb964e60c774005",
        "files": (
            "libNOM.io.cli.linux-x64", "MicrosoftSaveHelper", "icu/LICENSE.txt",
            "icu/README.md", "icu/libicudata.so.70.1", "icu/libicui18n.so.70.1",
            "icu/libicuuc.so.70.1",
        ),
        "links": {
            "icu/libicudata.so.70": "libicudata.so.70.1",
            "icu/libicui18n.so.70": "libicui18n.so.70.1",
            "icu/libicuuc.so.70": "libicuuc.so.70.1",
        },
    },
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def install_dependencies(archive: Path, root: Path, system: str, machine: str) -> Path:
    if system not in PACKAGES or machine.lower() not in ("x86_64", "amd64"):
        raise ValueError("This beta supports dependency packages for Windows or Linux x86-64 only.")
    package = PACKAGES[system]
    if not archive.is_file():
        raise ValueError(f"Dependency archive not found: {archive}")
    if file_sha256(archive) != package["sha256"]:
        raise ValueError(f"The archive checksum does not match {package['archive']}.")

    base = root / "libNOM"
    if base.is_symlink() or (base.exists() and not base.is_dir()):
        raise ValueError(f"Expected a normal directory, not a link or file: {base}")
    target = base / system
    if os.path.lexists(target):
        raise ValueError(f"{target} already exists; back it up or move it before installing.")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".nms-dependencies-", dir=base) as temporary:
        staged = Path(temporary) / system
        staged.mkdir()
        if system == "Windows":
            with zipfile.ZipFile(archive) as data:
                for name in package["files"]:
                    entry = data.getinfo(f"libNOM/{system}/{name}")
                    if entry.is_dir():
                        raise ValueError(f"Expected a file in the archive: {name}")
                    with data.open(entry) as source, (staged / name).open("xb") as destination:
                        shutil.copyfileobj(source, destination)
        else:
            with tarfile.open(archive, "r:gz") as data:
                for name in package["files"]:
                    entry = data.getmember(f"libNOM/{system}/{name}")
                    if not entry.isfile():
                        raise ValueError(f"Expected a regular file in the archive: {name}")
                    destination_path = staged / name
                    destination_path.parent.mkdir(parents=True, exist_ok=True)
                    source = data.extractfile(entry)
                    if source is None:
                        raise ValueError(f"Could not read archive entry: {name}")
                    with source, destination_path.open("xb") as destination:
                        shutil.copyfileobj(source, destination)
                    destination_path.chmod(0o755 if "/" not in name else 0o644)
                for name, expected_target in package["links"].items():
                    entry = data.getmember(f"libNOM/{system}/{name}")
                    if not entry.issym() or entry.linkname != expected_target:
                        raise ValueError(f"Unexpected ICU symbolic link in archive: {name}")
                    (staged / name).symlink_to(expected_target)
        if os.path.lexists(target):
            raise ValueError(f"{target} appeared during setup; nothing was replaced.")
        os.rename(staged, target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="the matching downloaded dependency archive")
    args = parser.parse_args()
    try:
        installed = install_dependencies(args.archive, Path(__file__).resolve().parent,
                                         platform.system(), platform.machine())
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f"Dependency setup failed: {error}", file=sys.stderr)
        return 1
    print(f"Dependencies installed in: {installed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
