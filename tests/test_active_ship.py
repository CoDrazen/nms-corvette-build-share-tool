from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


def ship(filename, seed="0x1234"):
    return {"Name": "Example", "Resource": {"Filename": filename, "Seed": [True, seed]}}


def save(primary, ships):
    return {"BaseContext": {"PlayerStateData": {"PrimaryShip": primary, "ShipOwnership": ships}}}


CORVETTE = "MODELS/COMMON/SPACECRAFT/BIGGS/CORVETTE.SCENE.MBIN"
FIGHTER = "MODELS/COMMON/SPACECRAFT/FIGHTERS/FIGHTER.SCENE.MBIN"


class ActiveShipMatchingTests(unittest.TestCase):
    def test_matching_uses_direct_index_or_userdata_value(self):
        named = ship(CORVETTE, "0x1234")
        named["UserData"] = "ship-identifier"
        root = save(0, [named])
        self.assertEqual(ship_viewer.pair_bases_to_corvette_info(root, [{"UserData": 0}])[0]["name"], "Example")
        self.assertEqual(ship_viewer.pair_bases_to_corvette_info(root, [{"UserData": "ship-identifier"}])[0]["pairing"], "userdata_value")

    def test_matching_never_guesses_from_timestamp_and_seed(self):
        root = save(0, [ship(CORVETTE, "0x5f5e1000")])
        self.assertEqual(ship_viewer.pair_bases_to_corvette_info(root, [{"Timestamp": 1600000000}]), {})

    def test_directly_identified_active_and_inactive_corvettes(self):
        root = save(1, [ship(FIGHTER), ship(CORVETTE), ship(CORVETTE)])
        self.assertIs(ship_viewer.base_matches_active_ship(root, {"UserData": 1})[0], True)
        self.assertIs(ship_viewer.base_matches_active_ship(root, {"UserData": 2})[0], False)

    def test_verified_non_corvette_active_ship_is_safe_when_base_is_unmatched(self):
        root = save(0, [ship(FIGHTER)])
        self.assertIs(ship_viewer.base_matches_active_ship(root, {})[0], False)

    def test_unmatched_corvette_remains_unknown_even_with_guessed_seed(self):
        root = save(0, [ship(CORVETTE, "0x1234")])
        self.assertIsNone(ship_viewer.base_matches_active_ship(root, {}, "0x1234")[0])
        self.assertIsNone(ship_viewer.base_matches_active_ship(root, {}, "0x9999")[0])

    def test_missing_active_ship_or_unrecognized_resource_is_unknown(self):
        self.assertIsNone(ship_viewer.base_matches_active_ship(save(9, [ship(FIGHTER)]), {"UserData": 0})[0])
        self.assertIsNone(ship_viewer.base_matches_active_ship(save(0, [ship("unrecognized")]), {})[0])

    def test_stale_link_to_non_corvette_is_not_treated_as_verified(self):
        root = save(0, [ship(CORVETTE), ship(FIGHTER)])
        self.assertIsNone(ship_viewer.base_matches_active_ship(root, {"UserData": 1})[0])

    def test_self_test_does_not_choose_unknown_as_non_active(self):
        candidates = [{"is_active": None, "object_count": 10}, {"is_active": False, "object_count": 5}]
        self.assertIs(ship_viewer.choose_non_active_corvette(candidates), candidates[1])


class ActiveShipDecisionTests(unittest.TestCase):
    def setUp(self):
        self.tab = SimpleNamespace(
            last_loaded_root={},
            ship_combo=SimpleNamespace(current=lambda: 0),
            ship_bases=[{}],
            ship_seeds=[""],
            ship_names_only=["Example"],
        )

    def test_both_tabs_block_active_and_allow_inactive(self):
        for cls in (ship_viewer.ExportTab, ship_viewer.ImportTab):
            for status, expected in ((True, False), (False, True)):
                with self.subTest(tab=cls.__name__, status=status), \
                     mock.patch.object(ship_viewer, "base_matches_active_ship", return_value=(status, 1, 1, "")), \
                     mock.patch.object(ship_viewer.messagebox, "showwarning") as warning, \
                     mock.patch.object(ship_viewer, "confirm_unverified_corvette") as confirm:
                    self.assertIs(cls._block_if_active_selected(self.tab, "Import"), expected)
                    self.assertEqual(warning.called, status)
                    confirm.assert_not_called()

    def test_both_tabs_respect_uncertain_user_choice(self):
        for cls in (ship_viewer.ExportTab, ship_viewer.ImportTab):
            for decision in (False, True):
                with self.subTest(tab=cls.__name__, decision=decision), \
                     mock.patch.object(ship_viewer, "base_matches_active_ship", return_value=(None, 1, None, "")), \
                     mock.patch.object(ship_viewer, "confirm_unverified_corvette", return_value=decision) as confirm:
                    self.assertIs(cls._block_if_active_selected(self.tab, "Import"), decision)
                    confirm.assert_called_once_with(self.tab, "Import")

    def test_missing_loaded_save_or_selection_is_not_allowed(self):
        for cls in (ship_viewer.ExportTab, ship_viewer.ImportTab):
            self.tab.last_loaded_root = None
            self.assertFalse(cls._block_if_active_selected(self.tab, "Import"))
            self.tab.last_loaded_root = {}
            self.tab.ship_combo = SimpleNamespace(current=lambda: -1)
            self.assertFalse(cls._block_if_active_selected(self.tab, "Import"))
            self.tab.ship_combo = SimpleNamespace(current=lambda: 0)


if __name__ == "__main__":
    unittest.main()
