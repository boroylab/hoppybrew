"""
Currency Conversion Service

Handles currency conversion for supplier product prices.
Uses European Central Bank rates as primary source.

**No page waits for the ECB (#219).** HoppyBrew has to work with no internet,
or with a connection that swallows requests. So a price is converted with the
last rate that is known, the built-in ones being the very last resort, and a
newer rate is asked for beside it, every currency in its own thread. The last
known rates are kept in the database, so a restart does not go back to the
built-in ones.

Where a wrong rate would stay (the cost of a purchase), or where there is no
rate at all yet, the answer waits ``WAIT_SECONDS`` at most, and after one such
wait in vain nobody waits again for ``FAILURE_BACKOFF_SECONDS``.
"""

from logger_config import get_logger
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Callable, Dict, Hashable, Iterable, List, Optional
import json
import re
import threading
import time
import httpx

logger = get_logger(__name__)


# Default conversion rates (fallback when API unavailable)
# Updated: December 2024
DEFAULT_RATES: Dict[str, Decimal] = {
    "EUR": Decimal("1.0000"),
    "CZK": Decimal("0.0396"),  # 1 CZK ≈ 0.0396 EUR (approx 25.25 CZK/EUR)
    "USD": Decimal("0.9300"),  # 1 USD ≈ 0.93 EUR
    "GBP": Decimal("1.1800"),  # 1 GBP ≈ 1.18 EUR
    "PLN": Decimal("0.2330"),  # 1 PLN ≈ 0.233 EUR
    "HUF": Decimal("0.0026"),  # 1 HUF ≈ 0.0026 EUR
    # The rest of the app's currency list (2.1.1), so a price in one of them
    # is not taken 1:1 while the ECB cannot be reached.
    "CHF": Decimal("1.0600"),  # 1 CHF ≈ 1.06 EUR
    "DKK": Decimal("0.1340"),  # 1 DKK ≈ 0.134 EUR (pegged)
    "SEK": Decimal("0.0890"),  # 1 SEK ≈ 0.089 EUR
    "NOK": Decimal("0.0850"),  # 1 NOK ≈ 0.085 EUR
    "SKK": Decimal("0.0332"),  # Legacy Slovak Koruna (rarely used)
}

# ECB exchange rate API endpoint
ECB_API_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.{currency}.EUR.SP00.A"
# Only the latest day: without it the ECB answers the whole series since 1999
# (about 1 MB per currency).
ECB_PARAMS = {"lastNObservations": "1"}
ECB_TIMEOUT_SECONDS = 5.0
# After a failed lookup, how long to use the fallback before asking again, so
# an ECB outage costs one timeout an hour rather than one per page view.
FAILURE_BACKOFF_SECONDS = 60 * 60
# The longest a request waits for an answer, however many currencies it needs.
WAIT_SECONDS = 2.0

# The currencies the app shows and enters prices in (frontend
# SUPPORTED_CURRENCIES), plus USD. ``rates_per_eur`` asks the ECB for these
# only, so a caller cannot make the server fetch arbitrary series.
LIVE_RATE_CURRENCIES = frozenset(
    {"GBP", "CZK", "DKK", "SEK", "NOK", "PLN", "HUF", "CHF", "USD"}
)


class CurrencyService:
    """
    Currency conversion service with ECB rate support.

    Features:
    - Caches exchange rates to minimize API calls
    - Answers with the last known rate while a newer one is fetched
    - Falls back to default rates when API unavailable
    - Supports common brewing supplier currencies (EUR, CZK, USD, GBP)
    """

    def __init__(
        self,
        cache_duration_hours: int = 24,
        transport: Optional[httpx.BaseTransport] = None,
        last_known: Optional[Dict[str, Decimal]] = None,
        remember: Optional[Callable[[Dict[str, Decimal]], None]] = None,
    ):
        """
        Initialize currency service.

        Args:
            cache_duration_hours: How long to cache exchange rates
            transport: httpx transport for the ECB requests (tests)
            last_known: the ECB's rates of an earlier run of the app
            remember: is given all known rates whenever a new one came
        """
        # The rate and when it was fetched, on the monotonic clock; None for
        # one of an earlier run, which is used until there is a newer one.
        self._cache: Dict[str, tuple[Decimal, Optional[float]]] = {
            code: (rate, None) for code, rate in (last_known or {}).items()
        }
        self._remember = remember
        self._remembering = threading.Lock()
        self._failed: Dict[str, float] = {}
        # The ECB could not be reached at all: no currency is worth a try.
        self._unreachable_at: Optional[float] = None
        # What is being asked right now, each in its own thread.
        self._asking: Dict[Hashable, threading.Thread] = {}
        self._lock = threading.Lock()
        # A past day's rate never changes.
        self._on_day: Dict[tuple[str, date], Decimal] = {}
        self._cache_duration = cache_duration_hours * 3600
        self._rates = DEFAULT_RATES.copy()
        self._transport = transport

    def get_rate(
        self, from_currency: str, to_currency: str = "EUR", wait: bool = False
    ) -> Decimal:
        """
        Get exchange rate between currencies: the last one known.

        Args:
            from_currency: Source currency code (e.g., "CZK")
            to_currency: Target currency code (default "EUR")
            wait: The rate will be stored: give a newer one ``WAIT_SECONDS``

        Returns:
            Exchange rate as Decimal
        """
        from_currency = from_currency.upper()
        to_currency = to_currency.upper()

        # Same currency = no conversion
        if from_currency == to_currency:
            return Decimal("1.0000")

        if from_currency != "EUR":
            asked = self._ask_for_newer([from_currency])
            # A currency with no rate of any kind would be taken 1:1.
            if wait or not self._has_rate(from_currency):
                self._wait_for(asked)

        if from_currency in self._cache:
            rate = self._cache[from_currency][0]
        else:
            # Fall back to default rates
            rate = self._rates.get(from_currency)
            if rate is None:
                logger.warning(
                    f"Unknown currency {from_currency}, using 1:1 rate"
                )
                return Decimal("1.0000")

        # If converting to non-EUR, need additional calculation
        if to_currency != "EUR":
            target_rate = self.get_rate(to_currency, "EUR", wait)
            if target_rate > 0:
                rate = rate / target_rate

        return rate

    def convert(
        self,
        amount: Decimal | float | int,
        from_currency: str,
        to_currency: str = "EUR",
        round_places: int = 2,
        wait: bool = False,
    ) -> Decimal:
        """
        Convert amount from one currency to another.

        Args:
            amount: Amount to convert
            from_currency: Source currency code
            to_currency: Target currency code (default EUR)
            round_places: Decimal places to round to
            wait: See ``get_rate``

        Returns:
            Converted amount as Decimal
        """
        if isinstance(amount, (int, float)):
            amount = Decimal(str(amount))

        rate = self.get_rate(from_currency, to_currency, wait)
        result = amount * rate

        # Round to specified decimal places
        return result.quantize(
            Decimal(f"0.{'0' * round_places}"),
            rounding=ROUND_HALF_UP
        )

    def to_eur(
        self,
        amount: Decimal | float | int,
        currency: Optional[str],
        on: Optional[date] = None,
    ) -> Optional[Decimal]:
        """``amount`` in EUR, unrounded; ``None`` in a currency with no rate.

        ``on`` is the day it was paid: the rate of that day when the ECB
        answers, else the last one known (#269). It is stored with the
        purchase, so this is worth a short wait.

        ``convert`` takes an unknown currency 1:1, which on a shopping list
        reads as a price (#198). No currency at all is EUR, the app's own.
        """
        code = (currency or "EUR").strip().upper()
        if code != "EUR" and code not in self._rates and code not in LIVE_RATE_CURRENCIES:
            return None
        long_ago = on is not None and on < date.today()
        rate = self.rate_on(code, on, patient=False) if long_ago else None
        if rate is None:
            rate = self.get_rate(code, wait=on is not None and not long_ago)
        return Decimal(str(amount)) * rate

    def rate_on(self, currency: str, day: date, patient: bool = True) -> Optional[Decimal]:
        """The ECB's own rate to EUR on ``day``, or ``None`` when it gives none.

        Never a built-in rate: this is what a stored purchase is corrected with
        (#269), and a guess would be stored for good. The ECB has no rate on a
        weekend or holiday; the last one before it counts.

        Not ``patient``: somebody is waiting for the page.
        """
        code = currency.strip().upper()
        if code == "EUR":
            return Decimal("1")
        if code not in LIVE_RATE_CURRENCIES:
            return None
        if (code, day) not in self._on_day and not self._failed_lately(code):
            if patient:
                self._fetch_rate_on(code, day)
            else:
                self._wait_for([self._ask((code, day), lambda: self._fetch_rate_on(code, day))])
        return self._on_day.get((code, day))

    def _fetch_rate_on(self, code: str, day: date) -> None:
        rate = self._ask_ecb(
            code,
            {
                **ECB_PARAMS,
                "startPeriod": (day - timedelta(days=10)).isoformat(),
                "endPeriod": day.isoformat(),
            },
        )
        if rate is not None:
            self._on_day[(code, day)] = rate

    def convert_product_price(
        self,
        product: Dict,
        target_currency: str = "EUR"
    ) -> Dict:
        """
        Convert a product's price to target currency.

        Modifies the product dict in-place and adds:
        - price_original: Original price
        - currency_original: Original currency
        - price: Converted price
        - currency: Target currency

        Args:
            product: Product dictionary with 'price' and 'currency' keys
            target_currency: Target currency code

        Returns:
            Modified product dictionary
        """
        price = product.get("price")
        currency = product.get("currency", "EUR")

        if price is None:
            return product

        # Store original values
        product["price_original"] = price
        product["currency_original"] = currency

        # Convert if needed
        if currency.upper() != target_currency.upper():
            try:
                converted = self.convert(price, currency, target_currency)
                product["price"] = float(converted)
                product["currency"] = target_currency.upper()
                logger.debug(
                    f"Converted {price} {currency} -> {converted} {target_currency}"
                )
            except Exception as e:
                logger.error(f"Currency conversion failed: {e}")
        else:
            product["currency"] = target_currency.upper()

        return product

    def _is_fresh(self, currency: str) -> bool:
        _, fetched_at = self._cache.get(currency, (None, None))
        return fetched_at is not None and time.monotonic() - fetched_at < self._cache_duration

    def _has_rate(self, currency: str) -> bool:
        return currency in self._cache or currency in self._rates

    def _ask_for_newer(self, currencies: Iterable[str]) -> List[threading.Thread]:
        """Fetch the rates that are a day old or missing, all at the same time."""
        return [
            self._ask(code, lambda code=code: self._fetch_ecb_rate(code))
            for code in currencies
            if re.fullmatch("[A-Z]{3}", code)
            and not self._is_fresh(code)
            and not self._failed_lately(code)
        ]

    def _ask(self, what: Hashable, fetch: Callable[[], object]) -> threading.Thread:
        """Run ``fetch`` beside the request; one that is running already is shared."""

        def run() -> None:
            try:
                fetch()
            finally:
                with self._lock:
                    self._asking.pop(what, None)

        with self._lock:
            thread = self._asking.get(what)
            if thread is None:
                thread = threading.Thread(target=run, name="exchange-rate", daemon=True)
                self._asking[what] = thread
                thread.start()
        return thread

    def _wait_for(self, threads: List[threading.Thread]) -> None:
        """Wait for them, ``WAIT_SECONDS`` in all; in vain is as good as no answer."""
        until = time.monotonic() + WAIT_SECONDS
        for thread in threads:
            thread.join(max(0.0, until - time.monotonic()))
        if any(thread.is_alive() for thread in threads):
            self._unreachable_at = time.monotonic()

    def _fetch_ecb_rate(self, currency: str) -> Optional[Decimal]:
        """Fetch exchange rate from ECB API.

        A failure is remembered for ``FAILURE_BACKOFF_SECONDS``; until then
        this answers ``None`` without asking again.
        """
        if self._failed_lately(currency):
            return None
        rate = self._ask_ecb(currency, ECB_PARAMS)
        if rate is None:
            self._failed[currency] = time.monotonic()
            return None
        self._failed.pop(currency, None)
        logger.info(f"Fetched ECB rate: 1 {currency} = {rate:.4f} EUR")
        self._cache[currency] = (rate, time.monotonic())
        # One at a time, so the last one written has them all.
        with self._remembering:
            if self._remember is not None:
                self._remember({code: known for code, (known, _) in list(self._cache.items())})
        return rate

    def _failed_lately(self, currency: str) -> bool:
        return any(
            failed_at is not None
            and time.monotonic() - failed_at < FAILURE_BACKOFF_SECONDS
            for failed_at in (self._failed.get(currency), self._unreachable_at)
        )

    def _ask_ecb(self, currency: str, params: Dict[str, str]) -> Optional[Decimal]:
        """The last rate the ECB has for ``params``, as EUR for 1 ``currency``."""
        try:
            # ECB provides rates as X currency per 1 EUR
            # We need to invert for our use case (1 X = ? EUR)
            url = ECB_API_URL.format(currency=currency)

            with httpx.Client(
                timeout=ECB_TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                response = client.get(
                    url,
                    params=params,
                    headers={"Accept": "application/json"}
                )
                self._unreachable_at = None

                # A period with no rate is a 200 with nothing in it.
                if response.status_code == 200 and response.content:
                    data = response.json()
                    # Navigate ECB SDMX JSON structure
                    # DataSet -> Series -> Obs -> value
                    observations = data.get("dataSets", [{}])[0].get(
                        "series", {}
                    ).get("0:0:0:0:0", {}).get("observations", {})

                    if observations:
                        # Get latest observation
                        latest_key = max(observations.keys(), key=int)
                        rate_per_eur = Decimal(
                            str(observations[latest_key][0]))
                        # Invert: 1 currency = 1/rate EUR
                        return Decimal("1") / rate_per_eur

                logger.warning(
                    f"ECB API gave no rate for {currency} "
                    f"(HTTP {response.status_code})"
                )

        except httpx.TransportError as e:
            self._unreachable_at = time.monotonic()
            logger.warning(f"The ECB cannot be reached for {currency}: {type(e).__name__}")
        except Exception as e:
            logger.warning(f"ECB API request failed for {currency}: {e}")

        return None

    def rates_per_eur(self, currencies: Iterable[str]) -> Dict[str, float]:
        """Current ECB rates as units of each currency per 1 EUR.

        The shape the frontend converts with (``CZK: 24.5``). Only currencies in
        ``LIVE_RATE_CURRENCIES`` are looked up. The last rate the ECB gave is
        the answer; one it never gave is left out rather than answered with a
        built-in one, so the caller keeps its own fallback for it. EUR is the
        base and never asked for.
        """
        codes = sorted({c.strip().upper() for c in currencies} & LIVE_RATE_CURRENCIES)
        asked = self._ask_for_newer(codes)
        if not all(code in self._cache for code in codes):
            self._wait_for(asked)
        return {
            code: float(round(Decimal("1") / self._cache[code][0], 6))
            for code in codes
            if code in self._cache
        }

    def update_default_rates(self, rates: Dict[str, float]) -> None:
        """
        Update default fallback rates.

        Args:
            rates: Dictionary of currency code to EUR rate
        """
        for currency, rate in rates.items():
            self._rates[currency.upper()] = Decimal(str(rate))

    def get_supported_currencies(self) -> list[str]:
        """Get list of supported currency codes."""
        return list(self._rates.keys())


#: Where the last known rates are kept (``modules/install_state``).
RATES_MARKER = "exchange_rates"


def _stored_rates() -> Dict[str, Decimal]:
    """The ECB's rates of the last run, or none. Never raises."""
    from database import get_session_local
    from modules.install_state import get_marker

    try:
        with get_session_local()() as db:
            stored = json.loads(get_marker(db, RATES_MARKER) or "{}")
        return {code: Decimal(rate) for code, rate in stored.items() if Decimal(rate) > 0}
    except Exception as exc:
        logger.warning("The last exchange rates could not be read (%s)", type(exc).__name__)
        return {}


def _store_rates(rates: Dict[str, Decimal]) -> None:
    """Keep them for the next run. Never raises."""
    from database import get_session_local
    from modules.install_state import set_marker

    try:
        with get_session_local()() as db:
            set_marker(db, RATES_MARKER, json.dumps({code: str(rate) for code, rate in rates.items()}))
            db.commit()
    except Exception as exc:
        logger.warning("The exchange rates could not be kept (%s)", type(exc).__name__)


# Singleton instance for app-wide use
_currency_service: Optional[CurrencyService] = None


def get_currency_service() -> CurrencyService:
    """Get or create the currency service singleton."""
    global _currency_service
    if _currency_service is None:
        _currency_service = CurrencyService(last_known=_stored_rates(), remember=_store_rates)
    return _currency_service
