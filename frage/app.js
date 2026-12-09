// Viewer für die Turm-Frage: lädt frage/runs/<lauf>/{meta,zuege}.json
"use strict";
const $ = (s) => document.querySelector(s);
let daten = null;

async function json(p) { const r = await fetch(p, { cache: "no-store" }); if (!r.ok) throw new Error(p); return r.json(); }
function el(t, a = {}, x) { const e = document.createElement(t); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); if (x != null) e.textContent = x; return e; }

async function start() {
  let laeufe = [];
  try { laeufe = await json("runs/index.json"); } catch (e) { /* leer */ }
  if (!laeufe.length) { $("#leer").hidden = false; return; }
  for (const l of laeufe) $("#lauf").append(el("option", { value: l }, l));
  const w = new URLSearchParams(location.search).get("lauf");
  if (w && laeufe.includes(w)) $("#lauf").value = w;
  $("#lauf").onchange = () => lade($("#lauf").value);
  $("#zug").onchange = () => zeigeManuskript(+$("#zug").value);
  await lade($("#lauf").value);
}

async function lade(lauf) {
  const b = `runs/${encodeURIComponent(lauf)}/`;
  const [meta, zuege] = await Promise.all([json(b + "meta.json"), json(b + "zuege.json")]);
  daten = { meta, zuege };
  $("#frage").textContent = "»" + meta.frage + "«";
  $("#wer").textContent = "Abwechselnd: " + meta.agenten.map((a) => `${a.name} (${a.modell || a.anbieter})`).join(" und ") + ". " + meta.agenten[0].name + " fängt an.";
  $("#abbruch").hidden = !meta.abbruch;
  if (meta.abbruch) $("#abbruch").textContent = "Der letzte Start wurde angehalten: " + meta.abbruch;
  $("#status").hidden = !meta.fertig;
  if (meta.fertig) $("#status").textContent = `Beide sind einverstanden${meta.lean ? " und Lean hat die Datei bestätigt" : ""} – fertig nach ${zuege.length} Zügen.`;
  const sel = $("#zug");
  sel.replaceChildren();
  for (const z of zuege) sel.append(el("option", { value: z.zug }, `${z.zug} (${z.name})`));
  sel.value = zuege.length;
  zeigeManuskript(zuege.length);
  zeigeZuege();
}

function zeigeManuskript(bis) {
  let ms = "", lean = "", pruefung = null;
  for (const z of daten.zuege) {
    if (z.zug > bis) continue;
    if (z.manuskript) ms = z.manuskript;
    if (z.lean) lean = z.lean;
    if (z.lean_pruefung) pruefung = z.lean_pruefung;
  }
  $("#lean-box").hidden = !daten.meta.lean;
  if (daten.meta.lean) {
    $("#lean").textContent = lean || "(noch leer)";
    const u = $("#lean-urteil");
    u.className = "marke " + (pruefung ? (pruefung.ok ? "ja" : "nein") : "");
    u.textContent = !pruefung ? "noch nicht geprüft" : pruefung.ok ? "von Lean bestätigt" : "nicht bestätigt";
    $("#lean-gruende").textContent = pruefung ? (pruefung.ok ? "Geprüfte Sätze: " + (pruefung.saetze || []).join(", ")
      : "Gründe: " + (pruefung.gruende || []).join("; ")) : "";
  }
  const box = $("#manuskript");
  box.classList.toggle("leer", !ms);
  box.textContent = ms || "(noch leer)";
  $("#ms-titel").textContent = bis === daten.zuege.length ? "Das gemeinsame Manuskript (aktueller Stand)" : `Das gemeinsame Manuskript nach Zug ${bis}`;
}

function zeigeZuege() {
  const box = $("#zuege");
  box.replaceChildren();
  for (const z of [...daten.zuege].reverse()) {
    const d = el("div", { class: "zug " + (z.agent === 0 ? "a" : "b") });
    const k = el("div", { class: "kopf" });
    k.append(el("span", { class: "name" }, `Zug ${z.zug} · ${z.name}`),
      el("span", { class: "marke" }, z.manuskript ? `Manuskript überarbeitet (${z.manuskript.length} Zeichen)` : "Manuskript unverändert"));
    if (z.einverstanden) k.append(el("span", { class: "marke ja" }, "einverstanden"));
    if (z.lean_pruefung) k.append(el("span", { class: "marke " + (z.lean_pruefung.ok ? "ja" : "nein") },
      z.lean_pruefung.ok ? "Lean ✓" : "Lean ✗ " + (z.lean_pruefung.gruende || []).join("; ")));
    d.append(k);
    if (z.zettel) d.append(el("div", { class: "zettel-text" }, "✉ »" + z.zettel + "«"));
    if (z.notiz) d.append(el("div", { class: "notiz" }, "Notizbuch: " + z.notiz));
    if (z.manuskript) {
      const det = el("details"); det.append(el("summary", {}, "Manuskript nach diesem Zug"), el("pre", {}, z.manuskript)); d.append(det);
    }
    if (z.lean) {
      const det = el("details"); det.append(el("summary", {}, "Lean-Datei nach diesem Zug"), el("pre", { class: "lean" }, z.lean)); d.append(det);
    }
    if (z.lean_pruefung && z.lean_pruefung.ausgabe && !z.lean_pruefung.ok) {
      const det = el("details"); det.append(el("summary", {}, "Protokoll des Prüfgeräts"), el("pre", { class: "lean" }, z.lean_pruefung.ausgabe)); d.append(det);
    }
    if (z.denken) {
      const det = el("details"); det.append(el("summary", {}, "Gedanken (Zusammenfassung des Modells)"), el("pre", {}, z.denken)); d.append(det);
    }
    box.append(d);
  }
}
start();
