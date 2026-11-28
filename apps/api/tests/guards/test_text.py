"""Reading a number out of a spreadsheet cell or an invoice line.

`core.text` is under the guards' 100% gate (`npm run test:guards`) because the
price guard reads numbers with it; these tests live here so the gate counts them.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from dealerai.core.text import parse_number


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("165000", "165000"),
        ("165,000", "165000"),
        ("165.000", "165000"),
        ("AED 165,000", "165000"),
        ("165 000", "165000"),
        ("165,000.50", "165000.50"),
        ("165.000,50", "165000.50"),
        ("١٦٥٠٠٠", "165000"),
        ("١٦٥,٠٠٠ درهم", "165000"),
        ("12 000 km", "12000"),
        # Four digits after a lone separator cannot be a thousands group. Read
        # as one, an exchange rate of 3.6725 becomes 36725.
        ("3.6725", "3.6725"),
        ("1,234.5678", "1234.5678"),
        ("1,250,000", "1250000"),
    ],
)
def test_numbers_survive_a_spreadsheet(raw: str, expected: str) -> None:
    assert parse_number(raw) == Decimal(expected)


def test_a_dotted_thousands_group_is_not_a_decimal() -> None:
    """The expensive one. Reading "165.000" as 165 prices a Land Cruiser at 165
    dirhams, and nobody notices until a customer arrives to buy it."""
    assert parse_number("165.000") == Decimal(165000)


def test_a_cell_with_no_number_is_an_error_not_a_zero() -> None:
    """A price of zero is a free car. Refusing the row is the only safe read."""
    for junk in ("N/A", "-", "call us", ""):
        with pytest.raises(ValueError, match="no number"):
            parse_number(junk)


def test_a_price_range_is_refused_not_read_as_one_number() -> None:
    """A range is two prices, and any one number read from it is wrong."""
    with pytest.raises(ValueError, match="could not read"):
        parse_number("120,000-150,000")
