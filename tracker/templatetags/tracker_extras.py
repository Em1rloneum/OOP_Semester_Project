from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from tracker.domain.formatting import format_currency, format_money
from tracker.icons import (
    ALL_ICONS,
    CATEGORY_ICON_LABELS,
    DEFAULT_CATEGORY_ICON,
    resolve_icon_name,
)

register = template.Library()


@register.filter
def money(value):
    """``{{ amount|money }}`` -> ``$1,234.50``"""
    try:
        return format_money(value)
    except (TypeError, ValueError, ArithmeticError):
        return value


@register.filter
def signed_money(value):
    """Money with an explicit sign: ``+$20.00`` / ``-$5.00``."""
    try:
        text = format_money(value)
    except (TypeError, ValueError, ArithmeticError):
        return value
    return text if text.startswith("-") else f"+{text}"


@register.filter
def money_in(value, currency):
    try:
        return format_currency(value, currency)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return value


@register.filter
def chart_amount(value, currency):
    """Format a chart value whose heading already names the currency."""
    return format_currency(value, currency, include_code=False)


@register.filter
def signed_money_in(value, currency):
    try:
        text = format_currency(value, currency)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return value
    return text if text.startswith("-") else f"+{text}"


@register.filter
def clamp_percent(value):
    """Keep a percentage between 0 and 100 for progress-bar widths."""
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError):
        return 0


ICONS = ALL_ICONS


def _render_svg(name: str, size: int, css_class: str, fallback: str) -> str:
    resolved = resolve_icon_name(name, default=fallback)
    paths = ALL_ICONS.get(resolved, ALL_ICONS[fallback])
    classes = f"icon {css_class}".strip()
    return format_html(
        '<svg class="{}" width="{}" height="{}" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true">{}</svg>',
        classes,
        size,
        size,
        mark_safe(paths),
    )


@register.simple_tag
def icon(name, size=18, css_class=""):
    """``{% icon "wallet" 20 %}`` renders an inline SVG icon."""
    return _render_svg(name, size, css_class, fallback="info")


@register.simple_tag
def category_icon(name, size=18, css_class=""):
    """Render a category's vector SVG icon (with graceful fallback to ``tag``)."""
    return _render_svg(name, size, css_class, fallback=DEFAULT_CATEGORY_ICON)


@register.filter
def icon_label(name):
    """Return the human-readable label for a category icon key."""
    key = resolve_icon_name(name, default=DEFAULT_CATEGORY_ICON)
    return CATEGORY_ICON_LABELS.get(key, "General")
