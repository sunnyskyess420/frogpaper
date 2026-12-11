"""Tests for the tag-filtered slideshow rotation.

Feature: Settings > Slideshow > Tags in Rotation. Ticking tag checkboxes
restricts the wallpaper rotation to images carrying at least one of those
tags; ticking nothing keeps the old "every wallpaper" behaviour.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import slideshow
import settings_persistence
from settings_slideshow import SettingsSlideshowMixin

ROOT = Path(__file__).resolve().parent.parent


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _Root:
    def __init__(self):
        self.after_calls = []

    def after(self, ms, callback):
        self.after_calls.append((ms, callback))
        return len(self.after_calls)

    def after_cancel(self, after_id):
        pass


class _Status:
    def __init__(self):
        self.text = ""

    def set(self, text):
        self.text = text


def _make_images(folder, names):
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in names:
        path = folder / name
        path.write_bytes(b"x")
        paths.append(path)
    return paths


def _manager(images=None, tags=None, mapping=None):
    manager = slideshow.SlideshowManager(_Root(), _Status())
    manager.slideshow_interval_var = _Var("60")
    manager.slideshow_source_var = _Var("All Images")
    manager.slideshow_order_var = _Var("random")
    manager.slideshow_skip_duplicates_var = _Var(True)
    manager.all_known_images = list(images or [])
    calls = []

    def lookup(tag):
        calls.append(tag)
        return (mapping or {}).get(tag, [])

    manager._tag_lookup = lookup
    manager.lookup_calls = calls
    if tags:
        manager.set_rotation_tags(tags)
    return manager


class TestTagSelection(unittest.TestCase):

    def test_tags_are_stripped_and_deduplicated(self):
        manager = _manager()
        manager.set_rotation_tags(["  frogs ", "frogs", "", "night"])
        self.assertEqual(manager.rotation_tags, ["frogs", "night"])

    def test_empty_selection_means_no_filter(self):
        manager = _manager()
        manager.set_rotation_tags([])
        self.assertFalse(manager.tag_filter_active())
        self.assertIsNone(manager._allowed_paths())

    def test_normalize_is_case_insensitive(self):
        self.assertEqual(
            slideshow.SlideshowManager._normalize(r"C:\Walls\A.PNG"),
            slideshow.SlideshowManager._normalize(r"c:\walls\a.png"),
        )


class TestCandidatesFiltering(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name) / "generated"
        self.frog1, self.frog2, self.night1, self.plain = _make_images(
            base, ["frog1.png", "frog2.png", "night1.png", "plain.png"]
        )
        self.images = [self.frog1, self.frog2, self.night1, self.plain]
        self.mapping = {
            "frogs": [self.frog1, self.frog2],
            "night": [self.night1],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def _names(self, manager, **kwargs):
        return {p.name for p in manager.candidates(source="all", **kwargs)}

    def test_single_tag_limits_rotation(self):
        manager = _manager(self.images, ["frogs"], self.mapping)
        self.assertEqual(self._names(manager), {"frog1.png", "frog2.png"})

    def test_multiple_tags_are_unioned(self):
        manager = _manager(self.images, ["frogs", "night"], self.mapping)
        self.assertEqual(
            self._names(manager), {"frog1.png", "frog2.png", "night1.png"}
        )

    def test_no_tags_keeps_every_wallpaper(self):
        manager = _manager(self.images, None, self.mapping)
        self.assertEqual(self._names(manager), {p.name for p in self.images})

    def test_tag_filter_still_honours_skip_duplicates(self):
        manager = _manager(self.images, ["frogs"], self.mapping)
        manager.history = [str(self.frog1.resolve())]
        self.assertEqual(self._names(manager, skip_duplicates=True), {"frog2.png"})

    def test_unknown_tag_yields_nothing(self):
        manager = _manager(self.images, ["ghost"], self.mapping)
        self.assertEqual(self._names(manager), set())

    def test_favorites_source_ignores_tag_filter(self):
        # Favorites are curated copies that carry no tags themselves; a tag
        # filter there would empty the rotation, so it is skipped on purpose.
        old_dir = slideshow.FAVORITESDIR
        with tempfile.TemporaryDirectory() as tmp:
            fav = Path(tmp)
            (fav / "a.png").write_bytes(b"x")
            (fav / "b.png").write_bytes(b"x")
            slideshow.FAVORITESDIR = fav
            try:
                manager = _manager([], ["frogs"], {"frogs": [fav / "a.png"]})
                names = {p.name for p in manager.candidates(source="favorites")}
            finally:
                slideshow.FAVORITESDIR = old_dir
        self.assertEqual(names, {"a.png", "b.png"})

    def test_generated_source_honours_tag_filter(self):
        manager = _manager(self.images, ["frogs"], self.mapping)
        names = {p.name for p in manager.candidates(source="generated")}
        self.assertEqual(names, {"frog1.png", "frog2.png"})

    def test_do_change_explains_an_empty_tag_selection(self):
        manager = _manager(self.images, ["ghost"], self.mapping)
        self.assertFalse(manager.do_change())
        self.assertIn("tick", manager.status_var.text.lower())

    def test_do_change_keeps_old_message_without_tags(self):
        manager = _manager([], None, self.mapping)
        self.assertFalse(manager.do_change())
        self.assertIn("No wallpapers found", manager.status_var.text)


class TestTagIndexCache(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name) / "generated"
        self.a, self.b = _make_images(base, ["a.png", "b.png"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_repeated_candidate_calls_do_not_requery(self):
        manager = _manager([self.a, self.b], ["frogs"], {"frogs": [self.a]})
        for _ in range(5):
            manager.candidates(source="all")
        self.assertEqual(manager.lookup_calls, ["frogs"])

    def test_changing_selection_rebuilds_the_index(self):
        manager = _manager([self.a, self.b], ["frogs"], {"frogs": [self.a], "night": [self.b]})
        manager.candidates(source="all")
        manager.set_rotation_tags(["night"])
        names = {p.name for p in manager.candidates(source="all")}
        self.assertEqual(names, {"b.png"})
        self.assertEqual(manager.lookup_calls, ["frogs", "night"])

    def test_clearing_selection_drops_the_filter(self):
        manager = _manager([self.a, self.b], ["frogs"], {"frogs": [self.a]})
        self.assertEqual(len(manager.candidates(source="all")), 1)
        manager.set_rotation_tags([])
        self.assertEqual(len(manager.candidates(source="all")), 2)

    def test_broken_lookup_does_not_raise(self):
        manager = _manager([self.a, self.b], ["frogs"], {})

        def boom(tag):
            raise RuntimeError("tag store offline")

        manager._tag_lookup = boom
        self.assertEqual(manager.candidates(source="all"), [])


class TestStatusText(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name) / "generated"
        self.images = _make_images(base, ["a.png", "b.png"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_status_shows_ticked_tag_count(self):
        manager = _manager(self.images, ["frogs", "night"], {"frogs": [self.images[0]]})
        manager.running = True
        text = manager.status_text()
        self.assertIn("2 tags", text)
        self.assertIn("(1)", text)

    def test_status_has_no_tag_suffix_without_filter(self):
        manager = _manager(self.images, None, {})
        self.assertNotIn("tag", manager.status_text())

    def test_status_has_no_tag_suffix_for_favorites(self):
        manager = _manager(self.images, ["frogs"], {"frogs": [self.images[0]]})
        manager.slideshow_source_var = _Var("Favorites")
        self.assertNotIn("tag", manager.status_text())


class _App:
    pass


class _Mixin(SettingsSlideshowMixin):
    def __init__(self, app):
        self.app = app


class TestGetRotationTags(unittest.TestCase):

    def test_reads_ticked_boxes_sorted(self):
        app = _App()
        app.rotation_tag_vars = {
            "night": _Var(True),
            "frogs": _Var(True),
            "macro": _Var(False),
        }
        self.assertEqual(_Mixin(app).get_rotation_tags(), ["frogs", "night"])

    def test_all_unticked_returns_empty_not_fallback(self):
        app = _App()
        app.saved_rotation_tags = ["frogs"]
        app.rotation_tag_vars = {"frogs": _Var(False)}
        self.assertEqual(_Mixin(app).get_rotation_tags(), [])

    def test_falls_back_to_saved_config_before_ui_exists(self):
        app = _App()
        app.saved_rotation_tags = ["frogs", "night"]
        self.assertEqual(_Mixin(app).get_rotation_tags(), ["frogs", "night"])


class _Dialog:
    def info(self, *args, **kwargs):
        pass


class _FakeApp:
    """Just enough app surface for SettingsPersistenceMixin.save_settings."""

    def __init__(self):
        self.THEME_INTERNAL_NAMES = {}
        self.theme_var = _Var("Dark")
        self.provider_var = _Var("p")
        self.slideshow_enabled_var = _Var(False)
        self.slideshow_interval_var = _Var("60")
        self.slideshow_source_var = _Var("All Images")
        self.slideshow_order_var = _Var("random")
        self.slideshow_skip_duplicates_var = _Var(True)
        self.SLIDESHOW_LABEL_TO_VALUE = {"All Images": "all"}
        self.remember_settings_var = _Var(False)
        self.auto_generate_on_startup_var = _Var(False)
        self.startup_subject_var = _Var("")
        self.wallpaper_format_var = _Var("PNG")
        self.wallpaper_quality_var = _Var("Low")
        self.minimize_to_tray_enabled = False
        self.status_var = _Var("")
        self._dialog = _Dialog()
        self.rotation_tag_vars = {"frogs": _Var(True), "night": _Var(False)}


class _Persistence(SettingsSlideshowMixin, settings_persistence.SettingsPersistenceMixin):
    def __init__(self, app):
        self.app = app

    def get_current_dimensions(self):
        return "1920x1080"

    def resolved_model_id(self):
        return "flux"

    def sync_slideshow_state(self):
        self.app.slideshow.set_rotation_tags(self.get_rotation_tags())


class _FakeSlideshow:
    def __init__(self):
        self.rotation_tags = []

    def set_rotation_tags(self, tags):
        self.rotation_tags = list(tags)


class TestSettingsPersistence(unittest.TestCase):

    def test_save_writes_ticked_tags_to_config(self):
        app = _FakeApp()
        app.slideshow = _FakeSlideshow()
        saved = {}

        original_load = settings_persistence.load_config
        original_save = settings_persistence.save_config
        settings_persistence.load_config = lambda: {}
        settings_persistence.save_config = lambda cfg: saved.update(cfg)
        try:
            _Persistence(app).save_settings()
        finally:
            settings_persistence.load_config = original_load
            settings_persistence.save_config = original_save

        self.assertEqual(saved["slideshow_tags"], ["frogs"])
        self.assertEqual(app.slideshow.rotation_tags, ["frogs"])


class TestConfigTemplate(unittest.TestCase):

    def test_template_ships_an_empty_tag_filter(self):
        data = json.loads((ROOT / "config.template.json").read_text(encoding="utf-8"))
        self.assertEqual(data["slideshow_tags"], [])


if __name__ == "__main__":
    unittest.main()
