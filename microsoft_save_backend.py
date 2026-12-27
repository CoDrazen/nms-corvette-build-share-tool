"""Native Microsoft save discovery for the staged integration work.

This module does not write saves. Live import remains disabled until the
converter, backup/recovery, and user-interface paths are connected and tested.
"""

from dataclasses import dataclass
import copy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import microsoft_save_safety as safety
from microsoft_wgs_index import parse_index, preserve_unedited_entries


@dataclass(frozen=True)
class MicrosoftPair:
    root: Path
    account: str
    xgs: Path
    wgs: Path

    @property
    def subtrees(self):
        return [f"xgs/{self.account}", f"wgs/{self.account}"]


def resolve_pair(folder):
    """Resolve an account under sibling xgs/ and wgs/ directories, fail closed."""
    selected = safety._native_path(folder)
    safety._check_ancestors(selected)
    if not selected.is_dir():
        raise safety.SaveSafetyError("Microsoft save folder does not exist")
    kind = selected.parent.name.casefold()
    if kind not in ("xgs", "wgs"):
        raise safety.SaveSafetyError("Select a Microsoft XGS or WGS account folder")
    account = selected.name
    if not re.fullmatch(r"[A-Za-z0-9_-]+", account):
        raise safety.SaveSafetyError("Unsupported Microsoft account folder name")
    root = selected.parent.parent
    pair = MicrosoftPair(root=root, account=account, xgs=root / "xgs" / account,
                         wgs=root / "wgs" / account)
    for path in (pair.xgs, pair.wgs):
        safety._check_ancestors(path)
        if not path.is_dir():
            raise safety.SaveSafetyError("Matching XGS and WGS account folders are required")
    index = pair.wgs / "containers.index"
    if not index.is_file():
        raise safety.SaveSafetyError("WGS index is missing")
    safety._check_path(index)
    return pair


def list_slots(pair):
    """List indexed slots; payload equivalence must be checked before use."""
    index = parse_index((pair.wgs / "containers.index").read_bytes())
    slots = {}
    for name in index["entries"]:
        match = re.fullmatch(r"Slot([1-9]\d*)(Auto|Manual)", name)
        if not match:
            continue
        number = int(match.group(1))
        if number > 4096:
            raise safety.SaveSafetyError("Unsupported Microsoft save slot number")
        slots.setdefault(number, {})[match.group(2)] = name
    result = []
    for number, entries in slots.items():
        auto, manual = f"Slot{number}Auto", f"Slot{number}Manual"
        complete = all(name in index["entries"] and
                       all((pair.xgs / name / part).is_file() for part in ("data", "meta"))
                       for name in (auto, manual))
        result.append({"slot": number, "auto_file": auto, "restore_file": manual, "both": complete})
    return sorted(result, key=lambda item: (not item["both"], item["slot"]))


class MicrosoftHelper:
    """Subprocess adapter; callers must use a packaged or explicitly supplied helper."""

    def __init__(self, command, env=None):
        if not command:
            raise safety.SaveSafetyError("Microsoft save helper is missing")
        self.command = list(command)
        self.env = env

    def _run(self, args, input_text=None):
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(self.command + args, input=input_text, text=True,
                                encoding="utf-8", errors="strict", capture_output=True,
                                timeout=180, env=self.env, **kwargs)
        if result.returncode:
            raise safety.SaveSafetyError("Microsoft save helper failed: " + result.stderr.strip())
        return result.stdout

    def read(self, wgs, index):
        value = json.loads(self._run(["read", str(wgs), str(index)]))
        if not isinstance(value, dict):
            raise safety.SaveSafetyError("Microsoft converter returned invalid save data")
        return value

    def describe(self, wgs, index):
        info = json.loads(self._run(["describe", str(wgs), str(index)]))
        if info.get("collection_index") != index:
            raise safety.SaveSafetyError("Microsoft converter returned the wrong slot")
        result = {}
        root = safety._native_path(wgs)
        for key in ("data", "meta"):
            value = info.get(key)
            if not isinstance(value, str) or not value:
                raise safety.SaveSafetyError("Microsoft converter returned an invalid payload path")
            path = safety._native_path(root / value)
            try:
                path.relative_to(root)
            except ValueError as exc:
                raise safety.SaveSafetyError("Microsoft payload is outside its account folder") from exc
            safety._check_ancestors(path)
            if not path.is_file():
                raise safety.SaveSafetyError("Microsoft payload is missing")
            result[key] = path
        return result

    def write_restore(self, wgs, index, base_index, root):
        self._run(["write-restore", str(wgs), str(index), str(base_index)],
                  json.dumps(root, ensure_ascii=True))


def _pair_from_root(root, account):
    return MicrosoftPair(root=root, account=account, xgs=root / "xgs" / account,
                         wgs=root / "wgs" / account)


def _matching_payloads(pair, helper, slot, collection_index, index):
    paths = helper.describe(pair.wgs, collection_index)
    for key in ("data", "meta"):
        xgs = pair.xgs / slot / key
        safety._check_ancestors(xgs)
        if not xgs.is_file() or safety._digest(xgs) != safety._digest(paths[key]):
            raise safety.SaveSafetyError(f"Microsoft {slot} XGS/WGS payloads differ")
    if sum(paths[key].stat().st_size for key in ("data", "meta")) != index["entries"][slot]["size"]:
        raise safety.SaveSafetyError(f"Microsoft {slot} indexed size does not match")
    return paths


def prepare_import(pair, slot_number, modified_restore, base_index, helper, staging_parent,
                   expected_snapshot):
    """Build and verify a private paired output. Never writes the source save."""
    if not isinstance(slot_number, int) or slot_number < 1 or not isinstance(base_index, int) or base_index < 0:
        raise safety.SaveSafetyError("Invalid Microsoft slot or Corvette index")
    if not isinstance(modified_restore, dict):
        raise safety.SaveSafetyError("Invalid modified restore point")
    staging_parent = safety._native_path(staging_parent)
    safety._check_ancestors(staging_parent)
    source_real, stage_real = os.path.realpath(pair.root), os.path.realpath(staging_parent)
    try:
        common = os.path.commonpath([source_real, stage_real])
    except ValueError:
        common = ""
    if os.path.normcase(common) in (os.path.normcase(source_real), os.path.normcase(stage_real)):
        raise safety.SaveSafetyError("Microsoft staging must not overlap the save folder")
    if safety.snapshot(pair.root, pair.subtrees) != expected_snapshot:
        raise safety.SaveSafetyError("Microsoft save changed after it was loaded")
    staging_parent.mkdir(parents=True, exist_ok=True)
    stage = safety._native_path(tempfile.mkdtemp(prefix="nms-ms-", dir=staging_parent))
    try:
        return _prepare_import_stage(pair, slot_number, modified_restore, base_index, helper, expected_snapshot, stage)
    except Exception as error:
        try:
            discard_stage(stage, staging_parent)
        except Exception as cleanup_error:
            raise safety.SaveSafetyError(f"{error}\nStaging files remain at {stage}: {cleanup_error}") from error
        raise


def _prepare_import_stage(pair, slot_number, modified_restore, base_index, helper, expected_snapshot, stage):
    scratch, output = stage / "scratch", stage / "prepared"
    scratch.mkdir()
    output.mkdir()
    for container in pair.subtrees:
        relative = safety._relative_path(container)
        for dest in (scratch, output):
            (dest / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(pair.root / relative, dest / relative, copy_function=shutil.copy2)
    if (safety.snapshot(pair.root, pair.subtrees) != expected_snapshot or
            safety.snapshot(scratch, pair.subtrees) != expected_snapshot or
            safety.snapshot(output, pair.subtrees) != expected_snapshot):
        raise safety.SaveSafetyError("Microsoft save changed while staging")
    (scratch / ".nms-microsoft-staging").write_bytes(b"staging only\n")
    scratch_pair, out_pair = _pair_from_root(scratch, pair.account), _pair_from_root(output, pair.account)
    before_bytes = (scratch_pair.wgs / "containers.index").read_bytes()
    old_index = parse_index(before_bytes)
    names = (f"Slot{slot_number}Auto", f"Slot{slot_number}Manual")
    indices = ((slot_number - 1) * 2, (slot_number - 1) * 2 + 1)
    if old_index["flags"] != 3 or any(name not in old_index["entries"] or
                                       old_index["entries"][name]["state"] != 1 or
                                       not old_index["entries"][name]["etag"] for name in names):
        raise safety.SaveSafetyError("Microsoft saves must be fully synchronized before import")
    for name, index in zip(names, indices):
        _matching_payloads(scratch_pair, helper, name, index, old_index)
    original = helper.read(scratch_pair.wgs, indices[1])
    try:
        original_base = original["BaseContext"]["PlayerStateData"]["PersistentPlayerBases"][base_index]
        modified_base = modified_restore["BaseContext"]["PlayerStateData"]["PersistentPlayerBases"][base_index]
        objects = modified_base["Objects"]
        if (original_base["BaseType"]["PersistentBaseTypes"] != "PlayerShipBase" or
                modified_base["BaseType"]["PersistentBaseTypes"] != "PlayerShipBase" or
                not isinstance(original_base["Objects"], list) or not isinstance(objects, list) or
                any(not isinstance(item, dict) for item in objects)):
            raise ValueError("Invalid Corvette build")
        comparison = copy.deepcopy(modified_restore)
        comparison["BaseContext"]["PlayerStateData"]["PersistentPlayerBases"][base_index]["Objects"] = original_base["Objects"]
        if comparison != original:
            raise ValueError("The prepared restore point changes data outside the selected build")
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise safety.SaveSafetyError(f"Invalid Microsoft restore-point change: {error}") from error
    before_scratch = safety.snapshot(scratch, pair.subtrees)
    for index in indices:
        helper.write_restore(scratch_pair.wgs, index, base_index, modified_restore)
    new_bytes = (scratch_pair.wgs / "containers.index").read_bytes()
    corrected = preserve_unedited_entries(before_bytes, new_bytes, set(names))
    new_index = parse_index(corrected)
    folders = {new_index["entries"][name]["directory"] for name in names}
    if len(folders) != 2:
        raise safety.SaveSafetyError("Microsoft save slots share a WGS container")
    after_scratch = safety.snapshot(scratch, pair.subtrees)
    for rel in set(before_scratch) | set(after_scratch):
        if before_scratch.get(rel) == after_scratch.get(rel):
            continue
        parts = Path(rel).parts
        if not (len(parts) >= 3 and parts[0] == "wgs" and parts[1] == pair.account and
                (parts[2] == "containers.index" or parts[2] in folders)):
            raise safety.SaveSafetyError("Microsoft converter modified an unrelated file")
    for folder in folders:
        for item in (scratch_pair.wgs / folder).iterdir():
            safety._check_path(item)
            if not item.is_file():
                raise safety.SaveSafetyError("Unexpected Microsoft container entry")
            destination = out_pair.wgs / folder / item.name
            if destination.exists():
                if safety._digest(destination) != safety._digest(item):
                    raise safety.SaveSafetyError("Existing Microsoft payload changed in place")
            else:
                shutil.copyfile(item, destination)
    (out_pair.wgs / "containers.index").write_bytes(corrected)
    for name, index in zip(names, indices):
        source = helper.describe(scratch_pair.wgs, index)
        destination = helper.describe(out_pair.wgs, index)
        for key in ("data", "meta"):
            if safety._digest(source[key]) != safety._digest(destination[key]):
                raise safety.SaveSafetyError("Prepared Microsoft WGS payload differs")
            shutil.copyfile(destination[key], out_pair.xgs / name / key)
        _matching_payloads(out_pair, helper, name, index, new_index)
    output_snapshot = safety.snapshot(output, pair.subtrees)
    for index in indices:
        if helper.read(out_pair.wgs, index) != modified_restore:
            raise safety.SaveSafetyError("Prepared Microsoft save differs from restore point")
    if safety.snapshot(output, pair.subtrees) != output_snapshot:
        raise safety.SaveSafetyError("Prepared Microsoft save changed during verification")
    if safety.snapshot(pair.root, pair.subtrees) != expected_snapshot:
        raise safety.SaveSafetyError("Microsoft save changed during preparation")
    return stage, output, output_snapshot


def discard_stage(stage, staging_parent):
    """Remove only a staging directory created directly inside the given work folder."""
    stage, parent = safety._native_path(stage), safety._native_path(staging_parent)
    if stage.parent != parent or not stage.name.startswith("nms-ms-") or not stage.is_dir():
        raise safety.SaveSafetyError("Refusing to remove an unexpected staging folder")
    safety._check_ancestors(stage)
    safety.snapshot(stage)
    shutil.rmtree(stage)
