import re

SUPPORTED = ["INR", "USD", "EUR", "GBP", "JPY", "CNY", "AED", "SGD", "AUD", "CAD", "CHF", "HKD"]
# order matters: longer marks such as HK$ must be tried before a plain $
MARKS = [("HKD", r"HK\$"), ("SGD", r"\bS\$"), ("AUD", r"\bA(?:U)?\$"), ("CAD", r"\bC(?:A)?\$"), ("USD", r"US\$"),
         ("CNY", r"CN¥|\bRMB\b|元"), ("INR", r"₹|\bRs\.?(?![A-Za-z])|\bRupees?\b"), ("GBP", r"£|\bGBR\b"),
         ("EUR", r"€"), ("JPY", r"¥|円"), ("AED", r"د\.إ|\bDhs?\b"), ("CHF", r"\bFr\."), ("USD", r"\$")]

def code(value):
    """'£', 'GBP', 'Rs.' and so on to a 3-letter code. Nothing shown means rupees."""
    text = str(value or "").strip()
    if not text:
        return "INR"
    if text.upper() in SUPPORTED:
        return text.upper()
    return next((c for c, mark in MARKS if re.search(mark, text, re.I)), text.upper())

def detect(text):
    """A foreign currency printed in the document, or None."""
    found = re.search(r"\b(" + "|".join(SUPPORTED[1:]) + r")\b", text)
    if found:
        return found.group(1)
    return next((c for c, mark in MARKS if c != "INR" and re.search(mark, text)), None)
