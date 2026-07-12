"""Theme catalog — the palettes themselves live in style.css as
[data-theme="…"] blocks; this module is the source of truth for names,
prices, and unlock state. Chips (earned by using the app, grown at the
blackjack table) are the unlock currency.

Pricing ladder doubles per tier: 1k → 128k. classic + dark stay free."""

import json

THEMES = {
    "classic":  {"label": "Classic",     "price": 0,      "swatch": ["#ffa309", "#faf0dc", "#3d2b00"]},
    "dark":     {"label": "Dark",        "price": 0,      "swatch": ["#241a10", "#322619", "#f2e2c8"]},
    "latte":    {"label": "Latte",       "price": 1000,   "swatch": ["#d9c7ae", "#f5ede0", "#44362a"]},
    "sage":     {"label": "Sage",        "price": 2000,   "swatch": ["#9aab97", "#ecf2ea", "#2b3a2e"]},
    "sky":      {"label": "Sky",         "price": 4000,   "swatch": ["#7cc0e8", "#e9f4fb", "#163449"]},
    "lavender": {"label": "Lavender",    "price": 8000,   "swatch": ["#a98ae0", "#f1eafa", "#372550"]},
    "rose":     {"label": "Rosé",        "price": 16000,  "swatch": ["#e08bb4", "#faedf4", "#4c1f36"]},
    "forest":   {"label": "Forest",      "price": 32000,  "swatch": ["#4e9a68", "#e8f3ec", "#143522"]},
    "midnight": {"label": "Midnight",    "price": 64000,  "swatch": ["#0b1120", "#131e33", "#dbe6f5"]},
    "gold":     {"label": "High Roller", "price": 128000, "swatch": ["#0e0c09", "#191510", "#e6b84c"]},
}


def unlocked_for(user):
    """Set of theme names the user can equip — free themes always included"""
    free = {name for name, t in THEMES.items() if t["price"] == 0}
    try:
        extra = set(json.loads(user.unlocked_themes or "[]"))
    except ValueError:
        extra = set()
    return free | (extra & set(THEMES))
