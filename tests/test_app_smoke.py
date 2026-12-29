"""Real-app startup smoke test (regression guard for roadmap #7 Phase B2).

WHY THIS FILE EXISTS
--------------------
After the Phase B2 refactor moved apply_theme into app_theme_engine.py,
the module globals SV_TTK_AVAILABLE / sv_ttk / UI_EFFECTS_AVAILABLE /
ThemeTransition were left behind in app_runtime.py.  All 296 unit tests
stayed green because none of them instantiated the real FrogPaperApp --
the NameError only surfaced at first real launch on Windows:

    File "app_theme_engine.py", line 530, in apply_theme
        if SV_TTK_AVAILABLE:
    NameError: name 'SV_TTK_AVAILABLE' is not defined

This file closes that gap: it builds the FULL FrogPaperApp exactly like
app.main() does, re-themes EVERY palette, and drives the theme-change
handler end-to-end.  A future refactor that breaks the startup path now
fails here instead of on the user's desktop.

Run from the project root:
    python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# app.py binds ctypes.windll.user32 at import time (Windows-only API).
# Stub it on other platforms so the real app can be imported here.
import ctypes

if not hasattr(ctypes, "windll"):

    class _FakeWinDLL:
        def __getattr__(self, name):
            def _missing(*_a, **_k):
                raise OSError(
                    f"ctypes.windll.{name} unavailable on this platform"
                )

            return _missing

    ctypes.windll = _FakeWinDLL()  # type: ignore[attr-defined]


class TestAppStartupSmoke(unittest.TestCase):
    """Build the real FrogPaperApp and verify the theme engine works."""

    app = None
    root = None

    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            root = tk.Tk()
            root.withdraw()
        except Exception as exc:  # no display (headless CI without Xvfb)
            raise unittest.SkipTest(f"No usable Tk display: {exc}")

        # Never let this class' theme loops touch the real config.json:
        # every apply_theme() call persists the active theme, and this
        # test drives every palette.  Point config I/O at a throwaway file.
        import tempfile
        import utils as utils_mod
        from pathlib import Path as _Path

        cls._config_tmp = tempfile.TemporaryDirectory()
        cls._orig_config_file = utils_mod.CONFIG_FILE
        utils_mod.CONFIG_FILE = _Path(cls._config_tmp.name) / "config.json"
        utils_mod.CONFIG_FILE.write_text('{"first_run_completed": true}',
                                         encoding="utf-8")

        try:
            from app import FrogPaperApp

            cls.app = FrogPaperApp(root)
        except Exception:
            root.destroy()
            raise
        cls.root = root

    @classmethod
    def tearDownClass(cls):
        if cls.root is not None:
            try:
                cls.root.destroy()
            except Exception:
                pass
        # Restore the real config path / clean up the throwaway file.
        try:
            import utils as utils_mod

            utils_mod.CONFIG_FILE = cls._orig_config_file
        except Exception:
            pass
        try:
            cls._config_tmp.cleanup()
        except Exception:
            pass

    def _close_settings_window(self):
        """Close the Settings popup the way its X button / Escape does."""
        win = getattr(self.app, "_settings_win", None)
        if win is None:
            return
        try:
            handler = win.protocol("WM_DELETE_WINDOW")
            if handler:
                win.tk.call(handler)
            else:
                win.destroy()
        except Exception:
            try:
                win.destroy()
            except Exception:
                pass
        self.app._settings_win = None

    def test_app_built_with_valid_theme(self):
        self.assertIsNotNone(self.app)
        from app_themes import THEMES

        self.assertIn(self.app.current_theme_name, THEMES)

    def test_generate_shortcut_target_exists(self):
        """Ctrl+N / tray "Generate" used to call self.generate_image(), which
        never existed -- Tk swallowed the AttributeError and nothing happened."""
        self.assertTrue(callable(getattr(self.app, "generate", None)))
        self.assertFalse(hasattr(self.app, "generate_image"))

    def test_ctrl_n_rolls_random_when_prompt_is_untouched(self):
        """Nothing on screen or an untouched prompt -> surprise me."""
        calls = []
        self.app._has_any_wallpaper = lambda: True
        self.app.prompt_signature = lambda: ("same",)
        self.app._last_generated_signature = ("same",)
        self.app.random_theme = lambda: calls.append("random")
        self.app.generate = lambda: calls.append("generate")
        self.app.smart_generate()
        self.assertEqual(calls, ["random", "generate"])

    def test_ctrl_n_uses_the_built_prompt_after_an_edit(self):
        calls = []
        self.app._has_any_wallpaper = lambda: True
        self.app.prompt_signature = lambda: ("edited",)
        self.app._last_generated_signature = ("same",)
        self.app.random_theme = lambda: calls.append("random")
        self.app.generate = lambda: calls.append("generate")
        self.app.smart_generate()
        self.assertEqual(calls, ["generate"])

    def test_ctrl_n_rolls_random_on_a_first_run(self):
        calls = []
        self.app._has_any_wallpaper = lambda: False
        self.app.prompt_signature = lambda: ("anything",)
        self.app._last_generated_signature = None
        self.app.random_theme = lambda: calls.append("random")
        self.app.generate = lambda: calls.append("generate")
        self.app.smart_generate()
        self.assertEqual(calls, ["random", "generate"])

    def test_footer_links_point_at_the_right_pages(self):
        """The bar used to say "Link To Website"; it now names both targets."""
        self.assertIn("github.io", self.app._website_link.url)
        self.assertIn("facebook.com", self.app._facebook_link.url)
        self.assertEqual(self.app._website_link.cget("text"), "Downloads & Updates")
        self.assertEqual(self.app._facebook_link.cget("text"), "Facebook Page")

    def test_christmas_pack_switch_lives_in_settings(self):
        """The pack switch was moved off the main page into Settings.

        It must not be on the main page any more (that was the clutter the
        move removed), and it must be visible in the Settings window - the
        hidden Prompt Builder notebook copy does not count, so
        winfo_viewable() is checked inside the real popup.
        """
        import tkinter as tk

        self.app.root.update_idletasks()

        def _descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from _descendants(child)

        # Before Settings is opened, nothing on the main window offers it.
        main_texts = []
        for widget in _descendants(self.app.root):
            if widget.winfo_toplevel() is not self.app.root:
                continue  # skip any Toplevel popups
            if not widget.winfo_viewable():
                continue  # skip the hidden settings/tab copies
            try:
                main_texts.append(str(widget.cget("text")))
            except tk.TclError:
                pass
        self.assertFalse(
            any("Christmas pack" in text for text in main_texts),
            "the Christmas pack switch is still on the main page",
        )

        # Opening the popup repoints app.settings_canvas / settings_inner at
        # the popup's widgets; put them back after closing so later theme
        # tests do not touch a destroyed canvas.
        self.app._open_settings_window()
        win = self.app._settings_win
        try:
            self.app.root.update_idletasks()
            check = getattr(self.app, "christmas_pack_check", None)
            self.assertIsNotNone(check, "the Christmas pack switch is missing")
            self.assertIs(check.winfo_toplevel(), win,
                          "the Christmas pack switch is not inside Settings")
            self.assertTrue(check.winfo_viewable(),
                            "the Christmas pack switch is not on screen")

            # Clicking it applies the pack and remembers the choice.
            was_on = bool(self.app.christmas_pack_var.get())
            check.invoke()
            self.assertEqual(bool(self.app.christmas_pack_var.get()), not was_on)
            if not was_on:
                self.assertIn("santa claus", self.app.subject_entry._base_values)
            check.invoke()
            self.assertEqual(bool(self.app.christmas_pack_var.get()), was_on)
        finally:
            self._close_settings_window()

    def test_christmas_pack_switch_narrows_and_restores(self):
        from app_prompt_data import THEME_VARIABLE_OPTIONS

        self.app.apply_christmas_pack(True, save=False)
        self.assertIn("santa claus", self.app.subject_entry._base_values)
        self.assertNotIn("dragon", self.app.subject_entry._base_values)

        self.app.apply_christmas_pack(False, save=False)
        self.assertEqual(self.app.subject_entry._base_values,
                         list(THEME_VARIABLE_OPTIONS["subject"]))

    def test_sidebar_more_options_starts_collapsed_and_toggles(self):
        """Everyday fields stay on show; Mode/Color/Atmosphere are one click away."""
        app = self.app
        app.root.update_idletasks()

        for name in ("mood_entry", "subject_entry", "lighting_entry", "setting_entry"):
            self.assertTrue(getattr(app, name).winfo_viewable(),
                            f"{name} should be visible on the sidebar")

        self.assertFalse(app._more_options_open)
        for name in ("mode_combo", "color_family_combo", "atmosphere_combo"):
            self.assertFalse(getattr(app, name).winfo_viewable(),
                             f"{name} should start folded under More options")

        try:
            app._toggle_more_options()
            app.root.update_idletasks()
            self.assertTrue(app._more_options_open)
            self.assertIn("▾", app._sidebar_more_toggle.cget("text"))
            for name in ("mode_combo", "color_family_combo", "atmosphere_combo"):
                self.assertTrue(getattr(app, name).winfo_viewable(),
                                f"{name} should show when More options is open")
        finally:
            if app._more_options_open:
                app._toggle_more_options()
            app.root.update_idletasks()
        self.assertIn("▸", app._sidebar_more_toggle.cget("text"))

    def test_sidebar_random_is_a_full_width_button(self):
        """Surprise Me sits under Generate at the same size, not in a corner."""
        app = self.app
        app.root.update_idletasks()
        self.assertTrue(app._btn_random.winfo_viewable())
        self.assertIn("Surprise Me", app._btn_random.cget("text"))
        self.assertIsNotNone(app._rounded_random_btn)
        self.assertGreaterEqual(app._rounded_random_btn.width,
                                app._rounded_gen_btn.width * 2)

    def test_sidebar_field_labels_have_hover_hints(self):
        app = self.app
        self.assertGreaterEqual(len(app._sidebar_tooltips), 8)
        hints = " ".join(tip.text for tip in app._sidebar_tooltips).lower()
        for needle in ("feeling", "picture", "lit", "takes place",
                       "colour", "weather", "random"):
            self.assertIn(needle, hints)

    def test_escape_closes_the_settings_window(self):
        app = self.app
        app._open_settings_window()
        win = app._settings_win
        try:
            app.root.update_idletasks()
            win.focus_force()
            win.event_generate("<Escape>", when="now")
            app.root.update_idletasks()
            self.assertIsNone(app._settings_win,
                              "Escape should close the Settings window")
        finally:
            if getattr(app, "_settings_win", None) is not None:
                self._close_settings_window()

    def test_settings_remembers_the_last_category(self):
        import utils as utils_mod
        from settings_tab import SettingsTab

        app = self.app
        app._open_settings_window()
        try:
            app.root.update_idletasks()
            st = app._settings_tab
            st.sidebar_nav.select_category("appearance")
            app.root.update_idletasks()
            self.assertEqual(st._current_category, "appearance")
            self.assertEqual(
                utils_mod.load_config().get("settings_last_category"),
                "appearance")
            # A fresh SettingsTab (next launch) opens on the remembered tab.
            self.assertEqual(SettingsTab(app)._current_category, "appearance")
        finally:
            try:
                self.app._settings_tab.sidebar_nav.select_category("general")
            except Exception:
                pass
            self._close_settings_window()

    def test_reset_to_defaults_restores_preferences_and_keeps_keys(self):
        from unittest.mock import patch
        import utils as utils_mod

        app = self.app
        app._open_settings_window()
        try:
            app.root.update_idletasks()
            st = app._settings_tab
            # Move several preferences away from their defaults.
            app.wallpaper_format_var.set("JPEG")
            app.wallpaper_quality_var.set("Maximum")
            app.christmas_pack_var.set(True)
            app.apply_christmas_pack(True, save=False)
            app.slideshow_enabled_var.set(True)
            app.frog_sneak_var.set("party")
            app.auto_generate_on_startup_var.set(True)
            cfg = utils_mod.load_config()
            cfg["huggingface_token"] = "hf_secret"
            utils_mod.save_config(cfg)

            with patch.object(app._dialog, "ask", return_value=True) as ask, \
                    patch.object(app._dialog, "info") as _info:
                st._on_reset_defaults()

            self.assertTrue(ask.called, "Reset must ask for confirmation first")
            self.assertEqual(app.wallpaper_format_var.get(), "PNG")
            self.assertEqual(app.wallpaper_quality_var.get(), "Low")
            self.assertFalse(app.christmas_pack_var.get())
            self.assertFalse(app.slideshow_enabled_var.get())
            self.assertEqual(app.frog_sneak_var.get(), "classic")
            self.assertFalse(app.auto_generate_on_startup_var.get())
            self.assertEqual(app.provider_var.get(),
                             "Pollinations.ai (Free - No Key)")

            saved = utils_mod.load_config()
            self.assertEqual(saved.get("wallpaper_format"), "PNG")
            self.assertEqual(saved.get("wallpaper_quality"), "Low")
            self.assertFalse(saved.get("christmas_pack"))
            self.assertIs(saved.get("slideshow_pause_on_fullscreen"), True)
            self.assertEqual(saved.get("huggingface_token"), "hf_secret")

            # Declining the prompt changes nothing.
            app.wallpaper_format_var.set("JPEG")
            with patch.object(app._dialog, "ask", return_value=False):
                st._on_reset_defaults()
            self.assertEqual(app.wallpaper_format_var.get(), "JPEG")
        finally:
            self._close_settings_window()

    def test_theme_engine_module_globals_resolvable(self):
        """Direct regression: the B2 split left apply_theme's globals behind."""
        import app_theme_engine as eng

        for name in ("SV_TTK_AVAILABLE", "UI_EFFECTS_AVAILABLE",
                     "ThemeTransition"):
            self.assertTrue(
                hasattr(eng, name),
                f"app_theme_engine.{name} missing - apply_theme would "
                f"raise NameError at runtime",
            )
        # sv_ttk is bound iff the runtime probe found the package
        self.assertEqual(
            hasattr(eng, "sv_ttk"),
            eng.SV_TTK_AVAILABLE,
            "sv_ttk must be bound exactly when SV_TTK_AVAILABLE is True",
        )

    def test_apply_theme_every_palette(self):
        from app_themes import THEMES

        for name in THEMES:
            self.app.apply_theme(name)
            self.assertEqual(self.app.current_theme_name, name)

    def test_on_theme_changed_end_to_end(self):
        """Drive the combobox callback for real, minus the animation wait.

        on_theme_changed applies the theme from ThemeTransition's
        completion callback (root.after).  Pumping the Tk event loop to
        wait for it would also fire the app's deferred init tasks
        (keyword warmup, gallery populate, modal popups) -- not testable
        headless.  So the transition is swapped for an instant-apply
        double; the real animation is ui_effects' own concern and is
        untouched by the modularization.
        """
        from unittest.mock import patch

        from app_themes import THEME_INTERNAL_NAMES

        class _InstantTransition:
            def __init__(self, root):
                pass

            def start(self, old_palette, new_palette, target_widgets,
                      callback=None):
                if callback is not None:
                    callback()

        with patch("app_theme_engine.ThemeTransition", _InstantTransition):
            for display in list(THEME_INTERNAL_NAMES.keys())[:3]:
                self.app.theme_var.set(display)
                self.app.on_theme_changed()
                internal = THEME_INTERNAL_NAMES.get(display, "darkforest")
                self.assertEqual(self.app.current_theme_name, internal)

    def test_mro_mixin_design_intact(self):
        """Guard the Phase B2 mixin architecture from accidental changes."""
        from app import FrogPaperApp

        mro = [c.__name__ for c in FrogPaperApp.__mro__]
        self.assertEqual(
            mro,
            [
                "FrogPaperApp",
                "FrogPaperAppThemeMixin",
                "FrogPaperAppGenerationMixin",
                "FrogPaperAppSystemMixin",
                "FrogPaperAppCloudMixin",
                "FrogPaperAppDelegatesMixin",
                "object",
            ],
        )


if __name__ == "__main__":
    unittest.main()
