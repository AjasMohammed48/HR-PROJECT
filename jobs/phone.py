"""Mobile numbers with a country code, stored as "+<code> <number>" (e.g. "+91 9876543210")."""
import re

DEFAULT_CC = "91"

# (calling code, country). India first, then the regions candidates most often apply from/to.
COUNTRY_CODES = [
    ("91", "India"),
    ("971", "United Arab Emirates"),
    ("966", "Saudi Arabia"),
    ("974", "Qatar"),
    ("965", "Kuwait"),
    ("968", "Oman"),
    ("973", "Bahrain"),
    ("65", "Singapore"),
    ("60", "Malaysia"),
    ("94", "Sri Lanka"),
    ("880", "Bangladesh"),
    ("977", "Nepal"),
    ("960", "Maldives"),
    ("92", "Pakistan"),
    ("1", "United States / Canada"),
    ("44", "United Kingdom"),
    ("353", "Ireland"),
    ("61", "Australia"),
    ("64", "New Zealand"),
    ("49", "Germany"),
    ("33", "France"),
    ("31", "Netherlands"),
    ("39", "Italy"),
    ("34", "Spain"),
    ("41", "Switzerland"),
    ("46", "Sweden"),
    ("27", "South Africa"),
    ("234", "Nigeria"),
    ("254", "Kenya"),
    ("63", "Philippines"),
    ("62", "Indonesia"),
    ("66", "Thailand"),
    ("84", "Vietnam"),
    ("852", "Hong Kong"),
    ("86", "China"),
    ("81", "Japan"),
    ("82", "South Korea"),
]
CODES = {c for c, _ in COUNTRY_CODES}
# Longest first so "+971..." matches 971, not 97 or 9.
_BY_LENGTH = sorted(CODES, key=len, reverse=True)


def choices():
    return [(c, f"{name} (+{c})") for c, name in COUNTRY_CODES]


def split_phone(value):
    """'+971 50 123 4567' -> ('971', '50 123 4567'). Numbers without '+' are treated as Indian."""
    value = (value or "").strip()
    if not value.startswith("+"):
        return DEFAULT_CC, value
    rest = value[1:].lstrip()
    digits = re.sub(r"\D", "", rest)
    for code in _BY_LENGTH:
        if digits.startswith(code):
            # Drop the code's digits from the front of the typed text, keeping the user's spacing.
            out, need = [], len(code)
            for i, ch in enumerate(rest):
                if need == 0:
                    return code, rest[i:].strip(" -")
                if ch.isdigit():
                    need -= 1
            return code, ""
    return DEFAULT_CC, value  # unknown code: keep the text as typed


def national_digits(cc, number):
    digits = re.sub(r"\D", "", number or "")
    # A leading 0 is a domestic trunk prefix almost everywhere (Italy keeps it).
    if cc != "39" and digits.startswith("0"):
        digits = digits.lstrip("0")
    return digits


def join_phone(cc, number):
    digits = national_digits(cc, number)
    return f"+{cc} {digits}" if digits else ""


def is_valid(cc, number):
    digits = national_digits(cc, number)
    return cc in CODES and 6 <= len(digits) and len(cc) + len(digits) <= 15
