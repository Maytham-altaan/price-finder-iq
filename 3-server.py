#!/usr/bin/env python3
"""
Price Finder IQ - prototype backend.

Single-file Python server, standard library only (no pip install needed).

What it does:
  - Serves the web UI (index.html / app.js / styles.css) from this folder.
  - POST /api/search accepts { "name": str, "link": str, "photo": str }
    and returns exact same-product matches from public sources,
    sorted cheapest first.

Providers (add your own in PROVIDERS):
  - demo:       built-in sample listings so the demo works offline.
  - adlibrary:  Meta Ad Library API (public ads). Needs META_ACCESS_TOKEN.
  - linkmeta:   when the user pastes a product link, fetches that public
                page once and reads its Open Graph title / price.

Run:  python3 server.py   then open http://localhost:8000
"""

import http.cookiejar
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8000"))

# Rough conversion so prices in different currencies can be compared.
# Edit freely; this is a prototype constant, not a live rate.
USD_TO_IQD = 1310

# ---------------------------------------------------------------------------
# Text normalisation and product matching
# ---------------------------------------------------------------------------

ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

STOPWORDS = {
    "the", "a", "an", "for", "with", "and", "or", "new", "original",
    "في", "من", "الى", "على", "مع", "او", "و", "جديد", "اصلي", "للبيع",
    "sale", "price", "offer", "عرض", "سعر", "حصري",
}


def normalize(text):
    """Lowercase, strip diacritics/tatweel, unify digits and alef forms."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = text.translate(ARABIC_INDIC)
    text = text.replace("ـ", "")  # tatweel
    text = re.sub(r"[أإآٱ]", "ا", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"ى", "ي", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    norm = normalize(text)
    return [t for t in norm.split() if t not in STOPWORDS and len(t) > 1]


MODEL_RE = re.compile(r"^(?=.*\d)[a-z0-9\u0600-\u06FF\-]+$")


def model_tokens(tok_list):
    """Tokens that look like a model/size identifier (contain a digit)."""
    return [t for t in tok_list if MODEL_RE.match(t)]


def is_exact_match(query, candidate_title):
    """
    Conservative 'same product' test:
      - every model-like token in the query must appear in the candidate
      - and at least 60% of the remaining query tokens must appear too.
    Anything weaker is dropped, because the user asked for the SAME
    product only, not similar ones.
    """
    q_toks = tokens(query)
    c_toks = set(tokens(candidate_title))
    if not q_toks or not c_toks:
        return False
    q_models = model_tokens(q_toks)
    if q_models and not all(m in c_toks for m in q_models):
        return False
    q_rest = [t for t in q_toks if t not in q_models]
    if q_rest:
        overlap = sum(1 for t in q_rest if t in c_toks) / len(q_rest)
        if overlap < 0.6:
            return False
    return True


# ---------------------------------------------------------------------------
# Price parsing
# ---------------------------------------------------------------------------

PRICE_RES = [
    # "$1,050" style, unit before the number
    (re.compile(r"\$\s*(\d[\d,]*(?:\.\d+)?)"), "usd"),
    # "25,000 دينار" / "15000 IQD" / "20 دولار" style
    (re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(دينار|د\.ع|iqd|usd|دولار|dollar)",
                re.IGNORECASE), None),
]


def parse_price(text):
    """Return (amount_in_iqd, display_string) or (None, None)."""
    if not text:
        return None, None
    t = text.translate(ARABIC_INDIC)
    for rx, forced in PRICE_RES:
        m = rx.search(t)
        if not m:
            continue
        raw = m.group(1).replace(",", "")
        raw = re.sub(r"[^\d.]", "", raw)
        try:
            amount = float(raw)
        except ValueError:
            continue
        unit = forced or (m.group(2).lower() if m.lastindex and m.lastindex >= 2 else "")
        if unit in ("usd", "دولار", "dollar"):
            iqd = amount * USD_TO_IQD
            return iqd, "$%s (~%s IQD)" % (raw, f"{int(iqd):,}")
        return amount, f"{int(amount):,} IQD"
    return None, None


# ---------------------------------------------------------------------------
# Providers. Each returns a list of listing dicts:
# {title, price_text, source, url, is_ad}
# ---------------------------------------------------------------------------

DEMO_LISTINGS = [
    {"title": "iPhone 15 Pro Max 256GB - جديد بالضمان", "price_text": "1,450,000 دينار",
     "source": "Demo - Baghdad Phones (facebook page)", "url": "https://www.facebook.com/", "is_ad": True},
    {"title": "ايفون iPhone 15 Pro Max 256GB مستعمل بحالة ممتازة", "price_text": "1,290,000 دينار",
     "source": "Demo - Mobile Souq (public post)", "url": "https://www.facebook.com/", "is_ad": False},
    {"title": "iPhone 15 Pro Max 256GB brand new sealed", "price_text": "$1,050",
     "source": "Demo - Tech Store IQ (instagram)", "url": "https://www.instagram.com/", "is_ad": True},
    {"title": "iPhone 15 (العادي) 128GB", "price_text": "890,000 دينار",
     "source": "Demo - should NOT match (different model)", "url": "https://www.facebook.com/", "is_ad": False},
    {"title": "Samsung Galaxy S24 Ultra 256GB", "price_text": "1,100,000 دينار",
     "source": "Demo - should NOT match (different product)", "url": "https://www.facebook.com/", "is_ad": False},
]


def demo_provider(query, link=None):
    return list(DEMO_LISTINGS)


def adlibrary_provider(query, link=None):
    """
    Meta Ad Library API - public ads only, official API, no scraping.
    Get a token: https://developers.facebook.com/tools/explorer/
    then: export META_ACCESS_TOKEN=...
    Docs: https://www.facebook.com/ads/library/api
    """
    token = os.environ.get("META_ACCESS_TOKEN")
    if not token or not query:
        return []
    params = {
        "access_token": token,
        "search_terms": query,
        "ad_reached_countries": "['IQ']",
        "ad_active_status": "ACTIVE",
        "limit": "25",
        "fields": "page_name,ad_creative_body,ad_creative_link_caption,"
                  "ad_creative_link_title,ad_snapshot_url",
    }
    url = "https://graph.facebook.com/v21.0/ads_archive?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # network / quota / auth - report, don't crash
        print("[adlibrary] error:", exc)
        return []
    out = []
    for ad in data.get("data", []):
        title = ad.get("ad_creative_link_title") or ""
        body = ad.get("ad_creative_body") or ""
        out.append({
            "title": title or body[:120],
            "price_text": " ".join([title, body]),
            "source": "Meta Ad Library - " + ad.get("page_name", ""),
            "url": ad.get("ad_snapshot_url", ""),
            "is_ad": True,
        })
    return out


def linkmeta_provider(query, link=None):
    """Fetch the pasted public product page once and read its metadata."""
    if not link:
        return []
    req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read(400_000).decode("utf-8", "replace")
    except Exception as exc:
        print("[linkmeta] error:", exc)
        return []
    def meta(prop):
        m = re.search(
            r'<meta[^>]+property=["\']og:%s["\'][^>]+content=["\']([^"\']+)' % prop,
            html, re.IGNORECASE)
        return m.group(1) if m else ""
    title = meta("title") or re.sub(r"<[^>]+>", "", html[:2000])[:120]
    price = meta("price:amount") or ""
    return [{
        "title": title,
        "price_text": price,
        "source": "Pasted link",
        "url": link,
        "is_ad": False,
    }]


SHOPINI_CARD_RE = re.compile(
    r'<a href="(https://www\.shopini\.com/[^"]+)"\s+'
    r'class="d-block text-reset hov-text-primary"\s+'
    r'title="([^"]+)">.*?'
    r'<span class="fw-700 text-primary">([^<]+)</span>',
    re.S,
)


def shopini_provider(query, link=None):
    """
    Shopini (Iraqi e-commerce) public search page.
    robots.txt: `User-agent: * / Disallow:` (empty) - crawling allowed.
    One GET of the public, server-rendered search page per user search;
    no cookies, no login. https://www.shopini.com/robots.txt
    """
    if not query:
        return []
    url = "https://www.shopini.com/search?keyword=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            html = resp.read(1_000_000).decode("utf-8", "replace")
    except Exception as exc:
        print("[shopini] error:", exc)
        return []
    out = []
    for href, title, price in SHOPINI_CARD_RE.findall(html):
        out.append({
            "title": title,
            "price_text": price.strip(),
            "source": "Shopini (shopini.com)",
            "url": href,
            "is_ad": False,
        })
    return out


def miswag_provider(query, link=None):
    """
    Miswag (Iraqi e-commerce) public search.
    robots.txt allows everything except cart/checkout/payment/orders/
    customer/auth. Flow: one GET of the public search page (the site then
    sets the same __anonToken cookie it gives every anonymous visitor),
    then one POST to /api/v2/search - the exact call the site's own
    frontend makes. No login, no personal cookies. User approved this
    route explicitly (Dec 2, 2026).
    """
    if not query:
        return []
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [("User-Agent", "Mozilla/5.0")]
    try:
        opener.open(
            "https://miswag.com/en/search?q=" + urllib.parse.quote(query),
            timeout=15).read(1024)
        body = json.dumps({"query": query, "page": 1, "perPage": 24}).encode()
        req = urllib.request.Request(
            "https://miswag.com/api/v2/search", data=body,
            headers={"Content-Type": "application/json",
                     "Accept": "application/json"})
        data = json.loads(opener.open(req, timeout=20).read().decode("utf-8"))
    except Exception as exc:
        print("[miswag] error:", exc)
        return []
    out = []
    for hit in (data.get("data") or {}).get("hits", []):
        title = (hit.get("title") or {}).get("AR") or \
                (hit.get("title") or {}).get("EN") or ""
        price = (hit.get("price") or {}).get("value")
        if not title or not price:
            continue
        out.append({
            "title": title,
            "price_text": f"{price} IQD",
            "source": "Miswag (miswag.com)",
            "url": hit.get("url", ""),
            "is_ad": False,
        })
    return out


PROVIDERS = [shopini_provider, miswag_provider, linkmeta_provider,
             adlibrary_provider, demo_provider]


def search(name=None, link=None, photo=None):
    query = name or ""
    notes = []
    if photo and not name:
        notes.append(
            "Photo-only search is a stub in this prototype: image matching "
            "(perceptual hash / reverse image search) needs an extra API. "
            "Add the product name for now."
        )
    raw = []
    for provider in PROVIDERS:
        if provider is demo_provider:
            continue  # demo data is a fallback only, never mixed with real results
        try:
            raw.extend(provider(query, link))
        except Exception as exc:
            print("[provider %s] error: %s" % (provider.__name__, exc))
    if not raw:
        notes.append("No live source returned results; showing built-in demo data.")
        raw = demo_provider(query, link)

    results = []
    for item in raw:
        if not is_exact_match(query, item["title"]):
            continue
        iqd, display = parse_price(item["price_text"] + " " + item["title"])
        if iqd is None:
            continue
        results.append({
            "title": item["title"],
            "price_iqd": round(iqd),
            "price_display": display,
            "source": item["source"],
            "url": item["url"],
            "is_ad": item["is_ad"],
        })
    # Cheapest first. Ad status is NOT used for ranking (per product spec).
    results.sort(key=lambda r: r["price_iqd"])
    return {"query": query, "count": len(results), "results": results, "notes": notes}


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------

class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/api/search":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_error(400, "bad json")
            return
        data = search(
            name=payload.get("name", ""),
            link=payload.get("link", ""),
            photo=payload.get("photo", ""),
        )
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        # CORS: allow the GitHub Pages demo (or any static host) to call the API.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, fmt, *args):
        print("[http] " + fmt % args)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print(f"Serving on http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
