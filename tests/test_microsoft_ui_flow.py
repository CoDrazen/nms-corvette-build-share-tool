import copy
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer as app


class ImmediateThread:
    def __init__(self, target, daemon):
        self.target = target

    def start(self):
        self.target()


class MicrosoftUiFlowTests(unittest.TestCase):
    def setUp(self):
        self.tab = mock.Mock()
        self.tab._selected_slot = {"both": True}
        self.tab._microsoft_snapshot = {"wgs/account/containers.index": "old"}
        self.tab.ship_bases = [{"Objects": [{"id": "old"}]}]
        self.tab.last_loaded_root = {
            "BaseContext": {"PlayerStateData": {"PersistentPlayerBases": self.tab.ship_bases}},
            "unrelated": {"value": 42},
        }
        self.tab.import_work_dir = "work"
        self.tab.backups_dir = "backups"
        self.tab.root_app._critical_microsoft_write = False
        self.tab.after.side_effect = lambda delay, callback: callback()
        self.pair = mock.Mock(root="root", account="account", subtrees=["wgs/account", "xgs/account"])

    def test_microsoft_flow_passes_verified_output_to_transaction(self):
        original = copy.deepcopy(self.tab.last_loaded_root)
        target = {"wgs/account/containers.index": "new"}
        with mock.patch.object(app, "resolve_pending_microsoft_transactions", return_value=True), \
             mock.patch.object(app, "require_game_stopped"), \
             mock.patch.object(app.microsoft_backend, "resolve_pair", return_value=self.pair), \
             mock.patch.object(app.microsoft_safety, "verified_backup", return_value="backup"), \
             mock.patch.object(app.microsoft_backend, "prepare_import", return_value=("stage", "prepared", target)) as prepare, \
             mock.patch.object(app.microsoft_backend, "discard_stage") as cleanup, \
             mock.patch.object(app.microsoft_safety, "apply_prepared") as apply, \
             mock.patch.object(app, "microsoft_helper", return_value="helper"), \
             mock.patch.object(app.threading, "Thread", ImmediateThread), \
             mock.patch.object(app.messagebox, "showinfo"):
            app.ImportTab._import_microsoft(self.tab, "folder", 2, 0, [{"id": "new"}])
        staged_root = prepare.call_args.args[2]
        self.assertEqual(staged_root["BaseContext"]["PlayerStateData"]["PersistentPlayerBases"][0]["Objects"],
                         [{"id": "new"}])
        self.assertEqual(staged_root["unrelated"], {"value": 42})
        self.assertEqual(self.tab.last_loaded_root, original)
        self.assertEqual(apply.call_args.args[3], ["wgs/account/containers.index"])
        self.assertEqual(apply.call_args.args[-1], target)
        cleanup.assert_called_once_with("stage", "work")
        self.assertFalse(self.tab.root_app._critical_microsoft_write)

    def test_staging_failure_never_calls_live_transaction(self):
        with mock.patch.object(app, "resolve_pending_microsoft_transactions", return_value=True), \
             mock.patch.object(app, "require_game_stopped"), \
             mock.patch.object(app.microsoft_backend, "resolve_pair", return_value=self.pair), \
             mock.patch.object(app.microsoft_safety, "verified_backup", return_value="backup"), \
             mock.patch.object(app.microsoft_backend, "prepare_import", side_effect=RuntimeError("stale")), \
             mock.patch.object(app.microsoft_safety, "apply_prepared") as apply, \
             mock.patch.object(app, "microsoft_helper", return_value="helper"), \
             mock.patch.object(app.threading, "Thread", ImmediateThread), \
             mock.patch.object(app.messagebox, "showerror") as error:
            app.ImportTab._import_microsoft(self.tab, "folder", 2, 0, [{"id": "new"}])
        apply.assert_not_called()
        error.assert_called_once()
        self.assertFalse(self.tab.root_app._critical_microsoft_write)

    def test_incomplete_slot_is_blocked(self):
        self.tab._selected_slot = {"both": False}
        with mock.patch.object(app.messagebox, "showerror") as error, \
             mock.patch.object(app.microsoft_safety, "verified_backup") as backup:
            app.ImportTab._import_microsoft(self.tab, "folder", 2, 0, [{}])
        error.assert_called_once()
        backup.assert_not_called()

    def test_recovery_does_not_interrupt_another_live_app_instance(self):
        parent = SimpleNamespace(_critical_microsoft_write=False)
        record = {"owner_pid": os.getpid() + 1, "source": "source", "backup": "backup"}
        with mock.patch.object(app.microsoft_registry, "list_records", return_value=[record]), \
             mock.patch.object(app.microsoft_registry, "_owner_alive", return_value=True), \
             mock.patch.object(app.microsoft_registry, "recover_registered") as recover, \
             mock.patch.object(app.messagebox, "showwarning"):
            self.assertFalse(app.resolve_pending_microsoft_transactions(parent))
        recover.assert_not_called()

    def test_recovery_waits_while_this_window_is_writing(self):
        parent = SimpleNamespace(_critical_microsoft_write=True)
        with mock.patch.object(app.microsoft_registry, "list_records") as records:
            self.assertFalse(app.resolve_pending_microsoft_transactions(parent))
        records.assert_not_called()


if __name__ == "__main__":
    unittest.main()
