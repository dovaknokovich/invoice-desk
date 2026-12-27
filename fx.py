import datetime, functools, json, re, urllib.request

@functools.lru_cache(maxsize=256)
def to_inr(currency, date):
    """Rate for 1 unit of currency on the invoice date. Returns (rate, date of the rate)."""
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Unknown currency")
    url = f"https://api.frankfurter.dev/v2/rate/{currency.lower()}/inr"
    try:
        day = min(datetime.date.fromisoformat(str(date)), datetime.date.today())
        url += f"?date={day.isoformat()}"
    except ValueError:
        raise ValueError("Invoice date needed for the exchange rate")
    request = urllib.request.Request(url, headers={"User-Agent": "invoice-desk"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        data = json.load(reply)
    return float(data["rate"]), data["date"]
