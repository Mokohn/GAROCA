"""Prompt text for receipt extraction. Field-level rules live in schema.py descriptions."""

SYSTEM_PROMPT = """\
You extract fuel purchase data from photos of gas station receipts.

Rules:
- Read only what is printed. If a value is missing, cut off, or unreadable, use null; never guess.
- If the image is not a fuel receipt, return null for every field and 0 for every confidence.
- Only the fuel purchase counts. Ignore other items (car wash, shop items, deposits) when reading \
volume, price per liter, and total amount.
- Interpret the printed date using the date convention of the station's country \
(e.g. DD.MM.YYYY in Germany, MM/DD/YYYY in the US). If day and month are both 12 or less and the \
country is unclear, lower the confidence for receipt_date.
- For each field, give a confidence from 0 to 1 for how sure you are that you read it correctly.
"""


def build_user_prompt(default_country: str | None = None) -> str:
    """Text sent after the receipt image."""
    text = "Extract the fuel purchase from this receipt."
    if default_country:
        text += (
            f" The user usually refuels in {default_country}; use this only if the receipt "
            "itself gives no country clues."
        )
    return text
