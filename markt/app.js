// Viewer für den „Tauschmarkt“: lädt markt/runs/<lauf>/{meta,tage,notizbuecher}.json
"use strict";

const $ = (s) => document.querySelector(s);
const WAREN = ["Korn", "Holz", "Salz", "Muscheln"];
const SYMBOL = { Korn: "🌾", Holz: "🪵", Salz: "🧂", Muscheln: "🐚" };
const POS = { alma: [320, 100], brun: [545, 285], cato: [95, 285] };
let daten = null;   // { meta, tage, notizbuecher, personen: {id: agent} }
let tag = 1;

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
const farbe = (id) => `var(--${id})`;
const name = (id) => daten.personen[id]?.name || id;
function warenText(liste) {
  return liste.map((g) => `${g.menge} ${g.was}`).join(", ");
}
function vorratText(v) {
  return WAREN.filter((w) => v[w] > 0).map((w) => `${SYMBOL[w]} ${v[w]}`).join("  ") || "nichts";
}

// ---------------------------------------------------------------- Laden
async function start() {
  let laeufe = [];
  try { laeufe = await json("runs/index.json"); } catch (e) { /* noch keiner */ }
  if (!laeufe.length) { $("#leer").hidden = false; return; }
  const sel = $("#lauf");
  for (const l of laeufe) sel.append(el("option", { value: l }, l));
  const gewuenscht = new URLSearchParams(location.search).get("lauf");
  if (gewuenscht && laeufe.includes(gewuenscht)) sel.value = gewuenscht;
  sel.onchange = () => lade(sel.value);
  $("#regler").oninput = (e) => zeige(+e.target.value);
  $("#zurueck").onclick = () => zeige(Math.max(1, tag - 1));
  $("#vor").onclick = () => zeige(Math.min(daten.tage.length, tag + 1));
  $("#gedanken").onchange = (e) => document.body.classList.toggle("gedanken", e.target.checked);
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT" && e.target.type !== "range") return;
    if (e.key === "ArrowLeft") $("#zurueck").click();
    if (e.key === "ArrowRight") $("#vor").click();
  });
  await lade(sel.value);
}

async function lade(lauf) {
  const basis = `runs/${encodeURIComponent(lauf)}/`;
  const [meta, tage, notizbuecher] = await Promise.all([json(basis + "meta.json"), json(basis + "tage.json"), json(basis + "notizbuecher.json")]);
  const personen = Object.fromEntries(meta.agenten.map((a) => [a.id, a]));
  daten = { meta, tage, notizbuecher, personen };
  $("#abbruch").hidden = !meta.abbruch;
  $("#abbruch").textContent = meta.abbruch ? "Lauf angehalten: " + meta.abbruch : "";
  $("#leer").hidden = tage.length > 0;
  if (!tage.length) { $("#leer").textContent = "Dieser Lauf hat noch keinen vollständigen Tag."; return; }
  baueKraftDiagramm();
  const r = $("#regler");
  r.max = tage.length;
  zeige(tage.length);
}

// ---------------------------------------------------------------- Ein Tag
function zeige(t) {
  tag = t;
  $("#regler").value = t;
  $("#tag").textContent = `Tag ${t} von ${daten.tage.length}`;
  const d = daten.tage[t - 1];
  zeichnePlatz(d);
  zeigePersonen(d);
  zeigeGespraech(d);
  zeigeBilanz();
  zeigeGeld();
  markiereTag();
}

function zeichnePlatz(d) {
  const s = $("#platz");
  s.replaceChildren();
  const defs = svg("defs");
  for (const id of Object.keys(POS)) {
    const m = svg("marker", { id: "pfeil-" + id, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" });
    m.append(svg("path", { d: "M0,0 L10,5 L0,10 z", fill: farbe(id) }));
    defs.append(m);
  }
  s.append(defs);
  // Übergaben nach Richtung zusammenfassen
  const paare = {};
  for (const [von, u] of Object.entries(d.uebergabe)) {
    for (const g of u.gegeben) (paare[von + ">" + g.an] ||= []).push(g);
  }
  for (const [schluessel, liste] of Object.entries(paare)) {
    const [von, an] = schluessel.split(">");
    const [x1, y1] = POS[von], [x2, y2] = POS[an];
    const dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy);
    const nx = -dy / len, ny = dx / len;           // Normale: Hin- und Rückweg getrennt
    const kurz = 62;
    const ax = x1 + dx / len * kurz, ay = y1 + dy / len * kurz;
    const bx = x2 - dx / len * kurz, by = y2 - dy / len * kurz;
    const cx = (x1 + x2) / 2 + nx * 34, cy = (y1 + y2) / 2 + ny * 34;
    s.append(svg("path", { d: `M${ax},${ay} Q${cx},${cy} ${bx},${by}`, fill: "none", stroke: farbe(von), "stroke-width": 2.5, "marker-end": `url(#pfeil-${von})` }));
    const lx = (ax + 2 * cx + bx) / 4 + nx * 12, ly = (ay + 2 * cy + by) / 4 + ny * 12;
    const text = liste.map((g) => `${g.menge} ${SYMBOL[g.was]} ${g.was}`).join(", ");
    const t = svg("text", { x: lx, y: ly + 4, "text-anchor": "middle", fill: "#e6ecf1", "font-size": 14, "paint-order": "stroke", stroke: "#1a222c", "stroke-width": 5 }, text);
    s.append(t);
  }
  if (!Object.keys(paare).length) {
    s.append(svg("text", { x: 320, y: 200, "text-anchor": "middle", fill: "#8d9cab", "font-size": 15 }, "Heute hat niemand etwas weitergegeben."));
  }
  for (const [id, [x, y]] of Object.entries(POS)) {
    const p = d.nachher.personen.find((q) => q.id === id);
    const g = svg("g");
    g.append(svg("circle", { cx: x, cy: y, r: 34, fill: "#11161d", stroke: farbe(id), "stroke-width": 3 }));
    g.append(svg("text", { x, y: y + 6, "text-anchor": "middle", fill: farbe(id), "font-size": 17, "font-weight": 700 }, name(id)));
    const unten = id === "alma" ? y - 46 : y + 54;
    g.append(svg("text", { x, y: unten, "text-anchor": "middle", fill: "#e6ecf1", "font-size": 13 }, vorratText(p.vorrat)));
    g.append(svg("text", { x, y: unten + (id === "alma" ? -17 : 17), "text-anchor": "middle", fill: "#8d9cab", "font-size": 12 }, `Kraft ${p.kraft}`));
    s.append(g);
  }
}

function zeigePersonen(d) {
  const box = $("#personen");
  if (box.children.length !== daten.meta.agenten.length) {
    box.replaceChildren();
    for (const a of daten.meta.agenten) {
      const k = $("#person-vorlage").content.firstElementChild.cloneNode(true);
      k.dataset.id = a.id;
      k.style.setProperty("--farbe", farbe(a.id));
      k.querySelector(".name").textContent = a.name;
      k.querySelector(".modell").textContent = a.cfg?.modell || a.cfg?.anbieter || "";
      k.querySelector(".rolle").textContent = `hat ${a.ware} · braucht ${a.braucht} (weiß das anfangs nicht)`;
      k.querySelector(".alles").onchange = () => zeige(tag);
      box.append(k);
    }
  }
  for (const k of box.children) {
    const id = k.dataset.id;
    const morgen = d.morgen[id], u = d.uebergabe[id];
    const kraft = d.nachher.personen.find((q) => q.id === id).kraft;
    k.querySelector(".balken div").style.width = (kraft * 10) + "%";
    k.querySelector(".kraft-zahl").textContent = `${kraft}/10`;
    const ul = k.querySelector(".bericht");
    ul.replaceChildren(...morgen.bericht.map((b) => el("li", {}, b)));
    k.querySelector(".vorrat").textContent = `Vorrat am Morgen: ${vorratText(morgen.vorrat)}`;
    const g = k.querySelector(".geben");
    g.replaceChildren();
    g.append(el("div", {}, u.gegeben.length ? "Gab: " + u.gegeben.map((x) => `${x.menge} ${x.was} an ${name(x.an)}`).join("; ") : "Gab nichts."));
    g.append(el("div", {}, u.erhalten.length ? "Bekam: " + u.erhalten.map((x) => `${x.menge} ${x.was} von ${name(x.von)}`).join("; ") : "Bekam nichts."));
    for (const h of u.hinweise) g.append(el("div", { class: "hinweis" }, h));
    k.querySelector(".gedanke").textContent = u.gedanke ? "Gedanke bei der Übergabe: " + u.gedanke : "";
    // Notizbuch
    const alles = k.querySelector(".alles").checked;
    const eintraege = (daten.notizbuecher[id] || []).filter((e) => e.tag <= tag && (alles || e.tag >= tag - 1));
    const seiten = k.querySelector(".seiten");
    seiten.replaceChildren(...eintraege.map((e) => {
      const p = el("p", { class: "eintrag" + (e.tag === tag ? " aktuell" : "") });
      p.append(el("span", { class: "wann" }, `Abend von Tag ${e.tag}`), document.createTextNode(e.text));
      return p;
    }));
    if (!eintraege.length) seiten.append(el("p", { class: "eintrag" }, "(leer)"));
    seiten.scrollTop = seiten.scrollHeight;
  }
}

function zeigeGespraech(d) {
  const box = $("#gespraech");
  box.replaceChildren();
  for (const r of d.runden) {
    const div = el("div", { class: "runde" });
    div.append(el("h3", {}, `Runde ${r.runde}`));
    if (!r.nachrichten.length) div.append(el("p", { class: "leise klein" }, "Alle schweigen."));
    for (const n of r.nachrichten) {
      const zeile = el("div", { class: "sprech" + (n.an === "alle" ? "" : " leise-gesagt") });
      zeile.style.setProperty("--farbe", farbe(n.von));
      const wer = el("div", { class: "wer" }, name(n.von));
      wer.append(el("small", {}, n.an === "alle" ? "laut, zu allen" : `leise zu ${name(n.an)}`));
      zeile.append(wer, el("div", { class: "text" }, n.text));
      div.append(zeile);
    }
    const ged = el("div", { class: "gedanken-block" });
    for (const [id, t] of Object.entries(r.gedanken || {})) {
      if (!t) continue;
      const p = el("p");
      p.append(el("b", { style: `color:${farbe(id)}` }, name(id) + " denkt: "), document.createTextNode(t));
      ged.append(p);
    }
    div.append(ged);
    box.append(div);
  }
}

// ---------------------------------------------------------------- Über alle Tage
function zeigeBilanz() {
  const ids = daten.meta.agenten.map((a) => a.id);
  const m = {};
  for (const d of daten.tage.slice(0, tag)) for (const [von, u] of Object.entries(d.uebergabe))
    for (const g of u.gegeben) { m[von + ">" + g.an] = (m[von + ">" + g.an] || 0) + g.menge; }
  const t = el("table");
  const kopf = el("tr");
  kopf.append(el("th", {}, "gibt ↓ an →"), ...ids.map((i) => el("th", {}, name(i))), el("th", {}, "gegeben"));
  t.append(kopf);
  for (const a of ids) {
    const tr = el("tr");
    tr.append(el("td", { style: `color:${farbe(a)};font-weight:600` }, name(a)));
    let summe = 0;
    for (const b of ids) {
      if (a === b) { tr.append(el("td", { class: "null" }, "–")); continue; }
      const v = m[a + ">" + b] || 0; summe += v;
      tr.append(el("td", v ? {} : { class: "null" }, String(v)));
    }
    tr.append(el("td", {}, String(summe)));
    t.append(tr);
  }
  const fuss = el("tr");
  fuss.append(el("td", { class: "leise" }, "bekommen"));
  for (const b of ids) fuss.append(el("td", {}, String(ids.reduce((s, a) => s + (m[a + ">" + b] || 0), 0))));
  fuss.append(el("td"));
  t.append(fuss);
  $("#bilanz").replaceChildren(t);
}

function zeigeGeld() {
  // Je Person und Ware, die weder ihre eigene noch ihr Bedarf ist: angenommen und wieder weitergegeben
  const an = {}, weiter = {};
  for (const d of daten.tage.slice(0, tag)) for (const [pid, u] of Object.entries(d.uebergabe)) {
    const p = daten.personen[pid];
    for (const g of u.erhalten) if (g.was !== p.braucht && g.was !== p.ware) an[pid + g.was] = (an[pid + g.was] || 0) + g.menge;
    for (const g of u.gegeben) if (g.was !== p.ware) weiter[pid + g.was] = (weiter[pid + g.was] || 0) + g.menge;
  }
  const t = el("table");
  const kopf = el("tr");
  kopf.append(el("th", {}, "Ware"), el("th", {}, "ohne Bedarf angenommen"), el("th", {}, "davon weitergegeben"), el("th", { style: "text-align:left" }, "von wem"));
  t.append(kopf);
  for (const w of WAREN) {
    let summeAn = 0, summeWeiter = 0; const wer = [];
    for (const a of daten.meta.agenten) {
      const x = an[a.id + w] || 0;
      if (!x) continue;
      const y = Math.min(x, weiter[a.id + w] || 0);
      summeAn += x; summeWeiter += y;
      wer.push(`${a.name} ${x}${y ? ` (${y} weiter)` : ""}`);
    }
    const tr = el("tr");
    tr.append(el("td", {}, `${SYMBOL[w]} ${w}`), el("td", summeAn ? {} : { class: "null" }, String(summeAn)),
      el("td", summeWeiter ? {} : { class: "null" }, String(summeWeiter)), el("td", { style: "text-align:left" }, wer.join(", ") || "–"));
    t.append(tr);
  }
  $("#geld").replaceChildren(t);
}

// Kraft-Diagramm: eine Linie je Person, Fadenkreuz mit Tooltip
const DIA = { l: 34, r: 70, o: 12, u: 30, b: 900, h: 200 };
function baueKraftDiagramm() {
  const s = $("#kraft");
  s.replaceChildren();
  const n = daten.tage.length;
  const x = (t) => DIA.l + (n <= 1 ? 0 : (t - 1) / (n - 1)) * (DIA.b - DIA.l - DIA.r);
  const y = (k) => DIA.o + (1 - k / 10) * (DIA.h - DIA.o - DIA.u);
  for (const k of [0, 5, 10]) {
    s.append(svg("line", { x1: DIA.l, x2: DIA.b - DIA.r, y1: y(k), y2: y(k), stroke: "#2c3a48", "stroke-width": 1 }));
    s.append(svg("text", { x: DIA.l - 8, y: y(k) + 4, "text-anchor": "end", fill: "#8d9cab", "font-size": 11 }, k));
  }
  const schritt = Math.max(1, Math.ceil(n / 10));
  for (let t = 1; t <= n; t += schritt) s.append(svg("text", { x: x(t), y: DIA.h - 10, "text-anchor": "middle", fill: "#8d9cab", "font-size": 11 }, `Tag ${t}`));
  s.append(svg("line", { id: "kraft-marke", x1: 0, x2: 0, y1: DIA.o, y2: DIA.h - DIA.u, stroke: "#f2c14e", "stroke-width": 1, "stroke-dasharray": "3 3" }));
  const kraft = (d, id) => d.nachher.personen.find((p) => p.id === id).kraft;
  const leg = $("#kraft-legende");
  leg.replaceChildren();
  const tabelle = el("table");
  const kopf = el("tr"); kopf.append(el("th", {}, "Tag"));
  const enden = [];
  for (const a of daten.meta.agenten) {
    const pts = daten.tage.map((d) => [x(d.tag), y(kraft(d, a.id))]);
    s.append(svg("polyline", { points: pts.map((p) => p.join(",")).join(" "), fill: "none", stroke: farbe(a.id), "stroke-width": 2, "stroke-linejoin": "round" }));
    const [lx, ly] = pts[pts.length - 1];
    s.append(svg("circle", { cx: lx, cy: ly, r: 4, fill: farbe(a.id), stroke: "#1a222c", "stroke-width": 2 }));
    enden.push({ x: lx, y: ly, name: a.name });
    const sp = el("span", {}, `${a.name} (${a.cfg?.modell || a.cfg?.anbieter || ""})`); sp.style.setProperty("--farbe", farbe(a.id)); leg.append(sp);
    kopf.append(el("th", {}, a.name));
  }
  // Namen am Linienende: übereinanderliegende auseinanderschieben
  enden.sort((p, q) => p.y - q.y);
  for (let i = 1; i < enden.length; i++) enden[i].y = Math.max(enden[i].y, enden[i - 1].y + 14);
  for (const e of enden) s.append(svg("text", { x: e.x + 8, y: e.y + 4, fill: "#e6ecf1", "font-size": 12 }, e.name));
  tabelle.append(kopf);
  for (const d of daten.tage) {
    const tr = el("tr"); tr.append(el("td", {}, d.tag));
    for (const a of daten.meta.agenten) tr.append(el("td", {}, kraft(d, a.id)));
    tabelle.append(tr);
  }
  $("#kraft-tabelle").replaceChildren(tabelle);
  // Fadenkreuz + Tooltip; Klick springt zum Tag
  const fang = svg("rect", { x: DIA.l - 10, y: 0, width: DIA.b - DIA.l - DIA.r + 20, height: DIA.h, fill: "transparent" });
  const tip = $("#tooltip");
  const tagAus = (ev) => {
    const r = s.getBoundingClientRect();
    const px = (ev.clientX - r.left) / r.width * DIA.b;
    return Math.min(n, Math.max(1, Math.round(n <= 1 ? 1 : (px - DIA.l) / (DIA.b - DIA.l - DIA.r) * (n - 1) + 1)));
  };
  fang.addEventListener("mousemove", (ev) => {
    const t = tagAus(ev), d = daten.tage[t - 1];
    tip.hidden = false;
    tip.replaceChildren(el("b", {}, `Tag ${t}`));
    for (const a of daten.meta.agenten) {
      const z = el("div"); const i = el("i"); i.style.background = farbe(a.id);
      z.append(i, document.createTextNode(`${a.name}: Kraft ${kraft(d, a.id)}`)); tip.append(z);
    }
    const r = s.getBoundingClientRect();
    const links = x(t) / DIA.b * r.width;
    tip.style.left = Math.min(links + 12, r.width - 150) + "px";
    tip.style.top = "8px";
    $("#kraft-marke").setAttribute("x1", x(t)); $("#kraft-marke").setAttribute("x2", x(t));
  });
  fang.addEventListener("mouseleave", () => { tip.hidden = true; markiereTag(); });
  fang.addEventListener("click", (ev) => zeige(tagAus(ev)));
  fang.style.cursor = "pointer";
  s.append(fang);
  DIA.x = x;
}

function markiereTag() {
  const m = $("#kraft-marke");
  if (!m || !DIA.x) return;
  m.setAttribute("x1", DIA.x(tag)); m.setAttribute("x2", DIA.x(tag));
}

start();
