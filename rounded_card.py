"""Rounded, shadowed card surface for the gallery grid.

A ``tk.Frame`` card can only be a square with a hard 1px border, which is why
the gallery cards look flat next to the rounded buttons and entries.  This
widget paints its own background with Pillow (rounded corners, 1px edge, soft
drop shadow) and hosts the card's contents in ``body``.

Two details matter:

* The card is drawn *inset* by ``MARGIN`` so the blur has somewhere to fall.
  Without that the shadow is painted under the card and never seen - on the
  dark forest palette it is invisible anyway, the 1px edge does the work, but
  light themes get the depth.
* Children are gridded into ``body``, never the canvas, so a label with its
  own square background can never paint over a corner arc.

The gallery's selection highlight still calls
``card.config(bg=..., highlightbackground=..., highlightthickness=...)``;
those three options are intercepted here and redrawn as a rounded edge
instead of Tk's square focus ring.
"""

from __future__ import annotations

import logging
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

logger = logging.getLogger(__name__)

MARGIN = 4        # room around the card for the drop shadow
INNER = 7         # space between the card edge and its contents
RADIUS = 10       # corner radius
_BLUR = 5
_OFFSET_Y = 2
_OPACITY = 0.55

_IMAGE_CACHE: dict[tuple, Image.Image] = {}
_PHOTO_CACHE: dict[tuple, ImageTk.PhotoImage] = {}
_CACHE_LIMIT = 12


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = str(value).lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _lighten(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(min(255, int(c + (255 - c) * amount)) for c in color)


def _lighten_hex(value: str, amount: float) -> str:
    r, g, b = _lighten(_hex_to_rgb(value), amount)
    return f"#{r:02x}{g:02x}{b:02x}"


def _darken(color: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(max(0, int(c * (1.0 - amount))) for c in color)


def render_card(width: int, height: int, fill: str, ring: str | None = None,
                ring_width: int = 1, radius: int = RADIUS,
                margin: int = MARGIN, shadow: bool = True,
                highlight: bool = True, hover: bool = False) -> Image.Image:
    """Painted card: soft shadow, rounded fill, 1px edge, lifted top rim.

    Returns an RGBA image the full size of the widget, transparent outside
    the shadow.  Cached by geometry and colours, because a window resize asks
    for the same handful of sizes over and over.
    """
    key = (width, height, fill, ring, ring_width, radius, margin, shadow,
           highlight, hover)
    cached = _IMAGE_CACHE.get(key)
    if cached is not None:
        return cached

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    box = [margin, margin, width - margin, height - margin]
    if box[2] <= box[0] or box[3] <= box[1]:
        box = [0, 0, max(2, width), max(2, height)]

    if shadow:
        shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow_layer)
        sdraw.rounded_rectangle(
            [box[0], box[1] + _OFFSET_Y, box[2], box[3] + _OFFSET_Y],
            radius=radius, fill=(0, 0, 0, int(255 * _OPACITY)))
        img.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(_BLUR)))

    draw = ImageDraw.Draw(img)
    fill_rgb = _hex_to_rgb(fill)
    if hover:
        # Pointer is on the card: lift the face and edge a touch so every
        # card answers the mouse the same way.
        fill_rgb = _lighten(fill_rgb, 0.08)
    draw.rounded_rectangle(box, radius=radius, fill=fill_rgb + (255,))

    if ring:
        ring_rgb = _hex_to_rgb(ring)
        if hover:
            ring_rgb = _lighten(ring_rgb, 0.35)
        draw.rounded_rectangle(box, radius=radius,
                               outline=ring_rgb + (255,),
                               width=max(1, ring_width))

    if highlight:
        # A lighter rim along the top and a darker one along the bottom read
        # as a raised surface even where the shadow has nowhere to land.
        rim = _lighten(fill_rgb, 0.10)
        draw.arc([box[0] + 1, box[1] + 1,
                  box[0] + 1 + radius * 2, box[1] + 1 + radius * 2],
                 180, 270, fill=rim + (255,), width=1)
        draw.line([box[0] + radius, box[1], box[2] - radius, box[1]],
                  fill=rim + (200,), width=1)
        draw.line([box[0] + radius, box[3], box[2] - radius, box[3]],
                  fill=_darken(fill_rgb, 0.25) + (160,), width=1)

    if len(_IMAGE_CACHE) >= _CACHE_LIMIT:
        _IMAGE_CACHE.clear()
    _IMAGE_CACHE[key] = img
    return img


class RoundedCard(tk.Canvas):
    """Canvas card with rounded, shadowed edges; contents go in ``body``."""

    def __init__(self, parent, fill: str, ring: str | None = None,
                 ring_width: int = 1, surface: str | None = None,
                 radius: int = RADIUS, shadow: bool = True,
                 margin: int = MARGIN, inner: int = INNER,
                 lift_on_hover: bool = True, **kwargs):
        super().__init__(parent, highlightthickness=0, bd=0,
                         bg=surface or fill, **kwargs)
        self._fill = fill
        self._ring = ring
        self._ring_width = ring_width
        self._radius = radius
        self._shadow = shadow
        self._margin = margin
        self._inner = inner
        self._lift_on_hover = lift_on_hover
        self._photo = None
        self._redraw_job = None
        self._last_size = None
        self._hover = False

        self._image_id = self.create_image(0, 0, anchor="nw")

        inset = margin + inner
        self.body = tk.Frame(self, bg=fill, highlightthickness=0, bd=0)
        self.body.place(x=inset, y=inset, relwidth=1, relheight=1,
                        width=-2 * inset, height=-2 * inset)
        # Route body events through the card's own bindtags so clicks on
        # empty card space still fire the card-level <Button-1>/<Button-3>
        # handlers exactly like the old flat tk.Frame cards did.
        _tags = self.body.bindtags()
        self.body.bindtags((_tags[0], str(self)) + _tags[1:])
        self.body.bind("<Configure>", self._on_body_configure, add="+")
        self.bind("<Configure>", lambda _e: self._schedule_redraw(), add="+")

    # ── layout parity with the tk.Frame cards ──────────────────────────────
    def columnconfigure(self, index, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
        return self.body.grid_columnconfigure(index, **kw)

    def rowconfigure(self, index, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
        return self.body.grid_rowconfigure(index, **kw)

    # ── painting ──────────────────────────────────────────────────────────
    def _on_body_configure(self, _event=None):
        """Keep the canvas' requested size in step with its contents."""
        try:
            want_w = self.body.winfo_reqwidth() + 2 * (self._margin + self._inner)
            want_h = self.body.winfo_reqheight() + 2 * (self._margin + self._inner)
            if (want_w, want_h) != (self.winfo_reqwidth(), self.winfo_reqheight()):
                super().configure(width=want_w, height=want_h)
        except Exception:
            logger.debug("card sizing failed", exc_info=True)

    def _schedule_redraw(self):
        if self._redraw_job is None:
            try:
                self._redraw_job = self.after_idle(self._redraw)
            except Exception:
                self._redraw_job = None

    def _redraw(self):
        self._redraw_job = None
        try:
            width, height = self.winfo_width(), self.winfo_height()
            if width < 2 or height < 2:
                return
            if (width, height, self._hover) == self._last_size and self._photo is not None:
                return
            key = (width, height, self._fill, self._ring, self._ring_width,
                   self._radius, self._margin, self._shadow, self._hover)
            photo = _PHOTO_CACHE.get(key)
            if photo is None:
                photo = ImageTk.PhotoImage(
                    render_card(width, height, self._fill, self._ring,
                                self._ring_width, self._radius,
                                self._margin, self._shadow,
                                hover=self._hover))
                if len(_PHOTO_CACHE) >= _CACHE_LIMIT:
                    _PHOTO_CACHE.clear()
                _PHOTO_CACHE[key] = photo
            self._photo = photo
            self.itemconfigure(self._image_id, image=photo)
            self._last_size = (width, height, self._hover)
        except Exception:
            logger.debug("card redraw failed", exc_info=True)

    # ── hover ─────────────────────────────────────────────────────────────
    def set_hover(self, on: bool) -> None:
        """Lift the card while the pointer is on it (any child counts)."""
        if not self._lift_on_hover:
            return
        on = bool(on)
        if on == self._hover:
            return
        self._hover = on
        self._last_size = None
        self._sync_content_bg()
        self._schedule_redraw()

    def _content_bg(self) -> str:
        """Background the card's contents should show right now."""
        if self._hover:
            return _lighten_hex(self._fill, 0.08)
        return self._fill

    def _sync_content_bg(self) -> None:
        """Repaint body + content widgets so they track fill/hover state.

        Selection highlight and hover both drive the card face through
        ``_fill``; the labels and heart button inside ``body`` carry their
        own square backgrounds, so they must be repainted to match or the
        card shows mismatched patches.
        """
        bg = self._content_bg()
        try:
            self.body.configure(bg=bg)
        except Exception:
            pass
        try:
            for child in self.body.winfo_children():
                if isinstance(child, (tk.Label, tk.Button)):
                    child.configure(bg=bg)
        except Exception:
            logger.debug("card content bg sync failed", exc_info=True)

    # ── theming ───────────────────────────────────────────────────────────
    def retheme(self, fill: str, ring: str | None = None,
                surface: str | None = None) -> None:
        """Repaint for a new palette (called from apply_theme)."""
        self._fill = fill
        self._ring = ring
        self._sync_content_bg()
        if surface:
            super().configure(bg=surface)
        self._last_size = None
        self._schedule_redraw()

    # ── tk option interception ────────────────────────────────────────────
    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        for key, attr in (("bg", "_fill"), ("background", "_fill"),
                          ("highlightbackground", "_ring"),
                          ("highlightthickness", "_ring_width")):
            if key in kw:
                setattr(self, attr, kw.pop(key))
        if kw:
            super().configure(**kw)
        if getattr(self, "body", None) is not None:
            self._sync_content_bg()
        self._last_size = None
        self._schedule_redraw()
        return None

    config = configure

    def cget(self, key):
        if key in ("bg", "background"):
            return self._fill
        if key == "highlightbackground":
            return self._ring
        if key == "highlightthickness":
            return self._ring_width
        return super().cget(key)


def install_card_hover(root: tk.Misc) -> None:
    """Lighten every RoundedCard while the pointer is anywhere on it.

    Bound once via ``bind_all`` rather than per-widget so card contents
    created lazily (deferred thumbnails, heart buttons) are covered
    automatically.  Enter/Leave only fire when crossing widget boundaries,
    so the per-event cost is a short walk up the widget ancestry.
    """
    def _card_of(widget):
        try:
            w = widget
            while w is not None:
                if isinstance(w, RoundedCard):
                    return w
                parent = w.winfo_parent()
                if not parent:
                    return None
                w = w.nametowidget(parent)
        except Exception:
            return None
        return None

    def _on_enter(event):
        card = _card_of(event.widget)
        if card is not None:
            card.set_hover(True)

    def _on_leave(event):
        card = _card_of(event.widget)
        if card is not None:
            card.set_hover(False)

    root.bind_all("<Enter>", _on_enter, add="+")
    root.bind_all("<Leave>", _on_leave, add="+")
