"""Slideshow control methods for the Settings tab (roadmap #7 Phase A).

Hosts the Start/Stop/Next/Prev/Pause handlers, source preview and the
live status updater for the wallpaper slideshow.  Mixed into
``SettingsTab``; all state lives on ``self.app.slideshow`` as before.
"""

import tkinter as tk
from datetime import datetime

from utils import load_config

from slideshow import (
    MAX_INTERVAL_MINUTES,
    format_interval_label,
    format_remaining,
)


class SettingsSlideshowMixin:
    """Slideshow control methods for SettingsTab."""

    def load_slideshow_settings(self):
        """Load slideshow settings from config and sync state.
        
        Safe to call before UI is built (e.g. during __init__).
        Creates tk variables if they don't exist yet.
        """
        app = self.app
        config = load_config()
        
        # Ensure tk variables exist (may be called before _build_slideshow_category)
        if not hasattr(app, 'slideshow_enabled_var'):
            app.slideshow_enabled_var = tk.BooleanVar(value=False)
        if not hasattr(app, 'slideshow_interval_var'):
            app.slideshow_interval_var = tk.StringVar(value='60')
        if not hasattr(app, 'slideshow_source_var'):
            app.slideshow_source_var = tk.StringVar(value='All Images')
        if not hasattr(app, 'slideshow_order_var'):
            app.slideshow_order_var = tk.StringVar(value='random')
        if not hasattr(app, 'slideshow_skip_duplicates_var'):
            app.slideshow_skip_duplicates_var = tk.BooleanVar(value=True)
        if not hasattr(app, 'slideshow_status_var'):
            app.slideshow_status_var = tk.StringVar(value='')
        
        app.slideshow_enabled_var.set(bool(config.get('slideshow_enabled', False)))
        interval_value = str(config.get('slideshow_interval', 60))
        try:
            interval_int = max(1, min(MAX_INTERVAL_MINUTES, int(float(interval_value))))
        except (ValueError, TypeError):
            interval_int = 60
        app.slideshow_interval_var.set(str(interval_int))
        if hasattr(app, 'interval_choice_var'):
            app.interval_choice_var.set(format_interval_label(interval_int))
        source_value = config.get('slideshow_source', 'both')
        if source_value == 'both':
            source_value = 'all'
        app.slideshow_source_var.set(app.SLIDESHOW_SOURCE_LABELS.get(source_value, 'All Images'))
        app.slideshow_order_var.set(config.get('slideshow_order', 'random'))
        app.slideshow_skip_duplicates_var.set(bool(config.get('slideshow_skip_duplicates', True)))

        # Tag rotation filter: which tagged categories may appear in the show.
        # Empty/missing means "every wallpaper" (the pre-filter behaviour).
        saved_tags = config.get('slideshow_tags') or []
        if not isinstance(saved_tags, (list, tuple)):
            saved_tags = []
        app.saved_rotation_tags = [str(t).strip() for t in saved_tags if str(t).strip()]

        app.slideshow.load_gallery(app.gallery_images or [])
        self.sync_slideshow_state()
        self.on_slideshow_toggle(initial=True)
        app.root.after(200, self.update_slideshow_status)

    def sync_slideshow_state(self):
        """Pass app UI variables to the SlideshowManager instance.

        Does NOT call check_interval_changed() to avoid unnecessary rescheduling.
        Interval changes are handled by the interval dropdown's callback.
        """
        app = self.app
        if not hasattr(app, 'slideshow_source_var'):
            return
        app.slideshow.slideshow_enabled_var = app.slideshow_enabled_var
        app.slideshow.slideshow_interval_var = app.slideshow_interval_var
        app.slideshow.slideshow_source_var = app.slideshow_source_var
        app.slideshow.slideshow_order_var = app.slideshow_order_var
        app.slideshow.slideshow_skip_duplicates_var = app.slideshow_skip_duplicates_var
        app.slideshow.set_rotation_tags(self.get_rotation_tags())

    def get_rotation_tags(self):
        """Tags currently ticked in Settings > Slideshow > Tags in Rotation.

        Falls back to the saved config value when the settings UI has not
        been built yet (e.g. a headless test or very early startup).
        """
        app = self.app
        vars_map = getattr(app, 'rotation_tag_vars', None)
        if vars_map:
            picked = []
            for tag, var in vars_map.items():
                try:
                    if bool(var.get()):
                        picked.append(tag)
                except Exception:
                    continue
            return sorted(picked)
        return sorted(getattr(app, 'saved_rotation_tags', None) or [])

    def on_slideshow_toggle(self, initial=False):
        """Start or stop slideshow based on enabled state."""
        app = self.app
        if not hasattr(app, 'slideshow_enabled_var'):
            return
        if app.slideshow_enabled_var.get():
            app.slideshow.start(initial=initial)
        else:
            app.slideshow.stop()
        self.update_slideshow_status()

    def slideshow_start_click(self):
        """Start the slideshow."""
        app = self.app
        app.slideshow_enabled_var.set(True)
        app.slideshow.start()
        self.update_slideshow_status()
        app.status_var.set('Slideshow started.')

    def slideshow_stop_click(self):
        """Stop the slideshow."""
        app = self.app
        app.slideshow_enabled_var.set(False)
        app.slideshow.stop()
        self.update_slideshow_status()
        app.status_var.set('Slideshow stopped.')

    def slideshow_next_now(self):
        """Jump to next wallpaper in slideshow."""
        self.app.slideshow.next_now()

    def slideshow_prev_now(self):
        """Jump to previous wallpaper in slideshow."""
        self.app.slideshow.prev_wallpaper()

    def slideshow_pause_click(self):
        """Toggle pause/resume on slideshow."""
        app = self.app
        if app.slideshow.paused:
            app.slideshow.resume()
        else:
            app.slideshow.pause()
        self.update_slideshow_status()

    def slideshow_preview_sources(self):
        """Show dialog with eligible slideshow images."""
        app = self.app
        source_value = app.SLIDESHOW_LABEL_TO_VALUE.get(
            app.slideshow_source_var.get().strip(),
            app.slideshow_source_var.get().strip().lower()
        ) or 'all'
        candidates = app.slideshow.candidates(
            source=source_value,
            order=app.slideshow_order_var.get(),
            skip_duplicates=bool(app.slideshow_skip_duplicates_var.get())
        )
        lines = [f'Eligible images: {len(candidates)}']
        lines.append(f'Source: {app.slideshow_source_var.get()}')
        if app.slideshow.rotation_tags:
            lines.append('Tags: ' + ', '.join(app.slideshow.rotation_tags))
        for i, p in enumerate(candidates[:30]):
            lines.append(f'{i+1}. {p.name}')
        if len(candidates) > 30:
            lines.append(f'... and {len(candidates) - 30} more')
        app._dialog.info('Slideshow Sources', '\n'.join(lines))

    def update_slideshow_status(self):
        """Update slideshow status display and progress bar.

        Exactly one self-scheduling loop started at startup. Cancels previous
        job before scheduling next to prevent multiple loops.
        """
        app = self.app
        app.slideshow_status_var.set(app.slideshow.status_text())
        if hasattr(app, 'slideshow_pause_btn'):
            if app.slideshow.paused:
                app.slideshow_pause_btn.config(text=" Resume", style="Active.TButton")
            else:
                app.slideshow_pause_btn.config(text=" Pause", style="TButton")
        if app.slideshow.running and not app.slideshow.paused and app.slideshow.last_run:
            try:
                interval_mins = float(app.slideshow_interval_var.get())
                elapsed = (datetime.now() - app.slideshow.last_run).total_seconds()
                total = interval_mins * 60
                remaining = max(0, total - elapsed)
                mins, secs = divmod(int(remaining), 60)
                time_str = format_remaining(remaining)
                progress_pct = min(100, (elapsed / total) * 100)
                app.progress.config(mode="determinate", value=progress_pct)
                app.progress.grid()
                pal = app.THEMES.get(app.current_theme_name, app.THEMES["darkforest"])
                accent = pal.get("accent", pal["progress"])
                app.progress_overlay_label.config(text=f"Next Wallpaper in {time_str}")
                app.progress_overlay_label.place(relx=0.5, rely=0.5, anchor="center")
                app.progress_overlay_label.config(bg=accent, fg=pal["button_fg"])
            except Exception:
                pass
        else:
            app.progress["value"] = 0
            app.progress_overlay_label.config(text="")
        # Schedule next update with single loop - cancel previous if exists
        if hasattr(self, '_status_update_id') and self._status_update_id:
            try:
                app.root.after_cancel(self._status_update_id)
            except Exception:
                pass
        self._status_update_id = app.root.after(1000, self.update_slideshow_status)

