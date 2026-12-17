from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext

# Maps the first part of a URL name (e.g. "transaction" in "transaction-list")
# to the sidebar section that should be highlighted.
NAV_SECTIONS = {
    "default": "manage",
}


def js_strings() -> dict[str, str]:
    """Text that static/js/app.js puts on the page, in the active language.

    Placeholders use the same ``%(name)s`` style as the Python messages.
    """
    return {
        "currencyPlaceholder": gettext("Type a currency code or name"),
        "noCurrencies": gettext("No matching currencies"),
        "chooseCurrency": gettext("Choose a currency from the matching options."),
        "convertsTo": gettext("Auto-converts to %(amount)s (1 %(from)s = %(rate)s %(to)s)"),
        "convertsToAccount": gettext(
            "Auto-converts to %(amount)s on %(account)s (1 %(from)s = %(rate)s %(to)s)"
        ),
        "willConvert": gettext("Will auto-convert from %(from)s to %(to)s (1 %(from)s = %(rate)s %(to)s)"),
        "willConvertAccount": gettext(
            "Will auto-convert from %(from)s to %(to)s on %(account)s (1 %(from)s = %(rate)s %(to)s)"
        ),
        "holdToConfirm": gettext("Hold to confirm"),
        "keepHolding": gettext("Keep holding..."),
        "holdLonger": gettext("Hold a little longer"),
        "confirmed": gettext("Confirmed!"),
        "working": gettext("Working..."),
        "exporting": gettext("Exporting..."),
        "exported": gettext("Exported"),
        "clearSearch": gettext("Clear search"),
        "favoriteAdd": gettext("Add to favorites"),
        "favoriteRemove": gettext("Remove from favorites"),
    }


def app_settings(request):
    """Values every template can use."""
    match = getattr(request, "resolver_match", None)
    url_name = (match.url_name or "") if match else ""
    section = url_name.split("-")[0]
    return {
        "APP_NAME": settings.APP_NAME,
        "CURRENCY_SYMBOL": settings.CURRENCY_SYMBOL,
        "TODAY": timezone.localdate(),
        "nav_section": NAV_SECTIONS.get(section, section),
        "JS_STRINGS": js_strings(),
    }
