"""Tests for the Christmas pack (the mobile app's festive picker toggle).

While the pack is on, the Random Prompt dice and every prompt picker must draw
only from ``christmas_pack.json``; while it is off nothing may change. The pack
must never go dead either: a missing file, an unknown category or a value the
bank does not know all degrade to "offer everything" rather than an empty list.
"""

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app_prompt_data as data
import christmas_pack
import utils
from app_delegates_mixin import FrogPaperAppDelegatesMixin
from gallery_tab import GalleryTab
from random_pick import FairPicker

ROOT = Path(__file__).resolve().parent.parent


# ── stubs ────────────────────────────────────────────────────────────────────

class _FakeVar:
    def __init__(self, value=""):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class _DiceApp:
    """The slice of FrogPaperApp that ``random_theme`` touches, without Tk."""

    THEME_VARIABLE_OPTIONS = data.THEME_VARIABLE_OPTIONS
    STYLE_MODES = data.STYLE_MODES

    def __init__(self, seed=7):
        self.status_var = _FakeVar()
        self.mode_var = _FakeVar()
        self.picked = {}
        self.fair_picker = FairPicker(rng=random.Random(seed))
        self._pending_gen_source = None

    def _mode_label(self, mode):
        return data.PROMPT_MODE_VALUE_TO_LABEL.get(mode, mode)

    def update_mode_badge(self):
        pass

    def _record(self, key):
        def _set(value):
            self.picked[key] = value
        return _set

    def set_active_subject(self, value):
        self.picked["subject"] = value

    def set_active_setting(self, value):
        self.picked["setting"] = value

    def set_active_style(self, value):
        self.picked["style"] = value

    def set_active_lighting(self, value):
        self.picked["lighting"] = value

    def set_active_mood(self, value):
        self.picked["mood"] = value

    def set_active_color(self, value):
        self.picked["color"] = value

    def set_active_atmosphere(self, value):
        self.picked["atmosphere"] = value

    def set_active_mode(self, value):
        self.picked["mode"] = value


class _PinnedLike:
    """Stands in for PinnedCombobox: records what the app asks it to offer."""

    def __init__(self):
        self.values = None

    def set_base_values(self, values):
        self.values = list(values)


class _PlainCombo:
    """Stands in for a plain ttk.Combobox (no pin support)."""

    def __init__(self):
        self.values = None

    def configure(self, **kwargs):
        self.values = list(kwargs["values"])


class _PickerApp(FrogPaperAppDelegatesMixin):
    """Stands in for FrogPaperApp in apply_christmas_pack."""

    THEME_VARIABLE_OPTIONS = data.THEME_VARIABLE_OPTIONS
    STYLE_MODES = data.STYLE_MODES

    def __init__(self):
        self.christmas_pack_var = _FakeVar(False)
        self.status_var = _FakeVar()
        self.subject_entry = _PinnedLike()
        self.setting_entry = _PinnedLike()
        self.lighting_entry = _PinnedLike()
        self.mood_entry = _PinnedLike()
        self.atmosphere_combo = _PlainCombo()
        self.color_family_combo = _PinnedLike()
        self.mode_combo = _PlainCombo()
        self.style_entry_text = "oil painting"  # free-text field: must survive


def _roll_dice(app, enabled, rolls=1):
    tab = GalleryTab.__new__(GalleryTab)
    tab.app = app
    with mock.patch.object(christmas_pack, "is_enabled", return_value=enabled):
        for _ in range(rolls):
            GalleryTab.random_theme(tab)


# ── the shipped file ────────────────────────────────────────────────────────

class TestShippedPack(unittest.TestCase):

    def setUp(self):
        self.pack = christmas_pack.load_pack(ROOT / "christmas_pack.json")

    def test_file_is_present_and_readable(self):
        self.assertTrue((ROOT / "christmas_pack.json").exists())
        self.assertTrue(self.pack, "the shipped pack must load")

    def test_every_category_has_values(self):
        for category in christmas_pack.CATEGORIES:
            self.assertIn(category, self.pack, f"pack is missing {category}")
            self.assertTrue(self.pack[category], f"pack {category} is empty")

    def test_no_amphibians_in_the_pack(self):
        """The toggle promises festive pictures; a frog is the running joke, not a guest."""
        for subject in self.pack["subject"]:
            lowered = str(subject).lower()
            self.assertNotIn("frog", lowered)
            self.assertNotIn("toad", lowered)

    def test_colour_entries_are_pairs(self):
        for entry in self.pack["color"]:
            self.assertIsInstance(entry, list, f"{entry!r} should be [family, variation]")
            self.assertEqual(len(entry), 2)


# ── limit() ─────────────────────────────────────────────────────────────────

class TestLimit(unittest.TestCase):

    def setUp(self):
        self.pack = christmas_pack.load_pack(ROOT / "christmas_pack.json")

    def limit(self, category, options, enabled=True):
        with mock.patch.object(christmas_pack, "load_pack", return_value=self.pack):
            return christmas_pack.limit(category, options, enabled)

    def test_off_returns_the_list_untouched(self):
        self.assertEqual(self.limit("subject", data.SUBJECT_OPTIONS, False),
                         list(data.SUBJECT_OPTIONS))

    def test_on_narrows_to_pack_members(self):
        narrowed = self.limit("subject", data.SUBJECT_OPTIONS)
        self.assertIn("stag", narrowed)
        self.assertIn("santa claus", narrowed)
        self.assertNotIn("dragon", narrowed)
        self.assertNotIn("cyber frog", narrowed)

    def test_keeps_the_banks_spelling(self):
        """Pins, recipes and saved sessions store the bank's spelling."""
        narrowed = self.limit("style", data.STYLE_OPTIONS)
        self.assertIn("oil painting", narrowed)
        self.assertNotIn("Oil Painting", narrowed)

    def test_adds_pack_values_the_bank_has_never_seen(self):
        narrowed = self.limit("setting", data.SETTING_OPTIONS)
        self.assertIn("christmas market square", narrowed)

    def test_blank_leading_entry_survives(self):
        """The colour picker relies on its blank first option."""
        narrowed = self.limit("color", data.COLOR_FAMILIES)
        self.assertEqual(narrowed[0], "")
        self.assertIn("crimson", narrowed)
        self.assertNotIn("cyan", narrowed)

    def test_mode_labels_become_canonical_values(self):
        narrowed = self.limit("mode", data.STYLE_MODES)
        self.assertIn("stylized", narrowed)
        self.assertNotIn("Stylized", narrowed)

    def test_order_follows_the_pack(self):
        narrowed = [value for value in self.limit("subject", data.SUBJECT_OPTIONS) if value]
        self.assertEqual(narrowed[:2], ["santa claus", "reindeer"])
        self.assertEqual(narrowed, [value for value in self.pack["subject"]])

    def test_duplicates_are_dropped(self):
        narrowed = self.limit("setting", data.SETTING_OPTIONS)
        self.assertEqual(len(narrowed), len(set(narrowed)))

    def test_unknown_category_is_left_alone(self):
        self.assertEqual(self.limit("banana", data.SUBJECT_OPTIONS),
                         list(data.SUBJECT_OPTIONS))

    def test_missing_pack_file_offers_everything(self):
        with mock.patch.object(christmas_pack, "load_pack", return_value={}):
            self.assertEqual(christmas_pack.limit("subject", data.SUBJECT_OPTIONS, True),
                             list(data.SUBJECT_OPTIONS))

    def test_empty_options_returns_the_pack(self):
        narrowed = self.limit("subject", [])
        self.assertIn("santa claus", narrowed)


# ── colour ──────────────────────────────────────────────────────────────────

class TestColour(unittest.TestCase):

    def setUp(self):
        self.pack = christmas_pack.load_pack(ROOT / "christmas_pack.json")

    def test_pairs_are_valid_for_the_app(self):
        with mock.patch.object(christmas_pack, "load_pack", return_value=self.pack):
            pairs = christmas_pack.colour_pairs()
        self.assertTrue(pairs)
        for family, variation in pairs:
            self.assertIn(family, data.COLOR_FAMILIES)
            self.assertNotEqual(family, "")
            if variation:
                self.assertIn(variation, data.COLOR_VARIATIONS)
                self.assertTrue(data.is_valid_color_combo(family, variation),
                                f"{variation} {family} is a blocked combination")

    def test_picker_deals_every_pair_before_repeating(self):
        picker = FairPicker(rng=random.Random(3))
        with mock.patch.object(christmas_pack, "load_pack", return_value=self.pack):
            count = len(christmas_pack.colour_pairs())
            dealt = [christmas_pack.pick_colour(picker) for _ in range(count)]
        self.assertEqual(sorted(set(dealt)), sorted(set(christmas_pack.colour_pairs())))

    def test_missing_pack_falls_back_to_the_normal_deal(self):
        with mock.patch.object(christmas_pack, "load_pack", return_value={}):
            family, variation = christmas_pack.pick_colour(FairPicker(rng=random.Random(1)))
        self.assertIn(family, data.COLOR_FAMILIES)
        self.assertIn(variation, data.COLOR_VARIATIONS)


# ── the dice ────────────────────────────────────────────────────────────────

class TestDice(unittest.TestCase):

    def setUp(self):
        self.pack = christmas_pack.load_pack(ROOT / "christmas_pack.json")

    def test_pack_on_stays_inside_the_pack(self):
        app = _DiceApp()
        rolls = 25
        tab = GalleryTab.__new__(GalleryTab)
        tab.app = app
        with mock.patch.object(christmas_pack, "is_enabled", return_value=True):
            for _ in range(rolls):
                GalleryTab.random_theme(tab)
                self.assertIn(app.picked["subject"].lower(),
                              [s.lower() for s in self.pack["subject"]])
                self.assertIn(app.picked["setting"].lower(),
                              [s.lower() for s in self.pack["setting"]])
                self.assertIn(app.picked["style"].lower(),
                              [s.lower() for s in self.pack["style"]])
                self.assertIn(app.picked["lighting"].lower(),
                              [s.lower() for s in self.pack["lighting"]])
                self.assertIn(app.picked["mood"].lower(),
                              [s.lower() for s in self.pack["mood"]])
                self.assertIn(app.picked["atmosphere"].lower(),
                              [s.lower() for s in self.pack["atmosphere"]])
                self.assertIn(app.picked["color"].split()[-1],
                              [entry[0] for entry in self.pack["color"]])
                self.assertIn(app.picked["mode"],
                              [data.PROMPT_MODE_LABEL_TO_VALUE[label]
                               for label in self.pack["mode"]])

    def test_pack_off_still_reaches_the_whole_bank(self):
        app = _DiceApp(seed=11)
        seen = set()
        pack_subjects = {subject.lower() for subject in self.pack["subject"]}
        tab = GalleryTab.__new__(GalleryTab)
        tab.app = app
        with mock.patch.object(christmas_pack, "is_enabled", return_value=False):
            for _ in range(30):
                GalleryTab.random_theme(tab)
                seen.add(app.picked["subject"].lower())
        self.assertGreater(len(seen), 20)
        self.assertTrue(any(subject not in pack_subjects for subject in seen))

    def test_pack_on_reports_itself_in_the_status_line(self):
        app = _DiceApp()
        _roll_dice(app, True)
        self.assertIn("Christmas", app.status_var.get())


# ── the toggle ──────────────────────────────────────────────────────────────

class TestToggle(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._original = utils.CONFIG_FILE
        utils.CONFIG_FILE = Path(self._tmp.name) / "config.json"
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(setattr, utils, "CONFIG_FILE", self._original)

    def test_off_by_default(self):
        self.assertFalse(christmas_pack.is_enabled())

    def test_round_trips_through_config(self):
        self.assertTrue(christmas_pack.set_enabled(True))
        self.assertTrue(christmas_pack.is_enabled())
        stored = json.loads(utils.CONFIG_FILE.read_text(encoding="utf-8"))
        self.assertIs(stored["christmas_pack"], True)

        self.assertTrue(christmas_pack.set_enabled(False))
        self.assertFalse(christmas_pack.is_enabled())

    def test_other_keys_survive_the_write(self):
        utils.CONFIG_FILE.write_text(json.dumps({"frog_sneak": "off", "app_theme": "christmas"}),
                                     encoding="utf-8")
        christmas_pack.set_enabled(True)
        stored = json.loads(utils.CONFIG_FILE.read_text(encoding="utf-8"))
        self.assertEqual(stored["frog_sneak"], "off")
        self.assertEqual(stored["app_theme"], "christmas")

    def test_bad_value_is_not_truthy(self):
        self.assertFalse(christmas_pack.is_enabled({"christmas_pack": ""}))
        self.assertTrue(christmas_pack.is_enabled({"christmas_pack": True}))


class TestPickerWiring(unittest.TestCase):

    def apply(self, stub, enabled):
        stub.apply_christmas_pack(enabled, save=False)

    def test_on_narrows_every_picker(self):
        stub = _PickerApp()
        self.apply(stub, True)
        self.assertIn("santa claus", stub.subject_entry.values)
        self.assertNotIn("dragon", stub.subject_entry.values)
        self.assertNotIn("cyan", stub.color_family_combo.values)
        self.assertIn("Stylized", stub.mode_combo.values)
        self.assertNotIn("Anime", stub.mode_combo.values)
        self.assertTrue(stub.christmas_pack_var.get())
        self.assertIn("Christmas", stub.status_var.get())

    def test_off_restores_the_full_lists(self):
        stub = _PickerApp()
        self.apply(stub, True)
        self.apply(stub, False)
        self.assertEqual(stub.subject_entry.values, list(data.SUBJECT_OPTIONS))
        self.assertEqual(stub.atmosphere_combo.values, list(data.ATMOSPHERE_OPTIONS))
        self.assertEqual(stub.color_family_combo.values, list(data.COLOR_FAMILIES))
        self.assertEqual(stub.mode_combo.values, list(data.PROMPT_MODE_LABELS))
        self.assertFalse(stub.christmas_pack_var.get())

    def test_typed_values_are_never_rewritten(self):
        stub = _PickerApp()
        self.apply(stub, True)
        self.assertEqual(stub.style_entry_text, "oil painting")

    def test_plain_combobox_without_pin_support_is_updated(self):
        stub = _PickerApp()
        self.apply(stub, True)
        self.assertIn("snow", stub.atmosphere_combo.values)

    def test_missing_widgets_do_not_crash(self):
        stub = _PickerApp()
        del stub.mood_entry
        del stub.mode_combo
        self.apply(stub, True)


class TestRealWidgets(unittest.TestCase):
    """The narrowing has to survive the real widgets, pins and all."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:  # no display
            raise unittest.SkipTest(f"no usable Tk display: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def test_pinned_combobox_takes_the_narrowed_list(self):
        from pinned_dropdowns import PinnedCombobox

        combo = PinnedCombobox(self.root, category="subject",
                               values=data.SUBJECT_OPTIONS, state="normal")
        stub = _PickerApp()
        stub.subject_entry = combo

        stub.apply_christmas_pack(True, save=False)
        self.assertIn("santa claus", combo._base_values)
        self.assertNotIn("dragon", combo._base_values)
        # The widget's own list has to follow, markers and all. (The blank entry
        # is dropped from the display list by design, so compare text, not size.)
        shown = " | ".join(str(value) for value in combo.cget("values"))
        self.assertIn("santa claus", shown)
        self.assertNotIn("dragon", shown)

        stub.apply_christmas_pack(False, save=False)
        self.assertEqual(combo._base_values, list(data.SUBJECT_OPTIONS))


if __name__ == "__main__":
    unittest.main()
