import datetime as dt
import logging

import psycopg
import requests
from psycopg.types.json import Jsonb

from pelican.exceptions import EmptyExchangeRatesTableError
from pelican.util import settings
from pelican.util.services import commit, execute, get_cursor, rollback

logger = logging.getLogger("pelican.tools.exchange_rates_db")

BASE_URL = "https://data.fixer.io/api"


def load() -> list[tuple[dt.date, dict[str, float]]]:
    rows = execute("SELECT valid_on, rates FROM exchange_rates")
    return [(row["valid_on"], row["rates"]) for row in rows]


def update_from_fixer_io() -> None:
    logger.info("Starting currency exchange rates update.")

    with get_cursor() as cursor:
        query_result = cursor.execute("SELECT max(valid_on) AS max_valid_on FROM exchange_rates").fetchone()

        if query_result is None:
            raise EmptyExchangeRatesTableError

        max_date = query_result["max_valid_on"]
        date_now = dt.datetime.now(tz=dt.UTC).date()
        length = (date_now - max_date).days

        if not length:
            logger.info("Last available date is %s. Nothing to update.", max_date)
            return

        logger.info("Last available date is %s. %s date(s) will be updated.", max_date, length)
        access_key = settings.FIXER_IO_API_KEY

        try:
            # To get the list of currencies for testing:
            # curl 'https://data.fixer.io/api/symbols?access_key=' | jq '.symbols | keys | join(",")'
            response = requests.get(f"{BASE_URL}/symbols?access_key={access_key}", timeout=10)
            response.raise_for_status()
        except requests.RequestException as e:
            # The exception message can contain the URL, which contains the access key.
            logger.error(  # noqa: TRY400
                "Couldn't retrieve currency symbols: %s (status=%s)",
                type(e).__name__,
                getattr(e.response, "status_code", None),
            )
            return

        data = response.json()
        if not data["success"] or "symbols" not in data:
            logger.error("API request for currency symbols did not succeed: %r", data)
            return

        symbols = ",".join(data["symbols"])

        # Start at max_date, not the next day, because fixer.io occasionally revises rates.
        target_date = max_date
        # Don't retrieve today's exchange rates, because the data might be incomplete.
        while target_date < date_now:
            try:
                date_str = target_date.strftime("%Y-%m-%d")
                logger.info("Fetching exchange rates for %s.", date_str)

                # Datlab had already downloaded the exchange rates to EUR from another project. Changing the base would
                # require re-downloading decades of exchange rates. It makes no difference to the application's logic,
                # as all currency operations are performed in USD.
                #
                # The Basic plan is required to request rates for all base currencies. The Professional plan supports
                # the Time-Series Endpoint, which can request rates for multiple dates at once.
                # https://fixer.io/documentation
                response = requests.get(
                    f"{BASE_URL}/{date_str}?access_key={access_key}&base=EUR&symbols={symbols}", timeout=10
                )
                response.raise_for_status()
            except requests.RequestException as e:
                # The exception message can contain the URL, which contains the access key.
                logger.error(  # noqa: TRY400
                    "Couldn't retrieve currency rates on %s: %s (status=%s)",
                    date_str,
                    type(e).__name__,
                    getattr(e.response, "status_code", None),
                )
                break

            try:
                data = response.json()
                if not data["success"] or "rates" not in data:
                    logger.error("API request for currency rates on %s did not succeed.", date_str)
                    break

                parameters = {"valid_on": date_str, "rates": Jsonb(data["rates"])}
                cursor.execute(
                    """\
                    UPDATE exchange_rates
                    SET rates = %(rates)s, modified = current_timestamp
                    WHERE valid_on = %(valid_on)s AND rates <> %(rates)s
                    """,
                    parameters,
                )
                cursor.execute(
                    """\
                    INSERT INTO exchange_rates (valid_on, rates)
                    VALUES (%(valid_on)s, %(rates)s)
                    ON CONFLICT DO NOTHING
                    """,
                    parameters,
                )
            except psycopg.Error:
                logger.exception("Couldn't insert exchange rate")
                rollback()
                break

            else:
                commit()

            target_date += dt.timedelta(days=1)

        logger.info("Exchange rates update finished.")
