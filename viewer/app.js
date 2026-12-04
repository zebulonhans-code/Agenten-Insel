// Agenten-Insel Viewer – liest runs/<lauf>/meta.json und die JSONL-Protokolle
// der Inseln und zeigt alle vier Inseln synchron als isometrische Karte.

const FARBEN = ["#e76f51", "#2a9d8f", "#e9c46a", "#8e7dff", "#f28cb1", "#5fa8d3"];
const ENTDECKUNGEN = {
  springen: "Springen",
  stufe_hochgesprungen: "Stufe hochgesprungen",
  zu_hoch_versucht: "Zu hohe Kante erlebt",
  aufheben: "Etwas aufgehoben",
  werfen: "Geworfen",
  zerbrochen: "Stein zerbrochen",
  zerbroeselt: "Stein zerbröselt",
  ablegen: "Etwas abgesetzt",
  stapeln: "Steine gestapelt",
  gipfel: "Gipfel erreicht",
  glocke_gelaeutet: "Glocke geläutet",
  palme_geschuettelt: "Palme geschüttelt",
  kokosnuss_geknackt: "Kokosnuss geknackt",
  kokosnuss_gegessen: "Kokosnuss gegessen",
};

const $ = (s, el = document) => el.querySelector(s);
const zustand = {
  lauf: null, meta: null, inseln: [], position: 0, maxPosition: 0,
  spielt: false, timer: null, liveTimer: null,
};

// ---------------------------------------------------------------- Laden

async function ladeJSON(url) {
  const r = await fetch(url + "?t=" + Date.now());
  if (!r.ok) throw new Error(url + ": " + r.status);
  return r.json();
}

async function ladeText(url) {
  const r = await fetch(url + "?t=" + Date.now());
  return r.ok ? r.text() : "";
}

async function start() {
  // Die Läufe stehen als Ordner unter runs/ – der eingebaute Python-Server liefert dafür eine Verzeichnisliste.
  let laeufe = [];
  try { laeufe = await ladeJSON("../runs/index.json"); } catch (e) { /* kein Index */ }
  if (!laeufe.length) try {
    const html = await ladeText("../runs/");
    laeufe = [...html.matchAll(/href="([^"?/][^"]*)\/"/g)].map((m) => decodeURIComponent(m[1])).sort();
  } catch (e) { /* noch keine Läufe */ }
  const sel = $("#lauf");
  sel.innerHTML = "";
  if (!laeufe.length) {
    sel.innerHTML = "<option>keine Läufe gefunden</option>";
    $("#inseln").innerHTML = "<p style='padding:20px'>Noch keine Läufe in <code>runs/</code>. Starte einen mit <code>python -m agenten_insel start</code>.</p>";
    return;
  }
  for (const l of laeufe.slice().reverse()) sel.add(new Option(l, l));
  const gewuenscht = new URLSearchParams(location.search).get("lauf");
  if (gewuenscht && laeufe.includes(gewuenscht)) sel.value = gewuenscht;
  sel.onchange = () => oeffneLauf(sel.value);
  await oeffneLauf(sel.value);
}

async function oeffneLauf(name) {
  stoppe();
  zustand.lauf = name;
  zustand.meta = await ladeJSON(`../runs/${name}/meta.json`);
  history.replaceState(null, "", "?lauf=" + encodeURIComponent(name));
  const main = $("#inseln");
  main.innerHTML = "";
  $("#hinweis-demo").hidden = name !== "demo";
  zustand.inseln = zustand.meta.inseln.map((info, i) => {
    const el = $("#insel-vorlage").content.firstElementChild.cloneNode(true);
    main.appendChild(el);
    const farbe = FARBEN[i % FARBEN.length];
    $(".farbe", el).style.background = farbe;
    $(".name", el).textContent = info.name;
    $(".modell", el).textContent =
      info.anbieter === "zufall" ? "keine KI – würfelt einfach Handlungen" :
      info.anbieter === "skript" ? "keine KI – spielt einen festen Lösungsweg ab" :
      `${info.anbieter || ""} · ${info.modell || ""}`;
    const insel = { info, el, farbe, eintraege: [], ordnungen: [], canvas: $("canvas", el) };
    $(".btn-notizbuch", el).onclick = () => zeigeNotizbuch(insel);
    $(".btn-verlauf", el).onclick = () => zeigeVerlauf(insel);
    return insel;
  });
  await ladeProtokolle();
  setzePosition(zustand.maxPosition > 0 ? 0 : 0);
  if (!zustand.liveTimer) {
    zustand.liveTimer = setInterval(async () => {
      if (!$("#live").checked) return;
      await ladeProtokolle();
      setzePosition(zustand.maxPosition);
    }, 3000);
  }
}

function ordnung(tag, schritt) {
  const n = zustand.meta.momente_pro_tag + 2; // 0 = Morgen, 1..N Momente, N+1 = Abend
  return (tag - 1) * n + schritt;
}

async function ladeProtokolle() {
  let max = 0;
  await Promise.all(zustand.inseln.map(async (insel) => {
    const text = await ladeText(`../runs/${zustand.lauf}/${insel.info.id}.jsonl`);
    insel.eintraege = text.split("\n").filter(Boolean).map((z) => JSON.parse(z))
      .filter((e) => e.zustand);
    insel.ordnungen = insel.eintraege.map((e) => ordnung(e.tag, e.schritt));
    if (insel.ordnungen.length) max = Math.max(max, insel.ordnungen[insel.ordnungen.length - 1]);
    try {
      insel.notizbuch = await ladeJSON(`../runs/${zustand.lauf}/${insel.info.id}_notizbuch.json`);
    } catch (e) { insel.notizbuch = []; }
  }));
  zustand.maxPosition = max;
  $("#regler").max = max;
  zeichneUebersicht();
}

// ---------------------------------------------------------------- Zeit

function eintragBei(insel, pos) {
  // letzter Eintrag mit ordnung <= pos (binäre Suche)
  let lo = 0, hi = insel.ordnungen.length - 1, best = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (insel.ordnungen[mid] <= pos) { best = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return best >= 0 ? insel.eintraege[best] : null;
}

function setzePosition(pos) {
  zustand.position = Math.max(0, Math.min(pos, zustand.maxPosition));
  $("#regler").value = zustand.position;
  const n = zustand.meta.momente_pro_tag + 2;
  const tag = Math.floor(zustand.position / n) + 1;
  const s = zustand.position % n;
  const text = s === 0 ? "Morgen" : s === n - 1 ? "Abend (Notizbuch)" : `Moment ${s}/${n - 2}`;
  $("#zeit").textContent = `Tag ${tag} · ${text}`;
  for (const insel of zustand.inseln) zeigeInsel(insel, eintragBei(insel, zustand.position));
}

function spiele() {
  zustand.spielt = true;
  $("#abspielen").textContent = "⏸";
  const tick = () => {
    if (!zustand.spielt) return;
    if (zustand.position >= zustand.maxPosition) { stoppe(); return; }
    setzePosition(zustand.position + 1);
    zustand.timer = setTimeout(tick, +$("#tempo").value);
  };
  tick();
}

function stoppe() {
  zustand.spielt = false;
  clearTimeout(zustand.timer);
  $("#abspielen").textContent = "▶";
}

$("#abspielen").onclick = () => (zustand.spielt ? stoppe() : spiele());
$("#vor").onclick = () => { stoppe(); setzePosition(zustand.position + 1); };
$("#zurueck").onclick = () => { stoppe(); setzePosition(zustand.position - 1); };
$("#regler").oninput = (e) => { stoppe(); setzePosition(+e.target.value); };
document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" && e.target.type !== "range") return;
  if (e.key === " ") { e.preventDefault(); zustand.spielt ? stoppe() : spiele(); }
  if (e.key === "ArrowRight") { stoppe(); setzePosition(zustand.position + 1); }
  if (e.key === "ArrowLeft") { stoppe(); setzePosition(zustand.position - 1); }
});

// ---------------------------------------------------------------- Insel anzeigen

function zeigeInsel(insel, e) {
  const el = insel.el;
  const set = (sel, text) => { $(sel, el).textContent = text || "–"; };
  if (!e) {
    set(".gedanke"); set(".aktion"); set(".ergebnis"); set(".notiz");
    zeichneKarte(insel, null);
    return;
  }
  const z = e.zustand;
  if (e.typ === "tagesbeginn") {
    set(".gedanke", "(wacht auf und liest das Notizbuch)");
    set(".aktion", ""); set(".ergebnis", ""); set(".notiz", "");
  } else if (e.typ === "tagesende") {
    set(".gedanke", "(schläft ein)");
    set(".aktion", ""); set(".ergebnis", "");
    set(".notiz", e.notiz || "");
  } else {
    set(".gedanke", e.gedanke);
    set(".aktion", e.aktion + (e.verb ? `  →  ${e.verb}` : "  →  ?"));
    set(".ergebnis", e.ergebnis + (e.glocke_gehoert ? "  🔔 (hört eine ferne Glocke)" : ""));
    set(".notiz", e.notiz || "");
  }
  $(".werte", el).innerHTML =
    `Position <b>(${z.agent.x}, ${z.agent.y})</b> · Höhe <b>${z.agent.z}</b><br>` +
    `max. Höhe <b>${z.max_hoehe}</b> · in der Hand: <b>${handText(z.agent.hand)}</b>`;
  const neu = new Set(e.entdeckungen || []);
  $(".chips", el).innerHTML = Object.entries(ENTDECKUNGEN).map(([k, v]) =>
    `<span class="chip ${neu.has(k) ? "neu" : z.entdeckt.includes(k) ? "an" : ""}">${v}</span>`).join("");
  zeichneKarte(insel, z);
}

function handText(h) {
  if (!h) return "nichts";
  return h.art === "stein" ? `Stein #${h.id} (${h.groesse})` : `Kokosnuss #${h.id}`;
}

// ---------------------------------------------------------------- Zeichnen

const TW = 28, TH = 14, HU = 10;
const BODEN_FARBE = { sand: "#e6d29b", gras: "#79b856", fels: "#9b968c" };

function dunkler(hex, f) {
  const n = parseInt(hex.slice(1), 16);
  const r = Math.round(((n >> 16) & 255) * f), g = Math.round(((n >> 8) & 255) * f), b = Math.round((n & 255) * f);
  return `rgb(${r},${g},${b})`;
}

function felsFarbe(h) {
  const t = Math.min(1, h / 7);
  const a = [150, 144, 133], b = [214, 210, 201];
  const c = a.map((v, i) => Math.round(v + (b[i] - v) * t));
  return "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
}

function zeichneKarte(insel, z) {
  const cv = insel.canvas, ctx = cv.getContext("2d");
  const g = zustand.meta.gelaende;
  const N = g.groesse;
  const ox = cv.width / 2, oy = 86;
  const P = (x, y, h) => [ox + (x - y) * TW / 2, oy + (x + y) * TH / 2 - h * HU];

  ctx.clearRect(0, 0, cv.width, cv.height);
  const himmel = ctx.createLinearGradient(0, 0, 0, cv.height);
  himmel.addColorStop(0, "#16405f"); himmel.addColorStop(1, "#0e2a40");
  ctx.fillStyle = himmel; ctx.fillRect(0, 0, cv.width, cv.height);

  const gegenstaende = new Map();
  const palmen = new Map();
  if (z) {
    for (const [x, y, st] of z.gegenstaende) gegenstaende.set(x + "," + y, st);
    for (const [x, y, t] of z.palmen) palmen.set(x + "," + y, t);
  }

  const raute = (x, y, h, s = 1) => {
    const [cx, cy] = P(x, y, h);
    const my = cy + TH / 2;
    return [[cx, my - TH / 2 * s], [cx + TW / 2 * s, my], [cx, my + TH / 2 * s], [cx - TW / 2 * s, my]];
  };
  const poly = (pts, fill, stroke) => {
    ctx.beginPath(); ctx.moveTo(...pts[0]); for (const p of pts.slice(1)) ctx.lineTo(...p); ctx.closePath();
    ctx.fillStyle = fill; ctx.fill();
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 0.6; ctx.stroke(); }
  };
  const quader = (x, y, unten, hoehe, s, farbe) => {
    const a = raute(x, y, unten, s), b = raute(x, y, unten + hoehe, s);
    poly([b[3], b[2], a[2], a[3]], dunkler(farbe, 0.7), "rgba(0,0,0,.25)");
    poly([b[2], b[1], a[1], a[2]], dunkler(farbe, 0.85), "rgba(0,0,0,.25)");
    poly(b, farbe, "rgba(0,0,0,.25)");
  };

  for (let summe = 0; summe <= 2 * (N - 1); summe++) {
    for (let x = Math.max(0, summe - N + 1); x <= Math.min(N - 1, summe); x++) {
      const y = summe - x;
      const h = g.hoehe[y][x];
      const typ = g.typ[y][x];
      if (h < 0) {
        poly(raute(x, y, -0.5), (x + y) % 2 ? "#2f6fae" : "#3274b5");
        continue;
      }
      const farbe = typ === "fels" ? felsFarbe(h) : BODEN_FARBE[typ];
      quader(x, y, -0.5, h + 0.5, 1, farbe);

      let oben = h;
      const st = gegenstaende.get(x + "," + y) || [];
      for (const ding of st) {
        if (ding.art === "stein") {
          const s = { "groß": 0.86, mittel: 0.66, klein: 0.36 }[ding.groesse];
          const hh = ding.groesse === "klein" ? 0.35 : 1;
          quader(x, y, oben, hh, s, ding.groesse === "groß" ? "#7d838a" : ding.groesse === "mittel" ? "#9aa1a8" : "#b4b9be");
          if (ding.groesse !== "klein") oben += 1;
        } else {
          const [cx, cy] = P(x, y, oben);
          ctx.beginPath(); ctx.arc(cx, cy + TH / 2 - 3, 4, 0, 7);
          ctx.fillStyle = ding.offen ? "#f4efe0" : "#7a4b25"; ctx.fill();
        }
      }
      if (palmen.has(x + "," + y)) zeichnePalme(ctx, P(x, y, h), palmen.get(x + "," + y));
      if (x === g.glocke[0] && y === g.glocke[1]) zeichneGlocke(ctx, P(x, y, oben));
      if (z && z.agent.x === x && z.agent.y === y) zeichneAgent(ctx, P(x, y, oben), insel.farbe, z.agent);
    }
  }
  if (!z) {
    ctx.fillStyle = "rgba(255,255,255,.7)"; ctx.font = "14px system-ui";
    ctx.fillText("noch keine Daten", 12, 22);
  }
}

function zeichnePalme(ctx, [cx, cy], traegt) {
  const by = cy + TH / 2;
  ctx.strokeStyle = "#8a6a3f"; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(cx, by); ctx.quadraticCurveTo(cx + 4, by - 16, cx + 2, by - 30); ctx.stroke();
  ctx.strokeStyle = "#2f8f46"; ctx.lineWidth = 3;
  for (const [dx, dy] of [[-14, 4], [14, 4], [-10, -6], [10, -6], [0, -10]]) {
    ctx.beginPath(); ctx.moveTo(cx + 2, by - 30); ctx.quadraticCurveTo(cx + 2 + dx / 2, by - 38, cx + 2 + dx, by - 30 + dy); ctx.stroke();
  }
  if (traegt) {
    ctx.fillStyle = "#6b3f1d";
    for (const dx of [-2, 3]) { ctx.beginPath(); ctx.arc(cx + 2 + dx, by - 27, 2.4, 0, 7); ctx.fill(); }
  }
}

function zeichneGlocke(ctx, [cx, cy]) {
  const by = cy + TH / 2 - 2;
  ctx.strokeStyle = "#a07c4f"; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(cx - 8, by); ctx.lineTo(cx - 8, by - 18); ctx.lineTo(cx + 8, by - 18); ctx.lineTo(cx + 8, by); ctx.stroke();
  ctx.fillStyle = "#d8a93a";
  ctx.beginPath(); ctx.moveTo(cx - 5, by - 6); ctx.quadraticCurveTo(cx - 5, by - 17, cx, by - 17);
  ctx.quadraticCurveTo(cx + 5, by - 17, cx + 5, by - 6); ctx.closePath(); ctx.fill();
}

function zeichneAgent(ctx, [cx, cy], farbe, a) {
  const by = cy + TH / 2;
  ctx.fillStyle = "rgba(0,0,0,.35)";
  ctx.beginPath(); ctx.ellipse(cx, by, 7, 3.5, 0, 0, 7); ctx.fill();
  ctx.fillStyle = farbe; ctx.strokeStyle = "#111"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.roundRect(cx - 5, by - 20, 10, 17, 4); ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#f3d9b8";
  ctx.beginPath(); ctx.arc(cx, by - 25, 5, 0, 7); ctx.fill(); ctx.stroke();
  // Blickrichtung
  const d = { Norden: [-1, -0.5], Osten: [1, -0.5], "Süden": [1, 0.5], Westen: [-1, 0.5] }[a.blick] || [0, 0];
  ctx.fillStyle = "#111"; ctx.beginPath(); ctx.arc(cx + d[0] * 2.5, by - 25.5 + d[1] * 1.5, 1.2, 0, 7); ctx.fill();
  if (a.hand) {
    const s = a.hand.art === "stein" ? { "groß": 9, mittel: 7, klein: 4 }[a.hand.groesse] : 4;
    ctx.fillStyle = a.hand.art === "stein" ? "#8c9299" : "#7a4b25";
    ctx.strokeStyle = "#222";
    ctx.beginPath(); ctx.rect(cx - s, by - 32 - 2 * s, 2 * s, 2 * s * 0.8); ctx.fill(); ctx.stroke();
  }
  if (a.benommen) {
    ctx.fillStyle = "#ffe066"; ctx.font = "11px system-ui"; ctx.fillText("✦ ✦", cx - 9, by - 34);
  }
}

// ---------------------------------------------------------------- Übersicht & Dialoge

function zeichneUebersicht() {
  const zeilen = Object.entries(ENTDECKUNGEN).map(([k, label]) => {
    const zellen = zustand.inseln.map((insel) => {
      const e = insel.eintraege.find((e) => (e.entdeckungen || []).includes(k));
      return e ? `<td>Tag ${e.tag} · ${e.schritt}</td>` : `<td class="leer">–</td>`;
    }).join("");
    return `<tr><td>${label}</td>${zellen}</tr>`;
  }).join("");
  const kopf = zustand.inseln.map((i) => `<th><span class="farbe" style="display:inline-block;background:${i.farbe}"></span> ${esc(i.info.name)}</th>`).join("");
  const hoehen = zustand.inseln.map((i) => {
    const l = i.eintraege[i.eintraege.length - 1];
    return `<td><b>${l ? l.zustand.max_hoehe : "–"}</b></td>`;
  }).join("");
  $("#entdeckungen").innerHTML = `<tr><th></th>${kopf}</tr><tr><td>Größte erreichte Höhe</td>${hoehen}</tr>${zeilen}`;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function aktuellerTag() {
  return Math.floor(zustand.position / (zustand.meta.momente_pro_tag + 2)) + 1;
}

function zeigeNotizbuch(insel) {
  const tag = aktuellerTag();
  const eintraege = (insel.notizbuch || []).filter((e) => e.tag <= tag);
  $("#dialog-titel").textContent = `📓 Notizbuch – ${insel.info.name} (bis Tag ${tag})`;
  let html = "", letzter = null;
  for (const e of eintraege) {
    if (e.tag !== letzter) { html += `<div class="tag-titel">Tag ${e.tag}</div>`; letzter = e.tag; }
    html += `<div>${esc(e.text)}</div>`;
  }
  $("#dialog-inhalt").innerHTML = html || "<i>leer</i>";
  $("#dialog").showModal();
}

function zeigeVerlauf(insel) {
  const tag = aktuellerTag();
  const liste = insel.eintraege.filter((e) => e.tag === tag && e.typ === "schritt" && ordnung(e.tag, e.schritt) <= zustand.position);
  $("#dialog-titel").textContent = `📜 Tag ${tag} – ${insel.info.name}`;
  $("#dialog-inhalt").innerHTML = liste.map((e) => `<div class="verlauf-eintrag">
      <div class="nr">Moment ${e.schritt}${e.entdeckungen?.length ? " · ✨ " + e.entdeckungen.map((k) => ENTDECKUNGEN[k] || k).join(", ") : ""}</div>
      <div><i>${esc(e.gedanke)}</i></div>
      <div>▶ <b>${esc(e.aktion)}</b></div>
      <div>${esc(e.ergebnis)}</div>
      ${e.notiz ? `<div style="color:#b9e3b0">✎ ${esc(e.notiz)}</div>` : ""}
    </div>`).join("") || "<i>noch nichts</i>";
  $("#dialog").showModal();
}

start();
