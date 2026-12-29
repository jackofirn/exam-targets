"use strict";
const box = document.getElementById("whatif");
if (box) {
  const out = box.querySelector("[data-out]");
  const slides = [...box.querySelectorAll("input[type=range]")];
  const original = out.textContent;
  let turn = 0;
  const touched = new Set();
  const refresh = async () => {
    const mine = ++turn;
    const chosen = Object.fromEntries(slides.filter(s => touched.has(s)).map(s => [s.name, Number(s.value)]));
    try {
      const res = await fetch(box.dataset.url, {method: "POST", headers: {"Content-Type": "application/json"},
                                                body: JSON.stringify(chosen)});
      if (!res.ok) throw new Error(res.status);
      const r = await res.json();
      if (mine === turn) out.textContent = r.percent === null ? "Set the rest too" : `${r.shown} ${r.letter}`;
    } catch {
      if (mine === turn) out.textContent = "Couldn't work it out. Reload the page.";
    }
  };
  slides.forEach(s => s.addEventListener("input", () => {
    touched.add(s);
    s.nextElementSibling.textContent = `${s.value}%`;
    refresh();
  }));
  box.querySelector("[data-reset]").addEventListener("click", () => {
    turn++;
    touched.clear();
    slides.forEach(s => {
      s.value = s.defaultValue;
      s.nextElementSibling.textContent = s.nextElementSibling.defaultValue;
    });
    out.textContent = original;
  });
}
document.querySelector("[data-add-row]")?.addEventListener("click", () => {
  const body = document.querySelector("#cats tbody");
  const row = body.lastElementChild.cloneNode(true);
  row.querySelectorAll("input").forEach(i => { i.value = ""; });
  row.querySelectorAll("select").forEach(s => { s.selectedIndex = 0; });
  body.append(row);
  row.querySelector("input[name=cat_name]").focus();
});
document.querySelectorAll("form[data-confirm]").forEach(f =>
  f.addEventListener("submit", e => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));
