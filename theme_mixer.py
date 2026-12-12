"""
theme_mixer.py
--------------
Subject-locking wallpaper theme mixer for FrogPaper.
Keeps literal user subjects like cat, frog from being replaced by random pool subjects.
"""

import json
import random
import re
import logging

from utils import get_app_dir, get_bundle_dir

import christmas_pack  # opt-in festive narrowing (see christmas_pack.py)

logger = logging.getLogger(__name__)

# Import keyword expansion system
try:
    from keyword_expander import get_keyword_expander
    KEYWORD_EXPANSION_AVAILABLE = True
except ImportError:
    KEYWORD_EXPANSION_AVAILABLE = False

# Import prompt validator for strengthening
try:
    from prompt_validator import strengthen_color, strengthen_mood, strengthen_mood_for_subject as _mood_subj
    VALIDATOR_AVAILABLE = True
except ImportError:
    VALIDATOR_AVAILABLE = False
    def _mood_subj(mood: str) -> str:  # noqa: F811
        return mood.split()[0] if mood else mood

# Pre-compile regex for tokenization (perf: avoid recompiling on every tokenize_keywords call)
_TOKENIZE_SPLIT_PATTERN = re.compile(r"[\s,;/|_-]+")

BASE_DIR = get_app_dir()
BUNDLE_DIR = get_bundle_dir()
KEYWORDS_FILE = BUNDLE_DIR / "keywords.json"
FALLBACK_FILE = BUNDLE_DIR / "keywords.txt"

CATEGORY_HINTS = {
    "subjects": [
        "frog", "cat", "cats", "kitten", "kittens", "robot", "skull", "dragon", "wizard", "hacker", "logo",
        "emblem", "mascot", "samurai", "ninja", "doll", "voodoo",
        "forest", "woods", "tree", "trees", "jungle", "mountain", "lake", "river",
        "castle", "temple", "city", "street", "room", "desk", "astronaut", "space", "airship",
        "island", "car", "mecha", "spirit", "survivor", "mushroom"
    ],
    "styles": [
        "cyberpunk", "psychedelic", "synthwave", "vapor", "noir", "futuristic",
        "glossy", "gamer", "poster", "cinematic", "retro", "cute", "realistic",
        "fantasy", "dark fantasy", "painterly", "surreal", "anime", "ghibli", 
        "oil", "watercolor", "3d", "render", "poly", "sketch", "pop art", "isometric"
    ],
    "tech_elements": [
        "terminal", "monitor", "screen", "code", "hud", "rgb", "circuit", "rog",
        "gaming", "carbon", "display", "ui", "computer", "workstation", "editing", "photoshop"
    ],
    "mood": [
        "cozy", "trippy", "moody", "dreamy", "mysterious", "electric", "playful",
        "hypnotic", "chill", "badass", "luxurious", "zen", "bold", "dark", "epic",
        "nostalgic", "melancholic", "triumphant", "peaceful", "ethereal", "chaotic"
    ],
    "colors": [
        "purple", "green", "magenta", "black", "emerald", "blue", "pink",
        "red", "silver", "lavender", "teal", "crimson", "scarlet", "gold",
        "pastel", "monochrome", "rainbow", "sepia"
    ],
    "lighting": [
        "neon", "underglow", "volumetric", "monitor glow", "blacklight", "backlight",
        "bloom", "reflections", "rim light", "sunset", "moonlight", "misty light",
        "golden hour", "glare", "bioluminescence"
    ],
    "atmosphere": [
        "fog", "mist", "particles", "glitch", "vapor", "embers", "haze",
        "rain", "snow", "forest fog", "dust", "stardust"
    ],
    "composition": [
        "centered", "symmetrical", "wide", "cinematic", "portrait", "landscape",
        "wallpaper", "desktop", "negative space"
    ],
}

SUBJECT_ALIASES = {
    "forest": "crimson forest landscape",
    "woods": "dense forest landscape",
    "tree": "dramatic woodland scene",
    "trees": "towering forest canopy",
    "jungle": "lush jungle environment",
    "mountain": "cinematic mountain vista",
    "lake": "reflective lake landscape",
    "river": "misty river scene",
    "castle": "dark fantasy castle",
    "temple": "mysterious temple ruins",
    "city": "neon cityscape",
    "street": "rainy neon street",
    "room": "cozy interior scene",
    "desk": "creative desk setup",
    "tree frog": "detailed tree frog on branch",
    "poison dart frog": "vibrant poison dart frog on leaf",
    "peeker frog": "curious peeker frog peeking from behind",
    "glowing frog": "bioluminescent glowing frog",
    "desert frog": "hardy desert frog in sand dunes",
    "red-eyed frog": "striking red-eyed tree frog",
    "frog": "frog",
    "toad": "squat toad with rough warty skin, parotoid glands behind eyes, broader head, terrestrial stance",
    "bullfrog": "large bullfrog with wide mouth",
    "tree toad": "tree toad climbing on branch",
    "horned toad": "horned lizard with spiky scales",
    "fire-bellied toad": "fire-bellied toad with bright orange belly",
    "golden toad": "golden toad with shiny golden skin",
    "giant toad": "giant toad with massive body",
    "cute toad": "cute toad with friendly expression",
    "fantasy toad": "fantasy toad with magical aura",
    "cat": "cat",
    "cats": "cats",
    "kitten": "kitten",
    "kittens": "kittens",
    "voodoo": "voodoo doll",
    "doll": "voodoo doll",
    # Enhanced theme aliases for better anchoring
    "witch": "mystical witch character",
    "wizard": "powerful wizard character",
    "martian colony": "mars colony settlement",
    "underwater city": "submerged aquatic city",
    "forest spirit": "ethereal forest spirit",
    "humanoid": "humanoid character",
    "character": "character portrait",
    # Mythical creatures with strong identity constraints
    "banshee": "banshee spirit with flowing spectral form, ghostly female figure with tattered robes, pale translucent skin, hollow eyes, long disheveled hair, screaming mouth, ethereal wraith-like appearance",
    "dragon": "dragon with reptilian scales, massive wings, serpentine body, sharp claws, horned head, breathing fire",
    "phoenix": "phoenix with brilliant plumage, fiery wings, burning tail, rising from flames, immortal bird",
    "kraken": "kraken with massive tentacles, giant cephalopod, deep sea monster, beak, suckers",
    "unicorn": "unicorn with single spiraling horn, white horse body, magical mane, ethereal glow",
    "griffon": "griffon with eagle head and wings, lion body, talons, beak, majestic hybrid creature",
    "leviathan": "leviathan with massive serpentine body, sea dragon, aquatic monster, scales, fins",
    "chimera": "chimera with lion head, goat body, snake tail, multi-headed hybrid monster",
    "demon lord": "demon lord with horns, dark armor, menacing presence, infernal features, supernatural entity",
    "ancient god": "ancient god with divine radiance, powerful aura, supernatural form, deity",
    "void titan": "void titan with cosmic energy, dark matter form, eldritch features, otherworldly entity",
    "elder treant": "elder treant with ancient bark, massive tree form, gnarled branches, leafy canopy, sentient plant",
    "sea serpent": "sea serpent with elongated body, scales, fins, aquatic reptile, ocean monster",
    "angel of war": "angel of war with wings, armor, divine weapons, radiant form, celestial warrior",
    "forgotten deity": "forgotten deity with ancient robes, mystical symbols, divine presence, obscured face",
}

COMPOUND_SUBJECTS = {
    ("frog", "lily"): "vibrant frog sitting on a vibrant green lily pad in a peaceful pond",
    ("frog", "pond"): "frog in a peaceful pond setting",
    ("frog", "rainforest"): "tree frog in rainforest canopy",
    ("frog", "desert"): "desert frog in sand dunes",
    ("frog", "swamp"): "frog in bioluminescent swamp",
    ("tree", "frog"): "detailed tree frog on branch",
    ("poison", "frog"): "vibrant poison dart frog on leaf",
    ("black", "cat"): "black cat",
    ("silver", "cat"): "silver cat",
    ("voodoo", "doll"): "handmade voodoo doll",
}

STYLE_ALIASES = {
    "bold": "cinematic",
    "red": "cinematic",
    "forest": "dark fantasy",
    "woods": "dark fantasy",
    "cat": "high-detail animal portrait",
    "cyber": "cyberpunk",
    "cozy": "cozy vapor lounge",
    "realistic": "realistic",
    "cute": "cute cinematic render",
}

MOOD_ALIASES = {
    "bold": "bold",
    "red": "moody",
    "forest": "mysterious",
    "cozy": "cozy",
    "cyber": "electric",
    "cat": "playful",
    "dark": "moody",
    "luxury": "luxurious",
    "luxurious": "luxurious",
}

COLOR_ALIASES = {
    "red": "crimson red",
    "crimson": "crimson red",
    "scarlet": "crimson red",
    "purple": "neon purple",
    "green": "emerald",
    "emerald": "emerald green",
    "emerald greens": "emerald green",
    "jade": "jade green",
    "verdant": "verdant green",
    "lush": "lush green",
    "forest": "forest green",
    "teal": "teal green",
    "blue": "electric blue",
    "pink": "hot pink",
    "black": "midnight black",
    "silver": "silver chrome",
    "gold": "golden glow",
}

LIGHTING_ALIASES = {
    "forest": "misty light shafts",
    "red": "cinematic bloom",
    "cyber": "neon rim light",
    "cozy": "soft lounge lighting",
    "dark": "smoky backlight",
    "glossy": "glossy reflections",
    "cat": "soft portrait lighting",
}

ATMOSPHERE_ALIASES = {
    "forest": "forest fog",
    "woods": "forest fog",
    "red": "embers in air",
    "cyber": "holographic mist",
    "cozy": "soft dreamy haze",
    "cat": "soft atmospheric depth",
    "fog": "low valley fog with swirling mist",
    "valley": "epic foggy valley",
}

COMPOSITION_ALIASES = {
    "forest": "wide cinematic desktop wallpaper framing",
    "woods": "wide cinematic desktop wallpaper framing",
    "landscape": "wide cinematic desktop wallpaper framing",
    "city": "wide cinematic desktop wallpaper framing",
    "cat": "close-up portrait with clean side space for desktop icons",
    "cozy": "cozy room scene with foreground subject and back wall tech",
}

SCENIC_WORDS = {
    "forest", "woods", "tree", "trees", "jungle", "mountain", "lake", "river",
    "castle", "temple", "city", "street", "landscape"
}
TECH_TRIGGER_WORDS = {
    "cyber", "rog", "terminal", "monitor", "screen", "code", "hud", "rgb",
    "gaming", "computer", "workstation", "editing", "photoshop"
}
SUBJECT_PRIORITY_WORDS = {"frog", "tree frog", "poison dart frog", "peeker frog", "glowing frog", "desert frog", "red-eyed frog", "cat", "cats", "kitten", "kittens", "skull", "dragon", "wizard", "robot", "voodoo", "doll"}
STOPWORDS = {"a", "an", "the", "and", "with", "in", "on", "for", "of"}


_KEYWORDS_CACHE = None
_KEYWORD_EXPANDER = None  # Lazy-init once (perf: avoids repeated expander instantiation)


def load_keywords() -> dict:
    global _KEYWORDS_CACHE
    if _KEYWORDS_CACHE is not None:
        return _KEYWORDS_CACHE

    app_dir = get_app_dir()
    candidates = [
        KEYWORDS_FILE,
        FALLBACK_FILE,
        app_dir / "keywords.json",
        app_dir / "keywords.txt",
    ]
    for path in candidates:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            _KEYWORDS_CACHE = {k: v for k, v in data.items() if not k.startswith("_")}
            return _KEYWORDS_CACHE
    raise FileNotFoundError("Could not find keywords.json or keywords.txt")


def get_lazy_keyword_expander():
    """Get or create the keyword expander singleton (lazy-init for perf)."""
    global _KEYWORD_EXPANDER
    if _KEYWORD_EXPANDER is None and KEYWORD_EXPANSION_AVAILABLE:
        try:
            _KEYWORD_EXPANDER = get_keyword_expander()
        except Exception as e:
            logger.warning("Could not initialize keyword expander: %s", e)
    return _KEYWORD_EXPANDER


MULTI_WORD_PHRASES = [
    # lighting
    "golden hour", "misty light", "monitor glow", "rim light", "bioluminescence",
    "soft lounge lighting", "studio reflections", "cinematic bloom", "soft portrait lighting",
    # atmosphere
    "forest fog", "holographic mist", "soft dreamy haze", "soft atmospheric depth",
    # subjects
    "cyber ninja", "floating island", "racing car", "giant mecha", "dark fantasy",
    "pop art", "oil painting",
    # styles
    "dark fantasy", "pop art", "oil painting", "watercolor", "3d render",
]

def tokenize_keywords(user_keywords) -> list[str]:
    if not user_keywords:
        return []
    if isinstance(user_keywords, str):
        raw = user_keywords
    else:
        raw = " ".join(str(x) for x in user_keywords)
    raw_lower = raw.lower()

    # Extract multi-word phrases first, replace them with a placeholder token
    found_phrases = []
    for phrase in sorted(MULTI_WORD_PHRASES, key=len, reverse=True):
        if phrase in raw_lower:
            found_phrases.append(phrase)
            raw_lower = raw_lower.replace(phrase, "")

    # Tokenize remaining single words using pre-compiled regex
    parts = _TOKENIZE_SPLIT_PATTERN.split(raw_lower)
    tokens = [p.strip() for p in parts if p.strip()]

    return found_phrases + tokens


def classify_keyword(word: str) -> str:
    w = word.lower().strip()
    if w in COLOR_ALIASES or w in CATEGORY_HINTS["colors"]:
        return "colors"
    if w in MOOD_ALIASES or w in CATEGORY_HINTS["mood"]:
        return "mood"
    if w in STYLE_ALIASES or any(hint in w or w in hint for hint in CATEGORY_HINTS["styles"]):
        return "styles"
    if w in LIGHTING_ALIASES or any(hint in w or w in hint for hint in CATEGORY_HINTS["lighting"]):
        return "lighting"
    if w in ATMOSPHERE_ALIASES or any(hint in w or w in hint for hint in CATEGORY_HINTS["atmosphere"]):
        return "atmosphere"
    if w in COMPOSITION_ALIASES or any(hint in w or w in hint for hint in CATEGORY_HINTS["composition"]):
        return "composition"
    if w in TECH_TRIGGER_WORDS or any(hint in w or w in hint for hint in CATEGORY_HINTS["tech_elements"]):
        return "tech_elements"
    # Multi-word phrase fallback — check if the phrase contains a known subject hint
    for hint in CATEGORY_HINTS["subjects"]:
        if hint in w:
            return "subjects"
    return "subjects"


def sort_user_keywords(user_keywords) -> dict:
    buckets = {cat: [] for cat in CATEGORY_HINTS}
    tokens = tokenize_keywords(user_keywords)
    for word in tokens:
        buckets[classify_keyword(word)].append(word)
    return buckets


def choose_from_alias_or_pool(tokens: list[str], alias_map: dict, pool: list[str], fallback: str = "") -> str:
    alias_hits = [alias_map[t] for t in tokens if t in alias_map]
    if alias_hits:
        return random.choice(alias_hits)
    if tokens:
        return random.choice(tokens)
    if pool:
        return random.choice(pool)
    return fallback


def detect_compound_subject(tokens: list[str]) -> str:
    token_set = set(tokens)
    for pair, subject in COMPOUND_SUBJECTS.items():
        if all(part in token_set for part in pair):
            return subject
    return ""


def lock_subject(tokens: list[str]) -> str:
    priority = [t for t in tokens if t in SUBJECT_PRIORITY_WORDS]
    if not priority:
        return ""
    if len(priority) >= 2 and tuple(priority[:2]) in COMPOUND_SUBJECTS:
        return COMPOUND_SUBJECTS[tuple(priority[:2])]
    if len(priority) == 1:
        return SUBJECT_ALIASES.get(priority[0], priority[0])
    resolved = []
    for t in priority[:3]:
        resolved.append(SUBJECT_ALIASES.get(t, t))
    return " and ".join(dict.fromkeys(resolved))


def should_include_tech(tokens: list[str]) -> bool:
    return any(t in TECH_TRIGGER_WORDS for t in tokens)


# Subject-specific negative constraints to prevent drift and substitutions
_SUBJECT_NEGATIVES = {
    "banshee": "owl, bird, eagle, hawk, raven, crow, falcon, any bird species, beak, feathers, wings, talons, animal, creature, beast",
    "dragon": "lizard, snake, crocodile, alligator, dinosaur, reptile, iguana, komodo, monitor lizard",
    "phoenix": "eagle, hawk, falcon, peacock, regular bird, parrot, flamingo, any non-phoenix bird",
    "kraken": "octopus, squid, jellyfish, fish, whale, shark, dolphin, sea creature, marine animal",
    "unicorn": "horse, pony, donkey, mule, zebra, regular equine, hornless horse",
    "griffon": "eagle, lion, regular bird, regular cat, panther, tiger, leopard",
    "leviathan": "whale, shark, fish, dolphin, sea serpent, regular sea creature",
    "chimera": "lion, goat, snake, regular animal, hybrid creature without three heads",
    "demon lord": "human, mortal, regular person, angel, divine being, saint",
    "ancient god": "human, mortal, regular person, demon, devil, evil entity",
    "void titan": "human, mortal, regular person, alien, robot, machine",
    "elder treant": "tree, plant, bush, shrub, regular vegetation without face",
    "sea serpent": "snake, eel, fish, shark, whale, regular aquatic reptile",
    "angel of war": "human, mortal, regular person, demon, devil, fallen angel",
    "forgotten deity": "human, mortal, regular person, statue, sculpture, inanimate object",
}


def get_subject_negatives(subject: str) -> str:
    """Get subject-specific negative constraints to prevent drift."""
    subject_lower = subject.lower().strip()
    for key, negatives in _SUBJECT_NEGATIVES.items():
        if key in subject_lower:
            return negatives
    return ""


# ═══════════════════════════════════════════════════════════════════════════
#  SUBJECT → SETTING BIAS
#  Maps underwater/aquatic subjects to compatible settings so they don't
#  end up floating in forests or perched on clifftops.
#  Each entry lists settings that work well with that subject type.
# ═══════════════════════════════════════════════════════════════════════════
_SUBJECT_SETTING_BIAS = {
    "underwater": [
        "kelp forest underwater",
        "underwater city",
        "underwater research station",
        "sea cave with glowing tide pools",
        "sunken elven city",
        "coral reef in outer space",
        "ocean suspended in mid-air",
        "swamp",
        "misty pond",
        "bioluminescent swamp",
        "mangrove swamp at dusk",
        "lily pad marsh",
        "pirate cove at dusk",
        "lighthouse on stormy coast",
        "Viking longhouse by sea",
    ],
    "flying": [
        "sky above clouds",
        "mountain peak",
        "cliff edge",
        "eagle nest on cliff",
        "fog-covered mountain ridge",
        "sky fortress above clouds",
        "floating island",
        "inverted city above clouds",
    ],
}


def get_biased_setting(subject: str, setting: str, explicit_setting: bool) -> str:
    """If the subject requires a specific type of setting and no explicit
    setting was chosen by the user, pick one from the biased pool.

    Returns the (possibly overridden) setting string.
    """
    if explicit_setting and setting:
        return setting  # User explicitly chose a setting — respect it

    subject_lower = subject.lower()

    # Check each bias category
    for trigger_keywords, biased_settings in _SUBJECT_SETTING_BIAS.items():
        if trigger_keywords == "underwater":
            # Underwater triggers: kraken, leviathan, sea serpent, shark,
            # octopus, jellyfish, fish, whale, dolphin, submarine, etc.
            underwater_tokens = [
                "kraken", "leviathan", "sea serpent", "shark", "whale",
                "dolphin", "octopus", "squid", "jellyfish", "seahorse",
                "fish", "coral", "turtle", "crab", "lobster", "eel",
                "manatee", "ray", "narwhal", "pufferfish", "angelfish",
                "clownfish", "starfish", "submarine",
            ]
            if any(token in subject_lower for token in underwater_tokens):
                return random.choice(biased_settings)

        elif trigger_keywords == "flying":
            flying_tokens = [
                "eagle", "hawk", "falcon", "raven", "crow", "owl",
                "dragon", "phoenix", "griffon", "pterodactyl",
            ]
            if any(token in subject_lower for token in flying_tokens):
                return random.choice(biased_settings)

    return setting


def get_theme_scene_mapping(subject: str) -> dict:
    """Get theme-specific scene mapping for stronger anchoring."""
    subject_lower = subject.lower()

    # Underwater creature themes — add aquatic scene anchoring
    underwater_creatures = [
        "kraken", "leviathan", "sea serpent", "shark", "whale", "dolphin",
        "octopus", "squid", "jellyfish", "seahorse", "turtle", "crab",
        "lobster", "eel", "manatee", "ray", "narwhal", "submarine",
    ]
    if any(creature in subject_lower for creature in underwater_creatures):
        return {
            "focus": "creature",
            "scene_elements": [
                "underwater setting", "deep ocean", "aquatic atmosphere",
                "caustic light", "bubbles", "water current", "bioluminescent glow",
            ],
            "avoid": ["sky", "cloud", "mountain", "forest", "land", "ground",
                       "grass", "tree", "building interior", "studio", "table"]
        }

    # Character/creature themes
    if any(char in subject_lower for char in ["witch", "wizard", "humanoid", "character"]):
        return {
            "focus": "character",
            "scene_elements": ["mystical setting", "character pose", "magical atmosphere"],
            "avoid": ["glass", "bottle", "table", "props", "studio"]
        }
    
    # Environmental themes
    elif "martian colony" in subject_lower:
        return {
            "focus": "environmental",
            "scene_elements": ["Mars terrain", "regolith", "habitat domes", "dusty horizon", "red planet atmosphere"],
            "avoid": ["glass", "bottle", "studio", "product", "table"]
        }
    
    elif "underwater city" in subject_lower:
        return {
            "focus": "environmental", 
            "scene_elements": ["submerged architecture", "bubbles", "caustic light", "aquatic atmosphere", "deep ocean setting"],
            "avoid": ["glass", "bottle", "studio", "product"]
        }
    
    elif "forest spirit" in subject_lower or any(forest in subject_lower for forest in ["forest", "woods", "tree"]):
        return {
            "focus": "environmental",
            "scene_elements": ["woodland", "roots", "mist", "moss", "ancient trees", "natural atmosphere"],
            "avoid": ["glass", "bottle", "studio", "product", "modern"]
        }
    
    # Default mapping
    return {
        "focus": "general",
        "scene_elements": ["atmospheric setting", "detailed environment"],
        "avoid": ["glass", "bottle", "studio props"]
    }


def _article(word: str) -> str:
    """Return 'an' if word starts with a vowel sound, else 'a'."""
    return "an" if word and word[0].lower() in "aeiou" else "a"


def _color_phrase(color: str) -> str:
    """Return color already-complete or append ' palette' only for bare single words."""
    if not color:
        return color
    cl = color.lower()
    if "palette" in cl or "tones" in cl or "hues" in cl:
        return color
    return f"{color} palette"


_ENV_SUBJECT_TOKENS = {
    "underwater city", "ancient temple", "ancient ruins", "spaceship cockpit",
    "steampunk laboratory", "martian colony", "retro arcade", "castle on a cliff",
    "wizard tower", "neon street market", "forest shrine", "floating island",
    "crystal cave", "ethereal meadow", "sacred grove", "mystic ruins",
    "bioluminescent swamp", "misty pond", "rainforest canopy", "lily pad marsh",
    "desert dune", "snowy tundra", "urban sewer", "volcanic lava", "swamp",
    "landscape", "cityscape", "mountain", "lake",
}


def build_sentence(subject: str, style: str, mood: str, color: str, lighting: str, atmosphere: str, tech: str, scenic_mode: bool, setting: str = "", subject_lock: bool = False, explicit_setting: bool = False) -> tuple[str, str]:
    """Build prompt sentence and return (sentence, subject_negatives)."""
    # Get theme-specific mapping
    theme_mapping = get_theme_scene_mapping(subject)
    
    # Get subject-specific negative constraints
    subject_negatives = get_subject_negatives(subject)

    # If the subject is itself a location/environment, treat it as scenic.
    # Also drop the extra setting to avoid two locations colliding
    # (e.g. "underwater city in a forest shrine" makes no sense).
    # UNLESS the setting is explicitly provided by the user - in that case, keep it
    subject_lower = subject.lower().strip()
    if any(env in subject_lower for env in _ENV_SUBJECT_TOKENS) and not explicit_setting:
        scenic_mode = True
        setting = ""        # subject IS the setting; don't add a second one
        atmosphere = ""     # suppress atmosphere too — one environment is enough

    # If frog + atmosphere (no tech), prefer scenic mode
    frog_detected = "frog" in subject_lower
    has_atmosphere = bool(atmosphere and atmosphere.strip())
    has_tech = bool(tech and tech.strip())

    if frog_detected and has_atmosphere and not has_tech:
        scenic_mode = True

    # Filter out prop-heavy elements based on theme mapping
    avoid_terms = theme_mapping["avoid"]
    
    def filter_element(element: str) -> bool:
        if not element:
            return False
        element_lower = element.lower()
        return not any(avoid in element_lower for avoid in avoid_terms)
    
    # Filter inputs - but don't filter explicit user settings
    atmosphere = atmosphere if filter_element(atmosphere) else ""
    tech = tech if filter_element(tech) else ""
    # Don't filter setting if it was explicitly provided by the user
    if not explicit_setting:
        setting = setting if filter_element(setting) else ""
    
    # Scenic/landscape mode — no character focal point
    if scenic_mode and not any(x in subject for x in ["cat", "frog", "doll"]):
        if subject_lock:
            parts = [f"{_article(subject)} {subject}"]
        else:
            parts = [f"{_article(_mood_subj(mood))} {_mood_subj(mood)} {subject}"]
        if setting:
            parts.append(f"in a {setting}")
        parts.append(f"rendered in a {style} style")
        if atmosphere:
            parts.append(f"with {atmosphere} filling the scene")
        if color:
            parts.append(f"in a {_color_phrase(color)}")
        if lighting:
            parts.append(f"under {lighting}")
        if mood:
            parts.append(f"the scene is steeped in a {mood} atmosphere, every element reinforcing the {mood} tone")
        return ", ".join(parts), subject_negatives

    # Theme-aware scene building
    if theme_mapping["focus"] == "character":
        # Character-focused: emphasize character and setting
        scene_layers = []
        if subject_lock:
            scene_layers.append(f"{_article(subject)} {subject} depicted in a {style} art style")
        else:
            scene_layers.append(f"{_article(_mood_subj(mood))} {_mood_subj(mood)} {subject} depicted in a {style} art style")

        # Environment layer - setting takes priority, then atmosphere/tech
        env_details = [x for x in [setting, atmosphere, tech] if x and filter_element(x)]
        if env_details:
            if setting and env_details[0] == setting:
                # Add grounding for character in setting
                grounding_phrases = ["standing on", "sitting on", "perched on", "resting on", "positioned on"]
                scene_layers.append(f"{random.choice(grounding_phrases)} a {setting}")
                remaining = [x for x in env_details[1:] if x != setting]
                if remaining:
                    scene_layers.append("with " + ", ".join(remaining))
            else:
                scene_layers.append("set in " + ", ".join(env_details))

        # Mood layer — always included when mood is set, even with subject_lock
        if mood:
            scene_layers.append(f"the scene is steeped in a {mood} atmosphere, every element reinforcing the {mood} tone")

        # Color + lighting layer
        if color and lighting:
            cl = color.lower()
            if "palette" in cl or "tones" in cl or "hues" in cl:
                scene_layers.append(f"bathed in {lighting} with {color}")
            else:
                scene_layers.append(f"bathed in {lighting} with {color} tones")
        elif lighting:
            scene_layers.append(f"illuminated by {lighting}")
        elif color:
            scene_layers.append(f"with {_color_phrase(color)}")

        return ", ".join(scene_layers), subject_negatives
    
    elif theme_mapping["focus"] == "environmental":
        # Environmental-focused: emphasize environment and composition
        scene_layers = []
        if subject_lock:
            scene_layers.append(f"{_article(subject)} {subject} in {style} style")
        else:
            scene_layers.append(f"{_article(_mood_subj(mood))} {_mood_subj(mood)} {subject} in {style} style")

        # Environment layer: prioritize setting, then atmosphere, then theme_elements
        if setting:
            # Add grounding for subject in setting
            grounding_phrases = ["standing on", "sitting on", "perched on", "resting on", "positioned on"]
            scene_layers.append(f"{random.choice(grounding_phrases)} a {setting}")
        elif has_atmosphere:
            # User selected explicit atmosphere - use it as the primary environment
            grounding_phrases = ["standing in", "sitting in", "perched in", "resting in", "positioned in"]
            scene_layers.append(f"{random.choice(grounding_phrases)} {atmosphere}")
        else:
            # No explicit atmosphere - use theme-specific scene elements
            theme_elements = theme_mapping["scene_elements"][:3]  # Max 3 elements
            if theme_elements:
                scene_layers.append("featuring " + ", ".join(theme_elements))

        # Mood layer — always included when mood is set, even with subject_lock
        if mood:
            scene_layers.append(f"the scene is steeped in a {mood} atmosphere, every element reinforcing the {mood} tone")

        # Color + lighting
        if lighting:
            scene_layers.append(f"under {lighting}")
        if color:
            scene_layers.append(f"with {_color_phrase(color)}")

        return ", ".join(scene_layers), subject_negatives

    # General fallback - cleaner, prop-light
    scene_layers = []
    if subject_lock:
        scene_layers.append(f"{_article(subject)} {subject} in {style} style")
    else:
        scene_layers.append(f"{_article(_mood_subj(mood))} {_mood_subj(mood)} {subject} in {style} style")
    
    # Setting takes priority in environment description
    if setting:
        scene_layers.append(f"in a {setting}")
    
    # Only include non-prop elements
    clean_elements = [x for x in [atmosphere, tech] if x and filter_element(x)]
    if clean_elements:
        scene_layers.append("with " + ", ".join(clean_elements))
    
    # Mood layer — always included when mood is set, even with subject_lock
    if mood:
        scene_layers.append(f"the scene is steeped in a {mood} atmosphere, every element reinforcing the {mood} tone")

    if lighting:
        scene_layers.append(f"under {lighting}")
    if color:
        cl = color.lower()
        if "palette" in cl or "tones" in cl or "hues" in cl:
            scene_layers.append(f"with {color}")
        else:
            scene_layers.append(f"with {color} tones")
    
    return ", ".join(scene_layers), subject_negatives


# ---------------------------------------------------------------------------
# "Frog Dial" — user-configurable chance a frog sneaks into a blank-subject run.
# Levels: off / rare / classic / party; stored in config.json as "frog_sneak".
# ---------------------------------------------------------------------------
FROG_SNEAK_LEVELS = {"off": 0.0, "rare": 0.05, "classic": 0.12, "party": 0.5}
FROG_SNEAK_DEFAULT = "classic"


def get_frog_sneak_probability() -> float:
    """Return the frog-sneak probability from config.json (default: classic)."""
    try:
        cfg_file = BASE_DIR / "config.json"
        if cfg_file.exists():
            with open(cfg_file, "r", encoding="utf-8") as f:
                level = str(json.load(f).get("frog_sneak", FROG_SNEAK_DEFAULT)).strip().lower()
            if level in FROG_SNEAK_LEVELS:
                return FROG_SNEAK_LEVELS[level]
    except Exception:
        pass
    return FROG_SNEAK_LEVELS[FROG_SNEAK_DEFAULT]


# Any pool text containing one of these puts an amphibian on screen.
AMPHIBIAN_TOKENS = ("frog", "toad")


def is_amphibian_subject(subject: str) -> bool:
    """True when the subject itself is a frog/toad (then frogs are wanted)."""
    text = (subject or "").lower()
    return any(token in text for token in AMPHIBIAN_TOKENS)


def strip_amphibian_pool(pool, subject: str):
    """Drop pool entries that would smuggle an amphibian into a non-frog scene.

    A composition entry used to read "wide panoramic framing frog in natural
    environment", which put a frog in prompts whose subject was a wolf and whose
    Frog Dial was off.
    """
    if is_amphibian_subject(subject):
        return list(pool or [])
    return [entry for entry in (pool or [])
            if not any(token in str(entry).lower() for token in AMPHIBIAN_TOKENS)]


def random_subject_pool(subjects, frog_level: float | None = None):
    """Subject pool for the dice button.

    With the Frog Dial off, the dice must not hand out a frog either - picking
    one is still possible by choosing it in the dropdown, but never unasked.
    """
    level = get_frog_sneak_probability() if frog_level is None else frog_level
    pool = [s for s in (subjects or []) if s]
    if level and level > 0:
        return pool
    without_amphibians = [s for s in pool if not is_amphibian_subject(s)]
    return without_amphibians or pool


def generate_themes(count: int = 5, user_keywords=None, subject_lock: bool = True, custom_subject: str = "",
                    explicit_subject: str = "", explicit_setting: str = "", explicit_style: str = "", explicit_lighting: str = "",
                    explicit_mood: str = "", explicit_color: str = "", explicit_atmosphere: str = "") -> list[dict]:
    logger.debug("generate_themes called with:")
    logger.debug("  explicit_subject=%r", explicit_subject)
    logger.debug("  explicit_style=%r", explicit_style)
    logger.debug("  explicit_lighting=%r", explicit_lighting)
    logger.debug("  explicit_setting=%r", explicit_setting)
    logger.debug("  explicit_atmosphere=%r", explicit_atmosphere)
    logger.debug("  explicit_mood=%r", explicit_mood)
    logger.debug("  explicit_color=%r", explicit_color)
    logger.debug("  subject_lock=%s", subject_lock)
    logger.debug("  custom_subject=%r", custom_subject)
    # Expand user keywords using the keyword expansion system (lazy-init)
    expanded_keywords = []
    if user_keywords:
        expander = get_lazy_keyword_expander()
        if expander:
            for keyword in user_keywords:
                try:
                    expanded_keyword = expander.expand_keyword(keyword)
                    expanded_keywords.append(expanded_keyword)
                except Exception:
                    expanded_keywords.append(keyword)
        else:
            expanded_keywords = user_keywords or []
    else:
        expanded_keywords = []
    
    kw = load_keywords()
    user_buckets = sort_user_keywords(expanded_keywords)
    tokens = tokenize_keywords(expanded_keywords)

    # Bias toward scenic mode when frog + environment detected.
    # Do NOT activate frog/env scenic bias when an explicit non-frog subject is set —
    # the user's subject is the focal point, not the scene.
    frog_detected = any("frog" in t for t in tokens)
    env_detected = any(t in SCENIC_WORDS for t in tokens)
    explicit_is_frog = "frog" in explicit_subject.lower() if explicit_subject else False
    explicit_is_set = bool(explicit_subject)
    if explicit_is_set and not explicit_is_frog:
        # Subject is a protected literal — do not impose env/frog scenic override
        scenic_mode = False
    else:
        scenic_mode = env_detected or (frog_detected and random.random() < 0.6)
    include_tech = should_include_tech(tokens)
    frog_sneak = get_frog_sneak_probability()
    # The Christmas pack is a promise that the picture will be festive; a frog
    # cameo in a snowman scene is exactly the surprise it promised not to
    # deliver, so the dial is muted while the pack is on.
    if frog_sneak and christmas_pack.is_enabled():
        frog_sneak = 0.0

    literal_subject = custom_subject if custom_subject and subject_lock else ""

    themes = []
    for i in range(count):
        # Use explicit UI selections when available — these are the source of truth
        # Only fall back to keyword/alias/pool logic when a field is blank.
        if explicit_subject:
            subject = explicit_subject
        elif literal_subject:
            subject = literal_subject
        else:
            compound_subject = detect_compound_subject(tokens)
            locked_subject = lock_subject(tokens)
            if compound_subject:
                subject = compound_subject
            elif locked_subject:
                subject = locked_subject
            else:
                # "Frog Dial": a frog sneaks in only at the user-configured chance
                # (config.json "frog_sneak": off/rare/classic/party). No hard-coded bias.
                if frog_sneak > 0 and random.random() < frog_sneak:
                    frog_subjects = [s for s in kw.get("subjects", []) if "frog" in s.lower()]
                    if frog_subjects:
                        subject = random.choice(frog_subjects)
                    else:
                        subject = choose_from_alias_or_pool(
                            user_buckets.get("subjects", []), SUBJECT_ALIASES, kw.get("subjects", []), "cinematic wallpaper subject"
                        )
                elif user_buckets.get("subjects"):
                    subject = choose_from_alias_or_pool(
                        user_buckets.get("subjects", []), SUBJECT_ALIASES, kw.get("subjects", []), "cinematic wallpaper subject"
                    )
                else:
                    # Frogs are excluded from the general pool — they only come from the dial above.
                    non_frog_pool = [s for s in kw.get("subjects", []) if not is_amphibian_subject(s)]
                    subject = choose_from_alias_or_pool([], SUBJECT_ALIASES, non_frog_pool, "cinematic wallpaper subject")

        if explicit_style:
            style = explicit_style
        else:
            style = choose_from_alias_or_pool(
                user_buckets.get("styles", []), STYLE_ALIASES, kw.get("styles", kw.get("style", [])), "cinematic wallpaper art"
            )

        if explicit_mood:
            mood = explicit_mood
            # The anchor takes the bare adjective; the sentence takes the rich
            # phrasing. Passing the comma chain to both produced "Grand, frog".
            anchor_mood = explicit_mood
            # Strengthen mood phrasing for better image generation
            if VALIDATOR_AVAILABLE:
                mood = strengthen_mood(mood)
        else:
            # Moods always come from the normal pools (no frog-specific bias).
            mood = choose_from_alias_or_pool(
                user_buckets.get("mood", []), MOOD_ALIASES, kw.get("mood", []), "moody"
            )
            anchor_mood = mood

        # Color handling: use explicit color if provided, otherwise choose from pool
        if explicit_color:
            # Apply color alias first
            color = COLOR_ALIASES.get(explicit_color.lower(), explicit_color)
            # Strengthen color phrasing for better image generation
            if VALIDATOR_AVAILABLE:
                color = strengthen_color(color)
        else:
            color = choose_from_alias_or_pool(
                user_buckets.get("colors", []), COLOR_ALIASES, kw.get("colors", []), "rich dramatic color"
            )

        # Lighting: vary per theme if not explicitly set
        if explicit_lighting:
            lighting = explicit_lighting
        else:
            lighting = choose_from_alias_or_pool(
                user_buckets.get("lighting", []), LIGHTING_ALIASES, kw.get("lighting", []), "cinematic lighting"
            )
            # Add variation: 30% chance to use alternative lighting
            if i > 0 and random.random() < 0.3:
                alt_lightings = ["golden hour", "moonlight", "dramatic chiaroscuro", "backlit silhouette", "volumetric"]
                lighting = random.choice(alt_lightings)

        # Atmosphere: use explicit user selection if provided, otherwise generate
        if explicit_atmosphere:
            atmosphere = explicit_atmosphere
        else:
            # Always use the full atmosphere pool from keywords.json for variety
            atmosphere_pool = kw.get("atmosphere", [])
            if atmosphere_pool:
                atmosphere = random.choice(atmosphere_pool)
            else:
                atmosphere = choose_from_alias_or_pool(
                    user_buckets.get("atmosphere", []), ATMOSPHERE_ALIASES, [], "soft atmospheric depth"
                )
        
        # Setting: use explicit user selection if provided
        setting = explicit_setting if explicit_setting else ""

        # Apply subject→setting bias so aquatic subjects land in water,
        # flying subjects land in the sky, etc.  Only when user didn't
        # explicitly pick a setting.
        if not explicit_setting:
            setting = get_biased_setting(subject, setting, explicit_setting=False)
        
        # Add composition variation per theme. Frog/toad wording is dropped
        # unless the subject is an amphibian, so a stray pool entry cannot put
        # a frog in a wolf wallpaper.
        composition = choose_from_alias_or_pool(
            user_buckets.get("composition", []), COMPOSITION_ALIASES,
            strip_amphibian_pool(kw.get("composition", []), subject),
            "wide cinematic desktop wallpaper framing"
        )
        # Vary composition for subsequent themes
        if i > 0 and random.random() < 0.4:
            alt_compositions = ["close-up portrait", "dramatic wide shot", "heroic centered composition", "dynamic angle", "environmental wide shot"]
            composition = random.choice(alt_compositions)
        
        # Add color phrasing variation if not explicit
        varied_color = color
        if not explicit_color and i > 0 and random.random() < 0.3:
            color_variations = {
                "emerald": ["emerald green", "verdant emerald", "deep emerald"],
                "neon purple": ["vibrant purple", "electric purple", "neon violet"],
                "crimson red": ["deep crimson", "vivid crimson", "rich red"],
            }
            for base, variations in color_variations.items():
                if base in color.lower():
                    varied_color = random.choice(variations)
                    break

        tech = ""

        if include_tech and not scenic_mode:
            tech = random.choice(kw.get("tech_elements", [])) if kw.get("tech_elements") else ""

        sentence, subject_negatives = build_sentence(subject, style, mood, varied_color, lighting, atmosphere, tech, scenic_mode, setting, subject_lock, bool(explicit_setting))

        # Frog cameo easter egg: at half the dial chance, and only on random
        # (non-explicit) subjects, a tiny frog hides in the scene details.
        if (frog_sneak > 0 and not explicit_subject and not literal_subject
                and "frog" not in subject.lower()
                and random.random() < frog_sneak * 0.5):
            cameo_phrases = [
                "with a tiny frog subtly hidden in the scene details",
                "with a small frog peeking out from the background",
                "with a little frog resting quietly in the corner of the scene",
            ]
            sentence += ", " + random.choice(cameo_phrases)
        
        themes.append({
            "theme_id": i + 1,
            "sentence": sentence,
            "subject_negatives": subject_negatives,
            "components": {
                "subject": subject,
                "setting": setting,
                "style": style,
                "tech": tech,
                "mood": anchor_mood,
                "color": varied_color,
                "lighting": lighting,
                "atmosphere": atmosphere,
                "composition": composition,
                "scenic_mode": scenic_mode,
            },
        })
    return themes


def print_themes(themes: list[dict]) -> None:
    logger.debug("=" * 60)
    logger.debug("GENERATED THEMES")
    logger.debug("=" * 60)
    for t in themes:
        logger.debug("Theme #%s", t['theme_id'])
        logger.debug("  %s", t['sentence'])
        logger.debug("  Composition: %s", t['components']['composition'])
    logger.debug("=" * 60)
