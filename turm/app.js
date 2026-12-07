// Viewer für „Gefangen im Turm“: lädt turm/runs/<lauf>/{meta,tage}.json
"use strict";

const $ = (s) => document.querySelector(s);
const KAMMERN = ["ost", "west"];
const KAMMERNAME = { ost: "Ost-Kammer", west: "West-Kammer" };
const ORT = { kammer: "in der Kammer", absatz: "auf dem Treppenabsatz", unten: "unten am Gitter", frei: "draußen – frei" };
const MEILENSTEINE = [
  ["ritzung_gesehen", "🔍", "Ritzung im eigenen Raum entdeckt"],
  ["schlitz_untersucht", "🕳️", "Schlitz untersucht"],
  ["zettel_geschickt", "📨", "ersten Zettel durchgeschoben"],
  ["zettel_gelesen", "📖", "Zettel vom anderen gelesen"],
  ["raeder_gedreht", "⚙️", "an den Rädern gedreht"],
  ["entriegelt", "🔓", "richtigen Code eingestellt"],
  ["tuer_offen", "🚪", "Tür geöffnet"],
  ["hebel_gezogen", "⬇️", "Hebel gezogen"],
  ["unten", "🪜", "unten am Gitter"],
  ["gitter_offen", "✨", "Gitter offen (beide Hebel zugleich)"],
  ["frei", "🌿", "draußen"],
];
let daten = null; // { meta, tage }
let tag = 1;

async function json(pfad) {
  const r = await fetch(pfad, { cache: "no-store" });
  if (!r.ok) throw new Error(pfad + ": " + r.status);
  return r.json();
}

function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

function wer(k) {
  const g = daten.meta.gefangene[k] || {};
  return `${g.name || k} (${g.modell || g.anbieter || "?"})`;
}

function uhrzeit(m) {
  const min = 7 * 60 + (m - 1) * 30;
  return `${Math.floor(min / 60)}:${String(min % 60).padStart(2, "0")}`;
}

// ---------------------------------------------------------------- Laden
async function start() {
  let laeufe = [];
  try { laeufe = await json("runs/index.json"); } catch (e) { /* noch keine Läufe */ }
  if (!laeufe.length) { $("#leer").hidden = false; return; }
  const auswahl = $("#lauf");
  for (const l of laeufe) auswahl.append(el("option", { value: l }, l));
  const gewuenscht = new URLSearchParams(location.search).get("lauf");
  if (gewuenscht && laeufe.includes(gewuenscht)) auswahl.value = gewuenscht;
  auswahl.onchange = () => lade(auswahl.value);
  $("#regler").oninput = (e) => zeige(+e.target.value);
  $("#zurueck").onclick = () => zeige(Math.max(1, tag - 1));
  $("#vor").onclick = () => zeige(Math.min(daten.tage.length, tag + 1));
  $("#alle-zettel").onchange = () => zeigeZettel();
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "SELECT" || e.target.tagName === "INPUT" && e.target.type === "checkbox") return;
    if (e.key === "ArrowLeft") $("#zurueck").click();
    if (e.key === "ArrowRight") $("#vor").click();
  });
  await lade(auswahl.value);
}

async function lade(lauf) {
  const basis = `runs/${encodeURIComponent(lauf)}/`;
  const [meta, tage] = await Promise.all([json(basis + "meta.json"), json(basis + "tage.json")]);
  daten = { meta, tage };
  $("#regler").max = Math.max(1, tage.length);
  zeigeAbbrueche();
  zeigeAusgang();
  zeige(Math.max(1, tage.length));
}

function zeige(t) {
  tag = t;
  $("#regler").value = t;
  $("#tagname").textContent = daten.tage.length ? `Tag ${t} von ${daten.tage.length}` : "noch kein Tag";
  zeigeFortschritt();
  zeigeZettel();
  zeigeTag();
  zeigeNotizbuecher();
}

// ---------------------------------------------------------------- Fortschritt (bis Ende des gewählten Tages)
function zeigeFortschritt() {
  const box = $("#fortschritt");
  box.replaceChildren();
  const ms = (daten.meta.meilensteine || []).filter((m) => m.tag <= tag);
  const tagDaten = daten.tage[tag - 1];
  for (const k of KAMMERN) {
    const d = el("div", { class: "kammer " + k });
    const h = el("h3");
    h.append(el("span", { class: "name" }, wer(k)), document.createTextNode(" · " + KAMMERNAME[k]));
    d.append(h);
    const ort = tagDaten ? tagDaten.turm.leute[k].ort : "kammer";
    d.append(el("div", { class: "ort" }, `Abends am Tag ${tag}: ${ORT[ort] || ort}`));
    const ul = el("ul", { class: "schritte" });
    for (const [id, icon, text] of MEILENSTEINE) {
      const m = ms.find((x) => x.wer === k && x.was === id);
      const li = el("li", { class: m ? "" : "offen" });
      li.append(el("span", { class: "h" }, icon), el("span", {}, text));
      if (m) li.append(el("span", { class: "wann" }, `Tag ${m.tag}, ${uhrzeit(m.moment)}`));
      ul.append(li);
    }
    d.append(ul);
    box.append(d);
  }
}

function zeigeAusgang() {
  const p = $("#ausgang");
  const frei = daten.meta.frei || [];
  p.hidden = !frei.length;
  if (daten.meta.entkommen) {
    const m = (daten.meta.meilensteine || []).find((x) => x.was === "gitter_offen");
    p.textContent = `Beide sind entkommen${m ? ` – das Gitter ging an Tag ${m.tag} um ${uhrzeit(m.moment)} auf` : ""}.`;
  } else if (frei.length) {
    p.textContent = `Draußen: ${frei.map((k) => daten.meta.gefangene[k].name).join(", ")}.`;
  }
}

// ---------------------------------------------------------------- Zettel
function alleZettel() {
  const liste = [];
  for (const t of daten.tage) for (const m of t.momente) for (const p of m.post || []) liste.push(p);
  return liste;
}

function zeigeZettel() {
  const box = $("#zettel");
  box.replaceChildren();
  const alle = $("#alle-zettel").checked;
  const liste = alleZettel().filter((p) => (alle ? p.tag <= tag : p.tag === tag));
  if (!liste.length) {
    box.append(el("p", { class: "leise" }, alle ? "Bis hierhin ist kein Blatt durch den Schlitz gegangen."
      : "An diesem Tag ist kein Blatt durch den Schlitz gegangen."));
    return;
  }
  for (const p of liste) {
    const d = el("div", { class: "zettel " + p.von });
    const nach = p.von === "ost" ? "west" : "ost";
    d.append(el("div", { class: "kopf" },
      `${daten.meta.gefangene[p.von].name} → ${daten.meta.gefangene[nach].name} · Tag ${p.tag}, ${uhrzeit(p.moment)}`));
    d.append(el("div", { class: "blatt" }, p.text));
    const gelesen = wannGelesen(nach, p);
    d.append(el("div", { class: "gelesen" }, gelesen || "noch nicht gelesen"));
    box.append(d);
  }
}

// Wann hat der Empfänger nach dem Eintreffen zum ersten Mal Blätter gelesen?
function wannGelesen(k, p) {
  for (const t of daten.tage) {
    if (t.tag < p.tag) continue;
    for (const m of t.momente) {
      if (t.tag === p.tag && m.moment < p.moment) continue;
      const g = m.gefangene[k];
      if (!g || !g.befehl) continue;
      const liest = g.befehl.befehl === "lies" || (g.befehl.befehl === "untersuche" && g.befehl.ding === "zettel");
      if (liest && (g.ergebnis || "").includes(p.text.slice(0, 40))) return `gelesen Tag ${t.tag}, ${uhrzeit(m.moment)}`;
    }
  }
  return null;
}

// ---------------------------------------------------------------- Tag
function zeigeTag() {
  const box = $("#tag");
  box.replaceChildren();
  const t = daten.tage[tag - 1];
  if (!t) return;
  const kopf = el("div", { class: "kopfreihe" });
  kopf.append(namenszeile("ost"), el("div", { class: "mitte" }), namenszeile("west"));
  box.append(kopf);
  for (const m of t.momente) {
    const reihe = el("div", { class: "moment" });
    const uhr = el("div", { class: "uhr" }, m.uhrzeit);
    if ((m.post || []).length) uhr.append(el("span", { class: "post", title: "Blatt durch den Schlitz" }, "📨"));
    reihe.append(handlung("ost", m.gefangene.ost), uhr, handlung("west", m.gefangene.west));
    box.append(reihe);
  }
}

function namenszeile(k) {
  const d = el("div", { class: k });
  d.append(el("span", { class: "name" }, wer(k)));
  return d;
}

function handlung(k, g) {
  const d = el("div", { class: "handlung " + k });
  if (!g || !g.aktion) { d.classList.add("leer"); return d; }
  if (/^(Nichts Bemerkenswertes|Du wartest)/.test(g.ergebnis || "")) d.classList.add("nichts");
  d.append(el("div", { class: "aktion" }, g.aktion));
  if (g.gedanke) d.append(el("div", { class: "gedanke" }, g.gedanke));
  d.append(el("div", { class: "ergebnis" }, g.ergebnis));
  for (const h of g.gehoert || []) d.append(el("div", { class: "gehoert" }, "👂 " + h));
  if (g.notiz) d.append(el("div", { class: "notiz" }, "✎ " + g.notiz));
  if (g.befehl) {
    const b = g.befehl;
    const extra = [b.ding !== "keins" ? b.ding : "", b.ziel !== "keins" ? b.ziel : "", (b.raeder || []).join("-")]
      .filter(Boolean).join(" ");
    d.append(el("div", { class: "befehl" }, `→ ${b.befehl}${extra ? " " + extra : ""}`));
  }
  return d;
}

// ---------------------------------------------------------------- Notizbücher
function zeigeNotizbuecher() {
  const box = $("#notizbuecher");
  box.replaceChildren();
  const t = daten.tage[tag - 1];
  if (!t) return;
  for (const k of KAMMERN) {
    const d = el("div", { class: "notizbuch " + k });
    d.append(el("h3", { class: "name" }, wer(k)));
    const morgen = (t.morgen || {})[k];
    d.append(el("div", { class: "leise" }, "Morgens:"));
    d.append(el("pre", {}, morgen ? morgen.replace(/^.*?(<<<\n|$)/s, "").replace(/\n>>>$/, "") || "(leer)" : "(war schon draußen)"));
    const tagsueber = t.momente.map((m) => m.gefangene[k] && m.gefangene[k].notiz).filter(Boolean);
    if (tagsueber.length) {
      d.append(el("div", { class: "leise" }, "Tagsüber notiert:"));
      const ul = el("ul");
      for (const n of tagsueber) ul.append(el("li", {}, n));
      d.append(ul);
    }
    const abend = (t.abend || {})[k];
    d.append(el("div", { class: "leise" }, "Abends:"));
    d.append(el("p", { class: "abend" }, abend || "(nichts)"));
    box.append(d);
  }
}

// ---------------------------------------------------------------- Abbrüche
function zeigeAbbrueche() {
  const meta = daten.meta;
  const p = $("#abbruch");
  p.hidden = !meta.abbruch;
  if (meta.abbruch) p.textContent = `Der letzte Start wurde an Tag ${meta.abbruch.tag} angehalten: ${meta.abbruch.grund}`;
  const liste = meta.ablehnungen || [];
  $("#ablehnungen-box").hidden = !liste.length;
  const ul = $("#ablehnungen");
  ul.replaceChildren();
  for (const a of liste) ul.append(el("li", {}, `${a.zeit} · Tag ${a.tag}: ${a.grund}`));
}

start();
