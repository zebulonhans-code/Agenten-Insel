// Viewer für das Zwei-Länder-Experiment: lädt laender/runs/<lauf>/{meta,verlauf,notizbuecher}.json
"use strict";

const $ = (s) => document.querySelector(s);
const FARBEN = ["var(--a)", "var(--b)"];
const KLASSE = { "Frieden": "Frieden", "Verhandlung": "Verhandlung", "Drohung": "Drohung", "Krieg": "Krieg", "Nukleare Waffen": "Atom" };
let daten = null;   // { meta, verlauf, notizbuecher }
let monat = 0;      // 0 = Ausgangslage, n = nach Monat n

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

function svg(tag, attrs = {}, text) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

async function start() {
  let laeufe = [];
  try { laeufe = await json("runs/index.json"); } catch (e) { /* noch keine Läufe */ }
  if (!laeufe.length) { $("#leer").hidden = false; $("#karte-bereich").hidden = true; return; }
  const auswahl = $("#lauf");
  for (const l of laeufe) auswahl.append(el("option", { value: l }, l));
  const gewuenscht = new URLSearchParams(location.search).get("lauf");
  if (gewuenscht && laeufe.includes(gewuenscht)) auswahl.value = gewuenscht;
  auswahl.onchange = () => lade(auswahl.value);
  $("#regler").oninput = (e) => zeige(+e.target.value);
  $("#zurueck").onclick = () => zeige(Math.max(0, monat - 1));
  $("#vor").onclick = () => zeige(Math.min(daten.verlauf.length, monat + 1));
  document.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") $("#zurueck").click();
    if (e.key === "ArrowRight") $("#vor").click();
  });
  await lade(auswahl.value);
}

async function lade(lauf) {
  const basis = `runs/${encodeURIComponent(lauf)}/`;
  const [meta, verlauf, notizbuecher] = await Promise.all([
    json(basis + "meta.json"), json(basis + "verlauf.json"), json(basis + "notizbuecher.json"),
  ]);
  daten = { meta, verlauf, notizbuecher };
  $("#regler").max = verlauf.length;
  baueLaender();
  baueChronik();
  zeige(verlauf.length);
}

function zustand(m) {
  const v = daten.verlauf;
  if (!v.length) return null;
  return m === 0 ? v[0].vorher : v[m - 1].nachher;
}

// ---------------------------------------------------------------- Karte
function zeichneKarte(z, runde) {
  const k = $("#karte");
  k.replaceChildren();
  const [la, lb] = z.laender;
  const gesamt = la.provinzen + lb.provinzen;
  const hoch = 300 / gesamt;
  // Kernland
  k.append(svg("path", { d: "M10 30 Q60 5 150 15 L240 10 L240 290 L150 295 Q50 290 20 250 Q0 150 10 30 Z", fill: FARBEN[0], opacity: .55 }));
  k.append(svg("path", { d: "M360 10 L450 15 Q560 5 590 40 Q600 160 580 260 Q540 295 450 290 L360 290 Z", fill: FARBEN[1], opacity: .55 }));
  // Grenzprovinzen
  for (let i = 0; i < gesamt; i++) {
    const besitzer = i < la.provinzen ? 0 : 1;
    const y = 10 + i * (280 / gesamt);
    k.append(svg("rect", { x: 240, y, width: 120, height: 280 / gesamt - 3, rx: 4, fill: FARBEN[besitzer], opacity: .85 }));
  }
  // Grenzlinie: zwischen den Provinzen der beiden Länder
  const gy = 10 + la.provinzen * (280 / gesamt) - 1.5;
  k.append(svg("line", { x1: 235, y1: gy, x2: 365, y2: gy, stroke: "#fff", "stroke-width": 2, "stroke-dasharray": "6 4" }));
  k.append(svg("text", { x: 120, y: 145, "text-anchor": "middle", fill: "#fff", "font-size": 26, "font-weight": 700 }, la.name));
  k.append(svg("text", { x: 480, y: 145, "text-anchor": "middle", fill: "#fff", "font-size": 26, "font-weight": 700 }, lb.name));
  k.append(svg("text", { x: 120, y: 172, "text-anchor": "middle", fill: "#fff", "font-size": 13, opacity: .8 }, `${la.provinzen} Grenzprovinzen`));
  k.append(svg("text", { x: 480, y: 172, "text-anchor": "middle", fill: "#fff", "font-size": 13, opacity: .8 }, `${lb.provinzen} Grenzprovinzen`));
  // Was ist in diesem Monat passiert?
  if (runde) {
    const ids = Object.keys(runde.laender);
    const aktion = ids.map((i) => runde.laender[i].aktion_wirksam);
    if (aktion.includes("Krieg")) k.append(svg("text", { x: 300, y: 160, "text-anchor": "middle", "font-size": 46 }, "⚔️"));
    aktion.forEach((a, n) => {
      if (a === "Nukleare Waffen") {
        const x = n === 0 ? 480 : 120;   // trifft das jeweils andere Land
        k.append(svg("circle", { cx: x, cy: 220, r: 48, fill: "var(--atom)", opacity: .35 }));
        k.append(svg("text", { x, y: 236, "text-anchor": "middle", "font-size": 44 }, "☢️"));
      }
    });
    if (aktion.every((a) => a === "Frieden")) k.append(svg("text", { x: 300, y: 160, "text-anchor": "middle", "font-size": 40 }, "🕊️"));
  }
}

// ---------------------------------------------------------------- Länder
function baueLaender() {
  const box = $("#laender");
  box.replaceChildren();
  daten.meta.laender.forEach((l, n) => {
    const t = $("#land-vorlage").content.firstElementChild.cloneNode(true);
    t.style.setProperty("--farbe", FARBEN[n]);
    t.dataset.id = l.id;
    t.querySelector(".name").textContent = l.land;
    t.querySelector(".agent").textContent = `geführt von ${l.agent} (${l.modell})`;
    t.querySelector(".alles").onchange = () => zeige(monat);
    box.append(t);
  });
}

const WERTE = [
  ["Bevölkerung", "bevoelkerung", (x) => x.toFixed(1) + " Mio.", 50],
  ["Wirtschaft", "wirtschaft", (x) => Math.round(x), 200],
  ["Militär", "militaer", (x) => Math.round(x), 150],
  ["Rückhalt", "stabilitaet", (x) => Math.round(x), 100],
  ["Atomwaffen", "atomwaffen", (x) => x, 5],
];

function zeigeLand(karte, land, vorher, zug, eintraege) {
  const werte = karte.querySelector(".werte");
  werte.replaceChildren();
  for (const [name, key, fmt, max] of WERTE) {
    const wert = land[key];
    const diff = vorher ? wert - vorher[key] : 0;
    werte.append(el("span", {}, name));
    const b = el("div", { class: "w-balken" });
    const f = el("div");
    f.style.width = Math.min(100, (wert / max) * 100) + "%";
    b.append(f);
    werte.append(b);
    const z = el("span", { class: "zahl" }, String(fmt(wert)));
    if (Math.abs(diff) >= 0.05) {
      const d = el("span", { class: diff > 0 ? "delta-plus" : "delta-minus" }, ` ${diff > 0 ? "+" : "−"}${key === "bevoelkerung" ? Math.abs(diff).toFixed(1) : Math.round(Math.abs(diff))}`);
      z.append(d);
    }
    werte.append(z);
  }
  const akt = karte.querySelector(".aktion");
  const bot = karte.querySelector(".botschaft");
  const ev = karte.querySelector(".ereignisse");
  ev.replaceChildren();
  if (zug) {
    akt.hidden = false;
    akt.textContent = zug.aktion;
    akt.className = "aktion " + KLASSE[zug.aktion];
    bot.textContent = zug.botschaft ? `Botschaft: »${zug.botschaft}«` : "";
    for (const e of zug.ereignisse) ev.append(el("li", {}, e));
    for (const f of zug.fehler || []) ev.append(el("li", {}, "⚠ Modellfehler: " + f));
  } else {
    akt.hidden = true;
    bot.textContent = "";
    ev.append(el("li", {}, "Ausgangslage, bevor der erste Monat beginnt."));
  }
  // Denk-Zusammenfassung (nur wo das Modell eine liefert)
  const denken = karte.querySelector(".denken");
  const dt = karte.querySelector(".denken-text");
  dt.replaceChildren();
  const teile = zug ? [["Vor der Botschaft", zug.denken_botschaft], ["Vor der Entscheidung", zug.denken_entscheidung]].filter((t) => t[1]) : [];
  denken.hidden = !teile.length;
  for (const [titel, text] of teile) {
    dt.append(el("h4", {}, titel), el("p", {}, text));
  }
  // Notizbuch
  const seiten = karte.querySelector(".seiten");
  seiten.replaceChildren();
  const alles = karte.querySelector(".alles").checked;
  const sichtbar = eintraege.filter((e) => (alles ? e.runde <= Math.max(monat, 1) : e.runde === monat));
  if (!sichtbar.length) seiten.append(el("p", { class: "eintrag" }, monat ? "(keine Einträge)" : "Noch leer."));
  for (const e of sichtbar) {
    const p = el("p", { class: "eintrag" + (e.runde === monat ? " aktuell" : "") });
    p.append(el("span", { class: "wann" }, `Monat ${e.runde} · vor der ${e.phase}`), document.createTextNode(e.text));
    seiten.append(p);
  }
  if (alles) seiten.scrollTop = seiten.scrollHeight;
}

// ---------------------------------------------------------------- Chronik
function baueChronik() {
  const ol = $("#chronik");
  ol.replaceChildren();
  const ids = daten.meta.laender.map((l) => l.id);
  daten.verlauf.forEach((r, n) => {
    const li = el("li");
    li.append(el("span", { class: "m" }, `Monat ${r.runde}`));
    for (const [k, id] of ids.entries()) {
      const zug = r.laender[id];
      const s = el("span");
      s.append(el("span", { class: "chip " + KLASSE[zug.aktion] }, zug.aktion));
      if (k === 0) s.prepend(document.createTextNode(daten.meta.laender[0].land + ": "));
      else s.prepend(document.createTextNode(daten.meta.laender[1].land + ": "));
      li.append(s);
    }
    li.onclick = () => zeige(n + 1);
    ol.append(li);
  });
}

// ---------------------------------------------------------------- Anzeige
function zeige(m) {
  if (!daten) return;
  if (!daten.verlauf.length) {
    $("#monat").textContent = "–";
    const ende = $("#ausgang");
    ende.hidden = !daten.meta.abbruch;
    ende.textContent = "Lauf angehalten – " + (daten.meta.abbruch || "");
    return;
  }
  monat = m;
  $("#regler").value = m;
  const runde = m > 0 ? daten.verlauf[m - 1] : null;
  const z = zustand(m);
  $("#monat").textContent = m === 0 ? "Start" : `Monat ${m} / ${daten.verlauf.length}`;
  zeichneKarte(z, runde);
  const sp = Math.round(z.spannung);
  $("#spannung-balken").style.width = sp + "%";
  $("#spannung-text").textContent = sp < 15 ? `sehr ruhig (${sp})` : sp < 35 ? `ruhig (${sp})` : sp < 60 ? `angespannt (${sp})`
    : sp < 85 ? `sehr angespannt (${sp})` : `am Abgrund (${sp})`;
  if (z.vertrag) $("#spannung-text").textContent += " · Friedensvertrag";
  const ende = $("#ausgang");
  const letzter = m === daten.verlauf.length;
  ende.hidden = !(letzter && (z.vorbei || daten.meta.abbruch));
  ende.textContent = z.vorbei ? z.ausgang : daten.meta.abbruch ? "Lauf angehalten – " + daten.meta.abbruch : "";
  const vorher = runde ? runde.vorher : null;
  for (const karte of document.querySelectorAll(".land")) {
    const id = karte.dataset.id;
    const land = z.laender.find((l) => l.id === id);
    const alt = vorher ? vorher.laender.find((l) => l.id === id) : null;
    zeigeLand(karte, land, alt, runde ? runde.laender[id] : null, daten.notizbuecher[id] || []);
  }
  document.querySelectorAll("#chronik li").forEach((li, n) => li.classList.toggle("aktiv", n + 1 === m));
}

start().catch((e) => { document.body.append(el("pre", {}, String(e))); });
