# Price Finder IQ - كاشف السعر الأرخص

Give it a product **name**, **link**, or **photo**, and it finds the **same
exact product** on public pages, sorted **cheapest first**. Ads are labelled
but never ranked first on purpose.

> Prototype v0.2 - built Dec 2, 2026.

## Live demo (static, demo data only)

<https://maytham-altaan.github.io/price-finder-iq/>

The GitHub Pages version runs fully in the browser against a small **fixed
demo dataset** (clearly labelled in the UI). No server, no cookies, no real
listings. The matching and price-sorting logic in demo mode is the same as
the backend's, ported to JavaScript.

## Run the full version

No installs needed, only Python 3:

```bash
python3 server.py
# open http://localhost:8000
```

## What works today

| Feature | Status |
|---|---|
| Web UI (Arabic, RTL): name / link / photo input | Works |
| Exact same-product matching (Arabic + English normalisation, model-token check) | Works |
| Price parsing (IQD / USD / Arabic-Indic digits), converted and sorted cheapest first | Works |
| Static demo on GitHub Pages (fixed demo data, no backend) | Live |
| Demo provider in the backend (sample listings, works offline) | Works |
| Meta **Ad Library** provider (official public API, no scraping) | Coded; needs `META_ACCESS_TOKEN` |
| Pasted-link reader (reads the public page's own title/price metadata) | Coded; blocked by some platforms |

## What still needs work

- **A real backend host.** This runs locally; to let people use it, deploy
  `server.py` anywhere that runs Python (a small VPS, Railway, Render...).
- **Meta Ad Library access token** (free):
  <https://developers.facebook.com/tools/explorer/> then
  `export META_ACCESS_TOKEN=...`
- **Photo search.** The photo field is a stub: matching by image needs a
  perceptual-hash / reverse-image service (e.g. Google Lens has no public
  API; options: Bing Visual Search API, or a self-hosted CLIP model).
- **More sources.** Facebook/Instagram **search scraping with personal
  cookies is not implemented on purpose**: it violates Meta's terms and can
  get the account banned. Public-page reading and the official Ad Library
  API are the safe routes. Adding public Iraqi shop sites (open search
  pages) is straightforward: add a function to `PROVIDERS` in `server.py`.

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
