"""Central SVG icon definitions for the interface and spending categories.

Every icon is designed on a 24x24 viewBox with rounded 2px strokes so UI
controls and category badges share a single, cohesive visual language.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

DEFAULT_CATEGORY_ICON = "tag"

# General interface icons used across navigation, cards, buttons and alerts.
UI_ICONS: dict[str, str] = {
    "dashboard": '<circle cx="12" cy="12" r="9"/><path d="M4.5 16h15"/><path d="m12 16 3-5.5"/>',
    "list": (
        '<path d="M9 6h11M9 12h11M9 18h11"/>'
        '<circle cx="4.5" cy="6" r="1.1" fill="currentColor" stroke="none"/>'
        '<circle cx="4.5" cy="12" r="1.1" fill="currentColor" stroke="none"/>'
        '<circle cx="4.5" cy="18" r="1.1" fill="currentColor" stroke="none"/>'
    ),
    "wallet": (
        '<path d="M19 7V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-1"/>'
        '<path d="M21 10h-5a2.5 2.5 0 0 0 0 5h5z"/>'
        '<circle cx="16.2" cy="12.5" r=".9" fill="currentColor" stroke="none"/>'
    ),
    "cash": '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.5"/><path d="M6.5 12h.01M17.5 12h.01"/>',
    "bank": '<path d="M3 10 12 4l9 6"/><path d="M5 10v8M9.5 10v8M14.5 10v8M19 10v8"/><path d="M3 20h18"/>',
    "card": '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19M6.5 15h4"/>',
    "tag": (
        '<path d="M20.4 13.4 13.4 20.4a2 2 0 0 1-2.8 0L3.5 13.3V4.5a1 1 0 0 1 1-1h8.8l7.1 7.1a2 2 0 0 1 0 2.8Z"/>'
        '<circle cx="8" cy="8" r="1.25" fill="currentColor" stroke="none"/>'
    ),
    "target": (
        '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/>'
        '<circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>'
    ),
    "shield": '<path d="M12 21s7.5-3.6 7.5-9.5V5.5L12 3 4.5 5.5v6C4.5 17.4 12 21 12 21Z"/><path d="m9 12 2 2 4-4"/>',
    "logout": '<path d="M9 20H5.5A2.5 2.5 0 0 1 3 17.5v-11A2.5 2.5 0 0 1 5.5 4H9"/><path d="m16 17 5-5-5-5M21 12H9"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/>',
    "download": '<path d="M12 3v12M7.5 10.5 12 15l4.5-4.5"/><path d="M4 17v1.5A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V17"/>',
    "edit": '<path d="M12 20h8.5"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "trash": '<path d="M3.5 6h17M8.5 6V4.5a1.5 1.5 0 0 1 1.5-1.5h4a1.5 1.5 0 0 1 1.5 1.5V6M18.5 6l-1 13.5a2 2 0 0 1-2 1.8h-7a2 2 0 0 1-2-1.8L5.5 6"/>',
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "arrow-up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "arrow-down": '<path d="M12 5v14M18 13l-6 6-6-6"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "x": '<path d="M18 6 6 18M6 6l12 12"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19.5 7"/>',
    "alert": (
        '<path d="M10.3 4.2 2.4 17.8A2 2 0 0 0 4.1 20.8h15.8a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0Z"/>'
        '<path d="M12 9.5v4"/>'
        '<circle cx="12" cy="16.8" r="1" fill="currentColor" stroke="none"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4.5"/>'
        '<circle cx="12" cy="8.2" r="1" fill="currentColor" stroke="none"/>'
    ),
    "user": '<circle cx="12" cy="8" r="3.8"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>',
    "filter": '<path d="M3.5 5h17l-6.5 7.5v5.5l-4 2v-7.5Z"/>',
    "calendar": '<rect x="3.5" y="4.5" width="17" height="16.5" rx="2.5"/><path d="M16 2.5v4M8 2.5v4M3.5 10h17"/>',
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.8l2 2h7.2A2.5 2.5 0 0 1 21 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5Z"/>',
    "trend": '<path d="m3.5 17 5.5-5.5 4 4 7.5-7.5"/><path d="M15 8h5.5v5.5"/>',
    "lock": '<rect x="4.5" y="11" width="15" height="9.5" rx="2.5"/><path d="M8.5 11V7.5a3.5 3.5 0 0 1 7 0V11"/>',
    "sparkles": (
        '<path d="M12 3l1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8L5.5 9.5l4.8-1.7Z"/>'
        '<path d="M19 15.5l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7Z"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2.5v2M12 19.5v2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M2.5 12h2M19.5 12h2M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>'
    ),
    "moon": '<path d="M20.5 13A8.5 8.5 0 1 1 11 3.5a6.8 6.8 0 0 0 9.5 9.5Z"/>',
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 '
        '1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 '
        '1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 '
        '4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 '
        '1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06'
        'a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/>'
    ),
}

# Ordered catalog of selectable category icons: (key, human label, SVG path markup).
CATEGORY_ICON_SPECS: list[tuple[str, str, str]] = [
    (
        "cart",
        _("Groceries"),
        '<circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/>'
        '<path d="M2.5 4h2.5l2.2 10.5a2 2 0 0 0 2 1.5h8.6a2 2 0 0 0 2-1.6L21 7.5H6"/>',
    ),
    (
        "utensils",
        _("Dining"),
        '<path d="M6 3v6.5a3 3 0 0 0 6 0V3"/><path d="M9 3v18"/>'
        '<path d="M18 3v18"/><path d="M18 3c-2.2 0-3.5 2-3.5 5.5V12H18"/>',
    ),
    (
        "coffee",
        _("Coffee"),
        '<path d="M4 9h12v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V9Z"/>'
        '<path d="M16 10h2a2.5 2.5 0 0 1 0 5h-2"/><path d="M7.5 5.5V4M11.5 5.5V4"/>',
    ),
    (
        "home",
        _("Housing"),
        '<path d="M3 10.5 12 3l9 7.5"/>'
        '<path d="M5.5 9.5V19a1.5 1.5 0 0 0 1.5 1.5h10a1.5 1.5 0 0 0 1.5-1.5V9.5"/>'
        '<path d="M9.5 20.5v-6a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v6"/>',
    ),
    (
        "bolt",
        _("Utilities"),
        '<path d="M13.5 2.5 5 13.5h6.5l-1 8 8.5-11h-6.5l1-8Z"/>',
    ),
    (
        "bus",
        _("Transit"),
        '<rect x="4.5" y="4" width="15" height="14" rx="2.5"/><path d="M4.5 11.5h15"/>'
        '<path d="M7.5 18v2.5M16.5 18v2.5"/><path d="M2.5 8v2.5M21.5 8v2.5"/>'
        '<circle cx="8" cy="14.8" r=".9" fill="currentColor" stroke="none"/>'
        '<circle cx="16" cy="14.8" r=".9" fill="currentColor" stroke="none"/>',
    ),
    (
        "car",
        _("Car"),
        '<path d="M4.5 14 6.2 8.2A2.5 2.5 0 0 1 8.6 6.5h6.8a2.5 2.5 0 0 1 2.4 1.7L19.5 14"/>'
        '<rect x="3" y="13.5" width="18" height="5" rx="2"/>'
        '<path d="M6 18.5V20M18 18.5V20"/>'
        '<circle cx="7" cy="16" r=".9" fill="currentColor" stroke="none"/>'
        '<circle cx="17" cy="16" r=".9" fill="currentColor" stroke="none"/>',
    ),
    (
        "train",
        _("Train"),
        '<rect x="5.5" y="3.5" width="13" height="14" rx="3"/><path d="M5.5 11.5h13M12 3.5v8"/>'
        '<path d="M8 20.5l2-3M16 20.5l-2-3"/>'
        '<circle cx="9" cy="14.5" r=".9" fill="currentColor" stroke="none"/>'
        '<circle cx="15" cy="14.5" r=".9" fill="currentColor" stroke="none"/>',
    ),
    (
        "plane",
        _("Travel"),
        '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z"/>',
    ),
    (
        "umbrella",
        _("Vacation"),
        '<path d="M21 12a9 9 0 0 0-18 0Z"/><path d="M12 12v6.5a2 2 0 0 1-4 0"/><path d="M12 2.5V3"/>',
    ),
    (
        "shopping-bag",
        _("Shopping"),
        '<path d="M5.5 8h13l1 11a2 2 0 0 1-2 2h-11a2 2 0 0 1-2-2l1-11Z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>',
    ),
    (
        "shirt",
        _("Clothing"),
        '<path d="M8.5 4h7L21 7.5l-2.5 3.5-2-1V20h-9V10l-2 1L3 7.5 8.5 4Z"/><path d="M9.5 4a2.5 2.5 0 0 0 5 0"/>',
    ),
    (
        "gift",
        _("Gifts"),
        '<rect x="3.5" y="8" width="17" height="4" rx="1"/>'
        '<path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/><path d="M12 8v13"/>'
        '<path d="M12 8H8.5a2 2 0 1 1 0-4C11 4 12 8 12 8Z"/>'
        '<path d="M12 8h3.5a2 2 0 1 0 0-4C13 4 12 8 12 8Z"/>',
    ),
    (
        "heart-pulse",
        _("Health"),
        '<path d="M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .6-4.5 2-1.5-1.4-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7Z"/>'
        '<path d="M7 11.5h2.3l1.2-2.2 2 4.4 1.3-2.2H17"/>',
    ),
    (
        "pill",
        _("Pharmacy"),
        '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/>',
    ),
    (
        "dumbbell",
        _("Fitness"),
        '<path d="M6.5 7.5v9M17.5 7.5v9M3.5 9.5v5M20.5 9.5v5M6.5 12h11"/>',
    ),
    (
        "trophy",
        _("Sports"),
        '<path d="M7 4h10v5a5 5 0 0 1-10 0V4Z"/>'
        '<path d="M7 6H4.5A1.5 1.5 0 0 0 3 7.5v1A3.5 3.5 0 0 0 6.5 12H7"/>'
        '<path d="M17 6h2.5A1.5 1.5 0 0 1 21 7.5v1a3.5 3.5 0 0 1-3.5 3.5H17"/>'
        '<path d="M12 14v5M8.5 20h7"/>',
    ),
    (
        "paw",
        _("Pets"),
        '<circle cx="6.2" cy="9.5" r="1.6"/><circle cx="10" cy="6.2" r="1.6"/>'
        '<circle cx="14.6" cy="6.2" r="1.6"/><circle cx="18.2" cy="9.5" r="1.6"/>'
        '<path d="M12 11c-2.6 0-5 2.4-5 5 0 1.7 1.3 3 3 3 .9 0 1.4-.3 2-.3s1.1.3 2 .3c1.7 0 3-1.3 3-3 0-2.6-2.4-5-5-5Z"/>',
    ),
    (
        "book",
        _("Education"),
        '<path d="M2.5 5.5A2.5 2.5 0 0 1 5 3h4.5A2.5 2.5 0 0 1 12 5.5V20a2 2 0 0 0-2-2H4.5a2 2 0 0 1-2-2V5.5Z"/>'
        '<path d="M21.5 5.5A2.5 2.5 0 0 0 19 3h-4.5A2.5 2.5 0 0 0 12 5.5V20a2 2 0 0 1 2-2h5.5a2 2 0 0 0 2-2V5.5Z"/>',
    ),
    (
        "graduation-cap",
        _("Tuition"),
        '<path d="M2.5 9.5 12 5l9.5 4.5L12 14 2.5 9.5Z"/>'
        '<path d="M6.5 11.5v4.5c0 1.7 2.5 3 5.5 3s5.5-1.3 5.5-3v-4.5"/><path d="M21.5 9.5v5.5"/>',
    ),
    (
        "film",
        _("Entertainment"),
        '<rect x="3" y="4" width="18" height="16" rx="2.5"/>'
        '<path d="M7.5 4v16M16.5 4v16M3 12h18M3 8h4.5M3 16h4.5M16.5 8H21M16.5 16H21"/>',
    ),
    (
        "headphones",
        _("Audio & Music"),
        '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/>'
        '<rect x="3" y="13.5" width="4" height="6.5" rx="1.5"/>'
        '<rect x="17" y="13.5" width="4" height="6.5" rx="1.5"/>',
    ),
    (
        "gamepad",
        _("Games"),
        '<rect x="2.5" y="7" width="19" height="10" rx="5"/><path d="M7.5 10v4M5.5 12h4"/>'
        '<circle cx="15" cy="11" r=".9" fill="currentColor" stroke="none"/>'
        '<circle cx="17.5" cy="13" r=".9" fill="currentColor" stroke="none"/>',
    ),
    (
        "smartphone",
        _("Phone"),
        '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M11 18h2"/>',
    ),
    (
        "laptop",
        _("Freelance & Tech"),
        '<rect x="4" y="4.5" width="16" height="11" rx="2"/><path d="M2 19.5h20"/>',
    ),
    (
        "briefcase",
        _("Salary & Work"),
        '<rect x="3" y="7.5" width="18" height="13" rx="2.5"/>'
        '<path d="M8.5 7.5V5.5a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v2"/><path d="M3 13h18"/>',
    ),
    (
        "coins",
        _("Income & Savings"),
        '<circle cx="9" cy="9" r="5.5"/><path d="M14.47 9.53A5.5 5.5 0 1 1 9.53 14.47"/><path d="M9 6.8v4.4"/>',
    ),
    (
        "banknote",
        _("Cash"),
        UI_ICONS["cash"],
    ),
    (
        "credit-card",
        _("Cards"),
        UI_ICONS["card"],
    ),
    (
        "landmark",
        _("Banking"),
        UI_ICONS["bank"],
    ),
    (
        "trending-up",
        _("Investments"),
        UI_ICONS["trend"],
    ),
    (
        "receipt",
        _("Bills"),
        '<path d="M5 3.5v17l2.5-1.5L10 20.5l2-1.5 2 1.5 2.5-1.5 2.5 1.5v-17l-2.5 1.5L14 3.5l-2 1.5-2-1.5L7.5 5 5 3.5Z"/>'
        '<path d="M8.5 9.5h7M8.5 13.5h5"/>',
    ),
    (
        "package",
        _("Other"),
        '<path d="m12 3 8.5 4.7v8.6L12 21l-8.5-4.7V7.7L12 3Z"/>'
        '<path d="M3.5 7.7 12 12.3l8.5-4.6M12 12.3V21"/><path d="m7.75 5.35 8.5 4.65"/>',
    ),
    (
        "leaf",
        _("Garden & Eco"),
        '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.5 19 2c1 2 2 4.2 2 8 0 5.5-4.8 10-10 10Z"/>'
        '<path d="M2 21c0-3 1.9-5.4 5.1-6C9.5 14.5 12 13 13 12"/>',
    ),
    (
        "globe",
        _("Global"),
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><ellipse cx="12" cy="12" rx="4" ry="9"/>',
    ),
    (
        "gem",
        _("Luxury"),
        '<path d="M6.5 4h11L21 9.5 12 20.5 3 9.5 6.5 4Z"/>'
        '<path d="M3 9.5h18M12 20.5 8.5 9.5 10.5 4M12 20.5l3.5-11L13.5 4"/>',
    ),
    (
        "wrench",
        _("Repairs"),
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.1-3.1a5.5 5.5 0 0 1-7.4 7.4l-6.6 6.6a2.1 2.1 0 1 1-3-3l6.6-6.6a5.5 5.5 0 0 1 7.4-7.4l-3.1 3.1Z"/>',
    ),
    (
        "shield-check",
        _("Insurance"),
        UI_ICONS["shield"],
    ),
    (
        "sparkles",
        _("Celebration"),
        UI_ICONS["sparkles"],
    ),
    (
        "tag",
        _("General"),
        UI_ICONS["tag"],
    ),
]

CATEGORY_ICONS: dict[str, str] = {key: paths for key, _label, paths in CATEGORY_ICON_SPECS}
CATEGORY_ICON_LABELS: dict[str, str] = {key: label for key, label, _paths in CATEGORY_ICON_SPECS}
CATEGORY_ICON_CHOICES: list[tuple[str, str]] = [(key, label) for key, label, _paths in CATEGORY_ICON_SPECS]

ALL_ICONS: dict[str, str] = {**UI_ICONS, **CATEGORY_ICONS}

# Maps any previously stored emoji strings to clean vector icon keys.
LEGACY_EMOJI_TO_ICON: dict[str, str] = {
    "🛒": "cart",
    "🍎": "cart",
    "🥦": "leaf",
    "🍽️": "utensils",
    "🍽": "utensils",
    "🍔": "utensils",
    "☕": "coffee",
    "🏠": "home",
    "🧹": "home",
    "💡": "bolt",
    "🚗": "car",
    "🚌": "bus",
    "🚆": "train",
    "✈️": "plane",
    "✈": "plane",
    "🏖️": "umbrella",
    "🏖": "umbrella",
    "🛍️": "shopping-bag",
    "🛍": "shopping-bag",
    "👕": "shirt",
    "🎁": "gift",
    "💊": "heart-pulse",
    "🏥": "heart-pulse",
    "🏋️": "dumbbell",
    "🏋": "dumbbell",
    "⚽": "trophy",
    "🐶": "paw",
    "🐱": "paw",
    "🎓": "graduation-cap",
    "📚": "book",
    "🎮": "gamepad",
    "🎬": "film",
    "🎵": "headphones",
    "📱": "smartphone",
    "💻": "laptop",
    "💰": "coins",
    "💵": "banknote",
    "💳": "credit-card",
    "🏦": "landmark",
    "💼": "briefcase",
    "📈": "trending-up",
    "📦": "package",
    "🧾": "receipt",
    "🌱": "leaf",
    "🌍": "globe",
    "💎": "gem",
    "🔧": "wrench",
    "🏷️": "tag",
    "🏷": "tag",
    "🎉": "sparkles",
}


def resolve_icon_name(value: str | None, default: str = DEFAULT_CATEGORY_ICON) -> str:
    """Resolve an icon key (or legacy emoji) into a known SVG icon name."""
    if not value:
        return default
    raw = str(value).strip()
    if raw in ALL_ICONS:
        return raw
    if raw in LEGACY_EMOJI_TO_ICON:
        return LEGACY_EMOJI_TO_ICON[raw]
    stripped = raw.replace("\ufe0f", "")
    if stripped in LEGACY_EMOJI_TO_ICON:
        return LEGACY_EMOJI_TO_ICON[stripped]
    return default
