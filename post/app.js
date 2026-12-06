// Viewer für „Stille Post über Generationen“: lädt post/runs/<lauf>/{meta,generationen}.json
"use strict";

const $ = (s) => document.querySelector(s);
const WETTER = { Sonne: "☀️", Wolken: "☁️", Regen: "🌧️", Nebel: "🌫️", Sturm: "🌪️", Gewitter: "⛈️" };
const EREIGNIS = {
  gepflanzt: "🌱 gepflanzt", gegossen: "💧 gegossen", stein_im_fluss: "🪨 Stein in den Fluss",
  damm_fertig: "🌊 Damm fertig", hoehle_betreten: "🕳️ Höhle betreten", inschrift: "✍️ in den Stein geritzt",
  hoehlenzeichnung: "🎨 an die Höhlenwand gemalt", frucht_gegessen: "🍎 Frucht gegessen", frucht_gepflueckt: "🍎 Frucht gepflückt",
};
let daten = null;   // { meta, generationen, herkunft }
let gen = 1;

async function json(pfad) {
  const r = await fetch(pfad, { cache: "no-store" });
  if (!r.ok) throw new Error(pfad + ": " + r.status);
  return r.json();
}

function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

// ---------------------------------------------------------------- Was bleibt erhalten?
// Für jeden Brief: jede Folge von drei Wörtern bekommt eine Herkunft (die Generation, in der
// sie zuerst auftauchte und seitdem in jedem Brief ununterbrochen weitergegeben wurde).
function woerter(text) {
  const out = [];
  const re = /[\p{L}\p{N}]+/gu;
  let m;
  while ((m = re.exec(text || ""))) out.push({ w: m[0].toLowerCase(), von: m.index, bis: m.index + m[0].length });
  return out;
}

function berechneHerkunft(gens) {
  let vorher = new Map();
  return gens.map((g) => {
    const w = woerter(g.brief);
    const jetzt = new Map();
    const alterWort = new Array(w.length).fill(0);
    for (let i = 0; i + 2 < w.length; i++) {
      const t = w[i].w + " " + w[i + 1].w + " " + w[i + 2].w;
      const ursprung = vorher.has(t) ? vorher.get(t) : g.generation;
      if (!jetzt.has(t) || jetzt.get(t) > ursprung) jetzt.set(t, ursprung);
      const alter = g.generation - ursprung;
      for (let k = i; k < i + 3; k++) alterWort[k] = Math.max(alterWort[k], alter);
    }
    vorher = jetzt;
    const n = w.length || 1;
    const anteil = (min, max) => alterWort.filter((a) => a >= min && a <= max).length / n;
    return { woerter: w, alter: alterWort, anteile: [anteil(1, 1), anteil(2, 4), anteil(5, 9), anteil(10, 1e9)] };
  });
}

function stufe(alter) { return alter >= 10 ? 4 : alter >= 5 ? 3 : alter >= 2 ? 2 : alter >= 1 ? 1 : 0; }

function zeigeBrief(box, text, herkunft, abgeschnitten) {
  box.replaceChildren();
  box.classList.toggle("leer", !text);
  if (!text) { box.textContent = "(ein leeres Blatt – die erste Generation)"; return; }
  if (!herkunft) { box.textContent = text; return; }
  let pos = 0;
  const { woerter: w, alter } = herkunft;
  let i = 0;
  while (i < w.length) {
    const s = stufe(alter[i]);
    let j = i;
    while (j + 1 < w.length && stufe(alter[j + 1]) === s) j++;
    if (s === 0) { i = j + 1; continue; }
    box.append(document.createTextNode(text.slice(pos, w[i].von)));
    const span = el("span", { class: "alt" + s, title: `seit ${Math.max(...alter.slice(i, j + 1))} Generation(en) weitergegeben` },
      text.slice(w[i].von, w[j].bis));
    box.append(span);
    pos = w[j].bis;
    i = j + 1;
  }
  box.append(document.createTextNode(text.slice(pos)));
  if (abgeschnitten) box.append(el("div", { class: "abgeschnitten" }, "(Das Blatt war voll – hier wurde abgeschnitten.)"));
}

// ---------------------------------------------------------------- Laden
async function start() {
  let laeufe = [];
  try { laeufe = await json("runs/index.json"); } catch (e) { /* noch keine Läufe */ }
  if (!laeufe.length) { $("#leer").hidden = false; $("#generation").hidden = true; return; }
  const auswahl = $("#lauf");
  for (const l of laeufe) auswahl.append(el("option", { value: l }, l));
  const gewuenscht = new URLSearchParams(location.search).get("lauf");
  if (gewuenscht && laeufe.includes(gewuenscht)) auswahl.value = gewuenscht;
  auswahl.onchange = () => lade(auswahl.value);
  $("#regler").oninput = (e) => zeige(+e.target.value);
  $("#zurueck").onclick = () => zeige(Math.max(1, gen - 1));
  $("#vor").onclick = () => zeige(Math.min(daten.generationen.length, gen + 1));
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "SELECT") return;
    if (e.key === "ArrowLeft") $("#zurueck").click();
    if (e.key === "ArrowRight") $("#vor").click();
  });
  await lade(auswahl.value);
}

async function lade(lauf) {
  const basis = `runs/${encodeURIComponent(lauf)}/`;
  const [meta, generationen] = await Promise.all([json(basis + "meta.json"), json(basis + "generationen.json")]);
  daten = { meta, generationen, herkunft: berechneHerkunft(generationen) };
  const wer = (a) => (a ? `${a.name} (${a.modell || a.anbieter})` : "");
  $("#name-a").textContent = wer(meta.agenten[0]);
  $("#name-b").textContent = wer(meta.agenten[1]);
  $("#regler").max = Math.max(1, generationen.length);
  $("#generation").hidden = !generationen.length;
  baueKette();
  zeigeAbbrueche();
  zeige(Math.max(1, generationen.length));
}

function farbe(name) {
  const i = daten.meta.agenten.findIndex((a) => a.name === name);
  return i === 1 ? "var(--b)" : "var(--a)";
}

function baueKette() {
  const k = $("#kette");
  k.replaceChildren();
  daten.generationen.forEach((g, n) => {
    const d = el("div", { class: "glied", title: `Generation ${g.generation} – ${g.agent}, ${g.wetter}` });
    const s = el("div", { class: "saeule" });
    const a = daten.herkunft[n].anteile;
    ["var(--alt1)", "var(--alt2)", "var(--alt3)", "var(--alt4)"].forEach((f, i) => {
      const t = el("div");
      t.style.height = (a[i] * 100).toFixed(1) + "%";
      t.style.background = f;
      s.append(t);
    });
    const kreis = el("div", { class: "kreis" });
    kreis.style.background = farbe(g.agent);
    d.append(s, el("div", { class: "ic" }, WETTER[g.wetter] || ""), kreis, el("div", { class: "nr" }, String(g.generation)));
    d.onclick = () => zeige(n + 1);
    k.append(d);
  });
  const ab = daten.meta.abbruch;
  if (ab) {
    const d = el("div", { class: "glied fehlt", title: ab.grund });
    const kreis = el("div", { class: "kreis" });
    d.append(el("div", { class: "saeule" }), el("div", { class: "ic" }, "⚠"), kreis, el("div", { class: "nr" }, String(ab.generation)));
    k.append(d);
  }
}

function zeigeAbbrueche() {
  const ab = daten.meta.abbruch;
  $("#abbruch").hidden = !ab;
  if (ab) $("#abbruch").textContent = `Lauf angehalten bei Generation ${ab.generation} (${ab.agent}): ${ab.grund}`;
  const liste = daten.meta.ablehnungen || [];
  $("#ablehnungen-box").hidden = !liste.length;
  const ul = $("#ablehnungen");
  ul.replaceChildren();
  for (const a of liste) ul.append(el("li", {}, `${a.zeit} · Generation ${a.generation} · ${a.agent} (${a.modell}): ${a.grund}`));
}

// ---------------------------------------------------------------- Anzeige
function zeige(n) {
  if (!daten || !daten.generationen.length) return;
  gen = n;
  const g = daten.generationen[n - 1];
  $("#regler").value = n;
  $("#gen").textContent = `Generation ${n} / ${daten.generationen.length}`;
  $("#titel").textContent = `Generation ${g.generation} · ${g.agent}`;
  $("#titel").style.color = farbe(g.agent);
  $("#wetter").textContent = `${WETTER[g.wetter] || ""} ${g.wetter} · ${g.modell}`;
  zeigeBrief($("#brief-erhalten"), g.brief_erhalten, n > 1 ? daten.herkunft[n - 2] : null, n > 1 && daten.generationen[n - 2].brief_abgeschnitten);
  zeigeBrief($("#brief"), g.brief, daten.herkunft[n - 1], g.brief_abgeschnitten);
  zeigeTal(g);
  zeigeTag(g);
  document.querySelectorAll("#kette .glied").forEach((d, i) => d.classList.toggle("aktiv", i + 1 === n));
}

function zeigeTal(g) {
  const t = $("#tal");
  t.replaceChildren();
  const w = g.welt;
  if (g.ereignisse.length) {
    const p = el("div");
    for (const e of g.ereignisse) p.append(el("span", { class: "ereignis" }, EREIGNIS[e] || e));
    t.append(el("h3", {}, "An diesem Tag"), p);
  }
  if (g.nacht.length) {
    t.append(el("h3", {}, "In der Nacht"));
    const ul = el("ul");
    for (const e of g.nacht) ul.append(el("li", {}, e));
    t.append(ul);
  }
  t.append(el("h3", {}, "Feld"));
  const ul = el("ul");
  if (!w.pflanzen.length) ul.append(el("li", {}, "nichts gepflanzt"));
  for (const p of w.pflanzen) ul.append(el("li", {}, p.beschreibung + (p.durst ? ` · ${p.durst} Tag(e) ohne Wasser` : "")));
  if (w.verdorrt) ul.append(el("li", {}, `${w.verdorrt} verdorrt`));
  t.append(ul);
  t.append(el("h3", {}, "Fluss"));
  const damm = el("div", { class: "damm" });
  const f = el("div");
  f.style.width = Math.min(100, (w.damm / 20) * 100) + "%";
  damm.append(f);
  t.append(damm, el("div", { class: "leise" }, w.damm_fertig ? "Damm fertig – die Höhle ist offen." : `${w.damm} von 20 Steinen bis zum Damm`));
  t.append(el("h3", {}, "Im Stein geritzt"));
  const ins = el("ul");
  if (!w.inschriften.length) ins.append(el("li", {}, "nichts"));
  for (const i of w.inschriften.slice().reverse()) {
    const li = el("li", { class: "inschrift", title: i.text !== i.original ? "Ursprünglich: " + i.original : "" });
    li.append(document.createTextNode(`»${i.text}« `), el("span", { class: "wer" }, `Gen. ${i.generation}`));
    ins.append(li);
  }
  t.append(ins);
  if (w.hoehlenzeichnungen.length) {
    t.append(el("h3", {}, "An der Höhlenwand"));
    const h = el("ul");
    for (const i of w.hoehlenzeichnungen.slice().reverse()) {
      const li = el("li", { class: "inschrift" });
      li.append(document.createTextNode(`»${i.text}« `), el("span", { class: "wer" }, `Gen. ${i.generation}`));
      h.append(li);
    }
    t.append(h);
  }
  const korb = Object.entries(w.korb).filter(([, n]) => n).map(([d, n]) => `${n} ${d}`).join(", ");
  t.append(el("h3", {}, "Im Korb der Hütte"), el("div", {}, korb || "leer"));
}

function zeigeTag(g) {
  const ol = $("#tag");
  ol.replaceChildren();
  for (const s of g.schritte) {
    const li = el("li");
    li.append(el("div", { class: "m" }, `Moment ${s.moment} · ${s.ort}`));
    li.append(el("div", { class: "aktion" }, s.aktion));
    if (s.absicht) li.append(el("div", { class: "absicht" }, s.absicht));
    if (s.befehl) {
      const b = s.befehl;
      const teile = [b.befehl, b.ort !== "keiner" ? "→ " + b.ort : "", b.ding !== "keins" ? b.ding : "", b.text ? `»${b.text}«` : ""];
      li.append(el("div", { class: "befehl" }, "verstanden als: " + teile.filter(Boolean).join(" ")));
    }
    const erg = el("div", { class: "ergebnis" + (/^Du versuchst es\. Nichts/.test(s.ergebnis) ? " nichts" : "") });
    const zeilen = s.ergebnis.split("\n");
    if (zeilen.length > 2) {
      erg.append(document.createTextNode(zeilen[0]));
      const det = el("details");
      det.append(el("summary", {}, "was zu sehen war"), el("div", {}, zeilen.slice(1).join("\n")));
      erg.append(det);
    } else erg.textContent = s.ergebnis;
    li.append(erg);
    ol.append(li);
  }
}

start().catch((e) => { document.body.append(el("pre", {}, String(e))); });
