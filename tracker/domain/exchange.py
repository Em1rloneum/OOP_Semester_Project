"""Automatic currency conversion using USD as the pivot currency.

OOP structure:
* ``ExchangeRateProvider`` (abstract) defines how USD-based exchange rates are
  obtained.
* ``StaticExchangeRateProvider`` supplies built-in reference rates for all 157
  supported ISO 4217 currencies so conversion works offline and in tests.
* ``LiveExchangeRateProvider`` fetches live USD rates from an open FX endpoint,
  caches them in Django's cache, and falls back to the built-in table if the
  network is unavailable.
* ``CurrencyConverter`` encapsulates cross-currency conversion (any currency to
  USD, USD to any currency, or any currency to any other currency via USD).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext

from .exceptions import BusinessRuleError
from .formatting import to_money

RATE_QUANTUM = Decimal("0.00000001")
CACHE_KEY = "budgetwise:usd_exchange_rates:v1"

# Reference units per 1 USD for all supported ISO 4217 currencies (checked Dec 2026).
FALLBACK_USD_RATES: dict[str, Decimal] = {
    "AED": Decimal("3.6725"),
    "AFN": Decimal("66.81293"),
    "ALL": Decimal("83.129083"),
    "AMD": Decimal("359.16884"),
    "AOA": Decimal("928.720982"),
    "ARS": Decimal("1629.4082"),
    "AUD": Decimal("1.547332"),
    "AWG": Decimal("1.79"),
    "AZN": Decimal("1.701404"),
    "BAM": Decimal("1.818699"),
    "BBD": Decimal("2"),
    "BDT": Decimal("124.778328"),
    "BHD": Decimal("0.376"),
    "BIF": Decimal("3014.438218"),
    "BMD": Decimal("1"),
    "BND": Decimal("1.298935"),
    "BOB": Decimal("12.053539"),
    "BRL": Decimal("5.762772"),
    "BSD": Decimal("1"),
    "BTN": Decimal("92.239408"),
    "BWP": Decimal("14.436644"),
    "BYN": Decimal("3.033114"),
    "BZD": Decimal("2"),
    "CAD": Decimal("1.442386"),
    "CDF": Decimal("2304.698619"),
    "CHF": Decimal("0.865966"),
    "CLF": Decimal("0.025885"),
    "CLP": Decimal("1023.126205"),
    "CNY": Decimal("6.701737"),
    "COP": Decimal("3494.215747"),
    "CRC": Decimal("444.231143"),
    "CUP": Decimal("24"),
    "CVE": Decimal("102.533886"),
    "CZK": Decimal("22.800812"),
    "DJF": Decimal("177.721"),
    "DKK": Decimal("6.951661"),
    "DOP": Decimal("62.071123"),
    "DZD": Decimal("139.058154"),
    "EGP": Decimal("54.257702"),
    "ERN": Decimal("15"),
    "ETB": Decimal("161.186217"),
    "EUR": Decimal("0.929898"),
    "FJD": Decimal("2.32252"),
    "FKP": Decimal("0.777626"),
    "GBP": Decimal("0.777627"),
    "GEL": Decimal("2.589737"),
    "GHS": Decimal("12.022559"),
    "GIP": Decimal("0.777626"),
    "GMD": Decimal("74.831195"),
    "GNF": Decimal("8876.147815"),
    "GTQ": Decimal("7.665694"),
    "GYD": Decimal("209.586488"),
    "HKD": Decimal("7.832839"),
    "HNL": Decimal("26.916717"),
    "HTG": Decimal("131.22567"),
    "HUF": Decimal("342.487385"),
    "IDR": Decimal("18434.148331"),
    "ILS": Decimal("3.338853"),
    "INR": Decimal("92.272991"),
    "IQD": Decimal("1519.328237"),
    "IRR": Decimal("1877381.993356"),
    "ISK": Decimal("127.164693"),
    "JMD": Decimal("159.102349"),
    "JOD": Decimal("0.709"),
    "JPY": Decimal("161.759058"),
    "KES": Decimal("130.269824"),
    "KGS": Decimal("87.484516"),
    "KHR": Decimal("4078.80013"),
    "KMF": Decimal("457.473949"),
    "KPW": Decimal("900"),
    "KRW": Decimal("1324.770718"),
    "KWD": Decimal("0.313981"),
    "KYD": Decimal("0.833333"),
    "KZT": Decimal("470.267419"),
    "LAK": Decimal("22504.957554"),
    "LBP": Decimal("89500"),
    "LKR": Decimal("333.155416"),
    "LRD": Decimal("162.373019"),
    "LSL": Decimal("17.611926"),
    "LYD": Decimal("6.48942"),
    "MAD": Decimal("10.222393"),
    "MDL": Decimal("18.580877"),
    "MGA": Decimal("4620.097749"),
    "MKD": Decimal("57.183494"),
    "MMK": Decimal("2103.836357"),
    "MNT": Decimal("3583.390355"),
    "MOP": Decimal("8.067875"),
    "MRU": Decimal("41.006297"),
    "MUR": Decimal("46.862977"),
    "MVR": Decimal("15.44737"),
    "MWK": Decimal("1742.3623"),
    "MXN": Decimal("19.856593"),
    "MYR": Decimal("4.173667"),
    "MZN": Decimal("63.73287"),
    "NAD": Decimal("17.611926"),
    "NGN": Decimal("1387.192826"),
    "NIO": Decimal("36.873489"),
    "NOK": Decimal("10.042677"),
    "NPR": Decimal("147.583053"),
    "NZD": Decimal("1.868028"),
    "OMR": Decimal("0.384497"),
    "PAB": Decimal("1"),
    "PEN": Decimal("3.474705"),
    "PGK": Decimal("4.555842"),
    "PHP": Decimal("64.155525"),
    "PKR": Decimal("276.799164"),
    "PLN": Decimal("4.154113"),
    "PYG": Decimal("6303.229978"),
    "QAR": Decimal("3.64"),
    "RON": Decimal("4.972475"),
    "RSD": Decimal("109.399183"),
    "RUB": Decimal("83.21019"),
    "RWF": Decimal("1481.709542"),
    "SAR": Decimal("3.75"),
    "SBD": Decimal("8.163901"),
    "SCR": Decimal("14.438038"),
    "SDG": Decimal("461.330925"),
    "SEK": Decimal("10.526145"),
    "SGD": Decimal("1.298935"),
    "SHP": Decimal("0.777626"),
    "SLE": Decimal("23.65877"),
    "SOS": Decimal("571.929503"),
    "SRD": Decimal("37.479144"),
    "SSP": Decimal("6242.706823"),
    "STN": Decimal("22.782208"),
    "SVC": Decimal("8.75"),
    "SYP": Decimal("121.809781"),
    "SZL": Decimal("17.611926"),
    "THB": Decimal("34.062425"),
    "TJS": Decimal("9.29035"),
    "TMT": Decimal("3.501354"),
    "TND": Decimal("3.106127"),
    "TOP": Decimal("2.447242"),
    "TRY": Decimal("51.238054"),
    "TTD": Decimal("6.774086"),
    "TWD": Decimal("33.080403"),
    "TZS": Decimal("2688.271147"),
    "UAH": Decimal("45.355"),
    "UGX": Decimal("4147.830711"),
    "USD": Decimal("1"),
    "UYU": Decimal("41.547688"),
    "UZS": Decimal("12237.54846"),
    "VED": Decimal("939.5581"),
    "VES": Decimal("939.5581"),
    "VND": Decimal("26005.159955"),
    "VUV": Decimal("122.638226"),
    "WST": Decimal("2.824143"),
    "XAD": Decimal("0.25"),
    "XAF": Decimal("609.965266"),
    "XCD": Decimal("2.7"),
    "XCG": Decimal("1.79"),
    "XOF": Decimal("609.965266"),
    "XPF": Decimal("110.965163"),
    "YER": Decimal("236.734158"),
    "ZAR": Decimal("17.611786"),
    "ZMW": Decimal("21.841888"),
    "ZWG": Decimal("26.5227"),
}


class ExchangeRateProvider(ABC):
    """Abstract source of USD-based exchange rates (units per 1 USD)."""

    @abstractmethod
    def get_usd_rates(self) -> dict[str, Decimal]:
        """Return a mapping of ISO 4217 currency code -> units per 1 USD."""


class StaticExchangeRateProvider(ExchangeRateProvider):
    """Deterministic built-in rates (used offline, as fallback, and in tests)."""

    def __init__(self, rates: dict[str, Decimal] | None = None):
        self._rates = dict(FALLBACK_USD_RATES if rates is None else rates)
        self._rates["USD"] = Decimal("1")

    def get_usd_rates(self) -> dict[str, Decimal]:
        return dict(self._rates)


class LiveExchangeRateProvider(ExchangeRateProvider):
    """Fetches live USD exchange rates, caches them, and falls back cleanly."""

    def __init__(
        self,
        url: str | None = None,
        timeout: float = 3.0,
        cache_seconds: int | None = None,
        fallback: ExchangeRateProvider | None = None,
    ):
        self.url = url or getattr(
            settings, "EXCHANGE_RATES_URL", "https://open.er-api.com/v6/latest/USD"
        )
        self.timeout = timeout
        self.cache_seconds = (
            getattr(settings, "EXCHANGE_RATES_CACHE_SECONDS", 6 * 60 * 60)
            if cache_seconds is None
            else cache_seconds
        )
        self.fallback = fallback or StaticExchangeRateProvider()

    def get_usd_rates(self) -> dict[str, Decimal]:
        cached = cache.get(CACHE_KEY)
        if cached:
            return cached

        rates = self.fallback.get_usd_rates()
        live = self._fetch_live()
        if live:
            rates.update(live)
            rates["USD"] = Decimal("1")
            cache.set(CACHE_KEY, rates, self.cache_seconds)
        else:
            # Brief negative cache so offline environments do not block every request.
            cache.set(CACHE_KEY, rates, 300)
        return rates

    def _fetch_live(self) -> dict[str, Decimal]:
        req = urllib.request.Request(
            self.url,
            headers={"Accept": "application/json", "User-Agent": "BudgetWise/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return {}

        if payload.get("result") != "success":
            return {}
        raw_rates = payload.get("rates")
        if not isinstance(raw_rates, dict):
            return {}

        parsed: dict[str, Decimal] = {}
        for code, value in raw_rates.items():
            try:
                rate = Decimal(str(value))
            except (InvalidOperation, ValueError, TypeError):
                continue
            if rate > 0:
                parsed[str(code).upper()] = rate
        return parsed


class CurrencyConverter:
    """Converts monetary amounts across any pair of currencies via USD."""

    def __init__(self, provider: ExchangeRateProvider | None = None):
        self._provider = provider or self._default_provider()
        self._cached_rates: dict[str, Decimal] | None = None

    @staticmethod
    def _default_provider() -> ExchangeRateProvider:
        if getattr(settings, "EXCHANGE_RATES_FETCH_LIVE", True):
            return LiveExchangeRateProvider()
        return StaticExchangeRateProvider()

    def _rates(self) -> dict[str, Decimal]:
        if self._cached_rates is None:
            self._cached_rates = self._provider.get_usd_rates()
        return self._cached_rates

    def _usd_rate_for(self, currency: str) -> Decimal:
        code = (currency or "").upper()
        rates = self._rates()
        rate = rates.get(code)
        if rate is None or rate <= 0:
            message = (
                gettext("Automatic conversion is not available for currency %(code)s.") % {"code": code}
                if code
                else gettext("Automatic conversion is not available for this currency.")
            )
            raise BusinessRuleError(message, field="currency")
        return rate

    def rate(self, from_currency: str, to_currency: str) -> Decimal:
        """Return how many units of ``to_currency`` equal 1 unit of ``from_currency``."""
        src = (from_currency or "").upper()
        dst = (to_currency or "").upper()
        if src == dst:
            return Decimal("1")
        src_per_usd = self._usd_rate_for(src)
        dst_per_usd = self._usd_rate_for(dst)
        return (dst_per_usd / src_per_usd).quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)

    def convert_exact(self, amount, from_currency: str, to_currency: str) -> Decimal:
        """Convert ``amount`` without intermediate minor-unit rounding (for sums)."""
        value = Decimal(amount or 0)
        src = (from_currency or "").upper()
        dst = (to_currency or "").upper()
        if src == dst or value == 0:
            return value
        src_per_usd = self._usd_rate_for(src)
        dst_per_usd = self._usd_rate_for(dst)
        return value * dst_per_usd / src_per_usd

    def convert(self, amount, from_currency: str, to_currency: str) -> Decimal:
        """Convert ``amount`` and round to ``to_currency``'s ISO minor units."""
        exact = self.convert_exact(amount, from_currency, to_currency)
        return to_money(exact, to_currency)

    def convert_with_rate(
        self, amount, from_currency: str, to_currency: str
    ) -> tuple[Decimal, Decimal]:
        """Return ``(converted_amount, exchange_rate)``."""
        return self.convert(amount, from_currency, to_currency), self.rate(from_currency, to_currency)


def get_converter() -> CurrencyConverter:
    """Return a ready-to-use ``CurrencyConverter`` for the current environment."""
    return CurrencyConverter()
