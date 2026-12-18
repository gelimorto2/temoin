// Témoin inside Telegram (Mini App): tell Telegram the app is ready, then sign in with the signed launch data before the app starts.
// Outside Telegram this file does nothing.
(function () {
  var W = window.Telegram && window.Telegram.WebApp;
  if (!W || !W.initData) return;
  try { sessionStorage.removeItem("tgTry"); } catch (e) {}
  try { W.ready(); W.expand(); if (W.disableVerticalSwipes) W.disableVerticalSwipes(); } catch (e) {}
  try {
    var light = localStorage.getItem("wb_theme") === "light", bg = light ? "#f7f7f8" : "#0a0a0a";
    if (W.setHeaderColor) W.setHeaderColor(bg); if (W.setBackgroundColor) W.setBackgroundColor(bg); if (W.setBottomBarColor) W.setBottomBarColor(bg);
  } catch (e) {}
  setTimeout(function () {
    try {
      var inset = getComputedStyle(document.documentElement).getPropertyValue("--tg-content-safe-area-inset-top").trim();
      if (W.isFullscreen && !inset && W.exitFullscreen) W.exitFullscreen();
    } catch (e) {}
  }, 800);
  // Telegram passes its launch data in the address fragment; the app's router uses the fragment too
  var GO = { filmer: "#/", ajouter: "#/new", signaler: "#/", sos: "#/urgence", alertes: "#/zones", droits: "#/outils", carte: "#/map" };
  var goKey = ""; try { goKey = new URLSearchParams(location.search).get("go") || ""; } catch (e) {}
  if (/^#tgWebApp/.test(location.hash)) { try { history.replaceState(null, "", location.pathname + "#" + (GO[goKey] || "#/").replace(/^#/, "")); } catch (e) {} }
  if (goKey === "signaler") window.__go = "signaler";
  var json = { "Content-Type": "application/json" };
  window.TG_LOGIN = fetch("api/me", { cache: "no-store", credentials: "same-origin" })
    .then(function (r) { return r.json(); })
    .then(function (m) {
      if (m && m.user) return;
      return fetch("auth/telegram", { method: "POST", headers: json, credentials: "same-origin", body: JSON.stringify({ initData: W.initData }) });
    })
    .catch(function () {});
})();
