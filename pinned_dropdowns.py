"""
Pinned Dropdown Options - Custom Widget (since v1.4.1)
=================================================
Creates custom dropdowns where each item has a ★ pin button INSIDE the list.

When you open a dropdown, you see:
  ★ frog      ★     ← Click the star to add/remove favorites!
  ★ cat       ★
    dragon     ☆
    forest     ☆

Pinned items float to top. Stars are clickable!

Usage:
    from pinned_dropdowns import PinnedCombobox, init_pinned_manager
    
    # In __init__:
    init_pinned_manager(load_config, save_config)
    
    # Create dropdown:
    combo = PinnedCombobox(parent, category="mood", values=mood_list)
"""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import logging
from typing import Callable

from ui_effects import enable_keyboard_activation

from theme import (
    adjust_color as _theme_adjust_color,
    ensure_contrast as _theme_ensure_contrast,
    FALLBACK_POPUP_COLORS,
    COLOR_STAR_ON,
    PIN_MARKER_ON,
    PIN_MARKER_OFF,
    Tooltip,
)

from theme import COLOR_WHITE  # shared color constants (migrated inline hex)

# Visual Refresh P2 plan section 6.2: popup surface + row hover should
# use the elevated / elevated_hi tokens when the live theme defines
# them. We look up the matching theme by its bg color (cheap O(18)
# scan) so the popup reads as a coherent elevated surface, not just
# a _adjust_color(bg, +18) lightening.
from app_themes import THEMES as _ALL_THEMES

logger = logging.getLogger(__name__)


def _find_theme_by_bg(bg_hex):
    """Return the first theme whose 'bg' matches bg_hex, or None."""
    if not bg_hex:
        return None
    bg_norm = bg_hex.lstrip("#").lower()
    for name, pal in _ALL_THEMES.items():
        pal_bg = str(pal.get("bg", "")).lstrip("#").lower()
        if pal_bg and pal_bg == bg_norm:
            return pal
    return None


def compute_popup_width(measure, items, min_width: int = 260,
                        max_width: int = 420, chrome: int = 78) -> int:
    """Pixel width for the dropdown popup canvas.

    Fits the longest item so text never clips (high-DPI / large fonts),
    clamped between min_width and max_width. ``measure`` is a callable
    mapping a string to its pixel width (e.g. ``tkfont.Font.measure``);
    kept as a parameter so this logic is testable without a display.
    ``chrome`` covers the star column, paddings and the scrollbar.
    """
    longest = 0
    for item in items or ():
        try:
            longest = max(longest, measure(str(item).lower()))
        except Exception:
            continue
    return max(min_width, min(max_width, longest + chrome))

# Categories that support pinning
PINNED_CATEGORIES: list[str] = [
    "subject", "setting", "lighting", "mood", 
    "atmosphere", "color_family", "color_variation"
]

# How many of the last picks to keep per dropdown.
RECENT_LIMIT = 5
# Below this many options the filter box is noise, so it is not shown.
FILTER_MIN_ITEMS = 12


class PinnedDropdownManager:
    """Manages pinned state for all categories."""
    
    def __init__(self, config_loader: Callable[[], dict], config_saver: Callable[[dict], None]) -> None:
        self._load: Callable[[], dict] = config_loader
        self._save: Callable[[dict], None] = config_saver
        self._pins: dict[str, list[str]] = {}  # {category: [pinned_items]}
        self._recent: dict[str, list[str]] = {}  # {category: [most recent first]}
        self._callbacks: list[Callable[[], None]] = []  # Widgets to notify on change
        self._load_pins()
        self._load_recent()
    
    def _load_pins(self) -> None:
        """Load from config.json."""
        try:
            cfg = self._load()
            self._pins = cfg.get("pinned_options", {})
            for cat in PINNED_CATEGORIES:
                if cat not in self._pins:
                    self._pins[cat] = []
        except Exception as e:
            logger.warning(f"Failed to load pins: {e}")
            self._pins = {cat: [] for cat in PINNED_CATEGORIES}
    
    def _save_pins(self) -> None:
        """Save to config.json."""
        try:
            cfg = self._load()
            cfg["pinned_options"] = self._pins
            self._save(cfg)
            # Notify all registered widgets to refresh
            for cb in self._callbacks:
                try:
                    cb()
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"Failed to save pins: {e}")
    
    def is_pinned(self, category: str, value: str | None) -> bool:
        """Check if value is pinned."""
        return bool(value) and value in self._pins.get(category, [])
    
    def toggle_pin(self, category: str, value: str | None) -> bool:
        """Toggle pin state. Returns True if now pinned."""
        if not value or not value.strip():
            return False
        
        value = value.strip()
        
        if category not in self._pins:
            self._pins[category] = []
        
        if value in self._pins[category]:
            self._pins[category].remove(value)
            self._save_pins()
            return False
        else:
            self._pins[category].append(value)
            self._save_pins()
            return True
    
    def get_pinned(self, category: str) -> list[str]:
        """Get pinned items for category."""
        return list(self._pins.get(category, []))

    def _load_recent(self) -> None:
        """Load the recently-used rows from config.json."""
        try:
            cfg = self._load()
            raw = cfg.get("recent_options", {}) or {}
            if not isinstance(raw, dict):
                raw = {}
            self._recent = {
                cat: [v for v in (raw.get(cat) or []) if isinstance(v, str)][:RECENT_LIMIT]
                for cat in PINNED_CATEGORIES
            }
        except Exception as e:
            logger.warning(f"Failed to load recent options: {e}")
            self._recent = {cat: [] for cat in PINNED_CATEGORIES}

    def _save_recent(self) -> None:
        try:
            cfg = self._load()
            cfg["recent_options"] = self._recent
            self._save(cfg)
        except Exception as e:
            logger.error(f"Failed to save recent options: {e}")

    def get_recent(self, category: str) -> list[str]:
        """Values picked most recently for this dropdown, newest first."""
        return list(self._recent.get(category, []))

    def push_recent(self, category: str, value: str | None) -> None:
        """Record a pick, moving it to the front of the recent list."""
        if not value:
            return
        value = value.strip()
        if not value:
            return
        bucket = self._recent.setdefault(category, [])
        if bucket and bucket[0] == value:
            return  # already the newest pick, nothing to write
        if value in bucket:
            bucket.remove(value)
        bucket.insert(0, value)
        del bucket[RECENT_LIMIT:]
        self._save_recent()
    
    def strip_pin_marker(self, value: object) -> object:
        """Strip pin marker (★, ☆, ⭐, 📌, etc.) and leading/trailing whitespace from value string."""
        if not value or not isinstance(value, str):
            return value if value is not None else ""
        val = value.strip()
        for prefix in ["★", "☆", "⭐", "📌", "*"]:
            if val.startswith(prefix):
                val = val[len(prefix):].strip()
        return val
    
    def register_callback(self, callback: Callable[[], None]) -> None:
        """Register widget to be notified when pins change."""
        self._callbacks.append(callback)


# Global manager
_mgr = None

def init_pinned_manager(config_loader: Callable[[], dict], config_saver: Callable[[dict], None]) -> PinnedDropdownManager:
    """Initialize global manager."""
    global _mgr
    _mgr = PinnedDropdownManager(config_loader, config_saver)
    return _mgr

def get_manager() -> PinnedDropdownManager | None:
    """Get global manager."""
    return _mgr

def strip_pin_marker(value: object) -> object:
    """Strip pin marker from value string."""
    if _mgr:
        return _mgr.strip_pin_marker(value)
    if not value or not isinstance(value, str):
        return value if value is not None else ""
    val = value.strip()
    for prefix in ["★", "☆", "⭐", "📌", "*"]:
        if val.startswith(prefix):
            val = val[len(prefix):].strip()
    return val


class PinnedCombobox(ttk.Combobox):
    """
    Custom Combobox with pinnable items inside the dropdown.
    
    Shows a custom popup listbox where each item has a clickable star.
    Pinned items appear at top and show with ★ marker.
    """
    
    def __init__(self, parent, category: str = "", values: list[str] | None = None, **kwargs) -> None:
        """
        Create a PinnedCombobox.

        Args:
            parent: Parent widget
            category: Category key ('subject', 'mood', etc.)
            values: List of string values
            **kwargs: Additional args for Combobox (including state='readonly' etc.)
        """
        self._category: str = category
        self._base_values: list[str] = list(values) if values else []
        self._popup_window: tk.Toplevel | None = None
        self._popup_active = False  # Flag to track popup state
        self._selection_in_progress = False  # Flag to prevent click-outside during selection
        self._scroll_handlers = []  # Store scroll handler IDs
        
        # CRITICAL: Preserve original state (readonly/normal/disabled)
        # Don't force normal - respect what the caller wants!
        super().__init__(parent, values=self._build_display_values(), **kwargs)
        
        # Patch Tcl ttk::combobox::Post globally to NEVER show native listbox for PinnedCombobox
        # This guarantees the star-less dropdown is gone, overriding any sv_ttk or Tk 9 quirks.
        if not hasattr(parent.winfo_toplevel(), '_pinned_patched'):
            parent.winfo_toplevel()._pinned_patched = True
            try:
                self.tk.eval('''
                    if {[info commands ttk::combobox::Post_Real] eq ""} {
                        rename ttk::combobox::Post ttk::combobox::Post_Real
                        proc ttk::combobox::Post {w} {
                            if {[info exists ::is_pinned_combobox($w)] && $::is_pinned_combobox($w)} {
                                return
                            }
                            ttk::combobox::Post_Real $w
                        }
                    }
                ''')
            except tk.TclError:
                pass
        self.tk.eval(f'set ::is_pinned_combobox({self._w}) 1')
        
        # Remember if this is an editable combobox
        self._is_editable = (self.cget('state') != 'readonly')
        
        # Bind our custom dropdown trigger
        # Use ButtonPress-1 to intercept BEFORE ttk processes it
        self.bind("<ButtonPress-1>", self._on_click)
        # Tk 9 note: some platforms post the native list on the RELEASE
        # half of the click — suppress that too so only the starred popup
        # ever appears for readonly comboboxes. For editable, allow normal behavior.
        self.bind("<ButtonRelease-1>", self._on_release)
        
        # For editable comboboxes, also bind to key events
        if self._is_editable:
            # Show popup when pressing down arrow in editable mode
            self.bind("<Down>", self._on_arrow_key)
            # Prevent native ttk dropdown via keyboard shortcuts
            self.bind("<Alt-Down>", self._on_arrow_key)
            self.bind("<Alt-Up>",   lambda e: "break")
            self.bind("<F4>",       self._on_arrow_key)
        
        # Register for pin change notifications
        if _mgr:
            _mgr.register_callback(self._refresh_from_pins)

        # Keyboard or typed choices feed the "recently used" row. add="+" so
        # nothing else bound to these sequences is replaced.
        self.bind("<<ComboboxSelected>>", self._on_value_chosen, add="+")
        self.bind("<Return>", self._on_value_chosen, add="+")
        
        logger.info(f"PinnedCombobox created: category={category}, state={self.cget('state')}, values={len(self._base_values)} items")
    
    def set_base_values(self, values: list[str]) -> None:
        """Replace the option list without losing pins or the starred popup.

        ``configure(values=...)`` alone only updates the ttk list; the custom
        popup reads ``_base_values``, so both have to move together.
        """
        self._base_values = list(values) if values else []
        try:
            super().configure(values=self._build_display_values())
        except tk.TclError:
            super().configure(values=self._base_values)

    def _build_display_values(self) -> list[str]:
        """Build values list with pinned at top (with markers)."""
        if not _mgr:
            return self._base_values
        
        pinned = _mgr.get_pinned(self._category)
        display = []
        
        # Add pinned first with ★ prefix
        for val in self._base_values:
            if val in pinned and val:
                display.append(f"{PIN_MARKER_ON} {val}")
        
        # Separator if there are pinned items
        if display:
            display.append("─────────")
        
        # Add unpinned
        for val in self._base_values:
            if val not in pinned and val:
                display.append(f"  {val}")
        
        return display
    
    def _on_click(self, event: tk.Event | None = None) -> str | None:
        """Handle click - show dropdown for arrow, allow typing for text area.

        For editable comboboxes:
        - Clicking the arrow button (right side) shows the custom starred dropdown
        - Clicking the text area allows typing custom text without showing dropdown

        For readonly comboboxes:
        - Always show the dropdown (same as before)
        """
        if not _mgr:
            return

        # For readonly comboboxes, always show dropdown (old behavior)
        if not self._is_editable:
            logger.info(f"Click detected on readonly {self._category} dropdown - showing star popup")
            self._show_popup()
            return "break"

        # For editable comboboxes, check if click was on arrow button
        # Arrow button is typically on the right side (last ~25 pixels)
        widget_width = self.winfo_width()
        arrow_width = 32  # sv_ttk arrow button is wider than the original 25px guess
        click_x = event.x

        if click_x > widget_width - arrow_width:
            # Click was on arrow button - show dropdown
            logger.info(f"Click on arrow button for {self._category} - showing star popup")
            self._show_popup()
            return "break"
        else:
            # Click was on text area - allow typing, don't show dropdown
            logger.info(f"Click on text area for {self._category} - allowing typing")
            # Don't break - let the normal click behavior proceed
            return None

    def _on_release(self, event: tk.Event | None = None) -> str | None:
        """Always suppress native ttk dropdown on release.

        The press handler (_on_click) already decided whether to show the
        starred popup (arrow click) or just focus for typing (text area click).
        Always breaking here prevents ttk's default ButtonRelease handler
        from popping the native listbox, which would otherwise appear as a
        second star-less dropdown when the user clicks near the arrow.
        """
        return "break"
    
    def _on_arrow_key(self, event: tk.Event | None = None) -> str:
        """Handle Down arrow key - show popup for editable comboboxes."""
        if not _mgr:
            return
        
        logger.info(f"Arrow key on {self._category} - showing star popup")
        self._show_popup()
        return "break"
    
    def _get_theme_colors(self) -> dict:
        """
        Detect and return theme-matching colors.
        Tries to use ttk style colors, falls back to dark defaults.
        Now includes selected item highlighting for better readability.
        """
        try:
            style = ttk.Style()
            # Try to get actual theme colors
            try:
                bg = style.lookup('TFrame', 'background')
                if not bg or bg == '':
                    bg = None
            except Exception:
                bg = None
                
            try:
                fg = style.lookup('TLabel', 'foreground')
                if not fg or fg == '':
                    fg = None
            except Exception:
                fg = None
            
            try:
                sel_bg = style.lookup('TCombobox', 'selectbackground')
                if not sel_bg or sel_bg == '':
                    sel_bg = None
            except Exception:
                sel_bg = None
                
            try:
                sel_fg = style.lookup('TCombobox', 'selectforeground')
                if not sel_fg or sel_fg == '':
                    sel_fg = None
            except Exception:
                sel_fg = None
            
            # If we got valid colors, use them
            if bg and fg:
                # Visual Refresh P2 plan section 6.2: prefer the theme's
                # elevated_hi token for row hover (on darkforest that's
                # #3a4c33, a coherent elevated surface) instead of the
                # generic _adjust_color(bg, +18). Falls back to the
                # lightening trick for themes that don't define these
                # tokens yet.
                pal_match = _find_theme_by_bg(bg)
                if pal_match:
                    hover_bg = pal_match.get("elevated_hi") or self._adjust_color(bg, 18)
                    popup_bg = pal_match.get("elevated") or bg
                    separator = pal_match.get("border_color") or self._adjust_color(bg, 28)
                else:
                    hover_bg = self._adjust_color(bg, 18)
                    popup_bg = bg
                    separator = self._adjust_color(bg, 28)

                # If no explicit selected colors, derive them from accent
                if not sel_bg:
                    sel_bg = self._adjust_color(bg, 30)
                if not sel_fg:
                    sel_fg = COLOR_WHITE

                # Ensure selected_fg has enough contrast against selected_bg
                sel_fg = self._ensure_contrast(sel_bg, sel_fg, fg)

                return {
                    'bg': popup_bg,
                    'fg': fg,
                    'hover': hover_bg,
                    'selected_bg': sel_bg,
                    'selected_fg': sel_fg,
                    'header_fg': self._adjust_color(fg, -30),  # Dimmer for header
                    'separator': separator,
                    'star_off': self._adjust_color(fg, -40),
                    'star_on': COLOR_STAR_ON,
                }
        except Exception as e:
            logger.debug(f"Could not detect theme colors: {e}")
        
        # Fallback: Dark theme defaults (sv_ttk dark compatible)
        return dict(FALLBACK_POPUP_COLORS)
    
    def _adjust_color(self, hex_color: str, amount: int) -> str:
        """Lighten or darken a hex color by given amount."""
        # Single implementation lives in theme.py
        return _theme_adjust_color(hex_color, amount)
    
    @staticmethod
    def _ensure_contrast(bg_hex: str, fg_hex: str, fallback_fg: str) -> str:
        """Ensure foreground has at least 3:1 contrast ratio against background.

        If contrast is too low, use fallback_fg or force white/dark.
        Single implementation lives in theme.py (keeps the historical fix
        of always re-prefixing the leading '#').
        """
        return _theme_ensure_contrast(bg_hex, fg_hex, fallback_fg)

    def _on_mousewheel(self, event: tk.Event, canvas: tk.Canvas) -> None:
        """Handle mouse wheel scrolling - works on Windows and Linux."""
        # Windows uses event.delta, Linux uses event.num
        try:
            if event.delta:
                # Windows/Mac - slower scrolling (was 30, now 8)
                delta = -int(event.delta / 120) * 8
            elif event.num == 4:
                # Linux scroll up - slower
                delta = -8
            elif event.num == 5:
                # Linux scroll down - slower
                delta = 8
            else:
                delta = 0
            
            canvas.yview_scroll(delta, "units")
        except Exception as e:
            logger.debug(f"Mousewheel error: {e}")
    
    def _close_popup_if_focus_left(self) -> None:
        """Close the popup only if keyboard focus truly left it.

        FocusOut fires on the popup for every focus move among its own
        children too (they carry the popup's toplevel in their bindtags),
        so closing unconditionally would dismiss the popup while the user
        is navigating its rows with Tab / arrow keys.
        """
        if not self._popup_active or not self._popup_window or self._selection_in_progress:
            return
        try:
            if not self._popup_window.winfo_exists():
                return
            focused = self._popup_window.focus_get()
        except Exception:
            focused = None
        if focused is not None:
            widget = focused
            while widget is not None:
                if widget is self._popup_window:
                    return  # Focus is still inside the popup - keep it open.
                widget = getattr(widget, 'master', None)
        self._close_popup()

    def _show_popup(self) -> None:
        """Show the custom pinnable dropdown popup with clickable stars."""
        # Close any existing popup first
        self._close_popup()

        # Set popup active flag
        self._popup_active = True

        # Try to find and disable gallery scrollbars when popup opens
        try:
            root = self.winfo_toplevel()
            if hasattr(root, 'app'):
                app = root.app
                scrollbar_names = ['_gallery_scroll', '_gallery_fav_scroll', '_gallery_styled_scroll', '_gallery_manual_scroll']
                self._disabled_scrollbars = []

                for scrollbar_name in scrollbar_names:
                    if hasattr(app, scrollbar_name):
                        scrollbar = getattr(app, scrollbar_name)
                        # Store original command
                        if not hasattr(self, '_original_scrollbar_commands'):
                            self._original_scrollbar_commands = {}
                        try:
                            original_cmd = scrollbar.cget('command')
                            self._original_scrollbar_commands[scrollbar_name] = original_cmd
                            # Disable the scrollbar by setting command to None
                            scrollbar.configure(command=None)
                            self._disabled_scrollbars.append(scrollbar_name)
                        except Exception:
                            pass

                # Also disable canvas yscrollcommand
                canvas_names = ['gallery_canvas', 'gallery_fav_canvas', 'gallery_styled_canvas', 'gallery_manual_canvas']
                if not hasattr(self, '_original_canvas_yscroll'):
                    self._original_canvas_yscroll = {}

                for canvas_name in canvas_names:
                    if hasattr(app, canvas_name):
                        canvas = getattr(app, canvas_name)
                        try:
                            original_yscroll = canvas.cget('yscrollcommand')
                            self._original_canvas_yscroll[canvas_name] = original_yscroll
                            # Disable yscrollcommand
                            canvas.configure(yscrollcommand=None)
                        except Exception:
                            pass

                logger.info(f"Disabled gallery scrollbars for {self._category}")
        except Exception as e:
            logger.debug(f"Could not disable gallery scrollbars: {e}")

        logger.info(f"Showing starred popup for category: {self._category}")
        
        # Get theme-matching colors!
        colors = self._get_theme_colors()
        bg_color = colors['bg']
        fg_color = colors['fg']
        hover_bg = colors['hover']
        selected_bg = colors.get('selected_bg', hover_bg)
        selected_fg = colors.get('selected_fg', COLOR_WHITE)
        header_fg = colors['header_fg']
        sep_color = colors['separator']
        star_off = colors['star_off']
        star_on = colors['star_on']
        
        # Store current value to highlight the selected item
        current_val = self.get()
        
        # Create popup window (toplevel)
        self._popup_window = tk.Toplevel(self)
        self._popup_window.wm_overrideredirect(True)

        # CRITICAL: Make sure popup stays on top and visible!
        self._popup_window.wm_attributes('-topmost', True)
        self._popup_window.lift()
        self._popup_window.focus_force()

        # CRITICAL: Grab mouse globally to prevent events from propagating to gallery
        # grab_set_global is more aggressive than grab_set
        try:
            self._popup_window.grab_set_global()
        except Exception:
            # Fallback to regular grab if global grab fails
            self._popup_window.grab_set()
        
        self._popup_window.configure(bg=bg_color)

        # Position is computed by _position_popup() once the content has
        # been laid out — the old pre-layout height estimate used to flip
        # the popup above the field with a gap whenever it guessed wrong.
        
        # Create main frame
        frame = tk.Frame(self._popup_window, bg=bg_color)
        frame.pack(fill="both", expand=True)
        
        # === FILTER BOX + ITEM SECTIONS ===
        # The item sections are re-drawn on every keystroke, so they live in
        # their own frame instead of being packed onto the window directly.
        self._popup_filter_var = tk.StringVar()
        self._popup_filter_entry = None
        item_count = len([v for v in self._base_values if v])
        if item_count > FILTER_MIN_ITEMS:
            filter_wrap = tk.Frame(frame, bg=bg_color)
            filter_wrap.pack(fill="x", padx=8, pady=(8, 4))
            filter_entry = tk.Entry(
                filter_wrap,
                textvariable=self._popup_filter_var,
                font=("Segoe UI", 10),
                bg=hover_bg,
                fg=fg_color,
                insertbackground=fg_color,
                relief="flat",
                highlightthickness=1,
                highlightbackground=sep_color,
                highlightcolor=star_on,
            )
            filter_entry.pack(fill="x", ipady=3)
            filter_entry.bind("<Escape>", lambda e: self._close_popup())
            filter_entry.bind("<Return>", lambda e: self._select_first_match())
            filter_entry.bind("<KeyRelease>", lambda e: self._apply_popup_filter())
            self._popup_filter_entry = filter_entry

        self._popup_body = tk.Frame(frame, bg=bg_color)
        self._popup_body.pack(fill="both", expand=True)
        self._render_popup_items(self._popup_body, colors)

        # Hack to stop main gallery scrolling: force clear hover canvas
        try:
            root_win = self.winfo_toplevel()
            if hasattr(root_win, 'app') and hasattr(root_win.app, '_hover_canvas'):
                root_win.app._hover_canvas = None
        except Exception:
            pass

        # === MOUSE WHEEL SCROLLING (Windows/Linux) ===
        # Bind to the popup window itself. Because it's the Toplevel, it intercepts
        # scrolling over ANY widget inside the popup (stars, text labels, etc) BEFORE
        # it reaches the "all" bindtag, preventing the main gallery from scrolling.
        def _global_mousewheel_handler(event):
            if self._popup_canvas:
                self._on_mousewheel(event, self._popup_canvas)
            return "break"

        self._popup_window.bind("<MouseWheel>", _global_mousewheel_handler)
        self._popup_window.bind("<Button-4>", _global_mousewheel_handler)
        self._popup_window.bind("<Button-5>", _global_mousewheel_handler)

        # Force focus when mouse enters popup so Windows sends MouseWheel events here
        self._popup_window.bind("<Enter>", lambda e: self._popup_window.focus_set())
        
        # Close popup when clicking outside or losing focus
        def on_popup_click(event):
            # Only process if popup is still active and we're not selecting an item
            if not self._popup_active or not self._popup_window or self._selection_in_progress:
                return

            # Check if click is within the popup window
            try:
                x = self._popup_window.winfo_rootx()
                y = self._popup_window.winfo_rooty()
                w = self._popup_window.winfo_width()
                h = self._popup_window.winfo_height()

                ex = event.x_root
                ey = event.y_root

                # If click is outside popup bounds, close it
                if not (x <= ex <= x+w and y <= ey <= y+h):
                    self._close_popup()
            except Exception:
                # If popup window no longer exists, close it
                self._close_popup()

        # Close popup when it loses focus (this catches clicks outside when grab is active)
        def on_focus_out(event):
            if not self._popup_active or not self._popup_window or self._selection_in_progress:
                return
            # Give a small delay to allow the click to register, then close
            # only if focus truly left the popup (focus moving between the
            # popup's own rows fires FocusOut on the popup as well).
            self._popup_window.after(10, self._close_popup_if_focus_left)

        # Store reference to the handler
        self._popup_click_handler = on_popup_click

        # Bind to the popup window itself for click-outside detection
        # During a grab, all events are redirected to the grabbed window (the popup),
        # so root never receives them!
        self._popup_click_binding = self._popup_window.bind("<Button-1>", on_popup_click, add="+")

        # Bind focus-out to popup window (works with grab_set)
        self._popup_window.bind("<FocusOut>", on_focus_out)
        
        self._popup_window.bind("<Escape>", lambda e: self._close_popup())

        # Now that the content has a real size, dock the popup flush
        # against this combobox (below it, or above only when there is
        # genuinely no room below).
        self._position_popup()

        # Keyboard: start focus where typing should land - the filter box when
        # the list is long enough to have one, otherwise the popup itself so
        # Tab can reach the star buttons and item rows.
        try:
            if self._popup_filter_entry is not None:
                self._popup_filter_entry.focus_set()
            else:
                self._popup_window.focus_set()
        except Exception:
            pass
    
    def _position_popup(self) -> None:
        """Dock the popup flush against its combobox using the REAL size.

        Below the field by default; flips above only when the rendered
        popup genuinely doesn't fit underneath. Horizontal position is
        clamped to the screen with the true width (the old code guessed
        300px while the canvas can request up to ~420px).
        """
        win = self._popup_window
        if win is None or not win.winfo_exists():
            return
        try:
            win.update_idletasks()
            pw = max(1, win.winfo_reqwidth())
            ph = max(1, win.winfo_reqheight())
            cx = self.winfo_rootx()
            cy = self.winfo_rooty()
            ch = self.winfo_height()
            sw = win.winfo_screenwidth()
            sh = win.winfo_screenheight()

            # Below the combobox, flush against its bottom edge.
            x = cx
            y = cy + ch
            if y + ph > sh:
                above_y = cy - ph
                if above_y >= 0:
                    y = above_y
                else:
                    # Fits on neither side: use whichever has more room,
                    # pinned to the screen edge on that side.
                    y = max(4, sh - ph - 4) if (sh - (cy + ch)) < cy else 4
            if x + pw > sw:
                x = max(4, sw - pw - 4)
            win.wm_geometry(f"+{int(x)}+{int(y)}")
        except Exception as exc:
            logger.debug(f"Popup positioning failed: {exc}")

    def _render_popup_items(self, parent: tk.Frame, colors: dict) -> None:
        """Draw the favourite / recent / available sections.

        Called when the popup opens and again whenever the filter box changes,
        so the sections are rebuilt from scratch each time.
        """
        bg_color = colors["bg"]
        fg_color = colors["fg"]
        hover_bg = colors["hover"]
        selected_bg = colors.get("selected_bg", hover_bg)
        selected_fg = colors.get("selected_fg", COLOR_WHITE)
        header_fg = colors["header_fg"]
        sep_color = colors["separator"]
        star_off = colors["star_off"]
        star_on = colors["star_on"]
        current_val = self.get()

        filter_text = ""
        if getattr(self, "_popup_filter_var", None) is not None:
            filter_text = (self._popup_filter_var.get() or "").strip().lower()

        for child in list(parent.winfo_children()):
            child.destroy()
        self._popup_canvas = None
        parent.configure(bg=bg_color)

        def matches(val: str) -> bool:
            return not filter_text or filter_text in val.lower()

        pinned_list = _mgr.get_pinned(self._category) if _mgr else []
        recent_list = _mgr.get_recent(self._category) if _mgr else []

        pinned_items: list[str] = []
        recent_items: list[str] = []
        unpinned_items: list[str] = []
        for val in self._base_values:
            if not val or not matches(val):
                continue
            if val in pinned_list:
                pinned_items.append(val)
            elif val in recent_list:
                recent_items.append(val)
            else:
                unpinned_items.append(val)

        pinned_items.sort()
        unpinned_items.sort()
        recent_order = {val: idx for idx, val in enumerate(recent_list)}
        recent_items.sort(key=lambda val: recent_order.get(val, len(recent_order)))

        if not pinned_items and not recent_items and not unpinned_items:
            empty = tk.Label(
                parent, text=f"No match for \"{filter_text}\"",
                font=("Segoe UI", 9, "italic"), fg=header_fg, bg=bg_color,
                padx=10, pady=10,
            )
            empty.pack()
            return

        # === FAVORITES SECTION (if any pinned) ===
        if pinned_items:
            fav_header = tk.Label(
                parent, text=f"★ FAVORITES ({len(pinned_items)})",
                font=("Segoe UI", 9, "bold"), fg=star_on, bg=bg_color,
                anchor="w", padx=10, pady=6
            )
            fav_header.pack(fill="x")

            fav_sep = tk.Frame(parent, height=1, bg=sep_color)
            fav_sep.pack(fill="x", padx=5)

            for val in pinned_items:
                self._create_popup_row(
                    scrollable_parent=parent, value=val, is_pinned=True,
                    bg_color=bg_color, fg_color=fg_color, hover_bg=hover_bg,
                    selected_bg=selected_bg, selected_fg=selected_fg,
                    is_current=(val == current_val),
                    star_on=star_on, star_off=star_off
                )

            spacer = tk.Frame(parent, height=8, bg=bg_color)
            spacer.pack(fill="x")

        # === RECENTLY USED SECTION ===
        if recent_items:
            recent_header = tk.Label(
                parent, text=f"🕘 RECENTLY USED ({len(recent_items)})",
                font=("Segoe UI", 9, "bold"), fg=header_fg, bg=bg_color,
                anchor="w", padx=10, pady=6
            )
            recent_header.pack(fill="x")

            recent_sep = tk.Frame(parent, height=1, bg=sep_color)
            recent_sep.pack(fill="x", padx=5)

            for val in recent_items:
                self._create_popup_row(
                    scrollable_parent=parent, value=val, is_pinned=False,
                    bg_color=bg_color, fg_color=fg_color, hover_bg=hover_bg,
                    selected_bg=selected_bg, selected_fg=selected_fg,
                    is_current=(val == current_val),
                    star_on=star_on, star_off=star_off
                )

            spacer = tk.Frame(parent, height=8, bg=bg_color)
            spacer.pack(fill="x")

        # === AVAILABLE ITEMS SECTION ===
        if pinned_items or recent_items:
            avail_header = tk.Label(
                parent, text=f"Available Options ({len(unpinned_items)})",
                font=("Segoe UI", 9), fg=header_fg, bg=bg_color,
                anchor="w", padx=10, pady=4
            )
            avail_header.pack(fill="x")
        else:
            avail_header = tk.Label(
                parent, text="Click ☆ to add favorites",
                font=("Segoe UI", 8), fg=header_fg, bg=bg_color,
                anchor="w", padx=10, pady=4
            )
            avail_header.pack(fill="x")

        avail_sep = tk.Frame(parent, height=1, bg=sep_color)
        avail_sep.pack(fill="x", padx=5)

        # === SCROLLABLE AREA FOR UNPINNED ITEMS ===
        if unpinned_items:
            canvas_container = tk.Frame(parent, bg=bg_color)
            canvas_container.pack(fill="both", expand=True)

            popup_width = compute_popup_width(
                tkfont.Font(family="Segoe UI", size=10).measure,
                unpinned_items)
            canvas = tk.Canvas(canvas_container, bg=bg_color, highlightthickness=0, width=popup_width)
            scrollbar = ttk.Scrollbar(canvas_container, orient="vertical", command=canvas.yview)
            scrollable_frame = tk.Frame(canvas, bg=bg_color)

            scrollable_frame.bind(
                "<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
            )

            canvas.create_window((0, 0), window=scrollable_frame, anchor="nw", width=260)
            canvas.configure(yscrollcommand=scrollbar.set)

            for val in unpinned_items:
                self._create_popup_row(
                    scrollable_parent=scrollable_frame, value=val, is_pinned=False,
                    bg_color=bg_color, fg_color=fg_color, hover_bg=hover_bg,
                    selected_bg=selected_bg, selected_fg=selected_fg,
                    is_current=(val == current_val),
                    star_on=star_on, star_off=star_off
                )

            canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")

            item_height = 28
            max_height = min(280, len(unpinned_items) * item_height + 20)
            canvas.config(height=max_height)

            self._popup_canvas = canvas
        else:
            no_items = tk.Label(
                parent, text="All items are favorites! ★" if not filter_text else "No other matches",
                font=("Segoe UI", 9, "italic"), fg=header_fg, bg=bg_color,
                padx=10, pady=10
            )
            no_items.pack()
            self._popup_canvas = None

    def _apply_popup_filter(self) -> None:
        """Schedule a re-draw for the current filter text.

        Coalesced so holding a key does not rebuild the rows on every repeat.
        """
        if not self._popup_active or not self._popup_window:
            return
        if not getattr(self, "_popup_body", None):
            return
        job = getattr(self, "_filter_job", None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._filter_job = self.after(60, self._redraw_popup_body)

    def _redraw_popup_body(self) -> None:
        self._filter_job = None
        if not self._popup_active or not self._popup_window:
            return
        if not getattr(self, "_popup_body", None):
            return
        try:
            colors = self._get_theme_colors()
            self._render_popup_items(self._popup_body, colors)
            # Filtering changes the section heights — re-dock so the
            # popup stays attached to the combobox after every redraw.
            self.after_idle(self._position_popup)
        except Exception as exc:
            logger.debug(f"Popup filter failed: {exc}")

    def _visible_values(self) -> list[str]:
        """Values currently listed in the popup, in display order."""
        if not getattr(self, "_popup_body", None):
            return []
        values = []
        filter_text = ""
        if getattr(self, "_popup_filter_var", None) is not None:
            filter_text = (self._popup_filter_var.get() or "").strip().lower()
        for val in self._base_values:
            if val and (not filter_text or filter_text in val.lower()):
                values.append(val)
        return values

    def _select_first_match(self) -> str:
        """Enter in the filter box: take the first row that survives the filter."""
        matches = self._visible_values()
        if matches:
            pinned_list = _mgr.get_pinned(self._category) if _mgr else []
            recent_list = _mgr.get_recent(self._category) if _mgr else []
            ordered = ([v for v in matches if v in pinned_list]
                       + [v for v in matches if v in recent_list]
                       + [v for v in matches if v not in pinned_list and v not in recent_list])
            value = ordered[0]
            self.set(value)
            self._remember_choice(value)
            self._close_popup()
            self.event_generate("<<ComboboxSelected>>")
        return "break"

    def _remember_choice(self, value: str | None) -> None:
        """Add *value* to the recently-used row for this category."""
        if not _mgr or not value:
            return
        try:
            _mgr.push_recent(self._category, value)
        except Exception as exc:
            logger.debug(f"Could not remember choice: {exc}")

    def _on_value_chosen(self, event=None) -> None:
        """Remember a value picked with the keyboard or typed by hand."""
        try:
            self._remember_choice(self.get())
        except Exception:
            pass

    def _create_popup_row(self, scrollable_parent: tk.Frame | ttk.Frame, value: str, is_pinned: bool, 
                          bg_color: str, fg_color: str, hover_bg: str, star_on: str, star_off: str,
                          selected_bg: str | None = None, selected_fg: str | None = None, is_current: bool = False) -> None:
        """
        Create a single row in the popup with star + item label.
        If is_current, the row is highlighted with selected_bg/selected_fg.
        """
        # Use selected colors for the currently active item
        row_bg = selected_bg if is_current and selected_bg else bg_color
        row_fg = selected_fg if is_current and selected_fg else fg_color
        
        row = tk.Frame(scrollable_parent, bg=row_bg)
        row.pack(fill="x")
        
        # Star button (clickable!)
        star_text = PIN_MARKER_ON if is_pinned else PIN_MARKER_OFF
        star_fg = star_on if is_pinned else star_off
        # If row is highlighted, make star visible against selected_bg
        if is_current:
            star_fg = selected_fg if selected_fg else star_fg
        
        star_btn = tk.Label(
            row, text=star_text,
            font=("Segoe UI Emoji", 12),
            fg=star_fg, bg=row_bg,
            cursor="hand2",
            width=2
        )
        star_btn.pack(side="left", padx=(8, 4), pady=2)
        
        # Item label (selectable) - always display in lowercase
        item_label = tk.Label(
            row, text=value.lower(),
            font=("Segoe UI", 10),
            fg=row_fg, bg=row_bg,
            anchor="w",
            cursor="hand2"
        )
        item_label.pack(side="left", fill="x", expand=True, pady=2)
        
        # Star click handler - pin/unpin
        def on_star_click(event=None, val=value, btn=star_btn, lbl=item_label):
            self._selection_in_progress = True  # Flag that we're interacting with the popup
            if _mgr:
                now_pinned = _mgr.toggle_pin(self._category, val)
                
                if now_pinned:
                    # Just got pinned - update visual immediately
                    btn.config(text="★", fg=star_on)
                    # Rebuild after delay to move to favorites section
                    self.after(200, self._rebuild_popup)
                else:
                    # Just got unpinned - update visual
                    btn.config(text="☆", fg=star_off)
                    # Rebuild to move back to available section
                    self.after(200, self._rebuild_popup)
            
            # Reset flag after a short delay
            self.after(100, lambda: setattr(self, '_selection_in_progress', False))
            return "break"  # Prevent event propagation
        
        # Item select handler
        def on_item_click(event=None, val=value):
            self._selection_in_progress = True  # Flag that we're selecting an item
            self.set(val)
            self._remember_choice(val)
            self._close_popup()
            self.event_generate("<<ComboboxSelected>>")
            # Reset flag after a short delay to ensure click event completes
            self.after(100, lambda: setattr(self, '_selection_in_progress', False))
            return "break"  # Prevent event propagation to avoid conflicts
        
        # For currently selected item, hover stays on the selected color
        if is_current and selected_bg:
            hover_for_row = selected_bg
        else:
            hover_for_row = hover_bg
        
        # Bind events
        star_btn.bind("<Button-1>", on_star_click)
        # Hover colours must stay readable on light popup backgrounds:
        # plain white only where it contrasts, otherwise a readable
        # stand-in (darker gold for pinned, full text colour unpinned).
        _pinned_hover_fg = _theme_ensure_contrast(row_bg, COLOR_WHITE, "#b8860b")
        _unpinned_hover_fg = _theme_ensure_contrast(row_bg, "#AAAAAA", fg_color)
        star_btn.bind("<Enter>", lambda e, b=star_btn, p=is_pinned:
                      b.config(fg=_pinned_hover_fg if p else _unpinned_hover_fg))
        star_btn.bind("<Leave>", lambda e, b=star_btn, p=is_pinned, sf=star_fg: 
                      b.config(fg=sf))
        
        item_label.bind("<Button-1>", on_item_click)
        item_label.bind("<Enter>", lambda e, r=row: r.config(bg=hover_for_row))
        item_label.bind("<Leave>", lambda e, r=row, rb=row_bg: r.config(bg=rb))

        # Discoverability: explain what the star does
        Tooltip(star_btn, "Remove from favorites" if is_pinned else "Add to favorites")

        # Keyboard operable: Tab reaches the star and the item; Enter or
        # Space toggles the pin / selects the item (same handlers as the
        # mouse clicks). Each gets a visible focus ring.
        enable_keyboard_activation(star_btn, lambda: on_star_click(), row_bg)
        enable_keyboard_activation(item_label, lambda: on_item_click(), row_bg)
    
    def _rebuild_popup(self) -> None:
        """Rebuild popup content (after pinning)."""
        if self._popup_window and self._popup_window.winfo_exists():
            self._close_popup()
            self._show_popup()
    
    def _close_popup(self) -> None:
        """Close the popup."""
        # Set popup inactive flag first to prevent multiple close attempts
        self._popup_active = False

        # Remove click-outside bindings (no longer strictly necessary as window is destroyed, but good for cleanliness)
        try:
            if hasattr(self, '_popup_window') and self._popup_window and hasattr(self, '_popup_click_binding'):
                self._popup_window.unbind("<Button-1>", self._popup_click_binding)
                self._popup_click_binding = None
        except Exception:
            pass

        # Restore gallery scrollbars and canvas yscrollcommands
        try:
            root = self.winfo_toplevel()
            if hasattr(root, 'app'):
                app = root.app

                # Restore scrollbar commands
                if hasattr(self, '_original_scrollbar_commands'):
                    for scrollbar_name, original_cmd in self._original_scrollbar_commands.items():
                        if hasattr(app, scrollbar_name):
                            scrollbar = getattr(app, scrollbar_name)
                            try:
                                scrollbar.configure(command=original_cmd)
                            except Exception:
                                pass
                    self._original_scrollbar_commands = {}

                # Restore canvas yscrollcommands
                if hasattr(self, '_original_canvas_yscroll'):
                    for canvas_name, original_yscroll in self._original_canvas_yscroll.items():
                        if hasattr(app, canvas_name):
                            canvas = getattr(app, canvas_name)
                            try:
                                canvas.configure(yscrollcommand=original_yscroll)
                            except Exception:
                                pass
                    self._original_canvas_yscroll = {}

                logger.info(f"Restored gallery scrollbars")
        except Exception as e:
            logger.debug(f"Could not restore gallery scrollbars: {e}")

        if self._popup_window:
            try:
                # Release mouse grab before destroying
                self._popup_window.grab_release()
                self._popup_window.destroy()
            except Exception:
                pass
            self._popup_window = None

        # The popup_active flag will prevent the click handler from doing anything
        # No need to unbind - the flag handles it

        # Give focus back to the field so typing continues seamlessly
        try:
            if self._is_editable:
                self.focus_set()
        except Exception:
            pass
    
    def _refresh_from_pins(self) -> None:
        """Called when pins change externally."""
        # Update displayed values
        new_vals = self._build_display_values()
        self['values'] = new_vals
        
        # Restore current selection if possible
        current = self.get()
        if current and current.startswith(f"{PIN_MARKER_ON} "):
            # Already marked, keep it
            pass
        elif current and current.startswith("  "):
            # Has indent, check if should be starred now
            clean = current.strip()
            if _mgr and _mgr.is_pinned(self._category, clean):
                self.set(f"{PIN_MARKER_ON} {clean}")
    
    def get_clean_value(self) -> str:
        """Get value without markers."""
        val = self.get()
        return strip_pin_marker(val)
    
    def set_clean_value(self, value: str) -> None:
        """Set value with proper marker."""
        if not _mgr:
            self.set(value)
            return
        clean = strip_pin_marker(value)
        if _mgr.is_pinned(self._category, clean):
            self.set(f"{PIN_MARKER_ON} {clean}")
        else:
            self.set(f"  {clean}")


def create_pinned_combobox(parent, category: str, values: list[str], **kwargs) -> PinnedCombobox:
    """
    Factory function to create a PinnedCombobox.
    
    Args:
        parent: Parent widget
        category: Category string
        values: List of values
        **kwargs: Additional Combobox options
    
    Returns:
        PinnedCombobox instance
    """
    return PinnedCombobox(parent, category=category, values=values, **kwargs)


def build_pinned_settings_ui(parent, app) -> ttk.LabelFrame | None:
    """
    Build settings UI section showing pinned items per category.
    """
    if not _mgr:
        return None
    
    frame = ttk.LabelFrame(parent, text=f" {PIN_MARKER_ON} Favorite Dropdown Items ", padding=(12, 10))
    frame.pack(fill="x", pady=8)
    
    # Description
    desc = ttk.Label(
        frame,
        text=f"Open any dropdown and click {PIN_MARKER_OFF} next to items to mark them as favorites.\nPinned items appear at the top of each dropdown list.",
        font=app.small_font,
        wraplength=600
    )
    desc.pack(anchor="w", pady=(0, 12))
    
    # Show each category's pinned items
    for cat in PINNED_CATEGORIES:
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=2)
        
        # Category name
        cat_label = cat.replace("_", " ").title()
        ttk.Label(row, text=f"{cat_label}:", width=14).pack(side="left")
        
        # Pinned count/items
        pinned = _mgr.get_pinned(cat)
        if pinned:
            # Show up to 5 items
            text = ", ".join(f"★{p}" for p in pinned[:5])
            if len(pinned) > 5:
                text += f" (+{len(pinned)-5} more)"
            lbl = ttk.Label(row, text=text, foreground="#FFD700")
            lbl.pack(side="left", padx=(8, 0))
            
            # Clear button
            clear_btn = ttk.Button(
                row, text="✕", width=2,
                command=lambda c=cat: _clear_cat(c)
            )
            clear_btn.pack(side="right", padx=(4, 0))
            Tooltip(clear_btn, "Clear favorites for this category")
        else:
            ttk.Label(row, text="(no favorites)", foreground="gray").pack(side="left", padx=(8, 0))
    
    # Clear all
    btn_row = ttk.Frame(frame)
    btn_row.pack(fill="x", pady=10)
    
    clear_all_btn = ttk.Button(btn_row, text="Clear All Favorites", command=_clear_all)
    clear_all_btn.pack(side="left")
    Tooltip(clear_all_btn, "Remove favorites from every dropdown")
    
    return frame


def _clear_cat(cat: str) -> None:
    """Clear pins for one category."""
    if _mgr:
        _mgr._pins[cat] = []
        _mgr._save_pins()

def _clear_all() -> None:
    """Clear all pins."""
    from tkinter import messagebox
    if messagebox.askyesno("Clear All Favorites", "Remove all favorite items from all dropdowns?"):
        if _mgr:
            for cat in PINNED_CATEGORIES:
                _mgr._pins[cat] = []
            _mgr._save_pins()
