const form = document.getElementById("search-form");
const statusEl = document.getElementById("status");
const notesEl = document.getElementById("notes");
const resultsEl = document.getElementById("results");
const demoBanner = document.getElementById("demo-banner");

// ---------------------------------------------------------------------------
// Demo mode: when there is no backend (e.g. the GitHub Pages static demo),
// the same matching and price logic runs here in the browser against a small
// fixed demo dataset. This is DEMO DATA, not real listings.
// ---------------------------------------------------------------------------

const USD_TO_IQD = 1310;

const DEMO_LISTINGS = [
  { title: "iPhone 15 Pro Max 256GB - جديد بالضمان", price_text: "1,450,000 دينار",
    source: "Demo - Baghdad Phones (facebook page)", url: "https://www.facebook.com/", is_ad: true },
  { title: "ايفون iPhone 15 Pro Max 256GB مستعمل بحالة ممتازة", price_text: "1,290,000 دينار",
    source: "Demo - Mobile Souq (public post)", url: "https://www.facebook.com/", is_ad: false },
  { title: "iPhone 15 Pro Max 256GB brand new sealed", price_text: "$1,050",
    source: "Demo - Tech Store IQ (instagram)", url: "https://www.instagram.com/", is_ad: true },
  { title: "iPhone 15 (العادي) 128GB", price_text: "890,000 دينار",
    source: "Demo - should NOT match (different model)", url: "https://www.facebook.com/", is_ad: false },
  { title: "Samsung Galaxy S24 Ultra 256GB", price_text: "1,100,000 دينار",
    source: "Demo - should NOT match (different product)", url: "https://www.facebook.com/", is_ad: false },
];

const STOPWORDS = new Set([
  "the", "a", "an", "for", "with", "and", "or", "new", "original",
  "في", "من", "الى", "على", "مع", "او", "و", "جديد", "اصلي", "للبيع",
  "sale", "price", "offer", "عرض", "سعر", "حصري",
]);

const AR_INDIC = { "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9" };

function normalize(text) {
  if (!text) return "";
  let t = text.normalize("NFKD");
  t = t.replace(/[٠-٩]/g, (c) => AR_INDIC[c]);
  t = t.replace(/ـ/g, "");
  t = t.replace(/[أإآٱ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي");
  t = t.replace(/[̀-ͯ]/g, "");
  t = t.toLowerCase();
  t = t.replace(/[^\p{L}\p{N}\s]/gu, " ");
  return t.replace(/\s+/g, " ").trim();
}

function tokens(text) {
  return normalize(text).split(" ").filter((t) => t.length > 1 && !STOPWORDS.has(t));
}

const MODEL_RE = /^(?=.*\d)[a-z0-9\u0600-\u06FF-]+$/;

function isExactMatch(query, candidateTitle) {
  const qToks = tokens(query);
  const cToks = new Set(tokens(candidateTitle));
  if (!qToks.length || !cToks.size) return false;
  const qModels = qToks.filter((t) => MODEL_RE.test(t));
  if (qModels.length && !qModels.every((m) => cToks.has(m))) return false;
  const qRest = qToks.filter((t) => !qModels.includes(t));
  if (qRest.length) {
    const overlap = qRest.filter((t) => cToks.has(t)).length / qRest.length;
    if (overlap < 0.6) return false;
  }
  return true;
}

function parsePrice(text) {
  if (!text) return [null, null];
  const t = text.replace(/[٠-٩]/g, (c) => AR_INDIC[c]);
  let m = /\$\s*(\d[\d,]*(?:\.\d+)?)/.exec(t);
  if (m) {
    const raw = m[1].replace(/,/g, "");
    const amount = parseFloat(raw);
    if (!isNaN(amount)) {
      const iqd = amount * USD_TO_IQD;
      return [iqd, `$${raw} (~${Math.round(iqd).toLocaleString("en-US")} IQD)`];
    }
  }
  m = /(\d[\d,]*(?:\.\d+)?)\s*(دينار|د\.ع|iqd|usd|دولار|dollar)/i.exec(t);
  if (m) {
    const raw = m[1].replace(/,/g, "");
    const amount = parseFloat(raw);
    if (isNaN(amount)) return [null, null];
    const unit = m[2].toLowerCase();
    if (["usd", "دولار", "dollar"].includes(unit)) {
      const iqd = amount * USD_TO_IQD;
      return [iqd, `$${raw} (~${Math.round(iqd).toLocaleString("en-US")} IQD)`];
    }
    return [amount, `${Math.round(amount).toLocaleString("en-US")} IQD`];
  }
  return [null, null];
}

function demoSearch(name) {
  const results = [];
  for (const item of DEMO_LISTINGS) {
    if (!isExactMatch(name, item.title)) continue;
    const [iqd, display] = parsePrice(item.price_text + " " + item.title);
    if (iqd === null) continue;
    results.push({
      title: item.title,
      price_iqd: Math.round(iqd),
      price_display: display,
      source: item.source,
      url: item.url,
      is_ad: item.is_ad,
    });
  }
  // Cheapest first. Ad status is NOT used for ranking (per product spec).
  results.sort((a, b) => a.price_iqd - b.price_iqd);
  return { query: name, count: results.length, results, notes: [], demo: true };
}

// ---------------------------------------------------------------------------
// Search flow: try the Python backend first; fall back to demo mode.
// On GitHub Pages there is no backend on the same origin, so we also try the
// hosted backend. Demo data is the last resort only.
// ---------------------------------------------------------------------------

const BACKEND_URL = "https://price-finder-iq.onrender.com";

async function runSearch(name, link, photo) {
  const body = JSON.stringify({ name, link, photo });
  const endpoints = ["/api/search", BACKEND_URL + "/api/search"];
  for (const url of endpoints) {
    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
      });
      if (!resp.ok) throw new Error("no backend");
      const data = await resp.json();
      data.demo = false;
      return data;
    } catch {
      // try the next endpoint
    }
  }
  const data = demoSearch(name || link || "");
  if (photo && !name) {
    data.notes.push(
      "البحث بالصورة لحدها يحتاج خدمة مطابقة صور إضافية. حالياً اكتب اسم المنتج أيضاً."
    );
  }
  if ((link && !name) || photo) {
    data.notes.push(
      "بوضع العرض التجريبي ما نقدر نقرأ الروابط؛ النتائج من بيانات تجريبية فقط."
    );
  }
  return data;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("name").value.trim();
  const link = document.getElementById("link").value.trim();
  const photoInput = document.getElementById("photo");
  const photo = photoInput.files.length ? photoInput.files[0].name : "";

  if (!name && !link && !photo) {
    statusEl.textContent = "اكتب اسم، أو الصق رابط، أو ارفع صورة.";
    return;
  }

  statusEl.textContent = "يدوّر...";
  notesEl.textContent = "";
  resultsEl.innerHTML = "";
  demoBanner.hidden = true;

  try {
    const data = await runSearch(name, link, photo);

    if (data.demo) demoBanner.hidden = false;

    if (data.notes && data.notes.length) {
      notesEl.textContent = data.notes.join(" ");
    }

    if (!data.results.length) {
      statusEl.textContent = "ما لكينا نفس المنتج بالضبط" + (data.demo ? " بالبيانات التجريبية." : " بالمصادر العامة.");
      return;
    }

    statusEl.textContent = `لكينا ${data.count} نتيجة مطابقة، مرتبة من الأرخص:`;
    for (const r of data.results) {
      const li = document.createElement("li");
      li.className = "card";
      li.innerHTML = `
        <div class="price">${r.price_display}</div>
        <div class="title">${escapeHtml(r.title)}</div>
        <div class="source">${escapeHtml(r.source)}
          ${r.is_ad ? '<span class="badge">إعلان</span>' : ""}
        </div>
        <a href="${r.url}" target="_blank" rel="noopener">افتح المصدر</a>
      `;
      resultsEl.appendChild(li);
    }
  } catch (err) {
    statusEl.textContent = "صار خطأ بالبحث.";
    console.error(err);
  }
});

// Demo helper: ?q=some+product auto-runs the search (used for demos/tests).
const qp = new URLSearchParams(location.search).get("q");
if (qp) {
  document.getElementById("name").value = qp;
  form.dispatchEvent(new Event("submit"));
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
