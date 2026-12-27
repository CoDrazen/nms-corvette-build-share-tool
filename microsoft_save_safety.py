"""Fail-closed backup and recovery primitives for Microsoft save experiments.

These helpers are not connected to the UI. They do not coordinate with Xbox
cloud synchronization; callers must establish that the game is stopped and
that the source and prepared files are the intended paired save containers.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import uuid


class SaveSafetyError(RuntimeError):
    pass


def _native_path(path):
    value = os.path.abspath(path)
    if os.name == "nt" and not value.startswith("\\\\?\\"):
        if value.startswith("\\\\"):
            value = "\\\\?\\UNC\\" + value[2:]
        else:
            value = "\\\\?\\" + value
    return Path(value)


def _check_path(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise SaveSafetyError("Linked files and folders are not supported")
    if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
        raise SaveSafetyError("Hard-linked save files are not supported")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise SaveSafetyError("Unexpected entry in save folder")


def _check_ancestors(path):
    for parent in reversed((path, *path.parents)):
        if parent.exists() or parent.is_symlink():
            _check_path(parent)


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot(root, subtrees=None):
    """Return the hashes of all regular files, rejecting links and special files."""
    root = _native_path(root)
    _check_ancestors(root)
    if not root.is_dir():
        raise SaveSafetyError("Save folder does not exist")
    files = {}
    starts = [root] if subtrees is None else [root / _relative_path(value) for value in subtrees]
    for start in starts:
        _check_ancestors(start)
        if not start.is_dir():
            raise SaveSafetyError("A required save container is missing")
        for current, dirs, names in os.walk(start, followlinks=False):
            parent = Path(current)
            for name in dirs + names:
                path = parent / name
                _check_path(path)
                if path.is_file():
                    rel = path.relative_to(root).as_posix()
                    if rel in files:
                        raise SaveSafetyError("Overlapping save containers are not supported")
                    files[rel] = _digest(path)
    return files


def _relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise SaveSafetyError("Invalid transaction path")
    parts = value.split("/")
    if any(part in ("", ".", "..") or ":" in part for part in parts):
        raise SaveSafetyError("Invalid transaction path")
    return Path(*parts)


def _write_durable(path, content, create_only=False):
    fd, name = tempfile.mkstemp(prefix=".nms-save-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if create_only:
            if os.name == "nt":
                os.rename(name, path)
            else:
                os.link(name, path)
                os.unlink(name)
        else:
            os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def pending_recoveries(backup_parent, source):
    """Find incomplete transactions for this source in a known backup root."""
    parent = _native_path(backup_parent)
    source = _native_path(source)
    _check_ancestors(parent)
    if not parent.exists():
        return []
    if not parent.is_dir():
        raise SaveSafetyError("Backup root is not a folder")
    pending = []
    for candidate in parent.glob("microsoft-backup-*"):
        _check_path(candidate)
        if not candidate.is_dir():
            raise SaveSafetyError("Invalid backup entry")
        journal = candidate / "transaction.json"
        if not journal.exists() and not journal.is_symlink():
            continue
        _check_path(journal)
        try:
            data = json.loads(journal.read_text(encoding="utf-8"))
            if data["format"] != 1 or not isinstance(data["source"], str):
                raise ValueError("Invalid transaction")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise SaveSafetyError("Cannot inspect a pending Microsoft transaction") from exc
        if os.path.normcase(data["source"]) == os.path.normcase(str(source)):
            pending.append(candidate)
    return pending


def verified_backup(source, backup_parent, subtrees=None):
    """Copy a complete source tree and confirm that neither tree changed."""
    source = _native_path(source)
    backup_parent = _native_path(backup_parent)
    _check_ancestors(backup_parent)
    source_real = os.path.realpath(source)
    parent_real = os.path.realpath(backup_parent)
    try:
        common = os.path.commonpath([source_real, parent_real])
    except ValueError:
        common = ""
    if os.path.normcase(common) in (os.path.normcase(source_real), os.path.normcase(parent_real)):
        raise SaveSafetyError("Backup must not overlap the save folder")
    if pending_recoveries(backup_parent, source):
        raise SaveSafetyError("A pending Microsoft transaction must be recovered first")
    if subtrees is not None and (not isinstance(subtrees, (list, tuple)) or not subtrees):
        raise SaveSafetyError("Invalid save container list")
    before = snapshot(source, subtrees)
    if not before:
        raise SaveSafetyError("Refusing to back up an empty save folder")
    backup_parent.mkdir(parents=True, exist_ok=True)
    backup = backup_parent / ("microsoft-backup-" + uuid.uuid4().hex)
    backup.mkdir()
    tree = backup / "files"
    if subtrees is None:
        shutil.copytree(source, tree, copy_function=shutil.copy2)
    else:
        tree.mkdir()
        for value in subtrees:
            rel = _relative_path(value)
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source / rel, tree / rel, copy_function=shutil.copy2)
    if snapshot(tree, subtrees) != before or snapshot(source, subtrees) != before:
        raise SaveSafetyError(f"Save changed or backup verification failed; incomplete backup: {backup}")
    manifest = {"format": 1, "source": str(source), "subtrees": subtrees, "files": before}
    _write_durable(backup / "backup.json", json.dumps(manifest, sort_keys=True).encode("utf-8"))
    return backup


def _load_backup(backup, source):
    backup = _native_path(backup)
    _check_ancestors(backup)
    try:
        data = json.loads((backup / "backup.json").read_text(encoding="utf-8"))
        files = data["files"]
        if (data["format"] != 1 or data["source"] != str(source)
                or not isinstance(files, dict) or not files):
            raise ValueError("Invalid manifest")
        for path, digest in files.items():
            _relative_path(path)
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("Invalid digest")
        subtrees = data["subtrees"]
        if subtrees is not None and (not isinstance(subtrees, list) or not subtrees):
            raise ValueError("Invalid backup subtrees")
        for subtree in subtrees or ():
            _relative_path(subtree)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SaveSafetyError("Invalid or missing backup manifest") from exc
    if snapshot(backup / "files", subtrees) != files:
        raise SaveSafetyError("Backup files do not match their manifest")
    return backup, files, subtrees


def recover(source, backup, safety_check):
    """Rollback a pending transaction, without overwriting external changes."""
    if not callable(safety_check):
        raise SaveSafetyError("A game and concurrency safety check is required")
    source = _native_path(source)
    backup, files, subtrees = _load_backup(backup, source)
    journal_path = backup / "transaction.json"
    try:
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        if journal["format"] != 1 or journal["source"] != str(source):
            raise ValueError("Wrong transaction source")
        operations = journal["operations"]
        if (not isinstance(operations, list) or not operations or
                any(not isinstance(item, dict) for item in operations)):
            raise ValueError("Missing transaction operations")
        names = []
        for item in operations:
            name = item["path"]
            _relative_path(name)
            if subtrees is not None and not any(name.startswith(subtree + "/") for subtree in subtrees):
                raise ValueError("Transaction path is outside the backed-up containers")
            if not isinstance(item["new"], str) or not re.fullmatch(r"[0-9a-f]{64}", item["new"]):
                raise ValueError("Invalid transaction digest")
            names.append(name)
        if len(set(names)) != len(names):
            raise ValueError("Duplicate transaction paths")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SaveSafetyError("Invalid or missing transaction journal") from exc
    def inspect(item):
        rel = _relative_path(item["path"])
        path = source / rel
        _check_ancestors(path.parent)
        old = files.get(item["path"])
        if not path.exists():
            if path.is_symlink() or old is not None:
                raise SaveSafetyError("An original file is missing or linked")
            return rel, path, old, False
        _check_path(path)
        current = _digest(path)
        if old is not None and current == old:
            return rel, path, old, False
        if current != item["new"]:
            raise SaveSafetyError("File changed externally; manual recovery required")
        return rel, path, old, True

    try:
        # Do not begin rollback if any affected file has already changed externally.
        for item in reversed(operations):
            safety_check()
            inspect(item)
        for item in reversed(operations):
            safety_check()
            rel, path, old, changed = inspect(item)
            if not changed:
                continue
            if old is None:
                path.unlink()
            else:
                _write_durable(path, (backup / "files" / rel).read_bytes())
                if _digest(path) != old:
                    raise SaveSafetyError("Restored file verification failed")
    except (OSError, KeyError, TypeError, SaveSafetyError, RuntimeError) as exc:
        raise SaveSafetyError(f"Recovery incomplete; preserve the backup: {exc}") from exc
    journal_path.unlink()


def apply_prepared(source, prepared, backup, paths, last, safety_check, registry_root, expected_target):
    """Apply only listed additions/replacements; restore them if a write fails.

    This cannot make a multi-file update atomic or prevent external cloud writes.
    A remaining transaction journal must be recovered before another attempt.
    """
    source, prepared = _native_path(source), _native_path(prepared)
    backup, before, subtrees = _load_backup(backup, source)
    if (backup / "transaction.json").exists():
        raise SaveSafetyError("A pending transaction requires recovery")
    if not callable(safety_check):
        raise SaveSafetyError("A game and concurrency safety check is required")
    if not paths or len(set(paths)) != len(paths) or last not in paths:
        raise SaveSafetyError("Invalid transaction plan")
    ordered = [p for p in paths if p != last] + [last]
    for rel in ordered:
        _relative_path(rel)
    target = snapshot(prepared, subtrees)
    if target != expected_target:
        raise SaveSafetyError("Prepared save changed after verification")
    expected_changes = {p for p in set(before) | set(target) if before.get(p) != target.get(p)}
    if expected_changes != set(ordered) or any(p not in target for p in ordered):
        raise SaveSafetyError("Prepared changes do not match the transaction plan")
    safety_check()
    if snapshot(source, subtrees) != before:
        raise SaveSafetyError("Live save changed after backup")
    journal = {"format": 1, "source": str(source), "operations": [
        {"path": rel, "new": target[rel]} for rel in ordered]}
    journal_path = backup / "transaction.json"
    import microsoft_transaction_registry as registry
    registry.reserve(registry_root, source, backup)
    try:
        _write_durable(journal_path, json.dumps(journal, sort_keys=True).encode("utf-8"))
        for rel in ordered:
            safety_check()
            path = source / _relative_path(rel)
            _check_ancestors(path.parent)
            if not path.parent.is_dir():
                raise SaveSafetyError("Missing destination directory")
            if path.exists():
                _check_path(path)
                if rel not in before or _digest(path) != before[rel]:
                    raise SaveSafetyError("A live save file changed during import")
            elif rel in before:
                raise SaveSafetyError("A live save file disappeared during import")
            payload = (prepared / _relative_path(rel)).read_bytes()
            if hashlib.sha256(payload).hexdigest() != target[rel]:
                raise SaveSafetyError("Prepared save changed during import")
            _write_durable(path, payload, create_only=rel not in before)
            if _digest(path) != target[rel]:
                raise SaveSafetyError("Written save file failed verification")
        if snapshot(source, subtrees) != target:
            raise SaveSafetyError("Final save verification failed")
    except BaseException as exc:
        if not journal_path.exists() and not journal_path.is_symlink():
            registry.release(registry_root, source, backup)
            raise
        try:
            recover(source, backup, safety_check)
        except (OSError, SaveSafetyError) as recovery_error:
            raise SaveSafetyError(f"Import failed and recovery is incomplete: {recovery_error}") from exc
        registry.release(registry_root, source, backup)
        raise
    journal_path.unlink()
    registry.release(registry_root, source, backup)
