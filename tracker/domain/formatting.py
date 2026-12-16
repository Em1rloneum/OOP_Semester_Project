"""Small formatting helpers shared by the domain layer and the templates."""

from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.utils.translation import gettext, ngettext

from ..currencies import CURRENCY_MINOR_UNITS

CENT = Decimal("0.01")
CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "INR": "₹",
    "KZT": "₸",
    "UZS": "so'm",
    "RUB": "₽",
    "JPY": "¥",
    "CNY": "¥",
    "KRW": "₩",
    "TRY": "₺",
    "UAH": "₴",
    "CAD": "$",
    "AUD": "$",
    "CHF": "Fr.",
}


def currency_decimal_places(currency: str | None) -> int:
    """Return the ISO minor-unit precision, defaulting to two decimal places."""
    return CURRENCY_MINOR_UNITS.get(currency, 2)


def _currency_quantum(currency: str | None) -> Decimal:
    return Decimal(1).scaleb(-currency_decimal_places(currency))


def has_currency_precision(value, currency: str) -> bool:
    """Whether a value can be represented without rounding in this currency."""
    amount = Decimal(value)
    return amount == amount.quantize(_currency_quantum(currency))


def currency_precision_message(currency: str) -> str:
    places = currency_decimal_places(currency)
    if places == 0:
        return gettext("%(currency)s amounts must be whole units.") % {"currency": currency}
    return ngettext(
        "%(currency)s amounts can have at most %(places)s decimal place.",
        "%(currency)s amounts can have at most %(places)s decimal places.",
        places,
    ) % {"currency": currency, "places": places}


def to_money(value, currency: str | None = None) -> Decimal:
    """Convert a number to a Decimal rounded to its currency's minor unit."""
    if value is None:
        value = Decimal("0")
    quantum = CENT if currency is None else _currency_quantum(currency)
    return Decimal(value).quantize(quantum, rounding=ROUND_HALF_UP)


def format_money(value, symbol: str | None = None) -> str:
    """Format a number as money, e.g. ``-$1,234.50``."""
    symbol = settings.CURRENCY_SYMBOL if symbol is None else symbol
    amount = to_money(value)
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol}{abs(amount):,.2f}"


def format_currency(value, currency: str, *, include_code: bool = True) -> str:
    """Include the ISO code unless the containing chart already labels the currency."""
    symbol = CURRENCY_SYMBOLS.get(currency, "")
    places = currency_decimal_places(currency)
    amount = to_money(value, currency)
    sign = "-" if amount < 0 else ""
    value_text = f"{abs(amount):,.{places}f}"
    if not symbol:
        formatted = value_text
    elif symbol in {"$", "€", "£", "₹", "₸", "₽", "¥", "₩", "₺", "₴"}:
        formatted = f"{symbol}{value_text}"
    else:
        formatted = f"{symbol} {value_text}"
    code = f"{currency} " if include_code else ""
    return f"{sign}{code}{formatted}"
