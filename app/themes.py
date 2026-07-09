"""Theme catalog — the palettes themselves live in style.css as
[data-theme="…"] blocks; this module is the source of truth for names,
prices, and unlock state. Chips (earned by using the app, grown at the
blackjack table) are the unlock currency."""

import json

THEMES = {
    "classic": {"label": "Classic", "price": 0,    "swatch": ["#ffa309", "#faf0dc", "#3d2b00"]},
    "dark":    {"label": "Dark",    "price": 0,    "swatch": ["#241a10", "#322619", "#f2e2c8"]},
    "mint":    {"label": "Mint",    "price": 500,  "swatch": ["#35b37a", "#e7f7ec", "#123b28"]},
    "ocean":   {"label": "Ocean",   "price": 750,  "swatch": ["#2f7fb8", "#e7f2f9", "#123249"]},
    "sunset":  {"label": "Sunset",  "price": 1000, "swatch": ["#b8527f", "#f9e9f0", "#47122c"]},
    "mono":    {"label": "Mono",    "price": 2000, "swatch": ["#8a8a8a", "#efefef", "#232323"]},
}


def unlocked_for(user):
    """Set of theme names the user can equip — free themes always included"""
    free = {name for name, t in THEMES.items() if t["price"] == 0}
    try:
        extra = set(json.loads(user.unlocked_themes or "[]"))
    except ValueError:
        extra = set()
    return free | (extra & set(THEMES))
