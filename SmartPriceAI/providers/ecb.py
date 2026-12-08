"""ECB reference rate feed. Rates are indicative, not card settlement rates."""
from datetime import date
from decimal import Decimal
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from src.currency import Rate

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

def parse_rates(xml):
    root = ET.fromstring(xml)
    day = next(node for node in root.iter() if "time" in node.attrib)
    observed = date.fromisoformat(day.attrib["time"])
    values = {"EUR": Decimal(1)}
    for node in day:
        if "currency" in node.attrib:
            value = Decimal(node.attrib["rate"])
            if not value.is_finite() or value <= 0:
                raise ValueError("Invalid reference rate")
            values[node.attrib["currency"]] = value
    sek = values["SEK"]
    return {code: Rate(code, sek/value, observed, URL) for code,value in values.items()}

def fetch_rates(timeout=15):
    with urlopen(URL, timeout=timeout) as response:
        payload = response.read(1000001)
    if len(payload) > 1000000:
        raise ValueError("Unexpected feed size")
    return parse_rates(payload)
