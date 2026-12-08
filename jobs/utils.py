import re


def whatsapp_number(phone):
    """Digits for wa.me links.

    Numbers written with a "+" already carry their country code. Bare 10-digit
    numbers (no "+") are treated as Indian and get +91.
    """
    raw = (phone or "").strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        return digits if 8 <= len(digits) <= 15 else ""
    digits = digits.lstrip("0") if len(digits) == 11 and digits.startswith("0") else digits
    if len(digits) == 10:
        return "91" + digits
    return digits if 11 <= len(digits) <= 15 else ""
