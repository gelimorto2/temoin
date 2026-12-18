"use strict";
/* Témoin: mobile web app (test build). No framework, hash router. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const CLOUD_UP = (c = "") => `<svg class="ic cloudup ${c}" viewBox="0 0 24 24" aria-hidden="true"><path class="cl" d="M7 18.5a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 9a4.75 4.75 0 0 1-.5 9.5"/><g class="ar"><path d="M12 17v-6.5M9 13l3-3 3 3"/></g></svg>`;
const ic = (n, c = "") => `<svg class="ic ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const app = $("#app"), view = $("#view"), top_ = $("#top");

/* ---------- labels ---------- */
const INVOLVED = {police_nationale: "Police nationale", gendarmerie: "Gendarmerie", police_municipale: "Police municipale", crs_bac: "CRS / BAC / BRAV-M",
  manifestants: "Manifestant·es", contre_manif: "Contre-manifestant·es", securite_privee: "Sécurité privée / vigiles", individus: "Personnes non identifiées",
  autre: "Autre", inconnu: "Je ne sais pas"};
const INVOLVED_GROUPS = [["Forces de l'ordre", ["police_nationale", "gendarmerie", "police_municipale", "crs_bac"]],
  ["Autres personnes", ["manifestants", "contre_manif", "securite_privee", "individus"]], ["", ["autre", "inconnu"]]];
const TAGS = {interpellation: "Interpellation", plaquage: "Plaquage au sol", coups: "Coups", etranglement: "Étranglement / clé", gaz: "Gaz lacrymogène", lbd: "LBD / grenade", insultes: "Insultes", controle: "Contrôle d'identité", manifestation: "Manifestation", agression: "Agression", projectiles: "Jets d'objets", menaces: "Menaces", autre: "Autre"};
const INVOLVED_ICON = {police_nationale: "sg-police", gendarmerie: "iv-gendarmerie", police_municipale: "iv-municipale", crs_bac: "iv-crs", manifestants: "iv-manif",
  contre_manif: "iv-contre", securite_privee: "iv-secu", individus: "users", autre: "dots", inconnu: "iv-inconnu"};
const INJ = {oui: "Oui", non: "Non", inconnu: "Je ne sais pas"};
const ROLE = {temoin: "Témoin", victime: "Victime", trouve: "Vidéo trouvée"};
const ROLE_LONG = {temoin: "Témoin direct", victime: "Posté par la victime", trouve: "Vidéo trouvée par l'auteur"};
const STATUS = {awaiting_media: ["Envoi incomplet", ""], processing: ["Enregistrée", ""], review: ["Privé", ""], published: ["Public", "ok"], failed: ["Échec", "bad"],
  live: ["Live en cours", "bad"], moderation: ["Vérif. avant publication", "acc"], rejected: ["Non publié", "bad"]};
// small per-phone settings (never sent to the server)
// ---- theme (applied before first paint by the inline script in index.html)
const THEME_BG = {dark: "#0e0e0f", light: "#f7f7f8"};
const theme = () => document.documentElement.dataset.theme === "light" ? "light" : "dark";
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("wb_theme", t); } catch {}
  const m = document.querySelector('meta[name="theme-color"]'); if (m) m.content = THEME_BG[t];
  try { if (window.TemoinNative && TemoinNative.setTheme) TemoinNative.setTheme(t === "light"); } catch {}   // APK >= 0.6: system bars
}
const themeSeg = () => `<div class="themeseg" role="group" aria-label="Thème">
  <button data-theme-set="dark" aria-label="Thème sombre" aria-pressed="${theme() === "dark"}">${ic("moon", "sm")}</button>
  <button data-theme-set="light" aria-label="Thème clair" aria-pressed="${theme() === "light"}">${ic("sun", "sm")}</button></div>`;
function wireTheme(after) {
  $$("[data-theme-set]").forEach(b => b.onclick = () => {
    setTheme(b.dataset.themeSet);
    $$("[data-theme-set]").forEach(x => x.setAttribute("aria-pressed", x === b));
    if (after) after();
  });
}
try { setTheme(theme()); } catch {}
const P = {get(k, d) { try { const v = JSON.parse(localStorage.getItem("wb_" + k)); return v ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("wb_" + k, JSON.stringify(v)); } catch {} }};
const FLAGS = {visage: "Un visage reste reconnaissable", doxx: "Infos personnelles visibles (nom, plaque…)", faux: "Faux ou trompeur", choquant: "Contenu choquant sans contexte", autre: "Autre problème"};
const PII = /(\+?\d[\d .-]{7,}\d)|([\w.+-]+@[\w-]+\.[\w.-]+)|(https?:\/\/\S+)/i;
const CITIES = [["Paris",48.857,2.352],["Marseille",43.296,5.37],["Lyon",45.764,4.836],["Toulouse",43.605,1.444],["Nice",43.71,7.262],["Nantes",47.218,-1.554],["Montpellier",43.611,3.877],["Strasbourg",48.573,7.752],["Bordeaux",44.838,-0.579],["Lille",50.629,3.057],["Rennes",48.117,-1.678],["Reims",49.258,4.032],["Toulon",43.124,5.928],["Saint-Étienne",45.44,4.387],["Le Havre",49.494,0.108],["Grenoble",45.188,5.724],["Dijon",47.322,5.041],["Angers",47.478,-0.563],["Nîmes",43.837,4.36],["Villeurbanne",45.772,4.89],["Clermont-Ferrand",45.778,3.087],["Le Mans",48.006,0.199],["Aix-en-Provence",43.529,5.447],["Brest",48.39,-4.486],["Tours",47.394,0.685],["Amiens",49.894,2.296],["Limoges",45.834,1.261],["Perpignan",42.699,2.895],["Metz",49.119,6.176],["Besançon",47.238,6.024],["Orléans",47.903,1.909],["Rouen",49.443,1.099],["Mulhouse",47.75,7.336],["Caen",49.183,-0.371],["Nancy",48.692,6.184],["Avignon",43.949,4.806],["Poitiers",46.58,0.34],["Pau",43.295,-0.371],["La Rochelle",46.16,-1.151],["Bayonne",43.493,-1.475],["Ajaccio",41.919,8.739],["Bastia",42.697,9.451],["Saint-Denis (Réunion)",-20.882,55.45],["Fort-de-France",14.616,-61.059],["Pointe-à-Pitre",16.241,-61.533],["Cayenne",4.922,-52.313]];

/* ---------- native bridge (Android test app) ---------- */
const NATIVE = window.TemoinNative || null;
// a random id for this phone (APK >= 0.6: Android's per-app id, survives a reinstall). Lets moderators block a device.
const DEVICE = (() => {
  try { if (NATIVE && NATIVE.deviceId) { const d = NATIVE.deviceId(); if (/^[\w-]{16,64}$/.test(d)) return d; } } catch {}
  let d = null; try { d = localStorage.getItem("wb_dev"); } catch {}
  if (!d || !/^[\w-]{16,64}$/.test(d)) {
    d = "w" + [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, "0")).join("");
    try { localStorage.setItem("wb_dev", d); } catch {}
  }
  return d;
})();
const _fetch = window.fetch.bind(window);
window.fetch = (u, o = {}) => {
  const url = typeof u === "string" ? u : u.url;
  if (!/^[a-z]+:/i.test(url) || url.startsWith(location.origin)) o = Object.assign({}, o, {headers: Object.assign({}, o.headers || {}, {"X-Device": DEVICE})});
  const p = _fetch(u, o);
  // a ban can land while the app is open: whatever request hits it (upload, chunk, poll), show the ban screen instead of "connexion perdue"
  if (!/^[a-z]+:/i.test(url) || url.startsWith(location.origin)) p.then(r => {
    if (r.status === 403 && /(^|\/)api\//.test(url) && !document.querySelector(".booterr")) r.clone().json().then(j => { if (j && j.ban && typeof bootError === "function") bootError(j.ban.kind === "device" ? "E08" : "E07", j.ban); }).catch(() => {});
  }, () => {});
  return p;
};
// ban check while idle: any 403 with a ban is caught by the fetch wrapper above
setInterval(() => { if (!document.hidden && !document.querySelector(".booterr") && typeof me !== "undefined" && me) fetch("api/me", {cache: "no-store"}).catch(() => {}); }, 45000);
const geoCbs = {}; let geoN = 0;
window.__nativeLoc = (id, lat, lon) => { const c = geoCbs[id]; delete geoCbs[id]; if (c) c.ok({coords: {latitude: lat, longitude: lon}}); };
window.__nativeLocErr = id => { const c = geoCbs[id]; delete geoCbs[id]; if (c) c.ko(); };
const hasGeo = () => !!(NATIVE || ("geolocation" in navigator));
// "locate me" buttons: show a spinner while the position is being found (it can take several seconds), then put the icon back
function getPosBtn(btn, ok, ko, opts) {
  if (!btn || btn.disabled) return;
  const html = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin"></span>';
  const back = () => { btn.disabled = false; btn.innerHTML = html; };
  setTimeout(back, 15000);   // never stay stuck if the phone never answers
  getPos(p => { back(); ok(p); }, e => { back(); ko && ko(e); }, opts);
}
function getPos(ok, ko, opts) {
  if (NATIVE) { const id = String(++geoN); geoCbs[id] = {ok, ko: ko || (() => {})}; NATIVE.getLocation(id); return; }
  if (!("geolocation" in navigator)) return ko && ko();
  navigator["geolocation"].getCurrentPosition(ok, ko, opts);
}
async function copyText(t) { if (NATIVE) return NATIVE.copy(t); return navigator.clipboard.writeText(t); }

/* ---------- utils ---------- */
const rtf = new Intl.RelativeTimeFormat("fr", {numeric: "auto"});
function ago(ts) {
  const s = ts - Date.now() / 1000, a = Math.abs(s);
  if (a < 60) return "à l'instant";
  if (a < 3600) return rtf.format(Math.round(s / 60), "minute");
  if (a < 86400) return rtf.format(Math.round(s / 3600), "hour");
  if (a < 86400 * 7) return rtf.format(Math.round(s / 86400), "day");
  return new Date(ts * 1000).toLocaleDateString("fr-FR", {day: "numeric", month: "long", year: "numeric"});
}
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const full = ts => new Date(ts * 1000).toLocaleString("fr-FR", {weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"});
const mmss = s => { if (s == null) return ""; s = Math.max(0, Math.round(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const mb = b => b > 1e6 ? (b / 1e6).toFixed(b > 1e8 ? 0 : 1).replace(".", ",") + " Mo" : Math.round(b / 1e3) + " Ko";
function km(lat1, lon1, lat2, lon2) {
  const R = 6371, r = Math.PI / 180, dl = (lat2 - lat1) * r, dn = (lon2 - lon1) * r;
  const a = Math.sin(dl / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dn / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}
const fmtN = n => n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " M" : n >= 1e4 ? Math.round(n / 1e3) + " k" : n >= 1e3 ? (n / 1e3).toFixed(1).replace(".", ",") + " k" : String(n || 0);
const statsHtml = r => `<div class="stats"><span title="Vues">${ic("eye")}${fmtN(r.views)}</span><span class="${r.liked ? "on" : ""}">${ic("heart")}${fmtN(r.likes)}</span></div>`;
async function toggleLike(id, btn, onDone) {
  try {
    const j = await api(`api/reports/${id}/like`, {});
    onDone && onDone(j);
    if (btn && j.liked) { btn.classList.remove("heartpop"); void btn.offsetWidth; btn.classList.add("heartpop"); }
  } catch (e) {
    if (e.status === 401) { toast("Connectez-vous pour soutenir.", "bad"); afterLogin = location.hash; location.hash = "#/login"; }
    else toast(e.message, "bad");
  }
}
const fmtDist = d => d < 1 ? `${Math.max(10, Math.round(d * 100) * 10)} m` : `${d < 10 ? d.toFixed(1).replace(".", ",") : Math.round(d)} km`;
function city(lat, lon) {
  let best = null, bd = 1e9;
  for (const [n, a, b] of CITIES) { const d = km(lat, lon, a, b); if (d < bd) { bd = d; best = n; } }
  return bd < 30 ? best : null;
}
const whereTxt = r => r.place ? r.place + (city(r.lat, r.lon) ? `, ${city(r.lat, r.lon)}` : "") : (city(r.lat, r.lon) || "Lieu approximatif");

let viewT = Date.now();   // when the current screen was drawn: sign-in calls send how long the form was open (anti-bot)
async function api(path, body, ms = 45000) {
  const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
  let r;
  const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), ms);
  try { r = await fetch(path, Object.assign(opt, {signal: ctl.signal})); }
  catch (e) {
    const code = navigator.onLine === false ? "E01" : e.name === "AbortError" ? "E03" : "E02";
    netProbe();
    throw Object.assign(new Error(`${NET_ERR[code]} (${code})`), {status: 0});
  } finally { clearTimeout(tm); }
  if (DOWN_STATUS(r.status) && !(await r.clone().json().catch(() => null))?.error) { netDown("E04"); throw Object.assign(new Error(`${NET_ERR.E04} (E04)`), {status: r.status}); }
  netUp();
  const j = await r.json().catch(() => ({}));
  if (r.status === 403 && j.ban) { bootError(j.ban.kind === "device" ? "E08" : "E07", j.ban); throw Object.assign(new Error(j.error), {status: 403}); }
  if (!r.ok) throw Object.assign(new Error(j.error || "Erreur inattendue."), {status: r.status});
  return j;
}

// ---- connection lost while the app is open: a bar that says what is wrong and offers to record anyway
const DOWN_STATUS = s => (s >= 502 && s <= 504) || (s >= 520 && s <= 527);
const NET_ERR = {E01: "Pas de connexion internet", E02: "Serveur injoignable", E03: "Le serveur ne répond pas", E04: "Serveur arrêté"};
let netCode = null, netTimer = null;
function netBar() {
  let b = document.getElementById("netbar");
  if (!b) {
    b = document.createElement("div"); b.id = "netbar"; b.setAttribute("role", "alert");
    const after = document.getElementById("annbar"); after.parentNode.insertBefore(b, after);
  }
  // not on the camera screen (it has its own status) nor on the full-page error screen
  b.hidden = !netCode || document.body.classList.contains("offmode") || location.hash.startsWith("#/live") || !!document.querySelector(".booterr");
  if (netCode) b.innerHTML = `${ic("wifioff", "sm")}<div><b>${NET_ERR[netCode]}</b><span>Code ${netCode} · nouvel essai automatique</span></div>${canLive() && signedIn() ? `<a class="btn sm" href="#/live">${ic("rec", "sm")}Filmer</a>` : ""}`;
}
function netDown(code) {
  netCode = code; netBar();
  if (!netTimer) netTimer = setInterval(netProbe, 8000);
}
function netUp() {
  if (!netCode) return;
  netCode = null; clearInterval(netTimer); netTimer = null; netBar();
  toast("Connexion revenue.");
  if (bootFailed && !location.hash.startsWith("#/live")) return void boot();
  bootFailed = false;
  refreshMe().then(() => { liveResumeAll(); if (!location.hash.startsWith("#/live") && document.querySelector("#offq")) route(); });
}
async function netProbe() {
  if (navigator.onLine === false) return netDown("E01");
  const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 7000);
  try {
    const r = await fetch("api/status", {cache: "no-store", signal: ctl.signal});
    if (r.ok) netUp(); else netDown(DOWN_STATUS(r.status) ? "E04" : "E02");
  } catch (e) { netDown(navigator.onLine === false ? "E01" : e.name === "AbortError" ? "E03" : "E02"); }
  finally { clearTimeout(tm); }
}
window.addEventListener("offline", () => netDown("E01"));
window.addEventListener("online", () => { if (netCode) netProbe(); });
window.addEventListener("hashchange", () => setTimeout(netBar, 50));
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(e => console.warn("sw", e && e.message));

let toastT;
function toast(msg, kind = "") {
  clearTimeout(toastT);
  if (kind === "bad") buzz(true);
  $("#toast").innerHTML = `<div class="${kind}">${kind === "bad" ? ic("alert", "sm") : ic("check", "sm")}${esc(msg)}</div>`;
  toastT = setTimeout(() => $("#toast").innerHTML = "", 2800);
}

let sheetT = null;
function sheet(html, onMount) {
  const s = $("#sheet"), p = $(".sheet-panel", s);
  clearTimeout(sheetT); s.classList.remove("out", "in", "full"); p.style.transform = "";
  p.innerHTML = `<div class="grab" aria-hidden="true"></div>` + html; s.hidden = false;
  void p.offsetWidth; s.classList.add("in");
  const close = () => closeSheet();
  $(".sheet-bg", s).onclick = close;
  onMount && onMount(p, close);
  return close;
}
function closeSheet() {
  const s = $("#sheet"), p = $(".sheet-panel", s);
  if (s.hidden || s.classList.contains("out")) return;
  s.classList.remove("in"); s.classList.add("out");
  sheetT = setTimeout(() => { s.hidden = true; s.classList.remove("out", "full"); p.innerHTML = ""; p.style.transform = ""; }, 180);
}
let sheetDrag = null;
document.addEventListener("pointerdown", e => {
  const p = e.target.closest && e.target.closest(".sheet-panel");
  if (!p || p.scrollTop > 0 || e.target.closest("input,textarea,button,a,label,video,.leaflet-container,.cmts,.prof-grid,.slide")) return;
  sheetDrag = {p, y: e.clientY, d: 0};
});
document.addEventListener("pointermove", e => {
  if (!sheetDrag) return;
  sheetDrag.d = Math.max(0, e.clientY - sheetDrag.y);
  if (sheetDrag.d > 4) { $("#sheet").classList.remove("in"); sheetDrag.p.style.transition = "none"; sheetDrag.p.style.transform = `translateY(${sheetDrag.d}px)`; }
});
const sheetDrop = () => {
  if (!sheetDrag) return;
  const {p, d} = sheetDrag; sheetDrag = null; p.style.transition = "";
  if (d > 90) closeSheet(); else p.style.transform = "";
};
document.addEventListener("pointerup", sheetDrop);
document.addEventListener("pointercancel", sheetDrop);
// the Android back button (and Escape) closes the open panel first
window.__back = () => { if ($("#sheet").hidden) return false; closeSheet(); return true; };
document.addEventListener("keydown", e => { if (e.key === "Escape") window.__back(); });

/* ---------- slide to confirm (a pocket or a bump cannot trigger it) ---------- */
const slideHtml = label => `<div class="slide" role="slider" tabindex="0" aria-label="${label}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i></i><span>${label}</span><b>${ic("chev")}</b></div>`;
function slideWire(el, done) {
  const knob = $("b", el), fill = $("i", el);
  let from = null, x = 0, fired = false;
  const max = () => el.clientWidth - knob.offsetWidth - 8;
  const put = v => { x = Math.max(0, Math.min(max(), v)); knob.style.transform = `translateX(${x}px)`; fill.style.width = (x + knob.offsetWidth + 4) + "px"; el.setAttribute("aria-valuenow", Math.round(100 * x / max())); };
  const fire = () => {
    if (fired) return; fired = true; put(max()); el.classList.add("done");
    $("span", el).textContent = "Ouverture du SMS…"; knob.innerHTML = ic("check"); buzz(true); done();
  };
  const down = e => { if (fired || !e.target.closest("b")) return; from = e.clientX - x; el.classList.add("drag"); el.setPointerCapture(e.pointerId); };
  const move = e => { if (from != null && !fired) put(e.clientX - from); };
  const up = () => { if (from == null) return; from = null; el.classList.remove("drag"); if (x >= max() * 0.9) fire(); else put(0); };
  el.addEventListener("pointerdown", down); el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
  el.addEventListener("keydown", e => { if (e.key === "End") fire(); });
}

/* ---------- small pleasures: vibration, bursts, bumps ---------- */
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function buzz(strong) { try { if (NATIVE && NATIVE.haptic) NATIVE.haptic(!!strong); else if (navigator.vibrate && navigator.userActivation && navigator.userActivation.hasBeenActive) navigator.vibrate(strong ? 25 : 8); } catch {} }
const bump = el => { if (!el) return; el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump"); };
function burst(el) {
  if (calm() || !el) return;
  const c = (el.querySelector(".ic") || el).getBoundingClientRect(), box = document.createElement("div");
  box.className = "burst"; box.style.left = c.x + c.width / 2 + "px"; box.style.top = c.y + c.height / 2 + "px";
  box.innerHTML = "<b></b>" + Array.from({length: 8}, (_, i) => `<i style="--a:${i * 45}deg;--c:${["#e5484d", "#ffd400", "#fff"][i % 3]}"></i>`).join("");
  document.body.appendChild(box); setTimeout(() => box.remove(), 700);
}
function celebrate(text) {
  buzz(true);
  const el = document.createElement("div"); el.className = "party"; el.setAttribute("role", "status");
  el.innerHTML = `<div><span>${ic("check", "lg")}</span><b>${esc(text)}</b></div>`;
  document.body.appendChild(el); setTimeout(() => el.remove(), 1400);
}
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("#tabs a, .modeseg button, .chip, .chc, .typecard, .themeseg button, [data-sort]")) buzz(); }, true);

/* ---------- shell ---------- */
let me = null, cleanup = [], afterLogin = null, feedFilter = "all", userPos = null, mapState = {mode: "pts", range: 0};
let draft = null, accountTab = "mine", unread = 0, inboxTab = "alerts";
let search = {q: "", city: "", near: null, radius: 20, period: "all", from: "", to: "", involved: "", tags: []};

// ---- navigation: one clear path back
const NAV = [];
const TRANSIENT = /^#\/(new|processing|live|login|register|motdepasse|profil|guide|bienvenue)(\/|\?|$)/;
const TAB_ROOTS = ["#/", "#/fil", "#/map", "#/outils", "#/account"];
let curTabHash = "#/";
function goTo(h, replace) { if (replace) location.replace(location.href.split("#")[0] + h); else location.hash = h; }
function navNote(h) {
  if (TAB_ROOTS.includes(h.split("?")[0])) NAV.length = 0;
  if (!TRANSIENT.test(h) && NAV[NAV.length - 1] !== h) NAV.push(h);
  if (NAV.length > 30) NAV.splice(0, NAV.length - 30);
}
function goBack() {
  const cur = location.hash || "#/";
  while (NAV.length && NAV[NAV.length - 1] === cur) NAV.pop();
  const prev = NAV.pop();
  goTo(prev || curTabHash, true);
}

function setTop(html) {
  app.classList.toggle("feedbar", !!html && html.includes('class="modeseg'));
  if (!html) { top_.innerHTML = ""; return; }
  const mark = `<a class="tmark brand" href="#/" aria-label="Témoin, accueil">t<i>.</i></a>`;
  const m = html.match(/^((?:<button class="iconbtn" data-(?:back|close)[^>]*>[\s\S]*?<\/button>)*)/);
  const lead = m ? m[1] : "";
  top_.innerHTML = lead + mark + html.slice(lead.length);
}
const bell = () => false ? `<a class="iconbtn ib" href="#/inbox" aria-label="Alertes et messages">${ic("bell")}<i class="badge" data-badge ${unread ? "" : "hidden"}>${unread > 9 ? "9+" : unread || ""}</i></a>` : "";
function topBar({title = "", back = false, close = false, actions = ""} = {}) {
  if (!back && !close && !["", "#/", "#/fil", "#/map", "#/outils", "#/account"].includes(location.hash.split("?")[0])) back = true;
  setTop(`${back ? `<button class="iconbtn" data-back aria-label="Retour">${ic("back")}</button>` : ""}${close ? `<button class="iconbtn" data-close aria-label="Fermer">${ic("close")}</button>` : ""}<h1>${esc(title)}</h1>${actions}`);
  const b = $("[data-back]", top_); if (b) b.onclick = goBack;
  const x = $("[data-close]", top_); if (x) x.onclick = goBack;
}
function setView(html, {flush = false, focus = false, anim = true} = {}) {
  viewT = Date.now();
  cleanup.forEach(f => { try { f(); } catch {} }); cleanup = [];
  $("#sheet").hidden = true;
  app.classList.toggle("focus", focus);
  app.classList.remove("immersive");
  view.classList.toggle("flush", flush);
  view.classList.toggle("anim", anim);
  view.innerHTML = html;
  view.scrollTop = 0;
}

/* ---------- FEED ---------- */
function postCard(r, n = 1) {
  const badgesTop = `${r.violence !== false ? `<span class="ov red">${ic("alert")}Violences</span>` : ""}<span class="ov">${ic("blur")}Visages floutés</span>${n > 1 ? `<span class="ov acc">${ic("layers")}${n} angles</span>` : ""}`;
  const dist = userPos ? ` · à ${fmtDist(km(userPos[0], userPos[1], r.lat, r.lon))}` : "";
  const tags = r.tags.slice(0, 3).map(t => TAGS[t]).join(" · ");
  const who = `<div class="phead">${r.avatar ? `<img class="pav" src="ravatar/${r.id}" alt="" loading="lazy">` : `<span class="pav anon">${ic("user", "sm")}</span>`}<b>${r.author ? esc(r.author) : "Témoin anonyme"}</b><span>${cap(ago(r.published || r.event_ts))}</span></div>`;
  const sameDay = !r.approx && !dist && cap(ago(r.event_ts)) === cap(ago(r.published || r.event_ts));   // header already shows this date
  return `<a class="post ${r.violence !== false ? "v" : ""}" href="#/report/${r.id}">${who}
    <div class="thumb ${n > 1 ? "stack" : ""}"><img loading="lazy" src="thumb/${r.id}" alt="">
      <div class="badges">${badgesTop}</div>
      ${r.kind === "video" ? `<div class="badges bottom"><span></span><span class="ov">${ic("video")}${mmss(r.duration) || "Vidéo"}</span></div>` : ""}
    </div>
    <div class="meta"><div class="ttl">${esc(whereTxt(r))}</div>
      <div class="sub">${[sameDay ? "" : cap(ago(r.event_ts)) + (r.approx ? " (approx.)" : "") + dist, esc(INVOLVED[r.involved])].filter(Boolean).join(" · ")}</div>
      ${tags ? `<div class="sub dim">${esc(tags)}</div>` : ""}${statsHtml(r)}</div>
  </a>`;
}

let feedMode = P.get("feedmode", "reels"), listSort = P.get("listsort", "recent"), reelsSound = false, feedSeq = 0;
const seenIds = () => new Set(P.get("seen", []));
const markSeen = id => { const a = P.get("seen", []); if (!a.includes(id)) { a.push(id); P.set("seen", a.slice(-1500)); } };
const distTo = r => userPos && r.lat != null ? km(userPos[0], userPos[1], r.lat, r.lon) : null;
const askPos = ms => new Promise(ok => {
  if (userPos || !hasGeo()) return ok();
  const t = setTimeout(ok, ms);
  getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; clearTimeout(t); ok(); }, () => { clearTimeout(t); ok(); }, {timeout: ms, maximumAge: 600000});
});

function feedTop() {
  const seg = $(".modeseg", top_);
  if (seg) {   // already there: only move the underline (it slides)
    seg.classList.toggle("m2", feedMode === "list");
    $$("[data-mode]", seg).forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === feedMode));
    app.classList.add("feedbar");
    return;
  }
  setTop(`<div class="modeseg ${feedMode === "list" ? "m2" : ""}" role="group" aria-label="Affichage"><button data-mode="reels" aria-pressed="${feedMode === "reels"}">Défiler</button><button data-mode="list" aria-pressed="${feedMode === "list"}">Liste</button></div><a class="iconbtn" href="#/search" aria-label="Rechercher">${ic("search")}</a>`);
  $$("[data-mode]", top_).forEach(b => b.onclick = () => { if (feedMode === b.dataset.mode) return; feedMode = b.dataset.mode; P.set("feedmode", feedMode); feedView(); });
}
async function feedView() {
  feedTop();
  return feedMode === "list" ? listView() : reelsView();
}
function friendsLive(place) {
  if (me) api("api/friends").then(fr => {
    const live = fr.friends.filter(x => x.status === "ok" && x.live), inc = fr.friends.filter(x => x.incoming).length;
    const bd = $("#frbadge"); if (bd && inc + unread) { const t = inc + unread; bd.textContent = t > 9 ? "9+" : t; bd.hidden = false; }
    const at = $(place);
    if (live.length && at && !$("#frlive")) at.insertAdjacentHTML("afterbegin", `<a class="frlive" id="frlive" href="#/amis"><i></i><div><b>${live.map(x => esc(x.name)).join(", ")} ${live.length > 1 ? "sont" : "est"} en live</b><span>Il ou elle est peut-être en danger. Appelez, ou le 112 en cas d'urgence.</span></div></a>`);
  }).catch(() => {});
}
const feedFail = e => setView(`<div class="empty">${ic("alert")}<h3>Le fil ne répond pas</h3><p>${esc(e.message)}</p><button class="btn primary" id="fretry">Réessayer</button></div>`);

async function shareReport(id) {
  const url = location.origin + location.pathname + "#/report/" + id;
  try { if (NATIVE) NATIVE.share("Partager ce signalement", url); else if (navigator.share) await navigator.share({title: "Témoin", url}); else { await copyText(url); toast("Lien copié."); } } catch {}
}
function flagSheet(rid) {
  sheet(`<h3>Signaler un problème</h3><p class="help" style="margin-bottom:8px">Après 3 signalements, la vidéo est masquée jusqu'à vérification.</p>
    ${Object.entries(FLAGS).map(([k, v], i) => `<label class="check"><input type="radio" name="fr" value="${k}" ${i ? "" : "checked"}><span>${v}</span></label>`).join("")}
    <button class="btn primary block" id="send" style="margin-top:10px">Envoyer</button>`,
    (p, close) => { const b = $("#send", p); b.onclick = async () => {
      b.disabled = true;
      try { await api(`api/reports/${rid}/flag`, {reason: $("input[name=fr]:checked", p).value}); close(); toast("Merci, c'est noté."); }
      catch (e) { b.disabled = false; toast(e.message, "bad"); }
    }; });
}
function commentsSheet(rid, onCount) {
  sheet(`<h3>${ic("chat")} Commentaires</h3><div class="cmts" id="cmts"><p class="help">Chargement…</p></div>
    <form class="cmtform" id="cform"><input class="input" id="cbody" maxlength="300" placeholder="Votre commentaire" aria-label="Votre commentaire" autocomplete="off" enterkeyhint="send"><button class="btn primary" aria-label="Envoyer">${ic("send", "sm")}</button></form>
    <p class="help">Public. Des faits, pas de noms ni d'accusations.</p>
    <button class="btn ghost block" id="cclose">Fermer</button>`, (p, close) => {
    $("#cclose", p).onclick = close;
    const box = $("#cmts", p);
    const load = async () => {
      let d; try { d = await api(`api/reports/${rid}/comments`); } catch (e) { box.innerHTML = `<p class="help">${esc(e.message)}</p>`; return; }
      onCount && onCount(d.comments.filter(c => !c.hidden).length);
      box.innerHTML = d.comments.length ? d.comments.map(c => `<div class="cmt ${c.hidden ? "off" : ""}">
          <div class="cmth"><b>${esc(c.name)}</b>${c.author ? `<em>Auteur de la vidéo</em>` : ""}<span>${esc(ago(c.created))}${c.hidden ? " · masqué" : ""}</span></div><p>${esc(c.body)}</p>
          <div class="cmta">${c.mine ? "" : `<button data-cflag="${c.id}">Signaler</button>`}${c.can_delete ? `<button data-cdel="${c.id}">Supprimer</button>` : ""}</div></div>`).join("")
        : `<p class="help">Aucun commentaire pour l'instant.</p>`;
      $$("[data-cdel]", box).forEach(b => b.onclick = async () => { if (b.dataset.sure) { try { await api(`api/comments/${b.dataset.cdel}/delete`, {}); await load(); } catch (e) { toast(e.message, "bad"); } } else { b.dataset.sure = 1; b.textContent = "Confirmer la suppression"; } });
      $$("[data-cflag]", box).forEach(b => b.onclick = async () => { b.disabled = true; try { await api(`api/comments/${b.dataset.cflag}/flag`, {}); b.textContent = "Signalé"; } catch (e) { b.disabled = false; toast(e.message, "bad"); } });
    };
    $("#cform", p).onsubmit = async e => {
      e.preventDefault();
      const input = $("#cbody", p), body = input.value.trim(), btn = $("#cform button", p);
      if (body.length < 2 || btn.disabled) return;
      btn.disabled = true;
      try { await api(`api/reports/${rid}/comments`, {body}); input.value = ""; await load(); box.scrollTop = box.scrollHeight; const last = box.lastElementChild; if (last) last.classList.add("new"); buzz(true); }
      catch (x) { toast(x.message, "bad"); }
      btn.disabled = false;
    };
    load();
  });
}
async function flaggedCommentsView() {
  topBar({title: "Commentaires signalés", back: true});
  let d; try { d = await api("api/admin/comments"); } catch (e) { return setView(`<div class="empty">${ic("lock")}<h3>Réservé à la modération</h3><p>${esc(e.message)}</p></div>`); }
  if (!d.comments.length) return setView(`<div class="empty">${ic("check")}<h3>Rien à vérifier</h3></div>`);
  setView(`<div class="cmts pad" style="max-height:none">${d.comments.map(c => `<div class="cmt"><div class="cmth"><b>${esc(c.name)}</b><span>${esc(ago(c.created))} · ${c.flags} signalement${c.flags > 1 ? "s" : ""}${c.hidden ? " · masqué" : ""}</span></div><p>${esc(c.body)}</p>
    <div class="cmta"><a href="#/report/${c.report_id}">Voir la vidéo</a><button data-ok="${c.id}">Garder</button><button data-no="${c.id}">Supprimer</button></div></div>`).join("")}</div>`);
  $$("[data-ok]").forEach(b => b.onclick = async () => { try { await api(`api/comments/${b.dataset.ok}/restore`, {}); flaggedCommentsView(); } catch (e) { toast(e.message, "bad"); } });
  $$("[data-no]").forEach(b => b.onclick = async () => { try { await api(`api/comments/${b.dataset.no}/delete`, {}); flaggedCommentsView(); } catch (e) { toast(e.message, "bad"); } });
}

async function profileSheet(r) {
  if (!r.author) return toast("Auteur·rice anonyme : pas de profil.");
  let d; try { d = await api(`api/reports/${r.id}/author`); } catch (e) { return toast(e.message, "bad"); }
  const likes = d.reports.reduce((a, x) => a + (x.likes || 0), 0);
  sheet(`<div class="prof-h">${d.avatar ? `<img class="pav" src="ravatar/${r.id}" alt="">` : `<span class="pav anon">${ic("user")}</span>`}<div><b>${esc(d.pseudo)}</b><small>${d.reports.length} vidéo${d.reports.length > 1 ? "s" : ""} publique${d.reports.length > 1 ? "s" : ""} · ${fmtN(likes)} soutien${likes > 1 ? "s" : ""}</small></div></div>
    <div class="prof-grid">${d.reports.map(x => `<a href="#/report/${x.id}"><img loading="lazy" src="thumb/${x.id}" alt=""><span>${esc(whereTxt(x))}</span></a>`).join("")}</div>
    <button class="btn ghost block" id="pclose">Fermer</button>`, (p, close) => { $("#pclose", p).onclick = close; });
}

// what a violent video contains, said before showing it
function violCover(r) {
  return `<div class="rl-cover" style="background-image:url('thumb/${r.id}')"><div class="vw">
    <span class="vw-ic">${ic("eyeoff", "lg")}</span>
    <b>Cette vidéo contient des violences</b>
    <button class="btn vw-see" data-reveal>Voir quand même</button>
    <button class="lnk sm vw-never" data-always>Ignorer pour toujours</button></div></div>`;
}
let reelsAt = null;   // the video on screen: coming back to the feed starts there again
const shownViol = new Set();
function detailsSheet(r) {
  const km0 = distTo(r), viol = r.violence !== false;
  const row = (icon, k, v) => v ? `<div class="fact">${ic(icon)}<span>${k}</span><b>${v}</b></div>` : "";
  sheet(`<h3>${esc(whereTxt(r))}</h3><p class="help" style="margin:0 0 8px">${esc(cap(full(r.event_ts)))}${r.approx ? " (approx.)" : ""}${km0 != null ? " · à " + fmtDist(km0) + " de vous" : ""}</p>
    <div class="facts" style="margin:0">${row(viol ? "alert" : "video", "Type", viol ? "Avec violences" : "Vidéo normale")}${row("shield", "Impliqués", esc(INVOLVED[r.involved] || ""))}${row("alert", "Blessé·e", esc(INJ[r.injured] || ""))}${row("user", "Source", esc(ROLE_LONG[r.role] || ""))}</div>
    ${r.tags.length ? `<div class="tags" style="padding:10px 0 0">${r.tags.map(t => `<span>${esc(TAGS[t])}</span>`).join("")}</div>` : ""}
    ${r.text ? `<div class="quote" style="margin:12px 0 0">${esc(r.text)}</div>` : ""}
    ${r.similar ? `<p class="help" style="margin-top:10px">${ic("layers", "sm")} ${r.similar} autre${r.similar > 1 ? "s" : ""} vidéo${r.similar > 1 ? "s" : ""} du même moment.</p>` : ""}
    <a class="btn block" href="#/report/${r.id}" style="margin-top:14px">${ic("doc", "sm")}Page complète${r.similar ? " et autres angles" : ""}</a>
    <button class="btn ghost block" id="dclose">Fermer</button>`, (p, close) => { $("#dclose", p).onclick = close; $("a", p).onclick = close; });
}
function moreSheet(r) {
  sheet(`<div class="menu">
      <button data-m="details">${ic("doc")}<span>Détails de la vidéo</span></button>
      <button data-m="link">${ic("link")}<span>Copier le lien</span></button>
      ${r.mine ? "" : `<button data-m="flag" class="bad">${ic("flag")}<span>Signaler</span></button>`}
      <button data-m="close">${ic("close")}<span>Annuler</span></button></div>`, (p, close) => {
    $$("[data-m]", p).forEach(b => b.onclick = async () => {
      const m = b.dataset.m; close();
      if (m === "details") setTimeout(() => detailsSheet(r), 30);
      if (m === "flag") setTimeout(() => flagSheet(r.id), 30);
      if (m === "link") { try { await copyText(location.origin + location.pathname + "#/report/" + r.id); toast("Lien copié."); } catch { toast("Copie impossible.", "bad"); } }
    });
  });
}

async function reelsView() {
  const seq = ++feedSeq, alive = () => seq === feedSeq && location.hash.startsWith("#/fil");
  setView(`<div class="reels"><div class="rl-wait"><span class="spin big"></span><small>Chargement du fil…</small></div></div>`, {flush: true, anim: false});
  app.classList.add("immersive");
  let d;
  try { [d] = await Promise.all([api("api/reports"), askPos(3500)]); }
  catch (e) { if (alive()) { feedFail(e); $("#fretry").onclick = feedView; } return; }
  if (!alive()) return;
  const seen = seenIds();
  // nearest first (by steps of 200 m), then newest; a video counts as watched once you scroll past it
  const rank = r => { const km0 = distTo(r); return km0 == null ? 1e9 : Math.round(km0 * 5); };
  const list = d.reports.filter(r => !seen.has(r.id) || r.id === reelsAt).sort((a, b) => rank(a) - rank(b) || (b.published || b.event_ts) - (a.published || a.event_ts));
  const again = () => { P.set("seen", []); reelsAt = null; reelsView(); };
  if (!list.length) {
    setView(`<div class="empty">${ic(d.reports.length ? "check" : "video")}<h3>${d.reports.length ? "Vous avez tout vu" : "Aucune vidéo pour l'instant"}</h3><p>${d.reports.length ? "Les nouvelles vidéos arriveront ici." : "Les dossiers restent privés tant que leur auteur·rice ne choisit pas de les publier."}</p>
      ${d.reports.length ? `<button class="btn primary" id="again">Revoir les vidéos</button> <button class="btn" id="golist">Voir la liste</button>` : ""}</div>`);
    const a = $("#again"); if (a) a.onclick = again;
    const g = $("#golist"); if (g) g.onclick = () => { feedMode = "list"; P.set("feedmode", "list"); feedView(); };
    return;
  }
  const covered = r => r.violence !== false && !P.get("showviol", false) && !shownViol.has(r.id);
  const count = n => n ? fmtN(n) : "";
  const slide = (r, i) => {
    const viol = r.violence !== false, km0 = distTo(r);
    return `<section class="reel" data-i="${i}">
      <div class="rl-bg" style="background-image:url('thumb/${r.id}')"></div>
      ${r.kind === "video" ? `<video playsinline loop muted preload="none" poster="thumb/${r.id}" data-src="media/${r.id}"></video>` : `<img class="rl-media" src="media/${r.id}" alt="" loading="lazy">`}
      <div class="rl-tap"></div>
      <div class="rl-play" hidden>${ic("play", "lg")}</div>
      <div class="rl-heart" hidden>${ic("heart", "lg")}</div>
      ${covered(r) ? violCover(r) : ""}
      <div class="rl-side">
        <button class="rl-btn" data-prof aria-label="Profil de l'auteur">${r.avatar ? `<img class="pav" src="ravatar/${r.id}" alt="">` : `<span class="pav anon">${ic("user", "sm")}</span>`}</button>
        <button class="rl-btn like ${r.liked ? "on" : ""}" data-like aria-label="Soutenir" aria-pressed="${!!r.liked}">${ic("heart", "lg")}<span>${count(r.likes)}</span></button>
        <button class="rl-btn" data-com aria-label="Commentaires">${ic("chat", "lg")}<span>${count(r.comments)}</span></button>
        <button class="rl-btn" data-share aria-label="Partager">${ic("share", "lg")}</button>
        <button class="rl-btn" data-more aria-label="Plus d'options">${ic("more", "lg")}</button>
      </div>
      ${r.kind === "video" ? `<button class="rl-sound" data-sound aria-label="${reelsSound ? "Couper le son" : "Activer le son"}">${ic(reelsSound ? "sound" : "soundoff", "sm")}</button>` : ""}
      <button class="rl-info" data-details aria-label="Détails de la vidéo">
        <b class="rl-title">${esc(whereTxt(r))}</b>${r.similar ? `<span class="rl-pill">${ic("layers", "sm")}${r.similar + 1} angles</span>` : ""}
        <span class="rl-line">${viol ? `<em class="rl-viol">Violences</em> · ` : ""}${r.author ? esc(r.author) : "Anonyme"} · ${esc(ago(r.event_ts))}${km0 != null ? " · " + fmtDist(km0) : ""}</span>
        ${r.text ? `<span class="rl-text">${esc(r.text)}</span>` : ""}
      </button>
      ${r.kind === "video" ? `<div class="rl-prog"><i></i></div>` : ""}
    </section>`;
  };
  setView(`<div class="reels"><div class="rl-scroll" id="rls">${list.map(slide).join("")}
      <section class="reel rl-end" data-i="${list.length}"><div>${ic("check", "lg")}<h3>Vous avez tout vu</h3><button class="btn primary" id="again">Revoir les vidéos</button></div></section></div>
    <a class="rl-map" href="#/map" aria-label="Ouvrir la carte"><div id="rlmap"></div><span class="rl-where" id="rlwhere"></span></a></div>`, {flush: true, anim: false});
  app.classList.add("immersive");
  $("#again").onclick = again;
  friendsLive(".reels");
  if (list.length > 1 && !P.get("swiped", false)) $$(".reel")[0].insertAdjacentHTML("beforeend", `<div class="rl-hint">${ic("chev")}<span>Glissez vers le haut</span></div>`);
  const scroller = $("#rls"), slides = $$(".reel", scroller);
  let cur = -1, viewT = null, mm = null, dot = null, since = 0, held = false;
  const vid = n => slides[n] && $("video", slides[n]);
  const playCur = () => {
    const v = vid(cur); if (!v || !alive() || document.hidden || !$("#sheet").hidden || $(".rl-cover:not(.bye)", slides[cur])) return;
    v.muted = !reelsSound;
    v.play().then(() => { $(".rl-play", slides[cur]).hidden = true; }).catch(() => { v.muted = true; v.play().catch(() => { $(".rl-play", slides[cur]).hidden = false; }); });
  };
  const mapTo = r => {
    const w = $("#rlwhere"), wrap = $(".rl-map");
    if (!wrap) return;
    wrap.hidden = !r || r.lat == null;
    if (wrap.hidden) return;
    const km0 = distTo(r);
    w.textContent = km0 != null ? `à ${fmtDist(km0)}` : city(r.lat, r.lon) || "Lieu";
    const ll = [r.lat, r.lon];
    if (!mm) {
      mm = miniMap($("#rlmap"), ll, {zoom: 14}); if (!mm) return;
      dot = L.circleMarker(ll, {radius: 8, color: "#fff", weight: 3, fillColor: "#e5484d", fillOpacity: 1}).addTo(mm);
      if (userPos) L.circleMarker(userPos, {radius: 5, color: "#fff", weight: 2, fillColor: "#2447f5", fillOpacity: 1}).addTo(mm);
    }
    mm.invalidateSize(); mm.setView(ll, 14); dot.setLatLng(ll);
  };
  const activate = n => {
    if (n === cur) return;
    // the one you scrolled past counts as watched (after 1.5 s); the one on screen when you leave the feed does not
    if (cur >= 0 && list[cur] && Date.now() - since > 1500) markSeen(list[cur].id);
    cur = n; since = Date.now(); held = false;
    if (n > 0 && !P.get("swiped", false)) { P.set("swiped", true); $$(".rl-hint").forEach(h => h.classList.add("bye")); }
    reelsAt = list[n] ? list[n].id : null;
    // only the video on screen and its two neighbours stay loaded
    slides.forEach((sl, k) => {
      const v = $("video", sl); if (!v) return;
      if (Math.abs(k - n) <= 1) { if (!v.getAttribute("src")) { v.preload = k < n ? "metadata" : "auto"; v.src = v.dataset.src; } }
      else if (v.getAttribute("src")) { v.pause(); v.removeAttribute("src"); v.load(); }
      if (k !== n) { v.pause(); $(".rl-play", sl).hidden = true; }
    });
    clearTimeout(viewT);
    const r = list[n];
    mapTo(r);
    if (r) { viewT = setTimeout(() => api("api/reports/" + r.id).catch(() => {}), 1500); playCur(); }   // a view counts after 1.5 s
  };
  const setSound = on => {
    reelsSound = on;
    const v = vid(cur); if (v) v.muted = !on;
    const sl = slides[cur];
    if (sl) { const f = document.createElement("div"); f.className = "rl-flash"; f.innerHTML = ic(on ? "sound" : "soundoff", "lg"); sl.appendChild(f); setTimeout(() => f.remove(), 650); buzz(); }
    $$("[data-sound]", scroller).forEach(x => { x.innerHTML = ic(on ? "sound" : "soundoff", "sm"); x.setAttribute("aria-label", on ? "Couper le son" : "Activer le son"); });
  };
  window.__volumeKey = () => { if (!reelsSound && scroller.isConnected) setSound(true); };   // called by the Android app
  cleanup.push(() => { window.__volumeKey = null; });
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting && e.intersectionRatio >= 0.6) activate(+e.target.dataset.i); }), {root: scroller, threshold: [0.6]});
  slides.forEach(sl => io.observe(sl));
  // any panel over the video (comments, profile, details, share…) pauses it; closing the panel starts it again
  const sheetEl = $("#sheet");
  const mo = new MutationObserver(() => {
    const v = vid(cur); if (!v) return;
    if (!sheetEl.hidden) { if (!v.paused) { held = true; v.pause(); } }
    else if (held) { held = false; playCur(); }
  });
  mo.observe(sheetEl, {attributes: true, attributeFilter: ["hidden"]});
  slides.forEach((sl, n) => {
    const r = list[n]; if (!r) return;
    const v = $("video", sl);
    const like = $("[data-like]", sl);
    let liking = false;
    const paint = () => { like.classList.toggle("on", !!r.liked); like.setAttribute("aria-pressed", !!r.liked); const n = $("span", like); if (n.textContent !== count(r.likes)) { n.textContent = count(r.likes); bump(n); } };
    const doLike = async (onlyAdd) => {
      if (liking || (onlyAdd && r.liked)) return; liking = true;
      const was = {liked: r.liked, likes: r.likes};
      r.liked = !r.liked; r.likes = Math.max(0, r.likes + (r.liked ? 1 : -1)); paint(); bump(like);
      if (r.liked) { burst(like); buzz(true); } else buzz();
      let ok = false;
      await toggleLike(r.id, null, j => { ok = true; r.liked = j.liked; r.likes = j.likes; paint(); });
      if (!ok) { Object.assign(r, was); paint(); }
      liking = false;
    };
    like.onclick = () => doLike(false);
    // one tap: pause / play. Two taps: support (like), with a heart
    let tapT = null;
    $(".rl-tap", sl).onclick = e => {
      if (tapT) {
        clearTimeout(tapT); tapT = null;
        const h = $(".rl-heart", sl); h.hidden = false; h.style.left = e.offsetX + "px"; h.style.top = e.offsetY + "px";
        h.classList.remove("go"); void h.offsetWidth; h.classList.add("go"); setTimeout(() => { h.hidden = true; }, 800);
        return doLike(true);
      }
      tapT = setTimeout(() => {
        tapT = null;
        if (!v) return;
        const p = $(".rl-play", sl);
        if (v.paused) { held = false; v.play().catch(() => {}); p.hidden = true; } else { v.pause(); p.hidden = false; }
      }, 260);
    };
    if (v) {
      const bar = $(".rl-prog i", sl);
      v.onloadedmetadata = () => v.classList.toggle("fill", v.videoHeight / v.videoWidth >= 1.5);
      v.ontimeupdate = () => { if (v.duration) bar.style.width = (100 * v.currentTime / v.duration) + "%"; };
      $(".rl-prog", sl).onclick = e => { const b = e.currentTarget.getBoundingClientRect(); if (v.duration) v.currentTime = v.duration * (e.clientX - b.left) / b.width; };
    }
    const cov = $(".rl-cover", sl);
    if (cov) {
      $("[data-reveal]", cov).onclick = () => { shownViol.add(r.id); buzz(); cov.classList.add("bye"); setTimeout(() => cov.remove(), 260); if (n === cur) playCur(); };
      $("[data-always]", cov).onclick = () => { P.set("showviol", true); $$(".rl-cover", scroller).forEach(x => x.remove()); toast("Plus d'avertissement. Réglable dans Moi."); if (n === cur) playCur(); };
    }
    const com = $("[data-com]", sl);
    com.onclick = () => commentsSheet(r.id, k => { r.comments = k; $("span", com).textContent = count(k); });
    $("[data-share]", sl).onclick = () => shareReport(r.id);
    $("[data-more]", sl).onclick = () => moreSheet(r);
    $("[data-details]", sl).onclick = () => detailsSheet(r);
    $("[data-prof]", sl).onclick = () => profileSheet(r);
    const so = $("[data-sound]", sl);
    if (so) so.onclick = () => setSound(!reelsSound);
  });
  const onVis = () => { const v = vid(cur); if (!v) return; if (document.hidden) { if (!v.paused) { held = true; v.pause(); } } else if (held && sheetEl.hidden) { held = false; playCur(); } };
  document.addEventListener("visibilitychange", onVis);
  cleanup.push(() => { io.disconnect(); mo.disconnect(); clearTimeout(viewT); document.removeEventListener("visibilitychange", onVis); slides.forEach(sl => { const v = $("video", sl); if (v && v.getAttribute("src")) { v.pause(); v.removeAttribute("src"); v.load(); } }); });
  const start = Math.max(0, list.findIndex(r => r.id === reelsAt));
  if (start) scroller.scrollTop = start * scroller.clientHeight;
  activate(start);
}

async function listView() {
  const seq = ++feedSeq, alive = () => seq === feedSeq && location.hash.startsWith("#/fil");
  setView(`<div class="feedwait"><span class="spin big"></span><small>Chargement du fil…</small></div><div class="pad">${'<div class="skel" style="height:78px;margin-top:10px"></div>'.repeat(4)}</div>`);
  let d;
  try { [d] = await Promise.all([api("api/reports"), listSort === "near" ? askPos(4000) : null]); } catch (e) { if (alive()) { feedFail(e); $("#fretry").onclick = feedView; } return; }
  if (!alive()) return;
  const now = Date.now() / 1000;
  let items = d.reports.slice();
  if (feedFilter === "near") feedFilter = "all";
  if (feedFilter === "multi") items = items.filter(r => r.similar);
  if (feedFilter === "24h") items = items.filter(r => now - r.event_ts < 86400);
  if (feedFilter === "viol") items = items.filter(r => r.violence !== false);
  if (feedFilter === "normal") items = items.filter(r => r.violence === false);
  const SORTS = {recent: ["Plus récentes", (a, b) => b.event_ts - a.event_ts], near: ["Plus proches", (a, b) => (distTo(a) ?? 1e9) - (distTo(b) ?? 1e9)],
    likes: ["Plus soutenues", (a, b) => b.likes - a.likes || b.event_ts - a.event_ts], views: ["Plus vues", (a, b) => b.views - a.views || b.event_ts - a.event_ts]};
  if (!SORTS[listSort]) listSort = "recent";
  items.sort(SORTS[listSort][1]);
  const chip = (attr, k, label, on) => `<button class="chip ${on ? "on" : ""}" ${attr}="${k}">${label}</button>`;
  const row = r => { const km0 = distTo(r), viol = r.violence !== false; return `<a class="lrow" href="#/report/${r.id}">
      <div class="lthumb"><img loading="lazy" src="thumb/${r.id}" alt="">${r.duration ? `<span>${mmss(r.duration)}</span>` : ""}</div>
      <div class="linfo"><b>${esc(whereTxt(r))}</b>
        <span class="${viol ? "viol" : ""}">${viol ? "Violences" : "Vidéo normale"} · ${esc(INVOLVED[r.involved] || "")}</span>
        <span>${esc(ago(r.event_ts))}${km0 != null ? " · " + fmtDist(km0) : ""}</span>
        <span class="lstats">${ic("heart", "sm")}${fmtN(r.likes)} ${ic("chat", "sm")}${fmtN(r.comments)} ${ic("eye", "sm")}${fmtN(r.views)}</span></div></a>`; };
  setView(`<div class="pad"><div class="chips fit">${[["all", "Tout"], ["viol", "Violences"], ["normal", "Normales"], ["multi", "Multi-angles"], ["24h", "24 h"]].map(([k, l]) => chip("data-f", k, l, feedFilter === k)).join("")}</div>
      <div class="sortline"><span>${items.length} vidéo${items.length > 1 ? "s" : ""}</span><button class="sortbtn" id="sortbtn">Trier : <b>${SORTS[listSort][0]}</b>${ic("chev", "sm")}</button></div></div>
    <div id="lhead"></div>
    ${items.length ? `<div class="llist">${items.map(row).join("")}</div>` : `<div class="empty">${ic("video")}<h3>${d.reports.length ? "Rien pour ce filtre" : "Aucune vidéo pour l'instant"}</h3><p>${d.reports.length ? "Essayez un autre filtre." : "Les dossiers restent privés tant que leur auteur·rice ne choisit pas de les publier."}</p></div>`}`);
  friendsLive("#lhead");
  $$("[data-f]").forEach(b => b.onclick = () => { feedFilter = b.dataset.f; listView(); });
  $("#sortbtn").onclick = () => sheet(`<h3>Trier les vidéos</h3><div class="menu">${Object.entries(SORTS).map(([k, v]) => `<button data-sort="${k}" class="${listSort === k ? "on" : ""}">${ic(listSort === k ? "check" : {recent: "clock", near: "pin", likes: "heart", views: "eye"}[k])}<span>${v[0]}</span></button>`).join("")}</div>`, (pn, close) => {
    $$("[data-sort]", pn).forEach(b => b.onclick = async () => {
      if (b.dataset.sort === "near" && !userPos) { b.querySelector("span").textContent = "Position…"; await askPos(8000); if (!userPos) { close(); toast("Position indisponible.", "bad"); return; } }
      close(); listSort = b.dataset.sort; P.set("listsort", listSort); listView();
    });
  });
}

/* ---------- HOME: FILMER ---------- */
const shortDate = ts => {
  const d = new Date(ts * 1000), now = new Date(), hm2 = d.toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"});
  const days = Math.round((new Date(now.toDateString()) - new Date(d.toDateString())) / 864e5);
  return days === 0 ? `Aujourd'hui, ${hm2}` : days === 1 ? `Hier, ${hm2}` : `${d.toLocaleDateString("fr-FR", {day: "numeric", month: "short"})}, ${hm2}`;
};
function storLine(s) {
  if (!s || !s.limit) return "";
  const sz = x => x >= 2 ** 30 ? (x / 2 ** 30).toFixed(1).replace(".", ",") + " Go" : x >= 2 ** 20 ? Math.round(x / 2 ** 20) + " Mo" : x > 0 ? "< 1 Mo" : "0 Mo", pct = Math.min(100, s.used / s.limit * 100);
  return `<div class="storv${pct >= 90 ? " full" : ""}"><div><b>Stockage</b><span>${sz(s.used)} sur ${sz(s.limit)}</span></div><div class="sbar"><i style="width:${s.used ? Math.max(pct, 1.5).toFixed(1) : 0}%"></i></div><small>Seules les vidéos non publiées comptent.</small></div>`;
}
const vidCard = r => {
  const st = STATUS[r.status] || [r.status, ""], thumb = ["review", "published", "moderation", "rejected"].includes(r.status);
  const img = thumb ? `<img src="${r.blurred === false && r.pthumb ? "pthumb/" : "thumb/"}${r.id}" alt="" loading="lazy">` : r.pthumb && ["processing", "failed"].includes(r.status) ? `<img src="pthumb/${r.id}" alt="" loading="lazy">` : `<span class="ph">${ic(r.status === "failed" ? "alert" : "video")}</span>`;
  const safe = ["review", "processing"].includes(r.status);
  const cls = r.status === "published" ? "pub" : safe ? "ok" : ["failed", "awaiting_media", "rejected"].includes(r.status) ? "bad" : "";
  const lab = r.status === "published" ? "Public" : safe ? "À l'abri" : st[0];
  return `<a class="vc" href="#/report/${r.id}"><div class="vct">${img}<span class="vcs ${cls}">${safe ? '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 9.5 4.75 4.75 0 0 1 17.5 19z"/><rect x="8.3" y="11.7" width="5" height="4"/><path d="M13.3 13.1 16 11.9v3.2l-2.7-1.2z"/></svg>' : ""}${esc(lab)}</span>${r.duration ? `<span class="vcd">${mmss(r.duration)}</span>` : ""}</div>
    <div class="vcm"><b>${r.lat == null ? "Lieu à compléter" : esc(whereTxt(r))}</b><small>${esc(shortDate(r.event_ts))}</small></div></a>`;
};
const vidRow = r => {
  const st = STATUS[r.status] || [r.status, ""], thumb = ["review", "published", "moderation", "rejected"].includes(r.status);
  return `<a class="vrow" href="#/report/${r.id}">${thumb ? `<img src="${r.blurred === false && r.pthumb ? "pthumb/" : "thumb/"}${r.id}" alt="" loading="lazy">` : r.pthumb && ["processing", "failed"].includes(r.status) ? `<img src="pthumb/${r.id}" alt="" loading="lazy">` : `<span class="ph">${ic(r.status === "failed" ? "alert" : "video", "sm")}</span>`}
    <div><b>${r.lat == null ? "Lieu à compléter" : esc(whereTxt(r))}</b><span>${esc(shortDate(r.event_ts))}${r.duration ? " · " + mmss(r.duration) : ""}</span></div>
    ${["review", "processing"].includes(r.status) ? `<em class="up cl" title="${esc(st[0])}" aria-label="${esc(st[0])} : à l'abri sur le serveur"><svg class="ic cloudcam" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 9.5 4.75 4.75 0 0 1 17.5 19z"/><rect x="8.3" y="11.7" width="5" height="4"/><path d="M13.3 13.1 16 11.9v3.2l-2.7-1.2z"/></svg></em>` : `<em class="${r.status === "published" ? "pub" : r.status === "live" ? "up" : ["failed", "awaiting_media"].includes(r.status) ? "bad" : ""}">${st[0]}</em>`}${thumb ? `<button class="vdl" data-dl="${r.id}" data-v="media" aria-label="Télécharger">${ic("download")}</button>` : ""}</a>`;
};
function readiness() {
  const proche = P.get("proche", null);
  return [
    {k: "compte", ok: !!me, t: "Créer mon compte", d: me ? "Ce qui est filmé part dessus, à l'abri" : "Sans compte, la vidéo reste seulement sur ce téléphone", href: "#/register"},
    {k: "cam", ok: !!P.get("cam", false), t: "Autoriser caméra et micro", d: "Pour ne pas perdre 10 secondes le jour où ça compte", act: "cam"},
    {k: "fiches", ok: !!P.get("fiches", false), t: "Lire les 4 réflexes", d: "Contrôle, violences, blessure, garde à vue", href: "#/urgence"},
  ];
}
function procheSheet(after) {
  const p0 = P.get("proche", {name: "", phone: ""}) || {name: "", phone: ""};
  sheet(`<h3>${ic("users")} Proche de confiance</h3><p class="help" style="margin-bottom:6px">Quand vous filmez, un bouton lui envoie par SMS un lien privé vers votre vidéo. Il peut la regarder pendant qu'elle arrive et <b>en garder une copie</b>. Ce numéro reste sur ce téléphone : il n'est jamais envoyé à Témoin.</p>
    <div class="field"><label for="pn">Prénom ou surnom</label><input class="input" id="pn" maxlength="30" value="${esc(p0.name)}" placeholder="Maman, Sami…"></div>
    <div class="field"><label for="pp">Numéro (pour le SMS)</label><input class="input" id="pp" type="tel" inputmode="tel" maxlength="20" value="${esc(p0.phone)}" placeholder="06 12 34 56 78"></div>
    <button class="btn primary block" id="ps" style="margin-top:16px">${ic("check")}Enregistrer</button>
    ${p0.name ? `<button class="btn ghost block" id="pd">Retirer</button>` : ""}`, (p, close) => {
    $("#ps", p).onclick = () => {
      const name = $("#pn", p).value.trim(), phone = $("#pp", p).value.replace(/[^\d+]/g, "");
      if (!name) return toast("Indiquez un prénom.", "bad");
      if (phone && phone.replace(/\D/g, "").length < 8) return toast("Numéro incomplet.", "bad");
      P.set("proche", {name, phone}); close(); toast("Proche enregistré."); after && after();
    };
    const d = $("#pd", p); if (d) d.onclick = () => { P.set("proche", null); close(); after && after(); };
  });
}
async function testCam(after) {
  try {
    const s = await navigator.mediaDevices.getUserMedia({video: true, audio: true});
    s.getTracks().forEach(t => t.stop()); P.set("cam", true); toast("Caméra et micro prêts."); after && after();
  } catch { toast("Refusé : autorisez la caméra et le micro pour Témoin dans les réglages.", "bad"); }
}
// sends a private link to the trusted person (SMS if a number is saved, else the share sheet)
async function sendToProche(rid, live) {
  const j = await api(`api/reports/${rid}/share`, {});
  const url = location.origin + location.pathname.replace(/[^/]*$/, "") + j.path;
  const pr = P.get("proche", null);
  const msg = live ? `Je filme une intervention de police, je t'envoie la vidéo en direct (lien privé, ne le partage pas) : ${url}`
    : `Je t'envoie une vidéo d'une intervention de police que j'ai filmée, pour que tu en gardes une copie (lien privé, ne le partage pas) : ${url}`;
  if (pr && pr.phone) { location.href = `sms:${pr.phone}?body=${encodeURIComponent(msg)}`; return "sms"; }
  try {
    if (NATIVE) NATIVE.share("Prévenir un proche", msg);
    else if (navigator.share) await navigator.share({title: "Témoin", text: msg});
    else { await copyText(msg); toast("Lien copié : collez-le dans un message."); }
  } catch {}
  return "share";
}
const dossierCard = r => {
  const st = STATUS[r.status] || [r.status, ""];
  const hasThumb = ["review", "published", "moderation", "rejected"].includes(r.status);
  const sub = r.status === "published" ? "" : r.status === "review" ? (r.text && r.lat != null ? "" : "Infos à compléter") : r.status === "awaiting_media" ? "Envoi interrompu · touchez pour reprendre"
    : r.status === "failed" ? esc(r.fail_reason || "Traitement échoué") : r.status === "moderation" ? "Un humain vérifie avant la mise en ligne" : r.status === "rejected" ? "Non publiée après vérification" : r.status === "live" ? "En cours d'envoi" : "";
  return `<a class="post" href="#/report/${r.id}">
    <div class="thumb">${hasThumb ? `<img loading="lazy" src="thumb/${r.id}" alt="">` : `<div style="position:absolute;inset:0;display:grid;place-items:center;color:var(--mut)">${ic(r.status === "failed" ? "alert" : "video", "lg")}</div>`}
      <div class="badges"><span class="ov ${r.status === "published" ? "" : r.status === "live" ? "rec" : ""}">${ic(r.status === "published" ? "eye" : "lock")}${st[0]}</span><span></span></div>
      ${r.kind === "video" && r.duration ? `<div class="badges bottom"><span></span><span class="ov">${ic("video")}${mmss(r.duration)}</span></div>` : ""}</div>
    <div class="meta"><div class="ttl">${r.lat == null ? "Lieu à compléter" : esc(whereTxt(r))}</div><div class="sub">${cap(full(r.event_ts))}</div>
      ${r.status === "published" ? statsHtml(r) : sub ? `<div class="sub dim">${sub}</div>` : ""}</div></a>`;
};
// "demain" / "aujourd'hui" around the 19th, then a neutral wording
function quand() { const n = new Date(); return n >= RDV_END ? "à la prochaine manif" : n >= RDV ? "aujourd'hui" : (RDV - n) < 864e5 * 1.6 ? "demain" : "le 19 décembre"; }
const SHARE_MSG = "Tu vas en manif ? Filme, et garde tes vidéos en sécurité. Prends connaissance de tes droits.\n\nTémoin, c'est simple :\n📹 Tu filmes depuis l'appli. La vidéo part au fur et à mesure, donc elle n'est pas perdue si ton téléphone est cassé ou confisqué.\n🔒 Tes vidéos restent privées. C'est toi qui décides si tu les publies.\n🙈 Si tu publies, les visages sont floutés.\n⚖️ Une checklist des bons réflexes et de tes droits, à lire en 5 minutes.\n\nCe qu'on ne fait pas : on ne garde pas ton adresse email, on ne vend rien, on ne publie rien sans toi.\n\n💻 Code ouvert, vérifie-le : github.com/gelimorto2/temoin\n\n👉 https://temoin.eu, ou sur Telegram : @temoinsbot\n📅 Rejoins-nous le 19 décembre.\n\n🙏 Envoie-le à 2 potes qui y vont. Faites tourner 🥎";
async function copyMsg(MSG = shareMsg()) {
  try { await copyText(MSG); }
  catch {   // some in-app browsers refuse the clipboard API: old-style copy
    const t = document.createElement("textarea"); t.value = MSG; t.style.cssText = "position:fixed;opacity:0"; document.body.appendChild(t);
    t.select(); try { document.execCommand("copy"); } catch {} t.remove();
  }
  toast("Message copié : collez-le dans Instagram, Signal, Snapchat…");
}
// Inside Telegram the system share menu does not exist: offer every app ourselves
// personal link: people who sign up with it count for you (rank, and your videos are blurred sooner)
const myLink = () => me && me.ref ? `https://temoin.eu/r/${me.ref}` : "https://temoin.eu";
const shareMsg = () => SHARE_MSG.replace("👉 https://temoin.eu", "👉 " + myLink());
const RANKS = [[0, "Témoin"], [1, "Relais"], [3, "Porte-voix"], [5, "Éclaireur·se"], [10, "Ambassadeur·rice"]];
const rankOf = n => { let r = RANKS[0], nx = null; for (const x of RANKS) { if (n >= x[0]) r = x; else { nx = x; break; } } return {name: r[1], next: nx}; };
let _qrLib;
function qrLib() { return _qrLib || (_qrLib = new Promise((ok, no) => { const sc = document.createElement("script"); sc.src = "qrcode.min.js"; sc.onload = () => ok(window.qrcode); sc.onerror = no; document.head.appendChild(sc); })); }
async function qrInto(img, url) { try { const Q = await qrLib(), q = Q(0, "M"); q.addData(url); q.make(); img.src = q.createDataURL(8, 0); } catch {} }
function inviteInfo() {
  const n = (me && me.invites) || 0, rk = rankOf(n), step = Math.round(((me && me.ref_step) || 120) / 60), mx = (me && me.ref_max) || 10;
  sheet(`<h3>${ic("heart")} Vos invitations</h3>
    <div class="rkme"><span class="rkname">${esc(rk.name)}</span><span><b>${n}</b> personne${n > 1 ? "s" : ""} inscrite${n > 1 ? "s" : ""} avec votre lien</span></div>
    ${rk.next ? `<p class="help" style="margin:8px 0 0">Encore <b>${rk.next[0] - n}</b> pour devenir <b>${esc(rk.next[1])}</b>.</p>` : ""}
    <div class="rkperk">${ic("spark")}<span><b>Vos vidéos passent avant.</b> Chaque personne inscrite avec votre lien fait passer vos vidéos <b>${step} min plus tôt</b> dans la file de floutage, jusqu'à ${step * mx} min. Vous en êtes à <b>${step * Math.min(n, mx)} min</b>.</span></div>
    <ol class="rklist">${RANKS.map(([k, t]) => `<li class="${t === rk.name ? "on" : n >= k ? "done" : ""}"><b>${esc(t)}</b><span>${k ? k + " invité" + (k > 1 ? "s" : "") : "Au départ"}</span></li>`).join("")}</ol>
    <p class="help" style="margin:10px 0 4px">Votre lien perso :</p>
    <div class="rklink"><code>${esc(myLink().replace("https://", ""))}</code><button class="btn" id="rkcp">${ic("copy", "sm")}Copier</button></div>
    <p class="help" style="margin:8px 0 0">Seules comptent les personnes qui créent leur compte avec ce lien. On garde juste le nombre, jamais qui.</p>
    <button class="btn primary block" id="rkgo" style="margin-top:14px">${ic("heart", "sm")}Inviter</button>`,
    (pn, close) => { $("#rkcp", pn).onclick = async () => { try { await copyText(myLink()); toast("Lien copié."); } catch {} };
      $("#rkgo", pn).onclick = () => { close(); setTimeout(qrSheet, 250); }; });
}
async function shareTemoin(MSG = shareMsg()) {
  const W = window.Telegram && window.Telegram.WebApp, inTG = !!(W && W.initData);
  if (!inTG) {
    try { if (navigator.share) return await navigator.share({text: MSG}); } catch (e) { if (e && e.name === "AbortError") return; }
    return copyMsg(MSG);
  }
  const ext = url => { try { W.openLink(url); } catch { window.open(url, "_blank"); } };
  sheet(`<h3>${ic("share")} Partager Témoin</h3>
    <div class="menu">
      <button data-sh="tg">${ic("send")}<span>Telegram</span></button>
      <button data-sh="wa">${ic("chat")}<span>WhatsApp</span></button>
      ${navigator.share ? `<button data-sh="os">${ic("more")}<span>Autres applis</span></button>` : ""}
      <button data-sh="copy">${ic("copy")}<span>Copier le message (Instagram, Signal, Snapchat…)</span></button>
    </div>`, (pn, close) => $$("[data-sh]", pn).forEach(b => b.onclick = async () => {
      const k = b.dataset.sh; close();
      if (k === "tg") W.openTelegramLink("https://t.me/share/url?url=" + encodeURIComponent(MSG));
      else if (k === "wa") ext("https://wa.me/?text=" + encodeURIComponent(MSG));
      else if (k === "os") { try { await navigator.share({text: MSG}); } catch {} }
      else copyMsg(MSG);
    }));
}
function inviteOnce(key, title, text, msg, label = "Inviter 2 potes") {
  if (P.get(key, false)) return;
  setTimeout(() => {
    if (!$("#sheet").hidden) return;   // another card is open: try again another time
    P.set(key, true);
    sheet(`<h3>${ic("heart")} ${esc(title)}</h3><p class="help" style="font-size:15px;margin:6px 0 16px">${esc(text)}</p>
      <button class="btn primary block" id="invgo">${ic("share", "sm")}${esc(label)}</button>
      <button class="btn ghost block" id="invno" style="margin-top:8px">Plus tard</button>`,
      (pn, close) => { $("#invno", pn).onclick = close; $("#invgo", pn).onclick = () => { close(); shareTemoin(msg); }; });
  }, 1100);
}
function qrSheet() {
  sheet(`<h3>${ic("share")} Invite 2 potes qui y vont</h3><p class="help" style="margin:4px 0 12px">À côté de vous ? Montrez ce code : leur appareil photo ouvre temoin.eu.</p>
    <button class="qrbig" id="qrfull" aria-label="Agrandir le QR code"><img id="qrimg" src="qr-temoin.svg" alt="QR code vers votre lien Témoin"></button>
    <p style="text-align:center;font-family:var(--hd);font-size:22px;font-weight:700;margin:10px 0 2px">${esc(myLink().replace("https://", ""))}</p>
    ${me ? `<button class="rkline" id="qrinfo">${ic("spark", "sm")}<span>Vos vidéos passent avant : ${(me.invites || 0)} invité${(me.invites || 0) > 1 ? "s" : ""} · ${esc(rankOf(me.invites || 0).name)}</span>${ic("chev", "sm")}</button>` : ""}
    <button class="btn primary block" id="qrsh" style="margin-top:10px">${ic("send", "sm")}Envoyer le lien</button>`,
    (pn, close) => { $("#qrsh", pn).onclick = () => { close(); shareTemoin(); };
      if (me && me.ref) qrInto($("#qrimg", pn), myLink());
      const qi = $("#qrinfo", pn); if (qi) qi.onclick = () => { close(); setTimeout(inviteInfo, 250); };
      $("#qrfull", pn).onclick = () => {   // full screen, white, brighter to scan
        const f = document.createElement("div"); f.className = "qrfs"; f.innerHTML = `<img src="${esc($("#qrimg", pn).src)}" alt="QR code vers votre lien Témoin"><b>${esc(myLink().replace("https://", ""))}</b><small>Touchez pour fermer</small>`;
        f.onclick = () => f.remove(); document.body.appendChild(f); }; });
}
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("#qrrow")) qrSheet(); });
const RDV = new Date(2026, 11, 19), RDV_END = new Date(2026, 11, 20);
function rdvText() {
  const now = new Date();
  if (now >= RDV) return "C'est aujourd'hui. Gardez Témoin ouvert : carte, signalements et alertes en direct.";
  const m = Math.max(1, Math.round((RDV - now) / 60000)), h = Math.floor(m / 60);
  return `Dans ${h ? h + " h " : ""}${m % 60} min. Préparez-vous : batterie chargée, une zone suivie, les alertes activées.`;
}
const rdvCard = () => new Date() < RDV_END ? `<div class="rdv19 slim"><b>Rendez-vous le 19 décembre</b><span id="rdvt">${rdvText()}</span></div>` : "";
const GOALS = [200, 500, 1000, 2500, 5000];
function growBanner(n) {
  const goal = GOALS.find(g => (n || 0) < g) || GOALS[GOALS.length - 1], C = 213.63;
  const ring = n == null ? "" : `<div class="gring"><svg viewBox="0 0 80 80" aria-hidden="true"><circle class="rb" cx="40" cy="40" r="34"/><circle class="rf" id="gfill" cx="40" cy="40" r="34" stroke-dasharray="${C}" stroke-dashoffset="${C}" data-off="${(C * (1 - Math.min(n / goal, 1))).toFixed(1)}"/></svg><b>${n}</b></div>`;
  return `<div class="growban">${ring}<div class="gt"><b>Objectif : ${goal} témoins</b><span>On a bossé dur. Petite faveur : invitez 2 potes.</span></div>
    <div class="ginv"><button class="hb share inv" id="rdvsh" type="button" aria-label="Inviter ses amis">${ic("heart")}<span>Inviter</span></button>${me ? `<button class="ginfo" id="ginfo" type="button" aria-label="Vos invitations, votre rang et vos avantages">i</button>` : ""}</div></div>`;
}
async function home() {
  if (!P.get("onb2", false)) return location.hash = "#/bienvenue";
  setTop(`<h1>Filmer</h1>${me ? `<a class="iconbtn ib hbell" href="#/amis" id="hamis" aria-label="Amis : ajouter un ami">${ic("users")}<i class="badge" id="hamisb" hidden></i></a><a class="iconbtn ib hbell2" href="#/inbox" aria-label="Alertes et messages">${ic("bell")}<i class="badge" data-badge ${unread ? "" : "hidden"}>${unread > 9 ? "9+" : unread || ""}</i></a>` : ""}<a class="iconbtn ghtop" href="https://github.com/gelimorto2/temoin" target="_blank" rel="noopener" aria-label="Code ouvert sur GitHub" title="Code ouvert : vérifie-le sur GitHub"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .3a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6v-2c-3.3.7-4-1.6-4-1.6-.6-1.4-1.4-1.8-1.4-1.8-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.8 1.3 3.5 1 0-.8.4-1.3.7-1.6-2.7-.3-5.5-1.3-5.5-5.9 0-1.3.5-2.4 1.2-3.2 0-.4-.5-1.6.1-3.2 0 0 1-.3 3.3 1.2a11.5 11.5 0 0 1 6 0c2.3-1.5 3.3-1.2 3.3-1.2.6 1.6.2 2.8.1 3.2.8.8 1.2 1.9 1.2 3.2 0 4.6-2.8 5.6-5.5 5.9.4.4.8 1.1.8 2.2v3.3c0 .3.2.7.8.6A12 12 0 0 0 12 .3"/></svg></a>`);
  const live = canLive(), pr = P.get("proche", null);
  let mine = [];
  let allv = [], stor = null;
  if (me) try { allv = (await api("api/mine")).reports; mine = allv; } catch {}
  let comm = null;
  if (me && allv.length) try { stor = (await api("api/me")).storage || null; } catch {}
  if (me) try { comm = (await api("api/community")).n; } catch {}
  setView(`<div class="pane" id="paneA">${me ? growBanner(comm) : rdvCard()}<div class="hrec">
      <div class="hbtns">
        <div class="hrow">
          <a class="hb cam big" href="${live ? "#/live" : "#/new"}" aria-label="Filmer"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 19a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 18 9.5 4.75 4.75 0 0 1 17.5 19z"/><rect x="8.3" y="11.7" width="5" height="4" fill="currentColor"/><path d="M13.3 13.1 16 11.9v3.2l-2.7-1.2z" fill="currentColor"/></svg><span>Filmer</span></a>
        </div>
        <div class="hrow hshare">
          <label class="hb wide" for="hfile" id="hadd" aria-label="Ajouter une vidéo déjà filmée"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M4 15v5h16v-5"/></svg><span>Ajouter une vidéo</span><input type="file" id="hfile" accept="video/*,image/*" class="sr"></label>
        </div>
        <div class="hsep" role="separator"></div>
        <div class="hrow sm">
          <a class="hb sos" href="#/urgence" aria-label="Urgence">${ic("sos")}<span>SOS</span></a>
          <button class="hb" id="hsig" aria-label="Signaler sur la carte">${ic("pin")}<span>Signaler</span></button>
        </div>
        <div class="hrow sm hshare">
          <a class="hb" href="#/zones" aria-label="Alertes">${ic("bell")}<span>Alertes</span></a>
          <a class="hb pol" href="#/outils" aria-label="Police : vos droits et numéros utiles">${ic("scale")}<span>Police ?</span></a>
        </div>
        <div class="hrow sm hshare">
          ${!(window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.initData) && AUTH.bot ? `<a class="hb tgb" href="https://t.me/${esc(AUTH.bot)}" target="_blank" rel="noopener" aria-label="Ouvrir Témoin dans Telegram"><svg class="ic" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M21.4 3.6 2.9 10.7c-1.3.5-1.3 1.2-.2 1.5l4.7 1.5 1.8 5.6c.2.6.4.8.9.8.4 0 .6-.2.9-.4l2.3-2.2 4.7 3.5c.9.5 1.5.2 1.7-.8l3.1-14.6c.3-1.3-.5-1.9-1.4-1.5zM8.5 13.2l9.9-6.2c.5-.3.9-.1.5.2l-8.1 7.3-.3 3.4z"/></svg><span>Telegram</span></a>` : ""}
        </div>
      </div>
      ${mine.length ? `<button class="vsw" id="vgo" type="button">Vos vidéos ${ic("chev", "vdc")}</button>` : ""}
      ${!live || !me ? `<p>${!live ? "Le direct a besoin de l'appli Témoin. Ici, ajoutez une vidéo déjà filmée."
        : "Filmez maintenant, partez après."}</p>` : ""}
      ${live && !me ? `<a class="warnbox" href="#/login"><b>Non connecté·e</b><span>Sans compte, la vidéo reste sur ce téléphone et n'est pas sauvegardée.</span><u>Se connecter</u></a>` : ""}
    </div></div>
    ${mine.length ? `<div class="pane" id="paneB" hidden><button class="vsw up" id="vback" type="button">${ic("chev", "vdc")} Filmer</button><div class="myvh"><h2>Mes vidéos</h2><span>${allv.length} à l'abri${allv.filter(r => r.status === "published").length ? ` · ${allv.filter(r => r.status === "published").length} publique${allv.filter(r => r.status === "published").length > 1 ? "s" : ""}` : ""}</span></div>${storLine(stor)}<div class="myvbar"><div class="myvmode" id="myvmode" role="group" aria-label="Affichage des vidéos"><button type="button" data-vm="grid">${ic("layers", "sm")}Grille</button><button type="button" data-vm="list">${ic("doc", "sm")}Liste</button></div><span class="myvn">${mine.length} vidéo${mine.length > 1 ? "s" : ""}</span></div><div id="myv"></div></div>` : ""}`);
  const paintMy = () => {   // grid (big thumbnails) or list (one row per video), remembered
    const box = $("#myv"); if (!box) return;
    const m = P.get("myvmode", "grid") === "list" ? "list" : "grid";
    box.className = m === "list" ? "vlist myvl" : "myvg";
    box.innerHTML = mine.map(m === "list" ? vidRow : vidCard).join("");
    $$("#myvmode [data-vm]").forEach(b => { b.classList.toggle("on", b.dataset.vm === m); b.setAttribute("aria-pressed", b.dataset.vm === m); });
  };
  $$("#myvmode [data-vm]").forEach(b => b.onclick = () => { P.set("myvmode", b.dataset.vm); buzz(); paintMy(); });
  paintMy();
  if (mine.length) {
    const A = $("#paneA"), B = $("#paneB");
    let busy = false;
    const show = b => {
      if (busy || b === A.hidden) return;
      const out = b ? A : B, inn = b ? B : A, d = b ? 1 : -1;
      view.scrollTop = 0;
      if (matchMedia("(prefers-reduced-motion: reduce)").matches || !out.animate) { out.hidden = true; inn.hidden = false; return; }
      busy = true;
      const prev = view.style.position; view.style.position = "relative";
      out.style.cssText = "position:absolute;left:0;right:0;top:0;pointer-events:none";
      inn.hidden = false;
      const o = out.animate([{transform: "none", opacity: 1}, {transform: `translateY(${-d * 44}px)`, opacity: 0}], {duration: 150, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards"});
      const i = inn.animate([{transform: `translateY(${d * 44}px)`, opacity: 0}, {transform: "none", opacity: 1}], {duration: 320, delay: 110, easing: "cubic-bezier(.16,1,.3,1)", fill: "backwards"});
      i.onfinish = () => { out.hidden = true; out.style.cssText = ""; o.cancel(); view.style.position = prev; busy = false; };
    };
    $("#vgo").onclick = () => show(true); $("#vback").onclick = () => show(false);
    let y0 = null, x0 = 0;
    const ts = e => { if (e.touches.length === 1) { y0 = e.touches[0].clientY; x0 = e.touches[0].clientX; } else y0 = null; };
    const te = e => {
      if (y0 === null) return;
      const t = e.changedTouches[0], dy = t.clientY - y0, dx = t.clientX - x0; y0 = null;
      if (Math.abs(dy) < 70 || Math.abs(dy) < Math.abs(dx) * 1.5) return;
      if (dy < 0 && !A.hidden && view.scrollTop + view.clientHeight >= view.scrollHeight - 4) show(true);
      else if (dy > 0 && !B.hidden && view.scrollTop <= 0) show(false);
    };
    view.addEventListener("touchstart", ts, {passive: true}); view.addEventListener("touchend", te, {passive: true});
    cleanup.push(() => { view.removeEventListener("touchstart", ts); view.removeEventListener("touchend", te); });
  }
  { const gf = $("#gfill"); if (gf) setTimeout(() => { gf.style.strokeDashoffset = gf.dataset.off; }, 250); }
  if (me) {
    api("api/friends").then(fr => {
      const k = fr.friends.filter(x => x.incoming).length, b = $("#hamisb"); if (b && k) { b.textContent = k > 9 ? "9+" : k; b.hidden = false; }
    }).catch(() => {});
  }
  $("#hsig").onclick = () => openSignal(() => { location.hash = "#/map"; });
  const hf = $("#hfile");
  if (hf) hf.onchange = async e => {
    const f = e.target.files[0]; hf.value = "";
    if (!f) return;
    if (!me) return (location.hash = "#/new");
    if (f.size > 150 * 1024 * 1024) return toast("Fichier trop lourd (150 Mo max).", "bad");
    const add = $("#hadd"); if (add) { add.classList.add("busy"); $("span", add).textContent = "Envoi…"; }
    const d = {file: f, url: null, dur: null};
    if (f.type.startsWith("video")) d.dur = await new Promise(res => {   // the length, read from the file itself (2.5 s at most)
      const v = document.createElement("video"), u = URL.createObjectURL(f);
      const fin = x => { clearTimeout(tm); URL.revokeObjectURL(u); res(x); }, tm = setTimeout(() => fin(null), 2500);
      v.preload = "metadata"; v.src = u;
      v.onloadedmetadata = () => fin(isFinite(v.duration) ? v.duration : null); v.onerror = () => fin(null);
    });
    quickSend(d, f);
  };
  if (window.__go === "signaler") { window.__go = ""; setTimeout(() => $("#hsig") && $("#hsig").click(), 400); }
  const rs = $("#rdvsh"); if (rs) rs.onclick = () => qrSheet();
  const gi = $("#ginfo"); if (gi) gi.onclick = () => inviteInfo();
  if ($("#rdvt")) {
    const rt = setInterval(() => { const e = $("#rdvt"); if (!e) return clearInterval(rt); e.textContent = rdvText(); }, 30000);
    cleanup.push(() => clearInterval(rt));
  }
  if (mine.length) inviteOnce("inv_vid", "Votre vidéo est à l'abri", `Plus il y a d'angles, plus les images sont solides. Envoyez Témoin à 2 potes qui y vont ${quand()}.`);

}
function welcome(step = 0) {
  setTop("");
  const S = [
    ["rec", "Filmez. C'est à l'abri.", "La vidéo part sur le serveur pendant que vous filmez. Si on vous prend le téléphone, ce qui est parti est gardé.",
      `<div class="ov-sync"><div class="ovr"><span class="ovdot"></span><b>Téléphone</b><em id="ohtc">00:00:00</em></div><div class="ovarr">${ic("chev", "vdc")}</div><div class="ovr ok">${ic("check", "sm")}<b>Serveur</b><em id="ohsv">00:00:00</em></div></div>`],
    ["lock", "Rien n'est publié sans vous", "Vos vidéos sont privées. Si vous choisissez de publier, les visages sont floutés.",
      `<div class="ov-steps"><span class="on">${ic("lock", "sm")}Privée</span><i></i><span>${ic("blur", "sm")}Floutée</span><i></i><span>${ic("eye", "sm")}Publiée si vous voulez</span></div>`],
    ["sos", "Prévenez, soyez prévenu·e", "SOS en cas d'urgence, Signaler pour prévenir les autres témoins, Alertes quand ça bouge près de vous.",
      `<div class="ov-btns"><span class="s">${ic("sos", "sm")}SOS</span><span>${ic("pin", "sm")}Signaler</span><span>${ic("bell", "sm")}Alertes</span></div>`],
    ["scale", "Vos droits en 5 minutes", "Juste après, une checklist : avant, pendant et après la manif.",
      `<div class="ov-rights"><span>${ic("check", "sm")}Filmer est permis</span><span>${ic("check", "sm")}Le droit de se taire</span><span>${ic("check", "sm")}Avocat, médecin, un proche</span></div>`],
    ["users", "Suivez-nous", "On publie les infos utiles avant et pendant les manifs : droits, alertes, nouveautés. Un abonnement, et vous ne ratez rien.",
      `<div class="ov-ig"><span class="igi"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.3" cy="6.7" r="1" fill="currentColor" stroke="none"/></svg></span><div><b>@temoinapp</b><small>Instagram · Témoin</small></div><a class="igf" href="https://instagram.com/temoinapp" target="_blank" rel="noopener">Suivre</a></div>`],
    ["home", "Gardez Témoin sous la main", "Touchez les trois points ⋮ en haut à droite de Témoin, puis « Ajouter à l'écran d'accueil ». Témoin s'ouvrira en un geste, comme une appli.", ""],
  ];
  const [i, t, txt, vis] = S[step];
  setView(`<div class="onb">
      <div class="onbhead"><div class="onbdots">${S.map((_, k) => `<i class="${k === step ? "on" : ""}"></i>`).join("")}</div>${themeSeg()}</div>
      ${step === 0 ? `<span class="onbkick">Bienvenue sur Témoin</span>` : ""}${vis ? `<div class="onbvis" aria-hidden="true">${vis}</div>` : `<div class="onbic ani a-${i}" aria-hidden="true">${ic(i, "lg")}</div>`}<h2>${t}</h2><p>${txt}</p>
      <div class="onbbot">${step < S.length - 1 ? `<button class="btn primary block" id="nx">Suivant</button><button class="btn ghost block" id="skip">Passer</button>`
        : `${A2HS_OK ? `<button class="btn block" id="a2hs">${ic("plus", "sm")}Ajouter à l'écran d'accueil</button>` : ""}${me ? `<a class="btn primary block" id="go" href="#/">C'est parti</a>`
        : `<a class="btn primary block" id="go" href="#/login">Se connecter avec Telegram</a>`}`}</div></div>`, {focus: true});
  wireTheme();
  const tc = $("#ohtc"), sv = $("#ohsv");
  if (tc) {   // demo: the timecode runs, the server side follows in 3 s chunks (like the real live upload)
    const f = n => `00:${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
    let n = 0;
    const tm = setInterval(() => {
      if (!tc.isConnected) return clearInterval(tm);
      n++; tc.textContent = f(n); sv.textContent = f(Math.floor(n / 3) * 3);
    }, 1000);
  }
  const nx = $("#nx"); if (nx) nx.onclick = () => welcome(step + 1);
  const sk = $("#skip"); if (sk) sk.onclick = () => welcome(S.length - 1);
  const ah = $("#a2hs"); if (ah) ah.onclick = () => { try { TGW.addToHomeScreen(); } catch {} };
  $$("#go,#go2,#later").forEach(a => a.onclick = () => { P.set("onb2", true); if (a.id !== "later") afterLogin = "#/"; });
}
async function dossiersView() {
  topBar({title: "Mes vidéos", back: true});
  if (!me) return setView(`<div class="hero">${ic("folder", "lg")}<h2>Vos dossiers, privés</h2><p>Chaque vidéo filmée avec Témoin devient un dossier que vous seul·e voyez : la vidéo, l'heure, le lieu, et l'aide pour vos démarches.</p>
      <a class="btn primary block" href="#/login">Se connecter avec Telegram</a></div>`);
  setView(`<div class="pad"><div class="skel" style="aspect-ratio:16/9;margin-top:8px"></div></div>`);
  const d = await api("api/mine");
  const pubd = d.reports.filter(r => r.status === "published").length;
  const inc = d.reports.filter(r => r.status === "awaiting_media"), rest = d.reports.filter(r => r.status !== "awaiting_media");
  let stor = "";
  try { const m = await api("api/me"); if (m.storage) { const gb = x => (x / 2 ** 30).toFixed(x >= 2 ** 30 ? 1 : 2).replace(".", ","); stor = `<div class="storline${m.storage.used >= m.storage.limit * 0.9 ? " full" : ""}"><span>Stockage des vidéos non publiées : ${gb(m.storage.used)} Go sur ${gb(m.storage.limit)} Go</span><div class="pbar"><i style="width:${Math.min(100, Math.round(100 * m.storage.used / m.storage.limit))}%"></i></div></div>`; } } catch {}
  setView(`${stor}<p class="lede">${d.reports.length ? `Privées sauf celles que vous publiez${pubd ? ` (${pubd} publiée${pubd > 1 ? "s" : ""})` : ""}.` : ""}</p>
    ${inc.length ? `<details class="acc incgrp" style="margin:0 16px 8px"><summary>${ic("alert")}${inc.length} envoi${inc.length > 1 ? "s" : ""} incomplet${inc.length > 1 ? "s" : ""}${ic("chev", "chev")}</summary>
        <div class="vlist">${inc.map(vidRow).join("")}</div>
        <button class="btn ghost block" id="incdel" style="color:var(--bad)">${ic("trash", "sm")}Supprimer ces envois</button></details>` : ""}
    ${rest.length ? `<div class="vlist">${rest.map(vidRow).join("")}</div>`
      : `<div class="empty" style="padding-top:20px">${ic("folder")}<h3>Aucun dossier</h3><p>Ce que vous filmez avec Témoin arrive ici, visible par vous seul·e.</p><a class="btn primary" href="${canLive() ? "#/live" : "#/new"}">${ic("rec", "sm")}Filmer</a></div>`}
    <div class="pad" style="margin:16px 0 26px"><a class="btn ghost block" href="#/new">${ic("plus")}Ajouter une vidéo déjà filmée</a></div>`);
  const idl = $("#incdel");
  if (idl) idl.onclick = async () => {
    if (!idl.dataset.sure) { idl.dataset.sure = 1; idl.innerHTML = `${ic("trash", "sm")}Confirmer : supprimer ${inc.length} envoi${inc.length > 1 ? "s" : ""}`; return; }
    idl.disabled = true;
    for (const r of inc) { try { await api(`api/reports/${r.id}/delete`, {}); } catch {} }
    toast("Envois supprimés."); dossiersView();
  };
}

/* ---------- MAP ---------- */
// OSM standard tiles, darkened with a CSS filter on the tile pane (no API key needed)
const TILE = () => L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  {maxZoom: 19, className: "dark-tiles", attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'});

function openSignal(done) {
  const pr = P.get("proche", null);
  if (hasGeo()) getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; }, () => {}, {timeout: 8000, maximumAge: 30000, enableHighAccuracy: true});
  buzz(true);
  let kind = "";
  sheet(`<h3 class="sos-h">${ic("pin")} Que se passe-t-il ?</h3>
    <p class="help" style="margin-bottom:12px">Touchez ce que vous voyez. Un point anonyme apparaît sur la carte pour les autres témoins pendant ${SIGNAL_MIN} min, puis il disparaît.</p>
    ${sigChips()}
    <button class="btn primary block" id="sigok" disabled>Choisissez ce que vous signalez</button>
    <a class="btn block sos-112" href="tel:112">${ic("phone", "sm")}Appeler le 112</a>
    <button class="btn ghost block" id="sosno">Annuler</button>`, (panel, close) => {
    $("#sosno", panel).onclick = close;
    const ok = $("#sigok", panel);
    const reset = () => { ok.disabled = false; ok.innerHTML = `${sgIc(kind, "sm")}Signaler : ${SIGNALS[kind]}`; };
    $$(".sigk .chip", panel).forEach(b => b.onclick = () => {
      kind = b.dataset.k; $$(".sigk .chip", panel).forEach(x => x.classList.toggle("on", x === b));
      reset();
    });
    ok.onclick = async () => {
      if (!kind) return;
      ok.disabled = true; ok.innerHTML = '<span class="spin"></span>';
      let pos = userPos;
      if (hasGeo()) pos = await new Promise(res => { const t = setTimeout(() => res(userPos), 4000); getPos(p => { clearTimeout(t); userPos = [p.coords.latitude, p.coords.longitude]; res(userPos); }, () => { clearTimeout(t); res(userPos); }, {timeout: 4000, maximumAge: 30000, enableHighAccuracy: true}); });
      if (!pos) { toast("Position inconnue : activez la localisation pour signaler.", "bad"); reset(); return; }
      try { await api("api/signal", {kind, lat: pos[0], lon: pos[1]}, 8000); toast(`Signalé sur la carte pendant ${SIGNAL_MIN} min.`); }
      catch (e) { toast(e.message, "bad"); reset(); return; }
      const sms = $("#sigsms", panel) && $("#sigsms", panel).checked;
      if (sms && pr) {
        const msg = `SIGNALEMENT (${SIGNALS[kind]}) : je suis sur place. Ma position : https://maps.google.com/?q=${pos[0].toFixed(5)},${pos[1].toFixed(5)}`;
        if (pr.phone) location.href = `sms:${pr.phone}?body=${encodeURIComponent(msg)}`;
        else if (navigator.share) navigator.share({text: msg}).catch(() => {});
        else { await copyText(msg); toast("Message copié."); }
      }
      close(); if (done) done(pos);
      inviteOnce("inv_sig", "Merci pour le signalement", `Une alerte ne sert que si quelqu'un la reçoit. Envoyez Témoin à 2 potes qui y vont ${quand()}.`);
    };
  });
}
async function mapView() {
  setTop("");
  const ranges = [[0, "Tout"], [7, "7 jours"], [30, "30 jours"]];
  setView(`<div id="map"></div>
    <div class="mapbar">
      <div class="seg"><button data-m="pts" class="${mapState.mode === "pts" ? "on" : ""}">${ic("dots", "sm")}Points</button><button data-m="heat" class="${mapState.mode === "heat" ? "on" : ""}">${ic("heat", "sm")}Chaleur</button></div>
      <button class="fbtn txt" id="range">${ic("clock", "sm")}<span>${ranges.find(r => r[0] === mapState.range)[1]}</span></button>
      <span style="flex:1"></span><button class="fbtn" id="loc" aria-label="Ma position">${ic("locate")}</button>
    </div>
    <div class="legend" id="legend" ${mapState.mode === "heat" ? "" : "hidden"}>Moins<i></i>Plus</div>
    <button class="mapsig" id="mapsig">${ic("pin")}<span>Signaler</span></button>
`, {flush: true, anim: false});
  const map = L.map("map", {zoomControl: false, attributionControl: true}).setView([46.6, 2.4], 6);
  cleanup.push(() => map.remove());
  TILE().addTo(map);
  let all = [];
  try { all = (await api("api/reports")).reports; } catch (e) { toast(e.message, "bad"); }
  if (!$("#map")) return;
  const cluster = L.markerClusterGroup({maxClusterRadius: 44, showCoverageOnHover: false,
    iconCreateFunction: c => L.divIcon({html: `<div class="mcl ${c.getAllChildMarkers().some(m => m.options.v) ? "v" : ""}">${c.getChildCount()}</div>`, className: "", iconSize: [40, 40]})});
  let heat = null;
  const pinIcon = L.divIcon({html: '<div class="mpin"></div>', className: "", iconSize: [18, 18]});
  const pinIconV = L.divIcon({html: '<div class="mpin v"></div>', className: "", iconSize: [18, 18]});
  function draw(fit) {
    const cut = mapState.range ? Date.now() / 1000 - mapState.range * 86400 : 0;
    const list = all.filter(r => r.event_ts >= cut);
    cluster.clearLayers();
    if (heat) map.removeLayer(heat);
    for (const r of list) L.marker([r.lat, r.lon], {icon: r.violence !== false ? pinIconV : pinIcon, v: r.violence !== false}).on("click", () => peek(r)).addTo(cluster);
    heat = L.heatLayer(list.map(r => [r.lat, r.lon, 0.55 + Math.min(r.similar, 4) * 0.12]),
      {radius: 30, blur: 24, minOpacity: .3, gradient: {0.25: "#5a4100", 0.55: "#ffc83d", 0.8: "#ff7a3d", 1: "#ff3d3d"}});
    if (mapState.mode === "heat") { map.removeLayer(cluster); heat.addTo(map); } else { cluster.addTo(map); }
    $("#legend").hidden = mapState.mode !== "heat";
    if (fit && list.length) map.fitBounds(list.map(r => [r.lat, r.lon]), {maxZoom: 12, padding: [60, 60]});
  }
  function peek(r) {
    sheet(`<a class="peek" href="#/report/${r.id}"><img src="thumb/${r.id}" alt=""><div style="flex:1;min-width:0">
      <b style="display:block;font-size:16px">${cap(ago(r.event_ts))}</b><div style="color:var(--fg2)">${esc(whereTxt(r))}</div>
      <div style="color:var(--mut);font-size:13.5px">${esc(INVOLVED[r.involved])}${r.similar ? ` · ${r.similar + 1} angles` : ""}</div>${statsHtml(r)}</div>${ic("chev")}</a>
      <div style="display:flex;gap:10px;margin-top:16px"><button class="act ${r.liked ? "on" : ""}" id="plike" style="flex:none;width:60px" aria-label="Soutenir">${ic("heart")}</button><a class="btn primary" style="flex:1" href="#/report/${r.id}">Voir la vidéo</a></div>`,
      p => { const b = $("#plike", p); b.onclick = () => toggleLike(r.id, b, j => { r.liked = j.liked; r.likes = j.likes; b.classList.toggle("on", j.liked); $(".stats", p).outerHTML = statsHtml(r); }); });
  }
  // quick reports from the camera screen: a pin each, gone after 1 h
  const sigLayer = L.layerGroup().addTo(map);
  let sigs = [], sigOff = 0;
  const sigNow = () => Date.now() / 1000 + sigOff;
  function drawSig() {
    sigLayer.clearLayers();
    for (const s of sigs) {
      const left = Math.ceil(s.created + SIGNAL_MIN * 60 - sigNow());
      if (left <= 0) continue;
      L.marker([s.lat, s.lon], {zIndexOffset: 1000, icon: L.divIcon({html: `<div class="sigpin${s.n > 1 ? " ok" : ""}"><i></i><b>${sgIc(s.kind, "sm")}${esc(SIGNALS[s.kind] || "Signalement")}${s.n > 1 ? ` · ${ic("check", "sm")}${s.n}` : ""}</b></div>`, className: "", iconSize: [0, 0]})})
        .on("click", () => sheet(`<h3 class="sos-h">${sgIc(s.kind)} ${esc(SIGNALS[s.kind] || "Signalement")}</h3><p class="help">Signalé il y a ${Math.max(1, Math.round((sigNow() - s.created) / 60))} min ${s.n > 1 ? `et <b>confirmé par ${s.n} personnes</b> sur place (à moins de 300 m)` : "par une personne sur place, pas encore confirmé"}. Le point disparaît dans ${Math.max(1, Math.ceil((s.created + SIGNAL_MIN * 60 - sigNow()) / 60))} min.</p>`)).addTo(sigLayer);
    }
  }
  async function loadSig() {
    try { const j = await api("api/signals"); sigs = j.signals; sigOff = j.now - Date.now() / 1000; drawSig(); } catch {}
  }
  loadSig();
  const sigT = setInterval(() => { if (!$("#map")) return clearInterval(sigT); loadSig(); }, 30000);
  cleanup.push(() => clearInterval(sigT));
  draw(true);
  $$("[data-m]").forEach(b => b.onclick = () => { mapState.mode = b.dataset.m; $$("[data-m]").forEach(x => x.classList.toggle("on", x === b)); draw(false); });
  $("#range").onclick = () => {
    const i = (ranges.findIndex(r => r[0] === mapState.range) + 1) % ranges.length;
    mapState.range = ranges[i][0]; $("#range span").textContent = ranges[i][1]; draw(false);
  };
  $("#mapsig").onclick = () => openSignal(pos => { loadSig(); map.setView(pos, Math.max(map.getZoom(), 14)); });
  $("#loc").onclick = () => hasGeo() ? getPosBtn($("#loc"), 
    p => { userPos = [p.coords.latitude, p.coords.longitude]; map.setView(userPos, 14); }, () => toast("Position refusée.", "bad"), {timeout: 8000}) : toast("Position indisponible.", "bad");
}

/* ---------- REPORT ---------- */
async function reportView(id) {
  topBar({title: "", back: true});
  setView(`<div class="skel" style="height:240px;border-radius:0"></div><div class="pad"><div class="skel" style="height:26px;width:60%;margin-top:18px"></div><div class="skel" style="height:16px;width:40%;margin-top:10px"></div></div>`);
  let r;
  try { r = await api("api/reports/" + id); }
  catch { return setView(`<div class="empty">${ic("alert")}<h3>Signalement introuvable</h3><p>Il a peut-être été supprimé ou masqué.</p><a class="btn" href="#/">Retour au fil</a></div>`); }
  if (location.hash.split("?")[0] !== "#/report/" + id) return;
  topBar({title: r.mine ? "Ma vidéo" : "Vidéo", back: true, actions: (r.mine && (DL_OK.includes(r.status) || r.original) ? `<button class="iconbtn" data-dl="${r.id}" data-v="${DL_OK.includes(r.status) ? "media" : "orig"}" aria-label="Télécharger">${ic("download")}</button>` : "") + (r.status === "published" || !r.mine ? `<button class="iconbtn" id="share" aria-label="Partager">${ic("share")}</button>` : "")});
  const ready = !r.mine || ["review", "published", "moderation", "rejected"].includes(r.status);
  const media = !ready && r.original && r.status === "processing" ? `<video class="media" controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline preload="metadata" src="original/${r.id}"${r.pthumb ? ` poster="pthumb/${r.id}"` : ""}></video>`
    : !ready && r.pthumb && ["processing", "failed"].includes(r.status) ? `<img class="media" src="pthumb/${r.id}" alt="">`
    : !ready ? `<div class="empty" style="padding:44px 20px">${ic(r.status === "failed" ? "alert" : "video")}<p style="margin:0">${r.status === "awaiting_media" ? "Vidéo pas encore envoyée" : r.status === "live" ? "Live en cours de réception" : r.status === "failed" ? "Traitement échoué" : "Floutage en cours…"}</p></div>`
    : r.mine && r.blurred === false && r.original
    ? (r.kind === "image" ? `<img class="media" src="original/${r.id}" alt="">` : `<video class="media" controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline preload="metadata" src="original/${r.id}"${r.pthumb ? ` poster="pthumb/${r.id}"` : ""}></video>`)
    : r.kind === "video"
    ? `<video class="media" controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline preload="metadata" src="media/${r.id}" poster="thumb/${r.id}"></video>`
    : `<img class="media" src="media/${r.id}" alt="">`;
  const angles = r.similar_reports.map(s => {
    const dt = Math.round((s.event_ts - r.event_ts) / 60), d = km(r.lat, r.lon, s.lat, s.lon);
    return `<a class="angle" href="#/report/${s.id}"><img loading="lazy" src="thumb/${s.id}" alt=""><b>${dt === 0 ? "Même moment" : (dt > 0 ? "+" : "−") + Math.abs(dt) + " min"}</b><small>à ${fmtDist(d)}</small></a>`;
  }).join("");
  const review = r.mine && r.status === "review";
  const BANNER = {processing: ["cloud", r.original ? "Vidéo à l'abri" : "Préparation…", r.original ? "L'original est sauvegardé sur le serveur. Une copie floutée se prépare, au cas où vous voudriez publier." : "Le floutage est en cours. Visible uniquement par vous."],
    moderation: ["users", r.appeal ? "Réanalyse demandée" : "En vérification par un humain", r.appeal ? "Un·e modérateur·rice regarde votre vidéo. Vous recevrez une alerte avec sa réponse." : "L'IA a eu un doute : un·e modérateur·rice regarde la vidéo avant de la mettre en ligne. Vous recevrez une alerte."],
    rejected: ["alert", r.offtopic ? "Votre vidéo n'est pas publiée" : "Non publiée", esc(r.mod_note || "Elle ne respecte pas les règles de publication.") + (r.offtopic ? " Si c'est une erreur, demandez une réanalyse : un modérateur regardera." : " Vous pouvez la supprimer.")],
    live: ["video", "Live en cours de réception", "S'il a été coupé (téléphone pris, plus de réseau), il sera terminé automatiquement au bout de 10 minutes. Ce qui a été reçu est sauvegardé."]};
  const bn = BANNER[r.status];
  const ownerBanner = r.mine && r.status !== "published" ? `<div class="owner ${review ? "priv" : ""}"><h3>${ic(bn ? bn[0] : review ? "lock" : "alert", "sm")}${bn ? bn[1] : review ? "Privé · visible par vous seul·e" : STATUS[r.status]?.[0] || r.status}</h3>
    <p>${bn ? bn[2] : r.status === "awaiting_media" ? "L'envoi a été interrompu. Re-choisissez le même fichier : il reprendra là où il s'est arrêté." : review ? (r.original ? "L'original non flouté est à l'abri sur le serveur pendant 7 jours : téléchargez-le si vous en avez besoin, ensuite seule la version floutée reste." : "La copie gardée est floutée : gardez l'original sur votre téléphone.") + " Vous pouvez l'envoyer à un proche, préparer une plainte, ou le publier." : r.status === "failed" ? esc(r.fail_reason || "Le traitement a échoué. Rien n'a été publié.") : "Visible uniquement par vous."}</p>
    ${r.status === "live" ? `<button class="btn primary block" id="lfin" style="margin-top:12px">${ic("check")}Terminer le live maintenant</button>` : ""}
    ${r.status === "rejected" && r.offtopic && !r.appeal ? `<button class="btn primary block" id="appeal" style="margin-top:12px">${ic("users")}Demander une réanalyse</button>` : ""}
    ${r.status === "failed" && r.original ? `<button class="btn primary block" id="retry" style="margin-top:12px">${ic("blur")}Relancer le floutage</button>` : ""}
    ${r.status === "awaiting_media" ? `<label class="btn primary block" style="margin-top:12px" for="resume">${ic("video")}Reprendre l'envoi</label><input type="file" id="resume" accept="video/*,image/*" class="sr">` : ""}</div>`
    : r.mine && r.witness_threads ? `<a class="owner" href="#/inbox" style="display:block" onclick="inboxTab='msgs'"><h3>${ic("users", "sm")}${r.witness_threads} témoin${r.witness_threads > 1 ? "s" : ""} vous ${r.witness_threads > 1 ? "ont" : "a"} écrit</h3><p>Touchez pour lire leurs messages.</p></a>` : "";
  if (r.mine) {
    const pubd = r.status === "published", mod = r.status === "moderation", rej = r.status === "rejected";
    const blurred = ready && !["failed", "awaiting_media", "live"].includes(r.status) && r.blurred !== false;
    const typeOk = r.violence != null;
    const infosOk = typeOk && r.lat != null && !!r.text && r.text.length >= 10;
    const steps = [["Filmée", r.status !== "awaiting_media", ""], ["Traitement", blurred, "proc"], ["Infos", infosOk, "infos"]];
    const cur = steps.findIndex(x => !x[1]);
    const notPub = ["rejected", "moderation"].includes(r.status);   // not published: only the last tick changes (yellow = waiting for a human, red cross = refused)
    const prog = pubd ? "" : `<ol class="vsteps">${steps.map(([t, ok, k], i) => `<li class="${ok || (notPub && i === steps.length - 1) ? "ok" + (notPub && i === steps.length - 1 ? (r.status === "rejected" ? " rej" : " warn") : "") : i === cur ? "now" : ""}${k ? " tap" : ""}" ${k ? `data-step="${k}" role="button" tabindex="0"` : ""}><i>${ok || (notPub && i === steps.length - 1) ? ic(notPub && i === steps.length - 1 ? (r.status === "rejected" ? "close" : "alert") : "check", "sm") : i + 1}</i><span>${t}</span>${k ? ic("chev", "sm") : ""}</li>`).join("")}</ol>`;
    const hasPlace = r.lat != null, hasText = !!r.text && r.text.length >= 10, aiDesc = !hasText && r.ai && r.ai.description;
    const todo = (ok, icon, t, sub, action) => `<li class="${ok ? "ok" : ""}"><i>${ic(ok ? "check" : icon, "sm")}</i><div><b>${t}</b><small>${sub}</small></div>${ok ? "" : action || ""}</li>`;
    const aiLine = !blurred ? "Après le floutage, une IA regarde la version floutée ; en cas de doute, un humain vérifie avant la mise en ligne."
      : r.ai_stale ? "La description a changé : l'IA revérifiera au moment de publier. En cas de doute, un humain regarde avant."
      : r.ai_verdict === "ok" ? "L'IA n'a rien vu de problématique : la vidéo sera en ligne tout de suite."
      : "Un·e modérateur·rice regardera la vidéo avant qu'elle soit en ligne.";
    const pubCard = review ? `<section class="pubcard">
        <h3>Publier la vidéo</h3>
        
        <p class="ailine">${ic("spark", "sm")}<span>${aiLine}</span></p>
        ${!blurred ? `<button class="btn primary block" id="prep">${ic("shield")}Préparer la publication</button>`
          : `<button class="btn primary block" id="pubgo">${ic("eye")}Publier</button><button id="pubopen" hidden></button>`}
      </section>` : "";
    const other = !["awaiting_media", "failed", "processing"].includes(r.status) ? `<div class="sublabel">${review ? "Ou garder privé et…" : "Actions"}</div>
      <div class="actgrid">
        <button class="actb" id="prc">${ic("users")}<b>Envoyer à un proche</b><small>${r.shares ? `${r.shares} lien${r.shares > 1 ? "s" : ""} actif${r.shares > 1 ? "s" : ""}` : "Lien privé, par SMS"}</small></button>
        <a class="actb" href="#/assistant/plainte?q=${encodeURIComponent(complaintQ(r))}">${ic("doc")}<b>Préparer une plainte</b><small>Brouillon avec l'IA</small></a>
        <a class="actb" href="#/assistant/ddd?q=${encodeURIComponent(complaintQ(r, true))}">${ic("shield")}<b>Défenseur des droits</b><small>Préparer la saisine</small></a>
        <a class="actb" href="#/assistant/temoin">${ic("pen")}<b>Attestation</b><small>Pour un témoin</small></a>
      </div>
      ${r.shares ? `<button class="btn ghost block" id="revoke" style="margin:8px 16px 0;width:calc(100% - 32px)">${ic("close", "sm")}Désactiver les liens envoyés</button>` : ""}` : "";
    const infos = r.status === "processing" ? "" : `<div class="sublabel" style="display:flex;justify-content:space-between;align-items:center">Infos${["review", "failed", "live", "processing"].includes(r.status) ? `<button class="linkbtn" id="edit">Modifier</button>` : ""}</div>
      <div class="facts" style="margin-top:0">
        <div class="fact">${ic(r.violence !== false ? "alert" : "video")}<span>Type</span><b ${r.violence !== false ? "style='color:var(--rec-ink)'" : ""}>${r.violence !== false ? "Avec violences" : "Vidéo normale"}</b></div>
        <div class="fact">${ic("pin")}<span>Lieu</span><b>${hasPlace ? esc(whereTxt(r)) : "À compléter"}</b></div>
        <div class="fact">${ic("clock")}<span>Quand</span><b>${esc(shortDate(r.event_ts))}</b></div>
        <div class="fact">${ic("shield")}<span>Impliqués</span><b>${esc(INVOLVED[r.involved])}</b></div>
        <div class="fact">${ic("alert")}<span>Blessé·e</span><b>${esc(INJ[r.injured])}</b></div>
        <div class="fact">${ic("user")}<span>Source</span><b>${esc(ROLE_LONG[r.role])}</b></div>
      </div>
      <details class="acc descd"><summary>${ic("doc")}Description${ic("chev", "chev")}</summary><p>${r.text ? esc(r.text) : "<i style='color:var(--mut)'>Pas encore de description.</i>"}</p></details>
      ${r.tags.length ? `<div class="tags">${r.tags.map(t => `<span>${esc(TAGS[t])}</span>`).join("")}</div>` : ""}`;
    setView(`${prog}
      ${review || pubd || ["processing", "rejected", "moderation"].includes(r.status) ? "" : ownerBanner}

      <div class="mediawrap">${media}${r.original && blurred ? `<div class="vtoggle" role="group" aria-label="Version"><button data-ver="blur" aria-pressed="true">Floutée</button><button data-ver="orig" aria-pressed="false">${ic("lock", "sm")}Original</button></div>` : ""}</div>
      <div class="blurnote ${!blurred && r.original ? "priv" : ""}" id="bnote">${ic(!blurred && r.original ? "lock" : "shield")}<span>${pubd ? "Version floutée, publiée" : blurred ? "Version floutée : c'est celle-ci qui serait publiée" : r.original ? "Original non flouté : visible par vous seul·e. La version floutée est préparée si vous publiez." : "Visible uniquement par vous"}</span></div>
      <div class="rhead"><div class="big">${hasPlace ? esc(whereTxt(r)) : "Lieu à compléter"}</div><div class="small">${cap(full(r.event_ts))} · ${ago(r.event_ts)}</div></div>
      ${pubd ? `<div class="actbar"><div class="act ro">${ic("heart")}<b>${fmtN(r.likes)}</b></div><div class="act ro">${ic("eye")}<b>${fmtN(r.views)}</b></div><button class="act" data-comments aria-label="Commentaires">${ic("chat")}<b>${fmtN(r.comments)}</b></button><button class="act" id="share2" style="flex:none;width:56px" aria-label="Partager">${ic("share")}</button></div>` : ""}
      ${pubd && r.witness_threads ? ownerBanner : ""}
      ${pubCard}
      ${["rejected", "moderation"].includes(r.status) ? ownerBanner : ""}
      ${r.status === "processing" ? `<section class="pubcard lprocc"><h3>Publier la vidéo</h3>
        
        <p class="ailine">${ic("spark", "sm")}<span>${aiLine}</span></p>
        <a class="btn primary block lprocb" id="lproc" href="#/processing/${r.id}?vue=1"></a><p class="help" id="lprocs" style="text-align:center;margin:8px 0 0"></p></section>` : ""}
      ${r.mine && (DL_OK.includes(r.status) || r.original) ? `<div class="dlbar">${DL_OK.includes(r.status) ? `<button class="btn" data-dl="${r.id}" data-v="media">${ic("download", "sm")}Télécharger${r.original ? " (floutée)" : ""}</button>` : ""}${r.original ? `<button class="btn" data-dl="${r.id}" data-v="orig">${ic("download", "sm")}Télécharger l'original</button>` : ""}</div>` : ""}
      ${other}
      ${infos}
      ${["review", "moderation"].includes(r.status) && r.ai ? `<details class="acc aidet"><summary>${ic("spark")}Avis détaillé de l'IA${ic("chev", "chev")}</summary>${aiCard(r)}</details>` : ""}
      ${angles ? `<div class="sect"><h2>${ic("layers")}Même événement</h2><p class="help">${r.similar_reports.length} autre${r.similar_reports.length > 1 ? "s" : ""} vidéo${r.similar_reports.length > 1 ? "s" : ""} à moins de 300 m et 90 min.</p><div class="hscroll">${angles}</div>
        ${r.kind === "video" && r.similar_reports.some(x => x.kind === "video") ? `<a class="btn block" style="margin-top:14px" href="#/sync/${r.id}">${ic("play")}Lire les ${1 + r.similar_reports.filter(x => x.kind === "video").length} angles ensemble</a>` : ""}</div>` : ""}
      ${r.lat != null ? `<div class="sect"><h2>${ic("pin")}Lieu</h2><div class="minimap" id="rmap"></div></div>` : ""}
      <div class="linkrow"><button id="del" style="color:var(--bad)">${ic("trash", "sm")}Supprimer ce dossier</button></div>`);
    if (r.status === "processing") {
      watchJob(r.id);
      const lp = $("#lproc"), j0 = () => jobs.get(String(r.id));
      const drawL = () => {
        const j = j0(); if (!lp || !j) return;
        if (j.stage === "ready") {
          lp.removeAttribute("href"); lp.innerHTML = `${ic("check")}Continuer`;
          lp.onclick = e => { e.preventDefault(); jobs.delete(String(r.id)); jobEmit(); startQuiz(r.id); };
          const ls = $("#lprocs"); if (ls) ls.textContent = "Floutage terminé. Continuez pour vérifier la version floutée.";
          return;
        }
        const up = j.stage === "upload", left = blurLeft(j);
        const pct = up ? (j.T ? Math.floor(100 * j.off / j.T) : 0) : (j.etaTotal && left != null ? Math.max(3, Math.min(97, Math.round(100 * (1 - left / j.etaTotal)))) : 3);
        const sub = up ? `Envoi de la vidéo · ${pct} %` : left == null ? "Floutage des visages · démarrage…" : `Floutage des visages · ${j.ahead ? `file d'attente (${j.ahead} avant vous) · ` : ""}${left > 3 ? "encore " + fmtEta(left) : "presque fini…"}`;
        lp.innerHTML = `<span class="lpfill" style="width:${pct}%"></span><span class="lptx"><span class="spin"></span>${up ? "Envoi en cours" : "Floutage en cours"} · ${pct} %</span>`;
        const ls = $("#lprocs"); if (ls) ls.textContent = `${sub}. ${r.original ? "L'original est à l'abri sur le serveur. " : ""}Vous pouvez quitter l'appli.`;
      };
      jobSubs.add(drawL); cleanup.push(() => jobSubs.delete(drawL)); drawL();
    }
    $$("[data-edit]").forEach(b => b.onclick = () => editReport(r, r.live));
    $$("[data-step]").forEach(li => li.onclick = () => {
      if (li.dataset.step === "infos") return editReport(r, r.live);
      if (r.status === "review" && !blurred && r.original) return sheet(`<h3>Lancer le floutage ?</h3>
        <button class="btn primary block" id="go">${ic("shield")}Lancer le floutage</button><button class="btn ghost block" id="no">Plus tard</button>`, (pn, close) => {
          $("#no", pn).onclick = close;
          $("#go", pn).onclick = async () => { try { await api(`api/reports/${r.id}/prepare`, {}); close(); goTo("#/processing/" + r.id + "?vue=1", true); } catch (e) { toast(e.message, "bad"); } };
        });
      goTo("#/processing/" + r.id + "?vue=1", true);
    });
    const pg = $("#pubgo"); if (pg) pg.onclick = () => editReport(r, r.live, true);
    const stp = $("#settype"); if (stp) stp.onclick = () => sheet(`<h3>Quel type de vidéo ?</h3>
      <div class="typecards" style="margin-top:0"><button class="typecard" data-type="0">${ic("video", "lg")}<b>Vidéo normale</b><small>Manifestation, rassemblement, événement, ambiance…</small></button>
      <button class="typecard red" data-type="1">${ic("alert", "lg")}<b>Avec violences</b><small>Coups, interpellation violente, agression… Apparaît en rouge.</small></button></div>`, (pn, close) => {
        $$("[data-type]", pn).forEach(b => b.onclick = async () => {
          try { await api(`api/reports/${r.id}/edit`, {violence: b.dataset.type === "1"}); close(); toast("Type enregistré."); reportView(r.id); } catch (e) { toast(e.message, "bad"); }
        });
      });
    const pp = $("#prep"); if (pp) pp.onclick = async () => {
      pp.disabled = true; pp.innerHTML = '<span class="spin"></span>';
      try { const j = await api(`api/reports/${r.id}/prepare`, {}); if (j.queued) goTo("#/processing/" + r.id + "?vue=1", true); else reportView(r.id); }
      catch (e) { toast(e.message, "bad"); pp.disabled = false; pp.innerHTML = "Préparer la publication"; }
    };
    const u2 = $("#useai2"); if (u2) u2.onclick = async () => { try { await api(`api/reports/${r.id}/edit`, {text: r.ai.description}); toast("Description de l'IA utilisée."); reportView(r.id); } catch (e) { toast(e.message, "bad"); } };
    $$("[data-ver]").forEach(b => b.onclick = () => {
      const orig = b.dataset.ver === "orig", v = $(".mediawrap .media");
      $$("[data-ver]").forEach(x => x.setAttribute("aria-pressed", x === b));
      if (v) { if (orig) { v.removeAttribute("poster"); v.src = "original/" + r.id; } else { v.src = "media/" + r.id; if (v.tagName === "VIDEO") v.poster = "thumb/" + r.id; } }
      $("#bnote").classList.toggle("priv", orig);
      $("#bnote span").textContent = orig ? "Original non flouté : visible par vous seul·e, jamais publié" : pubd ? "Version floutée, publiée" : "Version floutée : c'est celle-ci qui serait publiée";
    });
  } else setView(`${ownerBanner}<div class="mediawrap">${media}${r.violence !== false && !P.get("showviol", false) && !shownViol.has(r.id) ? violCover(r).replace('class="rl-cover"', 'class="rl-cover pagecov"') : ""}</div>
    <div class="blurnote">${ic("shield")}Visages floutés automatiquement · ${r.mine && r.original ? "original gardé en privé pour vous" : "original supprimé"}</div>
    ${r.mine && !["awaiting_media", "failed"].includes(r.status) ? `<div class="list" style="margin-top:6px">
      ${r.original ? `<button class="li" id="orig">${ic("lock")}<div><b>Voir l'original</b><small>Non flouté, visible par vous seul·e</small></div>${ic("chev", "chev")}</button>` : ""}
      <button class="li" id="prc">${ic("users")}<div><b>Envoyer à un proche</b><small>${r.shares ? `${r.shares} lien${r.shares > 1 ? "s" : ""} actif${r.shares > 1 ? "s" : ""}` : "Lien privé, par SMS"}</small></div>${ic("chev", "chev")}</button>
      ${r.shares ? `<button class="li" id="revoke">${ic("close")}<div><b>Désactiver les liens envoyés</b></div></button>` : ""}
      ${review ? `<button class="li" id="pubopen">${ic("eye")}<div><b>Publier</b><small>Version floutée, visible par tous</small></div>${ic("chev", "chev")}</button>` : ""}
      <a class="li" href="#/assistant/plainte?q=${encodeURIComponent(complaintQ(r))}">${ic("doc")}<div><b>Préparer une plainte</b><small>Brouillon avec l'IA, à vérifier</small></div>${ic("chev", "chev")}</a>
      <a class="li" href="#/assistant/ddd?q=${encodeURIComponent(complaintQ(r, true))}">${ic("shield")}<div><b>Saisir le Défenseur des droits</b><small>Brouillon avec l'IA, à vérifier</small></div>${ic("chev", "chev")}</a>
    </div>` : ""}
    ${r.mine && ["review", "moderation"].includes(r.status) ? aiCard(r) : ""}
    ${!r.mine ? `<div class="phead" style="margin:14px 16px 0">${r.avatar ? `<img class="pav" src="ravatar/${r.id}" alt="">` : `<span class="pav anon">${ic("user", "sm")}</span>`}<b>${r.author ? esc(r.author) : "Témoin anonyme"}</b></div>` : ""}
    <div class="rhead"><div class="big">${r.lat == null ? "Lieu à compléter" : esc(whereTxt(r))}</div>
      <div class="small">${cap(full(r.event_ts))} · ${ago(r.event_ts)}${r.approx ? " <span class='pill'>approx.</span>" : ""}</div></div>
    ${!r.mine || r.status === "published" ? `<div class="actbar"><button class="act ${r.liked ? "on" : ""}" id="like" aria-label="Soutenir" title="Soutenir" ${r.mine ? "disabled style='opacity:.6'" : ""}>${ic("heart")}<b id="lc">${fmtN(r.likes)}</b></button>
      <div class="act ro" title="Vues">${ic("eye")}<b>${fmtN(r.views)}</b></div>
      ${r.status === "published" || !r.mine ? `<button class="act" data-comments aria-label="Commentaires">${ic("chat")}<b>${fmtN(r.comments)}</b></button>` : ""}
      <button class="act" id="share2" style="flex:none;width:56px" aria-label="Partager">${ic("share")}</button></div>` : ""}
    ${!r.mine ? `<div class="pad" style="margin-top:10px"><button class="btn block" id="was">${ic(r.my_thread ? "chat" : "users")}${r.my_thread ? "Ma conversation avec l'auteur·rice" : "J'étais là"}</button>
      ${r.my_thread ? "" : ``}</div>` : ""}
    <div class="facts">
      <div class="fact">${ic("shield")}<span>Forces</span><b>${esc(INVOLVED[r.involved])}</b></div>
      <div class="fact">${ic("alert")}<span>Blessé·e</span><b>${esc(INJ[r.injured])}</b></div>
      <div class="fact">${ic("user")}<span>Source</span><b>${esc(ROLE_LONG[r.role])}</b></div>
    </div>
    ${r.tags.length ? `<div class="tags">${r.tags.map(t => `<span>${esc(TAGS[t])}</span>`).join("")}</div>` : ""}
    ${r.text ? `<div class="quote">${esc(r.text)}</div>` : r.mine ? `<div class="quote" style="color:var(--mut)">Pas encore de description.</div>` : ""}
    ${r.mine && ["review", "failed", "live", "processing"].includes(r.status) ? `<div class="pad" style="margin-top:14px"><button class="btn block" id="edit">${ic("doc")}Modifier les infos</button></div>` : ""}
    ${angles ? `<div class="sect"><h2>${ic("layers")}Même événement</h2><p class="help">${r.similar_reports.length} autre${r.similar_reports.length > 1 ? "s" : ""} vidéo${r.similar_reports.length > 1 ? "s" : ""} à moins de 300 m et 90 min.</p><div class="hscroll">${angles}</div>
      ${r.kind === "video" && r.similar_reports.some(x => x.kind === "video") ? `<a class="btn block" style="margin-top:14px" href="#/sync/${r.id}">${ic("play")}Lire les ${1 + r.similar_reports.filter(x => x.kind === "video").length} angles ensemble</a>` : ""}</div>` : ""}
    ${r.mine ? "" : `<div class="sect"><h2>${ic("scale")}Que faire ?</h2>
      <details class="acc"><summary>${ic("shield")}Saisir le Défenseur des droits${ic("chev", "chev")}</summary><p>Gratuit, indépendant, compétent pour la déontologie des forces de sécurité. Formulaire en ligne : <a href="https://www.defenseurdesdroits.fr/saisir" target="_blank" rel="noopener">defenseurdesdroits.fr</a></p></details>
      <details class="acc"><summary>${ic("flag")}Signaler à l'IGPN / IGGN${ic("chev", "chev")}</summary><p>L'IGPN (police nationale) et l'IGGN (gendarmerie) reçoivent les signalements de particuliers sur leurs plateformes officielles.</p></details>
      <details class="acc"><summary>${ic("scale")}Porter plainte${ic("chev", "chev")}</summary><p>Dans n'importe quel commissariat ou gendarmerie (ils ne peuvent pas refuser), ou par courrier au procureur de la République du lieu des faits.</p></details>
      <details class="acc"><summary>${ic("video")}Garder les preuves${ic("chev", "chev")}</summary><p>Conservez le fichier original sur votre téléphone (non flouté, avec sa date), notez l'heure, le lieu, les numéros RIO visibles, et les témoins présents.</p></details>
    </div>`}
    ${r.mine ? "" : `<div class="linkrow"><button id="flag">${ic("flag", "sm")}Signaler un problème</button></div>`}
    ${r.lat != null ? `<div class="sect"><h2>${ic("pin")}Lieu</h2><div class="minimap" id="rmap"></div></div>` : ""}
    ${r.mine ? `<div class="linkrow"><button id="del" style="color:var(--bad)">${ic("trash", "sm")}Supprimer ce dossier</button></div>` : ""}`);
  const rmap = $("#rmap");
  if (rmap && window.L) {
    const ll = r.mine && r.exact && r.exact[0] != null ? r.exact : [r.lat, r.lon];
    const mm = L.map(rmap, {zoomControl: false, attributionControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, touchZoom: false, boxZoom: false, keyboard: false}).setView(ll, 15);
    TILE().addTo(mm);
    L.circleMarker(ll, {radius: 9, color: "#fff", weight: 3, fillColor: "#e5484d", fillOpacity: 1}).addTo(mm);
    cleanup.push(() => mm.remove());
  }
  const guard = fn => async () => { try { await fn(); } catch (e) { if (e.status === 401) { afterLogin = location.hash; location.hash = "#/login"; } else toast(e.message, "bad"); } };
  if (r.mine && ["processing", "live"].includes(r.status)) {
    const t = setInterval(async () => { try { const x = await api("api/reports/" + r.id); if (x.status !== r.status && location.hash === "#/report/" + r.id) reportView(r.id); } catch {} }, 4000);
    cleanup.push(() => clearInterval(t));
  }
  const po = $("#pubopen"); if (po) po.onclick = () => sheet(`<h3>Publier la version floutée ?</h3>
    
    ${!r.text || r.text.length < 10 ? `<div class="notice warn">${ic("doc")}<div>Ajoutez d'abord une description (bouton « Modifier les infos »${r.ai && r.ai.description ? ", ou celle de l'IA" : ""}).</div></div>` : ""}
    ${r.lat == null ? `<div class="notice warn">${ic("pin")}<div>Indiquez d'abord le lieu (« Modifier les infos »).</div></div>` : ""}
    <label class="check"><input type="checkbox" class="ck"><span>J'ai regardé toute la vidéo : aucun visage n'est reconnaissable</span></label>
    <label class="check"><input type="checkbox" class="ck"><span>Aucune info personnelle lisible (nom, adresse, plaque)</span></label>
    <label class="check"><input type="checkbox" class="ck"><span>La description décrit des faits, sans nom ni accusation</span></label>
    ${!r.text || r.text.length < 10 || r.lat == null ? `<button class="btn block" id="pedit" style="margin:4px 0 6px">${ic("doc")}Compléter les infos</button>` : ""}
    <button class="btn primary block" id="pub" disabled style="margin-top:12px">Publier</button><button class="btn ghost block" id="pno">Garder privé</button>`, (p, close) => {
    $("#sheet").classList.add("full");
    const pe = $("#pedit", p); if (pe) pe.onclick = () => { close(); editReport(r, r.live); };
    $$(".ck", p).forEach(c => c.onchange = () => $("#pub", p).disabled = !$$(".ck", p).every(x => x.checked) || !r.text || r.text.length < 10 || r.lat == null);
    $("#pno", p).onclick = close;
    const pub = $("#pub", p);
    pub.onclick = guard(async () => {
      p.innerHTML = `<div class="aiwait" role="status"><span class="spin big"></span><h3>L'IA regarde votre vidéo</h3>
        <div class="pbar ind"><i></i></div></div>`;
      let j = null;
      try { j = await api(`api/reports/${r.id}/publish`, {}, 120000); if (j.status === "moderation") toast("Envoyé en vérification. Vous serez prévenu·e."); else if (j.status === "published") celebrate("Publié. Merci."); }
      finally { close(); await reportView(r.id); if (j && j.status === "offtopic") offtopicSheet(r.id, j.note); }
    });
  });
  if (po && autoPub === r.id) { autoPub = null; po.click(); }
  const prc = $("#prc"); if (prc) prc.onclick = guard(async () => {
    if (!P.get("proche", null)) return procheSheet(() => prc.click());
    await sendToProche(r.id, r.status === "live");
  });
  const rv = $("#revoke"); if (rv) rv.onclick = guard(async () => { await api(`api/reports/${r.id}/share/revoke`, {}); toast("Liens révoqués : ils ne marchent plus."); reportView(r.id); });
  const apl = $("#appeal"); if (apl) apl.onclick = () => offtopicSheet(r.id, r.mod_note);
  const ed = $("#edit"); if (ed) ed.onclick = () => editReport(r, r.live);
  const rt = $("#retry"); if (rt) rt.onclick = guard(async () => { await api(`api/reports/${r.id}/retry`, {}); location.hash = "#/processing/" + r.id; });
  const lf = $("#lfin"); if (lf) lf.onclick = guard(async () => { await api(`api/live/${r.id}/finish`, {}); location.hash = "#/processing/" + r.id; });
  const og = $("#orig"); if (og) og.onclick = () => sheet(`<h3>${ic("lock")} Original privé</h3><p class="help" style="margin-bottom:12px">Non flouté. Visible uniquement par vous, jamais publié. Il est supprimé si vous supprimez ce signalement.</p>
    <video class="media" style="border-radius:12px" controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline src="original/${r.id}"></video><button class="btn ghost block" id="oc" style="margin-top:10px">Fermer</button>`, (p, close) => { $("#oc", p).onclick = close; });
  const ua = $("#useai"); if (ua) ua.onclick = guard(async () => { await api(`api/reports/${r.id}/edit`, {text: r.ai.description}); toast("Description de l'IA utilisée."); reportView(r.id); });
  const ut = $("#useaitags"); if (ut) ut.onclick = guard(async () => { await api(`api/reports/${r.id}/edit`, {tags: [...new Set([...r.tags, ...r.ai.tags])]}); toast("Ajouté."); reportView(r.id); });
  const del = $("#del"); if (del) del.onclick = () => sheet(`<h3>Supprimer ce dossier ?</h3><p class="help" style="margin-bottom:18px">La vidéo${r.original ? ", l'original" : ""} et toutes les informations seront effacées du serveur, et les liens envoyés à vos proches ne marcheront plus. C'est définitif.</p>
    <button class="btn danger block" id="yes">Supprimer</button><button class="btn ghost block" id="no">Annuler</button>`,
    (p, close) => { $("#no", p).onclick = close; $("#yes", p).onclick = guard(async () => { await api(`api/reports/${r.id}/delete`, {}); close(); toast("Supprimé."); location.hash = "#/dossiers"; }); });
  const fl = $("#flag"); if (fl) fl.onclick = () => flagSheet(r.id);
  const was = $("#was"); if (was) was.onclick = () => {
    if (r.my_thread) return location.hash = "#/thread/" + r.my_thread;
    if (!me) { afterLogin = location.hash; return location.hash = "#/login"; }
    sheet(`<h3>J'étais là</h3>
      <textarea class="input" id="wm" maxlength="2000" placeholder="Où étiez-vous ? Qu'avez-vous vu ou entendu ?"></textarea>
      <label class="check"><input type="checkbox" id="wf"><span>J'ai aussi filmé la scène</span></label>
      <button class="btn primary block" id="ws">${ic("send")}Envoyer</button>`, (p, close) => {
      $("#ws", p).onclick = guard(async () => {
        const j = await api(`api/reports/${r.id}/witness`, {message: $("#wm", p).value, filmed: $("#wf", p).checked});
        close(); toast("Message envoyé."); location.hash = "#/thread/" + j.thread_id;
      });
    });
  };
  const rs = $("#resume"); if (rs) rs.onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try {
      const st = await api(`api/reports/${r.id}/upload`);
      if (st.total && st.total !== f.size) return toast("Ce n'est pas le même fichier.", "bad");
      draft = Object.assign(draft || newDraft(), {file: f, kind: f.type.startsWith("image") ? "image" : "video"});
      location.hash = "#/processing/" + r.id;
    } catch (x) { toast(x.message, "bad"); }
  };
  const lk = $("#like"); if (lk && !r.mine) { let liking = false; lk.onclick = async () => {
    if (liking) return; liking = true;
    const was = {liked: r.liked, likes: r.likes};
    const paint = () => { lk.classList.toggle("on", !!r.liked); $("#lc").textContent = fmtN(r.likes); bump($("#lc")); };
    r.liked = !r.liked; r.likes = Math.max(0, r.likes + (r.liked ? 1 : -1)); paint(); bump(lk);
    if (r.liked) { burst(lk); buzz(true); } else buzz();
    let ok = false;
    await toggleLike(r.id, null, j => { ok = true; r.liked = j.liked; r.likes = j.likes; paint(); });
    if (!ok) { Object.assign(r, was); paint(); }
    liking = false;
  }; }
  $$("[data-comments]").forEach(b => b.onclick = () => commentsSheet(r.id, n => { r.comments = n; $("b", b).textContent = fmtN(n); }));
  const pc = $(".mediawrap .rl-cover");
  if (pc) {
    $(".mediawrap").style.minHeight = "340px";
    $("[data-always]", pc).onclick = () => { P.set("showviol", true); pc.remove(); $(".mediawrap").style.minHeight = ""; toast("Plus d'avertissement. Réglable dans Moi."); const v = $(".mediawrap video"); if (v) v.play().catch(() => {}); };
    $("[data-reveal]", pc).onclick = () => { shownViol.add(r.id); pc.remove(); $(".mediawrap").style.minHeight = ""; const v = $(".mediawrap video"); if (v) v.play().catch(() => {}); };
  }
  const sh2 = $("#share2"); if (sh2) sh2.onclick = () => { const t = $("#share"); if (t) t.click(); };
  const sh = $("#share"); if (sh) sh.onclick = async () => {
    const url = location.origin + location.pathname + "#/report/" + r.id;
    try { if (NATIVE) NATIVE.share("Partager ce signalement", url); else if (navigator.share) await navigator.share({title: "Témoin", url}); else { await copyText(url); toast("Lien copié."); } } catch {}
  };
}

// facts for the AI drafting tools (no names: the server masks phone numbers/emails anyway)
function complaintQ(r, ddd) {
  const t = r.event_ts ? new Date(r.event_ts * 1000).toLocaleString("fr-FR", {day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit"}) : "date à préciser";
  return `${ddd ? "Aide-moi à préparer ma saisine du Défenseur des droits." : "Aide-moi à préparer une plainte (lettre au procureur)."} Faits : le ${t}${r.lat != null ? `, ${whereTxt(r)}` : ""}. Forces : ${INVOLVED[r.involved] || "inconnues"}. ${r.tags.length ? "Ce qu'on voit : " + r.tags.map(x => TAGS[x]).join(", ") + ". " : ""}${r.injured === "oui" ? "Une personne a été blessée. " : ""}${r.text ? "Description : " + r.text : ""} J'ai une vidéo de la scène.`;
}
function aiCard(r) {
  const A = r.ai, V = r.ai_verdict;
  const chk = (label, val, good) => `<li class="${val === good ? "ok" : val === "incertain" ? "unk" : "bad"}">${ic(val === good ? "check" : val === "incertain" ? "dots" : "alert", "sm")}${label}${val === "incertain" ? " ?" : ""}</li>`;
  const pill = V === "ok" ? `<span class="pill ok">Rien à signaler</span>` : V === "a_revoir" ? `<span class="pill acc">Un humain vérifiera</span>` : `<span class="pill">Indisponible</span>`;
  const newTags = A ? A.tags.filter(t => !r.tags.includes(t)) : [];
  return `<div class="aicard"><div class="aihead">${ic("spark")}<b>Avis de l'IA</b>${pill}</div>
    ${A ? `<p class="scene">${esc(A.scene)}</p>${A.interet ? `<p class="help" style="margin-top:0">${esc(A.interet)}</p>` : ""}
      <ul class="aichecks">${chk("Violence ou intervention visible", A.forces_visibles, "oui")}${chk("Correspond à la description", A.correspond_au_texte, "oui")}${A.pertinent ? chk("A un sens à être publiée", A.pertinent, "oui") : ""}${chk("Aucun visage net", A.visage_reconnaissable, "non")}${chk("Aucune info perso lisible", A.info_perso_lisible, "non")}</ul>
      ${V !== "ok" && A.raisons.length ? `<p class="help">${A.raisons.map(esc).join("<br>")}</p>` : ""}`
      : `<p class="help">L'IA n'a pas pu regarder la vidéo : un humain la vérifiera avant la mise en ligne.</p>`}
    ${r.status === "review" ? `` : ""}
    ${r.status === "review" && A && A.description && A.description !== r.text ? `<div class="aisug"><small>Description proposée par l'IA (vérifiez qu'elle est juste)</small><p>${esc(A.description)}</p>
      <button class="btn sm primary" id="useai">${ic("check", "sm")}Utiliser cette description</button></div>` : ""}

    <p class="aifoot">L'IA ne voit que la version floutée. Elle peut se tromper : c'est un avis, pas une décision.</p></div>`;
}

/* ---------- LIVE ---------- */
// The camera records in 3-second slices. Each slice is first saved on the phone (IndexedDB), then sent as soon as there
// is a network. What reached the server is safe even if the phone is taken; the server finishes an abandoned live by itself.
const LIVE_SLICE = 3000;
let liveAutoStart = false, liveActive = null, liveToasted = false;
const canLive = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder && window.isSecureContext);
const livePumps = {}, liveListeners = new Set();
const liveEvt = (cid, info) => {
  liveListeners.forEach(f => { try { f(cid, info); } catch {} });
  if (info && info.done) setTimeout(() => { tellPending(); const c = document.getElementById("pendcard"); if (c) pendingCard(); }, 500);
  if (info && info.done && !location.hash.startsWith("#/live")) { if (NOTIF) { liveNotif = false; try { NATIVE.jobDone("", "", ""); } catch {} } watchJob(info.rid); }
};
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
const metaPatch = (cid, patch) => idb("readwrite", st => { const g = st.get("live:" + cid); g.onsuccess = () => { if (g.result) st.put(Object.assign(g.result, patch), "live:" + cid); }; });
const chunkRange = cid => IDBKeyRange.bound(cid + ":", cid + ":￿");

async function livePump(cid) {
  if (livePumps[cid]) return;
  livePumps[cid] = true;
  let wait = 1000, sent = 0;
  try {
    while (true) {
      const m = await idb("readonly", st => st.get("live:" + cid));
      if (!m) return;
      try {
        if (!m.rid && m.ended && !(await idbS("chunks", "readonly", st => st.count(chunkRange(cid))))) {   // nothing was filmed: no dossier
          await idb("readwrite", st => st.delete("live:" + cid)); return;
        }
        if (!m.rid) {
          const j = await api("api/live/start", {cid, mime: m.mime, lat: m.lat, lon: m.lon, started: m.started});
          await metaPatch(cid, {rid: j.id}); m.rid = j.id; liveEvt(cid, {rid: j.id});
        }
        const keys = await idbS("chunks", "readonly", st => st.getAllKeys(chunkRange(cid)));
        if (!keys.length) {
          if (m.ended) {
            try { await api(`api/live/${m.rid}/finish`, {}); }
            catch (e) { if (e.status !== 404) throw e; }   // dossier deleted meanwhile: nothing left to close
            await idb("readwrite", st => st.delete("live:" + cid));
            liveEvt(cid, {done: true, rid: m.rid, sent});
            return;
          }
          await sleep(700);
          continue;
        }
        for (const [i, k] of keys.entries()) {
          const blob = await idbS("chunks", "readonly", st => st.get(k));
          const r = await fetch(`api/live/${m.rid}/chunk?seq=${+k.split(":")[1]}`, {method: "POST", headers: {"Content-Type": "application/octet-stream"}, body: blob});
          if (r.status === 409) {   // the server already closed this live (e.g. after a long cut): what it has is kept
            await idbS("chunks", "readwrite", st => st.delete(chunkRange(cid)));
            await idb("readwrite", st => st.delete("live:" + cid));
            liveEvt(cid, {done: true, rid: m.rid, sent, closed: true});
            return;
          }
          if (r.status === 404) {   // the dossier was deleted (or belongs to another account)
            if (+keys[0].split(":")[1] === 0) { await metaPatch(cid, {rid: null}); m.rid = null; break; }   // whole video still here: new dossier
            await idbS("chunks", "readwrite", st => st.delete(chunkRange(cid)));   // only the middle of a video: unplayable on its own
            await idb("readwrite", st => st.delete("live:" + cid));
            return;
          }
          if (!r.ok) throw Object.assign(new Error("chunk"), {status: r.status});
          await idbS("chunks", "readwrite", st => st.delete(k));
          sent++; liveEvt(cid, {sent, pending: keys.length - i - 1, online: true});
        }
        wait = 1000;
      } catch (e) {
        if (e.status === 401) { liveEvt(cid, {needLogin: true}); return; }
        liveEvt(cid, {offline: true});
        await Promise.race([sleep(wait), new Promise(ok => window.addEventListener("online", ok, {once: true}))]);
        wait = Math.min(wait * 2, 15000);
      }
    }
  } finally { delete livePumps[cid]; }
}

async function pendingLive() {
  const out = [];
  try {
    const keys = await idb("readonly", st => st.getAllKeys(IDBKeyRange.bound("live:", "live:\uffff")));
    for (const k of keys) {
      const cid = k.slice(5); if (cid === liveActive) continue;
      const n = await idbS("chunks", "readonly", st => st.count(chunkRange(cid)));
      if (n) out.push({cid, n});
    }
  } catch {}
  return out;
}
async function tellPending() {
  const list = await pendingLive();
  try { if (NATIVE && NATIVE.pending) NATIVE.pending(list.length); } catch {}
  return list;
}
async function pendingCard() {
  const h = location.hash || "#/";
  if (netCode || !(h === "#/" || h.startsWith("#/dossiers") || h === "#/account")) return;
  const list = await tellPending();
  const old = document.getElementById("pendcard"); if (old) old.remove();
  if (!list.length || (location.hash || "#/") !== h) return;
  const secs = list.reduce((a, x) => a + x.n * LIVE_SLICE / 1000, 0);
  const c = document.createElement("div"); c.id = "pendcard"; c.className = "owner";
  c.innerHTML = `<h3>${ic("video", "sm")}${list.length > 1 ? list.length + " vidéos attendent" : "1 vidéo attend"} sur ce téléphone</h3><p>Environ ${mmss(secs)} pas encore à l'abri sur le serveur.</p><button class="btn primary block" style="margin-top:10px">${me ? "Envoyer maintenant" : "Se connecter pour envoyer"}</button>`;
  view.prepend(c);
  $("button", c).onclick = async () => {
    if (!me) { afterLogin = h; return location.hash = "#/login"; }
    $("button", c).disabled = true; $("button", c).innerHTML = '<span class="spin"></span>Envoi…';
    await liveResumeAll();
  };
}

async function liveResumeAll() {
  try {
    const keys = await idb("readonly", st => st.getAllKeys(IDBKeyRange.bound("live:", "live:￿")));
    let left = 0;
    for (const k of keys) {
      const cid = k.slice(5);
      if (cid === liveActive) continue;                 // being filmed right now
      await metaPatch(cid, {ended: true});              // app closed or phone off while filming: that live is over
      left += (await idbS("chunks", "readonly", st => st.count(chunkRange(cid)))) || 0;
      if (me) livePump(cid);
    }
    if (left && !liveToasted) {
      liveToasted = true;
      toast(me ? "Envoi de la fin d'un live coupé…" : "Une vidéo filmée sans compte attend sur ce téléphone : connectez-vous pour la mettre à l'abri.");
    }
  } catch {}
}

const SIGNALS = {police: "Police", violence: "Violences", arrest: "Interpellation", fire: "Incendie", accident: "Accident", other: "Autre", medical: "Aide médicale", medic: "Street medic", gas: "Gaz lacrymogène", help: "Besoin d'aide"};
const SIG_HELP = ["medical", "medic", "gas", "help"];
const sigChips = () => {
  const chip = ([k, l]) => `<button class="chip" data-k="${k}">${sgIc(k, "sm")}${l}</button>`;
  const all = Object.entries(SIGNALS);
  return `<div class="sublabel" style="margin:6px 0 8px">Ce que vous voyez</div><div class="chips sigk">${all.filter(([k]) => !SIG_HELP.includes(k)).map(chip).join("")}</div>
    <div class="sublabel" style="margin:14px 0 8px">Besoin d'aide</div><div class="chips sigk">${all.filter(([k]) => SIG_HELP.includes(k)).map(chip).join("")}</div>`;
};
const SIGNAL_MIN = 60;
function offtopicSheet(id, note) {
  sheet(`<h3 class="sos-h">${ic("alert")} Votre vidéo n'est pas publiée</h3>
    <p class="help">${esc(note || "L'IA pense que cette vidéo n'a pas de rapport avec Témoin.")}</p>
    <p class="help">Si vous pensez que c'est une erreur, demandez une réanalyse : un modérateur regardera la vidéo.</p>
    <p class="notice warn" style="margin:12px 0">${ic("alert")}<span>Si la vidéo n'a vraiment pas de rapport avec Témoin, votre compte sera suspendu 24 h.</span></p>
    <button class="btn primary block" id="apgo">${ic("users")}Demander une réanalyse</button><button class="btn ghost block" id="apno">Fermer</button>`, (pn, close) => {
    $("#apno", pn).onclick = close;
    $("#apgo", pn).onclick = async () => {
      const b = $("#apgo", pn); b.disabled = true; b.innerHTML = '<span class="spin"></span>';
      try { await api(`api/reports/${id}/appeal`, {}); close(); toast("Réanalyse demandée : un modérateur va regarder."); reportView(id); }
      catch (e) { toast(e.message, "bad"); b.disabled = false; b.innerHTML = "Demander une réanalyse"; }
    };
  });
}
const sgIc = (k, c = "") => ic("sg-" + (SIGNALS[k] ? k : "other"), c);
function liveView() {
  topBar({title: "Filmer", close: true});
  if (!canLive()) {
    setView(`<div class="empty">${ic("video")}<h3>Live indisponible ici</h3><p>Ce navigateur ne permet pas d'enregistrer en direct (il faut l'appli ou une connexion https).</p><a class="btn primary" href="#/new">Filmer avec l'appareil photo</a></div>`, {focus: true});
    return;
  }
  setView(`<div class="live" id="lvbox"><video id="lv" autoplay muted playsinline></video><video id="lv2" class="lvpip" autoplay muted playsinline hidden></video>
    <div class="lvtop"><span class="pill" id="lvst">Prêt</span><button class="lvdark" id="lvdark" aria-label="Écran noir">${ic("moon", "sm")}Écran noir</button><span class="lvtime" id="lvt">0:00</span></div>
    <div class="blackout" id="blk" hidden><p>Témoin continue en arrière-plan.<br>Touchez deux fois pour revenir.</p></div>
    <button class="lvsos" id="lvsos" aria-label="Signaler sur la carte">${ic("pin")}<span><b>SIGNALER</b></span></button>
    <div class="lvbot"><button class="lvzoom" id="lvz">1×</button>
      <div class="lvinfo${me || P.get("signed", false) ? "" : " warn"}" id="lvi">${me || P.get("signed", false) ? CLOUD_UP("lg") : ic("lock", "sm") + " Non connecté·e : la vidéo reste sur ce téléphone"}</div>
      <div class="lvmode" id="lvmode" role="group" aria-label="Photo ou vidéo"><button type="button" data-m="photo">Photo</button><button type="button" data-m="video">Vidéo</button></div>
      <div class="lvctl"><button class="lvside" id="lvdual" aria-label="Deux caméras en même temps">${ic("pip")}</button>
        <button class="recbtn" id="rec" aria-label="Démarrer le live"><i></i></button>
        <button class="lvside" id="lvflip" aria-label="Changer de caméra">${ic("flip")}</button></div>
      </div></div>`, {focus: true, flush: true, anim: false});
  let cam = null, cam2 = null, mic = null, facing = "environment", busy = false, hw = null, zoom = 1, drawT = null, cv = null, cx = null;
  let rec = null, cid = null, seq = 0, t0 = 0, timer = null, saving = Promise.resolve(), wake = null, stopping = false, sent = 0, offline = false, rid = null, warned = false;
  const lv = $("#lv"), lv2 = $("#lv2");
  const other = f => f === "user" ? "environment" : "user";
  const st = (txt, cls = "") => { const e = $("#lvst"); if (e) { e.textContent = txt; e.className = "pill " + cls; } };
  const info = () => { const e = $("#lvi"); if (!e || !rec) return;
    const local = !(me || P.get("signed", false)) || offline || warned;
    e.innerHTML = local ? `${ic(offline ? "wifioff" : "lock", "sm")}<span>${mmss(seq * LIVE_SLICE / 1000)}</span>`
      : `${CLOUD_UP(seq - sent > 1 ? "" : "idle")}<span>${mmss(sent * LIVE_SLICE / 1000)}</span>${seq - sent > 1 ? `<span class="dim">+${mmss((seq - sent) * LIVE_SLICE / 1000)}</span>` : ""}`; };
  const stopS = x => { if (x) x.getTracks().forEach(t => t.stop()); };
  const openCam = face => navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: face}, width: {ideal: 1280}, height: {ideal: 720}}, audio: false});
  const preview = () => { lv.style.transform = `${facing === "user" ? "scaleX(-1) " : ""}${hw ? "" : `scale(${zoom})`}`; lv2.style.transform = facing === "user" ? "" : "scaleX(-1)"; };
  const zlabel = () => { const z = $("#lvz"); if (z) z.textContent = (Math.round(zoom * 10) / 10).toString().replace(".", ",") + "×"; };
  function setMain(s) {
    cam = s; lv.srcObject = s;
    const t = s.getVideoTracks()[0], c = (t && t.getCapabilities) ? t.getCapabilities() : {};
    hw = c.zoom && c.zoom.max > 1 ? {min: Math.max(1, c.zoom.min || 1), max: Math.min(c.zoom.max, 10)} : null;
    zoom = 1; zlabel(); preview();
    if (t) t.onended = () => { if (!document.hidden) reopen(); };
  }
  function applyZoom(z) {
    zoom = Math.max(1, Math.min(hw ? hw.max : 4, z)); zlabel();
    const t = cam && cam.getVideoTracks()[0];
    if (hw && t) t.applyConstraints({advanced: [{zoom: Math.max(hw.min, zoom)}]}).catch(() => {});
    preview();
  }
  async function reopen() {   // the camera was taken away (other app, phone call): reopen it, the recording goes on
    if (busy || stopping || !location.hash.startsWith("#/live")) return;
    busy = true;
    try { stopS(cam); setMain(await openCam(facing)); if (rec) toast("Caméra reprise : l'enregistrement continue."); }
    catch { st("Caméra perdue", "bad"); if (rec) toast("Impossible de rouvrir la caméra. Le son continue d'être enregistré.", "bad"); }
    busy = false;
  }
  // everything recorded goes through this canvas: switching camera changes what is drawn, not the recording
  function draw() {
    if (!cx || lv.readyState < 2) return;
    const W = cv.width, H = cv.height, vw = lv.videoWidth, vh = lv.videoHeight;
    if (!vw || !vh) return;
    const zd = hw ? 1 : zoom, sc = Math.max(W / vw, H / vh) * zd, sw = W / sc, sh = H / sc;
    cx.drawImage(lv, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, W, H);
    if (cam2 && lv2.readyState >= 2 && lv2.videoWidth) {
      const pw = Math.round(W * 0.2), ph = Math.round(pw * lv2.videoHeight / lv2.videoWidth), m = Math.round(W * 0.03);
      cx.fillStyle = "#fff"; cx.fillRect(W - pw - m - 3, m - 3, pw + 6, ph + 6);
      cx.drawImage(lv2, W - pw - m, m, pw, ph);
    }
  }
  const onEvt = (c, x) => {
    if (c !== cid) return;
    if (x.rid) rid = x.rid;
    if (x.sent != null) { sent = x.sent; offline = false; }
    if (x.offline) offline = true;
    if (rec && !stopping && !warned) { st(offline ? "Hors ligne · enregistrement" : "● En direct", offline ? "acc" : "rec"); info(); }
    if (x.needLogin && !warned) { warned = true; if (rec && !stopping) { st("● Sur le téléphone", "acc"); info(); } }
    if (x.needLogin && stopping && location.hash === "#/live") {
      afterLogin = "#/dossiers";
      sheet(`<h3>${ic("lock")} Vidéo gardée sur ce téléphone</h3>
        <a class="btn primary block" href="#/login">Se connecter avec Telegram</a>`);
    }
    if (x.done) {
      if (NOTIF) { liveNotif = false; try { NATIVE.jobDone("", "", ""); } catch {} }
      watchJob(x.rid);
      if (location.hash === "#/live") {
        toast(x.closed ? "Le live avait déjà été clôturé : la partie reçue est sauvegardée." : "Vidéo enregistrée.");
        goTo("#/report/" + x.rid, true);
      }
    }
  };
  liveListeners.add(onEvt);
  const release = () => { clearInterval(drawT); drawT = null; stopS(cam); stopS(cam2); stopS(mic); cam = cam2 = mic = null; try { wake && wake.release(); } catch {} if (NATIVE && NATIVE.keepScreenOn) NATIVE.keepScreenOn(false); };
  cleanup.push(() => { liveListeners.delete(onEvt); clearInterval(timer); if (rec && rec.state !== "inactive") stop(); else release(); });
  navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: "environment"}, width: {ideal: 1280}, height: {ideal: 720}}, audio: true})
    .then(s2 => {
      if (!$("#lv")) return stopS(s2);
      P.set("cam", true);
      mic = new MediaStream(s2.getAudioTracks()); setMain(new MediaStream(s2.getVideoTracks()));
      if (liveAutoStart) { liveAutoStart = false; lv.onloadedmetadata = () => { lv.onloadedmetadata = null; start(); }; }
    })
    .catch(() => { const e = $("#lvi"); if (e) e.textContent = "Caméra refusée : autorisez caméra et micro, ou filmez avec l'appareil photo."; st("Caméra indisponible", "bad"); });
  const start = async () => {
    if (!cam) return toast("La caméra n'est pas prête.", "bad");
    const mime = ["video/webm;codecs=vp8,opus", "video/webm", "video/mp4"].find(x => MediaRecorder.isTypeSupported(x)) || "";
    // fixed output size for the whole recording (portrait or landscape like the camera), at most 1280 px
    const vw = lv.videoWidth || 720, vh = lv.videoHeight || 1280, k = Math.min(1, 1280 / Math.max(vw, vh));
    cv = document.createElement("canvas"); cv.width = Math.round(vw * k / 2) * 2; cv.height = Math.round(vh * k / 2) * 2;
    cx = cv.getContext("2d"); draw(); drawT = setInterval(draw, 1000 / 24);
    const out = new MediaStream([...cv.captureStream(24).getVideoTracks(), ...(mic ? mic.getAudioTracks() : [])]);
    cid = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(36).slice(2)).replace(/[^\w-]/g, "");
    liveActive = cid;
    const meta = {cid, mime: mime || "video/webm", started: Date.now() / 1000, lat: userPos?.[0] ?? null, lon: userPos?.[1] ?? null, ended: false};
    await idb("readwrite", s2 => { s2.put(meta, "live:" + cid); s2.put(meta, "lastlive"); });
    if (hasGeo()) getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; metaPatch(cid, {lat: userPos[0], lon: userPos[1]}); }, () => {}, {timeout: 10000, enableHighAccuracy: true});
    rec = new MediaRecorder(out, Object.assign({videoBitsPerSecond: 1200000, audioBitsPerSecond: 64000}, mime ? {mimeType: mime} : {}));
    rec.ondataavailable = e => { if (e.data && e.data.size) { const k2 = `${cid}:${String(seq++).padStart(6, "0")}`; saving = saving.then(() => idbS("chunks", "readwrite", s2 => s2.put(e.data, k2))).catch(() => toast("Stockage du téléphone plein ?", "bad")); info(); } };
    rec.onstop = () => { if (liveActive === cid) liveActive = null; saving.then(() => metaPatch(cid, {ended: true})).then(() => { livePump(cid); setTimeout(tellPending, 300); }); release(); };
    rec.start(LIVE_SLICE);
    t0 = Date.now(); timer = setInterval(() => { const e = $("#lvt"); if (e) e.textContent = mmss((Date.now() - t0) / 1000); }, 500);
    try { wake = await navigator.wakeLock?.request("screen"); } catch {}
    if (NATIVE && NATIVE.keepScreenOn) NATIVE.keepScreenOn(true);
    if (NOTIF) { liveNotif = true; try { NATIVE.jobNotify("live", "Témoin filme", "La vidéo part sur le serveur pendant que vous filmez", -1, "#/live"); } catch {} }
    $("#rec").classList.add("on"); $("#rec").setAttribute("aria-label", "Arrêter le live");
    const lm = $("#lvmode"); if (lm) lm.hidden = true;   // no photo/video choice while filming
    st(me && !netCode ? "● En direct" : "● Sur le téléphone", me && !netCode ? "rec" : "acc"); livePump(cid);
  };
  // one tap: the SMS to the trusted person, ready with the position and the live link (works without internet)
  let sosUrl = "";
  const sendSos = async (pr, kind) => {
    const refresh = ms => new Promise(ok => {
      const t = setTimeout(() => ok(userPos), ms);
      if (!hasGeo()) { clearTimeout(t); return ok(userPos); }
      getPos(p => { clearTimeout(t); userPos = [p.coords.latitude, p.coords.longitude]; ok(userPos); }, () => { clearTimeout(t); ok(userPos); }, {timeout: ms, maximumAge: 30000, enableHighAccuracy: true});
    });
    const pos = userPos ? await refresh(700) : await refresh(2500);
    let url = sosUrl;
    if (!url && rid && me && !netCode) {
      try { const j = await Promise.race([api(`api/reports/${rid}/share`, {}), sleep(1800).then(() => null)]); if (j) url = sosUrl = location.origin + location.pathname.replace(/[^/]*$/, "") + j.path; } catch {}
    }
    const msg = `${kind ? `SIGNALEMENT (${SIGNALS[kind]}) : je filme.` : "URGENCE : je filme et j'ai peut-être besoin d'aide."}${pos ? ` Ma position : https://maps.google.com/?q=${pos[0].toFixed(5)},${pos[1].toFixed(5)}` : " Position inconnue."}${url ? ` Ma vidéo en direct (lien privé, ne le partage pas) : ${url}` : ""} Appelle-moi, ou le 112.`;
    if (pr.phone) location.href = `sms:${pr.phone}?body=${encodeURIComponent(msg)}`;
    else if (NATIVE) NATIVE.share("Urgence", msg);
    else if (navigator.share) navigator.share({text: msg}).catch(() => {});
    else { await copyText(msg); toast("Message copié."); }
  };
  // black screen: nothing visible, the camera keeps recording; a double tap brings the screen back
  { const blk = $("#blk"); let lastTap = 0;
    $("#lvdark").onclick = () => { blk.hidden = false; buzz(); };
    blk.addEventListener("click", () => { const n = Date.now(); if (n - lastTap < 450) blk.hidden = true; lastTap = n; }); }
  $("#lvsos").onclick = () => {
    const pr = P.get("proche", null);
    if (hasGeo()) getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; }, () => {}, {timeout: 8000, maximumAge: 30000, enableHighAccuracy: true});
    buzz(true);
    let kind = "";
    sheet(`<h3 class="sos-h">${ic("pin")} Signaler sur la carte</h3>
      
      ${sigChips()}
      ${pr ? `<label class="sigsms"><input type="checkbox" id="sigsms" checked> Prévenir aussi ${esc(pr.name)} par SMS</label>` : ""}
      <button class="btn primary block" id="sigok" disabled>Choisissez ce que vous signalez</button>
      <a class="btn block sos-112" href="tel:112">${ic("phone", "sm")}Appeler le 112</a>
      <button class="btn ghost block" id="sosno">Annuler</button>`, (panel, close) => {
      $("#sosno", panel).onclick = close;
      const ok = $("#sigok", panel);
      $$(".sigk .chip", panel).forEach(b => b.onclick = () => {
        kind = b.dataset.k; $$(".sigk .chip", panel).forEach(x => x.classList.toggle("on", x === b));
        ok.disabled = false; ok.innerHTML = `${sgIc(kind, "sm")}Signaler : ${SIGNALS[kind]}`;
      });
      ok.onclick = async () => {
        if (!kind) return;
        ok.disabled = true; ok.innerHTML = '<span class="spin"></span>';
        const sms = $("#sigsms", panel) && $("#sigsms", panel).checked;
        let pos = userPos;
        if (hasGeo()) pos = await new Promise(res => { const t = setTimeout(() => res(userPos), 2500); getPos(p => { clearTimeout(t); userPos = [p.coords.latitude, p.coords.longitude]; res(userPos); }, () => { clearTimeout(t); res(userPos); }, {timeout: 2500, maximumAge: 30000, enableHighAccuracy: true}); });
        if (!pos) { toast("Position inconnue : activez la localisation pour signaler.", "bad"); }
        else {
          try { await api("api/signal", {kind, lat: pos[0], lon: pos[1]}, 8000); toast(`Signalé sur la carte pendant ${SIGNAL_MIN} min.`); }
          catch (e) { toast(netCode ? "Pas de réseau : le point n'a pas pu partir sur la carte." : e.message, "bad"); }
        }
        if (sms) { try { await sendSos(pr, kind); } catch { toast("SMS impossible : appelez votre proche ou le 112.", "bad"); } }
        close();
      };
    });
  };
  const stop = () => {
    if (!rec || stopping) return;
    stopping = true; clearInterval(timer);
    try { rec.stop(); } catch {}
    st("Envoi des derniers morceaux…", "acc");
    if (NOTIF) { try { NATIVE.jobNotify("upload", "Envoi de la fin de la vidéo", "Vous pouvez quitter l'appli, ça continue", -1, "#/live"); } catch {} }
    const b = $("#rec"); if (b) { b.classList.remove("on"); b.disabled = true; }
    const ie = $("#lvi"); if (ie) { ie.classList.remove("warn"); ie.innerHTML = CLOUD_UP("lg"); }
  };
  // ---- photo mode: the shutter takes a still from the live preview (zoom included) and sends it like a picked photo
  let mode = P.get("lvmode", "video") === "photo" ? "photo" : "video", shooting = false;
  const paintMode = () => {
    $$("#lvmode [data-m]").forEach(b => b.classList.toggle("on", b.dataset.m === mode));
    const r = $("#rec"); if (!r) return;
    r.classList.toggle("photo", mode === "photo");
    r.setAttribute("aria-label", mode === "photo" ? "Prendre la photo" : "Démarrer le live");
    if (!rec) st(mode === "photo" ? "Photo" : "Prêt");
  };
  $$("#lvmode [data-m]").forEach(b => b.onclick = () => { if (rec) return; mode = b.dataset.m; P.set("lvmode", mode); buzz(); paintMode(); });
  paintMode();
  const takePhoto = async () => {
    if (shooting) return;
    if (!cam || !lv.videoWidth) return toast("La caméra n'est pas prête.", "bad");
    shooting = true;
    try {
      const vw = lv.videoWidth, vh = lv.videoHeight, z = hw ? 1 : zoom, sw = vw / z, sh = vh / z;
      const c = document.createElement("canvas"); c.width = Math.round(sw); c.height = Math.round(sh);
      c.getContext("2d").drawImage(lv, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, c.width, c.height);
      const blob = await new Promise(ok => c.toBlob(ok, "image/jpeg", 0.92));
      if (!blob) throw new Error("capture");
      const box = $("#lvbox"); if (box) { box.classList.add("flash"); setTimeout(() => box.classList.remove("flash"), 180); }
      buzz(true);
      const file = new File([blob], `photo-${Date.now()}.jpg`, {type: "image/jpeg", lastModified: Date.now()});
      if (!me) { toast("Connectez-vous pour envoyer la photo.", "bad"); shooting = false; return; }
      quickSend({file, url: null, dur: null}, file);   // goes to the processing page; the camera is released when the page changes
    } catch { shooting = false; toast("Photo impossible. Réessayez.", "bad"); }
  };
  $("#rec").onclick = () => mode === "photo" && !rec ? takePhoto() : rec ? stop() : start();
  // the cross: during a live it stops and saves (never loses what was filmed); otherwise it just leaves
  $("[data-close]", top_).onclick = () => rec ? stop() : goBack();
  // front / back. With two cameras on, just swap which one is big.
  $("#lvflip").onclick = async () => {
    if (busy || !cam) return;
    if (cam2) { [cam, cam2] = [cam2, cam]; facing = other(facing); lv.srcObject = cam; lv2.srcObject = cam2; const z = zoom; setMain(cam); applyZoom(z); return; }
    busy = true; const was = facing;
    stopS(cam);
    try { facing = other(was); setMain(await openCam(facing)); }
    catch { facing = was; try { setMain(await openCam(was)); } catch {} toast("Impossible d'ouvrir l'autre caméra.", "bad"); }
    busy = false;
  };
  $("#lvdual").onclick = async () => {
    if (busy || !cam) return;
    if (cam2) { stopS(cam2); cam2 = null; lv2.hidden = true; $("#lvdual").classList.remove("on"); return; }
    busy = true;
    try {
      const s2 = await openCam(other(facing));
      await sleep(800);
      if (cam.getVideoTracks().some(t => t.readyState === "ended")) throw new Error("main closed");
      cam2 = s2; lv2.srcObject = s2; lv2.hidden = false; preview(); $("#lvdual").classList.add("on");
    } catch {
      if (cam && cam.getVideoTracks().some(t => t.readyState === "ended")) { try { setMain(await openCam(facing)); } catch {} }
      toast("Votre téléphone ne permet pas de filmer avec les deux caméras en même temps.", "bad");
    }
    busy = false;
  };
  // pinch to zoom, tap on the 1× button to reset
  let pinch = null;
  const dist = t => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
  const box = $("#lvbox");
  box.addEventListener("touchstart", e => { if (e.touches.length === 2) pinch = {d: dist(e.touches), z: zoom}; }, {passive: true});
  box.addEventListener("touchmove", e => { if (pinch && e.touches.length === 2) { e.preventDefault(); applyZoom(pinch.z * dist(e.touches) / pinch.d); } }, {passive: false});
  box.addEventListener("touchend", e => { if (e.touches.length < 2) pinch = null; });
  $("#lvz").onclick = () => applyZoom(zoom >= 1.9 ? 1 : 2);
  const onVis = () => { if (!document.hidden && cam && cam.getVideoTracks().some(t => t.readyState === "ended" || t.muted)) reopen(); };
  document.addEventListener("visibilitychange", onVis);
  cleanup.push(() => document.removeEventListener("visibilitychange", onVis));
}

/* ---------- NEW REPORT WIZARD ---------- */
const STEPS = ["Vidéo", "Type", "Où ?", "Quand ?", "Vous êtes…", "Qui est impliqué ?", "Ce qu'on voit", "Blessé·e ?", "Description", "Vérifier"];
function newDraft() {
  return {step: 0, file: null, url: null, kind: null, dur: null, lat: null, lon: null, zoom: null, place: "", ts: null, tsSource: null, approx: false,
    involved: null, tags: [], injured: null, role: "temoin", text: "", consent: false, violence: null};
}
const toLocalInput = ms => new Date(ms - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);

// The draft (file included) is kept in IndexedDB: a reload, the login detour or Android closing the app in the background loses nothing.
function idbS(store, mode, fn) {
  return new Promise((ok, ko) => {
    let rq; try { rq = indexedDB.open("temoin", 2); } catch (e) { return ko(e); }
    rq.onupgradeneeded = () => { for (const n of ["kv", "chunks"]) if (!rq.result.objectStoreNames.contains(n)) rq.result.createObjectStore(n); };
    rq.onerror = () => ko(rq.error);
    rq.onsuccess = () => {
      const db = rq.result, tx = db.transaction(store, mode), r = fn(tx.objectStore(store));
      tx.oncomplete = () => { db.close(); ok(r && r.result); };
      tx.onerror = tx.onabort = () => { db.close(); ko(tx.error); };
    };
  });
}
const idb = (mode, fn) => idbS("kv", mode, fn);
const saveDraft = () => { if (!draft || draft.demo || draft.rid) return; const {url, ...keep} = draft; idb("readwrite", st => st.put(keep, "draft")).catch(e => console.warn("draft save failed", e && e.name, e && e.message)); };
const dropDraft = () => idb("readwrite", st => st.delete("draft")).catch(() => {});
let draftChecked = false;
const fname = d => d.file ? d.file.name : "manif.mp4";
const short = (t, n) => t.length > n ? t.slice(0, n - 1) + "…" : t;

function wizard(demoStep) {
  if (!draft && demoStep == null && !draftChecked) {
    draftChecked = true;
    setView("", {focus: true});
    idb("readonly", st => st.get("draft")).then(v => {
      if (v && (v.file || v.text)) { draft = Object.assign(newDraft(), v); if (draft.file) draft.url = URL.createObjectURL(draft.file); toast("Brouillon repris."); }
    }).catch(e => console.warn("draft read failed", e && e.name, e && e.message)).finally(() => { if (location.hash.startsWith("#/new")) wizard(); });
    return;
  }
  if (!draft) draft = newDraft();
  if (demoStep != null) { // static preview of a step (screenshots / design review)
    Object.assign(draft, {demo: true, step: demoStep, lat: 43.2965, lon: 5.37, zoom: 15, ts: Date.now() / 1000 - 1800, tsSource: "video", place: "Quai du Port",
      involved: "police_nationale", tags: ["interpellation", "plaquage"], injured: "inconnu", text: "Trois agents plaquent un homme au sol devant la mairie. Il ne résistait pas.", dur: 15, kind: "video"});
    if (demoStep === 0 && new URLSearchParams(location.hash.split("?")[1]).get("vide") !== null) Object.assign(draft, {demo: false, kind: null});
  }
  const d = draft, n = Math.min(d.step, STEPS.length - 1);
  const first = d.rid ? 1 : 0;   // live / edit mode: the video is already on the server
  const steps = STEPS.map((_, k) => k).filter(k => !(d.rid && k === 0) && !(!d.rid && k === 8) && !(d.violence === false && (k === 4 || k === 6)));
  topBar({title: d.rid ? (d.pub ? "Publier" : d.live ? "Infos du live" : "Modifier") : STEPS[n], close: true, actions: `<span class="pill" style="margin-right:10px">${steps.indexOf(n) + 1} / ${steps.length}</span>`});
  $("[data-close]", top_).onclick = () => {
    if (d.rid) { const id = d.rid; draft = null; return goTo("#/report/" + id, true); }
    if (!d.file && !d.text) { draft = null; dropDraft(); return history.length > 1 ? history.back() : (location.hash = "#/map"); }
    sheet(`<h3>Abandonner ce signalement ?</h3><p class="help" style="margin-bottom:18px">La vidéo et ce que vous avez rempli seront retirés de l'appli (pas de votre téléphone).</p><button class="btn danger block" id="yes">Abandonner</button><button class="btn ghost block" id="no">Continuer le signalement</button>`,
      (p, close) => { $("#no", p).onclick = close; $("#yes", p).onclick = () => { close(); if (d.url) URL.revokeObjectURL(d.url); draft = null; dropDraft(); location.hash = "#/map"; }; });
  };
  const bar = `<div class="prog"><i style="width:${(n + 1) / STEPS.length * 100}%"></i></div>`;
  const page = (inner, label = "Continuer", extra = "") => `<div class="wiz">${bar}<div class="step">${inner}</div>
    <div class="dock">${n > first ? `<button class="btn icon" id="prev" aria-label="Précédent">${ic("back")}</button>` : ""}<button class="btn primary" id="next" ${extra}>${label}</button></div></div>`;
  // the description is asked after blurring (publish wizard on a dossier), so the AI can describe the blurred video: not in the first upload form
  const seq = ++wizSeq;   // an AI answer that arrives after the user moved on must not pop a sheet over another screen
  wizAt = performance.now();
  const go = k => {
    if (d.violence === false) { if (k === 4) k = n < 4 ? 5 : 3; else if (k === 6) k = n < 6 ? 7 : 5; }
    if (!d.rid && k === 8) k = n < 8 ? 9 : 7;
    d.step = k; saveDraft(); wizard();
  };
  const err = msg => toast(msg, "bad");

  if (n === 0) {
    const has = d.file || d.demo;
    const pv = has ? `<div class="preview">${d.url ? (d.kind === "video" ? `<video src="${d.url}#t=0.1" controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline muted preload="metadata"></video>` : `<img src="${d.url}" alt="">`) : `<img src="thumb/1" alt="" onerror="this.remove()">`}</div>
      <div class="fileline">${ic(d.kind === "image" ? "image" : "video", "sm")}<span class="grow">${esc(short(fname(d), 26))} · ${d.file ? mb(d.file.size) : "8 Mo"}${d.dur ? " · " + mmss(d.dur) : ""}</span><label class="btn sm" for="file">Changer</label></div>
      ${d.dur > 180 ? `<div class="notice warn">${ic("alert")}<div>La vidéo dure plus de 3 min : seules les 3 premières minutes seront publiées.</div></div>` : ""}`
      : `<div class="pickers">
          ${canLive() ? `<a class="drop live-drop" href="#/live">${ic("video")}<b>Filmer en live</b><small>Envoyé au fur et à mesure : sauvegardé même si le téléphone est pris</small></a>`
            : `<label class="drop" for="cam">${ic("video")}<b>Filmer maintenant</b><small>Ouvre la caméra</small></label>`}
          <label class="drop alt" for="file">${ic("image")}<b>Choisir une vidéo ou une photo</b><small>Depuis la galerie · 150 Mo max</small></label></div>`;
    setView(page(`<h2>Ce que vous avez filmé</h2>
      ${pv}<input type="file" id="file" accept="video/*,image/*" class="sr"><input type="file" id="cam" accept="video/*" capture="environment" class="sr">
      <div class="notice">${ic("lock")}<div>La vidéo devient un <b>dossier privé</b>. Une copie <b>floutée</b> est préparée au cas où vous voudriez la publier, et l'original envoyé est <b>supprimé du serveur</b> : gardez-le sur votre téléphone.</div></div>
      <div class="notice">${ic("lock")}<div>Gardez la vidéo d'origine sur votre téléphone : c'est votre preuve, avec sa date.</div></div>`), {focus: true});
    const pick = e => {
      const f = e.target.files[0]; if (!f) return;
      if (f.size > 150 * 1024 * 1024) return err("Fichier trop lourd (150 Mo max).");
      if (d.url) URL.revokeObjectURL(d.url);
      Object.assign(d, {file: f, url: URL.createObjectURL(f), kind: f.type.startsWith("image") ? "image" : "video", dur: null, demo: false});
      if (f.lastModified && (!d.ts || d.tsSource === "video")) { d.ts = f.lastModified / 1000; d.tsSource = "video"; }
      if (d.kind === "video") {
        const v = document.createElement("video"); v.preload = "metadata"; v.src = d.url;
        v.onloadedmetadata = () => { d.dur = isFinite(v.duration) ? v.duration : null; saveDraft(); if (d.step === 0 && location.hash.startsWith("#/new")) wizard(); };
      }
      if (!d.rid && !d.demo) return quickSend(d, f);
      saveDraft(); wizard();
    };
    $("#file").onchange = pick; $("#cam").onchange = pick;
    $("#next").onclick = () => (d.file || d.demo) ? go(1) : err("Ajoutez une vidéo ou une photo.");   // -> Type
  }

  if (n === 1) {   // Type
    const card = (v, icon, t, sub) => `<button class="typecard ${v ? "red" : ""} ${d.violence === v ? "on" : ""}" data-type="${v ? 1 : 0}">${ic(icon, "lg")}<b>${t}</b><small>${sub}</small></button>`;
    setView(page(`<h2>Quel type de vidéo ?</h2>
      <div class="typecards">${card(false, "video", "Vidéo normale", "Manifestation, rassemblement, événement, ambiance…")}${card(true, "alert", "Avec violences", "Coups, interpellation violente, agression… Apparaît en rouge.")}</div>`), {focus: true});
    $$("[data-type]").forEach(b => b.onclick = () => { d.violence = b.dataset.type === "1"; saveDraft(); $$("[data-type]").forEach(x => x.classList.toggle("on", x === b)); setTimeout(() => go(2), 160); });
    const pvT = $("#prev"); if (pvT) pvT.onclick = () => go(0);
    $("#next").onclick = () => d.violence == null ? err("Choisissez le type de vidéo.") : go(2);
  }

  if (n === 2) {   // Où
    setView(page(`<h2>Où ?</h2>
      <div class="pick"><div id="pickmap"></div><div class="centerpin">${ic("pin")}</div><button class="fbtn" id="gps" aria-label="Ma position">${ic("locate")}</button></div>
      <div class="field"><label for="place">Repère <span class="opt">facultatif</span></label><input class="input" id="place" maxlength="80" placeholder="ex. sortie du métro, place de la mairie" value="${esc(d.place)}"></div>`), {focus: true, anim: false});
    const pm = L.map("pickmap", {zoomControl: false}).setView(d.lat != null ? [d.lat, d.lon] : (userPos || [46.6, 2.4]), d.zoom || (userPos ? 16 : 6));
    cleanup.push(() => pm.remove());
    TILE().addTo(pm);
    $("#gps").onclick = () => hasGeo() ? getPosBtn($("#gps"), 
      p => { userPos = [p.coords.latitude, p.coords.longitude]; pm.setView(userPos, 17); }, () => err("Position refusée."), {timeout: 8000, enableHighAccuracy: true}) : err("Position indisponible.");
    if (d.lat == null && hasGeo()) getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; if ($("#pickmap") && d.lat == null) pm.setView(userPos, 16); }, () => {}, {timeout: 6000});
    const save = () => { const c = pm.getCenter(); d.lat = c.lat; d.lon = c.lng; d.zoom = pm.getZoom(); d.place = $("#place").value.trim(); };
    const pv0 = $("#prev"); if (pv0) pv0.onclick = () => { save(); go(1); };
    $("#next").onclick = () => {
      save();
      if (d.zoom < 12) { $(".pick").scrollIntoView({block: "center", behavior: "smooth"}); return err("Zoomez sur le lieu exact (rue ou place)."); }
      if (PII.test(d.place)) return err("Pas de numéro, email ni lien dans le repère.");
      go(3);
    };
  }

  if (n === 3) {   // Quand
    const now = Date.now() / 1000;
    const quick = [[d.live ? "live" : "video", d.live ? "Début du live" : "Heure de la vidéo"], ["0", "Maintenant"], ["1800", "Il y a 30 min"], ["3600", "Il y a 1 h"], ["10800", "Il y a 3 h"]]
      .filter(q => q[0] === "live" ? !!d.liveTs : q[0] !== "video" || d.file?.lastModified || d.demo);
    if (!d.ts) { d.ts = now; d.tsSource = "0"; }
    setView(page(`<h2>Quand ?</h2>
      <div class="chips">${quick.map(([k, l]) => `<button class="chip ${d.tsSource === k ? "on" : ""}" data-q="${k}">${l}</button>`).join("")}</div>
      <div class="field" style="margin-top:16px"><label for="dt">Date et heure</label><input class="input" type="datetime-local" id="dt" value="${toLocalInput(d.ts * 1000)}" max="${toLocalInput(Date.now() + 60000)}"></div>
      <label class="switch"><span>Je ne suis pas sûr·e de l'heure exacte</span><input type="checkbox" id="ap" ${d.approx ? "checked" : ""}></label>`), {focus: true});
    $$("[data-q]").forEach(b => b.onclick = () => {
      const k = b.dataset.q;
      d.ts = k === "live" ? d.liveTs : k === "video" ? (d.file ? d.file.lastModified / 1000 : now - 1800) : Date.now() / 1000 - +k; d.tsSource = k;
      $("#dt").value = toLocalInput(d.ts * 1000); $$("[data-q]").forEach(x => x.classList.toggle("on", x === b));
    });
    $("#dt").oninput = () => { d.tsSource = null; $$("[data-q]").forEach(x => x.classList.remove("on")); };
    const save = () => { const v = new Date($("#dt").value).getTime(); if (!isNaN(v)) d.ts = v / 1000; d.approx = $("#ap").checked; };
    $("#prev").onclick = () => { save(); go(2); };
    $("#next").onclick = () => { save(); if (d.ts > Date.now() / 1000 + 300) return err("La date est dans le futur."); go(4); };
  }

  // one big choice per screen; a tap answers and goes on
  const choice = (title, help, groups, key, nextK) => {
    setView(page(`<h2>${title}</h2>${help ? `<p class="help">${help}</p>` : ""}
      ${groups.map(([gt, keys]) => `${gt ? `<div class="sublabel" style="margin:18px 0 8px">${gt}</div>` : `<div style="height:12px"></div>`}<div class="chcs">${keys.map(k =>
        `<button class="chc ${d[key] === k ? "on" : ""}" data-v="${k}"><span class="chl">${key === "involved" && INVOLVED_ICON[k] ? ic(INVOLVED_ICON[k]) : ""}${groupsLabel(key, k)}</span>${d[key] === k ? ic("check", "sm") : ""}</button>`).join("")}</div>`).join("")}`), {focus: true});
    $$("[data-v]").forEach(b => b.onclick = () => { d[key] = b.dataset.v; saveDraft(); $$("[data-v]").forEach(x => x.classList.toggle("on", x === b)); setTimeout(() => { if (seq === wizSeq) go(nextK); }, 160); });
    $("#prev").onclick = () => go(n - 1);
    $("#next").onclick = () => { if (d[key] == null) return err("Choisissez une réponse (« Je ne sais pas » est possible)."); go(nextK); };
  };
  const groupsLabel = (key, k) => ({role: ROLE, involved: INVOLVED, injured: INJ})[key][k];
  if (n === 4) choice("Vous êtes…", "", [["", Object.keys(ROLE)]], "role", 5);
  if (n === 5) choice("Qui est impliqué ?", "Les personnes qui commettent les violences, ou qui interviennent, sur la vidéo.", INVOLVED_GROUPS, "involved", 6);
  if (n === 7) choice("Quelqu'un est-il blessé ?", "", [["", Object.keys(INJ)]], "injured", 8);

  if (n === 6) {   // Ce qu'on voit (several answers)
    setView(page(`<h2>Ce qu'on voit</h2>
      <div class="chips" style="margin-top:14px">${Object.entries(TAGS).map(([k, v]) => `<button class="chip ${d.tags.includes(k) ? "on" : ""}" data-tag="${k}">${d.tags.includes(k) ? ic("check", "sm") : ""}${v}</button>`).join("")}</div>`), {focus: true});
    $$("[data-tag]").forEach(b => b.onclick = () => {
      const k = b.dataset.tag; d.tags = d.tags.includes(k) ? d.tags.filter(t => t !== k) : [...d.tags, k];
      b.classList.toggle("on"); b.innerHTML = (d.tags.includes(k) ? ic("check", "sm") : "") + TAGS[k]; saveDraft();
    });
    $("#prev").onclick = () => go(5);
    $("#next").onclick = () => go(7);
  }

  if (n === 8) {   // Description
    setView(page(`<h2>Description</h2>
      <div class="field"><label for="tx">Description <span class="counter" id="cnt">${d.text.length} / 800</span></label>
        <div class="txbubble"><textarea id="tx" maxlength="800" rows="5" placeholder="Ex. : Trois personnes en frappent une autre devant la mairie. Elle ne se défendait pas. Ça a duré environ deux minutes.">${esc(d.text)}</textarea>
          <button class="txai" id="aiw" type="button" aria-label="Proposition de l'IA" title="Proposition de l'IA">${ic("spark", "sm")}<span>IA</span></button></div>
        <div class="txfoot"><span class="help" id="txh">Pas de noms, de numéros ni de liens.</span></div>
        </div>`), {focus: true});
    const tx = $("#tx");
    let saveT;
    tx.oninput = () => {
      d.text = tx.value; $("#cnt").textContent = `${tx.value.length} / 800`;
      const bad = PII.test(tx.value); $("#txh").classList.toggle("bad", bad);
      $("#txh").textContent = bad ? "Retirez le numéro, l'email ou le lien." : "Pas de noms, de numéros ni de liens.";
      clearTimeout(saveT); saveT = setTimeout(saveDraft, 800);
    };
    $("#aiw").onclick = async () => {
      const b = $("#aiw"); d.text = tx.value.trim();
      const video = d.rid && d.blurred;
      if (!video && d.text.length < 10) return err("Écrivez d'abord quelques mots : l'IA les reformulera. Elle regardera la vidéo une fois floutée.");
      b.disabled = true; b.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>';
      try {
        const ctx = `Impliqués : ${INVOLVED[d.involved] || "non précisé"} ; Ce qu'on voit : ${d.tags.map(t => TAGS[t]).join(", ") || "non précisé"} ; Rôle : ${ROLE[d.role]}`;
        const j = video ? await api(`api/reports/${d.rid}/describe`, {text: d.text, involved: d.involved, tags: d.tags.join(",")})
          : await api("api/ai/describe", {text: d.text, context: ctx});
        if (seq !== wizSeq || !$("#tx") || !$("#sheet").hidden) throw Object.assign(new Error(""), {silent: true});
        sheet(`<h3>${ic("spark")} Proposition de l'IA</h3><p class="help" style="margin-bottom:10px">${j.degraded ? "L'IA n'a pas pu regarder la vidéo pour l'instant (analyse d'images indisponible) : proposition faite d'après " + (d.text ? "votre texte, " : "") + "la date et le lieu" : video ? "D'après la vidéo floutée" + (d.text ? " et votre texte" : "") : "D'après votre texte"}. Vérifiez qu'elle dit bien ce que vous avez vu : l'IA peut se tromper.</p>
          <div class="suggest">${esc(j.text)}</div><button class="btn primary block" id="use">Utiliser ce texte</button><button class="btn ghost block" id="keep">Garder le mien</button>`,
          (p, close) => { $("#keep", p).onclick = close; $("#use", p).onclick = () => { d.text = j.text; tx.value = j.text; tx.oninput(); close(); toast("Texte remplacé."); }; });
      } catch (e) { if (!e.silent && seq === wizSeq) toast(e.message, "bad"); }
      if (seq !== wizSeq) return;
      b.disabled = false; b.innerHTML = `${ic("spark", "sm")}<span>IA</span>`;
    };
    $("#prev").onclick = () => { d.text = tx.value.trim(); go(7); };
    const nx = $("#next"), canAI = !!(d.rid && d.blurred);
    let asking = false;
    const label = () => { if (!asking) nx.innerHTML = canAI && !tx.value.trim() ? `${ic("spark", "sm")}Utiliser l'IA` : "Continuer"; };
    tx.addEventListener("input", label);
    label();
    nx.onclick = async () => {
      d.text = tx.value.trim();
      if (canAI && !d.text) {   // nothing written: the AI looks at the blurred video and writes it
        asking = true; nx.disabled = true; nx.innerHTML = `<span class="spin"></span>L'IA regarde la vidéo…`;
        try {
          const j = await api(`api/reports/${d.rid}/describe`, {text: "", involved: d.involved, tags: d.tags.join(",")}, 120000);
          if (seq !== wizSeq) return;
          if (!tx.value.trim()) { tx.value = String(j.text).slice(0, 800); tx.dispatchEvent(new Event("input")); d.text = tx.value; buzz(true); toast(j.degraded ? "L'IA n'a pas pu regarder la vidéo : la date et le lieu sont notés, complétez ce que vous avez vu." : "Texte de l'IA : vérifiez qu'il est juste, puis continuez."); }
        } catch (e) { if (seq === wizSeq) toast(e.message + " Réessayez, ou écrivez la description.", "bad"); }
        if (seq !== wizSeq) return;
        asking = false; nx.disabled = false; label();
        return;
      }
      if (d.text.length && d.text.length < 10) { tx.focus(); return err(canAI ? "Encore quelques mots (10 caractères minimum)." : "Encore quelques mots (10 caractères minimum), ou laissez vide."); }
      if (PII.test(d.text)) return err("Retirez numéros, emails et liens.");
      go(9);
    };
  }

  if (n === 9) {
    const row = (icon, label, val, k) => `<button class="srow" data-go="${k}">${icon}<div><small>${label}</small><span>${val}</span></div>${ic("chev", "chev")}</button>`;
    const thumb = d.url ? (d.kind === "video" ? `<video class="sthumb" src="${d.url}#t=0.1" muted playsinline preload="metadata"></video>` : `<img class="sthumb" src="${d.url}" alt="">`)
      : d.rid ? `<span class="sthumb ph">${ic("video")}</span>` : `<img class="sthumb" src="thumb/1" alt="">`;
    const where = d.place ? d.place + (city(d.lat, d.lon) ? ", " + city(d.lat, d.lon) : "") : city(d.lat, d.lon) || `${d.lat?.toFixed(4)}, ${d.lon?.toFixed(4)}`;
    setView(page(`<h2>Tout est bon ?</h2>
      <div class="summary">
        ${d.rid ? `<div class="srow">${thumb}<div><small>${d.live ? "Live" : "Vidéo"}</small><span>${d.live ? "Déjà envoyé" + (d.dur ? " · " + mmss(d.dur) : "") : "Déjà envoyée"}</span></div></div>`
          : row(thumb, d.kind === "image" ? "Photo" : "Vidéo", `${esc(short(fname(d), 30))}${d.dur ? " · " + mmss(d.dur) : ""}`, 0)}
        ${row(ic(d.violence === false ? "video" : "alert"), "Type", d.violence === false ? "Vidéo normale" : "<b style='color:var(--rec-ink)'>Avec violences</b>", 1)}
        ${row(ic("pin"), "Lieu", esc(where), 2)}
        ${row(ic("clock"), "Moment", cap(full(d.ts)) + (d.approx ? " (approx.)" : ""), 3)}
        ${d.violence === false ? "" : row(ic("user"), "Vous êtes", ROLE[d.role], 4)}
        ${row(ic("shield"), "Impliqués", INVOLVED[d.involved] || "<i style='color:var(--bad)'>À choisir</i>", 5)}
        ${d.violence === false ? "" : row(ic("flag"), "Ce qu'on voit", d.tags.length ? d.tags.map(t => TAGS[t]).join(", ") : "—", 6)}
        ${row(ic("alert"), "Blessé·e", INJ[d.injured] || "<i style='color:var(--bad)'>À choisir</i>", 7)}
        ${d.rid ? row(ic("doc"), "Description", d.text ? esc(d.text) : "<i style='color:var(--mut)'>Vide : l'IA en proposera une</i>", 8) : ""}
      </div>
      <label class="check consent"><input type="checkbox" id="ok" ${d.consent ? "checked" : ""}><span>Je décris des faits, sans nom ni accusation. Le dossier reste <b>privé</b> : je choisirai plus tard si je le publie.</span></label>
      ${me ? "" : `<div class="notice warn">${ic("lock")}<div>Il faut un compte (avec double authentification) pour garder la vidéo à l'abri. Votre brouillon reste enregistré pendant la connexion.</div></div>`}`,
      d.rid ? `${ic("check", "sm")}${d.pub ? "Enregistrer et publier" : "Enregistrer"}` : me ? `${ic("send", "sm")}Envoyer` : "Se connecter et envoyer", d.consent ? "" : "disabled"), {focus: true});
    $$("[data-go]").forEach(b => b.onclick = () => go(+b.dataset.go));
    $("#ok").onchange = e => { d.consent = e.target.checked; $("#next").disabled = !d.consent; saveDraft(); };
    $("#prev").onclick = () => go(8);
    $("#next").onclick = () => {
      if (d.involved == null) { err("Indiquez qui est impliqué."); return go(5); }
      if (d.injured == null) { err("Indiquez si quelqu'un est blessé."); return go(7); }
      if (d.rid && d.blurred && !d.text) { err("Ajoutez une description."); return go(8); }
      if (!$("#ok").checked) return err("Cochez la case pour confirmer.");
      if (d.rid) { $("#next").disabled = true; return saveEdit(); }
      if (!d.file) return err("Aperçu seulement : ajoutez une vraie vidéo.");
      if (!me) { saveDraft(); afterLogin = "#/new"; return location.hash = "#/login"; }
      $("#next").disabled = true;
      submit();
    };
  }
}

const fields = d => ({lat: d.lat, lon: d.lon, event_ts: d.ts, approx: d.approx, place: d.place, involved: d.involved || "inconnu",
  tags: d.tags, injured: d.injured || "inconnu", role: d.role, text: d.text, violence: d.violence !== false});
async function saveEdit() {
  const d = draft;
  try { await api(`api/reports/${d.rid}/edit`, fields(d)); }
  catch (e) { const b = $("#next"); if (b) b.disabled = false; return toast(e.message, "bad"); }
  draft = null; toast("Infos enregistrées.");
  if (d.pub) autoPub = d.rid;
  goTo("#/report/" + d.rid, true);
}
function editReport(r, live, pub) {
  const [lat, lon] = r.exact || [r.lat, r.lon];
  draft = Object.assign(newDraft(), {rid: r.id, blurred: r.blurred !== false, violence: r.violence == null ? null : r.violence !== false, live: !!live, step: 1, kind: "video", dur: r.duration, lat, lon, zoom: lat != null ? 16 : null,
    ts: r.event_ts, tsSource: live ? "live" : null, liveTs: live ? r.event_ts : null, approx: r.approx, place: r.place || "",
    involved: r.involved === "inconnu" ? null : r.involved, tags: r.tags, injured: r.injured === "inconnu" ? null : r.injured, role: r.role, text: r.text || "", consent: true, pub: !!pub});
  navNote("#/report/" + r.id); goTo("#/new", true);
}

// a video picked from the gallery goes straight to the server, as a filmed one does: type, place and description are asked later on its page
async function quickSend(d, f) {
  let r;
  const pos = userPos || null;
  try { r = await api("api/reports", {quick: true, event_ts: f.lastModified ? f.lastModified / 1000 : Date.now() / 1000, lat: pos && pos[0], lon: pos && pos[1]}); }
  catch (e) { if (d.url) URL.revokeObjectURL(d.url); draft = null; dropDraft(); toast(e.message, "bad"); return wizard(); }
  const dd = {file: f, dur: d.dur};
  if (d.url) URL.revokeObjectURL(d.url);
  dropDraft();
  draft = null;
  goTo(`#/processing/${r.id}`, true);
  processing(r.id, dd);
  if (hasGeo() && !pos) getPos(p => { userPos = [p.coords.latitude, p.coords.longitude]; api(`api/reports/${r.id}/edit`, {lat: userPos[0], lon: userPos[1]}).catch(() => {}); }, () => {}, {timeout: 8000});
}

async function submit() {
  const d = draft;
  let r;
  try {
    r = await api("api/reports", {lat: d.lat, lon: d.lon, event_ts: d.ts, approx: d.approx, place: d.place, involved: d.involved || "inconnu",
      tags: d.tags, injured: d.injured || "inconnu", role: d.role, text: d.text, violence: d.violence !== false});
  } catch (e) { const b = $("#next"); if (b) b.disabled = false; return toast(e.message, "bad"); }
  dropDraft();
  draft = null;   // the background job keeps the file; a new #/new starts clean
  goTo(`#/processing/${r.id}`, true);
  processing(r.id, d);
}

/* ---------- BACKGROUND JOBS: upload + censoring, followed by a banner ---------- */
const jobs = new Map();          // report id -> job
const jobSubs = new Set();
let wizSeq = 0, wizAt = 0;
document.addEventListener("click", e => {
  if (performance.now() - wizAt < 350 && e.target.closest && e.target.closest(".wiz .dock button, .wiz [data-v], .wiz [data-type]")) { e.stopImmediatePropagation(); e.preventDefault(); }
}, true);
let autoPub = null;   // set by the publish wizard: opens the confirmation sheet when the dossier reloads
const jobEmit = () => { jobSubs.forEach(f => { try { f(); } catch {} }); renderJobBar(); };
const fmtEta = x => x == null ? "" : x < 10 ? "quelques secondes" : x < 60 ? `~${Math.ceil(x / 5) * 5} s` : x < 3600 ? `~${Math.round(x / 60)} min` : `~${Math.floor(x / 3600)} h ${String(Math.round(x % 3600 / 60)).padStart(2, "0")}`;
const fmtSpeed = b => b >= 1e6 ? (b / 1e6).toFixed(1).replace(".", ",") + " Mo/s" : Math.max(1, Math.round(b / 1e3)) + " Ko/s";
const blurLeft = j => j.eta == null ? null : j.eta - (Date.now() - j.etaAt) / 1000;

function startUpload(id, file, dur) {
  id = String(id);
  const old = jobs.get(id);
  if (old && old.stage !== "fail") return;
  const j = {id, stage: "upload", off: 0, T: file.size, speed: 0, dur, offline: false};
  jobs.set(id, j); jobEmit();
  idb("readwrite", st => st.put({file, dur}, "up:" + id)).catch(() => {});   // an app restart resumes the upload
  const C = 1 << 20;
  const chunk = (off, blob, onp) => new Promise((ok, ko) => {
    const x = new XMLHttpRequest();
    x.open("POST", `api/reports/${id}/media?offset=${off}`);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.setRequestHeader("X-Total-Size", String(j.T));
    x.upload.onprogress = e => e.lengthComputable && onp(e.loaded);
    x.onload = () => { let r = {}; try { r = JSON.parse(x.responseText || "{}"); } catch {} if (x.status === 403 && r.ban) bootError(r.ban.kind === "device" ? "E08" : "E07", r.ban); x.status === 200 ? ok(r) : ko(Object.assign(new Error(r.error || "Erreur"), {status: x.status, offset: r.offset, ban: !!r.ban})); };
    x.onerror = () => ko(Object.assign(new Error("réseau"), {status: 0}));
    x.ontimeout = x.onerror; x.timeout = 120000;
    x.send(blob);
  });
  (async () => {
    let wait = 1000;
    try {
      const st = await api(`api/reports/${id}/upload`);
      if (st.status && st.status !== "awaiting_media") { idb("readwrite", s2 => s2.delete("up:" + id)).catch(() => {}); return watchJob(id); }
      j.off = st.offset || 0;
    } catch (e) { if (e.status === 404) { jobs.delete(id); idb("readwrite", s2 => s2.delete("up:" + id)).catch(() => {}); return jobEmit(); } }
    let lastT = performance.now(), lastB = j.off;
    const prog = b => {
      const now = performance.now(), dt = (now - lastT) / 1000;
      if (dt >= 0.5) { const inst = Math.max(0, b - lastB) / dt; j.speed = j.speed ? 0.7 * j.speed + 0.3 * inst : inst; lastT = now; lastB = b; }
      j.off = b; j.offline = false; jobEmit();
    };
    while (j.off < j.T) {
      try {
        const base = j.off;
        const r = await chunk(base, file.slice(base, base + C), p => prog(base + p));
        j.off = r.offset; wait = 1000;
        if (r.done) break;
      } catch (e) {
        if (e.status === 409 && e.offset != null && !/même fichier/.test(e.message)) { j.off = e.offset; continue; }
        if (e.ban) return;   // banned: the ban screen is up, the upload stays queued on the phone
        if (e.status === 403) break;   // already complete on the server (a reply got lost)
        if (e.status && ![408, 429, 500, 502, 503, 504].includes(e.status)) { j.stage = "fail"; j.msg = e.message; jobEmit(); return; }
        j.offline = true; j.speed = 0; jobEmit();
        await Promise.race([sleep(wait), new Promise(ok => window.addEventListener("online", ok, {once: true}))]);
        wait = Math.min(wait * 2, 30000);
        try { j.off = (await api(`api/reports/${id}/upload`)).offset; lastB = j.off; lastT = performance.now(); } catch {}
      }
    }
    idb("readwrite", s2 => s2.delete("up:" + id)).catch(() => {});
    watchJob(id);
  })();
}

function watchJob(id) {
  id = String(id);
  let j = jobs.get(id);
  if (!j) { j = {id}; jobs.set(id, j); }
  if (j.watching) return;
  j.watching = true; j.stage = "blur"; jobEmit();
  (async () => {
    while (true) {
      try {
        const r = await api("api/reports/" + id);
        j.live = r.live;
        if (r.status === "review") { j.stage = "ready"; j.verdict = r.ai_verdict; break; }
        if (r.status === "failed") { j.stage = "fail"; j.msg = r.fail_reason; break; }
        if (r.status === "processing") {
          j.stage = "blur"; j.ahead = r.queue_ahead;
          if (r.eta != null) { j.eta = r.eta; j.etaAt = Date.now(); j.etaTotal = r.eta_total || Math.max(j.etaTotal || 0, r.eta); }
        } else if (r.status === "live") j.stage = "live";
        else { jobs.delete(id); jobEmit(); return; }
        jobEmit();
      } catch (e) { if (e.status === 404) { jobs.delete(id); jobEmit(); return; } }
      await sleep(2500);
    }
    j.watching = false;
    const here = location.hash.split("?")[0];
    jobEmit();   // on the processing screen or the video page the button turns into "Continuer": the person decides when to go on
    if (j.stage === "ready" && !document.hidden && here !== "#/processing/" + id && here !== "#/report/" + id) toast("Vidéo prête.");
  })();
}

async function startQuiz(id) {
  try {
    const r = await api("api/reports/" + id);
    if (r.mine && r.status === "review" && r.blurred !== false) return editReport(r, r.live, true);
  } catch {}
  if (location.hash.split("?")[0] === "#/report/" + id) reportView(id); else goTo("#/report/" + id, true);
}

async function resumeJobs() {
  if (!me) return;
  try {
    const keys = await idb("readonly", st => st.getAllKeys(IDBKeyRange.bound("up:", "up:￿")));
    for (const k of keys) { const v = await idb("readonly", st => st.get(k)); if (v && v.file) startUpload(k.slice(3), v.file, v.dur); }
    const d = await api("api/mine");
    for (const r of d.reports) if (r.status === "processing" && !jobs.has(String(r.id))) watchJob(r.id);
  } catch {}
}

function jobText(j) {
  if (j.stage === "upload") {
    const pct = Math.floor(100 * j.off / j.T), left = j.speed > 1000 ? (j.T - j.off) / j.speed : null;
    return j.offline ? {title: `Envoi en pause · ${pct} %`, sub: "Pas de réseau : reprise automatique", pct, icon: "wifioff"}
      : {title: `Envoi de la vidéo · ${pct} %`, sub: left != null ? `encore ${fmtEta(left)} · ${fmtSpeed(j.speed)}` : "calcul du temps restant…", pct, icon: "spin"};
  }
  if (j.stage === "blur") {
    const left = blurLeft(j);
    const pct = left != null && j.etaTotal ? Math.max(3, Math.min(97, Math.round(100 * (1 - left / j.etaTotal)))) : null;
    return {title: j.ahead ? `En file d'attente · ${j.ahead} avant vous` : "Floutage des visages", sub: left == null ? "calcul du temps restant…" : left > 3 ? `encore ${fmtEta(left)}` : "presque fini…", pct, icon: "spin"};
  }
  if (j.stage === "live") return {title: "Live en cours de réception", sub: "Touchez pour le terminer", icon: "video"};
  if (j.stage === "ready") return {title: "Dossier prêt", sub: "Privé · touchez pour l'ouvrir", icon: "check", cls: "ok"};
  return {title: "Ça n'a pas marché", sub: j.msg || "Touchez pour voir", icon: "alert", cls: "bad"};
}

// ---- phone notification (APK >= 0.5): mirrors the banner so the app can be left in the background
const NOTIF = NATIVE && typeof NATIVE.jobNotify === "function";
let notifLast = "", notifAt = 0, notifJob = null, liveNotif = false;
function nativeJobs() {
  if (!NOTIF || liveNotif) return;
  const act = [...jobs.values()].find(x => ["upload", "blur"].includes(x.stage));
  if (act) {
    const t = jobText(act), key = t.title + "|" + t.sub;
    notifJob = act.id;
    if (key !== notifLast && Date.now() - notifAt > 1500) {
      notifLast = key; notifAt = Date.now();
      try { NATIVE.jobNotify(act.stage, t.title, t.sub || "", t.pct == null ? -1 : t.pct, "#/report/" + act.id); } catch {}
    }
    return;
  }
  if (notifJob) {
    const j = jobs.get(notifJob), id = notifJob; notifJob = null; notifLast = "";
    try {
      if (j && j.stage === "ready") NATIVE.jobDone(document.hidden ? "Vidéo prête" : "", "Touchez pour la voir", "#/report/" + id);
      else if (j && j.stage === "fail") NATIVE.jobDone("La vidéo n'a pas pu être traitée", j.msg || "Touchez pour voir", "#/report/" + id);
      else NATIVE.jobDone("", "", "");
    } catch {}
  }
}
function renderJobBar() {
  nativeJobs();
  const jb = $("#jobbar"); if (!jb) return;
  const here = location.hash.split("?")[0];
  for (const j of [...jobs.values()]) {   // a finished job is done with once its dossier is open, or 10 s after it finished
    if (!["ready", "fail"].includes(j.stage)) continue;
    if (here === "#/report/" + j.id) { jobs.delete(j.id); continue; }
    if (!j.doneAt) j.doneAt = Date.now();
    else if (Date.now() - j.doneAt > 10000) jobs.delete(j.id);
  }
  const list = [...jobs.values()].filter(j => j.stage && here !== "#/processing/" + j.id && here !== "#/live" && here !== "#/report/" + j.id);
  if (!list.length) { jb.hidden = true; jb.dataset.k = ""; return; }
  const j = list.find(x => ["upload", "blur", "live"].includes(x.stage)) || list[0];
  const t = jobText(j), k = `${j.id}|${j.stage}|${t.icon}`;
  if (jb.dataset.k !== k) {   // rebuild only when the job/stage changes (keeps the spinner smooth)
    jb.dataset.k = k; jb.hidden = false; jb.className = t.cls || "";
    jb.innerHTML = `<button class="jbmain"><span class="jbi">${t.icon === "spin" ? '<span class="spin"></span>' : ic(t.icon, "sm")}</span><span class="jbt"><b></b><small></small></span>${ic("chev", "sm")}</button>
      ${["ready", "fail"].includes(j.stage) ? `<button class="jbx" aria-label="Fermer">${ic("close", "sm")}</button>` : ""}<i class="jbp"></i>`;
    $(".jbmain", jb).onclick = () => { if (["ready", "fail"].includes(j.stage)) { jobs.delete(j.id); goTo("#/report/" + j.id); } else goTo(j.stage === "live" ? "#/report/" + j.id : "#/processing/" + j.id + "?vue=1"); };
    const x = $(".jbx", jb); if (x) x.onclick = e => { e.stopPropagation(); jobs.delete(j.id); renderJobBar(); };
  }
  $("b", jb).textContent = t.title;
  $("small", jb).textContent = t.sub + (list.length > 1 ? ` · +${list.length - 1}` : "");
  const p = $(".jbp", jb); p.style.width = t.pct != null ? t.pct + "%" : "0"; p.hidden = t.pct == null;
}
setInterval(() => { const v = [...jobs.values()]; if (v.some(j => j.stage === "upload" || j.stage === "blur")) jobEmit(); else if (v.some(j => j.doneAt)) renderJobBar(); }, 1000);

function processing(id, d, demo) {
  id = String(id);
  topBar({title: "Traitement", close: true});
  if (demo) {
    const T = 8.4e6;
    jobs.set(id, demo === "offline" ? {id, stage: "upload", off: 0.42 * T, T, offline: true, speed: 0}
      : demo === "upload" ? {id, stage: "upload", off: 0.37 * T, T, speed: 640e3}
      : {id, stage: "blur", eta: 48, etaAt: Date.now(), etaTotal: 85, ahead: 0, demo: true});
  } else if (d && d.file) startUpload(id, d.file, d.dur);
  else if (!jobs.has(id) || !["upload"].includes(jobs.get(id).stage)) watchJob(id);
  setView("", {focus: true});
  let key = "";
  const draw = () => {
    const j = jobs.get(id); if (!j || !$(".proc-root")) { if (j && !$(".proc-root") && key) return; }
    if (!j) return;
    const fail = j.stage === "fail", upFail = fail && j.T && j.off < j.T;
    const stage = j.stage === "upload" ? 0 : upFail ? 0 : j.stage === "ready" ? 3 : 1;
    const k2 = `${j.stage}|${j.offline}|${stage}`;
    if (k2 !== key) {
      key = k2;
      const st = i => i < stage ? "done" : i === stage ? (fail ? "fail" : "now") : "";
      const dot = i => i < stage ? ic("check", "sm") : i === stage && j.offline ? ic("wifioff", "sm") : i === stage && !fail && stage < 3 ? '<span class="spin"></span>' : "";
      const vb = `<ol class="vsteps" style="margin:-4px -16px 10px"><li class="ok"><i>${ic("check", "sm")}</i><span>Filmée</span></li><li class="${stage >= 3 ? "ok" : "now"}"><i>${stage >= 3 ? ic("check", "sm") : 2}</i><span>Traitement</span></li><li><i>3</i><span>Infos</span></li></ol>`;
      view.innerHTML = `<div class="proc proc-root">${vb}<h2>${fail ? "Ça n'a pas marché" : stage >= 3 ? "Prêt à vérifier" : ""}</h2>
        ${fail || stage >= 3 ? "" : `<div class="procico">${stage === 0 ? CLOUD_UP("xl") : ic("shield", "xl pulse")}</div>`}
        <div class="pstep ${st(0)}"><div class="pdot">${dot(0)}</div><div style="flex:1;min-width:0"><b>Envoi de la vidéo</b><small id="s0"></small>${stage === 0 && !fail ? '<div class="pbar"><i id="b0"></i></div>' : ""}</div></div>
        <div class="pstep ${st(1)}"><div class="pdot">${dot(1)}</div><div style="flex:1;min-width:0"><b>Floutage des visages</b><small id="s1"></small>${stage === 1 && !fail ? '<div class="pbar"><i id="b1"></i></div>' : ""}</div></div>
        <div class="pstep ${st(3)}"><div class="pdot">${dot(3)}</div><div><b>Dossier privé prêt</b><small>Privé</small></div></div>
        ${!fail && stage === 1 && me ? `<button class="faster" id="pfast">${ic("heart")}<span><b>Marre d'attendre ?</b><small>Chaque pote inscrit avec votre lien fait passer vos vidéos ${Math.round((me.ref_step || 120) / 60)} min plus tôt. Vous : ${me.invites || 0} invité${(me.invites || 0) > 1 ? "s" : ""}.</small></span>${ic("chev", "sm")}</button>` : ""}
        ${fail ? `<a class="btn primary block" href="#/report/${id}" style="margin-top:8px">Voir le signalement</a>`
          : stage >= 3 ? `<button class="btn primary block" id="pcont">${ic("check")}Continuer</button>`
          : `<button class="btn block" id="hide">Masquer</button>`}</div>`;
      const h = $("#hide"); if (h) h.onclick = goBack;
      const pf = $("#pfast"); if (pf) pf.onclick = () => inviteInfo();
      const pc = $("#pcont"); if (pc) pc.onclick = () => { jobs.delete(id); jobEmit(); startQuiz(id); };
    }
    const s0 = $("#s0"), s1 = $("#s1"), b0 = $("#b0"), b1 = $("#b1");
    if (s0) {
      if (stage === 0) {
        const pct = j.T ? Math.floor(100 * j.off / j.T) : 0, left = j.speed > 1000 ? (j.T - j.off) / j.speed : null;
        s0.innerHTML = fail ? esc(j.msg || "Erreur") : j.offline ? `Connexion perdue · reprise auto · ${pct} %`
          : `${pct} % · ${mb(j.off)} sur ${mb(j.T)}${left != null ? ` · <b class="eta">encore ${fmtEta(left)}</b>` : ""}`;
        if (b0) b0.style.width = pct + "%";
      } else s0.textContent = "Terminé";
    }
    if (s1) {
      const left = blurLeft(j);
      if (stage === 0) s1.textContent = "En attente";
      else if (stage === 1 && fail) s1.textContent = j.msg || "Échec";
      else if (stage === 1) {
        s1.innerHTML = left == null ? "Démarrage…" : `${j.ahead ? `En file d'attente (${j.ahead} avant vous) · ` : ""}${left > 3 ? `<b class="eta">encore ${fmtEta(left)}</b>` : "Presque fini…"}`;
        if (b1) b1.style.width = (j.etaTotal && left != null ? Math.max(3, Math.min(97, Math.round(100 * (1 - left / j.etaTotal)))) : 3) + "%";
      } else s1.textContent = j.live ? "Terminé · original gardé en privé" : "Terminé · original supprimé";
    }
  };
  jobSubs.add(draw); cleanup.push(() => jobSubs.delete(draw));
  draw();
}

/* ---------- AUTH ---------- */
function pwScore(p) {
  let s = 0; if (p.length >= 10) s++; if (p.length >= 14) s++; if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++; if (/\d/.test(p)) s++; if (/[^\w\s]/.test(p) || / /.test(p.trim())) s++;
  return p.length < 10 ? Math.min(s, 1) : s;
}
const PW_LABEL = [["Trop court", "var(--bad)"], ["Faible", "var(--bad)"], ["Moyen", "var(--acc)"], ["Bon", "var(--ok)"], ["Très bon", "var(--ok)"], ["Excellent", "var(--ok)"]];
const pwField = (id, auto) => `<div class="inwrap"><input class="input" id="${id}" type="password" autocomplete="${auto}" style="padding-right:50px"><button type="button" class="iconbtn" data-eye="${id}" aria-label="Afficher">${ic("eye")}</button></div>`;
function wireEyes() { $$("[data-eye]").forEach(b => b.onclick = () => { const i = $("#" + b.dataset.eye); i.type = i.type === "password" ? "text" : "password"; }); }
function otpWire(input, submit) {
  input.oninput = () => { input.value = input.value.replace(/\D/g, "").slice(0, 6); if (input.value.length === 6) submit(); };
}

// ---- sign-in: Telegram only. The app opens from the bot; outside Telegram this screen points back to it.
let AUTH = {bot: ""};
const TGW = window.Telegram && window.Telegram.WebApp;
const A2HS_OK = !!(TGW && TGW.initData && TGW.addToHomeScreen);   // Telegram's "Add to Home Screen" (Bot API 8.0+)
function loginView(note = "") {
  if (!(TGW && TGW.initData)) return location.replace("login");   // normal browser: email / Telegram login page
  topBar({title: "", back: true});
  setView(`<div class="auth"><h2>Connexion par Telegram</h2>
    <p class="help">Témoin s'ouvre depuis Telegram. Votre compte est lié à votre identifiant Telegram, rien d'autre : ni nom, ni numéro, ni email ne sont conservés.</p>
    <div class="err" id="e">${esc(note)}</div>
    ${AUTH.bot ? `<a class="btn primary block" href="https://t.me/${esc(AUTH.bot)}?startapp">Ouvrir dans Telegram</a>` : ""}</div>`);
}
async function done(msg) {
  await refreshMe(); toast(msg);
  const n = afterLogin || "#/"; afterLogin = null;
  if (location.hash === n) route(); else goTo(n, true);
}

// put a new photo into a photo button without redrawing the screen (what was typed stays)
const setPhotoBtn = (btn, url) => { if (btn) btn.innerHTML = `<img src="${url}" alt=""><span class="avedit">${ic("image", "sm")}</span>`; };

/* ---------- PROFIL (after sign-up) ---------- */
function profileSetup(then) {
  topBar({title: "Votre profil"});
  const av = avatarGet();
  setView(`<div class="pad"><p class="help" style="margin-top:6px">Votre pseudo apparaît auprès de vos amis, et sur vos vidéos publiées seulement si vous le choisissez. Pas de vrai nom : restez prudent·e.</p>
    <div class="profedit" style="margin-top:14px"><button class="avatar avbtn" id="pph" aria-label="Photo">${av ? `<img src="${av}" alt="">` : ic("user")}<span class="avedit">${ic("image", "sm")}</span></button>
      <div class="field" style="flex:1;margin:0"><label for="pps">Pseudo</label><input class="input" id="pps" maxlength="24" placeholder="ex. Témoin13" value="${esc(me && me.pseudo || "")}"></div></div>
    
    <label class="switch" style="margin:14px 0 4px"><span><b>Montrer mon pseudo et ma photo sur mes vidéos publiées</b><small style="display:block;color:var(--mut)">Désactivé = « Témoin anonyme » (recommandé)</small></span><input type="checkbox" id="apub"></label>
    <div class="err" id="ppe"></div>
    <button class="btn primary block" id="psave" style="margin-top:14px">Continuer</button><button class="btn ghost block" id="pskip" style="margin-top:8px">Plus tard</button></div>`, {focus: true});
  $("#pskip").onclick = () => { api("api/account/onboarded", {}).catch(() => {}); afterGuide(then); };
  $("#pph").onclick = () => { avatarPick.after = url => setPhotoBtn($("#pph"), url); avatarPick(); };
  $("#psave").onclick = async () => {
    const pseudo = $("#pps").value.trim();
    if (pseudo.length < 2) return $("#ppe").textContent = "Choisissez un pseudo (2 caractères minimum).";
    const pub = $("#apub").checked, body = {pseudo, public: pub};
    if (pub && (avatarGet() || "").startsWith("data:")) body.image = avatarGet();
    try { const j = await api("api/account/profile", body); me.pseudo = j.pseudo; me.avatar_public = j.public; afterGuide(then); }
    catch (e) { $("#ppe").textContent = e.message; }
  };
}

function miniMap(el, ll, opts = {}) {
  if (!el || !window.L) return null;
  const mm = L.map(el, Object.assign({zoomControl: false, attributionControl: false}, opts.interactive ? {} : {dragging: false, scrollWheelZoom: false, doubleClickZoom: false, touchZoom: false, boxZoom: false, keyboard: false}))
    .setView(ll, opts.zoom || 13);
  TILE().addTo(mm);
  cleanup.push(() => mm.remove());
  return mm;
}

/* ---------- AMIS ---------- */
async function amisView() {
  topBar({title: "Amis", back: true});
  if (!me) return setView(`<div class="empty">${ic("users")}<h3>Vos amis</h3><p>Connectez-vous pour ajouter des amis : ils sont prévenus quand vous lancez un live.</p></div>`);
  let d; try { d = await api("api/friends"); } catch (e) { return setView(`<div class="empty">${ic("alert")}<h3>Indisponible</h3><p>${esc(e.message)}</p></div>`); }
  const av = f => f.avatar ? `<img class="pav" src="favatar/${f.id}" alt="">` : `<span class="pav anon">${ic("user", "sm")}</span>`;
  const ok = d.friends.filter(f => f.status === "ok"), inc = d.friends.filter(f => f.incoming), out = d.friends.filter(f => f.status === "pending" && !f.incoming);
  setView(`<p class="lede">Vos amis sont prévenus quand vous lancez un live (vous êtes peut-être en danger) ou publiez une vidéo. Et vous, quand eux le font.</p>
    <div class="frcode"><small>Mon code ami</small><b>${esc(d.code)}</b><div class="row2" style="gap:8px"><button class="btn sm" id="cpy">${ic("copy", "sm")}Copier</button><button class="btn sm" id="shr">${ic("share", "sm")}Partager</button></div></div>
    <div class="sublabel">Ajouter un ami</div>
    <form class="askbox" id="addf" style="margin:0 16px"><input class="input" id="fcode" maxlength="12" autocapitalize="characters" placeholder="Son code ami (8 caractères)" autocomplete="off"><button class="send" aria-label="Ajouter">${ic("plus")}</button></form>
    ${inc.length ? `<div class="sublabel">Demandes reçues</div><div class="list">${inc.map(f => `<div class="li">${av(f)}<div><b>${esc(f.name)}</b><small>veut vous ajouter</small></div><button class="btn sm primary" data-acc="${f.id}">Accepter</button><button class="iconbtn" data-rm="${f.id}" aria-label="Refuser">${ic("close", "sm")}</button></div>`).join("")}</div>` : ""}
    <div class="sublabel">Mes amis${ok.length ? ` · ${ok.length}` : ""}</div>
    ${ok.length ? `<div class="list">${ok.map(f => `<div class="li">${av(f)}<div><b>${esc(f.name)}</b><small>${f.live ? `<span style="color:var(--rec);font-weight:700">● En live maintenant</span>` : "Ami·e"}</small></div><button class="iconbtn" data-rm="${f.id}" aria-label="Retirer">${ic("trash", "sm")}</button></div>`).join("")}</div>`
      : `<p class="help pad">Aucun ami</p>`}
    ${out.length ? `<div class="sublabel">Demandes envoyées</div><div class="list">${out.map(f => `<div class="li">${av(f)}<div><b>${esc(f.name)}</b><small>en attente</small></div><button class="iconbtn" data-rm="${f.id}" aria-label="Annuler">${ic("close", "sm")}</button></div>`).join("")}</div>` : ""}
    <div style="height:30px"></div>`);
  $("#cpy").onclick = async () => { try { await copyText(d.code); toast("Code copié."); } catch { toast("Copie impossible.", "bad"); } };
  $("#shr").onclick = async () => { const t = `Ajoute-moi sur Témoin avec mon code ami : ${d.code}`; try { if (NATIVE) NATIVE.share("Mon code ami Témoin", t); else if (navigator.share) await navigator.share({text: t}); else { await copyText(t); toast("Copié."); } } catch {} };
  $("#addf").onsubmit = async e => { e.preventDefault(); try { const j = await api("api/friends/add", {code: $("#fcode").value}); toast(j.status === "ok" ? "Vous êtes maintenant amis." : "Demande envoyée."); amisView(); } catch (x) { toast(x.message, "bad"); } };
  $$("[data-acc]").forEach(b => b.onclick = async () => { await api("api/friends/accept", {id: +b.dataset.acc}).catch(() => {}); toast("Ami ajouté."); amisView(); });
  $$("[data-rm]").forEach(b => b.onclick = async () => { await api("api/friends/remove", {id: +b.dataset.rm}).catch(() => {}); amisView(); });
}

/* ---------- GUIDE ---------- */
const GUIDE = [
  ["rec", "Filmer", "Touchez Filmer : la vidéo part sur le serveur pendant que vous filmez, morceau par morceau. Si on vous prend le téléphone, ce qui est déjà parti est sauvé."],
  ["folder", "Votre dossier privé", "Chaque vidéo devient un dossier que vous seul·e voyez, avec l'heure et le lieu. Complétez les infos quand vous êtes en sécurité."],
  ["users", "Prévenir un proche", "Envoyez à quelqu'un de confiance un lien privé : il voit la vidéo et le lieu, même pendant que vous filmez."],
  ["eye", "Publier, si vous le voulez", "Les visages sont floutés, une IA puis si besoin un humain vérifient, et la vidéo rejoint le Fil. D'autres témoins peuvent ajouter leurs angles."],
  ["scale", "Vos droits", "Numéros d'urgence, fiches « que faire », et une IA pour préparer une plainte, une attestation ou une saisine du Défenseur des droits."],
];
function guideView(step = 0, then = "#/") {
  setTop("");
  const [i, t, txt] = GUIDE[step], last = step === GUIDE.length - 1;
  setView(`<div class="onb">
      <div class="onbhead"><div class="onbdots">${GUIDE.map((_, k) => `<i class="${k === step ? "on" : ""}"></i>`).join("")}</div><span class="pill">${step + 1} / ${GUIDE.length}</span></div>
      <div class="onbic ani a-${i}" aria-hidden="true">${ic(i, "lg")}</div><small style="text-transform:uppercase;letter-spacing:.06em;font-weight:700">Comment marche Témoin</small><h2 style="margin-top:6px">${t}</h2><p>${txt}</p>
      <div class="onbbot">${last ? `<button class="btn primary block" id="gok">C'est parti</button>` : `<button class="btn primary block" id="gnx">Suivant</button><button class="btn ghost block" id="gsk">Passer</button>`}</div></div>`, {focus: true});
  P.set("guide_seen", true);
  const nx = $("#gnx"); if (nx) nx.onclick = () => guideView(step + 1, then);
  const sk = $("#gsk"); if (sk) sk.onclick = () => afterGuide(then);
  const ok = $("#gok"); if (ok) ok.onclick = () => afterGuide(then);
}

/* ---------- ACCOUNT ---------- */
// profile photo: on this phone only (no public profile anywhere in Témoin, so nothing to send to the server)
const avKey = () => "wb_avatar_" + (me ? (me.email || me.provider || "") : "");
const avatarGet = () => { if (me && me.has_avatar) return "api/account/myavatar?v=" + (me.av_v || 0); try { return localStorage.getItem(avKey()); } catch { return null; } };
function avatarPick() {
  const inp = document.createElement("input"); inp.type = "file"; inp.accept = "image/*";
  inp.onchange = () => {
    const f = inp.files[0]; if (!f) return;
    const img = new Image(), url = URL.createObjectURL(f);
    img.onload = () => {
      const c = document.createElement("canvas"), n = 192, k = Math.min(img.width, img.height);
      c.width = c.height = n;
      c.getContext("2d").drawImage(img, (img.width - k) / 2, (img.height - k) / 2, k, k, 0, 0, n, n);
      URL.revokeObjectURL(url);
      const url2 = c.toDataURL("image/jpeg", 0.85);
      try { localStorage.setItem(avKey(), url2); toast(me && me.avatar_public ? "Photo mise à jour, aussi sur vos vidéos publiées." : "Photo enregistrée sur ce téléphone."); } catch { toast("Photo trop lourde.", "bad"); }
      if (me && me.avatar_public) api("api/account/profile", {image: url2}).then(() => { me.has_avatar = true; me.av_v = Date.now(); }).catch(() => {});
      const after = avatarPick.after || accountView; avatarPick.after = null; after(url2);
    };
    img.onerror = () => toast("Image illisible.", "bad");
    img.src = url;
  };
  inp.click();
}
function deleteAccountSheet() {
  const oauth = !!me.provider;
  sheet(`<h3>Supprimer mon compte ?</h3>
    <p class="help" style="margin-bottom:12px">Tout est effacé du serveur, définitivement : vos vidéos et leurs originaux, les liens envoyés à vos proches, vos conversations, zones suivies et alertes. Gardez une copie de vos vidéos avant.</p>
    ${oauth ? `<div class="field"><label for="dc">Tapez SUPPRIMER pour confirmer</label><input class="input" id="dc" autocomplete="off" autocapitalize="characters"></div>`
      : `<div class="field"><label for="dp">Votre mot de passe</label>${pwField("dp", "current-password")}</div>`}
    <div class="err" id="de"></div>
    <button class="btn danger block" id="dyes">Supprimer définitivement</button><button class="btn ghost block" id="dno">Annuler</button>`, (pn, close) => {
    wireEyes();
    $("#dno", pn).onclick = close;
    $("#dyes", pn).onclick = async () => {
      const b = $("#dyes", pn); b.disabled = true;
      try {
        await api("api/account/delete", oauth ? {confirm: $("#dc", pn).value} : {password: $("#dp", pn).value});
        try { localStorage.removeItem(avKey()); } catch {}
        close(); me = null; toast("Compte supprimé."); location.hash = "#/";
      } catch (e) { $("#de", pn).textContent = e.message; b.disabled = false; }
    };
  });
}
// newest first; add a line here with each release
const HISTORY = [
  ["0.23", "18 décembre 2026", ["Bouton Amis sur l'accueil", "Accueil réorganisé : Filmer et Ajouter en haut, puis Signaler et SOS, puis Prévenir mes amis et Alertes", "Bannière « Rendez-vous le 19 décembre » plus discrète", "Connexion avec un email ou un simple pseudo", "Alertes Telegram près de vos zones, avec un « Mode manifestation »", "Balayez à gauche ou à droite pour changer d'onglet", "Le code est public sur GitHub : vous pouvez vérifier ce que fait Témoin", "Partage sur Telegram, WhatsApp et autres applis, avec un nouveau message", "Légal : numéro de la Legal team ajouté, signalements gardés 1 h"]],
  ["0.22", "16 décembre 2026", ["L'écran de ban s'affiche aussi quand le ban tombe pendant que l'appli est ouverte", "Textes d'aide retirés des écrans de publication : interface plus épurée", "Application signée avec une clé de publication"]],
  ["0.21", "16 décembre 2026", ["Une vidéo choisie dans la galerie part tout de suite sur le serveur : les infos se remplissent ensuite", "Limite de 5 Go de vidéos non publiées par compte", "Conditions d'utilisation à accepter au premier lancement", "Écran de ban avec la durée et « Se déconnecter »", "Protection anti-robots à la connexion et à l'inscription", "Chargement sur les boutons « Me localiser »", "Cases de progression : jaune en attente, croix rouge si refusée", "« Aide-nous à grandir » : un bouton pour inviter vos amis"]],
  ["0.20", "16 décembre 2026", ["Pendant le floutage, la page de la vidéo garde sa carte « Publier » avec la progression dans le bouton", "« Mes vidéos » garde la vignette pendant le traitement", "Icônes dans « Qui est impliqué ? » et dans « Signaler »", "« Signaler » remplace « Urgence » : choisissez quoi signaler, un point reste 20 min sur la carte", "Le SMS à un proche devient une option du signalement"]],
  ["0.19", "7 décembre 2026", ["« Préparer la publication » ouvre l'écran Traitement", "« Impliqués » et « Blessé·e » demandés pour toutes les vidéos", "La barre de floutage ne repart plus à zéro", "Les questions s'enchaînent après le floutage", "Description : « Utiliser l'IA » quand elle est vide", "Un seul bouton « Urgence » pendant qu'on filme", "Urgence : glisser pour envoyer, bouton 112", "Partie « Administration » dans Moi pour les modérateurs"]],
  ["0.18", "7 décembre 2026", ["Même barre transparente en Défiler et en Liste", "Likes instantanés avec animation et vibration", "Panneaux qui glissent, à fermer d'un geste", "Bouton retour d'Android et plein écran vidéo réparés", "Icône du thème clair réparée"]],
  ["0.17", "7 décembre 2026", ["Fil en plein écran, beaucoup plus épuré", "Les boutons de volume du téléphone activent le son", "« Ignorer pour toujours » sur l'avertissement des vidéos avec violences"]],
  ["0.16", "7 décembre 2026", ["Mot de passe oublié", "Avertissement avant les vidéos avec violences, avec leur contenu", "Une seule icône pour alertes, messages et amis", "Tri de la liste dans un menu"]],
  ["0.15", "7 décembre 2026", ["La vidéo reprend quand on ferme un menu", "Détails en panneau, sans quitter la vidéo", "Toucher pour mettre en pause, deux fois pour soutenir, barre de progression", "Vidéos avec violences cachées jusqu'à « Voir »", "Bouton d'enregistrement rond"]],
  ["0.14", "7 décembre 2026", ["Commentaires, partage et signalement dans le fil", "Compte obligatoire", "« Défiler » remplace « Reels », mini plan dans un coin", "Retrait du floutage à la main"]],
  ["0.13", "7 décembre 2026", ["Fil en plein écran ou en liste", "Mini plan, vidéos proches d'abord, déjà vues masquées", "Profil des auteurs qui choisissent de se montrer", "Bouton « Urgence » pendant qu'on filme"]],
  ["0.12", "7 décembre 2026", ["Carte « Envoyer maintenant » pour les vidéos restées sur le téléphone", "Rappel Android quand le réseau revient", "Nouvel accès par lien d'invitation (plus de code secret dans l'appli)", "À propos et historique des versions"]],
  ["0.11", "7 décembre 2026", ["Un seul écran d'erreur", "Protection contre les envois et publications en double"]],
  ["0.10", "7 décembre 2026", ["Mode hors ligne : filmer, numéros d'urgence, fiches de droits", "« Réessayer » ou « Continuer » quand ça ne répond pas"]],
  ["0.9", "7 décembre 2026", ["Messages d'erreur sans réseau ou sans serveur", "L'appli s'ouvre même hors ligne, la vidéo part au retour"]],
  ["0.8", "4 décembre 2026", ["Un bouton « Publier » qui guide pas à pas", "Description proposée par l'IA après le floutage", "Floutage plus précis, moins de faux floutages", "L'étape « Traitement » montre l'avancement", "Photo de profil"]],
  ["0.7", "3 décembre 2026", ["Nouveau design « Reportage »", "Application Android avec codes d'erreur"]],
];
const TERMS_V = "2026-12-16";
const TERMS_HTML = "<h3>1. Ce qu&#x27;est Témoin</h3><p>Témoin est un outil pour filmer, mettre à l&#x27;abri et, si vous le décidez, publier des vidéos d&#x27;événements publics et d&#x27;interventions des forces de l&#x27;ordre, avec les visages floutés.</p><p>Ce n&#x27;est pas un service d&#x27;urgence et ce n&#x27;est pas un conseil juridique. En cas de danger, appelez le 112.</p><h3>2. Votre compte</h3><p>Un compte est nécessaire pour utiliser Témoin. Vous avez au moins 15 ans.</p><p>Vous êtes responsable de votre compte. Une personne ne peut avoir qu&#x27;un compte actif.</p><h3>3. Vos vidéos</h3><p>Vos vidéos restent les vôtres. Elles sont privées par défaut : vous seul·e les voyez tant que vous ne les publiez pas.</p><p>Les vidéos non publiées sont limitées à 2 Go par compte. Au-delà, il faut en publier ou en supprimer.</p><p>Quand vous publiez, vous autorisez Témoin à diffuser la version floutée dans l&#x27;appli et sur la carte. Vous pouvez la supprimer à tout moment.</p><h3>4. Règles de publication</h3><p>Ne publiez que des faits réels, sans montage, sans mise en scène et en lien avec l&#x27;objet de Témoin.</p><p>Pas de visage reconnaissable, de nom, d&#x27;adresse, de plaque ou de numéro de téléphone lisibles. Pas de menace, de harcèlement, de haine, ni d&#x27;accusation sans preuve dans la description.</p><p>Le floutage automatique ne peut pas être garanti à 100 % : vérifiez la version floutée avant de publier.</p><h3>5. Analyse par IA et modération</h3><p>Avant publication, une intelligence artificielle regarde la version floutée pour vérifier qu&#x27;elle peut être publiée. Cette analyse est faite par des services d&#x27;IA situés hors de l&#x27;Union européenne (NVIDIA, et Groq en secours quand le premier ne répond pas) : ils ne reçoivent que des images déjà floutées, jamais la vidéo originale. Un·e modérateur·rice humain·e vérifie en cas de doute.</p><p>Si la vidéo est jugée sans rapport avec Témoin, elle n&#x27;est pas publiée. Vous pouvez demander une réanalyse. Si elle est confirmée hors sujet, le compte est suspendu 24 h.</p><p>Les contenus contraires aux règles peuvent être refusés ou retirés, et les comptes ou appareils suspendus, de façon temporaire ou définitive.</p><h3>6. Signaler sur la carte</h3><p>La fonction « Signaler » place un point anonyme sur la carte pendant 20 minutes, visible par tous. N&#x27;envoyez pas de fausses alertes : un abus peut entraîner une suspension.</p><p>Un signalement ne remplace pas un appel aux secours.</p><h3>7. Vos données</h3><p>Nous gardons une empreinte de votre identifiant Telegram (jamais votre nom, votre numéro ni votre email), vos vidéos, votre position quand vous la donnez, et les réglages de votre compte. Si vous activez les alertes Telegram, nous gardons aussi le numéro de votre conversation avec le bot, uniquement pour vous écrire ; vous pouvez le supprimer à tout moment. La position d&#x27;une vidéo publiée est arrondie à environ 100 m.</p><p>L&#x27;analyse par IA envoie des images floutées à un prestataire d&#x27;IA, uniquement pour cette vérification.</p><p>Vous pouvez supprimer vos vidéos et votre compte depuis l&#x27;appli.</p><h3>8. Responsabilité</h3><p>Vous êtes responsable de ce que vous filmez et publiez. Témoin est fourni tel quel, sans garantie de disponibilité continue.</p><p>Ces conditions peuvent évoluer : vous serez invité·e à les accepter de nouveau si elles changent de façon importante. Elles sont soumises au droit français.</p>";
// first launch (and when the terms change): the app asks to accept them, once per device
function termsGate(then) {
  document.body.classList.add("offmode");
  setTop(`<h1 style="margin-left:12px">Conditions</h1>`);
  setView(`<div class="termsgate"><h2>Dernière étape</h2>
    <ul class="tsum"><li>${ic("lock", "sm")}<span><b>Vos vidéos sont privées.</b> Rien n'est publié sans vous, et les visages sont floutés si vous publiez.</span></li><li>${ic("shield", "sm")}<span><b>Pas de nom, pas d'email gardé.</b> Seulement une empreinte de votre identifiant.</span></li><li>${ic("alert", "sm")}<span><b>Pas un service d'urgence.</b> En cas de danger, appelez le 112.</span></li><li>${ic("check", "sm")}<span><b>Faits réels uniquement.</b> Pas de fausses alertes, pas de montage.</span></li></ul>
    <details class="tfull"><summary>Lire les conditions complètes</summary><div class="termsbox">${TERMS_HTML}</div></details>
    <label class="check"><input type="checkbox" id="tok"><span>J'ai lu et j'accepte les conditions d'utilisation</span></label>
    <button class="btn primary block" id="tgo" disabled>Accepter et continuer</button>
    <p class="help" style="text-align:center;margin:10px 0 0">Besoin d'aide tout de suite ? <a href="tel:112">112</a> · <a href="#/urgence">Numéros et droits</a></p></div>`, {focus: true});
  hideSplash();
  $("#tok").onchange = () => { $("#tgo").disabled = !$("#tok").checked; };
  $("#tgo").onclick = () => { P.set("terms", TERMS_V); P.set("terms_at", Math.floor(Date.now() / 1000)); document.body.classList.remove("offmode"); location.hash = then && then !== "#/conditions" ? then : "#/"; route(); };
}
function termsView() {
  topBar({title: "Conditions", back: true});
  setView(`<div class="termsgate"><h2>Conditions d'utilisation</h2><p class="help">Version du ${TERMS_V.split("-").reverse().join("/")}.</p><div class="termsbox open">${TERMS_HTML}</div></div>`);
}
function aboutView() {
  P.set("seen_ver", HISTORY[0][0]);
  topBar({title: "À propos", back: true});
  setView(`<div class="pad"><h2 style="margin:0 0 6px">Témoin</h2>
      <p class="help">Filmer des violences et les partager avec les visages floutés.</p>
      <p class="help">Version actuelle : <b>${HISTORY[0][0]}</b> · ${HISTORY[0][1]}</p>
      <p class="help">Suivez-nous sur Instagram : <a href="https://instagram.com/temoinapp" target="_blank" rel="noopener" style="color:inherit;text-decoration:underline">@temoinapp</a>.</p>
      <p class="help">Le code de Témoin est public : <a href="https://github.com/gelimorto2/temoin" target="_blank" rel="noopener" style="color:inherit;text-decoration:underline">github.com/gelimorto2/temoin</a>. Tu peux vérifier qu'on ne garde ni ton nom, ni ton email, ni ton numéro.</p></div>
    <div class="sublabel">Historique des versions</div>
    <div class="pad">${HISTORY.map(([v, date, items], i) => `<details class="acc" ${i ? "" : "open"}><summary>${ic("clock")}Version ${v} · ${date}${ic("chev", "chev")}</summary><ul class="check-list">${items.map(x => `<li>${x}</li>`).join("")}</ul></details>`).join("")}</div>`);
}

const DL_OK = ["review", "published", "moderation", "rejected"];
async function downloadVideo(id, ver, btn) {
  if (btn) btn.disabled = true;
  try {
    const d = await api(`api/reports/${id}/download?v=${ver}`);
    if (TGW && TGW.initData && TGW.downloadFile && TGW.isVersionAtLeast && TGW.isVersionAtLeast("8.0")) {
      TGW.downloadFile({url: d.url, file_name: d.name});   // Telegram's own download dialog, then the file lands in the phone's downloads
    } else if (TGW && TGW.initData && TGW.openLink) {
      TGW.openLink(d.url);   // older Telegram: the system browser downloads it (the link is signed and short-lived)
    } else {
      const a = document.createElement("a"); a.href = d.url; a.download = d.name; document.body.appendChild(a); a.click(); a.remove();
    }
  } catch (e) { toast(e && e.message && !/^HTTP|fetch/i.test(e.message) ? e.message : "Téléchargement impossible pour l'instant.", true); }
  if (btn) setTimeout(() => { btn.disabled = false; }, 1500);
}
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-dl]");
  if (!b) return;
  e.preventDefault(); e.stopPropagation();
  downloadVideo(b.dataset.dl, b.dataset.v || "media", b);
}, true);
function emailSheet() {
  let mode = "link";
  sheet(`<h3>${ic("lock")} Se connecter aussi sur le site</h3>
    <p class="help" id="aMsg">Choisissez un email ou un simple pseudo, avec un mot de passe : vous retrouvez le même compte et les mêmes vidéos sur temoin.eu. Rien n'est envoyé ni vérifié, et l'identifiant n'est pas conservé (seulement une empreinte).</p>
    <div class="field"><label for="aem">Email ou pseudo</label><input class="input" id="aem" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="username" maxlength="254"></div>
    <div class="field"><label for="apw">Mot de passe</label><input class="input" id="apw" type="password" autocomplete="new-password" maxlength="200" placeholder="8 caractères minimum"></div>
    <div class="err" id="aErr"></div>
    <button class="btn primary block" id="aGo" style="margin-top:12px">Ajouter</button><button class="btn ghost block" id="aLater" style="margin-top:8px">Plus tard</button>`, (pn, close) => {
    $("#aLater", pn).onclick = close;
    $("#aGo", pn).onclick = async () => {
      const b = $("#aGo", pn); b.disabled = true; $("#aErr", pn).textContent = "";
      try {
        const j = await api("api/account/email", {email: $("#aem", pn).value.trim(), password: $("#apw", pn).value, mode});
        close();
        if (j.connected) { toast("Compte connecté."); setTimeout(() => location.reload(), 600); }
        else { await refreshMe(); toast("Connexion ajoutée."); if ((location.hash || "").startsWith("#/account")) route(); }
      } catch (e) {
        b.disabled = false;
        if (e.status === 409 && /existe déjà/.test(e.message || "")) {
          mode = "connect"; b.textContent = "Connecter votre compte";
          $("#aMsg", pn).textContent = "Un compte existe déjà avec cet identifiant. Entrez son mot de passe pour connecter votre compte.";
          $("#apw", pn).autocomplete = "current-password"; $("#apw", pn).focus();
        } else $("#aErr", pn).textContent = e.message || "Impossible pour l'instant.";
      }
    };
  });
}
const RFX = [
  ["Avant", [
    ["phone", "Téléphone chargé, code activé", "Un code plutôt que l'empreinte ou le visage."],
    ["pen", "Un nom d'avocat·e sur le bras", "Celui conseillé par la Legal team. En garde à vue, c'est un nom qu'il faut, pas un numéro."],
    ["users", "Un proche prévenu", "Où vous allez, quand vous rentrez."]]],
  ["Pendant", [
    ["rec", "Filmer est permis", "Y compris la police. À distance, en continu."],
    ["eye", "Contrôle : restez calme", "Mains visibles, demandez le motif."]]],
  ["Si on vous arrête", [
    ["lock", "« Je n'ai rien à déclarer »", "Ne résistez pas. Donnez seulement votre identité, puis répétez cette phrase."],
    ["user", "Avocat·e, médecin. Ne signez rien.", "Demandez l'avocat·e dont vous avez le nom (sinon un·e commis·e d'office). Signer n'est pas obligatoire."]]],
  ["Après", [
    ["folder", "Notez tout, gardez vos vidéos", "Blessé·e : certificat médical avec l'ITT."]]],
];
const RFX_KEEP = [
  'Legal team : <a href="tel:0753052530">07&nbsp;53&nbsp;05&nbsp;25&nbsp;30</a>. À appeler si vous voyez une arrestation, ou si un proche est arrêté. Gardez-le dans le téléphone ou sur papier.',
  'Signaler un abus : Défenseur des droits, <a href="tel:0969390000">09&nbsp;69&nbsp;39&nbsp;00&nbsp;00</a> (appel non surtaxé)',
  'Danger immédiat : <a href="tel:112">112</a>',
];
const RFX_MSG = () => `Les bons réflexes pour la manif ${quand() === "à la prochaine manif" ? "" : quand() + " "}:\n\n` +
  RFX.map(([h, its]) => `${h.toUpperCase()}\n` + its.map(([, t, x]) => `✔️ ${t} : ${x}`).join("\n")).join("\n\n") +
  "\n\n📞 Legal team (si tu vois une arrestation ou qu'un proche est arrêté) : 07 53 05 25 30 · Urgence : 112\n\nLa checklist complète, et tes vidéos à l'abri : " + myLink() + "\nEnvoie-la à ceux qui y vont 🥎";
function reflexesView(then = "#/", first = false) {
  topBar({title: "Les bons réflexes"});
  const ck = P.get("rfx", {}), total = RFX.reduce((n, [, its]) => n + its.length, 0);
  let k = 0;
  setView(`<div class="rfx">
    <div class="rfhero"><span class="onbkick">Checklist</span><h2><mark>Vos droits,</mark><br><mark>vos réflexes.</mark></h2>
      <p>8 points, 1 minute. Touchez-les une fois faits.</p></div>
    <div class="rfprog" aria-live="polite"><div class="rfbar"><i id="rfbar"></i></div><span id="rfn"></span></div>
    ${RFX.map(([h, its], si) => `<section class="rfsec"><h3><span>0${si + 1}</span>${h}</h3>
      ${its.map(([i, t, x]) => `<button class="rf" data-k="${esc(t)}" aria-pressed="${!!ck[t]}"><span class="rfi">${ic(i)}</span><span class="rft"><b>${t}</b><small>${x}</small></span><span class="rfc">${ic("check", "sm")}</span></button>`).join("")}</section>`).join("")}
    <section class="keep"><h3>${ic("alert")}À retenir</h3>
      <ol>${RFX_KEEP.map(x => `<li><span>${x}</span></li>`).join("")}</ol></section>
    <div class="sublabel" style="margin:22px 0 8px;padding:0">Que faire face à la police</div><div>${FICHES()}</div>
    <p class="help rflegal">Infos générales, pas un avis juridique. Le détail est dans l'onglet Droits.</p>
    <button class="rfshare" id="rfsh">${ic("send")}<span><b>Envoie-la à un·e pote qui y va</b><small>Le résumé en un message, prêt à coller</small></span></button>
    <div class="rfgo"><button class="btn primary block" id="rfdone">${first ? "C'est noté, on y va" : "Terminé"}</button></div></div>`, {focus: true});
  const upd = () => { const c = P.get("rfx", {}), n = RFX.reduce((s, [, its]) => s + its.filter(([, t]) => c[t]).length, 0);
    $("#rfbar").style.width = (n / total * 100) + "%"; $("#rfn").textContent = n === total ? "Tout est coché" : `${n} / ${total}`; $(".rfprog").classList.toggle("full", n === total); };
  $$(".rf").forEach(b => b.onclick = () => { const on = b.getAttribute("aria-pressed") !== "true"; b.setAttribute("aria-pressed", on); const c = P.get("rfx", {}); c[b.dataset.k] = on; P.set("rfx", c); upd(); });
  upd();
  $("#rfsh").onclick = () => shareTemoin(RFX_MSG());
  $("#rfdone").onclick = () => { first ? afterGuide(then) : goTo(then, true);
    if (!first) inviteOnce("inv_rfx", "Checklist faite", `Envoyez-la à 2 potes qui y vont ${quand()} : ça leur prend 1 minute.`, RFX_MSG(), "Envoyer la checklist"); };
}
function afterGuide(then) {
  if (!P.get("reflexes_seen", false)) { P.set("reflexes_seen", true); return goTo("#/reflexes?first=1&then=" + encodeURIComponent(then), true); }   // right after the account is made: the rights checklist
  goTo(then, true);
  if (me && me.provider === "telegram" && !me.has_login && !P.get("email_ask", false)) { P.set("email_ask", true); setTimeout(emailSheet, 500); }   // end of the onboarding: offer the website login
}
function a2hsSheet() {
  sheet(`<h3>${ic("home")} Ajouter à l'écran d'accueil</h3>
    <ol class="steps"><li>Touchez les trois points ⋮ en haut à droite de Témoin.</li><li>Choisissez « Ajouter à l'écran d'accueil » (« Add to Home Screen »).</li><li>Confirmez : l'icône Témoin apparaît sur votre téléphone et ouvre l'appli directement.</li></ol>
    <p class="help">Si l'option n'apparaît pas, mettez Telegram à jour.</p>
    ${A2HS_OK ? `<button class="btn primary block" id="a2hsgo">Ajouter maintenant</button>` : ""}<button class="btn ghost block" id="a2hsx" style="margin-top:8px">Fermer</button>`, (pn, close) => {
    const g = $("#a2hsgo", pn); if (g) g.onclick = () => { try { TGW.addToHomeScreen(); } catch {} close(); };
    $("#a2hsx", pn).onclick = close;
  });
}
async function accountView() {
  const pr = P.get("proche", null);
  setTop(`<h1 style="margin-left:14px">Moi</h1>`);
  const procheRow = "";
  if (!me) {
    setView(`<div class="hero"><h2>Mettez vos vidéos à l'abri</h2><p>Avec un compte, ce que vous filmez part sur le serveur pendant que vous filmez.</p>
      <a class="btn primary block" href="#/login" style="margin-top:18px">Se connecter avec Telegram</a></div>
      <div class="list" style="margin-top:18px">${procheRow}<div class="li">${ic(theme() === "light" ? "sun" : "moon")}<div><b>Thème</b><small>${theme() === "light" ? "Clair" : "Sombre"}</small></div>${themeSeg()}</div><a class="li" href="#/guide?then=%23/account">${ic("spark")}<div><b>Comment marche Témoin</b></div>${ic("chev", "chev")}</a><a class="li" href="#/apropos">${ic("spark")}<div><b>Quoi de neuf ?${P.get("seen_ver", "") !== HISTORY[0][0] ? ' <i class="newtag">Nouveau</i>' : ""}</b><small>Version ${HISTORY[0][0]} et historique des changements</small></div>${ic("chev", "chev")}</a><a class="li" href="#/conditions">${ic("scale")}<div><b>Conditions d'utilisation</b></div>${ic("chev", "chev")}</a></div>`);
  } else {
    let n = 0;
    try { n = (await api("api/mine")).reports.length; } catch {}
    const who = me.pseudo || "Témoin anonyme", sub = me.provider === "telegram" ? "Compte Telegram" : "";
    const how = "Connexion avec Telegram";
    const av = avatarGet();
    setView(`<div class="prof"><button class="avatar avbtn" id="avb" aria-label="Changer la photo de profil">${av ? `<img src="${av}" alt="">` : esc(who[0].toUpperCase())}<span class="avedit">${ic("image", "sm")}</span></button><div style="min-width:0"><b>${esc(who)}</b>${me.founder ? `<span class="founder">${ic("spark", "sm")}Témoin fondateur · n°${me.founder}</span>` : ""}${sub ? `<small class="profsub">${esc(sub)}</small>` : ""}<span class="pill ok">${ic("lock")}${how}</span></div></div>
      ${me.admin != null ? adminBlock() : ""}
      <div class="list">
        <a class="li" href="#/dossiers">${ic("folder")}<div><b>Mes vidéos</b><small>${n ? n + " vidéo" + (n > 1 ? "s" : "") : "Aucune pour l'instant"}</small></div>${ic("chev", "chev")}</a>
        <a class="li" href="#/zones">${ic("pin")}<div><b>Zones suivies</b><small>Être prévenu quand une vidéo y est publiée</small></div>${ic("chev", "chev")}</a>
        <a class="li" href="#/soutenus">${ic("heart")}<div><b>Vidéos soutenues</b></div>${ic("chev", "chev")}</a>
        <button class="li" id="qrrow">${ic("share")}<div><b>Montrer Témoin</b><small>Un QR code à faire scanner autour de vous</small></div>${ic("chev", "chev")}</button>
        ${procheRow}
      </div>
      <div class="sublabel">Réglages</div>
      <div class="list">
        ${NATIVE ? `<button class="li" id="srv">${ic("map")}<div><b>Adresse du serveur</b><small>${esc(NATIVE.serverUrl())}</small></div>${ic("chev", "chev")}</button>` : ""}
        <div class="li">${ic(theme() === "light" ? "sun" : "moon")}<div><b>Thème</b><small>${theme() === "light" ? "Clair" : "Sombre"}</small></div>${themeSeg()}</div>
        <a class="li" href="#/guide?then=%23/account">${ic("spark")}<div><b>Comment marche Témoin</b><small>Le guide en 5 écrans</small></div>${ic("chev", "chev")}</a>
        <a class="li" href="#/reflexes?then=%23/account">${ic("scale")}<div><b>Les bons réflexes</b><small>Checklist des droits et à retenir</small></div>${ic("chev", "chev")}</a>
        <a class="li" href="https://instagram.com/temoinapp" target="_blank" rel="noopener"><span class="ic igic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.3" cy="6.7" r="1" fill="currentColor" stroke="none"/></svg></span><div><b>Instagram</b><small>@temoinapp · suivez-nous</small></div>${ic("chev", "chev")}</a>
        <button class="li" id="a2hsrow">${ic("home")}<div><b>Ajouter à l'écran d'accueil</b><small>Ouvrir Témoin en un geste, depuis Telegram</small></div>${ic("chev", "chev")}</button>
        ${me.provider === "telegram" && !me.has_login ? `<button class="li" id="mailrow">${ic("lock")}<div><b>Connexion sur le site web</b><small>Email ou pseudo, pour vous connecter sur temoin.eu</small></div>${ic("chev", "chev")}</button>` : ""}
        <button class="li" id="violset">${ic("alert")}<div><b>Vidéos avec violences</b><small>${P.get("showviol", false) ? "Montrées directement" : "Avertissement avant de les montrer"}</small></div>${ic("chev", "chev")}</button>
        <a class="li" href="#/apropos">${ic("spark")}<div><b>Quoi de neuf ?${P.get("seen_ver", "") !== HISTORY[0][0] ? ' <i class="newtag">Nouveau</i>' : ""}</b><small>Version ${HISTORY[0][0]} et historique des changements</small></div>${ic("chev", "chev")}</a><a class="li" href="#/conditions">${ic("scale")}<div><b>Conditions d'utilisation</b></div>${ic("chev", "chev")}</a>
        <button class="li" id="avrow">${ic("user")}<div><b>Profil public</b><small>${me.avatar_public ? `Visible sur vos vidéos publiées : ${esc(me.pseudo || "Témoin")}` : "Anonyme sur vos vidéos publiées"}</small></div>${ic("chev", "chev")}</button>
        <button class="li" id="out">${ic("logout")}<div><b>Se déconnecter</b></div></button>
        <button class="li" id="delacc" style="color:var(--bad)">${ic("trash")}<div><b>Supprimer mon compte</b></div></button>
      </div><div style="height:30px"></div>`);
    $("#out").onclick = async () => { await api("api/logout", {}); me = null; toast("Déconnecté."); if (TGW && TGW.initData) location.hash = "#/"; else location.replace("login"); };
    const sv = $("#srv"); if (sv) sv.onclick = () => NATIVE.setServer();
    $("#avb").onclick = avatarPick;
    const ar = $("#a2hsrow"); if (ar) ar.onclick = a2hsSheet;
    const mr = $("#mailrow"); if (mr) mr.onclick = emailSheet;
    $("#avrow").onclick = () => sheet(`<h3>Profil public</h3>
      
      <div class="profedit"><button class="avatar avbtn" id="pph" aria-label="Photo">${avatarGet() ? `<img src="${avatarGet()}" alt="">` : ic("user")}<span class="avedit">${ic("image", "sm")}</span></button>
        <div class="field" style="flex:1;margin:0"><label for="pps">Pseudo</label><input class="input" id="pps" maxlength="24" placeholder="ex. Témoin13" value="${esc(me.pseudo || "")}"></div></div>
      <label class="switch" style="margin:12px 0 4px"><span><b>Montrer mon pseudo et ma photo sur mes vidéos publiées</b></span><input type="checkbox" id="apub" ${me.avatar_public ? "checked" : ""}></label>
      <div class="notice warn" style="margin:6px 0 12px">${ic("alert")}<div>On pourrait vous reconnaître comme l'auteur·rice des vidéos. Face à un risque de représailles, restez anonyme : n'activez pas cette option, ou n'utilisez ni votre vrai nom ni une photo de vous.</div></div>
      <div class="err" id="ppe"></div>
      <button class="btn primary block" id="psave">Enregistrer</button>${avatarGet() ? `<button class="btn block" id="prm" style="margin-top:8px">Retirer la photo</button>` : ""}<button class="btn ghost block" id="pno">Fermer</button>`, (pn, close) => {
        $("#pno", pn).onclick = close;
        $("#pph", pn).onclick = () => { avatarPick.after = url => { setPhotoBtn($("#pph", pn), url); const b = $("#avb"); if (b) setPhotoBtn(b, url); }; avatarPick(); };
        const rm = $("#prm", pn); if (rm) rm.onclick = async () => { try { localStorage.removeItem(avKey()); } catch {} try { await api("api/account/profile", {image: ""}); } catch {} close(); accountView(); };
        $("#psave", pn).onclick = async () => {
          const pub = $("#apub", pn).checked, body = {pseudo: $("#pps", pn).value, public: pub};
          if (pub && (avatarGet() || "").startsWith("data:")) body.image = avatarGet();
          try { const j = await api("api/account/profile", body); me.avatar_public = j.public; me.pseudo = j.pseudo; if (!j.public) me.has_avatar = false; close(); toast(pub ? "Profil public enregistré." : "Vous restez anonyme sur vos vidéos."); accountView(); }
          catch (e) { $("#ppe", pn).textContent = e.message; }
        };
      });
    $("#delacc").onclick = deleteAccountSheet;
  }
  { const pe = $("#proche"); if (pe) pe.onclick = () => procheSheet(accountView); }
  wireTheme(accountView);
}
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest("#violset")) return;
  P.set("showviol", !P.get("showviol", false));
  const sm = e.target.closest("#violset").querySelector("small");
  sm.textContent = P.get("showviol", false) ? "Montrées directement" : "Avertissement avant de les montrer";
  toast(P.get("showviol", false) ? "Plus d'avertissement avant les vidéos avec violences." : "Un avertissement s'affichera avant les vidéos avec violences.");
});
async function likedView() {
  topBar({title: "Vidéos soutenues", back: true});
  if (!me) return location.hash = "#/login";
  const d = await api("api/liked");
  setView(d.reports.length ? `<div class="feed" style="padding-top:8px">${d.reports.map(r => postCard(r)).join("")}</div>`
    : `<div class="empty">${ic("heart")}<h3>Aucune</h3><p>Touchez le cœur sous une vidéo publique pour la retrouver ici.</p><a class="btn" href="#/fil">Voir le fil</a></div>`);
}

/* ---------- ADMIN (token in URL) ---------- */
let adminTab = "queue";
function adminBlock() {
  const n = k => k ? `<span class="count">${k > 9 ? "9+" : k}</span>` : "";
  const tile = (tab, icon, label, extra = "") => `<a class="adm" href="#/admin" data-admintab="${tab}">${ic(icon)}<b>${label}</b>${extra}</a>`;
  return `<div class="sublabel admhead">${ic("shield", "sm")}Administration</div>
    <div class="admstats" id="admstats" aria-live="polite"></div>
    <div class="admgrid">
      ${tile("queue", "eye", "Vidéos à vérifier", `<span class="count" id="admq" hidden></span>`)}
      ${tile("flagged", "flag", "Vidéos signalées", `<span class="count" id="admf" hidden></span>`)}
      <a class="adm" href="#/commentaires">${ic("chat")}<b>Commentaires signalés</b>${n(me.admin_comments)}</a>
      ${tile("users", "user", "Comptes")}
      ${tile("bans", "lock", "Comptes bannis")}
      ${tile("ann", "bell", "Envoyer une annonce")}
      ${tile("maint", "tools", "Maintenance")}
      <a class="adm" href="admin.html">${ic("shield")}<b>Panneau complet</b></a>
    </div>`;
}
async function adminStats() {
  const el = $("#admstats"); if (!el) return;
  try {
    const d = await api("api/admin/list"), S = d.stats;
    el.innerHTML = [[S.users, "comptes", "users"], [S.users_week, "nouveaux (7 j)", "users"], [S.published, "publiées", "published"], [S.private, "privées"]].map(([v, l, tab]) => `<${tab ? `a href="#/admin" data-admintab="${tab}"` : "div"}><b>${fmtN(v)}</b><span>${l}</span></${tab ? "a" : "div"}>`).join("");
    for (const [id, k] of [["admq", d.reports.filter(r => r.status === "moderation").length], ["admf", d.reports.filter(r => r.flags > 0 && r.status !== "moderation").length]]) {
      const b = $("#" + id); if (b && k) { b.textContent = k > 9 ? "9+" : k; b.hidden = false; }
    }
  } catch {}
}
document.addEventListener("click", e => { const t = e.target.closest && e.target.closest("[data-admintab]"); if (t) adminTab = t.dataset.admintab; }, true);
function usersPanel(us) {
  const when = ts => ts ? new Date(ts * 1000).toLocaleDateString("fr-FR", {day: "numeric", month: "short"}) + " " + new Date(ts * 1000).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"}) : "jamais";
  const row = u => `<div class="li urow" data-q="${esc((u.label + " " + u.id + " " + (u.pseudo || "")).toLowerCase())}">${ic(u.provider === "email" ? "lock" : "user")}<div>
      <b>${esc(u.label)}${u.pseudo ? " · " + esc(u.pseudo) : ""}</b>${u.admin ? ` <span class="pill acc">modérateur</span>` : ""}${u.ban ? ` <span class="pill bad">banni${u.ban.until ? " jusqu'au " + esc(when(u.ban.until)) : ""}</span>` : ""}
      <small>n°${u.id} · inscrit ${esc(when(u.created))} · vu ${esc(when(u.last))}</small>
      <small>${u.total} vidéo(s)${u.reports !== u.total ? ` dont ${u.reports} envoyée(s) à la modération` : ""}${u.rejected ? ` · ${u.rejected} refusée(s)` : ""}</small></div>
      ${!u.admin && u.ban ? `<button class="btn sm" data-unban="${u.ban.id}">Lever le ban</button>` : ""}</div>`;
  return `<div class="pad" style="padding-bottom:0"><input class="input" id="uq" placeholder="Chercher un n° ou un pseudo…" autocomplete="off"></div>
    <p class="help" style="margin:8px 16px 0">${us.length} compte(s). Les adresses email ne sont pas conservées : un compte email se reconnaît à son type et à son n°.</p>
    <div class="list" style="margin-top:10px" id="ulist">${us.map(row).join("") || `<div class="empty" style="padding-top:20px">${ic("user")}<h3>Aucun compte</h3></div>`}</div>`;
}
async function adminView(t) {
  topBar({title: "Modération", back: true});
  const qs = u => u;   // the admin token is never put in an address any more (moderators use their account)
  setView(`<div class="pad"><div class="skel" style="height:120px;margin-top:10px"></div></div>`);
  let d;
  try { d = await api(qs("api/admin/list")); }
  catch { return setView(`<div class="empty">${ic("lock")}<h3>Réservé à la modération</h3><p>Ce compte n'est pas modérateur.</p></div>`); }
  const S = d.stats, R = d.reports;
  const L = {queue: R.filter(r => r.status === "moderation"), flagged: R.filter(r => r.flags > 0 && r.status !== "moderation"),
    published: R.filter(r => r.status === "published"), rejected: R.filter(r => r.status === "rejected")};
  const TABS = [["queue", "À vérifier"], ["flagged", "Signalées"], ["published", "Publiées"], ["rejected", "Refusées"], ["users", "Comptes"], ["bans", "Bannis"], ["ann", "Annonces"], ["maint", "Maintenance"]];
  if (adminTab === "bans") { try { L.bans = (await api(qs("api/admin/bans"))).bans; } catch { L.bans = []; } } else L.bans = [];
  if (adminTab === "ann" || adminTab === "maint") { try { const st = await (await fetch("api/status", {cache: "no-store"})).json(); L.ann = st.announcements; L.maint = st.maintenance; } catch { L.ann = []; L.maint = []; } } else { L.ann = []; L.maint = []; }
  L.users = [];
  if (adminTab === "users") { try { L.users = (await api(qs("api/admin/overview"))).users; } catch { L.users = []; } }
  const flaggers = r => r.flaggers && r.flaggers.length && r.status !== "moderation" ? `<div class="flaggers"><small>Signalée par</small>${r.flaggers.map(f => `<div class="fl"><span>Compte n°${f.user_id} · ${esc(FLAGS[f.reason] || f.reason)}</span><button class="btn sm" data-a="ban" data-i="${r.id}" data-u="${f.user_id}">Suspendre le signaleur</button></div>`).join("")}</div>` : "";
  const reasons = r => r.flag_reasons.length ? `<div class="chips" style="margin-top:8px">${[...new Set(r.flag_reasons)].map(k => `<span class="pill bad">${esc(FLAGS[k] || k)} × ${r.flag_reasons.filter(x => x === k).length}</span>`).join("")}</div>` : "";
  const media = r => r.kind === "video" ? `<video controls controlslist="nodownload noremoteplayback" disablepictureinpicture playsinline preload="metadata" src="${qs("media/" + r.id)}" poster="${qs("thumb/" + r.id)}"></video>` : `<img src="${qs("media/" + r.id)}" alt="">`;
  const head = r => `<b>#${r.id} · ${esc(whereTxt(r))}</b>${r.hidden ? ` <span class="pill bad">Masquée</span>` : ""}
      <p style="margin:6px 0 0">${esc(r.text) || "<i>(pas de description)</i>"}</p>
      <p class="help">${esc(INVOLVED[r.involved] || "")} · ${r.tags.map(x => TAGS[x]).join(", ") || "—"} · ${cap(full(r.event_ts))}</p>`;
  const apBox = r => r.appeal ? `<p class="notice warn" style="margin:8px 0 0">${ic("alert")}<span><b>Réanalyse demandée par l'auteur</b> : l'IA l'a jugée sans rapport avec Témoin. Refuser = compte suspendu 24 h.</span></p>` : "";
  const aiBox = r => apBox(r) + (r.ai ? `<p class="help" style="margin:6px 0 0"><span class="pill ${r.ai_verdict === "ok" ? "ok" : "acc"}">IA : ${r.ai_verdict === "ok" ? "rien à signaler" : "doute"}</span> ${esc(r.ai.scene)}${r.ai.raisons.length ? "<br><b>Doute :</b> " + r.ai.raisons.map(esc).join(" · ") : ""}</p>` : `<p class="help">L'IA n'a pas pu regarder cette vidéo.</p>`);
  const btn = (a, id, label, cls = "") => `<button class="btn sm ${cls}" data-a="${a}" data-i="${id}">${label}</button>`;
  const card = r => `<div class="modcard">${media(r)}<div class="pad">${head(r)}${aiBox(r)}${reasons(r)}${flaggers(r)}
      <div class="modact">${r.status === "moderation" ? btn("approve", r.id, ic("check", "sm") + "Publier", "primary") + btn("reject", r.id, "Refuser", "danger")
        : btn(r.hidden ? "show" : "hide", r.id, r.hidden ? "Remettre en ligne" : "Masquer") + (r.flags ? btn("show", r.id, "Ignorer les signalements") : "") + btn("delete", r.id, "Supprimer", "danger")}${btn("ban", r.id, ic("lock", "sm") + "Suspendre l'auteur")}</div></div></div>`;
  const line = r => `<div class="li"><img src="${qs("thumb/" + r.id)}" alt=""><div><b>#${r.id} · ${esc(whereTxt(r))}</b><small>${esc(shortDate(r.event_ts))} · ${r.flags ? r.flags + " signalement(s)" : "aucun signalement"}${r.hidden ? " · masquée" : ""}</small>
      <div class="modact">${btn(r.hidden ? "show" : "hide", r.id, r.hidden ? "Remettre" : "Masquer")}${btn("delete", r.id, "Supprimer", "danger")}${btn("ban", r.id, "Suspendre")}</div></div></div>`;
  const list = L[adminTab];
  setView(`<div class="astats">
      <button class="astat ${L.queue.length ? "hot" : ""}" data-tab="queue"><b>${L.queue.length}</b><span>à vérifier</span></button>
      <button class="astat ${L.flagged.length ? "hot" : ""}" data-tab="flagged"><b>${L.flagged.length}</b><span>signalées</span></button>
      <button class="astat" data-tab="published"><b>${S.published}</b><span>publiées</span></button>
      <div class="astat"><b>${S.users}</b><span>comptes${S.users_week ? ` · +${S.users_week} en 7 j` : ""}</span></div></div>
    <p class="help" style="margin:8px 16px 0">${S.private} dossier(s) privé(s) non listé(s) : la modération ne voit que ce qui a été envoyé pour publication, et seulement en version floutée.</p>
    <div class="chips adtabs">${TABS.map(([k, n]) => `<button class="chip ${k === adminTab ? "on" : ""}" data-tab="${k}">${n}${L[k].length ? ` (${L[k].length})` : ""}</button>`).join("")}</div>
    ${adminTab === "bans" ? (L.bans.length ? `<div class="list" style="margin-top:10px">${L.bans.map(b => `<div class="li">${ic(b.kind === "device" ? "phone" : "user")}<div><b>${esc(b.label || "")}</b><small>${b.kind === "device" ? "Appareil bloqué" : "Compte suspendu"} · ${b.until ? "jusqu'au " + esc(fmtWhen(b.until)) : "définitif"}${b.reason ? " · " + esc(b.reason) : ""}</small></div><button class="btn sm" data-unban="${b.id}">Lever</button></div>`).join("")}</div>` : `<div class="empty" style="padding-top:30px">${ic("check")}<h3>Personne n'est banni</h3></div>`)
    : adminTab === "users" ? usersPanel(L.users)
    : adminTab === "ann" ? `<div class="pad"><div class="field"><label for="at">Titre</label><input class="input" id="at" maxlength="80" placeholder="Ex. : Manifestation samedi à Marseille"></div>
        <div class="field"><label for="ab">Description</label><textarea class="input" id="ab" maxlength="600" rows="3" placeholder="Facultatif"></textarea></div>
        <div class="field"><label for="apl">Lieu <span class="opt">facultatif · touchez la carte</span></label><input class="input" id="apl" maxlength="80" placeholder="ex. Vieux-Port, départ 14 h">
          <div class="minimap" id="amap" style="height:200px;margin-top:8px"></div><button class="btn sm ghost" id="aclr" type="button" hidden>Retirer le lieu</button></div>
        <label class="check"><input type="checkbox" id="au"><span><b>Urgente</b> : notification sur le téléphone, même appli fermée</span></label>
        <button class="btn primary block" id="asend">${ic("send")}Envoyer à tout le monde</button></div>
      <div class="sublabel">Envoyées (30 jours)</div><div class="list">${L.ann.map(a => `<div class="li">${ic(a.urgent ? "alert" : "bell")}<div><b>${esc(a.title)}</b><small>${a.urgent ? "Urgente · " : ""}${a.lat != null ? "📍 " + esc(a.place || "lieu indiqué") + " · " : ""}${esc(fmtWhen(a.created))}</small></div><button class="btn sm" data-annrm="${a.id}">Retirer</button></div>`).join("") || `<p class="help" style="padding:12px 0">Aucune.</p>`}</div>`
    : adminTab === "maint" ? `<div class="pad"><p class="help">Les applis gardent l'info : pendant la maintenance, elles affichent l'écran « Maintenance programmée » (code E09), même si le serveur est éteint. Une bannière prévient 24 h avant.</p>
        <div class="field"><label for="ms">Début</label><input class="input" id="ms" type="datetime-local"></div>
        <div class="field"><label for="me2">Fin</label><input class="input" id="me2" type="datetime-local"></div>
        <div class="field"><label for="mm">Message</label><input class="input" id="mm" maxlength="300" value="Témoin est en maintenance pour une mise à jour."></div>
        <button class="btn primary block" id="msend">Programmer</button></div>
      <div class="sublabel">Prévues</div><div class="list">${L.maint.map(m => `<div class="li">${ic("clock")}<div><b>${esc(fmtWhen(m.start))} → ${esc(fmtWhen(m.end))}</b><small>${esc(m.message)}</small></div><button class="btn sm" data-mrm="${m.id}">Annuler</button></div>`).join("") || `<p class="help" style="padding:12px 0">Aucune.</p>`}</div>`
    : !list.length ? `<div class="empty" style="padding-top:30px">${ic("check")}<h3>${adminTab === "queue" ? "Rien à vérifier" : adminTab === "flagged" ? "Aucun signalement" : "Rien ici"}</h3></div>`
      : adminTab === "queue" || adminTab === "flagged" ? `<div style="margin-top:10px">${list.map(card).join("")}</div>` : `<div class="list" style="margin-top:10px">${list.map(line).join("")}</div>`}
    <div style="height:30px"></div>`);
  $$("[data-tab]").forEach(b => b.onclick = () => { adminTab = b.dataset.tab; adminView(t); });
  const uq = $("#uq"); if (uq) uq.oninput = () => { const f = uq.value.trim().toLowerCase(); $$(".urow").forEach(r => { r.hidden = !!f && !r.dataset.q.includes(f); }); };
  const post = async (path, body, msg) => { try { await api(qs(path), body); toast(msg); } catch (e) { toast(e.message, "bad"); } adminView(t); };
  $$("[data-unban]").forEach(b => b.onclick = () => post("api/admin/unban", {id: +b.dataset.unban}, "Ban levé."));
  $$("[data-annrm]").forEach(b => b.onclick = () => post("api/admin/announce", {remove: +b.dataset.annrm}, "Annonce retirée."));
  $$("[data-mrm]").forEach(b => b.onclick = () => post("api/admin/maintenance", {remove: +b.dataset.mrm}, "Maintenance annulée."));
  let apick = null, amark = null;
  const am = $("#amap") ? miniMap($("#amap"), [46.6, 2.4], {interactive: true, zoom: 5}) : null;
  if (am) am.on("click", e => { apick = [e.latlng.lat, e.latlng.lng]; if (amark) amark.remove(); amark = window.L.circleMarker(apick, {radius: 9, color: "#fff", weight: 3, fillColor: "#e5484d", fillOpacity: 1}).addTo(am); $("#aclr").hidden = false; });
  const acl = $("#aclr"); if (acl) acl.onclick = () => { apick = null; if (amark) amark.remove(); acl.hidden = true; };
  const as = $("#asend"); if (as) as.onclick = () => { if (!$("#at").value.trim()) return toast("Titre requis.", "bad"); post("api/admin/announce", {lat: apick ? apick[0] : null, lon: apick ? apick[1] : null, place: $("#apl").value, title: $("#at").value, body: $("#ab").value, urgent: $("#au").checked}, "Annonce envoyée."); };
  const ms = $("#msend"); if (ms) ms.onclick = () => {
    const a = new Date($("#ms").value).getTime() / 1000, z = new Date($("#me2").value).getTime() / 1000;
    if (!a || !z) return toast("Indiquez le début et la fin.", "bad");
    post("api/admin/maintenance", {start: a, end: z, message: $("#mm").value}, "Maintenance programmée.");
  };
  $$("[data-a]").forEach(b => b.onclick = async () => {
    const id = b.dataset.i, a = b.dataset.a;
    const go = async body => { try { await api(qs(`api/admin/${id}/${a}`), body || {}); toast({approve: "Publiée.", reject: "Refusée.", hide: "Masquée.", show: "C'est fait.", delete: "Supprimée."}[a]); } catch (e) { toast(e.message, "bad"); } refreshMe(); adminView(t); };
    if (a === "reject") return sheet(`<h3>Refuser #${id}</h3><p class="help" style="margin-bottom:10px">La raison est montrée à l'auteur·rice.</p>
      <textarea class="input" id="note" maxlength="300">Elle ne montre pas clairement de violences ni d'intervention.</textarea>
      <button class="btn danger block" id="ok" style="margin-top:12px">Refuser</button><button class="btn ghost block" id="no">Annuler</button>`,
      (p, close) => { $("#no", p).onclick = close; $("#ok", p).onclick = () => { const note = $("#note", p).value; close(); go({note}); }; });
    const tgt = b.dataset.u ? {user_id: +b.dataset.u} : {report_id: +id};
    if (a === "ban") return sheet(`<h3>${b.dataset.u ? `Suspendre le signaleur (compte n°${b.dataset.u})` : `Suspendre l'auteur de #${id}`}</h3><p class="help" style="margin-bottom:8px">La personne verra un écran « Compte suspendu » ou « Appareil bloqué » avec la date de fin et la raison.</p>
      <div class="sublabel" style="margin:12px 0 6px">Quoi</div>
      <label class="check"><input type="radio" name="bk" value="user" checked><span><b>Le compte</b> : ne peut plus se connecter</span></label>
      <label class="check"><input type="radio" name="bk" value="device"><span><b>Ses appareils</b> : Témoin ne s'ouvre plus dessus, même avec un autre compte</span></label>
      <div class="sublabel" style="margin:12px 0 6px">Combien de temps</div>
      <div class="chips">${[[1, "1 h"], [24, "24 h"], [168, "7 jours"], [720, "30 jours"], [0, "Définitif"]].map(([h, l], i) => `<button class="chip ${i === 1 ? "on" : ""}" data-h="${h}">${l}</button>`).join("")}</div>
      <div class="field" style="margin-top:12px"><label for="br">Raison (montrée à la personne)</label><input class="input" id="br" maxlength="200" placeholder="Ex. : vidéos hors sujet répétées"></div>
      <button class="btn danger block" id="ok" style="margin-top:8px">Suspendre</button><button class="btn ghost block" id="no">Annuler</button>`,
      (pn, close) => {
        let hours = 24;
        $$("[data-h]", pn).forEach(c => c.onclick = () => { hours = +c.dataset.h; $$("[data-h]", pn).forEach(x => x.classList.toggle("on", x === c)); });
        $("#no", pn).onclick = close;
        $("#ok", pn).onclick = async () => {
          const kind = $("input[name=bk]:checked", pn).value;
          try { const j = await api(qs("api/admin/ban"), Object.assign({}, tgt, {kind, hours, reason: $("#br", pn).value})); close(); toast(kind === "device" ? `${j.devices} appareil(s) bloqué(s).` : "Compte suspendu."); adminView(t); }
          catch (e) { toast(e.message, "bad"); }
        };
      });
    if (a === "delete") return sheet(`<h3>Supprimer #${id} ?</h3><p class="help">La vidéo, ses copies et ses liens de partage sont effacés du serveur. C'est définitif.</p>
      <button class="btn danger block" id="ok" style="margin-top:12px">Supprimer définitivement</button><button class="btn ghost block" id="no">Annuler</button>`,
      (p, close) => { $("#no", p).onclick = close; $("#ok", p).onclick = () => { close(); go(); }; });
    go();
  });
}


/* ---------- SEARCH ---------- */
const cityCoords = name => { const c = CITIES.find(x => x[0].toLowerCase() === name.trim().toLowerCase()); return c ? [c[1], c[2]] : null; };
function searchQS() {
  const S = search, p = new URLSearchParams(), now = Date.now() / 1000;
  if (S.q.trim()) p.set("q", S.q.trim());
  if (S.near) p.set("near", `${S.near[0]},${S.near[1]},${S.radius}`);
  if (S.period === "24h") p.set("from", now - 86400);
  if (S.period === "7d") p.set("from", now - 7 * 86400);
  if (S.period === "30d") p.set("from", now - 30 * 86400);
  if (S.period === "custom") { if (S.from) p.set("from", new Date(S.from + "T00:00").getTime() / 1000); if (S.to) p.set("to", new Date(S.to + "T23:59").getTime() / 1000); }
  if (S.involved) p.set("involved", S.involved);
  if (S.tags.length) p.set("tags", S.tags.join(","));
  return p.toString();
}
const PERIODS = [["all", "Quand ?"], ["24h", "24 h"], ["7d", "7 jours"], ["30d", "30 jours"], ["custom", "Dates…"]];
const resCard = r => `<a class="vc" href="#/report/${r.id}"><div class="vct"><img src="thumb/${r.id}" alt="" loading="lazy">${r.violence !== false ? `<span class="vcs bad">Violences</span>` : ""}${r.duration ? `<span class="vcd">${mmss(r.duration)}</span>` : ""}</div>
  <div class="vcm"><b>${esc(whereTxt(r))}</b><small>${esc(ago(r.event_ts))}${r.likes ? ` · ${ic("heart", "sm")} ${fmtN(r.likes)}` : ""}</small></div></a>`;
function searchView() {
  const S = search, nf = (S.involved ? 1 : 0) + S.tags.length;
  const active = S.q.trim() || S.near || S.period !== "all" || nf;
  const plab = S.period === "custom" ? (S.from || S.to ? [S.from, S.to].filter(Boolean).map(d => d.slice(8, 10) + "/" + d.slice(5, 7)).join(" → ") : "Dates…") : PERIODS.find(p => p[0] === S.period)[1];
  topBar({title: "Recherche", back: true});
  setView(`<div class="srch">
      <div class="inwrap"><span class="sicon">${ic("search")}</span><input class="input" id="sq" type="search" enterkeyhint="search" placeholder="Rue, lieu, description…" value="${esc(S.q)}"></div>
      <div class="sfbar">
        <button class="sfc ${S.near ? "on" : ""}" id="fwhere">${ic("pin", "sm")}<span>${S.near ? esc(S.city && S.city !== "Ma position" ? S.city : "Près de moi") + ` ${S.radius} km` : "Partout"}</span>${ic("chev", "dn")}</button>
        <button class="sfc ${S.period !== "all" ? "on" : ""}" id="fwhen">${ic("clock", "sm")}<span>${esc(plab)}</span>${ic("chev", "dn")}</button>
        <button class="sfc ${nf ? "on" : ""}" id="fmore">${ic("shield", "sm")}<span>Filtres${nf ? ` · ${nf}` : ""}</span>${ic("chev", "dn")}</button>
      </div></div>
    <div class="reshead"><b id="scount">Recherche…</b>${active ? `<button class="lnk sm" id="sreset">Tout effacer</button>` : ""}</div>
    <div class="myvg" id="sres"></div><div style="height:30px"></div>`);
  let t, seq = 0;
  const run = async () => {
    const my = ++seq;
    try {
      const d = await api("api/reports?" + searchQS());
      if (my !== seq || !$("#sres")) return;
      $("#scount").textContent = d.reports.length ? `${d.reports.length} vidéo${d.reports.length > 1 ? "s" : ""}` : "Aucun résultat";
      $("#sres").innerHTML = d.reports.length ? d.reports.map(resCard).join("") : `<div class="empty" style="grid-column:1/-1;padding:30px 10px">${ic("search")}<p>Essayez une autre ville, une période plus large ou moins de filtres.</p></div>`;
    } catch (e) { toast(e.message, "bad"); }
  };
  const later = () => { clearTimeout(t); t = setTimeout(run, 250); };
  $("#sq").oninput = e => { S.q = e.target.value; later(); };
  const done = close => { close(); searchView(); };
  $("#fwhere").onclick = () => sheet(`<h3>Où ?</h3>
      <div class="row2"><input class="input" id="scity" list="citylist" placeholder="Une ville" value="${S.city && S.city !== "Ma position" ? esc(S.city) : ""}" autocomplete="off"><button class="btn icon" id="sme" aria-label="Près de moi">${ic("locate")}</button></div>
      <div class="chips" style="margin-top:12px">${CITIES.slice(0, 8).map(c => `<button class="chip ${S.city === c[0] ? "on" : ""}" data-c="${esc(c[0])}">${esc(c[0])}</button>`).join("")}</div>
      <span class="lbl" style="display:block;margin:16px 0 8px">Rayon</span>
      <div class="chips">${[5, 20, 50].map(k => `<button class="chip ${S.radius === k ? "on" : ""}" data-r="${k}">${k} km</button>`).join("")}</div>
      <button class="btn block" id="sall" style="margin-top:18px">Toute la France</button>`, (p, close) => {
    const pick = (name, ll) => { S.city = name; S.near = ll; done(close); };
    $("#scity", p).onchange = e => { const v = e.target.value.trim(), c = cityCoords(v); if (!v) return; if (c) pick(v, c); else toast("Ville inconnue : choisissez dans la liste.", "bad"); };
    $$("[data-c]", p).forEach(b => b.onclick = () => pick(b.dataset.c, cityCoords(b.dataset.c)));
    $$("[data-r]", p).forEach(b => b.onclick = () => { S.radius = +b.dataset.r; $$("[data-r]", p).forEach(x => x.classList.toggle("on", x === b)); if (S.near) done(close); });
    $("#sme", p).onclick = () => hasGeo() ? getPosBtn($("#sme", p), q => { userPos = [q.coords.latitude, q.coords.longitude]; pick("Ma position", userPos); }, () => toast("Position refusée.", "bad"), {timeout: 8000}) : toast("Position indisponible.", "bad");
    $("#sall", p).onclick = () => pick("", null);
  });
  $("#fwhen").onclick = () => sheet(`<h3>Quand ?</h3>
      <div class="chips">${PERIODS.map(([k, l]) => `<button class="chip ${S.period === k ? "on" : ""}" data-p="${k}">${k === "all" ? "Tout" : l}</button>`).join("")}</div>
      <div class="row2" id="sdates" ${S.period === "custom" ? "" : "hidden"} style="margin-top:14px"><input class="input" type="date" id="sfrom" value="${S.from}" aria-label="Du"><input class="input" type="date" id="sto" value="${S.to}" aria-label="Au"></div>
      <button class="btn primary block" id="sok" style="margin-top:18px">Valider</button>`, (p, close) => {
    $$("[data-p]", p).forEach(b => b.onclick = () => { S.period = b.dataset.p; if (S.period !== "custom") return done(close); $$("[data-p]", p).forEach(x => x.classList.toggle("on", x === b)); $("#sdates", p).hidden = false; });
    $("#sok", p).onclick = () => { S.from = $("#sfrom", p).value; S.to = $("#sto", p).value; done(close); };
  });
  $("#fmore").onclick = () => sheet(`<h3>Filtres</h3>
      <span class="lbl" style="display:block;margin:4px 0 8px">Forces présentes</span>
      <div class="chips">${Object.entries(INVOLVED).filter(([k]) => k !== "inconnu").map(([k, v]) => `<button class="chip ${S.involved === k ? "on" : ""}" data-inv="${k}">${v}</button>`).join("")}</div>
      <span class="lbl" style="display:block;margin:16px 0 8px">Type d'intervention</span>
      <div class="chips">${Object.entries(TAGS).map(([k, v]) => `<button class="chip ${S.tags.includes(k) ? "on" : ""}" data-tg="${k}">${v}</button>`).join("")}</div>
      <button class="btn primary block" id="sok" style="margin-top:18px">Voir les vidéos</button>`, (p, close) => {
    $$("[data-inv]", p).forEach(b => b.onclick = () => { S.involved = S.involved === b.dataset.inv ? "" : b.dataset.inv; $$("[data-inv]", p).forEach(x => x.classList.toggle("on", x.dataset.inv === S.involved)); });
    $$("[data-tg]", p).forEach(b => b.onclick = () => { const k = b.dataset.tg; S.tags = S.tags.includes(k) ? S.tags.filter(x => x !== k) : [...S.tags, k]; b.classList.toggle("on"); });
    $("#sok", p).onclick = () => done(close);
  });
  const rs = $("#sreset"); if (rs) rs.onclick = () => { search = {q: "", city: "", near: null, radius: 20, period: "all", from: "", to: "", involved: "", tags: []}; searchView(); };
  run();
}

/* ---------- INBOX / ZONES / THREADS ---------- */
const NIC = {zone: ["pin", "acc"], witness: ["users", "acc"], message: ["chat", ""]};
async function inboxView() {
  if (!me) {
    setTop("");
    return setView(`<div class="hero">${ic("bell", "lg")}<h2>Alertes et messages</h2><p>Soyez prévenu·e quand une vidéo est publiée près de chez vous, et échangez en privé avec les témoins.</p>
      <ul class="bul"><li>${ic("check")}Suivez jusqu'à 10 zones</li><li>${ic("check")}Messages privés, sans email visible</li></ul>
      <a class="btn primary block" href="#/login">Se connecter avec Telegram</a></div>`);
  }
  topBar({title: "Activité", actions: `<a class="iconbtn ib" href="#/amis" aria-label="Amis">${ic("users")}<i class="badge" id="inbfr" hidden></i></a><a class="iconbtn" href="#/zones" aria-label="Zones suivies">${ic("pin")}</a>`});
  api("api/friends").then(fr => { const k = fr.friends.filter(x => x.incoming).length, b = $("#inbfr"); if (b && k) { b.textContent = k; b.hidden = false; } }).catch(() => {});
  setView(`<div class="pad"><div class="skel" style="height:44px"></div></div>`);
  const [n, t, f] = await Promise.all([api("api/notifs"), api("api/threads"), api("api/follows")]);
  const um = t.threads.reduce((a, x) => a + x.unread, 0), un = n.notifs.filter(x => !x.read).length;
  const perm = "Notification" in window ? Notification.permission : "unsupported";
  const notifRow = x => {
    const [i, c] = NIC[x.kind] || ["bell", ""];
    const href = x.thread_id ? `#/thread/${x.thread_id}` : x.report_id ? `#/report/${x.report_id}` : "#/inbox";
    return `<a class="nrow" href="${href}"><span class="nic ${c}">${ic(i)}</span><div class="t"><b>${esc(x.text)}</b><small>${cap(ago(x.created))}</small></div>${x.read ? "" : '<span class="dot"></span>'}</a>`;
  };
  const threadRow = x => `<a class="nrow" href="#/thread/${x.id}"><span class="av ${x.i_am_author ? "w" : ""}">${x.i_am_author ? "T" : "A"}</span><div class="t"><b>${esc(x.other)}</b>
      <small>${x.report ? esc(whereTxt(x.report)) + " · " + ago(x.report.event_ts) : ""}${x.filmed ? " · a filmé" : ""}${x.closed ? " · fermée" : ""}</small>
      ${x.last ? `<span class="prev">${x.last.mine ? "Vous : " : ""}${esc(x.last.body)}</span>` : ""}</div>${x.unread ? `<span class="cnt">${x.unread}</span>` : ""}</a>`;
  setView(`<div class="pad"><div class="seg"><button data-it="alerts" class="${inboxTab === "alerts" ? "on" : ""}">Alertes${un ? ` (${un})` : ""}</button><button data-it="msgs" class="${inboxTab === "msgs" ? "on" : ""}">Messages${um ? ` (${um})` : ""}</button></div></div>
    ${inboxTab === "alerts" ? `
      ${!f.follows.length ? `<div class="pad"><div class="notice warn">${ic("pin")}<div><b style="color:var(--fg)">Suivez une zone</b><br>Recevez une alerte dès qu'une vidéo est publiée près de chez vous ou dans votre ville.<br><a class="btn sm primary" style="margin-top:10px" href="#/zones">Choisir une zone</a></div></div></div>` : ""}
      ${perm === "default" && f.follows.length ? `<div class="pad"><div class="notice">${ic("bell")}<div>Activez les notifications pour être prévenu·e même quand l'onglet est en arrière-plan.<br><button class="btn sm" id="perm" style="margin-top:10px">Activer</button></div></div></div>` : ""}
      ${n.notifs.length ? `<div class="list" style="margin-top:14px">${n.notifs.map(notifRow).join("")}</div>` : `<div class="empty">${ic("bell")}<h3>Rien de nouveau</h3><p>Vos alertes de zone et les témoins qui vous écrivent apparaîtront ici.</p></div>`}`
    : t.threads.length ? `<div class="list" style="margin-top:14px">${t.threads.map(threadRow).join("")}</div>`
      : `<div class="empty">${ic("chat")}<h3>Aucune conversation</h3><p>Touchez « J'étais là » sous une vidéo pour écrire à son auteur·rice, ou attendez qu'un témoin vous écrive.</p></div>`}`);
  $$("[data-it]").forEach(b => b.onclick = () => { inboxTab = b.dataset.it; inboxView(); });
  const pb = $("#perm"); if (pb) pb.onclick = async () => { await Notification.requestPermission(); inboxView(); };
  if (inboxTab === "alerts" && un) { api("api/notifs/read", {all: true}).then(() => { unread = 0; setBadge(0); }).catch(() => {}); }
}

async function zonesView() {
  if (!me) { afterLogin = "#/zones"; return location.hash = "#/login"; }
  topBar({title: "Mes zones", back: true});
  const f = (await api("api/follows")).follows;
  let pick = null, radius = 5;
  const perm = "Notification" in window ? Notification.permission : "unsupported";
  let al = {linked: false, kinds: "all", bot: AUTH.bot || ""};
  try { al = await api("api/alerts"); } catch {}
  const alOn = al.kinds === "all" ? Object.keys(SIGNALS) : al.kinds.split(",");
  setView(`<div class="pad"></div>
    ${f.length ? `<div class="list">${f.map(z => `<div class="li">${ic("pin")}<div><b>${esc(z.label)}</b><small>Rayon de ${z.radius_km} km</small></div><button class="iconbtn" data-del="${z.id}" aria-label="Ne plus suivre">${ic("trash")}</button></div>`).join("")}</div>` : ""}
    <div class="sect"><h2>${ic("plus")}Ajouter une zone</h2>
      <div class="field"><span class="lbl">Où ?</span><div class="row2"><input class="input" id="zc" list="citylist" placeholder="Une ville" autocomplete="off"><button class="btn icon" id="zme" aria-label="Ma position">${ic("locate")}</button></div><div class="help" id="zh">Choisissez une ville ou utilisez votre position.</div></div>
      <div class="minimap" id="zmap" style="height:200px;margin:4px 0 12px"></div>
      <div class="field"><span class="lbl">Rayon</span><div class="seg">${[1, 5, 10, 20, 50].map(k => `<button data-zr="${k}" class="${k === 5 ? "on" : ""}">${k} km</button>`).join("")}</div></div>
      <button class="btn primary block" id="zadd" style="margin-top:16px" disabled>Suivre cette zone</button></div>
    <div class="sect"><h2>${ic("bell")}Alertes Telegram</h2>
      ${al.linked ? `<p class="help">Activées : vous recevez un message du bot quand un signalement apparaît dans l'une de vos zones (au plus un toutes les 3 min).</p>
        <div class="chips sigk" id="alk">${Object.entries(SIGNALS).map(([k, l]) => `<button class="chip ${alOn.includes(k) ? "on" : ""}" data-k="${k}">${sgIc(k, "sm")}${l}</button>`).join("")}</div>
        <button class="btn block" id="almanif" style="margin-top:12px">${ic("users", "sm")}Mode manifestation : violences et interpellations seulement</button>
        <button class="btn block" id="aloff" style="margin-top:8px">Arrêter les alertes</button>`
      : f.length ? `<p class="help">Recevez un message Telegram quand un signalement (police, violences…) apparaît dans l'une de vos zones. Nous gardons alors le numéro de votre conversation avec le bot, seulement pour vous écrire. Vous pouvez tout supprimer à tout moment.</p>
        <button class="btn primary block" id="alon">${ic("bell", "sm")}Activer les alertes Telegram</button>`
      : `<p class="help">Ajoutez d'abord une zone ci-dessus : les alertes sont envoyées pour vos zones.</p>`}</div>
    <div class="sect"><h2>${ic("bell")}Notifications</h2><p class="help">${perm === "granted" ? "Activées sur cet appareil." : perm === "denied" ? "Bloquées : autorisez-les dans les réglages du navigateur." : perm === "unsupported" ? "Non disponibles sur ce navigateur." : "Pour être prévenu·e quand l'onglet est en arrière-plan."} Pour l'instant, elles ne marchent que si Témoin est ouvert (onglet ou appli).</p>
      ${perm === "default" ? `<button class="btn block" id="perm">Activer les notifications</button>` : ""}</div><div style="height:30px"></div>`);
  const zm = miniMap($("#zmap"), userPos || [46.6, 2.4], {interactive: true, zoom: userPos ? 11 : 5});
  let circle = null, dot = null;
  const draw = () => {
    if (!zm || !pick) return;
    if (circle) circle.remove(); if (dot) dot.remove();
    circle = L.circle(pick.ll, {radius: radius * 1000, color: "#e5484d", weight: 2, fillColor: "#e5484d", fillOpacity: .12}).addTo(zm);
    dot = L.circleMarker(pick.ll, {radius: 6, color: "#fff", weight: 2, fillColor: "#e5484d", fillOpacity: 1}).addTo(zm);
    zm.fitBounds(circle.getBounds(), {padding: [16, 16]});
  };
  const ready = (label, ll) => { pick = {label, ll}; $("#zc").value = label; $("#zh").textContent = `Zone : ${label}, rayon ${radius} km`; $("#zadd").disabled = false; draw(); };
  if (zm) zm.on("click", e => ready(city(e.latlng.lat, e.latlng.lng) ? `Près de ${city(e.latlng.lat, e.latlng.lng)}` : "Point sur la carte", [e.latlng.lat, e.latlng.lng]));
  $("#zc").onchange = e => { const c = cityCoords(e.target.value); if (c) ready(e.target.value.trim(), c); else { $("#zadd").disabled = true; $("#zh").textContent = "Ville inconnue : choisissez dans la liste."; } };
  $("#zme").onclick = () => hasGeo() ? getPosBtn($("#zme"), p => { const ll = [p.coords.latitude, p.coords.longitude]; ready(city(...ll) ? `Autour de moi (${city(...ll)})` : "Autour de moi", ll); }, () => toast("Position refusée.", "bad"), {timeout: 8000}) : toast("Position indisponible.", "bad");
  $$("[data-zr]").forEach(b => b.onclick = () => { radius = +b.dataset.zr; $$("[data-zr]").forEach(x => x.classList.toggle("on", x === b)); if (pick) ready(pick.label, pick.ll); });
  $("#zadd").onclick = async () => { try { await api("api/follows", {label: pick.label, lat: pick.ll[0], lon: pick.ll[1], radius_km: radius}); toast("Zone suivie."); zonesView(); } catch (e) { toast(e.message, "bad"); } };
  $$("[data-del]").forEach(b => b.onclick = async () => { await api(`api/follows/${b.dataset.del}/delete`, {}); toast("Zone retirée."); zonesView(); });
  const pb = $("#perm"); if (pb) pb.onclick = async () => { await Notification.requestPermission(); zonesView(); };
  const aon = $("#alon"); if (aon) aon.onclick = async () => {
    if (!al.bot) return toast("Bot indisponible.", "bad");
    try {
      const j = await api("api/alerts/link", {});
      const url = "https://t.me/" + al.bot + "?start=" + j.code, W = window.Telegram && window.Telegram.WebApp;
      if (W && W.openTelegramLink) W.openTelegramLink(url); else window.open(url, "_blank", "noopener");
      toast("Dans Telegram, appuyez sur « Démarrer ». Puis revenez ici.");
      const t = setInterval(async () => { if (!$("#alon")) return clearInterval(t); try { if ((await api("api/alerts")).linked) { clearInterval(t); zonesView(); } } catch {} }, 3000);
      cleanup.push(() => clearInterval(t));
    } catch (e) { toast(e.message, "bad"); }
  };
  const amf = $("#almanif"); if (amf) amf.onclick = async () => { try { await api("api/alerts/kinds", {kinds: ["violence", "arrest"]}); toast("Mode manifestation : violences et interpellations."); zonesView(); } catch (e) { toast(e.message, "bad"); } };
  const aoff = $("#aloff"); if (aoff) aoff.onclick = async () => { await api("api/alerts/off", {}); toast("Alertes arrêtées."); zonesView(); };
  $$("#alk .chip").forEach(b => b.onclick = async () => {
    b.classList.toggle("on");
    const ks = $$("#alk .chip.on").map(x => x.dataset.k);
    if (!ks.length) { b.classList.add("on"); return toast("Gardez au moins un type.", "bad"); }
    try { await api("api/alerts/kinds", {kinds: ks}); } catch (e) { toast(e.message, "bad"); }
  });
}

const hm = ts => new Date(ts * 1000).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"});
const bubble = m => `<div class="bub ${m.mine ? "me" : ""}"><p>${esc(m.body)}</p><small>${new Date(m.created * 1000).toLocaleDateString("fr-FR", {day: "numeric", month: "short"})} · ${hm(m.created)}</small></div>`;
async function threadView(id) {
  if (!me) { afterLogin = location.hash; return location.hash = "#/login"; }
  topBar({title: "Conversation", back: true});
  let t;
  try { t = await api("api/threads/" + id); } catch { return setView(`<div class="empty">${ic("chat")}<h3>Conversation introuvable</h3></div>`); }
  topBar({title: t.other, back: true, actions: `<a class="iconbtn" href="#/report/${t.report_id}" aria-label="Voir la vidéo">${ic("video")}</a><button class="iconbtn" id="tmenu" aria-label="Options">${ic("flag")}</button>`});
  setView(`<div class="chat">
      <div class="chatinfo">${ic("lock", "sm")}<span>Conversation privée${t.report ? ` · vidéo du ${esc(full(t.report.event_ts))}` : ""}. Les emails ne sont jamais montrés : ne partagez vos coordonnées que si vous le souhaitez.</span></div>
      ${t.filmed ? `<div class="chatinfo acc">${ic("video", "sm")}<span>${t.i_am_author ? "Ce témoin dit avoir aussi filmé la scène." : "Vous avez indiqué avoir aussi filmé."}</span></div>` : ""}
      ${t.i_am_author ? `<div class="chatinfo">${ic("scale", "sm")}<span>Pour une plainte, un témoin peut rédiger une attestation de témoin (formulaire Cerfa n°11527*03) avec une copie de sa pièce d'identité.</span></div>` : ""}
      <div id="msgs">${t.messages.map(bubble).join("")}</div></div>
    ${t.closed ? `<div class="composer" style="justify-content:center;color:var(--mut);font-size:14px">${ic("lock", "sm")} Conversation fermée</div>`
      : `<div class="composer"><textarea id="mx" rows="1" maxlength="2000" placeholder="Votre message"></textarea><button class="iconbtn send" id="ms" aria-label="Envoyer">${ic("send")}</button></div>`}`, {focus: true});
  const bottom = () => view.scrollTop = view.scrollHeight;
  bottom();
  let count = t.messages.length;
  const tick = setInterval(async () => {
    try { const n = await api("api/threads/" + id); if (n.messages.length !== count && $("#msgs")) { count = n.messages.length; $("#msgs").innerHTML = n.messages.map(bubble).join(""); bottom(); } } catch {}
  }, 5000);
  cleanup.push(() => clearInterval(tick));
  const mx = $("#mx");
  if (mx) {
    mx.oninput = () => { mx.style.height = "auto"; mx.style.height = Math.min(120, mx.scrollHeight) + "px"; };
    const send = async () => {
      const body = mx.value.trim(); if (!body) return;
      try { await api(`api/threads/${id}/send`, {body}); mx.value = ""; mx.oninput(); $("#msgs").insertAdjacentHTML("beforeend", bubble({mine: true, body, created: Date.now() / 1000})); count++; bottom(); }
      catch (e) { toast(e.message, "bad"); }
    };
    $("#ms").onclick = send;
    mx.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && window.matchMedia("(pointer:fine)").matches) { e.preventDefault(); send(); } };
  }
  $("#tmenu").onclick = () => sheet(`<h3>Options</h3>
    ${t.closed ? "" : `<button class="btn danger block" id="tclose">Fermer la conversation</button>`}<a class="btn ghost block" href="#/report/${t.report_id}">Voir la vidéo</a>`,
    (p, close) => { const b = $("#tclose", p); if (b) b.onclick = async () => { await api(`api/threads/${id}/close`, {}); close(); toast("Conversation fermée."); threadView(id); }; });
}

/* ---------- SYNCED ANGLES ---------- */
async function syncView(id) {
  topBar({title: "Angles synchronisés", back: true});
  let r;
  try { r = await api("api/reports/" + id); } catch { return setView(`<div class="empty">${ic("alert")}<h3>Introuvable</h3></div>`); }
  const all = [r, ...r.similar_reports].filter(x => x.kind === "video").sort((a, b) => a.event_ts - b.event_ts);
  if (all.length < 2) return setView(`<div class="empty">${ic("layers")}<h3>Un seul angle vidéo</h3><p>Il faut au moins deux vidéos du même événement.</p></div>`);
  const t0 = all[0].event_ts;
  const adj = all.map(() => 0), dur = all.map(x => x.duration || 0);
  // entered times are approximate: only use them by default if the clips would actually overlap
  const overlap = all.every((x, i) => i === 0 || x.event_ts - t0 < Math.min(...dur.filter(Boolean), 1e9));
  let mode = all.some(x => x.approx) || !overlap ? "align" : "real";
  let T = 0, playing = false, last = 0, audio = 0, raf;
  const off = i => (mode === "real" ? all[i].event_ts - t0 : 0) + adj[i];
  const total = () => Math.max(...all.map((x, i) => Math.max(0, off(i)) + dur[i])) - Math.min(0, ...all.map((x, i) => off(i)));
  const base = () => Math.min(0, ...all.map((x, i) => off(i)));
  const lbl = i => { const o = off(i); return `${o >= 0 ? "+" : "−"}${mmss(Math.abs(o))}`; };
  setView(`<div class="pad" style="padding-top:2px"><div class="seg"><button data-sm="align" class="${mode === "align" ? "on" : ""}">Départs alignés</button><button data-sm="real" class="${mode === "real" ? "on" : ""}">Heure saisie</button></div>
      <p class="help" style="margin:8px 0 0">Les heures sont saisies à la main : calez les vidéos sur un même bruit ou geste avec −1 s / +1 s. Touchez une vidéo pour entendre son son.</p></div>
    <div class="sync ${all.length > 2 ? "two" : ""}">${all.map((x, i) => `<div class="tile ${i === audio ? "audio" : ""}" data-i="${i}">
      <video muted playsinline preload="auto" src="media/${x.id}" poster="thumb/${x.id}"></video>
      <div class="lab"><span class="ov">Angle ${i + 1} · ${hm(x.event_ts)}</span>${i === audio ? `<span class="ov acc">${ic("sound")}</span>` : ""}</div>
      <div class="idle">Pas encore / terminé</div>
      <div class="adj"><button data-a="-1" data-i="${i}">−1 s</button><span class="ov" data-o="${i}">${lbl(i)}</span><button data-a="1" data-i="${i}">+1 s</button></div></div>`).join("")}</div>
    <div style="height:16px"></div>
    <div class="ctrl"><button class="pp" id="pp" aria-label="Lecture">${ic("play")}</button><input type="range" id="sk" min="0" step="0.05" value="0"><span class="tm" id="tm">0:00 / 0:00</span></div>`, {focus: true});
  const vids = $$(".tile video"), tiles = $$(".tile");
  vids.forEach((v, i) => v.onloadedmetadata = () => { if (isFinite(v.duration)) dur[i] = v.duration; $("#sk").max = total(); });
  const setAudio = i => { audio = i; vids.forEach((v, k) => v.muted = k !== i); tiles.forEach((tl, k) => { tl.classList.toggle("audio", k === i); const l = $(".lab", tl); l.innerHTML = `<span class="ov">Angle ${k + 1} · ${hm(all[k].event_ts)}</span>${k === i ? `<span class="ov acc">${ic("sound")}</span>` : ""}`; }); };
  tiles.forEach((tl, i) => tl.onclick = e => { if (!e.target.closest(".adj")) setAudio(i); });
  $$("[data-a]").forEach(b => b.onclick = e => { e.stopPropagation(); const i = +b.dataset.i; adj[i] += +b.dataset.a; $(`[data-o="${i}"]`).textContent = lbl(i); $("#sk").max = total(); apply(true); });
  $$("[data-sm]").forEach(b => b.onclick = () => { mode = b.dataset.sm; $$("[data-sm]").forEach(x => x.classList.toggle("on", x === b)); all.forEach((x, i) => $(`[data-o="${i}"]`).textContent = lbl(i)); $("#sk").max = total(); apply(true); });
  const apply = force => {
    vids.forEach((v, i) => {
      const local = T + base() - off(i);
      const on = local >= 0 && local < (dur[i] || 1e9);
      tiles[i].classList.toggle("off", !on);
      if (!on) { if (!v.paused) v.pause(); return; }
      if (force || Math.abs(v.currentTime - local) > 0.35) { try { v.currentTime = local; } catch {} }
      if (playing && v.paused) v.play().catch(() => {});
      if (!playing && !v.paused) v.pause();
    });
    $("#tm").textContent = `${mmss(T)} / ${mmss(total())}`;
    $("#sk").value = T;
  };
  const loop = now => {
    if (playing) { T += (now - last) / 1000; if (T >= total()) { T = total(); playing = false; $("#pp").innerHTML = ic("play"); } }
    last = now; apply(false); raf = requestAnimationFrame(loop);
  };
  $("#pp").onclick = () => { playing = !playing; if (playing && T >= total() - 0.05) T = 0; $("#pp").innerHTML = ic(playing ? "pause" : "play"); last = performance.now(); apply(true); };
  $("#sk").oninput = e => { T = +e.target.value; apply(true); };
  $("#sk").max = total();
  setAudio(0); raf = requestAnimationFrame(loop);
  cleanup.push(() => { cancelAnimationFrame(raf); vids.forEach(v => { v.pause(); v.removeAttribute("src"); v.load(); }); });
}


// one open fold at a time, everywhere (fiches, avis de l'IA, que faire…)
document.addEventListener("toggle", e => {
  const t = e.target;
  if (t.tagName !== "DETAILS" || !t.open) return;
  const scope = t.closest("#view, .sheet-panel") || document;
  scope.querySelectorAll("details[open]").forEach(o => { if (o !== t) o.open = false; });
}, true);

/* ---------- AIDE / URGENCE / ASSISTANT ---------- */
const AIM = {
  urgence: {t: "Question urgente · IA", ic: "sos", hello: "Je suis une IA, pas un service d'urgence. Décrivez la situation en une phrase. Si quelqu'un est blessé ou en danger, appelez d'abord le 15 ou le 112.",
    starters: ["Un policier me demande d'arrêter de filmer et veut mon téléphone", "Mon ami vient d'être embarqué, que puis-je faire ?", "Je suis contrôlé·e et je n'ai pas de papiers sur moi"]},
  droits: {t: "Mes droits · IA", ic: "scale", hello: "Je suis une IA, pas un·e avocat·e. Posez votre question sur vos droits face à la police, en manifestation ou après des violences.",
    starters: ["Ai-je le droit de filmer la police ?", "Combien de temps dure une garde à vue ?", "Que faire si le commissariat refuse ma plainte ?", "C'est quoi le numéro RIO ?", "Quels textes de loi connaître pour une manif ?"]},
  plainte: {t: "Brouillon de plainte · IA", ic: "doc", hello: "Je suis une IA : je prépare un brouillon, c'est vous qui le vérifiez et l'envoyez. Je vous aide à écrire une plainte au procureur. Racontez ce qui s'est passé : quand, où, ce qui a été fait, les blessures éventuelles, les témoins ou vidéos.",
    starters: ["J'ai été frappé·e pendant une interpellation", "On m'a insulté·e et poussé·e lors d'un contrôle"]},
  ddd: {t: "Préparer ma saisine · IA", ic: "shield", hello: "Je suis une IA, pas le Défenseur des droits. Je vous aide à préparer votre dossier (faits, chronologie, démarches, pièces) ; ensuite c'est vous qui l'envoyez : en ligne sur defenseurdesdroits.fr, par courrier gratuit (Libre réponse 71120, 75342 Paris CEDEX 07) ou auprès d'un·e délégué·e.",
    starters: ["Comment saisir le Défenseur des droits ?", "Est-ce que je peux le saisir en plus d'une plainte ?"]},
  temoin: {t: "Brouillon d'attestation · IA", ic: "users", hello: "Je suis une IA : je prépare un brouillon que vous recopiez sur le Cerfa n°11527*03. Je vous aide à écrire votre attestation de témoin : seulement ce que vous avez vu ou entendu vous-même.",
    starters: ["J'ai vu un homme se faire plaquer au sol", "Comment remplir l'attestation de témoin ?"]},
};
const aiChats = {}, aiSid = {};
const AIS = {
  all() { try { return JSON.parse(localStorage.getItem("wb_ai_sessions") || "[]"); } catch { return []; } },
  save(l) { try { localStorage.setItem("wb_ai_sessions", JSON.stringify(l.slice(0, 30))); } catch {} },
  put(sid, mode, hist) {
    if (!hist.length) return;
    const first = hist.find(m => m.role === "user");
    const l = AIS.all().filter(x => x.id !== sid);
    l.unshift({id: sid, mode, title: first ? first.content.slice(0, 90) : "Conversation", updated: Date.now(), messages: hist.slice(-40)});
    AIS.save(l);
  },
  del(sid) { AIS.save(AIS.all().filter(x => x.id !== sid)); },
};
const newSid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
function sessionsView() {
  topBar({title: "Mes sessions", back: true});
  const l = AIS.all();
  setView(`<p class="lede">Vos conversations avec l'assistant. Elles restent sur ce téléphone : rien n'est gardé sur nos serveurs.</p>
    ${l.length ? `<div class="list">${l.map(x => `<div class="li"><a href="#/assistant/${x.mode}?s=${x.id}" style="display:flex;gap:12px;align-items:center;flex:1;min-width:0">${ic((AIM[x.mode] || AIM.droits).ic)}<div><b style="display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(x.title)}</b><small>${esc((AIM[x.mode] || AIM.droits).t.replace(" · IA", ""))} · ${esc(shortDate(x.updated / 1000))} · ${x.messages.length} message${x.messages.length > 1 ? "s" : ""}</small></div></a><button class="iconbtn" data-sdel="${x.id}" aria-label="Supprimer">${ic("trash", "sm")}</button></div>`).join("")}</div>
      <div class="pad" style="margin-top:16px"><button class="btn ghost block" id="sall" style="color:var(--bad)">${ic("trash", "sm")}Tout effacer</button></div>`
      : `<div class="empty">${ic("chat")}<h3>Aucune session</h3><p>Posez une question à l'assistant : la conversation apparaîtra ici.</p><a class="btn" href="#/assistant/droits">Poser une question</a></div>`}`);
  $$("[data-sdel]").forEach(b => b.onclick = () => { AIS.del(b.dataset.sdel); sessionsView(); });
  const all = $("#sall"); if (all) all.onclick = () => { AIS.save([]); toast("Sessions effacées."); sessionsView(); };
}
function md(t) {
  const out = [], lines = esc(t).split("\n");
  let list = null, pre = null;
  const inline = x => x.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<i>$2</i>");
  const flush = () => { if (list) { out.push(`<${list.t}>${list.items.map(i => `<li>${inline(i)}</li>`).join("")}</${list.t}>`); list = null; } };
  for (const l of lines) {
    if (/^```/.test(l.trim())) { if (pre) { out.push(`<pre>${pre.join("\n")}</pre>`); pre = null; } else { flush(); pre = []; } continue; }
    if (pre) { pre.push(l); continue; }
    const ul = l.match(/^\s*[-•*]\s+(.*)/), ol = l.match(/^\s*\d+[.)]\s+(.*)/), h = l.match(/^#{1,6}\s+(.*)/);
    if (ul || ol) { const t = ul ? "ul" : "ol"; if (!list || list.t !== t) { flush(); list = {t, items: []}; } list.items.push((ul || ol)[1]); continue; }
    flush();
    if (h) out.push(`<h4>${inline(h[1])}</h4>`);
    else if (/^-{3,}$/.test(l.trim())) out.push("<hr style='border:0;border-top:1px solid var(--line);margin:8px 0'>");
    else if (l.trim()) out.push(`<p>${inline(l)}</p>`);
  }
  flush(); if (pre) out.push(`<pre>${pre.join("\n")}</pre>`);
  return out.join("");
}

const CALLS = (compact) => `<div class="calls">
  <a class="call big" href="tel:112"><b>${ic("phone")}112</b><span>Urgence, partout en Europe</span></a>
  <a class="call" href="tel:15"><b>${ic("phone")}15</b><span>SAMU · blessure</span></a>
  <a class="call" href="tel:18"><b>${ic("phone")}18</b><span>Pompiers</span></a>
  <a class="call" href="tel:17"><b>${ic("phone")}17</b><span>Police secours</span></a>
  <a class="call" href="sms:114"><b>${ic("chat")}114</b><span>${compact ? "SMS" : "Urgence par SMS (sourds, ou si parler est dangereux)"}</span></a></div>`;

function humanSheet(convo) {
  sheet(`<h3>${ic("users")} Parler à un humain</h3>
    <div class="sublabel" style="margin:14px 0 8px">En danger maintenant</div>
    <div class="calls" style="padding:0;grid-template-columns:1fr 1fr"><a class="call big" style="grid-column:span 1" href="tel:112"><b>${ic("phone")}112</b></a><a class="call" href="tel:15"><b>${ic("phone")}15</b><span>SAMU</span></a></div>
    <div class="sublabel" style="margin:16px 0 4px">Pour vos droits et vos démarches</div>
    <div class="list" style="margin:0">
      <a class="li" href="tel:0753052530">${ic("scale")}<div><b>Legal team</b><small>07 53 05 25 30 · équipe juridique</small></div>${ic("phone", "chev")}</a>
      <a class="li" href="tel:0969390000">${ic("shield")}<div><b>Défenseur des droits</b><small>09 69 39 00 00 · autorité indépendante</small></div>${ic("phone", "chev")}</a>
      <a class="li" href="https://www.defenseurdesdroits.fr/saisir" target="_blank" rel="noopener">${ic("doc")}<div><b>Saisir le Défenseur en ligne</b><small>ou rencontrer un·e délégué·e près de chez vous</small></div>${ic("chev", "chev")}</a>
      <a class="li" href="tel:3039">${ic("scale")}<div><b>Point-justice · 30 39</b><small>Juristes, information juridique gratuite</small></div>${ic("phone", "chev")}</a>
      <div class="li">${ic("user")}<div><b>Un·e avocat·e</b><small>Demandez la permanence de l'ordre des avocats (barreau) de votre ville. Aide juridictionnelle possible selon vos ressources.</small></div></div>
    </div>
    ${convo ? `<button class="btn block" id="cpc" style="margin-top:14px">${ic("copy", "sm")}Copier cette conversation</button>` : ""}
    <button class="btn ghost block" id="hclose">Fermer</button>`, (p, close) => {
    $("#hclose", p).onclick = close;
    const c = $("#cpc", p); if (c) c.onclick = async () => { try { await copyText(convo); toast("Conversation copiée."); } catch { toast("Copie impossible.", "bad"); } };
  });
}

const NEEDS_NET = ["", "commentaires", "fil", "map", "account", "dossiers", "soutenus", "report", "search", "inbox", "zones", "thread", "sync", "amis", "admin"];
async function offlineView() {
  document.body.classList.add("offmode");
  netBar();
  setTop(`<h1 style="margin-left:12px">Hors ligne</h1>`);
  setView(`<div class="pad">
      <p class="help">${NET_ERR[netCode] || "Sans connexion"}${netCode ? ` (code ${netCode})` : ""}. Le reste de Témoin revient tout seul avec la connexion.</p>
      <button class="btn block" id="offretry" style="margin-bottom:10px">Réessayer</button>
      ${!signedIn() ? `<div class="notice warn">${ic("lock")}<div>Connectez-vous quand le réseau revient : Témoin s'utilise avec un compte.</div></div>` : canLive() ? `<a class="btn primary block" href="#/live">${ic("rec")}Filmer</a><p class="help" style="margin-top:8px">La vidéo reste sur ce téléphone et part dès que le serveur répond.</p>` : `<div class="notice warn">${ic("alert")}<div>Filmez avec l'appareil photo du téléphone, puis ajoutez la vidéo ici quand la connexion revient.</div></div>`}
    </div>
    <div class="sublabel">En attente sur ce téléphone</div><div class="list" id="offq"><div class="li">${ic("clock")}<div><small>Lecture…</small></div></div></div>
    <div class="ucalls" role="group" aria-label="Numéros d'urgence">
      <a class="uc sos" href="tel:112"><b>112</b><span>Urgence</span></a><a class="uc" href="tel:15"><b>15</b><span>SAMU</span></a><a class="uc" href="tel:17"><b>17</b><span>Police</span></a><a class="uc" href="tel:18"><b>18</b><span>Pompiers</span></a><a class="uc" href="sms:114"><b>114</b><span>SMS</span></a></div>
    <div class="sublabel">Que faire face à la police</div>
    <div class="pad">${FICHES()}</div>`);
  $("#offretry").onclick = async () => { const b = $("#offretry"); b.disabled = true; b.innerHTML = '<span class="spin"></span>'; await netProbe(); if (netCode && b.isConnected) { b.disabled = false; b.textContent = "Réessayer"; toast(`${NET_ERR[netCode]} (${netCode})`, "bad"); } };
  let rows = "";
  try {
    const keys = await idb("readonly", st => st.getAllKeys(IDBKeyRange.bound("live:", "live:\uffff")));
    for (const k of keys) {
      const m = await idb("readonly", st => st.get(k)); if (!m) continue;
      const n = await idbS("chunks", "readonly", st => st.count(chunkRange(k.slice(5))));
      if (!n) continue;
      const when = m.started ? new Date(m.started < 1e12 ? m.started * 1000 : m.started).toLocaleString("fr-FR", {day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"}) : "";
      rows += `<div class="li">${ic("video")}<div><b>Vidéo ${esc(when)}</b><small>Environ ${mmss(n * LIVE_SLICE / 1000)} à envoyer</small></div></div>`;
    }
  } catch {}
  const q = $("#offq");
  if (q) q.innerHTML = rows || `<div class="li">${ic("check")}<div><small>Aucune vidéo en attente.</small></div></div>`;
}

function infosView() {
  topBar({title: "Informations utiles", back: true});
  const call = (tel, icon, t, sub) => `<a class="li" href="tel:${tel}">${ic(icon)}<div><b>${t}</b><small>${sub}</small></div>${ic("phone", "chev")}</a>`;
  setView(`<div class="sublabel">Urgence</div>
    <div class="ucalls" role="group" aria-label="Numéros d'urgence">
      <a class="uc sos" href="tel:112"><b>112</b><span>Urgence</span></a>
      <a class="uc" href="tel:15"><b>15</b><span>SAMU</span></a>
      <a class="uc" href="tel:17"><b>17</b><span>Police</span></a>
      <a class="uc" href="tel:18"><b>18</b><span>Pompiers</span></a>
      <a class="uc" href="sms:114"><b>114</b><span>SMS</span></a></div>
    <div class="sublabel">Aide juridique · gratuit</div>
    <div class="list">
      ${call("0753052530", "scale", "Legal team", "07 53 05 25 30 · équipe juridique de la manif")}
      ${call("3039", "scale", "Point-justice", "30 39 · juristes, information juridique gratuite")}
      <div class="li">${ic("user")}<div><b>Un·e avocat·e</b><small>Permanence du barreau de votre ville. Aide juridictionnelle possible selon vos ressources.</small></div></div>
    </div>
    <div class="sublabel">Signaler un abus</div>
    <div class="list">
      ${call("0969390000", "shield", "Défenseur des droits", "09 69 39 00 00 · autorité indépendante, appel non surtaxé")}
      <a class="li" href="https://www.defenseurdesdroits.fr/saisir" target="_blank" rel="noopener">${ic("doc")}<div><b>Le saisir en ligne</b><small>defenseurdesdroits.fr, ou un·e délégué·e près de chez vous</small></div>${ic("chev", "chev")}</a>
      <button class="li" id="ddaddr">${ic("doc")}<div><b>Lui écrire, sans timbre</b><small>Défenseur des droits, Libre réponse 71120, 75342 Paris CEDEX 07</small></div>${ic("copy", "chev")}</button>
    </div>
    <div class="sublabel">Porter plainte</div>
    <div class="list">
      <div class="li">${ic("flag")}<div><b>Au commissariat ou à la gendarmerie</b><small>N'importe lequel : ils doivent enregistrer la plainte</small></div></div>
      <a class="li" href="#/assistant/plainte">${ic("pen")}<div><b>Par lettre au procureur</b><small>Un brouillon à vérifier et envoyer vous-même</small></div>${ic("chev", "chev")}</a>
    </div>
    <p class="help" style="padding:14px 16px 30px">Informations générales, pas un avis juridique.</p>`);
  $("#ddaddr").onclick = async () => { try { await copyText("Défenseur des droits\nLibre réponse 71120\n75342 Paris CEDEX 07"); toast("Adresse copiée."); } catch { toast("Copie impossible.", "bad"); } };
}
function outilsView() {
  setTop(`<h1 style="margin-left:12px">Mes droits</h1>${bell()}`); P.set("fiches", true);
  const row = (href, icon, t, sub) => `<a class="li" href="${href}">${ic(icon)}<div><b>${t}</b><small>${sub}</small></div>${ic("chev", "chev")}</a>`;
  setView(`<div class="ucalls" role="group" aria-label="Numéros d'urgence">
      <a class="uc sos" href="tel:112"><b>112</b><span>Urgence</span></a>
      <a class="uc" href="tel:15"><b>15</b><span>SAMU</span></a>
      <a class="uc" href="tel:17"><b>17</b><span>Police</span></a>
      <a class="uc" href="tel:18"><b>18</b><span>Pompiers</span></a>
      <a class="uc" href="sms:114"><b>114</b><span>SMS</span></a></div>
    <section class="ask">
      <div class="askhead">${ic("spark")}<div><b>Aide pour mes droits</b><small>Une IA vous répond tout de suite. Elle peut se tromper.</small></div></div>
      <form class="askbox" id="askf"><input class="input" id="askq" maxlength="300" enterkeyhint="send" placeholder="Posez votre question" aria-label="Votre question"><button class="send" aria-label="Demander">${ic("send")}</button></form>
      <div class="askchips">${AIM.droits.starters.map(q => `<button type="button" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <a class="btn sm block sessbtn" href="#/sessions">${ic("chat", "sm")}Mes sessions${AIS.all().length ? ` · ${AIS.all().length}` : ""}</a>
    </section>
    <div class="dbig">
      <a class="dbtn" href="#/infos">${ic("phone")}<b>Informations utiles</b><small>Numéros, contacts, porter plainte</small></a>
      <a class="dbtn" href="#/reflexes?then=%23/outils">${ic("shield")}<b>Les bons réflexes</b><small>Checklist et que faire face à la police</small></a>
    </div>
    <div class="sublabel">Préparer mes démarches · IA</div>
    <div class="list">
      ${row("#/assistant/plainte", "doc", "Brouillon de plainte", "Lettre au procureur, à vérifier et envoyer vous-même")}
      ${row("#/assistant/ddd", "shield", "Saisir le Défenseur des droits", "Préparer le dossier : faits, dates, pièces")}
      ${row("#/assistant/temoin", "users", "Attestation de témoin", "Texte à recopier sur le Cerfa n°11527*03")}
      ${row("#/assistant/urgence", "chat", "Question urgente", "Réponse courte, en 3 à 5 gestes")}
    </div>
    <p class="help" style="padding:14px 16px 30px">Les numéros, les fiches et les contacts marchent sans IA. L'assistant n'est ni le Défenseur des droits, ni un·e avocat·e : c'est vous qui envoyez.</p>`);
  const ask = q => { q = (q || "").trim(); if (!q) { const i = $("#askq"); i.focus(); bump(i); buzz(true); } if (q) { aiSid.droits = newSid(); location.hash = "#/assistant/droits?q=" + encodeURIComponent(q); } };
  $("#askf").onsubmit = e => { e.preventDefault(); ask($("#askq").value); };
  $$("[data-q]").forEach(b => b.onclick = () => ask(b.dataset.q));
}

const FICHES = () => {
  const card = (icon, title, items, open) => `<details class="acc" ${open ? "open" : ""}><summary>${ic(icon)}${title}${ic("chev", "chev")}</summary><ul class="check-list">${items.map(i => `<li>${i}</li>`).join("")}</ul></details>`;
  return `${card("shield", "Je suis contrôlé·e ou interpellé·e", ["<b>Restez calme</b>, mains visibles, ne touchez pas les agents.", "Donnez votre identité. Vous pouvez demander calmement le motif.", "<b>Ne résistez pas</b>, même si c'est injuste : la rébellion est un délit. Vous contesterez après.", "Après l'identité : <b>« Je n'ai rien à déclarer »</b>, à chaque question.", "En garde à vue : demandez <b>l'avocat·e dont vous avez le nom</b> (sinon un·e commis·e d'office), <b>un médecin</b>, et de prévenir un proche. <b>Ne signez rien</b> : ce n'est pas obligatoire.", "Retenez l'heure et les numéros <b>RIO</b> (7 chiffres sur l'uniforme)."], true)}
      ${card("video", "Je vois quelqu'un se faire frapper", ["Votre sécurité d'abord. <b>Filmez à distance</b>, sans gêner, en continu.", "Ne vous interposez pas physiquement.", "Personne blessée : appelez le <b>15</b> ou le <b>112</b>.", "Si un agent veut votre téléphone : vous n'êtes pas obligé·e de le donner, mais <b>ne résistez pas</b> s'il le prend. Notez l'heure et son RIO.", "Une arrestation ? Appelez la <b>Legal team (07 53 05 25 30)</b> : heure, lieu, et le nom si vous le connaissez.", "Après : gardez la vidéo originale et proposez-la à la personne."])}
      ${card("alert", "Je suis blessé·e", ["Urgence : <b>15</b> ou <b>112</b>.", "Allez aux urgences ou chez un médecin <b>dès que possible</b>.", "Demandez un <b>certificat médical</b> qui décrit les blessures et fixe l'<b>ITT</b>.", "Photographiez les blessures avec la date, gardez les vêtements abîmés."])}
      ${card("users", "Un proche est en garde à vue", ["La garde à vue dure 24 h, renouvelable une fois (plus pour certains faits graves).", "Il ou elle a droit à un·e avocat·e : <b>vous pouvez en désigner un·e</b>.", "Il ou elle a droit à un médecin et à faire prévenir un proche.", "Appelez la <b>Legal team (07 53 05 25 30)</b> : donnez son nom, l'heure et le lieu de l'arrestation.", "Pour de l'aide : Point-justice <b>30 39</b>."])}`;
};
// ---------- SOS : assistant pas à pas ----------
const SOS_FLOWS = [
  {id: "danger", icon: "alert", t: "Je suis en danger", d: "Menace, agression, foule dangereuse", steps: [
    {t: "Éloignez-vous", d: "Partez du danger vers un endroit <b>éclairé et fréquenté</b> : commerce, café, groupe de personnes.<br>Marchez vite, ne courez pas dans une foule. Ne vous isolez pas."},
    {t: "Appelez le 112", d: "Dites : <b>où vous êtes</b> (rue, ville), <b>ce qui se passe</b>, et si quelqu'un est blessé. Restez en ligne.<br>Si parler est dangereux : envoyez un SMS au <b>114</b>.", acts: [["call", "112", "Appeler le 112"], ["sms", "114", "SMS au 114"]]},
    {t: "Prévenez un proche", d: "Envoyez votre position à quelqu'un de confiance, pour qu'il sache où vous êtes.", acts: [["loc"]]},
    {t: "Filmez, seulement si c'est sans risque", d: "Une vidéo sauvegardée en direct reste à l'abri même si on vous prend le téléphone.", acts: [["live"]]}]},
  {id: "hurt", icon: "plus", t: "Quelqu'un est blessé", d: "Il ou elle saigne, ne répond pas", steps: [
    {t: "Protégez-vous d'abord", d: "Vérifiez qu'il n'y a plus de danger pour vous <b>et</b> pour la personne. Ne vous mettez pas en danger."},
    {t: "Appelez le 15 ou le 112", d: "Dites <b>où vous êtes</b> et ce que vous voyez. Mettez le téléphone sur haut-parleur : ils vous guident.", acts: [["call", "15", "Appeler le 15 (SAMU)"], ["call", "112", "Appeler le 112"]]},
    {t: "Elle saigne", d: "<b>Appuyez fort et sans relâcher</b> sur la plaie avec un tissu propre.<br>S'il s'imbibe, ne l'enlevez pas : ajoutez-en un autre par-dessus et continuez d'appuyer."},
    {t: "Elle ne répond pas", d: "Elle <b>respire</b> : couchez-la sur le côté et surveillez sa respiration.<br>Elle <b>ne respire pas</b> : le 15 vous guide pour le massage cardiaque.<br>Ne la déplacez pas si elle s'est plainte du dos ou de la nuque, sauf danger immédiat."},
    {t: "Restez jusqu'aux secours", d: "Gardez-la au chaud, parlez-lui, notez l'heure. Cherchez un·e secouriste ou un <b>street medic</b> : croix sur le brassard, le casque ou le sac.", acts: [["signal", "Signaler un besoin de médic"]]}]},
  {id: "me", icon: "plus", t: "Je suis blessé·e", d: "Coup, chute, brûlure", steps: [
    {t: "Si c'est grave, appelez", d: "Difficulté à respirer, saignement qui ne s'arrête pas, perte de connaissance, douleur à la poitrine : <b>15</b> ou <b>112</b>.", acts: [["call", "15", "Appeler le 15 (SAMU)"], ["call", "112", "Appeler le 112"]]},
    {t: "Voyez un médecin", d: "Allez aux urgences ou chez un médecin <b>dès que possible</b>, même si cela semble léger."},
    {t: "Demandez un certificat médical", d: "Il doit décrire les blessures et fixer l'<b>ITT</b> (durée d'incapacité). Il servira si vous portez plainte."},
    {t: "Gardez les preuves", d: "Photographiez les blessures avec la date. Gardez les vêtements abîmés, sans les laver."}]},
  {id: "gas", icon: "alert", t: "Gaz lacrymogène", d: "Yeux, gorge, peau qui brûlent", steps: [
    {t: "Ne vous frottez pas", d: "<b>Ne touchez ni les yeux ni le visage.</b> Frotter étale le produit et brûle plus."},
    {t: "Sortez du nuage", d: "Éloignez-vous <b>face au vent</b>, vers l'air libre. Respirez calmement."},
    {t: "Rincez", d: "Rincez les yeux à l'eau claire ou au sérum physiologique, <b>du coin interne vers l'extérieur</b>, en laissant couler. Retirez les lentilles."},
    {t: "Changez de vêtements", d: "Dès que possible. Lavez peau et cheveux à l'eau froide.<br>Asthmatique : prenez votre traitement. Gêne pour respirer qui ne passe pas : <b>15</b>.", acts: [["call", "15", "Appeler le 15 (SAMU)"]]}]},
  {id: "malaise", icon: "alert", t: "Malaise, chaleur, panique", d: "Vertige, souffle court, angoisse", steps: [
    {t: "Posez-vous", d: "Asseyez-vous ou allongez-vous <b>au frais</b>, loin de la foule. Desserrez les vêtements."},
    {t: "Buvez", d: "De l'eau, par petites gorgées."},
    {t: "Respirez lentement", d: "Inspirez <b>4 secondes</b>, expirez <b>6 secondes</b>. Répétez pendant 2 minutes."},
    {t: "Quand appeler", d: "Douleur à la poitrine, confusion, perte de connaissance, malaise qui ne passe pas : <b>15</b> ou <b>112</b>.", acts: [["call", "15", "Appeler le 15 (SAMU)"], ["call", "112", "Appeler le 112"]]}]},
  {id: "arrest", icon: "shield", t: "Je suis contrôlé·e ou interpellé·e", d: "Contrôle, arrestation, garde à vue", steps: [
    {t: "Restez calme", d: "<b>Mains visibles</b>, ne touchez pas les agents.<br><b>Ne résistez pas</b>, même si c'est injuste : la rébellion est un délit. Vous contesterez après."},
    {t: "Donnez votre identité", d: "Vous pouvez demander calmement le motif.<br>Ensuite, à chaque question : <b>« Je n'ai rien à déclarer »</b>."},
    {t: "Retenez", d: "L'heure, le lieu, et le numéro <b>RIO</b> des agents (7 chiffres sur l'uniforme)."},
    {t: "Si vous êtes en garde à vue", d: "Demandez <b>l'avocat·e dont vous avez le nom</b> (sinon un·e commis·e d'office), <b>un médecin</b>, et de <b>prévenir un proche</b>.<br><b>Ne signez rien</b> : ce n'est pas obligatoire."},
    {t: "Faites prévenir la Legal team", d: "Un proche peut les appeler : nom, heure et lieu de l'arrestation.", acts: [["call", "0753052530", "Legal team · 07 53 05 25 30"]]}]},
  {id: "violence", icon: "video", t: "Je vois des violences", d: "Quelqu'un se fait frapper ou arrêter", steps: [
    {t: "Votre sécurité d'abord", d: "<b>Ne vous interposez pas physiquement.</b> Restez à distance, sans gêner."},
    {t: "Filmez", d: "Filmez à distance, en continu, avec le lieu et les agents visibles.", acts: [["live"]]},
    {t: "Y a-t-il un blessé ?", d: "Personne blessée : appelez le <b>15</b> ou le <b>112</b>.", acts: [["call", "15", "Appeler le 15 (SAMU)"], ["call", "112", "Appeler le 112"]]},
    {t: "Si un agent veut votre téléphone", d: "Vous n'êtes pas obligé·e de le donner, mais <b>ne résistez pas</b> s'il le prend. Notez l'heure et son RIO."},
    {t: "Une arrestation ?", d: "Appelez la <b>Legal team</b> : heure, lieu, et le nom de la personne si vous le connaissez.", acts: [["call", "0753052530", "Legal team · 07 53 05 25 30"]]},
    {t: "Après", d: "Gardez la vidéo originale et proposez-la à la personne.", acts: [["signal", "Signaler sur la carte"]]}]},
  {id: "proche", icon: "users", t: "Un proche est en garde à vue", d: "Que faire, qui appeler", steps: [
    {t: "Ses droits", d: "La garde à vue dure <b>24 h</b>, renouvelable une fois (plus pour certains faits graves).<br>Il ou elle a droit à un·e avocat·e, à un médecin et à faire prévenir un proche."},
    {t: "Appelez la Legal team", d: "Donnez son nom, l'heure et le lieu de l'arrestation.", acts: [["call", "0753052530", "Legal team · 07 53 05 25 30"]]},
    {t: "Désignez un·e avocat·e", d: "<b>Vous pouvez en désigner un·e</b> pour lui ou elle. Sinon, un·e commis·e d'office sera nommé·e."},
    {t: "Besoin d'aide ?", d: "Point-justice : un service gratuit d'information juridique.", acts: [["call", "3039", "Point-justice · 30 39"]]}]}
];

function urgenceView() {
  topBar({title: "SOS", back: true}); P.set("fiches", true);
  let flow = null, n = 0;
  const act = a => {
    if (a[0] === "call") return `<a class="btn block sosact" href="tel:${a[1]}">${ic("phone")}${a[2]}</a>`;
    if (a[0] === "sms") return `<a class="btn block sosact" href="sms:${a[1]}">${ic("chat")}${a[2]}</a>`;
    if (a[0] === "live") return `<a class="btn block sosact" href="${canLive() ? "#/live" : "#/new"}" style="background:var(--rec-dim);color:var(--rec-ink)">${ic("rec")}Filmer maintenant</a>`;
    if (a[0] === "loc") return `<button class="btn block sosact" type="button" data-sos="loc">${ic("pin")}Envoyer ma position</button>`;
    if (a[0] === "signal") return `<button class="btn block sosact" type="button" data-sos="signal">${ic("pin")}${a[1]}</button>`;
    return "";
  };
  const sendLoc = () => {
    if (!hasGeo()) return toast("La localisation n'est pas disponible.", "bad");
    getPos(p => {
      const msg = `URGENCE : j'ai besoin d'aide. Ma position : https://maps.google.com/?q=${p.coords.latitude.toFixed(5)},${p.coords.longitude.toFixed(5)}`;
      const pr = P.get("proche", null);
      if (pr && pr.phone) location.href = `sms:${pr.phone}?body=${encodeURIComponent(msg)}`;
      else if (NATIVE && NATIVE.share) NATIVE.share("Ma position", msg);
      else if (navigator.share) navigator.share({text: msg}).catch(() => {});
      else copyText(msg).then(() => toast("Message copié."), () => toast("Copie impossible.", "bad"));
    }, () => toast("Position inconnue : activez la localisation.", "bad"), {timeout: 8000, maximumAge: 30000, enableHighAccuracy: true});
  };
  const wire = () => {
    $$("[data-flow]").forEach(b => b.onclick = () => { flow = SOS_FLOWS.find(f => f.id === b.dataset.flow); n = 0; render(); });
    $$("[data-sos]").forEach(b => b.onclick = () => { if (b.dataset.sos === "loc") sendLoc(); else openSignal(() => {}); });
    const nx = $("#sosnext"), pv = $("#sosprev"), re = $("#sosagain");
    if (nx) nx.onclick = () => { n++; render(); };
    if (pv) pv.onclick = () => { if (n > 0) n--; else flow = null; render(); };
    if (re) re.onclick = () => { flow = null; n = 0; render(); };
  };
  const COL = {
    danger: ["#e5484d", "#fff", "sos-danger", "En danger"], hurt: ["#ff8a1f", "#1b0f00", "sos-hurt", "Quelqu'un est blessé"],
    me: ["#ec4899", "#fff", "sos-me", "Je suis blessé·e"], gas: ["#8b5cf6", "#fff", "sg-gas", "Gaz lacrymogène"],
    malaise: ["#14b8a6", "#031f1b", "sos-malaise", "Malaise"], arrest: ["#3b82f6", "#fff", "sg-arrest", "Contrôle ou arrestation"],
    violence: ["#facc15", "#1b1500", "video", "Je vois des violences"], proche: ["#22c55e", "#04200d", "users", "Proche en garde à vue"]};
  const render = () => {
    const call = `<a class="sos112" href="tel:112">${ic("phone")}<b>112</b><span>Appeler maintenant</span></a>`;
    if (!flow) {
      setView(`<div class="soswrap">${call}
        <div class="sosgrid">${SOS_FLOWS.map((f, i) => { const c = COL[f.id]; return `<button class="sostile" type="button" data-flow="${f.id}" style="--c:${c[0]};--k:${c[1]};--i:${i}">${ic(c[2])}<b>${c[3]}</b></button>`; }).join("")}</div>
        <a class="sosask" href="#/assistant/urgence">${ic("chat", "sm")}Poser une question à l'assistant</a></div>`, {flush: true, anim: false});
    } else {
      const c = COL[flow.id], N = flow.steps.length, style = `--c:${c[0]};--k:${c[1]}`;
      const prog = `<div class="sosprog">${flow.steps.map((_, i) => `<i class="${i <= Math.min(n, N) ? "on" : ""}"></i>`).join("")}</div>`;
      if (n >= N) {
        setView(`<div class="soswrap" style="${style}">${call}${prog}<div class="sosbody" key="done"><div class="sosbadge done">${ic("check")}</div>
          <h2>C'est fait</h2><p>Si la situation change ou si vous avez un doute, appelez le <b>112</b>. Vous n'avez pas à rester seul·e : prévenez un proche.</p>
          ${act(["loc"])}${act(["live"])}</div>
          <div class="sosnav"><button class="btn sosnext" id="sosagain" type="button">Revenir au début</button></div></div>`, {flush: true, anim: false});
      } else {
        const s = flow.steps[n], last = n === N - 1;
        setView(`<div class="soswrap" style="${style}">${call}${prog}<div class="sosbody" key="${n}"><div class="sosbadge">${ic(c[2])}</div>
          <small>${c[3]} · étape ${n + 1} sur ${N}</small><h2>${s.t}</h2><p>${s.d}</p>
          ${(s.acts || []).map(a => act(a)).join("")}</div>
          <div class="sosnav"><button class="btn" id="sosprev" type="button">${n ? "Retour" : "Menu"}</button><button class="btn sosnext" id="sosnext" type="button">${last ? "Terminer" : "Étape suivante"}</button></div></div>`, {flush: true, anim: false});
      }
    }
    wire();
  };
  render();
}

function assistantView(mode, autoQ, wantSid) {
  const M = AIM[mode] || AIM.droits; mode = AIM[mode] ? mode : "droits";
  const sid = aiSid[mode] = wantSid || aiSid[mode] || newSid();
  const saved = AIS.all().find(x => x.id === sid);
  const hist = aiChats[sid] = aiChats[sid] || (saved ? saved.messages.slice() : []);
  topBar({title: M.t, back: true, actions: `<button class="iconbtn" id="clr" aria-label="Effacer la conversation">${ic("trash")}</button>`});
  const HUM = /\[\s*HUMAIN\s*\]/gi;
  const clean = c => c.replace(HUM, "").trim();
  // deterministic safety net: these topics always get the human-help card, whatever the model answers
  const RISKY = /\b(humain|vraie personne|quelqu.un de r[ée]el|parler à quelqu|avocat|d[ée]lai|appel|recours|opposition|pourvoi|tribunal|jugement|juge|condamn|convoqu|proc[eè]s|audience|comparution|casier|suicid|me tuer|en finir)/i;
  const bubbleAI = (c, i) => {
    const q = hist[i - 1] && hist[i - 1].role === "user" ? hist[i - 1].content : "";
    const needHuman = /\[\s*HUMAIN\s*\]/i.test(c) || RISKY.test(q);
    return `<div class="bub ai"><div class="md">${md(clean(c))}</div><div class="tools-row"><button data-cp="${i}">${ic("copy", "sm")}Copier</button></div></div>
      ${needHuman ? `<div class="notice warn" style="margin:2px 0 4px">${ic("users")}<div><b style="color:var(--fg)">L'IA ne peut pas aller plus loin sur ce point.</b><br>Une vraie personne peut vous aider, gratuitement : touchez « Parler à un humain » juste en dessous.</div></div>` : ""}`;
  };
  const convoText = () => hist.map(m => (m.role === "user" ? "Moi : " : "Assistant IA : ") + clean(m.content)).join("\n\n");
  const render = () => {
    $("#msgs").innerHTML = `<div class="bub ai"><div class="md"><p>${esc(M.hello)}</p></div></div>` +
      hist.map((m, i) => m.role === "user" ? `<div class="bub me"><p>${esc(m.content)}</p></div>` : bubbleAI(m.content, i)).join("") +
      (hist.length ? "" : `<div class="starters">${M.starters.map(q => `<button data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>`);
    $$("[data-q]").forEach(b => b.onclick = () => ask(b.dataset.q));
    $$("[data-cp]").forEach(b => b.onclick = async () => { try { await copyText(clean(hist[+b.dataset.cp].content)); toast("Copié."); } catch { toast("Copie impossible.", "bad"); } });
    $$("[data-human]").forEach(b => b.onclick = () => humanSheet(convoText()));
    view.scrollTop = view.scrollHeight;
  };
  setView(`<div class="chat">
      ${mode === "urgence" ? `<div class="calls" style="padding:0;grid-template-columns:1fr 1fr 1fr"><a class="call big" style="grid-column:span 1" href="tel:112"><b>112</b></a><a class="call" href="tel:15"><b>15</b><span>SAMU</span></a><a class="call" href="sms:114"><b>114</b><span>SMS</span></a></div>` : ""}
      <div class="aiwarn">${ic("spark", "sm")}<span>Réponses générées par une IA (NVIDIA, hors UE) : elles peuvent contenir des erreurs et ne sont pas un avis d'avocat. N'écrivez ni nom, ni adresse, ni numéro : ils sont masqués avant l'envoi. Rien n'est gardé sur nos serveurs : la conversation reste sur ce téléphone (Mes sessions).</span></div>
      <div id="msgs"></div></div>
    <div style="position:sticky;bottom:65px;display:flex;justify-content:center;padding:0 0 8px;pointer-events:none"><button class="btn sm" id="hum" style="pointer-events:auto;box-shadow:0 4px 16px #0008">${ic("users", "sm")}Parler à un humain</button></div>
    <div class="composer"><textarea id="mx" rows="1" maxlength="2000" placeholder="Votre question"></textarea><button class="iconbtn send" id="ms" aria-label="Envoyer">${ic("send")}</button></div>`, {focus: true});
  render();
  let busy = false;
  async function ask(q) {
    q = (q || "").trim(); if (!q || busy) return;
    busy = true; hist.push({role: "user", content: q}); $("#mx").value = ""; $("#mx").style.height = "auto"; render();
    $("#msgs").insertAdjacentHTML("beforeend", `<div class="bub ai" id="live"><div class="md"><span class="typing"><i></i><i></i><i></i></span></div></div>`);
    view.scrollTop = view.scrollHeight;
    try {
      const r = await fetch("api/ai/chat", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode, messages: hist})});
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || "Assistant indisponible."); }
      const rd = r.body.getReader(), dec = new TextDecoder(); let all = "";
      for (;;) {
        const {done, value} = await rd.read(); if (done) break;
        all += dec.decode(value, {stream: true});
        const live = $("#live .md"); if (!live) return; live.innerHTML = md(all.replace(HUM, ""));
        if (view.scrollHeight - view.scrollTop - view.clientHeight < 160) view.scrollTop = view.scrollHeight;
      }
      hist.push({role: "assistant", content: all.trim() || "(pas de réponse)"});
      AIS.put(sid, mode, hist);
    } catch (e) {
      hist.pop(); toast(e.message, "bad"); $("#mx").value = q;
    }
    busy = false; if ($("#msgs")) render();
  }
  const mx = $("#mx");
  mx.oninput = () => { mx.style.height = "auto"; mx.style.height = Math.min(120, mx.scrollHeight) + "px"; };
  mx.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && window.matchMedia("(pointer:fine)").matches) { e.preventDefault(); ask(mx.value); } };
  $("#ms").onclick = () => ask(mx.value);
  $("#clr").onclick = () => { AIS.del(sid); delete aiChats[sid]; aiSid[mode] = newSid(); toast("Conversation effacée."); assistantView(mode); };
  $("#hum").onclick = () => humanSheet(hist.length ? convoText() : "");
  cleanup.push(() => { if (busy) busy = false; });
  if (autoQ) ask(autoQ);
}

/* ---------- router ---------- */
function setBadge(n) {
  $$("[data-badge]").forEach(b => { b.textContent = n > 9 ? "9+" : n; b.hidden = !n; });
}
async function refreshMe() {
  const was = !!me;
  try { const j = await api("api/me"); me = j.user; unread = j.unread || 0; if (j.auth) AUTH = j.auth; P.set("signed", !!me); } catch (e) { if (e.status && e.status < 500) { me = null; unread = 0; } }
  if (me && !was) liveResumeAll();
  if (me && !was && me.onboarded) P.set("guide_seen", true);   // an existing account: never ask for the profile again on a new browser or phone
  if (me && !was && !P.get("guide_seen", false) && !/^#\/(live|guide|new|processing)/.test(location.hash)) {
    P.set("guide_seen", true); me.onboarded = true; api("api/account/onboarded", {}).catch(() => {}); { const nxt = location.hash && location.hash !== "#/login" && location.hash !== "#/register" ? location.hash : "#/"; if (me.pseudo) afterGuide(nxt); else goTo("#/profil?then=" + encodeURIComponent(nxt), true); }
  }   // a live filmed while logged out is now sent to the account
  setBadge(me ? unread : 0);
}
setInterval(async () => {
  if (!me) return;
  try {
    const j = await api("api/me"), n = j.unread || 0;
    if (n > unread) {
      if (document.hidden && "Notification" in window && Notification.permission === "granted")
        new Notification("Témoin", {body: n - unread > 1 ? `${n - unread} nouvelles alertes` : "Nouvelle alerte ou message", tag: "temoin"});
      else toast(n - unread > 1 ? `${n - unread} nouvelles alertes` : "Nouvelle alerte");
    }
    unread = n; setBadge(n);
  } catch {}
}, 20000);
// signed in, or a phone that was signed in and can't reach the server right now (it may still film)
const signedIn = () => !!me || (P.get("signed", false) && (!!netCode || bootFailed));
const OPEN_ROUTES = ["login", "bienvenue", "apropos"];
async function gateView() {
  setTop("");
  setView(`<div class="land">
    <div class="landtop"><span class="landbrand">Témoin</span>${themeSeg()}</div>
    <span class="onbkick">Filmer. Garder. Prouver.</span>
    <h1 class="landh">Votre vidéo part<br>avant votre<br>téléphone.</h1>
    <p class="landp">Témoin envoie votre vidéo sur un serveur sécurisé pendant que vous filmez. Si on vous prend le téléphone, la preuve est déjà à l'abri.</p>
    <div class="landcta">
      <a class="btn primary block" href="#/login">Se connecter avec Telegram</a>
      <div id="gatep"></div>
    <div class="ohero" aria-hidden="true">
      <div class="ohcam"><s></s><s></s><s></s><s></s><span class="ohrec"><i></i>REC</span><b id="ohtc">00:00:00</b><div class="ohfocus"></div></div>
      <div class="ohflow"><i></i><i></i><i></i></div>
      <div class="ohsrv">${ic("check")}<span>À l'abri</span><b id="ohsv">00:00:00</b></div>
    </div>
    <ul class="landpts">
      <li>${ic("rec")}<div><b>Filmez sans risque</b><span>Un proche peut suivre en direct.</span></div></li>
      <li>${ic("layers")}<div><b>Publiez, flouté</b><span>Les visages sont floutés, les témoins du même moment réunis.</span></div></li>
      <li>${ic("scale")}<div><b>Connaissez vos droits</b><span>Contrôle, blessure, plainte : l'aide pas à pas.</span></div></li>
    </ul>
    </div>
    <div class="ucalls" role="group" aria-label="Numéros d'urgence"><a class="uc sos" href="tel:112"><b>112</b><span>Urgence</span></a><a class="uc" href="tel:15"><b>15</b><span>SAMU</span></a><a class="uc" href="tel:17"><b>17</b><span>Police</span></a><a class="uc" href="tel:18"><b>18</b><span>Pompiers</span></a><a class="uc" href="sms:114"><b>114</b><span>SMS</span></a></div>
    <div style="height:28px"></div></div>`, {focus: true});
  wireTheme();
  const tc = $("#ohtc"), sv = $("#ohsv");
  if (tc) {
    const f = n => `00:${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
    let n = 0;
    const tm = setInterval(() => { if (!tc.isConnected) return clearInterval(tm); n++; tc.textContent = f(n); sv.textContent = f(Math.floor(n / 3) * 3); }, 1000);
  }
  const n = (await pendingLive()).length;
  const el = $("#gatep");
  if (n && el) el.innerHTML = `<p class="help">${n > 1 ? n + " vidéos attendent" : "1 vidéo attend"} sur ce téléphone : connectez-vous pour l'envoyer.</p>`;
}

const TIPS = {
  fil: ["Le fil", "Les vidéos publiées par les témoins, visages floutés. Soutenez, commentez, partagez : plus il y a d'angles, plus c'est solide."],
  map: ["La carte", "Les vidéos et les signalements près de vous. Appuyez sur Signaler pour prévenir les autres pendant 1 h. Tenez-vous au courant le jour du 19 !"],
  outils: ["Vos droits", "Ce que vous pouvez faire et ne pas faire face à la police, les numéros utiles et une IA pour vos questions (pas un service d'urgence)."],
  account: ["Moi", "Vos vidéos, vos amis, vos zones et vos alertes. Vous décidez de ce qui est public : par défaut, rien ne l'est."]
};
function maybeTip(p) {
  const k = p.length === 1 && TIPS[p[0]] ? p[0] : (p[0] === "aide" && p.length === 1 ? "outils" : "");
  if (!k || P.get("tip_" + k, false) || !signedIn() || !P.get("onb2", false) || P.get("terms", "") !== TERMS_V) return;
  const h = location.hash;
  setTimeout(() => {
    if (location.hash !== h || !$("#sheet").hidden) return;
    P.set("tip_" + k, true);
    sheet(`<h3>${esc(TIPS[k][0])}</h3><p class="help" style="font-size:15px;margin:6px 0 16px">${esc(TIPS[k][1])}</p><button class="btn primary block" id="tipok">Compris</button>`,
      (pn, close) => { $("#tipok", pn).onclick = close; });
  }, 600);
}
async function route() {
  if (banInfo) return bootError(banInfo.code, banInfo.info);
  const h = location.hash.replace(/^#/, "") || "/";
  const [path, qs] = h.split("?");
  const q = new URLSearchParams(qs || "");
  const p = path.split("/").filter(Boolean);
  navNote(location.hash || "#/");
  document.body.classList.remove("offmode");
  setTimeout(pendingCard, 700);
  const tab = !p.length ? "home" : ["fil", "search", "sync"].includes(p[0]) ? "fil" : p[0] === "map" ? "map" : ["outils", "aide", "urgence", "assistant", "sessions", "infos", "reflexes"].includes(p[0]) ? "outils" : ["account", "login", "register", "inbox", "zones", "thread", "dossiers", "soutenus", "admin", "profil"].includes(p[0]) ? "account" : p[0] === "amis" ? "fil" : "";
  $$("#tabs a").forEach(a => a.classList.toggle("on", a.dataset.t === tab));
  curTabHash = {home: "#/", fil: "#/fil", map: "#/map", outils: "#/outils", account: "#/account"}[tab] || "#/";
  if (q.has("bandeau")) jobs.set("1", {id: "1", stage: "upload", off: 3.1e6, T: 8.4e6, speed: 620e3});   // screenshot preview
  renderJobBar();
  try {
    if (p[0] === "conditions") return termsView();
    if (P.get("terms", "") !== TERMS_V && !["urgence"].includes(p[0])) return termsGate(location.hash);
    if (netCode && NEEDS_NET.includes(p[0] || "")) await offlineView();
    else if (!signedIn() && !OPEN_ROUTES.includes(p[0])) {
      if (!p.length && !P.get("onb2", false)) return goTo("#/bienvenue", true);
      if (netCode) await offlineView(); else await gateView();
    }
    else if (!p.length) await home();
    else if (p[0] === "bienvenue") welcome(0);
    else if (p[0] === "amis") await amisView();
    else if (p[0] === "profil") profileSetup(q.get("then") && /^#\/[\w/?=%.-]{0,120}$/.test(q.get("then")) ? q.get("then") : "#/");
    else if (p[0] === "reflexes") reflexesView(q.get("then") && /^#\/[\w/-]{0,60}$/.test(q.get("then")) ? q.get("then") : "#/account", q.get("first") === "1");
    else if (p[0] === "guide") guideView(0, q.get("then") && /^#\/[\w/-]{0,60}$/.test(q.get("then")) ? q.get("then") : "#/");
    else if (p[0] === "dossiers") await dossiersView();
    else if (p[0] === "soutenus") await likedView();
    else if (p[0] === "fil") await feedView();
    else if (p[0] === "map") await mapView();
    else if (p[0] === "report") await reportView(p[1]);
    else if (p[0] === "new") wizard(q.has("apercu") ? Math.min(STEPS.length - 1, Math.max(0, +q.get("apercu") || 0)) : null);
    else if (p[0] === "live") liveView();
    else if (p[0] === "processing") processing(p[1], draft, q.has("apercu") ? (q.get("apercu") || "1") : null);
    else if (p[0] === "login") me ? (location.hash = afterLogin || "#/account") : loginView(p[1] === "expire" ? "La connexion a expiré. Réessayez." : "");
    else if (p[0] === "motdepasse" || p[0] === "register") location.hash = "#/login";
    else if (p[0] === "commentaires") await flaggedCommentsView();
    else if (p[0] === "apropos") aboutView();
    else if (p[0] === "account") { await accountView(); adminStats(); }
    else if (p[0] === "search") { if (q.has("q")) search.q = q.get("q"); if (q.has("ville")) { search.city = q.get("ville"); search.near = cityCoords(search.city); } searchView(); }
    else if (p[0] === "inbox") { if (q.has("tab")) inboxTab = q.get("tab"); await inboxView(); }
    else if (p[0] === "zones") await zonesView();
    else if (p[0] === "thread") await threadView(p[1]);
    else if (p[0] === "sync") await syncView(p[1]);
    else if (p[0] === "outils" || p[0] === "aide") outilsView();
    else if (p[0] === "infos") infosView();
    else if (p[0] === "urgence") urgenceView();
    else if (p[0] === "assistant") assistantView(p[1], q.get("q"), q.get("s"));
    else if (p[0] === "sessions") sessionsView();
    else if (p[0] === "admin") await adminView(q.get("t") || "");
    else location.hash = "#/";
    maybeTip(p);
  } catch (e) {
    setView(`<div class="empty">${ic("alert")}<h3>Oups</h3><p>${esc(e.message)}</p><button class="btn" onclick="route()">Réessayer</button></div>`);
  }
}
window.addEventListener("hashchange", route);
$("#citylist").innerHTML = CITIES.map(c => `<option value="${esc(c[0])}">`).join("");
// ---- startup check: say clearly when the server can't be reached, with a code
const BOOT_T0 = performance.now();
const BOOT_ERR = {
  E07: ["Compte suspendu", "La modération a suspendu ce compte."],
  E08: ["Appareil bloqué", "La modération a bloqué Témoin sur cet appareil."],
  E09: ["Maintenance programmée", "Témoin est en maintenance."],
  E418: ["Témoin est parti boire un thé", "Le serveur refuse de faire le café : c'est une théière. Rien de cassé, vous avez juste trouvé un easter egg."],
  E01: ["Pas de connexion internet", "Le téléphone n'a pas de réseau. Activez le wifi ou les données mobiles."],
  E02: ["Serveur injoignable", "Témoin n'arrive pas à joindre son serveur. Réessayez dans un instant."],
  E03: ["Le serveur ne répond pas", "Le serveur met trop de temps à répondre. Le réseau est peut-être lent."],
  E04: ["Serveur arrêté", "Le serveur de Témoin est éteint ou redémarre. Réessayez dans une minute."],
  E05: ["Accès impossible", "Témoin s'ouvre uniquement depuis Telegram. Rouvrez-le depuis le bot."],
  E06: ["Erreur du serveur", "Le serveur a rencontré un problème. Réessayez plus tard."],
};
const MAINT = {
  get() { try { return JSON.parse(localStorage.getItem("wb_maint") || "[]"); } catch { return []; } },
  set(list) { try { localStorage.setItem("wb_maint", JSON.stringify(list)); } catch {} try { if (NATIVE && NATIVE.setMaintenance) NATIVE.setMaintenance(JSON.stringify(list)); } catch {} },
  now() { const t = Date.now() / 1000; return MAINT.get().find(m => m.start <= t && t < m.end) || null; },
};
const fmtDur = s => s < 3600 ? Math.max(1, Math.round(s / 60)) + " min" : s < 172800 ? Math.round(s / 3600) + " h" : Math.round(s / 86400) + " jours";
const fmtWhen = ts => new Date(ts * 1000).toLocaleString("fr-FR", {weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"});
async function bootCheck() {
  if (MAINT.now()) {   // a maintenance was announced for now: ask the server (it may have been cancelled), else trust the copy
    try {
      const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 3000);
      const st = await (await fetch("api/status", {signal: ctl.signal, cache: "no-store"})).json(); clearTimeout(t);
      MAINT.set(st.maintenance || []);
      if (MAINT.now()) {   // moderators get through, so they can cancel or shorten it from the app
        const m = await (await fetch("api/me", {cache: "no-store"})).json();
        if (m.user && m.user.admin != null) return null;
      }
    } catch {}
    const mt = MAINT.now();
    if (mt) return ["E09", mt];   // shown even if the server can't be reached at all
  }
  if (navigator.onLine === false) return "E01";
  const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 9000);
  try {
    const r = await fetch("api/me", {signal: ctl.signal, cache: "no-store"});
    if (r.ok) return null;
    if (r.status === 403) { const j = await r.json().catch(() => ({})); if (j.ban) return [j.ban.kind === "device" ? "E08" : "E07", j.ban]; }
    return DOWN_STATUS(r.status) ? "E04" : r.status === 404 ? "E05" : "E06";
  } catch (e) { return e.name === "AbortError" ? "E03" : navigator.onLine === false ? "E01" : "E02"; }
  finally { clearTimeout(t); }
}
let banInfo = null;   // while banned, every navigation goes back to the ban screen
function bootError(code, info) {
  if ((code === "E07" || code === "E08") && info) banInfo = {code, info};
  const cur = document.querySelector(".booterr .becode");
  if (cur && cur.textContent === "Code " + code && !info && code !== "E418") { const b = $("#beretry"); if (b) { b.disabled = false; b.textContent = "Réessayer"; } return; }
  let [t, d] = BOOT_ERR[code];
  if ((code === "E07" || code === "E08") && info) {
    const who = code === "E08" ? "Cet appareil a été bloqué" : "Ce compte a été banni";
    d = info.until ? `${who} pendant ${fmtDur(info.created ? info.until - info.created : Math.max(60, info.until - Date.now() / 1000))}. Retour possible le ${esc(fmtWhen(info.until))}.` : `${who} définitivement.`;
    if (info.reason) d += `<br>Raison : ${esc(info.reason)}`;
  }
  if (code === "E09" && info) d = `${esc(info.message)}<br>Retour prévu : ${esc(fmtWhen(info.end))}.`;
  hideSplash();
  setTop("");
  setView(`<div class="booterr"><div class="beic">${ic(code === "E01" ? "wifioff" : "alert", "lg")}</div>
      <h2>${t}</h2><p>${d}</p><span class="becode">Code ${code}</span>
      <div class="bebot"><button class="btn primary block" id="beretry">${code === "E418" ? "Revenir dans Témoin" : "Réessayer"}</button>
        ${code === "E07" || code === "E08" ? `<button class="btn block" id="belogout">${ic("logout")}Se déconnecter</button>` : ""}
        ${NET_ERR[code] ? `<button class="btn block" id="becont">Continuer</button>${NATIVE ? `<p class="help" style="text-align:center">Sans connexion : filmer, numéros d'urgence et fiches de droits.</p>` : ""}` : NATIVE && canLive() && P.get("signed", false) && !["E07", "E08", "E418"].includes(code) ? `<a class="btn block" href="#/live" id="beoff">${ic("rec")}Filmer quand même</a><p class="help" style="text-align:center">La vidéo reste sur le téléphone et part dès que le serveur répond.</p>` : ""}</div></div>`, {focus: true});
  $("#beretry").onclick = async () => { const b = $("#beretry"); b.disabled = true; b.innerHTML = '<span class="spin"></span>'; await boot(); };
  const lo = $("#belogout"); if (lo) lo.onclick = async () => { lo.disabled = true; try { await fetch("api/logout", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); } catch {} P.set("signed", false); location.hash = "#/"; location.reload(); };
  const off = $("#beoff"); if (off) off.onclick = () => { bootFailed = false; };
  const cont = $("#becont"); if (cont) cont.onclick = async () => { netDown(code); await route(); netBar(); };
  document.body.classList.add("offmode");
}
let bootFailed = false;
function hideSplash() {
  const sp = document.getElementById("splash"); if (!sp || sp.dataset.out) return;
  sp.dataset.out = "1";
  setTimeout(() => { sp.classList.add("out"); setTimeout(() => sp.remove(), 350); }, Math.max(0, 1000 - (performance.now() - BOOT_T0)));
}
let bootRun = null;
function boot() { return bootRun || (bootRun = bootOnce().finally(() => { bootRun = null; })); }
async function bootOnce() {
  if (window.TG_LOGIN) await window.TG_LOGIN;   // inside Telegram: signed in before anything else
  let code = await bootCheck(), info = null;
  if (Array.isArray(code)) [code, info] = code;
  if (code && NET_ERR[code] && location.search.includes("continuer")) { bootFailed = true; netDown(code); await route(); hideSplash(); return; }
  if (code) { bootFailed = true; console.warn("boot " + code); return bootError(code, info); }
  bootFailed = false; banInfo = null;
  await refreshMe(); await route(); hideSplash(); liveResumeAll(); resumeJobs(); pollStatus();
}

// ---- announcements + scheduled maintenance (/api/status, every minute; a copy is kept for offline starts)
async function pollStatus() {
  let st; try { st = await (await fetch("api/status", {cache: "no-store"})).json(); } catch { return; }
  MAINT.set(st.maintenance || []);
  const cur = MAINT.now();
  if (cur && me && me.admin != null) {
    const bar0 = $("#annbar");
    if (bar0) { bar0.innerHTML = `${ic("alert", "sm")}<div><b>Maintenance en cours jusqu'à ${esc(new Date(cur.end * 1000).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"}))}</b><span>Les autres voient l'écran de maintenance. Vous passez car vous êtes modérateur·rice.</span></div><a href="#/admin" onclick="adminTab='maint'" aria-label="Gérer">${ic("chev", "sm")}</a>`; bar0.hidden = false; }
    return;
  }
  const soon = (st.maintenance || []).find(m => m.start - Date.now() / 1000 < 86400);
  let seen = +P.get("ann_seen", -1);
  const list = (st.announcements || []).slice().reverse();
  if (seen < 0) seen = Math.max(0, ...list.filter(a => Date.now() / 1000 - a.created > 48 * 3600).map(a => a.id));   // first run: only the last 48 h
  const fresh = list.filter(a => a.id > seen);
  const urgent = fresh.filter(a => a.urgent), normal = fresh.filter(a => !a.urgent);
  if (fresh.length) P.set("ann_seen", Math.max(...fresh.map(a => a.id)));
  urgent.forEach(a => { try { if (NATIVE && NATIVE.urgent) NATIVE.urgent(a.title, a.body || "", a.id); } catch {} });
  if (urgent.length) annSheet(urgent[urgent.length - 1]);
  const bar = $("#annbar");
  const show = normal.length ? normal[normal.length - 1] : null;
  if (bar && (show || soon)) {
    bar.innerHTML = show ? `${ic("bell", "sm")}<div><b>${esc(show.title)}</b>${show.body ? `<span>${esc(show.body)}</span>` : ""}</div><button aria-label="Fermer">${ic("close", "sm")}</button>`
      : `${ic("alert", "sm")}<div><b>Maintenance prévue</b><span>${esc(fmtWhen(soon.start))} → ${esc(fmtWhen(soon.end))}</span></div><button aria-label="Fermer">${ic("close", "sm")}</button>`;
    bar.hidden = false; $("button", bar).onclick = e => { e.stopPropagation(); bar.hidden = true; if (soon && !show) P.set("maint_ack", soon.id); };
    bar.onclick = () => { if (show) annSheet(show); };
    if (!show && P.get("maint_ack", 0) === soon.id) bar.hidden = true;
  }
}
setInterval(() => { if (!bootFailed) pollStatus(); }, 60000);

function annSheet(a) {
  sheet(`<div class="annurg" ${a.urgent ? "" : "style='color:var(--fg2)'"}>${ic(a.urgent ? "alert" : "bell")}<span>${a.urgent ? "Annonce urgente" : "Annonce"}</span></div><h3>${esc(a.title)}</h3>
    ${a.body ? `<p class="help" style="font-size:15px;color:var(--fg2);white-space:pre-wrap">${esc(a.body)}</p>` : ""}
    ${a.lat != null ? `<div class="minimap" id="annmap" style="height:180px;margin-top:10px"></div>${a.place ? `<p class="help" style="margin-top:6px">${ic("pin", "sm")} ${esc(a.place)}</p>` : ""}` : ""}
    <p class="help" style="margin-top:8px">${esc(fmtWhen(a.created))}</p>
    <button class="btn primary block" id="annok" style="margin-top:12px">Compris</button>`, (pn, close) => {
      $("#annok", pn).onclick = close;
      if (a.lat != null) setTimeout(() => { const m = miniMap($("#annmap", pn), [a.lat, a.lon], {zoom: 14}); if (m) L.circleMarker([a.lat, a.lon], {radius: 9, color: "#fff", weight: 3, fillColor: "#e5484d", fillOpacity: 1}).addTo(m); }, 60);
    });
}

// easter egg: the logo, three times
let logoTaps = [];
document.addEventListener("click", e => {
  if (!e.target.closest || !e.target.closest("#top .brand")) return;
  const t = Date.now(); logoTaps = logoTaps.filter(x => t - x < 1500); logoTaps.push(t);
  if (logoTaps.length >= 3) { logoTaps = []; bootFailed = false; bootError("E418"); }
});
window.addEventListener("online", () => { if (bootFailed && !netCode && !location.hash.startsWith("#/live")) boot(); });
boot();

/* glisser de gauche à droite : changer d onglet (Fil · Carte · Filmer · Droits · Moi) */
(() => {
  const ORDER = ["#/fil", "#/map", "#/", "#/outils", "#/account"];
  let t0 = null;
  const blocked = el => {
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      if (n.classList && (n.classList.contains("leaflet-container") || n.classList.contains("live") || n.classList.contains("minimap"))) return true;
      if (["INPUT", "TEXTAREA", "SELECT", "VIDEO"].includes(n.tagName)) return true;
      if (n.scrollWidth > n.clientWidth + 4 && ["auto", "scroll"].includes(getComputedStyle(n).overflowX)) return true;
    }
    return false;
  };
  const cur = () => { const h = (location.hash || "#/").split("?")[0]; return h === "" ? "#/" : (h === "#/aide" ? "#/outils" : h); };
  document.addEventListener("touchstart", e => {
    const s = document.getElementById("sheet");
    if (e.touches.length !== 1 || (s && !s.hidden) || !ORDER.includes(cur()) || !e.target.closest("#view") || blocked(e.target)) { t0 = null; return; }
    t0 = {x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now()};
  }, {passive: true});
  document.addEventListener("touchend", e => {
    if (!t0) return;
    const c = e.changedTouches[0], dx = c.clientX - t0.x, dy = c.clientY - t0.y, dt = Date.now() - t0.t; t0 = null;
    if (Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy) * 1.8 || dt > 800) return;
    const i = ORDER.indexOf(cur()), j = i + (dx < 0 ? 1 : -1);
    if (j < 0 || j >= ORDER.length) return;
    goTo(ORDER[j], true);
  }, {passive: true});
})();
