"""
i18n.py — Multi-language translation loader supporting English (en),
Hindi (hi), Telugu (te), and Urdu (ur) via JSON translation files.
"""

import json
import os
from functools import lru_cache
from typing import Dict

TRANSLATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations")

SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी (Hindi)",
    "te": "తెలుగు (Telugu)",
    "ur": "اردو (Urdu)",
}


@lru_cache(maxsize=8)
def load_translations(lang: str) -> Dict[str, str]:
    """Load translation dictionary for a language code, falling back to English."""
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
    if not os.path.exists(path):
        path = os.path.join(TRANSLATIONS_DIR, "en.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def t(key: str, lang: str = "en", default: str = "") -> str:
    """Translate a UI key into the requested language."""
    data = load_translations(lang)
    if key in data:
        return data[key]
    en_data = load_translations("en")
    return en_data.get(key, default or key)


def is_rtl(lang: str) -> bool:
    """Return True for right-to-left scripts (Urdu)."""
    return lang == "ur"
