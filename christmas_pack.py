"""The Christmas pack: an opt-in slice of the prompt builder's option banks.

Mirrors the mobile app's toggle (Settings -> Appearance there; the checkbox
beside "Random Prompt" here). While it is on, every random draw and every
picker list comes from a curated festive set -- snow, candlelight,
red/green/gold, cozy scenes -- and nothing else. While it is off the banks are
untouched, so the rest of the year sees exactly the vocabulary it always did.

Three rules, carried over from the mobile module:

* a pack value the bank spells differently keeps the *bank's* spelling, so
  pinned stars, recipes and saved sessions still match what they stored;
* a pack value the bank has never heard of is added as-is -- the pack is the
  authority while it is on, and the fields accept free text anyway;
* a pack that will not load, or has nothing usable for a category, leaves
  that category alone. The dice must never go dead because a data file moved.
"""

from __future__ import annotations

import json
import logging
import random
from pathlib import Path
from typing import Iterable

from app_prompt_data import COLOR_FAMILIES, COLOR_VARIATIONS, PROMPT_MODE_LABEL_TO_VALUE
from utils import get_app_dir, load_config, save_config

logger = logging.getLogger(__name__)

# config.json key. Named like frog_sneak: a picker-behaviour switch the user owns.
CONFIG_KEY = "christmas_pack"

PACK_FILE = get_app_dir() / "christmas_pack.json"

# Categories the pack can narrow. "color" is special: the pack stores
# (family, variation) pairs, because the desktop deals those two rows apart.
CATEGORIES = ("mode", "subject", "setting", "style", "lighting", "color", "mood", "atmosphere")


def load_pack(path: Path | str | None = None) -> dict[str, list]:
    """Read the pack; {} when the file is missing or unreadable.

    No caching: the file is a couple of kilobytes and is read only when the
    dice is clicked or a picker is rebuilt.
    """
    source = Path(path) if path is not None else PACK_FILE
    try:
        with open(source, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.debug("christmas pack: cannot read %s: %s", source, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("christmas pack: %s is not a JSON object", source)
        return {}
    return {
        key: value
        for key, value in data.items()
        if isinstance(value, list) and not str(key).startswith("_")
    }


def is_enabled(config: dict | None = None) -> bool:
    """True when the user switched the pack on."""
    if config is None:
        try:
            config = load_config()
        except Exception as exc:  # an unreadable config must not break the dice
            logger.debug("christmas pack: config unavailable: %s", exc)
            return False
    return bool((config or {}).get(CONFIG_KEY, False))


def set_enabled(enabled: bool) -> bool:
    """Persist the toggle. Returns False when the write did not happen."""
    try:
        config = dict(load_config() or {})
        config[CONFIG_KEY] = bool(enabled)
        save_config(config)
        return True
    except Exception as exc:
        logger.warning("christmas pack: could not save setting: %s", exc)
        return False


def _pack_values(category: str, pack: dict | None = None) -> list:
    data = load_pack() if pack is None else pack
    return list(data.get(category) or [])


def _colour_value_to_family(value) -> str:
    """A colour pack entry as a family name ('crimson red' or ['crimson', ''])."""
    if isinstance(value, (list, tuple)):
        return str(value[0]).strip() if value else ""
    text = str(value).strip()
    if not text:
        return ""
    # "crimson red" -> the family is the part that exists in COLOR_FAMILIES.
    lowered = text.lower()
    matches = [family for family in COLOR_FAMILIES if family and family in lowered.split()]
    if matches:
        return matches[0]
    return lowered


def limit(category: str, options: Iterable[str], enabled: bool | None = None) -> list[str]:
    """The list a picker should offer: everything, or the pack's slice.

    *enabled* overrides the stored setting (tests and callers that already read
    it). A blank leading entry such as the colour picker's "" survives, because
    several call sites rely on it being first.
    """
    options = [str(option) for option in (options or [])]
    if enabled is None:
        enabled = is_enabled()
    if not enabled:
        return options

    values = _pack_values(category)
    if category == "mode":
        # The pack speaks labels ("Stylized"); STYLE_MODES holds values ("stylized").
        values = [PROMPT_MODE_LABEL_TO_VALUE.get(str(v).strip(), str(v).strip()) for v in values]
    elif category == "color":
        values = [_colour_value_to_family(v) for v in values]

    if not values:
        return options

    # Bank spelling wins, so pins and saved values keep matching.
    spelling = {}
    for option in options:
        text = option.strip()
        if text:
            spelling.setdefault(text.lower(), option)

    blanks = [option for option in options if not option.strip()]
    narrowed: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value).strip()
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        narrowed.append(spelling.get(text.lower(), text))

    return (blanks + narrowed) if narrowed else options


def colour_pairs(
    families: Iterable[str] | None = None,
    variations: Iterable[str] | None = None,
    pack: dict | None = None,
) -> list[tuple[str, str]]:
    """The pack's (family, variation) pairs, filtered to what the app accepts."""
    families = [f for f in (families if families is not None else COLOR_FAMILIES) if f]
    variations = [v for v in (variations if variations is not None else COLOR_VARIATIONS) if v]
    family_lookup = {f.lower(): f for f in families}
    variation_lookup = {v.lower(): v for v in variations}

    pairs: list[tuple[str, str]] = []
    for entry in _pack_values("color", pack):
        if isinstance(entry, (list, tuple)):
            raw_family, raw_variation = (str(entry[0]).strip(), str(entry[1]).strip() if len(entry) > 1 else "")
        else:
            raw_family, raw_variation = _colour_value_to_family(entry), ""
        family = family_lookup.get(raw_family.lower())
        if not family:
            continue
        variation = variation_lookup.get(raw_variation.lower(), "") if raw_variation else ""
        pair = (family, variation)
        if pair not in pairs:
            pairs.append(pair)
    return pairs


def pick_colour(picker=None, rng: random.Random | None = None) -> tuple[str, str]:
    """A pack colour pair, dealt fairly when a FairPicker is given.

    Falls back to the normal colour deal when the pack holds no usable pair,
    so the dice still produces a colour instead of an empty one.
    """
    pairs = colour_pairs()
    if not pairs:
        from random_pick import pick_colour_pair

        return pick_colour_pair(picker)

    if picker is not None:
        tokens = [f"{family}|{variation}" for family, variation in pairs]
        token = picker.pick("christmas_colour", tokens)
        family, _, variation = token.partition("|")
        return family, variation

    chooser = rng or random
    return chooser.choice(pairs)

