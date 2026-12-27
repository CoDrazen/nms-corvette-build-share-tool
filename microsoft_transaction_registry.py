"""Persistent per-save transaction reservations for Microsoft save writes.

This is an application-level lock, not a lock against Xbox or other editors.
The registry must live outside any user-selected workspace so a restart can
find pending backups even if the workspace setting changes.
"""

import hashlib
import json
import os
from pathlib import Path

import microsoft_save_safety as safety


def _key(source):
    canonical = os.path.normcase(str(safety._native_path(source)))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _registry_root(root, create=False):
    root = safety._native_path(root)
    safety._check_ancestors(root)
    if create:
        root.mkdir(parents=True, exist_ok=True)
    if root.exists():
        safety._check_path(root)
        if not root.is_dir():
            raise safety.SaveSafetyError("Microsoft transaction registry is not a folder")
    return root


def _record_path(root, source):
    return root / ("transaction-" + _key(source) + ".json")


def _read_record(path):
    safety._check_path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (data["format"] != 1 or not isinstance(data["source"], str)
                or not isinstance(data["backup"], str) or not os.path.isabs(data["source"])
                or not os.path.isabs(data["backup"]) or not isinstance(data["owner_pid"], int)
                or isinstance(data["owner_pid"], bool) or data["owner_pid"] <= 0):
            raise ValueError("Invalid transaction record")
        if path.name != "transaction-" + _key(data["source"]) + ".json":
            raise ValueError("Transaction record does not match its source")
        return data
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise safety.SaveSafetyError("Cannot inspect a Microsoft transaction record") from exc


def reserve(registry_root, source, backup):
    """Atomically reserve a source before writing its transaction journal."""
    root = _registry_root(registry_root, create=True)
    source, backup = safety._native_path(source), safety._native_path(backup)
    safety._load_backup(backup, source)
    path = _record_path(root, source)
    record = {"format": 1, "source": str(source), "backup": str(backup), "owner_pid": os.getpid()}
    payload = json.dumps(record, sort_keys=True).encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError as exc:
        raise safety.SaveSafetyError("A Microsoft transaction is already pending for this save") from exc
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return path


def list_records(registry_root):
    """Return records for startup inspection; malformed records fail closed."""
    root = _registry_root(registry_root)
    if not root.exists():
        return []
    return [_read_record(path) for path in sorted(root.glob("transaction-*.json"))]


def release(registry_root, source, backup):
    """Release only the matching reservation, and only after its journal is gone."""
    root = _registry_root(registry_root)
    source, backup = safety._native_path(source), safety._native_path(backup)
    path = _record_path(root, source)
    record = _read_record(path)
    if (os.path.normcase(record["source"]) != os.path.normcase(str(source)) or
            os.path.normcase(record["backup"]) != os.path.normcase(str(backup))):
        raise safety.SaveSafetyError("Microsoft transaction reservation does not match")
    journal = backup / "transaction.json"
    if journal.exists() or journal.is_symlink():
        raise safety.SaveSafetyError("Microsoft transaction still requires recovery")
    path.unlink()


def _owner_alive(pid):
    """Unknown process status is treated as active, including reused PIDs."""
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        kernel.GetExitCodeProcess.restype = ctypes.c_int
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87
        try:
            code = ctypes.c_ulong()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True


def recover_registered(registry_root, source, backup, safety_check, allow_own_process=False):
    """Recover a journal, or clear a reservation created before journaling."""
    root = _registry_root(registry_root)
    source, backup = safety._native_path(source), safety._native_path(backup)
    record = _read_record(_record_path(root, source))
    if not (allow_own_process and record["owner_pid"] == os.getpid()) and _owner_alive(record["owner_pid"]):
        raise safety.SaveSafetyError("The app instance that started this transaction is still running")
    if os.path.normcase(record["backup"]) != os.path.normcase(str(backup)):
        raise safety.SaveSafetyError("Microsoft recovery backup does not match")
    safety._load_backup(backup, source)
    journal = backup / "transaction.json"
    if journal.exists() or journal.is_symlink():
        safety.recover(source, backup, safety_check)
    release(root, source, backup)
