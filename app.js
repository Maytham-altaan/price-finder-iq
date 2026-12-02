const form = document.getElementById("search-form");
const statusEl = document.getElementById("status");
const notesEl = document.getElementById("notes");
const resultsEl = document.getElementById("results");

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

  try {
    const resp = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, link, photo }),
    });
    const data = await resp.json();

    if (data.notes && data.notes.length) {
      notesEl.textContent = data.notes.join(" ");
    }

    if (!data.results.length) {
      statusEl.textContent = "ما لكينا نفس المنتج بالضبط بالمصادر العامة.";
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
    statusEl.textContent = "صار خطأ بالاتصال بالخادم.";
    console.error(err);
  }
});

// Demo helper: /?q=some+product auto-runs the search (used for demos/tests).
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
