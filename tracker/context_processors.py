from django.conf import settings
from django.utils import timezone

# Maps the first part of a URL name (e.g. "transaction" in "transaction-list")
# to the sidebar section that should be highlighted.
NAV_SECTIONS = {
    "default": "manage",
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
    }
