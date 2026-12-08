import json
import re
from urllib.request import Request, urlopen
from urllib.parse import urlsplit


ARABIC = re.compile(r"[\u0620-\u063f\u0641-\u064a\u066e-\u06d3\u0750-\u077f\u08a0-\u08c7]")


def contains_arabic(text):
    return bool(ARABIC.search(text))


def translate(endpoint, text):
    if urlsplit(endpoint).scheme not in {"http", "https"}:
        raise ValueError("Translation endpoint must be an HTTP or HTTPS URL.")
    request = Request(
        endpoint,
        data=json.dumps({"q": text, "source": "ar", "target": "en", "format": "text"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        value = json.loads(response.read(512_000))["translatedText"].strip()
    if not value or value == text or not re.search(r"[A-Za-z]", value):
        raise ValueError("Translator did not return usable English text.")
    return value
