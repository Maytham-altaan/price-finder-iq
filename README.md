# Price Finder IQ - كاشف السعر الأرخص

Give it a product **name**, **link**, or **photo**, and it finds the **same
exact product** on public Iraqi sources, sorted **cheapest first**. Ads are
labelled but never ranked first on purpose.

> Prototype v0.3 - built Dec 2, 2026.

## Try it live

**Web app:** <https://maytham-altaan.github.io/price-finder-iq/>

The page calls the hosted backend and returns **real prices** from public
Iraqi sources. If the backend is asleep (Render free tier sleeps after ~15
minutes idle; the first search after that takes up to a minute to wake), the
page falls back to a small clearly-labelled demo dataset.

**Backend API:** <https://price-finder-iq.onrender.com>

```bash
curl -X POST https://price-finder-iq.onrender.com/api/search \
  -H 'Content-Type: application/json' \
  -d '{"name":"iphone 15 128gb"}'
```

## Live sources searched today

| Source | How | Status |
|---|---|---|
| **Shopini** (shopini.com) | Public search results page (no login, robots.txt allows) | Live |
| **Miswag** (miswag.com) | Public search API using the anonymous token the site gives every visitor | Live |
| **Cart Iraq** (cartiraq.com) | Public Shopify products.json catalog, matched locally, cached 30 min | Live |
| **Al-Nabaa** (store.alnabaa.com) | Public Shopify products.json catalog, matched locally, cached 30 min | Live |
| **Iraqi Bazaar** (iraqibazaar.com) | Public WooCommerce Store API (no key) | Live |
| **Quds Store X** (qudsstorex.com) | Public server-rendered catalog pages, cached 30 min | Live |
| **Baqer Store** (baqer.store) | Public server-rendered search page | Live |
| **Sinaa Store** (sinaastore.com) | Public server-rendered search page | Live |

### Tested and excluded

| Source | Why excluded |
|---|---|
| OpenSooq Iraq (iq.opensooq.com) | Blocks non-browser traffic (403/empty) |
| Zaytoona (zaytoona.com) | Blocks non-browser traffic (403) |
| Elryan (elryan.com) | Client-rendered app (Vue Storefront); no public search data in the page and no public API found |
| ElectroMall (electromall.net) | Search page renders but prices load via client-side API only; nothing public to read |
| Facebook/Instagram search | Needs personal cookies: against Meta's terms, never implemented |

More public Iraqi sources are straightforward to add: write a function in
`server.py` and add it to `PROVIDERS`.

## Run it yourself

No installs needed, only Python 3:

```bash
python3 server.py
# open http://localhost:8000
```

To deploy your own copy: it is a single-file stdlib Python server. On
Render: New Web Service from this repo, build command
`pip install -r requirements.txt`, start command `python3 server.py`, free
instance.

## What works today

| Feature | Status |
|---|---|
| Web UI (Arabic, RTL): name / link / photo input | Works |
| Exact same-product matching (Arabic + English normalisation, model-token check) | Works |
| Price parsing (IQD / USD / Arabic-Indic digits), converted and sorted cheapest first | Works |
| Shopini provider (real listings) | Live |
| Miswag provider (real listings) | Live |
| Demo fallback (sample listings, clearly labelled, only when no live source answers) | Works |
| Meta **Ad Library** provider (official public API, no scraping) | Coded; needs `META_ACCESS_TOKEN` |
| Pasted-link reader (reads the public page's own title/price metadata) | Coded; blocked by some platforms |

## What still needs work

- **Meta Ad Library access token** (free):
  <https://developers.facebook.com/tools/explorer/> then
  `export META_ACCESS_TOKEN=...`
- **Photo search.** The photo field is a stub: matching by image needs a
  perceptual-hash / reverse-image service (e.g. Google Lens has no public
  API; options: Bing Visual Search API, or a self-hosted CLIP model).
- **Free-tier sleep.** The hosted backend on Render's free plan sleeps after
  about 15 minutes without traffic; the first search afterwards waits for a
  cold start (up to ~60 seconds). A paid plan or a keep-alive ping would fix
  it; none is used.

## How matching decides "same product"

1. Normalise Arabic/English (alef forms, taa marbuta, tatweel, digits).
2. Every model-like token in your query (e.g. `256gb`, `15`) must appear
   in the candidate title.
3. At least 60% of the remaining query words must appear too.
4. Anything weaker is dropped, so you only see the same product, not
   similar ones.

Then results are sorted by price converted to IQD (constant
`USD_TO_IQD = 1310` in `server.py` - update it or wire a live rate later).

## Files

- `index.html`, `app.js`, `styles.css` - the web UI
- `server.py` - backend: providers, matching, price parsing, API
- `requirements.txt` - empty on purpose (stdlib only), keeps hosts happy
