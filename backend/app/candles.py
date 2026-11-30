"""Server-owned price list for the candle customiser. Clients never send prices."""

import re

from .errors import bad_request

CANDLE_OPTIONS: dict = {
    "sizes": [
        {"id": "petite", "name": "Petite", "detail": "120 g · 25 hr burn", "deltaPaise": 0},
        {"id": "classic", "name": "Classic", "detail": "220 g · 45 hr burn", "deltaPaise": 30000},
        {"id": "grand", "name": "Grand", "detail": "380 g · 80 hr burn", "deltaPaise": 65000},
    ],
    "scents": [
        {"id": "mogra", "name": "Mogra & Monsoon", "notes": "Jasmine, wet earth, green leaf", "deltaPaise": 0},
        {"id": "chandan", "name": "Chandan Smoke", "notes": "Sandalwood, cedar, soft musk", "deltaPaise": 0},
        {"id": "chai", "name": "Masala Chai", "notes": "Cardamom, clove, black tea", "deltaPaise": 0},
        {"id": "khus", "name": "Khus Summer", "notes": "Vetiver, lime peel, mint", "deltaPaise": 10000},
        {"id": "gulab-oud", "name": "Gulab Oud", "notes": "Damask rose, oud, amber", "deltaPaise": 15000},
        {"id": "none", "name": "Unscented", "notes": "Pure soy wax, nothing added", "deltaPaise": 0},
    ],
    "waxColours": [
        {"id": "ivory", "name": "Ivory", "hex": "#f3ead8"},
        {"id": "terracotta", "name": "Terracotta", "hex": "#c46a45"},
        {"id": "sage", "name": "Sage", "hex": "#a7b49a"},
        {"id": "blush", "name": "Blush", "hex": "#e8b9ad"},
        {"id": "haldi", "name": "Haldi", "hex": "#e2a93b"},
        {"id": "charcoal", "name": "Charcoal", "hex": "#3d3a37"},
    ],
    "giftWrapPaise": 14900,
    "labelMaxLength": 32,
}

LABEL_PATTERN = re.compile(r"^[\w .,'&!?♥-]*$", re.UNICODE)
DEFAULT_CUSTOMIZATION = {"size": "petite", "scent": "mogra", "waxColour": "ivory", "label": "", "giftWrap": False}


def _find(kind: str, option_id: str) -> dict:
    for option in CANDLE_OPTIONS[kind]:
        if option["id"] == option_id:
            return option
    raise bad_request("Invalid candle customisation")


def price_customization(size: str, scent: str, wax_colour: str, label: str, gift_wrap: bool) -> tuple[int, dict]:
    """Returns (extra paise on top of the base price, normalised summary stored with the order)."""
    size_opt = _find("sizes", size)
    scent_opt = _find("scents", scent)
    wax_opt = _find("waxColours", wax_colour)
    extra = size_opt["deltaPaise"] + scent_opt["deltaPaise"] + (CANDLE_OPTIONS["giftWrapPaise"] if gift_wrap else 0)
    summary = {
        "size": size_opt["name"],
        "scent": scent_opt["name"],
        "waxColour": wax_opt["name"],
        "label": label,
        "giftWrap": gift_wrap,
    }
    return extra, summary
