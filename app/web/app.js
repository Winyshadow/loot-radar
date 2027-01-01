const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
let S = null, ALL = null, allErr = "";
let filter = "played", dfilter = "all", rfilter = "all";
let gamesSig = "", runSig = "", doneSig = "", allSig = "", formsFilled = false;
const MODE_LABEL = { off: "Off", alerts: "Alerts", miner: "Auto-mine", muted: "Muted" };
const STORE = { steam: "Steam", epic: "Epic", ea: "EA app", battlenet: "Battle.net", ubisoft: "Ubisoft", xbox: "Xbox", rockstar: "Rockstar", riot: "Riot", gog: "GOG", amazon: "Amazon", twitch: "Twitch" };

function store(k, v) { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch { return null; } }
let OPEN = new Set(store("lr-open") || []);

function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
// Hidden: a background browser tab, or Loot Radar's own window closed to the tray (window.py
// sets __lrHidden, since a hidden window doesn't always count as hidden for the browser engine).
function pageHidden() { return document.hidden || window.__lrHidden === true; }
window.lrVisible = () => { document.documentElement.classList.toggle("asleep", pageHidden()); if (!pageHidden()) { refresh(); loadNow(); alLook(); } };
function toast(msg, kind = "") { const t = $("#toast"); t.textContent = msg; t.className = "toast " + kind; t.style.display = "block"; clearTimeout(t._h); t._h = setTimeout(() => t.style.display = "none", 4200); }
async function api(path, body) {
  const r = await fetch(path, { method: body === undefined ? "GET" : "POST", headers: {"Content-Type": "application/json"}, body: body === undefined ? undefined : JSON.stringify(body) });
  let j = {}; try { j = await r.json(); } catch {}
  if (!r.ok || j.ok === false) throw new Error(j.error || ("Error " + r.status));
  return j;
}
const nowS = () => S ? S.now + Math.floor((Date.now() - S._at) / 1000) : Date.now() / 1000;
function ago(ts) { if (!ts) return "never"; const s = Math.max(0, nowS() - ts); if (s < 60) return "just now"; if (s < 3600) return Math.floor(s/60) + " min ago"; if (s < 86400) return Math.floor(s/3600) + " h ago"; return Math.floor(s/86400) + " d ago"; }
function when(iso) { if (!iso) return "?"; return new Date(iso).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); }
function until(iso) {
  if (!iso) return "?"; const s = (new Date(iso).getTime() / 1000) - nowS();
  if (s <= 0) return "ended"; if (s < 3600) return Math.ceil(s / 60) + "m"; if (s < 86400) return Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m";
  return Math.floor(s / 86400) + "d " + Math.floor((s % 86400) / 3600) + "h";
}
function hm(min) { min = Math.round(min || 0); return min >= 60 ? `${Math.floor(min/60)}h${min % 60 ? " " + (min % 60) + "m" : ""}` : `${min}m`; }
function hours(min) { const h = (min || 0) / 60; return h >= 10 ? Math.round(h) + " h" : h.toFixed(1) + " h"; }
function boxArt(u, w = 84, h = 112) { return String(u || "").replace("{width}", w).replace("{height}", h); }
function img(src, cls, alt = "") { return src ? `<img class="${cls}" loading="lazy" src="${esc(src)}" alt="${esc(alt)}" onerror="this.style.visibility='hidden'">` : `<span class="${cls}"></span>`; }
function dot(id, cls, text, title = "") { const c = $(id); c.className = "dot " + cls; c.innerHTML = `<i></i>${esc(text)}`; c.title = title; }

/* ---------------- Loot Radar's own window: the menu bar moves above the scrolling part (see .in-app in the CSS) */
const IN_APP = document.documentElement.classList.contains("in-app");
if (IN_APP) {
  const sh = $(".shell");
  document.body.insertBefore($("nav.top"), sh);
  sh.tabIndex = -1;  // so the arrow keys, Page Down and the space bar scroll the page straight away
  sh.focus({ preventScroll: true });
}
const scroller = () => IN_APP ? $(".shell") : window;
const toTop = () => scroller().scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });

/* ---------------- routing: #/<page>/<heading>. Every page has a top (.page, "p-<page>"); what's under a heading is a .pane */
const PAGES = { home: [], discover: ["trailers", "radar", "games"], loot: ["free", "extras", "deals"], drops: ["overview", "browse", "games"], settings: [] };
const PANE = { "loot/free": "p-free", "loot/extras": "p-extras", "loot/deals": "p-deals", "drops/overview": "p-overview", "drops/browse": "p-browse", "drops/games": "p-library",
  "discover/trailers": "p-disc", "discover/radar": "p-disc", "discover/games": "p-disc" };
// Addresses from before 3.0, in pop-ups and bookmarks. The ones from an alert show their list without your filters, so nothing is hidden.
const MOVED = { overview: "home", browse: "drops/browse", library: "drops/games", deals: "loot/deals", activity: "settings/logs", alerts: "loot/free",
  "alerts/free": "loot/free", "alerts/extras": "loot/extras", "alerts/deal": "loot/deals", "alerts/news": "discover/trailers", "alerts/radar": "discover/radar", "alerts/posts": "discover/games" };
let AT = "", LAST = {}, tabPress = false;  // AT: where you are, "loot/free". LAST: the heading you had open on each page
function route() {
  let hash = location.hash.replace(/^#\/?/, ""), fromAlert = false;
  if (MOVED[hash]) { fromAlert = hash.startsWith("alerts/"); if (hash === "alerts/deal") setDealFilter("alert"); hash = MOVED[hash]; history.replaceState(null, "", "#/" + hash); }
  let [p, part] = hash.split("/");
  if (!Object.hasOwn(PAGES, p)) p = "home";
  const heads = PAGES[p];
  if (heads.length) LAST[p] = part = heads.includes(part) ? part : LAST[p] || heads[0];
  const was = AT, stay = tabPress && was.split("/")[0] === p; tabPress = false;
  AT = heads.length ? p + "/" + part : p;
  $$(".page").forEach(el => el.classList.toggle("on", el.id === "p-" + p));
  $$(".menu a").forEach(a => { const on = a.dataset.p === p; a.classList.toggle("on", on); if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  $$(".tabs a").forEach(a => { const on = a.dataset.tab === AT; a.classList.toggle("on", on); if (on) { a.setAttribute("aria-current", "true"); a.parentNode.style.setProperty("--at", heads.indexOf(part)); } else a.removeAttribute("aria-current"); });
  if (p === "discover") Object.assign(AL, { kind: "news", sub: part === "games" ? "posts" : part });
  else if (p === "loot") AL.kind = { extras: "extra", deals: "deal" }[part] || "free";
  if (fromAlert) Object.assign(AL, { plat: "", game: "", good: false });
  showPanes();
  if (AT === "drops/browse" && !ALL) loadAllDrops();
  if (p === "settings") { loadPhone(); loadDeals(); }
  if (AT === "loot/deals") loadDeals();
  if (homeOn()) loadHome();
  if (AT !== was) AL_NEW.clear();
  if (feedOn() || discOn()) { if (ALERTS && S) renderAlerts(); loadAlerts(); }
  alLook();
  if (!stay) scroller().scrollTo({ top: 0 });
  fitLists();
  if (p === "settings" && part) openSect("sec-" + part);
}
// Free games, your deal alerts and Discover all come from the same answer (/api/alerts)
const feedOn = () => AT.startsWith("loot");
const discOn = () => AT.startsWith("discover");
const homeOn = () => AT === "home";
function showPanes() {
  $$(".pane").forEach(el => el.classList.toggle("on", el.id === PANE[AT]));
  if (AT === "home") $("#p-home .hero").before($("#notices")); else if (AT === "drops/overview") $("#p-overview").prepend($("#notices"));  // what needs you: on Home and on Drops
}
document.addEventListener("click", e => {
  const a = e.target.closest(".menu a, .brand a[data-p], .tabs a"); if (!a || e.ctrlKey || e.shiftKey || e.metaKey) return;
  if (a.dataset.tab) { tabPress = true; if (a.dataset.tab === AT) { e.preventDefault(); tabPress = false; } }
  else if (a.dataset.p === AT.split("/")[0]) {  // the page you're on: back to its top
    e.preventDefault(); toTop();
  }
});
// The "Top" button: there once you're well down a long page
$("#to-top").onclick = e => { toTop(); if (!e.detail) $(".menu a.on")?.focus({ preventScroll: true }); };  // by keyboard: carry on from the menu
const topShow = () => { $("#to-top").hidden = (scroller().scrollTop ?? scrollY) < innerHeight * 1.2; };
[window, $(".shell")].forEach(s => s.addEventListener("scroll", topShow, { passive: true }));
window.addEventListener("resize", topShow);
function openSect(id) {
  const el = $("#" + id); if (!el || !el.matches("details")) return;
  el.dataset.init = "1"; el.open = true;
  requestAnimationFrame(() => el.scrollIntoView({ block: "start" }));
}
window.addEventListener("hashchange", route);

/* ---------------- long lists (Drops: Browse and My games, the log) reach down to the bottom of the window,
   so a big screen shows more rows instead of a fixed-height box with empty space under it */
function fitLists() {
  const lists = $$(".pane.on .scroll, .page.on .log");
  if (matchMedia("(max-width: 760px)").matches) { lists.forEach(el => el.style.maxHeight = ""); return; }  // phones: as before
  const viewH = IN_APP ? $(".shell").clientHeight : innerHeight - $("nav.top").offsetHeight;  // the part under the menu
  lists.forEach(el => {
    const p = el.closest(".panel, .fit") || el, r = el.getBoundingClientRect(), panel = p.getBoundingClientRect();
    const h = Math.max(360, Math.floor(viewH - (r.top - panel.top) - (panel.bottom - r.bottom) - 40)) + "px";  // the whole panel fits once you scroll to it
    if (el.style.maxHeight !== h) el.style.maxHeight = h;
  });
}
let fitTimer = 0;
const fitSoon = () => { cancelAnimationFrame(fitTimer); fitTimer = requestAnimationFrame(fitLists); };
window.addEventListener("resize", fitSoon);
if ("ResizeObserver" in window) {  // banners or text above a list change its starting point
  const ro = new ResizeObserver(fitSoon);
  $$(".pane .sh, .pane .legend, .pane .bar2, .pane > .banner, .pane > .panel").forEach(el => ro.observe(el));
}

/* ---------------- phones: the same menu, at the bottom */
document.body.appendChild($("#dock"));
$("#dock").innerHTML = $("#tabs").innerHTML;
/* ---------------- game deals (wishlist discounts) */
let DEALS = null, dealFilter = "all", dealsPoll = null;
function setDealFilter(f) { dealFilter = f; $$("[data-dealf]").forEach(p => p.classList.toggle("on", p.dataset.dealf === f)); }
async function loadDeals() {
  if (!S) { setTimeout(loadDeals, 600); return; }  // settings not loaded yet (Deals opened first)
  try { DEALS = await api("/api/deals"); } catch (e) { DEALS = { error: e.message, rows: [] }; }
  // The last check hit a problem: opening Deals (on the PC or the phone) tries again, at most once a minute
  if ((DEALS.errors || []).length && !DEALS.checking && S.settings.deals_enabled && nowS() - (DEALS.updated || 0) > 60) {
    try { await api("/api/deals/check", {}); DEALS.checking = true; } catch {}
  }
  renderDeals(); renderSections(); if (homeOn()) renderHome();
  clearTimeout(dealsPoll);
  if (DEALS.checking) dealsPoll = setTimeout(loadDeals, 3000);  // a check is running: refresh when it's done
}
const RAND = { ZAR: "en" };  // rand always reads "R 38.70", like Steam writes it; some Windows regions turn it into "38.70 R"
function money(v, cur) {
  if (v === null || v === undefined) return "—";
  try { return new Intl.NumberFormat(RAND[cur], { style: "currency", currency: cur || "USD", ...(RAND[cur] ? { currencyDisplay: "narrowSymbol" } : {}) }).format(v); }
  catch { return (cur ? cur + " " : "") + Number(v).toFixed(2); }
}
function symMoney(v, cur, dp) {  // "R 165" / "$1" (short symbol, fixed decimals)
  try { return new Intl.NumberFormat(RAND[cur], { style: "currency", currency: cur, currencyDisplay: "narrowSymbol", minimumFractionDigits: dp, maximumFractionDigits: dp }).format(v); }
  catch { return `${cur} ${Number(v).toFixed(dp)}`; }
}
function approx(v, fx) {  // GG.deals price → estimate in your currency ("≈ R 165")
  if (v === null || v === undefined || !fx) return "";
  const x = v * fx.rate;
  return "≈ " + symMoney(x, fx.to, x >= 100 ? 0 : 2);
}
/* Good price? Today's price next to the lowest one GG.deals has ever seen, each inside GG.deals' own numbers:
   official shops with official shops, keys with keys. Never a price in your currency with a converted one. */
function goodOf(s, g, keyshops) {
  const say = (now, low) => !(now > 0) || !(low > 0) ? null : now <= low ? { best: true, say: "Lowest ever" } : { best: false, ...(now <= low * 1.1 ? { say: "Close to its lowest", at: `${Math.max(1, Math.round((now / low - 1) * 100))}% above it` } : { say: "Has been cheaper", at: `by ${Math.round((1 - low / now) * 100)}%` }) };
  const shop = say(g.retail, g.low_retail), key = keyshops && (s.price != null || g.retail) ? say(g.keyshop, g.low_keyshop) : null;
  if (shop && shop.best && !s.discount) {  // never been discounted, or it's another shop's sale: say which
    if (s.price != null && s.currency === g.currency && g.retail < s.price * .98) shop.at = `${money(g.retail, g.currency)}, not on Steam`;
    else { shop.best = false; shop.say = "Never been cheaper"; }
  }
  return { shop, key };
}
function goodCell(s, g, o) {
  const { shop, key } = goodOf(s, g, o.keyshops), line = (who, x) => x ? `<div><small>${who}</small> <b${x.best ? ` class="gold"` : ""}>${x.say}</b>${x.at ? ` <small class="at">${x.at}</small>` : ""}</div>` : "";
  return line("Official shops", shop) + line("Key shops", key) || `<small>Nothing to compare yet</small>`;
}
const ownMoney = p => symMoney(p.price, p.currency, p.price % 1 ? 2 : 0);
const dealNew = () => (((ALERTS || {}).items) || []).filter(i => i.kind === "deal");  // your deal alerts: a marked game that's on sale
function renderDeals() {
  if (!S) return;
  const d = DEALS || { rows: [] }, st = S.settings, rows = d.rows || [];
  const keyshops = st.deals_keyshops !== false;
  const fx = d.fx || null;
  $("#deals-fx").innerHTML = fx ? ` The ≈ amounts are estimates in ${esc(fx.to)} at the latest exchange rate: ${symMoney(1, fx.from, 0)} = ${symMoney(fx.rate, fx.to, 2)} (rates by <a href="${esc(fx.source_url)}" target="_blank">${esc(fx.source)}</a>${fx.date ? ", " + esc(fx.date) : ""}). What you pay depends on the shop and your bank.` : "";
  $("#deals-sub").innerHTML = d.updated ? `<b>${rows.length}</b> game${rows.length === 1 ? "" : "s"}, <b>${rows.filter(r => r.on_sale).length}</b> on sale. Checked ${esc(ago(d.updated))}.` : "Today's prices on Steam and key shops. Not checked yet.";
  $("#btn-deals-check").disabled = !!d.checking; $("#btn-deals-check").textContent = d.checking ? "Checking…" : "Check now";
  $("#btn-dl-seen").style.display = dealNew().some(i => !i.seen) ? "" : "none";
  const notes = [];
  if (!st.deals_enabled) notes.push(`<b>Deals are off.</b> <span class="muted">Switch them on in <a href="#/settings/deals">Settings → Game deals</a>${S.remote ? " on your PC" : ""}.</span>`);
  else {
    if (!d.has_gg && d.updated) notes.push(`<b>Only Steam prices for now.</b> <span class="muted">Add a free GG.deals key in <a href="#/settings/deals">Settings → Game deals</a> to compare key shop prices too.</span>`);
    if (d.updated && !st.steam_id) notes.push(`<b>Steam isn't connected,</b> <span class="muted">so your wishlist can't be read. Connect Steam in Settings, or find games with the search box below.</span>`);
    else if (d.wishlist_failed) notes.push(`<b>Couldn't reach Steam for your wishlist</b> <span class="muted">(a connection hiccup, not your settings).${d.wishlist_stale ? " These are the games from the last check that worked." : ""} Loot Radar tries again by itself${d.checking ? " right now…" : " every 30 minutes, and whenever you open this page."}</span>`);
    else if (d.updated && !d.wishlist_count) notes.push(`<b>Your Steam wishlist came back empty.</b> <span class="muted">If it has games on it, make it visible: Steam → your profile → Edit Profile → Privacy Settings → set <b>Game details</b> to Public. Or find games with the search box below.</span>`);
    (d.errors || []).filter(e => !(d.wishlist_failed && /wishlist/i.test(e)))  // that one has its own note above
      .forEach(e => notes.push(`<b>⚠️</b> <span class="muted">${esc(e)}</span>`));
  }
  discPut("deals-sales", salesLine());
  $("#deals-good").innerHTML = d.has_gg ? ` <b>Good price?</b> puts today's price next to the lowest GG.deals has ever seen: at official shops, so Steam and others like it, and at key shops.` : "";
  $("#deals-banner").style.display = notes.length ? "" : "none"; discPut("deals-banner", notes.map(n => `<div>${n}</div>`).join(""));
  keyHelp();
  let list = rows;
  if (dealFilter === "sale") list = rows.filter(r => r.on_sale);
  if (dealFilter === "low") list = rows.filter(r => { const { shop, key } = goodOf(r.steam || {}, r.gg || {}, keyshops); return (shop && shop.best) || (key && key.best); });
  if (dealFilter === "alert") list = rows.filter(r => r.alert);
  const order = store("lr-deal-sort") || "off"; $("#deal-sort").value = order;  // the list comes sorted by discount
  if (order === "new") list = [...list].sort((a, b) => (b.since || 0) - (a.since || 0));
  if (order === "name") list = [...list].sort((a, b) => a.name.localeCompare(b.name));
  const o = { keyshops, hasGg: d.has_gg, fx }, table = l => `<div class="rows cut">${dealHead(o)}${l.map(r => dealRow(r, o)).join("")}</div>`;
  let html;
  if (!DEALS) html = discBox("Loading your deals…");
  else if (!list.length) html = discBox(!st.deals_enabled ? "Switch deals on to start." : !d.updated ? (d.checking ? "Checking your wishlist…" : "Press <b>Check now</b>.") : rows.length ? (dealFilter === "alert" ? `You haven't set a price yet. Pick <b>All</b> and press <b>Set my price</b> next to a game.` : "Nothing in this filter right now.") : "No games to watch yet.");
  else if (dealFilter === "alert") {  // the games you marked: first the ones you can buy cheaper today
    const told = new Set(dealNew().map(i => i.appid)), now = list.filter(r => r.my_price ? told.has(r.appid) : r.on_sale || told.has(r.appid)), wait = list.filter(r => !now.includes(r));
    html = (((st.alert_channels || {}).deals || {}).app ? "" : `<p class="note top">Deal alerts are switched off for Loot Radar itself in <a href="#/settings/alerts">Settings → Alerts</a>, so nothing here gets a “New” tag.</p>`)
      + (now.length ? `<h3 class="day">${now.some(r => r.my_price) ? now.every(r => r.my_price) ? "At your price now" : "On sale, or at your price" : "On sale now"}</h3>${table(now)}` : discBox("None of your marked games are on sale, or at your price, right now."))
      + (wait.length ? `<h3 class="day">${wait.some(r => r.my_price) ? "Still waiting" : "Waiting for a sale"}</h3>${table(wait)}` : "");
  } else html = table(list);
  discPut("deals", html);
  $$("#deals [data-al]").forEach(el => alWatch && alWatch.observe(el));
}
$("#deal-help").addEventListener("toggle", e => { if (!e.target.open && e.target.style.display !== "none") store("lr-keyhelp-read", 1); });
function keyHelp() {  // "Check three things first": there whenever key shop prices are, in your list or in a search
  const h = $("#deal-help"), st = S ? S.settings : {}, on = st.deals_keyshops !== false && ((st.deals_enabled && (DEALS || {}).has_gg) || (DEAL_SEARCH || {}).has_gg);
  if (on && h.style.display === "none") h.open = !store("lr-keyhelp-read");  // open until you've closed it once
  h.style.display = on ? "" : "none";
}
const dealHead = o => `<div class="it dl${o.hasGg ? " gp" : ""} hd" aria-hidden="true"><span></span><span>Game</span><span>Steam</span><span>${o.keyshops ? "Cheapest key shop" : ""}</span>${o.hasGg ? `<span>Good price?</span>` : ""}<span></span></div>`;
// One game row, on the deals list and in search results (o.search: the line under the name and a Watch button).
let ED_OPEN = new Set(store("lr-ed-open") || []);  // games whose editions are shown ("l:123" list, "s:123" search)
const dealLink = (url, say, name) => url ? `<a class="to" href="${esc(url)}" target="_blank" rel="noopener" aria-label="${say}: ${esc(name)}">${say}</a>` : "";
function steamCellOf(s, r, o, url, name) {
  return (s.price == null ? `<small>${r.free ? "Free to play" : r.soon ? "Not out yet" : o.search ? "No Steam price" : "No Steam price yet"}</small>`
    : `<div class="pr"><b${s.discount ? ` class="cheap"` : ""}>${esc(s.text || money(s.price, s.currency))}</b>${s.discount && s.initial_text ? `<s>${esc(s.initial_text)}</s>` : ""}</div>${s.discount ? `<small class="gold">${s.discount}% off</small>` : ""}`) + dealLink(url, "Steam page", name);
}
function keyCellOf(g, o, url, name) {
  if (!o.keyshops) return "";
  if (!o.hasGg) return `<small>Needs a GG.deals key</small>`;
  const all = dealLink(url, "All key shops", name), fx = o.fx, gfx = fx && g.currency && fx.from === String(g.currency).toUpperCase() ? fx : null;
  const both = v => gfx ? `${approx(v, gfx)} (${money(v, g.currency)})` : money(v, g.currency);
  const atLow = g.keyshop != null && g.low_keyshop != null && g.keyshop <= g.low_keyshop;
  const hid = g.key_hidden;
  if (g.keyshop == null) return (hid ? `<small title="${esc(`The cheapest key-shop listing (${money(hid.price, g.currency)}) looks fake: ${hid.why}. Loot Radar ignores it.`)}">Hidden: looks fake</small>` : `<small>No key shop price</small>`) + all;
  return `<div class="pr"><b>${gfx ? approx(g.keyshop, gfx) : money(g.keyshop, g.currency)}</b>${gfx ? `<span>${money(g.keyshop, g.currency)}</span>` : ""}</div>${
    atLow || g.low_keyshop == null ? "" : `<small>Lowest ever: ${both(g.low_keyshop)}</small>`}${all}`;
}
// With its editions (Standard, Deluxe, …) folded underneath when it has more than one.
function dealRow(r, o) {
  const s = r.steam || {}, g = r.gg || {}, eds = r.editions || [];
  const edKey = (o.search ? "s:" : "l:") + r.appid, edOpen = ED_OPEN.has(edKey);
  const edDisc = Math.max(0, ...eds.map(e => e.discount || 0));
  const edLine = eds.length ? `<button class="ed-toggle" data-ed-toggle="${edKey}" aria-expanded="${edOpen}">${eds.length} editions${edDisc && !s.discount ? ", one on sale" : ""} ${edOpen ? "▴" : "▾"}</button>` : "";
  const addon = r.kind === "addon" ? `<small>Add-on${r.for && r.for.name ? ` for <b>${esc(r.for.name)}</b>` : ""}</small>` : "";
  const status = o.search
    ? (r.watching === "wishlist" ? "On your wishlist" : r.watching === "added" ? `<span class="gold">✓ Watching</span>` : "Not watched yet")
    : r.manual ? `Added by you, <button class="lk" data-deal-remove="${r.appid}" aria-label="Remove ${esc(r.name)}">remove</button>` : "On your wishlist";
  const item = o.search ? null : dealNew().find(i => i.appid === r.appid);
  const act = o.search ? (r.watching ? "" : `<button data-deal-watch="${r.appid}" aria-label="Watch ${esc(r.name)}">+ Watch</button>`)
    : `<button${r.my_price ? ` class="on"` : ""} data-deal-price="${r.appid}" aria-haspopup="dialog" aria-label="${esc(`${r.my_price ? `Alert under ${ownMoney(r.my_price)} is on for` : "Set my price for"} ${r.name}`)}">${r.my_price ? `Under ${esc(ownMoney(r.my_price))}` : "Set my price"}</button>${r.alert && dealFilter === "alert" ? `<button data-deal-alert="${r.appid}" aria-label="Stop alerts for ${esc(r.name)}">Stop</button>` : ""}`;
  const gp = o.hasGg ? " gp" : "";
  const main = `<div class="it dl${gp}"${item ? ` data-al="${esc(item.id)}"` : ""}>
    ${r.image ? `<img class="wide" loading="lazy" src="${esc(r.image)}" alt=""${r.image_small ? ` data-small="${esc(r.image_small)}"` : ""} onerror="if(this.dataset.small){this.src=this.dataset.small;this.dataset.small=''}else this.style.visibility='hidden'">` : `<span class="wide"></span>`}
    <div class="nm"><b>${esc(r.name)}</b>${item && AL_NEW.has(item.id) ? ` <span class="tag live">New</span>` : ""}${addon}<small>${status}</small>${!o.search && r.alert && !r.my_price ? `<small>Sale alert on</small>` : ""}${!o.search && r.since ? `<small>Deal started ${esc(ago(r.since))}</small>` : ""}${edLine}</div>
    <div class="p"><em>Steam</em>${steamCellOf(s, r, o, r.store_url, r.name)}</div>
    <div class="p">${o.keyshops ? `<em>Key shop</em>` : ""}${keyCellOf(g, o, r.gg_url, r.name)}</div>
    ${gp ? `<div class="p gd"><em>Good price?</em>${goodCell(s, g, o)}</div>` : ""}
    <div class="acts">${act}</div>
  </div>`;
  if (!eds.length || !edOpen) return main;
  return main + `<div class="eds">${eds.map(e => {
    const es = { price: e.price, discount: e.discount, text: e.text, initial_text: e.initial_text, currency: e.currency }, eg = e.gg || {};
    return `<div class="it dl${gp} ed"><span></span>
      <div class="nm"><b>${esc(e.name)}</b>${e.price === eds[0].price ? `<small>Cheapest</small>` : ""}</div>
      <div class="p"><em>Steam</em>${steamCellOf(es, r, o, e.store_url || r.store_url, e.name)}</div>
      <div class="p">${o.keyshops ? `<em>Key shop</em>` : ""}${o.hasGg && !eg.url && eg.keyshop == null ? (o.keyshops ? `<small>No key shop price</small>` : "") : keyCellOf(eg, o, eg.url, e.name)}</div>
      ${gp ? `<div class="p gd"><em>Good price?</em>${goodCell(es, eg, o)}</div>` : ""}
    </div>`;
  }).join("")}</div>`;
}
/* Deals search: any game on Steam, with its Steam and key-shop prices. Watch adds it to the list. */
let DEAL_SEARCH = null, dealSearchN = 0;
async function searchDeals(link, name) {  // link: one game (or its name), from Compare prices on Discover
  const q = link || $("#deal-q").value.trim().replace(/\s+/g, " ");
  if (q.length < 2) { toast("Type at least 2 letters of a game's name.", "bad"); $("#deal-q").focus(); return; }
  const n = ++dealSearchN;  // only the newest search gets shown
  if (!link) shopFrom = null;
  DEAL_SEARCH = { query: q, name, loading: true, rows: [] }; renderDealSearch();
  let res;
  try { res = await api("/api/deals/search?q=" + encodeURIComponent(q)); }
  catch (e) { res = { query: q, error: e.message, rows: [] }; }
  if (n !== dealSearchN) return;
  DEAL_SEARCH = { ...res, name }; renderDealSearch();
  if (link) $("#deal-results").scrollIntoView({ block: "center" });  // on a phone it's below the notes
}
function renderDealSearch() {
  const box = $("#deal-results"), r = DEAL_SEARCH;
  keyHelp();
  if (!r) { box.innerHTML = ""; return; }
  const keyshops = !S || S.settings.deals_keyshops !== false;
  const head = `<div class="fhead">${shopFrom ? `<button class="sm" data-deal-back>← Back to ${shopFrom.say}</button>` : ""}<div><b>${r.name ? `Prices for ${esc(r.name)}` : `Search: “${esc(r.query)}”`}</b>${r.loading ? `<small>Searching…</small>` : r.error || r.name ? "" : `<small>${r.rows.length} game${r.rows.length === 1 ? "" : "s"}</small>`}</div><button class="sm" data-act="deal-search-close">Close</button></div>`;
  let body;
  if (r.loading) body = "";
  else if (r.error) body = `<div class="empty">⚠️ ${esc(r.error)}</div>`;
  else if (!r.rows.length) body = `<div class="empty">${r.name ? `Steam doesn't sell ${esc(r.name)} in your country at the moment.` : `No games on Steam match “${esc(r.query)}”. Try fewer words, or paste the game's Steam store link.`}</div>`;
  else {
    const o = { keyshops, hasGg: r.has_gg, fx: r.fx, search: true }, games = r.rows.filter(x => x.kind !== "addon"), addons = r.rows.filter(x => x.kind === "addon");
    body = (r.errors || []).map(e => `<p class="fnote">⚠️ ${esc(e)}</p>`).join("")
      + (keyshops && !r.has_gg ? `<p class="fnote">Add a free GG.deals key in <a href="#/settings/deals">Settings → Game deals</a> to see key shop prices too.</p>` : "")
      + (games.length ? dealHead(o) + games.map(x => dealRow(x, o)).join("") : "")
      + (addons.length ? `<h3 class="fsub">Add-ons and extras <small>(${addons.length})</small></h3>` + addons.map(x => dealRow(x, o)).join("") : "");
  }
  box.innerHTML = `<div class="rows cut found">${head}${body}</div>`;
}
async function saveDeals(extra) {
  await api("/api/settings", { deals_enabled: $("#s-deals").checked, ggdeals_key: $("#f-gg").value, deals_webhook: $("#f-deals-hook").value,
    deals_min_discount: $("#f-deals-min").value, deals_region: $("#f-deals-region").value, deals_currency: $("#f-deals-cur").value, deals_keyshops: $("#s-deals-keyshops").checked, ...(extra || {}) });
}

/* ---------------- alerts: free games, deals and news on one page (alerts.py) */
const AL_ROWS = [["free", "Free games", "Games you can claim for keeps"], ["weekends", "Free weekends", "Steam games to play free for a few days, each once"], ["extras", "In-game extras", "Skins, packs and beta keys for games you have"], ["deals", "Deals", "When a game costs your price or less"], ["news", "Steam news", "Posts about games you follow"], ["shows", "Game events", "Once, on the day a show or sale starts"], ["releases", "Releases", "Games you pressed Remind me on, on the day they're out"],
  ["drops", "Twitch drops", "Always under Drops"], ["login", "Twitch sign-in and links", "Once, when Twitch signs the miner out or drops your game links"], ["system", "System messages", "Always in System logs"]];
let ALERTS = null, AL_NEW = new Set();  // AL_NEW: what was new when you came in; keeps its tag until you leave
const alClaims = new Map();  // games you pressed Claim on, and when: Loot Radar looks in that store's library for a while (freegames.py, claiming)
let alLookAt = 0;
let AL = { sort: "new", good: false, ...(store("lr-al") || {}), kind: "free", plat: "", game: "", sub: "trailers", show: "", on: "" };  // sort and "well rated" are remembered
const alSave = () => store("lr-al", { sort: AL.sort, good: AL.good });
async function loadAlerts() {
  if (!S) return;  // the page just opened: renderAlertBadge calls this again once the settings are in
  try { ALERTS = await api("/api/alerts"); } catch (e) { ALERTS = { ...(ALERTS || { items: [] }), error: e.message }; }
  ALERTS.items.forEach(i => { if (!i.seen && !alMine(i) && !alKey(i)) AL_NEW.add(i.id); });
  const got = pageHidden() ? [] : ALERTS.items.filter(i => i.owned && alClaims.delete(i.id));
  if (got.length) toast(got.length > 1 ? `${got.length} games are in your library. They moved to “Already yours”.` : `${got[0].title} is in your library. It moved to “Already yours”.`, "ok");
  renderAlerts();
  if (ALERTS.checking) setTimeout(() => { if (feedOn() || discOn() || homeOn()) loadAlerts(); }, 3000);
}
function renderAlertBadge() {  // how many you haven't seen: on Discover and Loot in the menu, and on their headings
  const k = (S.alerts || {}).kinds || {}, out = rrToday().length, n = { "loot/free": k.free || 0, "loot/deals": k.deal || 0, "discover/games": k.news || 0, "discover/radar": out };
  n.loot = n["loot/free"] + n["loot/deals"]; n.discover = n["discover/games"];
  $$("[data-new]").forEach(b => {
    const c = n[b.dataset.new] || 0, menu = b.classList.contains("badge");
    b.textContent = !c ? "" : menu ? (c > 99 ? "99+" : c) : b.dataset.new === "discover/radar" ? `${c} out` : `${c} new`;
    if (menu) { b.style.display = c ? "" : "none"; b.title = `${c} not seen yet`; }
  });
  if ((feedOn() || discOn() || homeOn()) && (!ALERTS || (S.alerts || {}).rev !== ALERTS.rev)) loadAlerts();
}
function alFound(ids) { (ids || []).forEach(id => alClaims.set(id, 0)); return loadAlerts(); }
async function alLook() {  // you opened the page or came back to it: did you claim something meanwhile?
  if (!S || pageHidden() || !(AT === "loot/free" || homeOn()) || Date.now() - alLookAt < 3000) return;
  alLookAt = Date.now();
  try { const r = await api("/api/alerts/look", {}); if ((r.found || []).length) alFound(r.found); } catch {}
}
window.addEventListener("focus", alLook);
setInterval(() => { if (!pageHidden() && [...alClaims.values()].some(at => Date.now() - at < 3e5)) refresh(); }, 1500);  // just claimed: don't wait for the next round
const alClaim = i => !i.via && ["Steam", "Epic", "GOG"].includes(i.platform) ? ` data-claim="${esc(i.id)}"` : "";
document.addEventListener("click", async e => {
  const a = e.target.closest("a[data-claim]"); if (!a) return;
  try { if ((await api("/api/alerts/claiming", { id: a.dataset.claim })).looking) { alClaims.set(a.dataset.claim, Date.now()); toast("Once you've claimed it, it moves to “Already yours” by itself."); } } catch {}
});
const alMine = i => i.kind === "free" && !!(i.got || i.owned);  // yours already: goes to the bottom
const alKey = i => i.kind === "free" && !!i.via && !alMine(i);  // a key from another site: its own part, never "new"
function alCount(items, key) {
  const m = new Map(); items.forEach(i => { if (i[key]) m.set(i[key], (m.get(i[key]) || 0) + 1); });
  return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}
function alEnds(i) {
  if (!i.ends) return "No end date given";
  // Epic gives the exact time; GamerPower only the day
  const txt = i.official ? "Ends in " + until(new Date(i.ends * 1000).toISOString())
    : "Ends " + new Date(i.ends * 1000).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
  return i.ends - nowS() < 2 * 86400 && !alMine(i) ? `<span class="soon">${esc(txt)}</span>` : esc(txt);
}
const alTone = n => n >= 75 ? "hi" : n >= 50 ? "mid" : "lo";
/* Every score we found, in two groups. Players: every rating counts equally, so 8 ratings on one site can't outweigh
   2,000 on another. Critics: the plain average of the sites (Metacritic doesn't say how many reviews it has). */
function alGroups(i) {
  const s = i.scores || {}, num = (n, one) => `${(+n).toLocaleString()} ${one}${+n === 1 ? "" : "s"}`;
  const players = [], critics = [];
  if (s.steam) players.push({ site: "Steam", w: s.steam.count, n: s.steam.pct, val: s.steam.pct + "%", note: `${s.steam.pct}% of ${num(s.steam.count, "player review")} ${s.steam.count === 1 ? "is" : "are"} positive${s.steam.count < 50 ? ". That's only a few, so don't read too much into it" : ""}.` });
  if (s.igdb_player) players.push({ site: "IGDB", w: s.igdb_player_count || 1, n: s.igdb_player, val: `${s.igdb_player}`, note: s.igdb_player_count ? `From ${num(s.igdb_player_count, "player rating")}.` : "From player ratings." });
  if (s.metacritic) critics.push({ site: "Metacritic", n: s.metacritic, val: `${s.metacritic}`, note: "From game critics' reviews." });
  if (s.igdb_critic) critics.push({ site: "IGDB", n: s.igdb_critic, val: `${s.igdb_critic}`, note: s.igdb_critic_count ? `From ${num(s.igdb_critic_count, "critic review")}.` : "From critic reviews." });
  return [["Players", players], ["Critics", critics]].map(([who, l]) => {
    const all = l.reduce((t, x) => t + (x.w || 1), 0);
    return { who, sites: l, avg: l.length ? Math.round(l.reduce((t, x) => t + x.n * (x.w || 1), 0) / all) : null,
             how: l.length < 2 ? "" : who === "Players" ? `Average of all ${all.toLocaleString()} ratings below.` : `Average of the ${l.length} sites below.` };
  });
}
function alScores(i) {  // one line on the card; hover, tap or Enter opens the window with the breakdown
  const g = alGroups(i), well = i.rating === "good" ? ` <small class="gold">Well rated</small>` : "";
  if (g.every(x => x.avg === null)) return `<div class="scores"><small>No scores yet</small></div>`;
  return `<div class="scores"><button class="lk" data-al-scores aria-expanded="false" aria-label="Scores for ${esc(i.title)}, out of 100: ${g.map(x => `${x.who.toLowerCase()} ${x.avg ?? "none yet"}`).join(", ")}">${
    g.map(x => `<span>${x.who} <b class="${x.avg === null ? "nil" : alTone(x.avg)}">${x.avg ?? "–"}</b></span>`).join("")}</button>${well}</div>`;
}
/* The scores window: one for the whole page, next to the box it belongs to. With a mouse it only shows while
   you're on that box, and it never catches the mouse, so it can't get between you and a button. */
let alPopBtn = null, alPopBy = "";  // opened by "mouse", "touch" or "key"
function alPopClose() {
  if (alPopBtn) { alPopBtn.setAttribute("aria-expanded", "false"); alPopBtn.removeAttribute("aria-describedby"); }
  alPopBtn = null; $("#al-pop").classList.remove("on", "mouse");
}
function alPopOpen(b, by) {
  const i = ((ALERTS || {}).items || []).find(x => x.id === b.closest("[data-al]").dataset.al); if (!i) return;
  if (alPopBtn !== b) alPopClose();
  alPopBtn = b; alPopBy = by; b.setAttribute("aria-expanded", "true"); b.setAttribute("aria-describedby", "al-pop");
  const p = $("#al-pop"), r = b.getBoundingClientRect();
  p.innerHTML = `<h4>Scores</h4><div class="g">${esc(i.title)}</div>` + alGroups(i).map(g => `<div class="r"><div class="t"><b>${g.who}</b>${
    g.avg === null ? `<span class="nope">None yet</span>` : `<strong class="${alTone(g.avg)}">${g.avg}<small>/100</small></strong>`}</div>${
    g.avg === null ? "" : `<div class="bar"><i class="${alTone(g.avg)}" style="width:${Math.min(100, g.avg)}%"></i></div>${g.how ? `<p>${g.how}</p>` : ""}`}${
    g.sites.map(x => `<div class="s"><div><b>${x.site}</b><b>${x.val}</b></div><p>${x.note}</p></div>`).join("")}</div>`).join("");
  p.classList.toggle("mouse", by === "mouse"); p.classList.add("on");
  const w = p.offsetWidth, h = p.offsetHeight, up = r.top - h - 8;
  p.style.left = Math.max(12, Math.min(r.left, innerWidth - w - 12)) + "px";
  p.style.top = Math.max(12, up >= 12 ? up : Math.min(r.bottom + 8, innerHeight - h - 12)) + "px";
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-al-scores]"), by = !e.pointerType ? "key" : e.pointerType === "mouse" ? "mouse" : "touch";
  if (b) return alPopBtn === b && by !== "mouse" ? alPopClose() : alPopOpen(b, by);  // a finger or the keyboard: open, then close
  if (alPopBtn) alPopClose();
});
document.addEventListener("pointerover", e => {
  if (e.pointerType !== "mouse") return;
  const b = e.target.closest("[data-al-scores]");
  if (b) { if (alPopBtn !== b) alPopOpen(b, "mouse"); } else if (alPopBtn && alPopBy === "mouse") alPopClose();
});
document.documentElement.addEventListener("pointerleave", () => alPopBtn && alPopBy === "mouse" && alPopClose());
document.addEventListener("focusout", e => { if (alPopBtn && alPopBy === "key" && e.target === alPopBtn) alPopClose(); });  // not for a finger: its tap on the window would land on what's behind
document.addEventListener("keydown", e => { if (e.key === "Escape" && alPopBtn) alPopClose(); });
document.addEventListener("scroll", e => { if (alPopBtn && !(e.target.closest && e.target.closest("#al-pop"))) alPopClose(); }, true);
window.addEventListener("resize", () => alPopBtn && alPopClose());
window.addEventListener("hashchange", () => alPopBtn && alPopClose());
/* A card: the game's name shows when there's no picture. */
const alShot = (name, src) => `<div class="shot"><em aria-hidden="true">${esc(name)}</em>${/^(https:\/)?\//.test(src || "") ? `<img loading="lazy" src="${esc(src)}" alt="" onerror="this.remove()">` : ""}</div>`;
function alFree(i) {
  const mine = alMine(i), key = alKey(i), app = !i.via && ["Steam", "Epic"].includes(i.platform);  // app: has its own program, see /api/open-app
  const link = `href="${esc(i.url)}" target="_blank" rel="noopener"${app ? " data-app" : ""}`, there = i.via === "another site" ? "the other site" : i.via;
  const from = key ? `${i.platform === "Other" ? "Key" : i.platform + " key"} from ${i.via}` : i.platform;
  return `<div class="gcard cut${mine ? " mine" : ""}" data-al="${esc(i.id)}">${alShot(i.title, i.image)}
    <div class="t"><h3>${esc(i.title)}${!mine && AL_NEW.has(i.id) ? ` <span class="tag live">New</span>` : ""}</h3>
      ${mine ? `<small class="gold">${i.owned ? `Already owned on ${esc(i.owned)}` : "You got this one"}</small>` : alScores(i)}
      <small>${esc(from)}${i.worth ? `, normally ${esc(i.worth)}` : ""}</small>${key ? `<small>You need an account there${i.points ? ` and ${esc(i.points)}, points you earn on that site` : ""}</small>` : ""}
      <small>${alEnds(i)}</small></div>
    <div class="acts">${mine ? `<a class="btn" ${link}>Open page</a>${i.owned ? "" : `<button class="ghost" data-al-got="0">Undo</button>`}`
      : `<a class="btn" ${link}${alClaim(i)}>${key ? `Go to ${esc(there)}` : i.platform === "Other" ? "Claim it" : `Claim on ${esc(i.platform)}`}</a><button class="ghost" data-al-got="1">Got it</button>`}</div></div>`;
}
/* Free weekends (weekends.py): play for a few days, not for keeps. */
function alWeekEnd(end) {
  const d = new Date(end * 1000), days = Math.round((new Date(d).setHours(12, 0, 0, 0) - new Date().setHours(12, 0, 0, 0)) / 864e5);
  const day = days <= 0 ? "today" : days === 1 ? "tomorrow" : d.toLocaleDateString(undefined, days < 7 ? { weekday: "long" } : { weekday: "short", day: "numeric", month: "short" });
  const txt = `Ends ${day}, ${d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
  return end - nowS() < 86400 ? `<span class="soon">${esc(txt)}</span>` : esc(txt);
}
const alWeek = w => `<div class="gcard cut">${alShot(w.name, w.image)}
    <div class="t"><h3>${esc(w.name)}</h3>${w.count ? `<small>${+w.pct}% of players liked it</small>` : ""}<small>${alWeekEnd(w.end)}</small></div>
    <div class="acts"><a class="btn" href="https://store.steampowered.com/app/${+w.appid}/" target="_blank" rel="noopener">Open on Steam</a></div></div>`;
/* In-game extras (extras.py), a heading of their own on Loot: for your games as cards, the rest as a list behind "Show all". */
let exAll = false;
const exMine = () => (((ALERTS || {}).extras || {}).items || []).filter(i => i.game && !i.got);
function exTab() { const n = exMine().length; $("#x-count").textContent = n ? `${n} for you` : ""; }  // on the heading: how many are for your games
const exOld = i => !i.ends && !!i.since && nowS() - i.since > 365 * 86400;
const exFrom = i => `${i.kind === "beta" ? "Beta key" : "In-game extra"}${i.via ? ` from ${i.via === "another site" ? "another site" : i.via}` : i.platform !== "Other" ? ` on ${i.platform}` : ""}`;
function exWhen(i) {
  if (i.ends) return alEnds(i);
  return exOld(i) ? `End date not given. Listed since ${new Date(i.since * 1000).getFullYear()}, so it may be used up` : "End date not given";
}
const exLink = i => `<a class="btn" href="${esc(i.url)}" target="_blank" rel="noopener" aria-label="Get it: ${esc(i.title)}">Get it</a>`;
function exCard(i) {
  return `<div class="gcard cut" data-ex="${+i.id}">${alShot(i.game, i.image)}
    <div class="t"><h3>${esc(i.title)}</h3><small>${esc(exFrom(i))}${i.worth ? `, normally ${esc(i.worth)}` : ""}</small>${i.via ? `<small>You need an account there${i.points ? ` and ${esc(i.points)}, points you earn on that site` : ""}</small>` : ""}<small>${exWhen(i)}</small></div>
    <div class="acts">${exLink(i)}<button class="ghost" data-ex-got="1" aria-label="Got it: ${esc(i.title)}">Got it</button></div></div>`;
}
const exRow = i => `<div class="it exr" data-ex="${+i.id}"><div class="nm"><b>${esc(i.title)}</b><small>${i.game ? (i.got ? `<span class="gold">You got this one.</span> ` : `<span class="gold">For a game you have.</span> `) : ""}${esc(exFrom(i))}. ${exWhen(i)}</small></div>
    <div class="acts">${i.got ? `<button data-ex-got="0" aria-label="Undo: ${esc(i.title)}">Undo</button>` : ""}${exLink(i)}</div></div>`;
function renderExtras() {
  const x = (ALERTS || {}).extras || {}, all = x.items || [], n = all.length, mine = exMine().sort((a, b) => exOld(a) - exOld(b) || !!a.via - !!b.via);
  const more = n ? `<p class="note top exmore"><button data-ex-all aria-expanded="${exAll}">${exAll ? "Show only mine" : `Show all ${n}`}</button></p>` : "";
  const none = ALERTS && !x.on ? `Switched off in <a href="#/settings/alerts">Settings → Alerts</a>.` : !n && !x.checked ? "Looking for in-game extras…" : !n ? "No in-game extras right now." : !x.library ? `Loot Radar doesn't know your games yet. Connect Steam in <a href="#/settings/setup">Settings</a> and the ones for your games show up here.` : all.some(i => i.game) ? "You have them all. New ones show up here." : "Nothing for your games right now. New ones show up here.";
  discPut("x-top", discH(exAll ? ["All in-game extras", "The ones for your games come first."] : ["For your games", `Skins, packs and beta keys for games you already have.${x.error ? ` ${esc(x.error)}` : ""}`]));
  discPut("x-list", exAll && n ? more + `<div class="rows cut">${[...all].sort((a, b) => !!b.game - !!a.game).map(exRow).join("")}</div>` : (mine.length ? `<div class="cards three loot n${mine.length}">${mine.map(exCard).join("")}</div>` : discBox(none)) + more.replace("note top", "note"));
  discPut("x-note", x.checked ? `In-game extras by <a href="https://www.gamerpower.com/" target="_blank" rel="noopener">GamerPower.com</a>, checked ${esc(ago(x.checked))}.` : "");
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-ex-all], [data-ex-got]"); if (!b) return;
  if (b.dataset.exAll !== undefined) { exAll = !exAll; renderExtras(); const n = $("[data-ex-all]"); if (n) { n.focus({ preventScroll: true }); $("#x-top").scrollIntoView({ block: "start" }); } return; }
  const id = +b.closest("[data-ex]").dataset.ex, on = b.dataset.exGot === "1";
  try { await api("/api/extras/got", { id, on }); const i = ALERTS.extras.items.find(x => x.id === id); if (i) i.got = on; renderAlerts(); toast(on ? "Off your list. It's still under Show all, with Undo." : "Back on your list.", "ok"); }
  catch (err) { toast(err.message, "bad"); }
});
function alDay(ts) {
  const d = new Date(ts * 1000), t = new Date(), days = Math.round((new Date(t.getFullYear(), t.getMonth(), t.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : "Earlier";
}
const alBest = i => { const a = alGroups(i).map(g => g.avg).filter(n => n !== null); return (i.rating === "good" ? 1000 : 0) + (a.length ? a.reduce((t, n) => t + n, 0) / a.length : 0); };
const alSelect = (id, label, key, all, list) => `<select id="${id}" aria-label="${label}"><option value="">${all}</option>${list.map(([n, c]) => `<option value="${esc(n)}"${AL[key] === n ? " selected" : ""}>${esc(n)} (${c})</option>`).join("")}</select>`;
function renderAlerts() {  // a new answer from /api/alerts, or a filter you pressed: the page you're on
  if (!S) return;
  if (homeOn()) return renderHome();
  if (AL.kind === "news") { loadTrailers(); loadRadar(); return renderDiscover(); }
  if (feedOn()) exTab();
  if (AL.kind === "free") return renderFree();
  if (AL.kind === "extra") return renderExtras();
  loadTrailers(); renderDeals();  // the trailers' answer has the sales in it
}
function renderFree() {
  const d = ALERTS || { items: [] }, free = (d.items || []).filter(i => i.kind === "free"), todo = free.filter(i => !alMine(i) && !alKey(i));
  const errs = d.error ? [d.error] : d.errors || [], off = !((S.settings.alert_channels || {}).free || {}).app;
  $("#f-banner").style.display = errs.length ? "" : "none";
  $("#f-banner").innerHTML = errs.length ? `<b>Some things couldn't be refreshed</b><span class="muted">${esc(errs.join(" "))} Loot Radar tries again in 30 minutes.</span>` : "";
  const week = (d.weekends || []).filter(w => w.end > nowS());
  // a store that emptied since last time: don't leave you in it
  if (AL.plat && !free.some(i => i.platform === AL.plat)) AL.plat = "";
  const stores = alCount(todo, "platform");
  if (AL.plat && !stores.some(([n]) => n === AL.plat)) stores.push([AL.plat, 0]);
  discPut("f-bar", `${alSelect("al-plat", "Store", "plat", `Every store (${todo.length})`, stores)}<div class="set">${[["", "All"], ["1", "Well rated"]].map(([v, n]) => `<button class="pill${AL.good === !!v ? " on" : ""}" aria-pressed="${AL.good === !!v}" data-al-good="${v}">${n}</button>`).join("")}</div>
    <select id="al-sort" aria-label="Sort by">${[["new", "Newest first"], ["end", "Ending soon first"], ["rate", "Best rated first"]].map(([v, n]) => `<option value="${v}"${AL.sort === v ? " selected" : ""}>${n}</option>`).join("")}</select>
    <button data-al-check${d.checking ? " disabled" : ""}>${d.checking ? "Checking…" : "Check now"}</button>${todo.some(i => !i.seen) ? `<button id="btn-al-seen">Mark all as seen</button>` : ""}`);
  const list = free.filter(i => (!AL.plat || i.platform === AL.plat) && (!AL.good || i.rating === "good"));
  if (AL.sort === "end") list.sort((a, b) => (a.ends || Infinity) - (b.ends || Infinity));
  if (AL.sort === "rate") list.sort((a, b) => alBest(b) - alBest(a));
  const cards = l => `<div class="cards three loot n${l.length}">${l.join("")}</div>`, open = list.filter(i => !alMine(i) && !alKey(i)), keys = list.filter(alKey), mine = list.filter(alMine);
  const parts = [{ head: ["Games to keep", `Claim them before the date and they stay yours.${week.length ? ` <button class="lk" data-al-week>Play ${week.length === 1 ? "one" : week.length} free this weekend</button>` : ""}`],
    html: open.length ? cards(open.map(alFree)) : discBox(off ? `Switched off in <a href="#/settings/alerts">Settings → Alerts</a>.` : !free.length ? (d.checking || !d.checked ? "Looking for free games…" : "No free games right now. Loot Radar looks again every 3 hours.") : todo.length ? "Nothing matches these filters." : "You have them all. New ones show up here.") }];
  if (week.length) parts.push({ id: "f-week", head: ["Play this weekend", "On Steam, free for a few days. Then it's a normal paid game again."], html: cards(week.map(alWeek)) });
  if (keys.length) parts.push({ head: ["Keys from other sites", "Free, but you sign up on another site to get the key. No alerts for these."], html: cards(keys.map(alFree)) });
  if (mine.length) parts.push({ head: ["Already yours", "They leave this list when the offer ends."], html: cards(mine.map(alFree)) });
  const { top, html } = discParts(parts);
  discPut("f-top", discH(top));
  if (DISC["f-list"] !== html) alPopClose();
  discPut("f-list", html);
  $("#f-note").innerHTML = `Free games by <a href="https://www.gamerpower.com/" target="_blank" rel="noopener">GamerPower.com</a> and Epic, checked ${esc(ago(d.checked))}. Scores from Steam, IGDB and Metacritic.`;
  $$("#f-list [data-al]").forEach(el => alWatch && alWatch.observe(el));
}
/* An alert counts as seen once it has been on your screen for a moment. */
let alSeen = new Set(), alTimer = 0;
const alWatch = "IntersectionObserver" in window ? new IntersectionObserver(es => es.forEach(e => {
  clearTimeout(e.target._t);
  if (e.isIntersecting && AL_NEW.has(e.target.dataset.al)) e.target._t = setTimeout(() => {
    const i = ALERTS.items.find(x => x.id === e.target.dataset.al);
    if (!i || i.seen || pageHidden()) return;
    i.seen = true; alSeen.add(i.id); clearTimeout(alTimer);
    alTimer = setTimeout(async () => { const ids = [...alSeen]; alSeen.clear(); try { await api("/api/alerts/seen", { ids }); refresh(); } catch {} }, 700);
  }, 1500);
}), { threshold: .6 }) : null;
document.addEventListener("click", async e => {
  const chk = e.target.closest("[data-al-check]");
  if (chk) {
    e.preventDefault();
    try { const r = await api("/api/alerts/check", {}); toast("Looking for free games… this can take a minute."); await alFound(r.found); setTimeout(loadAlerts, 1500); } catch (err) { toast(err.message, "bad"); }
    return;
  }
  const b = e.target.closest(":is(#p-free, #p-disc) button"); if (!b) return;
  const d = b.dataset;
  if (d.evAll !== undefined) evAll = !evAll;
  else if (d.trOn !== undefined) AL.on = d.trOn;
  else if (d.trOnly !== undefined) AL.only = !AL.only;
  else if (d.alGood !== undefined) { AL.good = !!d.alGood; alSave(); }
  else if (d.alWeek !== undefined) return $("#f-week").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  else if (d.alGot) {
    const id = b.closest("[data-al]").dataset.al, on = d.alGot === "1";
    try { await api("/api/alerts/got", { id, on }); alClaims.delete(id); const i = ALERTS.items.find(x => x.id === id); if (i) { i.got = on; i.seen = true; } renderAlerts(); refresh();
          toast(on ? "Moved to “Already yours” at the bottom." : "Back at the top.", "ok"); }
    catch (err) { toast(err.message, "bad"); }
    return;
  } else return;
  renderAlerts();
});
document.addEventListener("change", e => {
  if (e.target.id === "al-sort") { AL.sort = e.target.value; alSave(); }
  else if (e.target.id === "al-plat") AL.plat = e.target.value;
  else if (e.target.id === "al-game") AL.game = e.target.value;
  else if (e.target.id === "tr-show") AL.show = e.target.value;
  else return;
  renderAlerts();
});
async function dealAlert(appid, own) {  // own: {price, currency}, or nothing: stop its alerts
  try {
    const r = await api("/api/deals/alert", { appid, on: !!own, ...(own || {}) });
    ((DEALS || {}).rows || []).forEach(x => { if (String(x.appid) === String(appid)) { x.alert = !!own; x.my_price = own || undefined; } });
    toast(!own ? "No more alerts for this game." : r.now ? `It's ${ownMoney(own)} or less right now.` : `You'll get one alert when it's ${ownMoney(own)} or less.`, "ok"); refresh();
    return true;
  } catch (err) { toast(err.message, "bad"); }
}
/* "Set my price": one small window. The browser's own dialog keeps the keyboard inside it and closes on Escape. */
let priceFor = null;
const priceRow = () => ((DEALS || {}).rows || []).find(r => String(r.appid) === String(priceFor));
const priceNum = t => { t = String(t).trim().replace(/[\s\u00a0]/g, ""); if (/,\d{1,2}$/.test(t)) t = t.replace(/\./g, "").replace(",", "."); const v = +t.replace(/,/g, ""); return v > 0 && v < 1e8 ? Math.round(v * 100) / 100 : null; };  // "1 250", "1,250.50" and "249,99"
function priceNow(r, cur) {  // today's prices, in the currency you type in
  const s = r.steam || {}, g = r.gg || {}, fx = (DEALS || {}).fx, out = [];
  if (s.price != null) out.push({ say: `${s.text || money(s.price, s.currency)} on Steam`, v: s.currency === cur ? s.price : null });
  if (S.settings.deals_keyshops !== false && g.keyshop != null) out.push({ say: `${fx && fx.to === cur ? "about " + approx(g.keyshop, fx).replace("≈ ", "") : money(g.keyshop, g.currency)} at a key shop`, v: g.currency === cur ? g.keyshop : fx && fx.to === cur ? g.keyshop * fx.rate : null });
  return out;
}
function priceOpen(appid) {
  priceFor = appid; const r = priceRow(), d = $("#price-dlg"); if (!r) return;
  const cur = (r.my_price || {}).currency || (r.steam || {}).currency || ((DEALS || {}).fx || {}).to || (r.gg || {}).currency || (((DEALS || {}).rows || []).find(x => (x.steam || {}).currency) || { steam: {} }).steam.currency || "USD";
  const now = priceNow(r, cur), sym = symMoney(0, cur, 0).replace(/[\d\s\u00a0]/g, "") || cur;
  d.dataset.cur = cur;
  d.innerHTML = `<form method="dialog"><h2 id="price-h">${esc(r.name)}</h2><p>Tell me when it's this price or less, on Steam${S.settings.deals_keyshops !== false && (DEALS || {}).has_gg ? " or at a key shop" : ""}.</p>
    <label class="pin"><span>${esc(sym)}</span><input id="my-price" inputmode="decimal" autocomplete="off" maxlength="12" value="${r.my_price ? r.my_price.price : ""}" placeholder="Your price" aria-label="Your price in ${esc(cur)}" aria-describedby="price-say"></label>
    <p>${now.length ? `Now ${esc(now.map(n => n.say).join(", "))}.` : "It has no price yet."}</p><p id="price-say" role="status"></p>
    <div class="acts"><button value="save" class="go">Save my price</button>${r.alert ? `<button type="button" data-price-off>Stop alerts</button>` : ""}<button type="button" data-price-shut>Cancel</button></div>${r.alert && !r.my_price ? `
    <small>You marked this game before you could set a price, so you get an alert at ${+S.settings.deals_min_discount || 50}% off or more on Steam${(DEALS || {}).has_gg && S.settings.deals_keyshops !== false ? ", or when a key is at its lowest ever" : ""}. Your own price replaces that.</small>` : ""}</form>`;
  if (!d.open) d.showModal();
  priceSay(); $("#my-price").focus(); $("#my-price").select();
}
function priceSay(bad) {
  const r = priceRow(), v = priceNum($("#my-price").value), hit = r && v && priceNow(r, $("#price-dlg").dataset.cur).some(n => n.v != null && n.v <= v);
  $("#price-say").textContent = bad ? "Type a price, like 250." : hit ? "It's that price already, so you get one alert straight away." : "";
  $("#price-say").className = bad ? "bad" : "gold";
}
$("#price-dlg").addEventListener("input", () => priceSay());
$("#price-dlg").addEventListener("submit", async e => {
  e.preventDefault(); const v = priceNum($("#my-price").value); if (!v) { priceSay(true); $("#my-price").focus(); return; }
  priceDone({ price: v, currency: $("#price-dlg").dataset.cur });
});
$("#price-dlg").addEventListener("click", e => {
  const b = e.target.closest("button"), d = $("#price-dlg");
  if (e.target === d || (b && b.dataset.priceShut !== undefined)) d.close();  // outside it: on the dark part
  else if (b && b.dataset.priceOff !== undefined) priceDone();
});
window.addEventListener("hashchange", () => $("#price-dlg").open && $("#price-dlg").close());
async function priceDone(own) {
  const id = priceFor; $("#price-dlg").close();
  if (await dealAlert(id, own)) { renderDeals(); const b = $(`[data-deal-price="${+id}"]`); if (b) b.focus({ preventScroll: true }); }
}
document.addEventListener("click", e => { const b = e.target.closest("[data-deal-price]"); if (b) priceOpen(b.dataset.dealPrice); });
function renderAlertTable() {  // Settings → Alerts
  const ch = S.settings.alert_channels || {}, cols = [["app", "In Loot Radar"], ["windows", "Windows"], ["discord", "Discord"]];
  const sig = JSON.stringify(ch) + !!S.settings.discord_webhook, t = $("#al-table");
  $("#al-nohook").style.display = S.settings.discord_webhook ? "none" : "";
  if (t.dataset.sig === sig) return; t.dataset.sig = sig;
  t.innerHTML = `<thead><tr><th></th>${cols.map(([, n]) => `<th>${n}</th>`).join("")}</tr></thead><tbody>` + AL_ROWS.map(([k, name, about]) =>
    `<tr><td><b>${name}</b><small>${about}</small></td>${cols.map(([c, n]) => c in (ch[k] || {}) ? `<td><input type="checkbox" data-alch="${k}.${c}" aria-label="${name}: ${n}"${ch[k][c] ? " checked" : ""}></td>` : `<td class="faint">–</td>`).join("")}</tr>`).join("") + "</tbody>";
}
document.addEventListener("click", async e => {  // Settings → Preferences → Open Steam and Epic pages in: their app first, else the browser
  const a = e.target.closest('a[data-app], a[href^="https://store.steampowered.com/"], a[href^="https://steamcommunity.com/"], a[href^="https://store.epicgames.com/"]');
  if (!a || !S || S.remote || S.settings.open_in === "browser" || a.href.includes("/dev/")) return;
  e.preventDefault();
  let opened = "";
  try { opened = (await api("/api/open-app", { url: a.href })).opened; } catch {}
  if (opened) toast(`Opening it in ${opened}…${alClaims.has(a.dataset.claim) ? " Once you've claimed it, it moves to “Already yours” by itself." : ""}`, "ok"); else window.open(a.href, "_blank", "noopener");
});

/* ---------------- news: trailers from the big game shows, and what's coming up (trailers.py) */
let TR = null, trAt = 0, trShown = [], trNow = -1, trBack = null;
const TR_ON = ["PC", "PlayStation", "Xbox", "Nintendo"];
/* Last year's shows move to the archive on 1 February (trailers.py): a part of its own at the bottom of the menu. */
const trOld = () => ((TR || {}).archive || {}).shows || [], trAll = () => TR ? [...TR.shows, ...trOld()] : [];
const trOldSay = () => `Every show of ${TR.archive.last ? `last year (${TR.archive.year})` : TR.archive.year}`;
const trNewSay = () => `Every show of ${[...new Set(TR.shows.map(s => new Date(s.ts * 1000).getFullYear()))].sort().join(" and ")}`;
function trPick() {  // {id, shows, say}: what the menu is on. Nothing chosen: the newest show, or the archive while this year has none yet
  const one = trAll().find(s => String(s.id) === AL.show), old = trOld(), id = one ? "" : AL.show;
  if (!one && old.length && (id === "old" || !TR.shows.length)) return { id: "old", shows: old, say: trOldSay() };
  if (!one && id === "all") return { id, shows: TR.shows, say: trNewSay() };
  const s = one || TR.shows[0];
  return { id: String(s.id), shows: [s], say: esc(s.name) + (old.includes(s) ? `, ${TR.archive.year}` : "") };
}
async function loadTrailers() {
  shopLook(6e5);
  if (Date.now() - trAt < (TR && trAll().length ? 6e5 : 2e4)) return;
  trAt = Date.now();
  try { TR = await api("/api/trailers"); } catch (e) { TR = { events: [], undated: [], shows: [], ...(TR || {}), error: e.message }; }
  if (discOn() || homeOn()) renderAlerts(); else if (AT === "loot/deals") renderDeals();
  if (!trAll().length) setTimeout(() => { if (discOn() || homeOn()) loadTrailers(); }, 21e3);  // just started: they arrive in a moment
}
/* The store buttons (shops.py), the same on both pages: one main button for the platform you play on, and every platform's name is a link. */
function shopMain(g) {  // a game's own page before a search in the store
  const buy = g.buy || {}, has = TR_ON.filter(p => buy[p]), want = AL.sub === "trailers" && AL.on ? [AL.on] : S.settings.play_on || [];
  const pool = g.on.some(p => want.includes(p)) ? has.filter(p => want.includes(p)) : has;  // never another platform's button on a game that's on yours
  return buy[pool.find(p => buy[p].exact) || pool[0]] || null;
}
/* Steam is for the wishlist only: a game that's for sale gets "Compare prices", our own Deals page (key shops too) */
const shopPrice = (b, g, cls, say, over = "") => `<a class="${cls}" href="#/loot/deals" data-price="${b.app}" data-name="${esc(g.name)}" aria-label="${esc((over ? over + ". " : "") + say + ": " + g.name)}">${over ? `<small>${over}</small>` : ""}${say}</a>`;
const shopTicked = b => !!b && b.wish && b.say.startsWith("Wishlist");
const shopBtn = (g, b = shopMain(g)) => !b ? "" : b.sale === "out" ? shopPrice(b, g, "btn", "Compare prices") : `<a class="btn${shopTicked(b) ? " on" : ""}" href="${esc(b.url)}" target="_blank" rel="noopener" aria-label="${esc((shopTicked(b) ? "On your Steam wishlist, open its page" : b.say) + ": " + g.name)}">${shopTicked(b) ? "✓ On your wishlist" : esc(b.say)}</a>`;
const shopNames = (names, g) => names.map(p => { const b = (g.buy || {})[p]; return b ? `<a class="shop" href="${esc(b.url)}" target="_blank" rel="noopener" title="${esc(b.say)}">${esc(p)}</a>` : esc(p); }).join(", ");
const shopLine = g => {
  const pc = (g.buy || {}).PC || {};
  return pc.wish && !shopTicked(shopMain(g)) ? `<small class="gold">✓ On your Steam wishlist</small>` : "";
};
const shopPre = (g, b = shopMain(g)) => b && b.sale === "pre" ? shopPrice(b, g, "btn lime pre", "Compare prices", "Pre-orders are open") : "";  // across the card, above the other buttons
let shopLooked = 0, shopWent = false;
async function shopLook(every) {  // anything new on your Steam wishlist? Asked now and then, and when you come back from Steam
  if (!S || !S.settings.steam_id || Date.now() - shopLooked < every) return;
  shopLooked = Date.now();
  try { if (!(await api("/api/wishlist/look", {})).changed) return; } catch { return; }
  trAt = 0; loadTrailers(); loadRadar(true); if (RQ.q.trim()) rrFind();
}
let shopFrom = null;  // where you pressed Compare prices, for the way back
document.addEventListener("click", e => {
  const a = e.target.closest("[data-price], [data-find]"), back = e.target.closest("[data-deal-back]");
  if (a) {
    e.preventDefault(); shopFrom = { hash: location.hash, top: scroller().scrollTop ?? scrollY, say: AL.sub === "radar" ? "Release radar" : "Trailers", al: { ...AL }, rq: { ...RQ } };
    location.hash = "#/loot/deals"; a.dataset.price ? searchDeals(`https://store.steampowered.com/app/${a.dataset.price}/`, a.dataset.name) : searchDeals(a.dataset.find);  // no Steam page known: by name
  } else if (back && shopFrom) {
    const f = shopFrom; shopFrom = null; DEAL_SEARCH = null; dealSearchN++; renderDealSearch(); location.hash = f.hash;
    setTimeout(() => { Object.assign(AL, f.al); RQ = f.rq; if ($("#rr-q")) $("#rr-q").value = RQ.q; renderAlerts(); requestAnimationFrame(() => scroller().scrollTo({ top: f.top })); }, 60);
  }
});
document.addEventListener("click", e => { const a = e.target.closest("a.shop"); if (a && a.href.startsWith("https://store.steampowered.com/")) shopWent = true; });
["focus", "visibilitychange"].forEach(n => window.addEventListener(n, () => { if (shopWent && !document.hidden) { shopWent = false; setTimeout(() => shopLook(0), 800); } }, true));
const trDay = iso => new Date(iso + "T12:00:00"), trOut = g => g.out > 0 && g.out < nowS();
const trWhen = g => trOut(g) ? "Out now" : g.when && g.when !== "TBD" ? "Expected " + g.when.replace(/ 0(\d),/, " $1,") : "No release date yet";
const trShort = d => d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
/* The events under the headings: what's on now in gold and a link, the next ones greyed out (nothing to see there yet), the rest under "The whole year". */
let evAll = false;
const EV_KIND = { sale: "Sale", show: "Show" };
function salesLine() {  // on Deals: the sales with a date, Steam's first. Something to wait for?
  const all = TR ? evList(TR.events.filter(e => e.kind === "sale")) : [];
  all.sort((a, b) => /^steam\b/i.test(b.plain) - /^steam\b/i.test(a.plain));
  return all.length ? `<div class="evs" role="group" aria-label="The next big sales">${all.slice(0, 3).map(e => `<span${e.on ? ` class="on"` : ""}>${e.name} ${esc(e.say)}</span>`).join("")}</div>` : "";
}
function evList(events) {
  const today = new Date(); today.setHours(12, 0, 0, 0);
  return events.map(e => {
    const first = e.first ? trDay(e.first) : null, last = trDay(e.last), days = first ? Math.round((first - today) / 864e5) : -1, more = e.last !== e.first;
    const at = e.ts ? `, ${new Date(e.ts * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}` : "";
    const on = !(days > 0 || (e.ts && e.ts > nowS()));
    const say = !on ? (days <= 0 ? "today" : days === 1 ? "tomorrow" : trShort(first)) + at : days < 0 || more ? `on now, until ${trShort(last)}` : `today${at}`;
    const name = on && /^https:\/\//.test(e.url || "") ? `<a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.name)}</a>` : `<b>${esc(e.name)}</b>`;
    return { on, say, name, plain: e.name, long: !on && more && days > 1 ? `${trShort(first)} to ${trShort(last)}` : say, kind: EV_KIND[e.kind] || "", tip: on && e.tip ? `<p class="tip"><b>${esc(e.name)}:</b> ${esc(e.tip)}</p>` : "" };
  });
}
function discEvents() {
  if (!TR || !(TR.events.length || TR.undated.length)) return "";
  const all = evList(TR.events);
  const row = (cls, when, name, kind) => `<div${cls}><span>${esc(when[0].toUpperCase() + when.slice(1))}</span>${name}<small>${kind}</small></div>`;
  return `<div class="evs" role="group" aria-label="Game events">${all.slice(0, 4).map(e => `<span${e.on ? ` class="on"` : ""}>${e.name} ${esc(e.say)}</span>`).join("")}${
    all.length > 4 || TR.undated.length ? `<button data-ev-all aria-expanded="${evAll}">${evAll ? "Close" : "The whole year"}</button>` : ""}</div>${all.map(e => e.tip).join("")}`
    + (evAll ? `<div class="year cut">${all.map(e => row(e.on ? ` class="on"` : "", e.long, e.name, e.kind)).join("")}${TR.undated.map(n => row("", "No date yet", `<b>${esc(n)}</b>`, "")).join("")}</div>` : "");
}
const trShowDay = s => new Date(s.ts * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
function trBar() {
  if (!trAll().length) return "";
  const at = trPick().id, opt = (id, say) => `<option value="${id}"${String(id) === at ? " selected" : ""}>${say}</option>`, list = l => l.map(s => opt(s.id, `${esc(s.name)}, ${esc(trShowDay(s))} (${s.games.length})`)).join("");
  return `<select id="tr-show" aria-label="Show">${TR.shows.length ? list(TR.shows) + opt("all", trNewSay()) : ""}${trOld().length ? `<optgroup label="Archive">${opt("old", trOldSay())}${list(trOld())}</optgroup>` : ""}</select>
    <div class="set">${["", ...TR_ON].map(p => `<button class="pill${AL.on === p ? " on" : ""}" aria-pressed="${AL.on === p}" data-tr-on="${p}">${p || "All"}</button>`).join("")}<button class="pill only${AL.only ? " on" : ""}" aria-pressed="${!!AL.only}" data-tr-only title="${esc(AL.on ? `Only games that aren't on anything but ${AL.on}` : "Only games that are on one platform")}">Only</button></div>`;
}
function rrBar() {
  const mine = S.settings.play_on || [];
  return `<input id="rr-q" type="search" placeholder="Find a game that's coming" aria-label="Find a game that's coming" autocomplete="off" spellcheck="false">
    <div class="set" role="group" aria-label="I play on"><span class="lbl">I play on</span>${[["", "All"], ...TR_ON.map(p => [p, p])].map(([p, n]) => { const on = p ? mine.includes(p) : !mine.length; return `<button class="pill${on ? " on" : ""}" aria-pressed="${on}" data-rr-on="${p}">${n}</button>`; }).join("")}</div>`;
}
const shot = g => `<em aria-hidden="true">${esc(g.name)}</em>${/^\w+$/.test(g.pic || "") ? `<img loading="lazy" src="https://images.igdb.com/igdb/image/upload/t_screenshot_med/${g.pic}.jpg" alt="" onerror="this.remove()">` : ""}`;  // the name shows when there's no picture
function trCard(g, n) {
  const many = g.videos.length > 1, yt = S.settings.trailers_in === "youtube", link = v => `href="https://www.youtube.com/watch?v=${encodeURIComponent(v.id)}" target="_blank" rel="noopener"`;
  const [tag, does, say] = yt ? ["a", link(g.videos[0]), "Watch on YouTube"] : ["button", `data-tr-play="${n}"`, many ? `${g.videos.length} trailers` : "Play"];
  const acts = shopPre(g) + (trOut(g) ? "" : rrBtn(g)) + shopBtn(g);
  return `<div class="gcard cut"><${tag} class="shot" ${does} aria-label="Watch the trailer of ${esc(g.name)}${yt ? " on YouTube" : ""}">${shot(g)}<span class="play cut">${say}</span></${tag}>
    <div class="t"><h3>${esc(g.name)}</h3><small>${shopNames(g.on, g) || "Platforms not announced"}</small><small>${esc(trWhen(g))}</small>${shopLine(g)}${yt && many ? `<small>Also: ${g.videos.slice(1).map(v => `<a ${link(v)}>${esc(v.name)}</a>`).join(", ")}</small>` : ""}${acts ? `<div class="acts">${acts}</div>` : ""}</div></div>`;
}
/* The lists under the headings: [title, line under it] for the top one, and everything below the filters. */
const discH = ([t, sub]) => `<h2>${t}</h2><p>${sub}</p>`, discBox = t => `<div class="rows cut"><div class="empty">${t}</div></div>`;
const discParts = l => ({ top: l[0].head, html: l.map((p, n) => n ? `<div class="sec"${p.id ? ` id="${p.id}"` : ""}><div class="sh">${discH(p.head)}</div>${p.html}</div>` : p.html).join("") });
function trList() {
  const soonH = ["Still to come", "Trailers from the big game shows"];
  if (!TR) return { top: soonH, html: discBox("Loading the trailers…") };
  if (!trAll().length) return { top: soonH, html: discBox(TR.checked && !TR.error ? "No trailers yet. Loot Radar looks again in a few hours." : "The trailers aren't here yet. Loot Radar tries again in 30 minutes.") };
  const { shows, say: from } = trPick(), many = shows.length > 1;
  let games = [];
  if (many) {  // a game shown twice: once, with its newest trailer
    const had = new Set();
    shows.forEach(s => s.games.forEach(g => { if (!had.has(g.id)) { had.add(g.id); games.push(g); } }));
    games.sort((a, b) => b.hype - a.hype);
  } else games = shows[0].games.slice();
  if (AL.on) games = games.filter(g => g.on.includes(AL.on));
  if (AL.only) games = games.filter(g => g.on.length === 1);  // "Only": not announced for anything else
  const just = !AL.only ? "" : AL.on ? `Only on ${AL.on}` : "Only on one platform";
  const soon = games.filter(g => !trOut(g)), out = games.filter(trOut), parts = [];
  trShown = [...soon, ...out];
  const cards = (l, at) => `<div class="cards three">${l.map((g, n) => trCard(g, at + n)).join("")}</div>`;
  if (soon.length) parts.push({ head: ["Still to come", `${from}, ${just ? just[0].toLowerCase() + just.slice(1) + ", " : ""}most wanted first`], html: cards(soon, 0) });
  if (out.length) parts.push({ head: ["Already out", just || "You can play these now"], html: cards(out, soon.length) });
  if (!parts.length) parts.push({ head: ["Nothing here", from], html: discBox(`${just ? `No games that are only on ${esc(AL.on || "one platform")}` : `Nothing for ${esc(AL.on)}`} in ${many ? "these shows" : "this show"}.`) });
  const r = discParts(parts);
  r.html += `<p class="note">Shows and trailers from <a href="https://www.igdb.com/" target="_blank" rel="noopener">IGDB.com</a>. They play from YouTube.</p>`;
  return r;
}
/* My games: news about games you follow, by day. */
function alNews(i) {
  const none = "/brand/nav/free-games.png";
  return `<a class="it nw" data-al="${esc(i.id)}" href="${esc(i.url)}" target="_blank" rel="noopener">${i.image ? `<img loading="lazy" src="${esc(i.image)}" alt="" onerror="this.onerror=null;this.src='${none}';this.classList.add('none')">` : `<img class="none" src="${none}" alt="">`}
    <div class="nm"><b>${esc(i.title)}</b>${AL_NEW.has(i.id) ? ` <span class="tag live">New</span>` : ""}<small>${esc(i.game)}, ${esc(ago(i.ts))}</small>${i.text ? `<small class="sum">${esc(i.text)}</small>` : ""}</div><span class="btn cut" aria-hidden="true">Read</span></a>`;
}
function newsList(all) {
  const off = !((S.settings.alert_channels || {}).news || {}).app, days = new Map();
  all.filter(i => !AL.game || i.game === AL.game).forEach(i => { const t = alDay(i.ts); days.set(t, [...(days.get(t) || []), i]); });
  return { top: ["News", "From the makers of games you play"], html: [...days].map(([t, l]) => `<h3 class="day">${t}</h3><div class="rows cut">${l.map(alNews).join("")}</div>`).join("")
    || discBox(off ? `Switched off in <a href="#/settings/alerts">Settings → Alerts</a>.` : "No news yet. Posts about your games show up here.") };
}
/* Discover: only what changed is drawn again, and the button you pressed keeps the focus. */
const DISC = {};
function discPut(id, html) {
  if (DISC[id] === html) return;
  DISC[id] = html;
  const box = $("#" + id), all = () => [...box.querySelectorAll("a, button, select, input")], at = all().indexOf(document.activeElement);
  box.innerHTML = html;
  if (at >= 0 && all()[at]) all()[at].focus({ preventScroll: true });
}
function renderDiscover() {
  const d = ALERTS || { items: [] }, posts = (d.items || []).filter(i => i.kind === "news"), sub = AL.sub;
  if (AL.game && !posts.some(i => i.game === AL.game)) AL.game = "";
  const errs = d.error ? [d.error] : sub === "trailers" && TR && TR.error && trAll().length ? [TR.error] : sub === "radar" && RR && RR.error && RR.known ? [RR.error] : [];
  $("#d-banner").style.display = errs.length ? "" : "none";
  $("#d-banner").innerHTML = errs.length ? `<b>Some things couldn't be refreshed</b><span class="muted">${esc(errs.join(" "))} Loot Radar tries again in 30 minutes.</span>` : "";
  const { top, html } = sub === "trailers" ? trList() : sub === "radar" ? rrList() : newsList(posts);
  discPut("d-ev", discEvents());
  discPut("d-top", discH(top));
  discPut("d-bar", sub === "trailers" ? trBar() : sub === "radar" ? rrBar() : posts.length ? alSelect("al-game", "Game", "game", "All games", alCount(posts, "game")) + (posts.some(i => !i.seen) ? `<button id="btn-d-seen">Mark all as seen</button>` : "") : "");
  if ($("#rr-q") && $("#rr-q").value !== RQ.q) $("#rr-q").value = RQ.q;
  discPut("d-list", html);
  $$("#d-list [data-al]").forEach(el => alWatch && alWatch.observe(el));
}
/* Release radar (releases.py): the games you pressed "Remind me" on, and finding others. */
let RR = null, rrAt = 0, rrTimer = 0, RQ = { q: "", games: null, error: "" };  // RQ: what you're searching for, and what was found
async function loadRadar(now) {
  if (!now && Date.now() - rrAt < 6e4) return;
  rrAt = Date.now();
  try { RR = await api("/api/releases"); } catch (e) { RR = { games: [], known: 0, ...(RR || {}), error: e.message }; }
  if (discOn() || homeOn()) renderAlerts();
}
const rrToday = () => ((RR || {}).games || []).filter(g => g.left === 0 && !g.off).length;
const rrHas = id => ((RR || {}).games || []).some(g => g.id === id);
const rrBtn = g => { const on = rrHas(g.id); return `<button${on ? ` class="on"` : ""} aria-pressed="${on}" data-rr="${g.id}" aria-label="${on ? "Stop the reminder for" : "Remind me when it's out:"} ${esc(g.name)}">${on ? "✓ Reminder on" : "Remind me"}</button>`; };
const rrNice = said => said.replace(/ 0(\d),/, " $1,"), rrAnd = l => l.length > 1 ? `${l.slice(0, -1).join(", ")} and ${l[l.length - 1]}` : l[0] || "";
function rrCard(g) {
  const out = g.left !== null && g.left <= 0;
  if (out) g = { ...g, buy: Object.fromEntries(Object.entries(g.buy || {}).filter(([p]) => g.places.includes(p))) };  // only stores where you can get it now
  const big = g.off ? "Cancelled" : g.left === 0 ? "Out today" : out ? "Out now" : g.left === 1 ? "Tomorrow" : g.left ? "" : g.said ? rrNice(g.said) : "No date yet";
  const on = shopNames(g.places, g) || (g.only ? esc(`Only announced for ${rrAnd(g.on)}`) : shopNames(g.on, g) || "Platforms not announced");
  return `<div class="gcard cut${g.left === 0 && !g.off ? " today" : ""}"><div class="shot">${shot(g)}</div>
    <div class="t">${big ? `<div class="n say">${esc(big)}</div>` : `<div class="n">${g.left} <i>days</i></div>`}<h3>${esc(g.name)}</h3>${g.day && !g.off ? `<small>${esc(rrNice(g.said))}</small>` : ""}<small>${on}</small>${
    g.was && !out && !g.off ? `<small class="pre">Moved, it was ${esc(rrNice(g.was))}</small>` : ""}${shopLine(g)}
    <div class="acts">${g.off ? "" : shopPre(g)}${out || g.off ? `<button data-rr="${g.id}">Remove</button>` : rrBtn(g)}${shopBtn(g) || (out && !g.off && g.places.includes("PC") ? `<a class="btn" href="#/loot/deals" data-find="${esc(g.name)}" aria-label="Compare prices: ${esc(g.name)}">Compare prices</a>` : g.url && out && !g.off ? `<a class="btn" href="${esc(g.url)}" target="_blank" rel="noopener">Open its page</a>` : "")}</div></div></div>`;
}
function rrList() {
  const cards = l => `<div class="cards">${l.map(rrCard).join("")}</div>`, soonH = ["Coming soon", "You get one alert on the day it's out"];
  const by = `<p class="note">Release dates from <a href="https://www.igdb.com/" target="_blank" rel="noopener">IGDB.com</a>. They can still change.</p>`;
  if (!RR) return { top: soonH, html: discBox("Loading your games…") };
  if (RQ.q.trim()) {
    const top = ["Found", "Press Remind me on the ones you want"], none = ["Find a game", "Only games that are still to come"];
    if (RQ.error) return { top: none, html: discBox(esc(RQ.error)) };
    if (!RQ.games) return { top: none, html: discBox("Looking…") };
    return RQ.games.length ? { top, html: cards(RQ.games) + by }
      : { top: none, html: discBox(RR.known ? `No game that's still to come has that name${(S.settings.play_on || []).length ? " on your platforms" : ""}.` : "The list of games isn't here yet. Loot Radar tries again in 30 minutes.") };
  }
  const g = RR.games, parts = [
    [["Out now", "They leave this list after 30 days"], g.filter(x => !x.off && x.left !== null && x.left <= 0).reverse()],
    [soonH, g.filter(x => !x.off && x.left > 0)],
    [["No exact day yet", "The day shows up here once it's known"], g.filter(x => !x.off && x.left === null)],
    [["Cancelled", "These won't come out"], g.filter(x => x.off)]].filter(([, l]) => l.length).map(([head, l]) => ({ head, html: cards(l) }));
  if (!parts.length) return { top: soonH, html: discBox("You're not waiting for any games yet. Press <b>Remind me</b> on a trailer, or find a game above. You get one alert on the day it's out.") };
  const r = discParts(parts); r.html += by; return r;
}
async function rrSet(id, on) {
  try {
    const { game } = await api("/api/releases/remind", { id, on });
    if (RR) RR.games = RR.games.filter(g => g.id !== id);
    toast(!on ? `No more reminder for ${game.name}.` : game.only ? `Reminder on. It's only announced for ${rrAnd(game.on)} so far.` : game.day ? `You'll get an alert on ${rrNice(game.said)}.` : "You'll get an alert on the day it's out.", "ok");
  } catch (e) { toast(e.message, "bad"); }
  await loadRadar(true);
  const b = $(`#d-list [data-rr="${id}"]`); if (b) b.focus({ preventScroll: true });
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-rr], [data-rr-on]"); if (!b) return;
  if (b.dataset.rr) return rrSet(+b.dataset.rr, !rrHas(+b.dataset.rr));
  const p = b.dataset.rrOn, mine = S.settings.play_on || [], play_on = !p ? [] : mine.includes(p) ? mine.filter(x => x !== p) : [...mine, p];
  try { await api("/api/settings", { play_on }); S.settings.play_on = play_on.length === TR_ON.length ? [] : play_on; } catch (err) { return toast(err.message, "bad"); }
  await loadRadar(true); if (RQ.q.trim()) rrFind();
  const again = $(`#d-bar [data-rr-on="${p}"]`); if (again) again.focus({ preventScroll: true });
});
async function rrFind() {
  const q = RQ.q;
  try { const { games } = await api("/api/releases/search?q=" + encodeURIComponent(q)); if (q !== RQ.q) return; Object.assign(RQ, { games, error: "" }); }
  catch (e) { if (q !== RQ.q) return; Object.assign(RQ, { games: null, error: e.message }); }
  renderAlerts();
}
document.addEventListener("input", e => {
  if (e.target.id !== "rr-q") return;
  RQ = { q: e.target.value, games: RQ.games, error: "" };
  clearTimeout(rrTimer);
  if (!RQ.q.trim()) { RQ.games = null; return renderAlerts(); }
  rrTimer = setTimeout(rrFind, 250);
});
/* The player: YouTube's own, loaded only when you press Watch. Closing it stops the video. */
function trPlay(n, v = 0) {
  const g = trShown[n], id = g && (g.videos[v] || {}).id; if (!/^[\w-]{11}$/.test(id || "")) return;
  const tv = $("#tv"), first = !tv.classList.contains("on");
  if (first) trBack = document.activeElement;
  trNow = n;
  tv.innerHTML = `<div><div class="top"><div><h2 id="tv-name">${esc(g.name)}</h2><small>${esc([g.on.join(", "), trWhen(g)].filter(Boolean).join(" · "))}</small></div><button class="sm" data-tv="close">Close</button></div>
    <iframe src="https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&playsinline=1" title="Trailer: ${esc(g.name)}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
    ${g.videos.length > 1 ? `<div class="row">${g.videos.map((x, i) => `<button class="pill sm${i === v ? " on" : ""}" data-tv-video="${i}">${esc(x.name)}</button>`).join("")}</div>` : ""}
    <div class="row"><button class="sm" data-tv="-1"${n ? "" : " disabled"}>Previous</button><a class="mid" href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">Doesn't play? Open it on YouTube</a><button class="sm" data-tv="1"${n < trShown.length - 1 ? "" : " disabled"}>Next</button></div></div>`;
  tv.classList.add("on");
  if (first) $("[data-tv=close]", tv).focus();
}
function trClose() {
  const tv = $("#tv"); if (!tv.classList.contains("on")) return;
  tv.classList.remove("on"); tv.innerHTML = ""; trNow = -1;
  if (trBack && trBack.isConnected) trBack.focus({ preventScroll: true });
}
document.addEventListener("click", e => {
  const tv = $("#tv"), play = e.target.closest("[data-tr-play]");
  if (play) return trPlay(+play.dataset.trPlay);
  if (!tv.contains(e.target)) return;
  const b = e.target.closest("button");
  if (e.target === tv || (b && b.dataset.tv === "close")) trClose();
  else if (b && b.dataset.tvVideo) trPlay(trNow, +b.dataset.tvVideo);
  else if (b && b.dataset.tv) trPlay(trNow + +b.dataset.tv);
});
document.addEventListener("keydown", e => { if (e.key === "Escape") trClose(); });
window.addEventListener("hashchange", trClose);

/* ---------------- Home: a bit of everything. Each part comes from the page it belongs to */
let KURA = null, kuraBusy = 0;  // kuraBusy: until when the button says "Starting…"
function loadHome() {
  loadAlerts(); loadTrailers(); loadRadar(); loadDeals(); loadNow(); loadKura();
  if (S) renderHome();
}
setInterval(() => { if (homeOn() && !pageHidden()) { loadDeals(); loadRadar(); loadTrailers(); } }, 6e4);
const hMany = n => ["Nothing new", "One thing", "Two things", "Three things", "Four things"][n];
const hDay = iso => trDay(iso).toLocaleDateString(undefined, { day: "numeric", month: "long" });
function hPrice(r) {  // the price to show: the game itself when it's on sale, else its cheapest edition that is
  const s = r.steam || {}, ed = s.discount ? null : (r.editions || []).filter(e => e.discount).sort((a, b) => a.price - b.price)[0], x = ed || s;
  if (x.price == null) return null;
  return { now: x.text || money(x.price, x.currency), v: x.price, cur: x.currency, was: x.discount ? x.initial_text || "" : "", off: x.discount || 0, ed: ed ? ed.name : "" };
}
function hKey(r, p) {  // a key shop that's cheaper than that, in your own currency
  const g = r.gg || {}, fx = (DEALS || {}).fx; if (S.settings.deals_keyshops === false || g.keyshop == null || (p && p.ed)) return "";
  const same = p && g.currency === p.cur, v = same ? g.keyshop : fx && (!p || fx.to === p.cur) ? g.keyshop * fx.rate : null;
  return v === null || (p && v >= p.v) ? "" : same ? money(v, g.currency) : approx(g.keyshop, fx);
}
function homeParts() {
  const items = (ALERTS || {}).items || [], freeOff = !((S.settings.alert_channels || {}).free || {}).app, free = freeOff ? [] : items.filter(i => i.kind === "free" && !alMine(i) && !alKey(i));
  const mine = new Set(dealNew().filter(i => (i.why || []).includes("my_price")).map(i => i.appid)), rows = S.settings.deals_enabled ? (DEALS || {}).rows || [] : [];
  const sale = rows.filter(r => r.on_sale), wish = [...rows.filter(r => mine.has(r.appid)), ...sale.filter(r => !mine.has(r.appid))];
  const best = r => { const g = goodOf(r.steam || {}, r.gg || {}, S.settings.deals_keyshops !== false); return !!((g.shop && g.shop.best) || (g.key && g.key.best)); };
  const wait = ((RR || {}).games || []).filter(g => !g.off && (g.left === null || g.left >= 0)), soon = wait.filter(g => g.left !== null);
  const show = trAll()[0], tr = show ? [...show.games.filter(g => !trOut(g)), ...show.games.filter(trOut)] : [];
  return { free, freeOff, mine, sale, wish, best, wait, soon, show, tr, fresh: !!show && nowS() - show.ts < 30 * 86400 };
}
function renderHome() {
  if (!S || !homeOn()) return;
  const h = homeParts(), st = S.settings, all = (at, say) => ` <a href="#/${at}">${say}</a>`, more = "Nothing right now", low = h.sale.filter(h.best).length, first = h.soon[0], d = DEALS || {};
  // the four numbers: [number, what, the line under it]
  const today = h.soon.filter(g => g.left === 0).length;
  const nums = [
    !ALERTS || h.freeOff ? ["", "Free games", h.freeOff ? "Switched off" : "Looking…"] : [h.free.length, h.free.length === 1 ? "free game" : "free games", h.free.length ? "Yours to keep" : more],
    !RR ? ["", "Release radar", "Looking…"] : !first ? ["", "Release radar", h.wait.length ? "No exact day yet" : "No reminders yet"] : today ? [today, "out today", first.name] : [first.left, first.left === 1 ? "day to go" : "days to go", first.name],
    !st.deals_enabled ? ["", "Deals", "Switched off"] : !d.updated ? ["", "Deals", d.checking ? "Checking your wishlist…" : "Not checked yet"] : [h.sale.length, h.sale.length === 1 ? "wishlist sale" : "wishlist sales", low ? `${low} at ${low === 1 ? "its" : "their"} lowest ever` : h.sale.length ? `Up to ${Math.max(...h.sale.map(r => (hPrice(r) || {}).off || 0))}% off` : more],
    !h.show ? ["", "Trailers", TR ? "None yet" : "Looking…"] : [h.show.games.length, `${h.fresh ? "new " : ""}trailer${h.show.games.length === 1 ? "" : "s"}`, `From ${h.show.name}`]];
  $$("#p-home .call").forEach((a, n) => { const html = `${nums[n][0] === "" ? "" : `<b>${nums[n][0]}</b>`}<strong>${nums[n][1]}</strong><span>${esc(nums[n][2])}</span>`; if (a._h !== html) a.innerHTML = a._h = html; $$("#p-home .blip")[n].classList.toggle("none", !nums[n][0]); });
  const count = nums.filter((x, n) => x[0] && (n !== 3 || h.fresh)).length, ready = ALERTS && RR && TR && DEALS;
  discPut("h-line", `${new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}${ready ? `. ${hMany(count)} worth a look.`.replace("Nothing new worth a look", "Nothing new today") : ""}`);
  const sales = TR ? evList(TR.events.filter(e => e.kind === "sale")).sort((a, b) => /^steam\b/i.test(b.plain) - /^steam\b/i.test(a.plain)) : [], on = sales.find(e => e.on), next = sales.find(e => !e.on);
  discPut("h-sale", on ? `${on.name} is ${esc(on.say)}.${next ? ` Next one: ${esc(next.plain)}, ${esc(next.say)}.` : ""}` : next ? `Next big sale: <b>${esc(next.plain)}</b>, ${esc(next.say)}.` : "");

  discPut("h-free-top", discH(["Free to keep", `Claim them before the date and they stay yours.${all("loot/free", h.free.length > 3 ? `All ${h.free.length} free games` : "Free games")}`]));
  discPut("h-free-list", h.free.length ? `<div class="cards three loot hfree n${Math.min(3, h.free.length)}">${h.free.slice(0, 3).map(i => `<div class="gcard cut">${alShot(i.title, i.image)}<div class="t"><h3>${esc(i.title)}${i.seen ? "" : ` <span class="tag live">New</span>`}</h3><small>${i.platform === "Other" ? "" : esc(i.platform) + ". "}${alEnds(i)}</small></div>
    <div class="acts"><a class="btn" href="${esc(i.url)}" target="_blank" rel="noopener"${["Steam", "Epic"].includes(i.platform) ? " data-app" : ""}${alClaim(i)} aria-label="Get it: ${esc(i.title)}">Get it</a></div></div>`).join("")}</div>`
    : discBox(h.freeOff ? `Switched off in <a href="#/settings/alerts">Settings → Alerts</a>.` : !ALERTS || !ALERTS.checked ? "Looking for free games…" : items0(ALERTS) ? "You have them all. New ones show up here." : "No free games right now. Loot Radar looks again every 3 hours."));

  discPut("h-wish-top", discH(["On your wishlist", (!h.wish.length ? "" : h.sale.length ? `<b>${h.sale.length}</b> ${h.sale.length === 1 ? "game is" : "games are"} cheaper today.` : "At the price you set.") + all("loot/deals", "All deals")]));
  discPut("h-wish-list", h.wish.length ? `<div class="covers n${Math.min(5, h.wish.length)}">${h.wish.slice(0, 5).map(r => {
    const p = hPrice(r), key = hKey(r, p), only = !p || (h.mine.has(r.appid) && !p.off && key), say = h.mine.has(r.appid) ? `<span class="gold">At your price</span>` : `${p && p.ed ? `${esc(p.ed)}, ` : ""}${p && p.off ? `${p.off}% off` : ""}${h.best(r) ? `, lowest ever` : ""}`;
    return `<a class="gcard cut cover" href="#/loot/deals" data-deal-show="${r.appid}"><div class="shot"><em aria-hidden="true">${esc(r.name)}</em>${hCover(r)}</div>
      <div class="t"><h3>${esc(r.name)}</h3><small>${say}</small><div class="pr"><b>${esc(only ? key || "" : p.now)}</b>${only || !p.was ? "" : `<s>${esc(p.was)}</s>`}</div>${only ? `<small>At a key shop</small>` : key ? `<small>${esc(key)} at a key shop</small>` : ""}</div></a>`; }).join("")}</div>`
    : discBox(!st.deals_enabled ? `Deals are off. Switch them on in <a href="#/settings/deals">Settings → Game deals</a> and your wishlist's sales show up here.` : !d.updated ? "Checking your wishlist…" : !(d.rows || []).length ? "No games to watch yet. Search one above and press <b>+ Watch</b>, or connect Steam for your wishlist." : "Nothing on your wishlist is cheaper today."));

  discPut("h-soon-top", discH(["Coming up", `You get one alert on the day.${all("discover/radar", "Release radar")}`]));
  discPut("h-soon-list", h.soon.length ? `<div class="cards strip n${Math.min(4, h.soon.length)}">${h.soon.slice(0, 4).map(g => `<a class="gcard cut${g.left ? "" : " today"}" href="#/discover/radar"><div class="shot">${shot(g)}</div><div class="t">${g.left > 1 ? `<div class="n">${g.left} <i>days</i></div>` : `<div class="n say">${g.left ? "Tomorrow" : "Out today"}</div>`}<h3>${esc(g.name)}</h3><small>${esc(g.day ? hDay(g.day) : rrNice(g.said))}</small></div></a>`).join("")}</div>`
    : discBox(!RR ? "Loading your games…" : h.wait.length ? `${h.wait.length === 1 ? "The game" : `The ${h.wait.length} games`} you're waiting for ${h.wait.length === 1 ? "has" : "have"} no exact day yet. It shows up here once it's known.` : `You're not waiting for any games yet. Press <b>Remind me</b> on a <a href="#/discover/trailers">trailer</a> and it counts down here.`));

  discPut("h-watch-top", discH([h.fresh ? "New trailers" : "Trailers", `${h.show ? `The most wanted from ${esc(h.show.name)}.` : ""}${all("discover/trailers", "All trailers")}`]));
  trShown = h.tr;
  const card = (g, n) => { const yt = st.trailers_in === "youtube", [tag, does] = yt ? ["a", `href="https://www.youtube.com/watch?v=${encodeURIComponent(g.videos[0].id)}" target="_blank" rel="noopener"`] : ["button", `data-tr-play="${n}"`];
    return `<${tag} class="hshow cut" ${does} aria-label="Watch the trailer of ${esc(g.name)}${yt ? " on YouTube" : ""}">${n ? shot(g) : shot(g).replace("t_screenshot_med", "t_screenshot_big")}<span class="hcap"><strong>${esc(g.name)}</strong><small>${esc(trWhen(g))}</small></span><span class="play cut">Play</span></${tag}>`; };
  discPut("h-watch-list", h.tr.length ? `<div class="watch n${Math.min(3, h.tr.length)}">${h.tr.slice(0, 3).map(card).join("")}</div>` : discBox(!TR ? "Loading the trailers…" : TR.checked && !TR.error ? "No trailers yet. Loot Radar looks again in a few hours." : "The trailers aren't here yet. Loot Radar tries again in 30 minutes."));
  discPut("h-drops", homeDrops()); renderKura();
}
const items0 = a => a.items.some(i => i.kind === "free" && alMine(i));
/* A game's upright cover from Steam. A few games don't have one: then the wide picture, whole, in the same space. */
const hCover = r => { const app = (/\/app\/(\d+)/.exec(r.store_url || "") || [])[1] || r.appid; return `<img loading="lazy" src="https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/${+app}/library_600x900.jpg" alt="" data-wide="${esc(r.image || "")}" onerror="if(this.dataset.wide){this.src=this.dataset.wide;this.dataset.wide='';this.className='whole'}else this.remove()">`; };
function homeDrops() {
  const has = S.miner_status === "ok", n = NOW && NOW.drop, mu = S.muted || {}, open = `<a class="btn" href="#/drops">Open drops</a>`, box = (p, b = open) => `<h2>Twitch drops</h2>${p}${b}`;
  if (!has && !S.miner_builtin) return box("<p>In-game rewards for watching streams. Loot Radar can collect them for you.</p>", S.remote ? "" : `<a class="btn" href="#/settings/setup">Set it up</a>`);
  if (loginDead()) return box("<p>Twitch signed the drop miner out, so nothing is collected.</p>");
  if (n && has) {
    const total = (n.required_minutes || 0) * 60, left = Math.max(0, (n.remaining_seconds || 0) - (Date.now() - nowAt) / 1000), pct = total ? Math.max(0, Math.min(100, Math.floor((total - left) / total * 100))) : 0, min = Math.ceil(left / 60);
    return box(`<p>${esc(n.drop_name)} for <b>${esc(n.game_name)}</b>, ${min > 90 ? hm(min) : `${min} minute${min === 1 ? "" : "s"}`} to go.</p><div class="bar" role="img" aria-label="${pct}% done"><b style="width:${pct}%"></b></div>`);
  }
  if (mu.state === "watching") return box(`<p>Watching <b>${esc(mu.channel)}</b> for ${esc(mu.game)}, without sound.</p>`);
  if (!has) return box("<p>The drop miner isn't running.</p>");
  const live = (S.campaigns || []).filter(c => c.active && c.drops.some(x => !x.claimed)).length, got = S.claimed_total ? ` <b>${(+S.claimed_total).toLocaleString()}</b> collected so far.` : "";
  return box(`<p>${live ? `Nothing to collect this minute. ${live} campaign${live === 1 ? " is" : "s are"} running for your games.` : "No drops for your games right now."}${got}</p>`);
}
/* The K.U.R.A. card (sister.py): Open when it runs, Start when it's only on this PC, Get once it's out. */
async function loadKura() {
  if (!S) return void setTimeout(loadKura, 600);
  if (S.remote || pageHidden() || !homeOn()) return;
  try { KURA = await api("/api/kura"); } catch { return; }
  if (KURA.state === "open") kuraBusy = 0;
  renderKura();
}
setInterval(loadKura, 10e3); window.addEventListener("focus", () => loadKura());
function renderKura() {
  const s = S.remote || !KURA ? "" : KURA.state, busy = kuraBusy > Date.now();
  $("#h-kura-card").hidden = !s;
  discPut("h-kura", !s ? "" : `<h2>K.U.R.A.</h2><p>Every game you own, in one storehouse. It's its own app.</p>${s === "get" ? `<a class="btn" href="${esc(KURA.page)}" target="_blank" rel="noopener">Get K.U.R.A.</a>` : `<button data-kura${busy ? " disabled" : ""}>${busy ? "Starting…" : s === "open" ? "Open K.U.R.A." : "Start K.U.R.A."}</button>`}`);
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-kura]"), to = e.target.closest("[data-to]"), row = e.target.closest("[data-deal-show]"), hit = e.target.closest("[data-hit]");
  if (e.ctrlKey || e.shiftKey || e.metaKey) return;
  if (b) {
    try { if ((await api("/api/kura/open", {})).did === "start") { kuraBusy = Date.now() + 25e3; renderKura(); for (const t of [2e3, 5e3, 9e3, 14e3, 26e3]) setTimeout(loadKura, t); } }
    catch (err) { toast(err.message, "bad"); loadKura(); }
  } else if (to) {  // a number on the radar: its part further down
    e.preventDefault(); const el = $("#" + to.dataset.to);
    el.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    if (!e.detail) { const a = $(".sh a", el); if (a) a.focus({ preventScroll: true }); }  // by keyboard: carry on from there
  } else if (row) { e.preventDefault(); dealShow(row.dataset.dealShow); }
  else if (hit) { const f = hHits[+hit.dataset.hit]; hShut(true); if (f) f.go(); }
  if (!e.target.closest("#h-find")) hShut();
});
["mouseover", "mouseout", "focusin", "focusout"].forEach(n => $("#p-home .scope").addEventListener(n, e => { const c = e.target.closest(".call"); if (c) $$("#p-home .blip")[$$("#p-home .call").indexOf(c)].classList.toggle("hot", n === "mouseover" || n === "focusin"); }));
function dealShow(appid) {  // a game on Home: its own row on Deals
  setDealFilter("all"); location.hash = "#/loot/deals";
  setTimeout(() => { renderDeals(); const b = $(`[data-deal-price="${+appid}"]`); if (b) { b.closest(".dl").scrollIntoView({ block: "center" }); b.focus({ preventScroll: true }); } }, 60);
}
/* Search on Home: what Loot Radar knows about a game already, and always its prices (Enter). */
let hHits = [];
function hShut(clear) { $("#h-hits").hidden = true; if (clear) $("#h-q").value = ""; }
function hPrices(q) { shopFrom = null; hShut(true); $("#deal-q").value = q; location.hash = "#/loot/deals"; searchDeals(q); }
function hLook() {
  const q = $("#h-q").value.trim(), low = q.toLowerCase(), found = new Map(); if (q.length < 2 || !S) return hShut();
  const at = h => () => { location.hash = "#/" + h; }, add = (name, pic, say, go) => {
    if (!name || !name.toLowerCase().includes(low)) return;
    const k = name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim(), x = found.get(k) || { name, pic, says: [], go }; if (!x.says.includes(say)) x.says.push(say); x.pic = x.pic || pic; found.set(k, x);
  };
  const h = homeParts(), igdb = g => /^\w+$/.test(g.pic || "") ? `https://images.igdb.com/igdb/image/upload/t_screenshot_med/${g.pic}.jpg` : "";
  const coming = g => () => { RQ = { q: g.name, games: null, error: "" }; location.hash = "#/discover/radar"; rrFind(); };
  h.free.forEach(i => add(i.title, i.image, `Free to keep on ${i.platform === "Other" ? "its own site" : i.platform}`, at("loot/free")));
  ((ALERTS || {}).weekends || []).filter(w => w.end > nowS()).forEach(w => add(w.name, w.image, "Free this weekend", at("loot/free")));
  (((ALERTS || {}).extras || {}).items || []).filter(i => i.game && !i.got).forEach(i => add(i.game, i.image, "In-game extra", at("loot/extras")));
  (S.settings.deals_enabled ? (DEALS || {}).rows || [] : []).forEach(r => { const p = hPrice(r); add(r.name, r.image, p ? `${p.now} on Steam${p.off ? `, ${p.off}% off` : ""}` : "On your wishlist", () => dealShow(r.appid)); });
  (S.campaigns || []).filter(c => c.active).forEach(c => add(c.game_name, "", "Twitch drops", at("drops")));
  h.wait.forEach(g => add(g.name, igdb(g), g.left ? `${g.left} day${g.left === 1 ? "" : "s"} to go` : g.left === 0 ? "Out today" : "On your Release radar", at("discover/radar")));
  trAll().forEach(s => s.games.forEach(g => add(g.name, igdb(g), trWhen(g), trOut(g) ? () => hPrices(g.name) : coming(g))));
  hHits = [...found.values()].sort((a, b) => b.name.toLowerCase().startsWith(low) - a.name.toLowerCase().startsWith(low)).slice(0, 6);
  $("#h-hits").innerHTML = hHits.map((x, n) => `<button type="button" data-hit="${n}">${x.pic ? `<img src="${esc(x.pic)}" alt="" onerror="this.style.visibility='hidden'">` : "<i></i>"}<span><b>${esc(x.name)}</b><small>${esc(x.says.slice(0, 3).join(" · "))}</small></span></button>`).join("") + `<button class="go">See prices for “${esc(q)}”</button>`;
  $("#h-hits").hidden = false;
}
$("#h-q").addEventListener("input", hLook); $("#h-q").addEventListener("focus", hLook);
$("#h-find").addEventListener("submit", e => { e.preventDefault(); const q = $("#h-q").value.trim().replace(/\s+/g, " "); if (q.length < 2) return toast("Type at least 2 letters of a game's name.", "bad"); hPrices(q); });
$("#h-find").addEventListener("keydown", e => {
  const l = [$("#h-q"), ...$$("#h-hits button")], n = l.indexOf(document.activeElement);
  if (e.key === "Escape" && !$("#h-hits").hidden) { e.preventDefault(); $("#h-q").focus(); hShut(); }
  else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && !$("#h-hits").hidden) { e.preventDefault(); l[(n + (e.key === "ArrowDown" ? 1 : l.length - 1)) % l.length].focus(); }
});
$("#h-find").addEventListener("focusout", e => { if (e.relatedTarget && !$("#h-find").contains(e.relatedTarget)) hShut(); });
window.addEventListener("hashchange", () => hShut(true));

/* ---------------- Feedback: this page sends the message to Web3Forms, which emails it on (feedback.py) */
const FB_KINDS = ["Bug", "Idea", "Other"], FB_MAX = 2000;
const FB_WHY = { off: "Feedback is closed at the moment. Please try again another day.", limit: "You've sent 3 messages today. You can send more tomorrow.",
  repeat: "You already sent this message. Got something new to add? Write only the new part.", blocked: "Sending feedback is switched off for this copy of Loot Radar.",
  email: "Fill in a real email address first.",
  offline: "Loot Radar can't reach the internet right now. Try again in a moment." };
let fbDraft = { kind: "Bug", text: "", email: "" }, fbBack = null, fbBusy = false;  // the draft stays when you close the window
function fbOpen() {
  fbBack = document.activeElement;
  fbShow(); $("#fb").classList.add("on"); $("#fb-text").focus();
}
function fbShow() {
  $("#fb").innerHTML = `<form class="wbox fb" id="fb-form" novalidate>
    <div class="whead"><h2 id="fb-title">Send feedback</h2><button type="button" class="sm ghost" data-fb="close">Close</button></div>
    <div class="row" role="group" aria-label="What is it about?">${FB_KINDS.map(k => `<button type="button" class="pill sm${k === fbDraft.kind ? " on" : ""}" aria-pressed="${k === fbDraft.kind}" data-fb-kind="${k}">${k}</button>`).join("")}</div>
    <label><b>Your message</b><textarea id="fb-text" maxlength="${FB_MAX}" placeholder="What happened, or what would you like to see?">${esc(fbDraft.text)}</textarea></label>
    <label><span><b>Your email address</b> (only to answer you and to keep spam out)</span><input type="email" id="fb-email" maxlength="200" autocomplete="email" required value="${esc(fbDraft.email)}"></label>
    <p class="faint fbnote">Sent: what you fill in here, your Loot Radar version and a random number for this copy, so spam can be stopped. Nothing about your games or accounts. Please don't write passwords here. It goes through <a href="https://web3forms.com/privacy" target="_blank" rel="noopener">Web3Forms</a>, which also sees your internet address, like any website you visit.</p>
    <div class="wmsg" id="fb-msg" role="alert"></div>
    <div class="wfoot"><span class="faint" id="fb-count"></span><button class="lime" id="fb-send">Send</button></div></form>`;
  fbCount();
}
function fbCount() { $("#fb-count").textContent = `${fbDraft.text.length} of ${FB_MAX} characters`; }
function fbClose() {
  const fb = $("#fb"); if (!fb.classList.contains("on") || fbBusy) return;
  fb.classList.remove("on"); fb.innerHTML = "";
  if (fbBack && fbBack.isConnected) fbBack.focus({ preventScroll: true });
}
async function fbSend() {
  const text = fbDraft.text.trim(), email = fbDraft.email.trim(), say = m => { $("#fb-msg").textContent = m; }, b = $("#fb-send");
  if (fbBusy) return;
  say("");
  if (text.length < 5) { say("Write your message first."); return $("#fb-text").focus(); }
  if (!email) { say("Fill in your email address too."); return $("#fb-email").focus(); }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) { say("That email address doesn't look right."); return $("#fb-email").focus(); }
  fbBusy = true; b.disabled = true; b.textContent = "Sending…";
  let done = false;
  try {
    const f = await api("/api/feedback", { text, email });
    if (f.state !== "on") throw new Error(FB_WHY[f.state]);
    const msg = { access_key: f.key, subject: `Loot Radar feedback: ${fbDraft.kind}`, from_name: "Loot Radar", kind: fbDraft.kind, version: f.version, copy: f.sender, email, message: text };
    let r = null, j = {};
    try { r = await fetch("https://api.web3forms.com/submit", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, referrerPolicy: "no-referrer", body: JSON.stringify(msg), signal: AbortSignal.timeout(25000) }); j = await r.json(); } catch {}
    if (!r || !r.ok || j.success !== true) throw new Error(r && r.status === 429 ? "Too many messages at once. Wait a few minutes and try again." : "Your message wasn't sent. It's still here, so you can try again in a moment.");
    done = true;
    api("/api/feedback/sent", { text }).catch(() => {});
  } catch (err) { say(err.message); }
  fbBusy = false; b.disabled = false; b.textContent = "Send";
  if (done) { fbDraft = { kind: "Bug", text: "", email }; fbClose(); toast("Thank you! Your message was sent.", "ok"); }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-fb], [data-fb-kind]");
  if (e.target === $("#fb") || (b && b.dataset.fb === "close")) return fbClose();
  if (!b) return;
  if (b.dataset.fb === "open") return fbOpen();
  if (fbBusy) return;
  fbDraft.kind = b.dataset.fbKind;
  $$("[data-fb-kind]").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
});
document.addEventListener("input", e => {
  if (e.target.id === "fb-text") { fbDraft.text = e.target.value; fbCount(); } else if (e.target.id === "fb-email") fbDraft.email = e.target.value;
});
document.addEventListener("submit", e => { if (e.target.id === "fb-form") { e.preventDefault(); fbSend(); } });
document.addEventListener("keydown", e => { if (e.key === "Escape") fbClose(); });
window.addEventListener("hashchange", fbClose);

/* ---------------- phone access (Settings on the PC) */
let PHONE = null, PHONE_ADDR = "", PHONE_V = 0;  // PHONE_V: new QR image after a new PIN
async function loadPhone() {
  if (!S) { setTimeout(loadPhone, 600); return; }  // page data not loaded yet (Settings opened first)
  if (S.remote) return;
  try { PHONE = await api("/api/phone"); } catch (e) { PHONE = { error: e.message }; }
  renderPhone();
}
function renderPhone() {
  const p = PHONE, body = $("#phone-body");
  if (!p) { body.innerHTML = `<p class="snote">Loading…</p>`; return; }
  if (p.error) { body.innerHTML = `<p class="snote">${esc(p.error)}</p>`; return; }
  $("#s-phone").checked = !!p.enabled;
  const tsHelp = `<b>Away from home:</b> install <a href="https://tailscale.com/download" target="_blank">Tailscale</a> (free) on this PC and on your phone, and sign in with the same account on both. This card then shows a Tailscale address that works from anywhere, privately (nothing is opened to the internet).`;
  if (!p.enabled) {
    body.innerHTML = `<div class="snote ptext">
      <div>Everything on your phone: free games, deals, trailers and your drops. You can change the mining order or pause muted mode from there.</div>
      <div>Tick <b>Let my phone connect</b> to get a QR code. Your phone then needs a 6-digit PIN, and it never gets to see your Steam key, Discord link or passwords.</div>
      <div>${tsHelp}</div></div>`;
    return;
  }
  const opts = [...p.wifi.map(a => ({ a, kind: "Home Wi-Fi" })), ...p.tailscale.map(a => ({ a, kind: "Tailscale (anywhere)" }))];
  if (!opts.length) { body.innerHTML = `<p class="snote">This PC doesn't seem to be on a network right now.</p>`; return; }
  if (!opts.some(o => o.a === PHONE_ADDR)) PHONE_ADDR = opts[0].a;
  const cur = opts.find(o => o.a === PHONE_ADDR), url = `http://${cur.a}:${p.port}`;
  body.innerHTML = `<div class="ptext"><div class="addr-pills">${opts.map(o => `<button class="pill sm ${o.a === PHONE_ADDR ? "on" : ""}" data-phone-addr="${esc(o.a)}">${esc(o.kind)} · ${esc(o.a)}</button>`).join("")}</div>
    <div class="phone-grid">
      <img class="qr" alt="QR code for ${esc(url)}" src="/api/phone/qr.png?addr=${encodeURIComponent(cur.a)}&v=${PHONE_V}">
      <div class="psteps">
        <ol class="phone-steps">
          <li>${cur.kind === "Home Wi-Fi" ? "Put your phone on the <b>same Wi-Fi</b> as this PC." : "Make sure <b>Tailscale is on</b> on your phone."}</li>
          <li><b>Scan the QR code</b> with your phone's camera. It fills in the PIN for you.<br>Or open <code>${esc(url)}</code> in the phone's browser and type the PIN:</li>
        </ol>
        <div class="pinbox">${esc(p.pin)}</div>
        <ol class="phone-steps" start="3">
          <li><b>Add it to your home screen</b> so it opens like an app. iPhone (Safari): Share → <b>Add to Home Screen</b>. Android (Chrome): ⋮ → <b>Add to Home screen</b>.</li>
          <li>If the phone can't connect: Windows may have asked whether to let <b>${fwApp()}</b> use the network. Allow it on <b>Private networks</b> (Windows Security → Firewall → Allow an app).</li>
        </ol>
        <div class="row"><button class="sm" data-act="phone-new-pin">New PIN (signs phones out)</button></div>
      </div>
    </div>
    <div class="ts-box">
      <div class="row far"><b>Away from home (Tailscale)</b><button class="sm ghost" data-act="ts-recheck">Check again</button></div>
      <div class="faint">Tailscale links your own devices into a private network over the internet, so your phone can reach this PC from anywhere (mobile data, a friend's Wi-Fi). Only devices signed in to your Tailscale account can see each other, and nothing is opened to the internet.</div>
      <div id="ts-check"></div>
    </div></div>`;
  renderTailscale();
  if (!TS) loadTailscale();
}

// Tailscale checklist: what's done and what's still missing for phone access away from home.
let TS = null;
async function loadTailscale(fresh) {
  try { TS = await api("/api/phone/tailscale" + (fresh ? "?fresh=1" : "")); } catch (e) { TS = { error: e.message }; }
  renderTailscale();
}
function renderTailscale() {
  const el = $("#ts-check"); if (!el) return;
  if (!TS) { el.innerHTML = `<div class="faint">Checking Tailscale on this PC…</div>`; return; }
  if (TS.error) { el.innerHTML = `<div class="faint">${esc(TS.error)}</div>`; return; }
  const row = (state, title, detail) => `<li class="ts-${state}"><span class="ts-ic">${{ ok: "✓", bad: "✗", warn: "!", wait: "–" }[state]}</span>
    <div><b>${title}</b>${detail ? `<div class="faint">${detail}</div>` : ""}</div></li>`;
  const rows = [];
  rows.push(TS.installed ? row("ok", "Tailscale is installed on this PC")
    : row("bad", "Install Tailscale on this PC", `Get it from <a href="https://tailscale.com/download" target="_blank">tailscale.com/download</a>, then sign in.`));
  if (TS.installed) rows.push(TS.signed_in
    ? row("ok", `Signed in on this PC${TS.account ? " as " + esc(TS.account) : ""}`, `This PC's Tailscale address is <code>${esc(TS.ip)}</code>.`)
    : row("bad", TS.state === "Stopped" ? "Tailscale is switched off on this PC" : "Sign in to Tailscale on this PC",
          TS.state === "Stopped" ? "Click the Tailscale icon by the clock and choose <b>Connect</b>."
            : "Click the Tailscale icon by the clock (you may need the ^ arrow) and choose <b>Log in</b>. Use the <b>same account</b> as on your phone."));
  else rows.push(row("wait", "Sign in on this PC"));
  const ph = TS.phones || [], on = ph.find(x => x.online);
  rows.push(!TS.signed_in ? row("wait", "Your phone on your Tailscale", "Checked once this PC is signed in.")
    : on ? row("ok", `Phone found: ${esc(on.name)}`, "It's connected to your Tailscale.")
    : ph.length ? row("warn", `${esc(ph[0].name)} is on your Tailscale but not connected`, "Open the Tailscale app on your phone and switch it on.")
    : row("bad", "No phone on your Tailscale yet", "Install the Tailscale app on your phone (App Store or Google Play) and sign in with the same account as this PC."));
  const fw = TS.firewall;
  rows.push(!TS.signed_in || !fw ? row("wait", "Windows Firewall lets your phone in", "Checked once this PC is signed in.")
    : fw.state === "ok" ? row("ok", "Windows Firewall lets your phone in", esc(fw.note))
    : fw.state === "blocked" ? row("bad", "Windows Firewall is blocking it", `${esc(fw.note)} To fix: Start → type <b>Allow an app through Windows Firewall</b> → <b>Change settings</b> → find <b>${S && S.app_mode === "installed" ? "LootRadar.exe" : "pythonw.exe</b> (or <b>Python</b>)"}</b> → tick <b>${esc(fw.profile || "Private")}</b> → <b>OK</b>. Then press Check again.`)
    : row("warn", "Couldn't check Windows Firewall", esc(fw.note) + ` If the phone can't connect, allow ${fwApp()} on Private networks (Start → Allow an app through Windows Firewall).`));
  const ready = TS.signed_in && on && fw && fw.state === "ok";
  el.innerHTML = `<ol class="ts-list">${rows.join("")}</ol>` + (ready
    ? `<div class="ts-ready"><b>All set.</b> Click <b>Tailscale (anywhere)</b> at the top of this card and scan that QR code, then add it to your home screen: it works at home and away. To test, turn Wi-Fi off on your phone and open it.
        <div class="row" style="margin-top:8px"><button class="sm lime" data-act="ts-show-qr">Show the Tailscale QR code</button></div></div>`
    : `<div class="faint" style="margin-top:8px">Your PC also has to be on (not asleep) with Loot Radar running.</div>`);
}
const fwApp = () => S && S.app_mode === "installed" ? "Loot Radar" : "Python";  // what Windows Firewall calls it
async function setPhone(body, okMsg) {
  try { PHONE = await api("/api/phone/config", body); renderPhone(); if (okMsg) toast(okMsg, "ok"); }
  catch (e) { toast(e.message, "bad"); loadPhone(); }
}

/* ---------------- Settings sections: status chips, and open/closed state */
// A section opens by itself when it needs you (setup not done, update out); otherwise it stays
// the way you left it (remembered in this browser).
function setSect(id, cls, text, attention) {
  const el = $("#" + id), chip = $("#sst-" + id.replace("sec-", ""));
  if (chip) { chip.className = "sst " + (cls || ""); chip.textContent = text || ""; }
  el.classList.toggle("attn", attention === "warn"); el.classList.toggle("attn-new", attention === "new");
  if (!el.dataset.init) {
    el.dataset.init = "1";
    let saved = null; try { saved = localStorage.getItem("lr-sect-" + id); } catch {}
    const want = attention ? true : saved === "1";
    if (el.open !== want) { el.dataset.prog = "1"; el.open = want; }
  } else if (attention && el.dataset.attn !== attention) {  // something new needs you: open it
    if (!el.open) { el.dataset.prog = "1"; el.open = true; }
  }
  el.dataset.attn = attention || "";
}
document.addEventListener("toggle", e => {
  const el = e.target;
  if (!el.matches || !el.matches("details.sect")) return;
  if (el.dataset.prog) { delete el.dataset.prog; return; }  // opened by Loot Radar, not by you
  try { localStorage.setItem("lr-sect-" + el.id, el.open ? "1" : "0"); } catch {}
}, true);
function renderSections() {
  if (!S) return;
  const st = S.settings, u = S.updates || {}, lr = u.loot_radar || {}, mn = u.miner || {};
  const upd = lr.available || (mn.available && S.miner_builtin);
  setSect("sec-updates", upd ? "new" : u.checked ? "ok" : "", upd ? "Update available" : u.checked ? "Up to date" : "Not checked yet", upd ? "new" : "");
  const steamOk = !!(st.steam_api_key && st.steam_id), mOk = S.miner_status === "ok";
  const optMissing = !steamOk && !st.steam_skipped;
  setSect("sec-setup", !mOk ? "bad" : optMissing ? "warn" : "ok", !mOk ? S.miner_builtin || S.miner_running ? "The miner isn't running" : "Miner not set up" : optMissing ? "Steam not connected" : "All set", !mOk ? "warn" : "");
  const rows = (DEALS && DEALS.rows) || [];
  setSect("sec-deals", st.deals_enabled ? "ok" : "", !st.deals_enabled ? "Off" : !st.ggdeals_key ? "On, Steam prices only" : DEALS && DEALS.updated ? `On, ${rows.filter(r => r.on_sale).length} on sale` : "On", "");
  setSect("sec-phone", st.phone_access ? "ok" : "", st.phone_access ? "On" : "Off", "");
  const bad = S.log.filter(l => l.level === "error" && nowS() - l.ts < 86400).length, ch = st.alert_channels || {};
  setSect("sec-alerts", "", `Pop-ups ${Object.values(ch).some(c => c.windows) ? "on" : "off"}`, "");
  setSect("sec-prefs", "", "", "");
  setSect("sec-logs", bad ? "warn" : "ok", bad ? `${bad} problem${bad === 1 ? "" : "s"} today` : "All fine", "");
}

/* ---------------- header + overview */
function render() {
  const st = S.settings;
  document.body.classList.toggle("remote", !!S.remote);  // opened from the phone: hide PC-only parts
  const steamOk = !!(st.steam_api_key && st.steam_id), hookOk = !!st.discord_webhook, mOk = S.miner_status === "ok";
  const steamSkip = !steamOk && !!st.steam_skipped;  // optional, put off
  dot("#c-steam", steamOk ? "ok" : steamSkip ? "" : "warn", steamOk ? "Steam" : steamSkip ? "Steam skipped" : "Steam off");
  dot("#c-discord", hookOk ? "ok" : "", hookOk ? "Discord" : "Discord off"); $("#c-discord").style.display = hookOk ? "" : "none";
  const mem = S.miner_memory, limit = st.miner_memory_limit_mb || 0;
  const memTxt = mem ? " · " + (mem.total_mb >= 1024 ? (mem.total_mb / 1024).toFixed(1) + " GB" : mem.total_mb + " MB") : "";
  const memHigh = mem && limit && mem.total_mb > limit * .8;
  dot("#c-miner", mOk && !loginDead() ? ((S.miner_paused_by_us || memHigh || (S.miner_twitch || {}).state === "failing") ? "warn" : "ok") : "bad",
      (mOk ? (S.miner_paused_by_us ? "Miner paused" : "Miner") : "Miner offline") + memTxt,
      (mOk ? "" : S.miner_status + "\n") + (mem ? "Memory: " + Object.entries(mem.parts).map(([k, v]) => `${k} ${v} MB`).join(", ") : ""));
  const mu = S.muted || {};
  dot("#c-muted", mu.state === "watching" ? "live" : ["error", "needs_login"].includes(mu.state) ? "warn" : "",
      mu.state === "watching" ? "Muted · " + (mu.channel || "") : "Muted");

  // The miner is the one thing you need; Steam is an extra you can skip. Discord never needs a reminder.
  const optional = [!steamOk && !steamSkip && "Steam"].filter(Boolean);
  $("#setup-banner").style.display = !mOk || optional.length ? "" : "none";
  $("#setup-title").textContent = mOk ? "Optional extras" : "Finish setting up";
  $("#setup-missing").textContent = !mOk
    ? "To collect Twitch drops, install the drop miner and log it in to Twitch." + (optional.length ? " Steam is optional." : "")
    : `You can connect Steam, or tick "Skip for now" in Settings to hide this.`;
  ["st-steam", "st-discord", "st-miner"].forEach((id, i) => $("#" + id).classList.toggle("isset", [steamOk, hookOk, mOk][i]));
  $("#sum-steam").textContent = steamOk ? "Connected" : steamSkip ? "Skipped" : "Optional. Your wishlist's prices, and drops for games you own";
  $("#sum-discord").textContent = hookOk ? "Connected" : "Optional. Sends your alerts to your own server";
  $("#about-v").textContent = `Loot Radar ${S.version}`;
  $("#s-skip-steam").checked = !!st.steam_skipped;
  $("#s-skip-steam").closest("label").style.display = steamOk ? "none" : "";
  renderMinerCard(mOk, mem, memTxt);
  renderUpdates();
  const ml = S.miner_login || {};
  if (ml.state && ml.state !== "idle") {
    const txt = { waiting: "Sign in to Twitch in the window that opened.", working: "Passing the login to the miner…", done: ml.note, error: ml.note }[ml.state];
    $("#miner-login-note").innerHTML = esc(txt) + ' <a href="http://127.0.0.1:8080" target="_blank">Open miner dashboard</a>';
  }

  // watching pill
  const watching = mu.state === "watching" ? `Muted mode on <b>${esc(mu.channel)}</b>` : mOk ? (S.miner_paused_by_us ? "Miner paused" : "Miner <b>running</b>") : "Miner <b>offline</b>";
  $("#watching-pill").innerHTML = watching + `, <span>checked ${esc(ago(S.last_check))}</span>`;
  $("#last-check").innerHTML = `Last check <b>${esc(ago(S.last_check))}</b>`;
  const mb = $("#muted-banner");
  if (["needs_login", "paused", "error"].includes(mu.state)) {
    mb.style.display = "";
    mb.innerHTML = { needs_login: "<b>Muted mode:</b> sign in to Twitch in the window that opened (one time).",
      paused: '<b>Muted mode paused</b> <span class="muted">— you closed its window.</span> <button class="sm" data-act="muted-resume" style="margin-left:auto">Resume</button>',
      error: `<b>Muted mode:</b> <span class="muted">${esc(mu.note)}</span>` }[mu.state];
  } else mb.style.display = "none";
  renderLoginBanner();
  const fb = (S.miner_watch || {}).fallback, wb = $("#minerwatch-banner");
  wb.style.display = fb && !S.remote ? "" : "none";
  if (fb) wb.innerHTML = `<b>The drop miner keeps crashing</b>
    <span class="muted">${esc(fb.reason || "")}. Muted mode watches your drop games until it runs again; Loot Radar tries the miner every 30 minutes.
    Drops earned meanwhile: claim them in your <a href="https://www.twitch.tv/drops/inventory" target="_blank">Twitch inventory</a>, or the miner claims them once it's back.</span>
    <button class="sm" data-act="miner-start" style="margin-left:auto">Try the miner now</button>`;

  fillForms();
  applySeason(); renderSeasonField();
  renderStats(); renderRunning(); renderSubs(); renderCompleted(); renderMuted(); renderGames(); renderLog(); renderAlertBadge(); renderAlertTable();
  if (WIZ !== null) wizLive();
}

// Sub drops need a paid subscription, so watching never earns them: they live in their own panel
// and never count toward the mining queue.
const isSubDrop = d => (d.subs || 0) > 0;
function activeCamps() {
  return S.campaigns.map(c => ({ ...c, subDrops: c.drops.filter(d => isSubDrop(d) && !d.claimed).length, drops: c.drops.filter(d => !isSubDrop(d)) }))
    .filter(c => c.drops.some(d => !d.claimed && d.required > 0));
}

function renderStats() {
  const camps = activeCamps();
  const live = camps.filter(c => c.active);
  const inProg = live.flatMap(c => c.drops.filter(d => !d.claimed));
  const left = live.filter(c => c.linked && c.mode !== "alerts").flatMap(c => c.drops.filter(d => !d.claimed)).reduce((a, d) => a + Math.max(0, d.required - d.current), 0);
  countClaimed(S.claimed_total || 0);
  countTo("progress", inProg.length);
  countTo("live", live.length);
  countTo("time", left, true);
  drawCards(inProg, live.length, left);
}

/* the normal look's stat cards (layers in web/brand/cards): ring, lanterns and zodiac clock */
let handTurn = 0;
const DIAL_MARKS = [37, 63.8, 90.3, 114.3, 141.2, 179.9, 219.1, 246.6, 269.7, 295.6, 322.9];  // where the marks sit, in degrees (the dial is drawn at an angle)
function drawCards(inProg, liveCount, left) {
  // the ring: one of the dial's 12 marks per drop, full at 12 or more
  const n = Math.min(12, inProg.length), ring = $("#k-progress .k-ring");
  ring.style.setProperty("--p", n === 12 ? 100 : n ? (DIAL_MARKS[n - 1] + 2) / 3.6 : 0);  // + 2 degrees: the mark itself lights up too
  ring.classList.toggle("none", !n);
  $("#k-progress .k-sweep").classList.toggle("on", n > 0);  // the radar sweeps while drops are in progress
  $$("#k-live .k-lantern").forEach((l, i) => l.classList.toggle("on", i < liveCount));
  const want = (left % 60) * 6;  // one turn is an hour, so it winds back to the rat at the top
  handTurn += ((want - handTurn) % 360 + 540) % 360 - 180;  // the short way round, never a full spin
  $("#k-time .k-hand").style.transform = `rotate(${handTurn}deg)`;
  const animal = Math.floor(((want + 15) % 360) / 30);
  $$("#k-time .k-glow").forEach((g, i) => g.classList.toggle("on", i === animal));
  $("#k-time").classList.toggle("idle", left <= 0);
}
// A new claimed drop: a coin falls onto the stack and the number changes as it lands. Only when the
// number goes up while the stack is on screen; not on the first load.
let coinLands = null;
function countClaimed(total) {
  if (coinLands) { coinLands.total = total; return; }  // a coin is falling: it brings the newest number
  const coin = $("#k-claimed .k-coin"), before = counted.claimed;
  const show = before !== undefined && total > before && coin.offsetParent && !pageHidden()
    && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!show) { countTo("claimed", total); return; }
  coinLands = { total };
  coin.classList.remove("drop"); void coin.offsetWidth; coin.classList.add("drop");
  setTimeout(() => { const t = coinLands.total; coinLands = null; countTo("claimed", t); }, 585);
}
$("#k-claimed .k-coin").addEventListener("animationend", e => e.target.classList.remove("drop"));
const counted = {};
function countTo(key, target, isTime) {
  const el = document.querySelector(`[data-count="${key}"]`); if (!el) return;
  const from = counted[key] ?? 0; counted[key] = target;
  const fmt = v => isTime ? (v >= 60 ? `${Math.floor(v / 60)}<small>h</small> ${Math.round(v % 60)}<small>m</small>` : `${Math.round(v)}<small>m</small>`) : Math.round(v).toLocaleString();
  if (from === target) { el.innerHTML = fmt(target); return; }
  const t0 = performance.now(), dur = 700;
  const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.innerHTML = fmt(from + (target - from) * e); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// Twitch ended the miner's login (loginwatch.py), or its updates keep failing: nothing new comes in then.
const loginDead = () => (S.miner_twitch || {}).state === "dead" && S.miner_running;
function renderLoginBanner() {
  const t = S.miner_twitch || {}, ml = S.miner_login || {}, el = $("#login-banner"), dead = loginDead(), failing = t.state === "failing" && S.miner_running;
  el.style.display = dead || failing ? "" : "none";
  if (!dead && !failing) return;
  const busy = ["waiting", "working"].includes(ml.state);
  el.innerHTML = dead ? `<b>Twitch signed the miner out</b>
    <span class="muted">${busy ? "Sign in to Twitch in the window that opened." : "No drops are mined until you sign in again. This happens after you turn on two-factor or change your password."}${ml.state === "error" ? " " + esc(ml.note) : ""}</span>
    ${S.remote ? '<span class="muted">Do this on your PC.</span>' : `<button class="lime sm" data-act="miner-signin" style="margin-left:auto" ${ml.state === "working" ? "disabled" : ""}>Sign in again</button>`}`
    : `<b>The miner can't get updates from Twitch</b>
    <span class="muted">Not since ${esc(when(t.since * 1000))}. It keeps trying by itself. If this lasts, sign the miner in again.</span>
    ${S.remote ? "" : '<button class="sm" data-act="miner-signin" style="margin-left:auto">Sign in again</button>'}`;
}

// "Check again" after linking an account: the miner asks Twitch now instead of within 30 minutes.
let RECHECKING = false;
async function recheckLinks(game) {
  if (RECHECKING) return;
  RECHECKING = true; showRecheck();
  const before = new Set(S.campaigns.filter(c => c.active && !c.linked && ["miner", "muted"].includes(c.mode)).map(c => c.game_name));
  try {
    const r = await api("/api/miner/recheck", {}), left = game ? r.unlinked.filter(g => g === game) : r.unlinked;
    if ($("#p-browse").classList.contains("on") && r.result === "ok") await loadAllDrops();
    const x = game && r.result === "ok" ? ALL.find(d => d.game_name === game) : null, still = x ? x.campaigns.some(c => !c.linked) : left.length > 0;
    const got = game ? [] : [...before].filter(g => !r.unlinked.includes(g));  // relinking one by one: say what worked, not what's left
    const [text, kind] = {
      ok: got.length && still ? [`Linked: ${got.join(", ")}. ${left.length} still to go.`, "ok"]
        : still ? [`Twitch still says ${game || (left.length > 3 ? left.length + " games" : left.join(", "))} ${game || left.length === 1 ? "isn't" : "aren't"} linked. Check that you linked this Twitch account: ${(S.miner_account || {}).user || "?"}.`, "bad"]
                : [`${game ? game + " is" : "Your games are"} linked.${x && !["miner", "muted"].includes(x.mode) ? "" : " Mining starts by itself."}`, "ok"],
      dead: ["Twitch signed the miner out. Sign in again under Drops, then your links show up.", "bad"],
      failed: ["The miner couldn't get an answer from Twitch. Try again in a few minutes.", "bad"],
      paused: ["The miner is paused right now. It checks by itself when it carries on.", ""],
      slow: ["Twitch is slow to answer. The list updates by itself in a few minutes.", ""],
      busy: ["Already checking.", ""] }[r.result];
    toast(text, kind);
  } catch (e) { toast(e.message, "bad"); }
  RECHECKING = false; showRecheck(); refresh();
}
function showRecheck() { $$("[data-recheck]").forEach(b => { b.disabled = RECHECKING; b.textContent = RECHECKING ? "Checking…" : "Check again"; }); }
const recheckBtn = game => `<button class="sm" style="white-space:nowrap" data-recheck="${esc(game)}" title="Linked it just now? Ask Twitch again" ${RECHECKING ? "disabled" : ""}>${RECHECKING ? "Checking…" : "Check again"}</button>`;

// Games you want mined whose game account isn't linked on Twitch: Twitch won't count watch time
// for them, so the miner skips them. Make that impossible to miss, with a link button each.
function renderLinkBanner(camps) {
  const need = new Map();
  for (const c of camps) if (c.active && !c.linked && ["miner", "muted"].includes(c.mode) && !need.has(c.game_name))
    need.set(c.game_name, c.link_url || "https://www.twitch.tv/drops/campaigns");
  const el = $("#link-banner"), lost = (S.links_lost || {}).games || [];
  const show = (need.size || lost.length) && !loginDead();  // signed out: what Twitch said about links is old news
  el.style.display = show ? "" : "none";
  if (!show) return;
  if (lost.length) return renderLostLinks(el, lost, need);
  el.innerHTML = `<b>${need.size} game${need.size === 1 ? " can't" : "s can't"} mine yet</b>
    <span class="muted">Link your game account on Twitch first: Twitch doesn't count watch time until you do. Loot Radar sees a new link within half an hour, or straight away with Check again.</span>
    <div class="links" style="margin-left:auto">${[...need].map(([g, url]) =>
      `<a href="${esc(url)}" target="_blank"><button class="sm">Link ${esc(g)}</button></a>`).join("")}${recheckBtn("")}</div>`;
}

// Many links gone at once (linkwatch.py): Twitch did that, not you. Say so once, the urgent games first.
function renderLostLinks(el, lost, need) {
  const first = lost.filter(g => g.todo), names = new Set(lost.map(g => g.name)), rest = lost.filter(g => !g.todo).map(g => g.name);
  for (const [name, url] of need) if (!names.has(name)) first.push({ name, url });
  const day = iso => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  el.innerHTML = `<b>Twitch dropped your links to ${lost.length} game${lost.length === 1 ? "" : "s"}</b>
    <span class="muted">This can happen after you change your Twitch password. ${first.length ? `Link ${first.length === 1 ? "this one" : "these"} again to keep earning drops${first.length > 1 ? ", the one that ends soonest is first" : ""}.` : "Nothing urgent: you have no drops left to earn there right now."}
    Does a game say it's still linked? Unlink it there, then link it again.</span>
    <div class="links">${first.map(g => `<a href="${esc(g.url || "https://www.twitch.tv/drops/campaigns")}" target="_blank"><button class="sm">Link ${esc(g.name)}${g.ends ? ` <span class="faint">until ${esc(day(g.ends))}</span>` : ""}</button></a>`).join("")}
      ${recheckBtn("")}<button class="sm" data-act="links-ok" title="Hide this message">Got it</button></div>
    ${rest.length ? `<span class="faint" style="flex-basis:100%"><b>Can wait until their next drops:</b> ${rest.map(esc).join(", ")}</span>` : ""}`;
}

function renderRunning() {
  const camps = activeCamps();
  renderLinkBanner(camps);
  const groups = new Map();
  for (const c of camps) { if (!groups.has(c.game_name)) groups.set(c.game_name, []); groups.get(c.game_name).push(c); }
  let list = [...groups.entries()].map(([name, cs]) => {
    const drops = cs.flatMap(c => c.drops);
    const req = drops.reduce((a, d) => a + d.required, 0), cur = drops.reduce((a, d) => a + (d.claimed ? d.required : Math.min(d.current, d.required)), 0);
    const active = cs.some(c => c.active), ends = cs.filter(c => c.active).map(c => c.ends_at).sort()[0] || cs.map(c => c.ends_at).sort()[0];
    const starts = cs.map(c => c.starts_at).sort()[0];
    return { name, cs, active, ends, starts, pct: req ? Math.round(cur / req * 100) : 0, claimed: drops.filter(d => d.claimed).length, total: drops.length,
             linked: cs.every(c => c.linked), link: (cs.find(c => !c.linked) || {}).link_url, mode: cs[0].mode, art: cs[0].box_art, left: drops.filter(d => !d.claimed).length,
             appid: cs[0].appid };
  });
  const prio = S.settings.priority || [], rank = new Map(prio.map((k, i) => [k, i]));
  list.sort((a, b) => ((rank.has(a.appid) ? rank.get(a.appid) : 1e6) - (rank.has(b.appid) ? rank.get(b.appid) : 1e6))
    || (b.active - a.active) || String(a.ends).localeCompare(String(b.ends)));
  list.forEach((g, i) => g.pos = i + 1);
  RUN_ORDER = list.map(g => g.appid); RUN_NAMES = list.map(g => g.name);
  // queued games with no campaign right now (like the miner's "waiting for campaign"), A to Z, folded away
  const running = new Set(list.map(g => g.appid)), byKey = Object.fromEntries(S.games.map(x => [x.appid, x]));
  const waiting = prio.filter(k => !running.has(k) && byKey[k] && ["miner", "muted"].includes(byKey[k].mode)).map(k => byKey[k].name)
    .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base", numeric: true }));
  const wsig = JSON.stringify(waiting);
  if (wsig !== waitSig) {
    waitSig = wsig;
    $("#waiting").style.display = waiting.length ? "" : "none";
    $("#waiting").innerHTML = `<button class="wtoggle" data-wtoggle aria-expanded="${WAIT_OPEN}">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5l7 7-7 7"/></svg>
        <span><b>${waiting.length}</b> game${waiting.length === 1 ? "" : "s"} waiting for a campaign</span>
        <span class="hint">They join the queue by themselves when one starts</span></button>
      <div class="wgrid">${waiting.map(n => `<span class="chip" title="${esc(n)}">${esc(n)}</span>`).join("")}</div>`;
  }
  $("#waiting").classList.toggle("open", WAIT_OPEN);
  $("#s-auto-sort").checked = !!S.settings.priority_auto_sort;
  const totalGames = list.length;
  if (rfilter === "live") list = list.filter(g => g.active);
  if (rfilter === "soon") list = list.filter(g => !g.active);
  $("#run-sub").textContent = totalGames ? `${totalGames} game${totalGames === 1 ? "" : "s"}, ${list.reduce((a, g) => a + g.left, 0)} drops to go` : "";
  $("#btn-expand").textContent = list.length && list.every(g => OPEN.has(g.name)) ? "Collapse all" : "Expand all";
  const W = (NOW && NOW.waits) || {}, mining = NOW && NOW.drop ? NOW.drop.game_name : (S.muted && S.muted.state === "watching" ? S.muted.game : "");
  const sig = JSON.stringify([rfilter, [...OPEN], list.map(g => [g.name, g.pos, g.pct, g.claimed, g.active, g.linked, g.cs.map(c => c.drops.map(d => [d.current, d.claimed]))]), S.muted && S.muted.channel, W, mining]);
  if (sig === runSig) return; runSig = sig;
  if (!list.length) {
    const watched = S.games.filter(x => x.mode !== "off").length;
    $("#running").innerHTML = `<div class="empty">${S.miner_status !== "ok" ? "Start the drop miner to see your drop campaigns." : !watched ? 'No games picked yet, so the miner mines any drop your linked accounts can get (see <b>Now mining</b> above). To choose what it mines, pick games in <a href="#/drops/browse">Browse</a> or <a href="#/drops/games">My games</a>.' : totalGames ? "Nothing in this filter." : "No running drops for your games right now. You'll get a Discord ping when one starts."}</div>`;
    return;
  }
  $("#running").innerHTML = list.map((g, i) => {
    const w = g.linked && g.active ? W[g.name] : null, isMining = g.linked && g.active && mining === g.name;
    const status = !g.linked ? `<a class="tag bad" href="${esc(g.link || "https://www.twitch.tv/drops/campaigns")}" target="_blank" onclick="event.stopPropagation()">Link account</a>`
      : isMining ? `<span class="tag live">Mining now</span>`
      : w ? `<span class="tag ${w.code === "starting" ? "live" : ""}">${esc(WAIT_TAG[w.code] || "Waiting")}</span>`
      : g.active ? `<span class="tag live">Live</span>` : `<span class="tag soon">Starts ${esc(until(g.starts))}</span>`;
    const twUrl = (g.cs.find(c => c.active && c.campaign_url) || g.cs.find(c => c.campaign_url) || {}).campaign_url || "https://www.twitch.tv/drops/campaigns";
    const chLinks = w && w.channels && w.channels.length
      ? channelLinks(g.name, w)
      :`<a href="https://www.twitch.tv/directory/category/${esc(slug(g.name))}" target="_blank">All ${esc(g.name)} streams ↗</a>`;
    const body = g.cs.map(c => {
      const pending = c.drops.filter(d => !d.claimed);
      const nextIdx = pending.findIndex(d => d.current < d.required);
      const nextNote = w && c.active ? (w.code === "offline" || w.code === "no_streams" ? "Up next · waiting for a live stream" : w.code === "queued" ? "Up next · waiting its turn" : "Up next") : "Up next";
      return `<div class="camp"><div class="ch"><b>${esc(c.name)}</b>
          ${c.active ? '<span class="tag live">Live</span>' : `<span class="tag soon">Starts ${esc(when(c.starts_at))}</span>`}
          <span class="faint">Ends ${esc(when(c.ends_at))}, ${c.drops.filter(d => d.claimed).length} of ${c.drops.length} claimed${c.subDrops ? `, ${c.subDrops} sub drop${c.subDrops === 1 ? "" : "s"} (see Sub-only drops)` : ""}</span>
          ${c.active && c.linked ? `<button class="sm push" data-watch="${esc(c.game_name)}">Watch muted</button>` : ""}</div>
        <div class="clinks">${c.campaign_url ? `<a href="${esc(c.campaign_url)}" target="_blank">Campaign on Twitch ↗</a>` : ""}${chLinks}</div>
        ${pending.map((d, k) => {
          const p = d.required ? Math.min(100, Math.round(d.current / d.required * 100)) : 0;
          return `<div class="drop ${k === nextIdx ? "next" : ""}">${img(d.image, "art sq")}
            <div><b>${esc(d.name)}</b><div class="faint">${!c.linked ? (k === nextIdx ? '<span class="bad">Waiting for you to link your account</span>' : "Waiting for account link") : NOW && NOW.drop && NOW.drop.drop_id === d.id ? '<span class="gold">Mining now</span>' : k === nextIdx ? (isMining ? "Up next" : nextNote) : "Queued"}</div></div>
            <div class="bar"><b style="width:${p}%"></b></div>
            <div class="faint end">${hm(d.current)} / ${hm(d.required)}</div></div>`;
        }).join("")}</div>`;
    }).join("");
    return `<div class="game ${OPEN.has(g.name) ? "open" : ""}" data-game="${esc(g.name)}" data-key="${esc(g.appid)}">
      <div class="grow" draggable="true">
        <span class="no" title="Drag to change the mining order"><svg width="10" height="16" viewBox="0 0 10 16" fill="currentColor"><circle cx="2" cy="3" r="1.5"/><circle cx="8" cy="3" r="1.5"/><circle cx="2" cy="8" r="1.5"/><circle cx="8" cy="8" r="1.5"/><circle cx="2" cy="13" r="1.5"/><circle cx="8" cy="13" r="1.5"/></svg>#${g.pos}</span>
        ${img(boxArt(g.art, 108, 144), "art")}
        <div class="nm"><b>${esc(g.name)}</b>
          <small>${g.cs.length} campaign${g.cs.length === 1 ? "" : "s"}, ${g.left} drop${g.left === 1 ? "" : "s"} left, <i>${MODE_LABEL[g.mode]}</i></small>
          ${!g.linked ? '<small class="bad">Skipped until you link your account</small>' : ""}
          ${w ? `<small class="why" title="${esc(waitText(w))}">${esc(waitText(w))}</small>` : ""}</div>
        <div class="pg"><div class="bar"><b style="width:${g.pct}%"></b></div><small>${g.claimed} of ${g.total} claimed, ${g.pct}%</small></div>
        <div class="st">${status}</div>
        <small class="e">${g.active ? "Ends in " + esc(until(g.ends)) : "Starts in " + esc(until(g.starts))}</small>
        <div class="acts">
          <button class="ic" data-move="-1" title="Mine this earlier" aria-label="Mine ${esc(g.name)} earlier" ${g.pos === 1 ? "disabled" : ""}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8"><path d="M12 20V5M5 12l7-7 7 7"/></svg></button>
          <button class="ic" data-move="1" title="Mine this later" aria-label="Mine ${esc(g.name)} later" ${g.pos === RUN_ORDER.length ? "disabled" : ""}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8"><path d="M12 4v15M5 12l7 7 7-7"/></svg></button>
          <a class="btn" href="${esc(twUrl)}" target="_blank" title="Open this drop campaign on Twitch">Twitch</a>
          <button class="more" aria-expanded="${OPEN.has(g.name)}"><span class="o">Rewards</span><span class="c">Close</span></button>
        </div>
      </div>
      <div class="gbody">${body}</div>
    </div>`;
  }).join("");
}

let RUN_ORDER = [], RUN_NAMES = [], waitSig = "", WAIT_OPEN = !!store("lr-waiting-open");
const CH_INLINE = 3;  // more streamers than this: a count, and the list behind a toggle
let CH_OPEN = new Set(store("lr-chlist-open") || []);
function channelLinks(game, w) {
  const away = new Set(w.elsewhere || []);
  const list = [...w.channels].sort((a, b) => away.has(b.name) - away.has(a.name));  // live elsewhere first
  const link = ch => `<a href="https://www.twitch.tv/${esc(ch.login)}" target="_blank">${esc(ch.name)} ↗</a>${away.has(ch.name) ? ' <span class="tag soon">live, other game</span>' : ""}`;
  if (list.length <= CH_INLINE) return `<span>Channels it counts on: ${list.map(link).join(" ")}</span>`;
  const open = CH_OPEN.has(game);
  return `<a href="#" class="chtoggle" data-chlist="${esc(game)}" aria-expanded="${open}">Streamers it counts on (${list.length}) ${open ? "▴" : "▾"}</a>
    <div class="chlist" ${open ? "" : "hidden"}>${list.map(ch => `<span>${link(ch)}</span>`).join("")}</div>`;
}
// Why a running game isn't being mined right now (worked out by the server, see waits.py)
const WAIT_TAG = { offline: "Channels offline", no_streams: "No live stream", queued: "Queued", starting: "Starting", paused: "Paused" };
function orList(a) { return a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " or " + a[a.length - 1]; }
function waitText(w) {
  if (!w) return "";
  if (w.code === "offline") {
    const n = (w.channels || []).map(c => c.name), last = w.last_live ? ` (last live ${ago(Date.parse(w.last_live) / 1000)})` : "";
    const away = w.elsewhere || [], many = n.length > CH_INLINE;
    // a long list of streamers is summed up here; the game's opened card lists them all
    const who = many ? `${n.length} specific streamers` : orList(n);
    const awayWho = !many || away.length <= 2 ? orList(away) : `${away.length} of them`;
    if (away.length) return `Only counts on ${who} while ${many ? "they stream" : "streaming"} this game; ${awayWho} ${away.length === 1 ? "is" : "are"} live with another game right now.`;
    return `Only counts on ${who}, ${n.length === 1 ? "which is" : n.length === 2 ? "both" : "all"} offline${last}.`;
  }
  return { no_streams: "Nobody is streaming it with drops on right now.",
    queued: `Has live streams; waiting its turn after ${w.behind || "the game being mined"}.`,
    starting: "Live streams found; the miner should start on it within a few minutes.",
    paused: "The miner is paused." }[w.code] || "";
}
async function applyRunOrder(newRun) {
  // put the running games' new order into the full priority list, keeping everyone else's place
  const full = [...(S.settings.priority || [])];
  newRun.forEach(k => { if (!full.includes(k)) full.push(k); });
  const set = new Set(newRun), slots = full.map((k, i) => set.has(k) ? i : -1).filter(i => i >= 0);
  slots.forEach((slot, j) => full[slot] = newRun[j]);
  S.settings.priority = full; S.settings.priority_auto_sort = false; runSig = ""; renderRunning();
  try { await api("/api/priority", { order: full }); toast("Mining order saved.", "ok"); }
  catch (e) { toast(e.message, "bad"); refresh(); }
}
function moveGame(key, delta) {
  const o = [...RUN_ORDER], i = o.indexOf(key), j = i + delta;
  if (i < 0 || j < 0 || j >= o.length) return;
  [o[i], o[j]] = [o[j], o[i]]; applyRunOrder(o);
}
// drag and drop
let DRAG = null;
document.addEventListener("dragstart", e => {
  const g = e.target.closest && e.target.closest(".game"); if (!g) return;
  DRAG = g.dataset.key; g.classList.add("dragging"); e.dataTransfer.effectAllowed = "move";
  try { e.dataTransfer.setData("text/plain", DRAG); } catch {}
});
document.addEventListener("dragover", e => {
  const g = e.target.closest && e.target.closest(".game"); if (!g || !DRAG) return;
  e.preventDefault(); const r = g.getBoundingClientRect(), below = e.clientY > r.top + r.height / 2;
  $$(".game").forEach(x => x.classList.remove("drop-above", "drop-below"));
  if (g.dataset.key !== DRAG) g.classList.add(below ? "drop-below" : "drop-above");
});
document.addEventListener("drop", e => {
  const g = e.target.closest && e.target.closest(".game"); if (!g || !DRAG) return;
  e.preventDefault(); const below = g.classList.contains("drop-below");
  const o = RUN_ORDER.filter(k => k !== DRAG), at = o.indexOf(g.dataset.key);
  if (at >= 0 && g.dataset.key !== DRAG) { o.splice(below ? at + 1 : at, 0, DRAG); applyRunOrder(o); }
});
document.addEventListener("dragend", () => { DRAG = null; $$(".game").forEach(x => x.classList.remove("dragging", "drop-above", "drop-below")); });

let subsSig = "";
function renderSubs() {
  const rows = S.campaigns.flatMap(c => c.drops.filter(d => isSubDrop(d) && !d.claimed).map(d => ({ d, c })))
    .sort((a, b) => String(a.c.ends_at).localeCompare(String(b.c.ends_at)));
  $("#subs-panel").style.display = rows.length ? "" : "none";
  $("#subs-sub").textContent = rows.length ? `${rows.length} drop${rows.length === 1 ? "" : "s"}.` : "";
  const sig = JSON.stringify([rows.map(r => [r.d.id, r.c.active]), [...SUBS_OPEN], STREAMS_V]) + Math.floor(nowS() / 600);
  if (sig === subsSig) return; subsSig = sig;
  $("#subs").innerHTML = rows.map(({ d, c }) => { const open = SUBS_OPEN.has(d.id); return `
    <div class="it sb">${img(d.image || boxArt(c.box_art, 92, 92), "art sq", d.name)}
      <div class="nm"><b>${esc(d.name)}</b><small>${esc(c.game_name)}, ${esc(c.name)}</small></div>
      <div class="st"><span class="tag">Needs ${d.subs} sub${d.subs === 1 ? "" : "s"}</span></div>
      <small class="e">${c.active ? "Ends in " + esc(until(c.ends_at)) : "Starts " + esc(when(c.starts_at))}</small>
      <div class="acts"><button data-streams="${esc(d.id)}" data-game-name="${esc(c.game_name)}" aria-expanded="${open}">${open ? "Hide streamers" : "Streamers"}</button></div>
      ${open ? `<div class="streams">${streamsHTML(c)}</div>` : ""}
    </div>`; }).join("");
}

// Live drops streamers per game, loaded when you open a sub drop's list (Twitch, cached 3 min server-side).
const SUBS_OPEN = new Set(), STREAMS = {};
let STREAMS_V = 0;
function streamsHTML(c) {
  const s = STREAMS[c.game_name];
  const links = `<div class="shead"><span>Live channels with drops for ${esc(c.game_name)}, most viewers first. Subscribing to one should earn this drop.</span>
    ${c.campaign_url ? `<a href="${esc(c.campaign_url)}" target="_blank">Campaign page on Twitch (lists the channels taking part)</a>` : ""}
    <a href="https://www.twitch.tv/directory/category/${esc(slug(c.game_name))}" target="_blank">All ${esc(c.game_name)} streams</a></div>`;
  if (!s || s.loading) return links + `<div class="faint" style="padding:6px 0">Loading streamers…</div>`;
  if (s.error) return links + `<div class="faint" style="padding:6px 0">${esc(s.error)}</div>`;
  if (!s.list.length) return links + `<div class="faint" style="padding:6px 0">Nobody is streaming ${esc(c.game_name)} with drops right now. Try again later or check the campaign page.</div>`;
  const shown = s.all ? s.list : s.list.slice(0, 12);
  const more = s.list.length > shown.length ? `<button class="sm" data-streams-all="${esc(c.game_name)}">Show all ${s.list.length}</button>` : "";
  return links + `<div class="sgrid">${shown.map(x => `
    <div class="scard">${img(x.avatar, "av", x.name)}
      <div class="nm"><b>${esc(x.name)}</b> <span class="faint">${Number(x.viewers).toLocaleString()} watching</span>
        <div class="faint t" title="${esc(x.title)}">${esc(x.title)}</div></div>
      <div class="acts"><a class="btn sm" href="https://www.twitch.tv/${esc(x.login)}" target="_blank">Watch</a>
        <a class="btn sm" href="https://www.twitch.tv/subs/${esc(x.login)}" target="_blank" title="Opens Twitch's subscribe page for ${esc(x.name)}">Subscribe</a></div>
    </div>`).join("")}</div>${more}`;
}
function slug(name) { return String(name).toLowerCase().replace(/'/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, ""); }
async function toggleStreams(id, game) {
  if (SUBS_OPEN.has(id)) { SUBS_OPEN.delete(id); subsSig = ""; renderSubs(); return; }
  SUBS_OPEN.add(id);
  const s = STREAMS[game];
  if (!s || s.error || nowS() - s.at > 180) {
    STREAMS[game] = { loading: true, list: [], at: nowS() }; STREAMS_V++; renderSubs();
    try { const r = await api(`/api/streamers?game=${encodeURIComponent(game)}`); STREAMS[game] = { list: r.streamers, at: nowS() }; }
    catch (e) { STREAMS[game] = { error: e.message, list: [], at: nowS() }; }
    STREAMS_V++;
  }
  subsSig = ""; renderSubs();
}

/* Completed drops, one row per game: the game with the newest reward on top, its rewards newest first.
   Rows start closed; the ones you open are remembered in this browser. */
let DONE_OPEN = new Set(store("lr-done-open") || []);
function doneGroups(done) {
  const by = new Map();
  done.forEach(d => { const g = d.game_name || "Other"; if (!by.has(g)) by.set(g, []); by.get(g).push(d); });
  const groups = [...by].map(([game, list]) => {
    list.sort((a, b) => (b.ts || 0) - (a.ts || 0));
    return { game, list, latest: list[0].ts || 0 };
  });
  return groups.sort((a, b) => b.latest - a.latest || a.game.localeCompare(b.game));
}
function doneExpandLabel() {
  const all = $$(".dgame"); $("#btn-done-expand").textContent = all.length && all.every(g => g.classList.contains("open")) ? "Collapse all" : "Expand all";
}
function renderCompleted() {
  const done = S.completed || [];
  const groups = doneGroups(done);
  $("#done-sub").textContent = done.length ? `${done.length} reward${done.length === 1 ? "" : "s"} from ${groups.length} game${groups.length === 1 ? "" : "s"}` : "";
  $("#btn-clear-all").disabled = $("#btn-clear-old").disabled = !done.length;
  $("#btn-done-expand").style.display = groups.length > 1 ? "" : "none";
  const sig = JSON.stringify(done.map(d => d.id)) + Math.floor(nowS() / 60);
  if (sig === doneSig) return; doneSig = sig;
  const check = `<span class="check"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5L20 7"/></svg></span>`;
  $("#completed").innerHTML = done.length ? groups.map(g => {
    const open = DONE_OPEN.has(g.game), first = g.list[0];
    return `<div class="dgame${open ? " open" : ""}" data-done-game="${esc(g.game)}">
      <button class="dhead" data-done-toggle aria-expanded="${open}">
        ${img(boxArt(first.box_art, 108, 144) || first.image, "art", g.game)}
        <span class="nm"><b>${esc(g.game)}</b><small>Latest: ${esc(first.reward)}, ${esc(ago(g.latest))}</small></span>
        <span class="tag">${g.list.length} reward${g.list.length === 1 ? "" : "s"}</span>
        <span class="more cut"><span class="o">Rewards</span><span class="c">Close</span></span>
      </button>
      <div class="done-grid">${g.list.map(d => `
        <div class="done">${img(d.image || boxArt(d.box_art, 92, 92), "art sq", d.reward)}
          <div style="min-width:0"><b>${esc(d.reward)}</b><div class="faint">${esc(ago(d.ts))}</div></div>${check}
        </div>`).join("")}</div>
    </div>`;
  }).join("")
    : `<div class="empty">Claimed rewards show up here. Clear them whenever you like.</div>`;
  doneExpandLabel();
}

function renderMuted() {
  const m = S.muted || {};
  let html = "";
  if (m.state === "watching") html = `<span class="tag live">Watching</span> <b>${esc(m.channel)}</b> for ${esc(m.game)} <a href="https://www.twitch.tv/${esc(m.channel)}" target="_blank">open</a>`;
  else if (m.state === "waiting") html = `<span class="tag soon">Waiting</span> ${esc(m.note)}. It checks again every 10 minutes.`;
  else if (m.state === "needs_login") html = `<span class="tag warn">Sign in</span> A Loot Radar ${esc(m.browser || "browser")} window opened. Sign in to Twitch there once; it remembers you after that.`;
  else if (m.state === "paused") html = `<span class="tag warn">Paused</span> You closed the muted window. <button class="sm" data-act="muted-resume">Resume muted mode</button>`;
  else if (m.state === "error") html = `<span class="tag warn">Error</span> ${esc(m.note)}`;
  else if (m.state === "off") html = `<span class="muted">Disabled.</span>`;
  else html = `<span class="muted">Idle. Set a game to <b>Muted</b> and it starts automatically when that game has live drops, or press <b>Watch muted</b> on a running drop.</span>`;
  if (S.muted_manual || ["watching", "waiting", "needs_login", "error"].includes(m.state)) html += ` <button class="sm" data-act="muted-stop">Stop</button>`;
  $("#muted-box").innerHTML = html;
}

/* ---------------- library */
function renderGames() {
  if (document.activeElement && document.activeElement.classList.contains("tw")) return;
  const q = $("#q").value.trim().toLowerCase();
  let g = S.games.filter(x => !q || x.name.toLowerCase().includes(q));
  const srcOf = x => x.appid.startsWith("tw:") ? "twitch" : /^\d+$/.test(x.appid) ? "steam" : (x.source || x.appid.split(":")[0]);
  if (filter === "played") g = g.filter(x => x.playtime_min >= 60 || x.mode !== "off" || !["steam", "twitch"].includes(srcOf(x)));
  if (filter === "watched") g = g.filter(x => x.mode !== "off");
  if (filter === "other") g = g.filter(x => !["steam", "twitch"].includes(srcOf(x)));
  const others = S.games.filter(x => !/^\d+$/.test(x.appid) && !x.appid.startsWith("tw:")).length;
  $("#games-count").innerHTML = `<b>${S.games.filter(x => x.mode !== "off").length}</b> watched, <b>${S.games.length - others - S.games.filter(x => x.appid.startsWith("tw:")).length}</b> on Steam, <b>${others}</b> from other launchers`;
  const sig = JSON.stringify([q, filter, g.map(x => [x.appid, x.mode, x.twitch_name, x.playtime_min])]);
  if (sig === gamesSig) return; gamesSig = sig;
  if (!S.games.length) { $("#games").innerHTML = `<div class="empty">Connect Steam in <a href="#/settings">Settings</a> to load your library.</div>`; return; }
  if (!g.length) { $("#games").innerHTML = `<div class="empty">No games match.</div>`; return; }
  $("#games").innerHTML = g.map((x, i) => {
    const src = srcOf(x), tw = src === "twitch", steam = src === "steam", where = STORE[src] || src;
    const facts = [tw ? "Only on Twitch" : where, steam || x.playtime_min ? hours(x.playtime_min) : tw || x.removed || x.installed === false ? "" : "installed",
      x.last_played ? "last played " + new Date(x.last_played * 1000).toLocaleDateString() : ""].filter(Boolean).join(", ");
    return `<div class="it lib" data-appid="${esc(x.appid)}"><span class="nr">${i + 1}</span>
      ${tw ? `<span class="cap">${img(boxArt(x.box_art, 108, 144), "")}</span>` : steam ? `<span class="cap">${img(`https://cdn.cloudflare.steamstatic.com/steam/apps/${x.appid}/capsule_184x69.jpg`, "")}</span>` : `<span class="tile">${esc(where)}</span>`}
      <div class="nm"><b>${esc(x.name)}</b><small>${esc(facts)}</small>${!steam && !tw && x.removed ? '<small class="bad">Not installed any more</small>' : !steam && !tw && x.installed === false ? `<small>${src === "xbox" ? "Played on Xbox" : "Owned"}, not installed (GOG Galaxy)</small>` : ""}</div>
      ${tw ? "<span></span>" : `<input class="tw" value="${esc(x.twitch_name || "")}" placeholder="Same name on Twitch" title="Is the game called something else on Twitch? Type that name here." aria-label="Twitch name of ${esc(x.name)}">`}
      <div class="seg cut">${modeButtons(x.mode)}</div></div>`;
  }).join("");
}
const modeButtons = mode => ["off", "alerts", "miner", "muted"].map(m => `<button data-m="${m}" class="${mode === m ? "on" : ""}" aria-pressed="${mode === m}">${MODE_LABEL[m]}</button>`).join("");

/* ---------------- browse */
async function loadAllDrops() {
  try { const r = await api("/api/twitch-drops"); ALL = r.games; allErr = ""; }
  catch (e) { allErr = e.message; }
  allSig = ""; renderAllDrops();
}
function renderAllDrops() {
  const el = $("#alldrops");
  if (allErr && !ALL) { el.innerHTML = `<div class="empty">${esc(allErr)}</div>`; $("#dcount").textContent = "Miner offline"; return; }
  if (!ALL) return;
  const q = $("#dq").value.trim().toLowerCase();
  let g = ALL.filter(x => !q || x.game_name.toLowerCase().includes(q) || (x.owned || "").toLowerCase().includes(q)
    || x.campaigns.some(c => (c.name || "").toLowerCase().includes(q) || c.rewards.some(r => (r || "").toLowerCase().includes(q))));
  if (dfilter === "live") g = g.filter(x => x.active);
  if (dfilter === "mine") g = g.filter(x => x.mode !== "off");
  if (dfilter === "new") g = g.filter(x => x.mode === "off");
  if (dfilter === "lib") g = g.filter(x => x.owned);
  $("#dcount").innerHTML = `<b>${g.length}</b> of ${ALL.length} games`;
  const sig = JSON.stringify([q, dfilter, g.map(x => [x.game_name, x.mode])]);
  if (sig === allSig) return; allSig = sig;
  if (!g.length) { el.innerHTML = `<div class="empty">Nothing matches. If the game has drops but isn't listed, type its exact Twitch name and press Add.</div>`; return; }
  const same = (a, b) => a.toLowerCase().replace(/[^a-z0-9]/g, "") === b.toLowerCase().replace(/[^a-z0-9]/g, "");
  el.innerHTML = g.map((x, i) => {
    const linked = x.campaigns.every(c => c.linked);
    const link = (x.campaigns.find(c => !c.linked) || {}).link_url || "https://www.twitch.tv/drops/campaigns";
    const camps = x.campaigns.map(c => `<div class="cp"><b>${esc(c.name)}</b>
        ${c.active ? '<span class="tag live">Live</span>' : `<span class="tag">Starts ${esc(when(c.starts_at))}</span>`}
        ${c.sub_only ? '<span class="tag" title="Every drop here needs a paid sub to a streamer; Loot Radar never mines these">Sub only</span>' : ""}
        <small>Ends ${esc(when(c.ends_at))}${c.total_drops ? `, ${c.claimed_drops || 0} of ${c.total_drops} claimed` : ""}</small>
        <small>${c.rewards.slice(0, 6).map(esc).join(", ")}${c.rewards.length > 6 ? ` and ${c.rewards.length - 6} more` : ""}</small></div>`).join("");
    const owned = !x.owned ? "" : `<small>${x.source === "steam" ? "On Steam" : (x.installed !== false ? "Installed, " : x.source === "xbox" ? "Played on " : "Owned, ") + esc(STORE[x.source] || x.source)}${!same(x.owned, x.game_name) ? ` as ${esc(x.owned)}` : ""}</small>`;
    return `<div class="it all" data-appid="${esc(x.appid || "")}" data-game="${esc(x.game_name)}" data-art="${esc(x.box_art)}"><span class="nr">${i + 1}</span>
      ${img(boxArt(x.box_art, 108, 144), "art")}
      <div class="nm"><b>${esc(x.game_name)}</b>${owned}</div>
      <div class="cps">${camps}</div>
      <div class="st">${linked ? `<span class="tag">${x.campaigns.every(c => c.no_link) ? "No link needed" : "Linked"}</span>` : `<a class="tag bad" href="${esc(link)}" target="_blank">Link account</a>${recheckBtn(x.game_name)}`}</div>
      <div class="seg cut" data-src="all">${modeButtons(x.mode)}</div></div>`;
  }).join("");
}

/* ---------------- system logs + settings */
let logFilter = "all";
function renderLog() {
  $$("[data-logf]").forEach(b => b.classList.toggle("on", b.dataset.logf === logFilter));
  $("#log").innerHTML = S.log.filter(l => logFilter === "all" || l.level === "warn" || l.level === "error").map(l => `<div class="${l.level}"><time>${new Date(l.ts * 1000).toLocaleString(undefined, {day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"})}</time><span>${esc(l.msg)}</span></div>`).join("") || `<div>Nothing yet.</div>`;
}
function renderMinerCard(mOk, mem, memTxt) {
  const bi = S.miner_builtin, job = S.miner_job || {}, busy = ["downloading", "installing"].includes(job.state);
  const upd = (S.updates || {}).miner || {};
  let sum;
  if (bi) sum = `<span class="tag ${mOk ? "good" : S.miner_running ? "soon" : "warn"}">${mOk ? "Running" : S.miner_running ? "Starting…" : "Stopped"}</span> <span class="faint">Built-in miner v${esc(bi.version || "?")}${mOk && mem ? " · using " + memTxt.slice(3) : ""}</span>`;
  else if (S.miner_running) sum = `<span class="tag ok">Your own copy</span> <span class="faint">Install the built-in miner to get one-click updates. Your Twitch login carries over.</span>`;
  else sum = `<span class="tag warn">Not installed</span> <span class="faint">One click: Loot Radar downloads it from the miner's official GitHub.</span>`;
  $("#miner-summary").innerHTML = sum;
  // Which Twitch account the miner uses, so nobody has to open the miner to check.
  const acc = S.miner_account || {}, accEl = $("#miner-account"), loginBtn = $("#btn-miner-login");
  const signedIn = acc.state === "in";
  accEl.style.display = acc.state && acc.state !== "stopped" ? "" : "none";
  accEl.innerHTML = signedIn
    ? `<span class="tag good">Signed in</span> <span class="faint">Twitch account:</span> <b>${esc(acc.user)}</b>`
    : acc.state === "out"
      ? `<span class="tag warn">Not signed in</span> <span class="faint">Press <b>Log the miner in to Twitch</b> below.${loginDead() ? " Twitch signed it out." : acc.status ? " (Miner says: " + esc(acc.status) + ")" : ""}</span>`
      : `<span class="tag soon">Twitch login unknown</span> <span class="faint">${esc(acc.status || "Checking…")}</span>`;
  $("#sum-miner").textContent = mOk ? `Running${signedIn ? `, signed in as ${acc.user}` : acc.state === "out" ? ", not signed in to Twitch" : ""}` : bi ? (S.miner_running ? "Starting…" : "Stopped") : S.miner_running ? "Your own copy is running" : "Not installed. Collects Twitch drops for you";
  loginBtn.textContent = signedIn ? "Switch Twitch account" : "Log the miner in to Twitch";
  loginBtn.classList.toggle("lime", !signedIn);
  const md = $("#c-miner"); md.title = (md.title ? md.title + "\n" : "") + (signedIn ? "Twitch: " + acc.user : "Twitch: not signed in");
  const acts = [];
  if (!bi) acts.push(`<button class="lime" data-act="miner-install" ${busy ? "disabled" : ""}>Install miner</button>`);
  else {
    if (upd.available) acts.push(`<button class="lime" data-act="miner-install" ${busy ? "disabled" : ""}>Update to v${esc(upd.latest)}</button>`);
    acts.push(S.miner_running ? `<button data-act="miner-stop" ${busy ? "disabled" : ""}>Stop</button>` : `<button data-act="miner-start" ${busy ? "disabled" : ""}>Start</button>`);
    if (S.miner_running) acts.push(`<button class="ghost" data-act="miner-restart" ${busy ? "disabled" : ""}>Restart</button>`);
  }
  $("#miner-actions").innerHTML = acts.join("");
  const jb = $("#miner-job");
  if (job.state && job.state !== "idle") {
    jb.style.display = "";
    jb.innerHTML = busy ? `<div class="bar"><b style="width:${job.pct || 3}%"></b></div>${esc(job.note)}` : (job.state === "error" ? `<span class="bad">${esc(job.note)}</span>` : esc(job.note));
  } else jb.style.display = "none";
}

const SHARE_URL = "https://github.com/Winyshadow/loot-radar/releases/latest";
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
  // fallback (the phone page over plain http has no clipboard API)
  const t = document.createElement("textarea"); t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.appendChild(t); t.select();
  let ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
  t.remove(); return ok;
}

function renderUpdates() {
  const u = S.updates || {}, lr = u.loot_radar || {}, mn = u.miner || {};
  const uj = S.update_job || {}, mj = S.miner_job || {}, mBusy = ["downloading", "installing"].includes(mj.state);
  $("#upd-checked").textContent = u.checked ? "last " + ago(u.checked) : "not checked yet";
  const row = (name, link, cur, latest, avail, err, btn) => `<div class="setr"><div><b>${name}${cur ? ` ${esc(cur)}` : ""}</b> <small>${err ? `<span class="bad">${esc(err)}</span>` : avail ? `<span class="gold">${esc(latest)} is out</span>` : latest ? "Up to date" : cur ? "Not checked yet" : "Not installed"}. <a href="${esc(link)}" target="_blank">See it on GitHub</a></small></div>${btn}</div>`;
  const lrBtn = !lr.configured ? '<span class="faint">Update source not set</span>'
    : uj.state === "working" ? `<span class="faint">${esc(uj.note)}</span>`
    : uj.state === "done" ? `<span class="tag good">${esc(uj.note)}</span>`
    : lr.available ? '<button class="lime" data-act="lr-update">Update Loot Radar</button>' : "";
  const mnBtn = mBusy ? `<span class="faint">${esc(mj.note)}</span>`
    : !S.miner_builtin ? '<button data-act="miner-install">Install built-in miner</button>'
    : mn.available ? `<button class="lime" data-act="miner-install">Update miner</button>` : "";
  discPut("upd-rows", row("Loot Radar", lr.page || "#", S.version, lr.latest, lr.available, lr.error, lrBtn)
    + row("Drop miner", mn.page || "https://github.com/SimpliAj/twitchdropsminer/releases", mn.current || (S.miner_builtin || {}).version, mn.latest, mn.available, mn.error, mnBtn));
  // Zip copy: offer the installed app once a release has its setup file.
  const inst = u.installer || {}, sw = $("#upd-switch"), canSwitch = S.app_mode === "zip" && !!inst.url && !S.remote;
  sw.style.display = canSwitch ? "" : "none";
  if (canSwitch) sw.innerHTML = `<b>New: Loot Radar as a normal Windows app</b><span class="muted">Installs like any program, opens in its own window and updates by itself. Your settings and the miner come along.</span>`
    + `<button class="lime sm" data-act="lr-switch" style="margin-left:auto" ${uj.state === "working" ? "disabled" : ""}>Switch to the installer version</button>`;
  $("#use-browser-line").style.display = S.app_mode === "installed" ? "" : "none";
  $("#s-use-browser").checked = !!S.settings.use_browser;
  const mv = $("#moved-banner"), moved = S.settings.migrated_from && !S.settings.migrated_note_done && !S.remote;
  mv.style.display = moved ? "" : "none";
  if (moved) mv.innerHTML = `<b>You're on the installed Loot Radar now</b><span class="muted">Your settings and the miner came along. The old folder isn't used any more; once everything looks right you can delete it: <b>${esc(S.settings.migrated_from)}</b></span>`
    + `<button class="sm" data-act="moved-ok" style="margin-left:auto">Got it</button>`;
  const ub = $("#update-banner"), items = [];
  if (uj.state === "working" || uj.state === "done") items.push(`<b>${esc(uj.note)}</b>`);
  else {
    if (lr.available) items.push(`<b>Loot Radar ${esc(lr.latest)}</b> is out`);
    if (mn.available && S.miner_builtin) items.push(`<b>Drop miner ${esc(mn.latest)}</b> is out`);
    if (uj.state === "error") items.push(`<span style="color:var(--red)">${esc(uj.note)}</span>`);
  }
  ub.style.display = items.length ? "" : "none";
  ub.innerHTML = items.join(" · ") + (uj.state === "working" || uj.state === "done" ? "" : ' <a href="#/settings" style="margin-left:auto"><button class="sm">See updates</button></a>');
  const tell = (lr.available || (mn.available && S.miner_builtin) || $("#setup-banner").style.display !== "none") ? "" : "none";
  $$("[data-setup-badge]").forEach(b => b.style.display = tell);
  renderSections();
}

function fillForms() {
  if (formsFilled) return; formsFilled = true;
  const st = S.settings;
  $("#f-key").value = st.steam_api_key || ""; $("#f-profile").value = st.steam_profile_input || ""; $("#f-hook").value = st.discord_webhook || "";
  $("#s-sync-hook").checked = !!st.sync_miner_webhook;
  $("#s-news").value = st.news_mode || "announcements"; $("#s-news-hours").value = st.news_check_hours || 3;
  $("#s-miner").value = st.miner_url || "http://127.0.0.1:8080"; $("#s-miner-pw").value = st.miner_password || "";
  $("#s-memlimit").value = st.miner_memory_limit_mb ?? 2048;
  $("#s-auto-start").checked = st.auto_start_miner !== false; $("#s-watchdog").checked = st.miner_watchdog !== false; $("#s-auto-update").checked = !!st.auto_update_miner;
  $("#s-lib-alerts").checked = st.alert_library_drops !== false;
  $("#s-free-notify").value = st.free_notify || "good"; $("#s-open-in").value = st.open_in || "app"; $("#s-trailers-in").value = st.trailers_in || "app";
  $("#s-quiet").checked = !!st.quiet_hours; $("#s-quiet-from").value = st.quiet_from || "22:00"; $("#s-quiet-to").value = st.quiet_to || "08:00";
  $("#s-win-start").checked = !!st.start_with_windows;
  $("#s-deals").checked = !!st.deals_enabled; $("#f-gg").value = st.ggdeals_key || ""; $("#f-deals-hook").value = st.deals_webhook || "";
  $("#f-deals-min").value = st.deals_min_discount || 50; $("#f-deals-old").style.display = st.deals_old_alerts ? "" : "none"; $("#f-deals-region").value = st.deals_region || ""; $("#f-deals-cur").value = st.deals_currency || ""; $("#s-deals-keyshops").checked = st.deals_keyshops !== false;
  if (!(st.steam_api_key && st.steam_id) && !st.steam_skipped) $("#st-steam").open = $("#help-steam").open = true;
  if (S.miner_status !== "ok") $("#st-miner").open = $("#help-miner").open = true;
}

/* ---------------- now mining */
let NOW = null, nowAt = 0;
async function loadNow() {
  if (pageHidden() || !(homeOn() || AT === "drops/overview")) return;
  try {
    const next = await api("/api/now"), a = NOW && NOW.drop, b = next.drop;
    // The miner only refreshes its remaining time about once a minute; keep our own clock
    // running in between and resync only when it reports a new value (or a new drop).
    const same = a && b && a.drop_id === b.drop_id && a.remaining_seconds === b.remaining_seconds;
    if (!same) nowAt = Date.now();
    NOW = next; if (homeOn()) return renderHome();
    renderNow();
    if (S) renderRunning();  // the reasons in Running drops come from /api/now (redraws only on change)
  } catch {}
}
function mmss(sec) {
  sec = Math.max(0, Math.round(sec)); const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
}
// the percentage is written twice: light on the empty part, dark on the gold, so you can always read it
const bigBar = (pct, id = "") => `<div class="bigbar"><span>${pct}%</span><b ${id ? `id="${id}"` : ""} style="width:${pct}%"><span aria-hidden="true">${pct}%</span></b></div>`;
function renderNow() {
  if (!NOW) return;
  const box = $("#now-drop"), cbox = $("#now-chan"), pbox = $("#now-points");
  const mu = NOW.muted || {};
  if (!NOW.online) {
    const canStart = S && S.miner_builtin;
    box.innerHTML = `<h2>Now mining</h2><div class="nidle"><span><span class="tag warn">Miner offline</span> ${esc(NOW.error || "")}</span>
      ${canStart ? '<button class="lime sm" data-act="miner-start">Start the miner</button>' : '<a href="#/settings"><button class="sm">Open settings</button></a>'}</div>`;
    cbox.innerHTML = `<h2>Watching</h2><div class="nidle">—</div>`; pbox.innerHTML = `<h2>Channel points</h2><div class="nidle">—</div>`;
    return;
  }
  const d = NOW.drop;
  if (mu.state === "watching" && !d) {
    // muted mode is really watching; the miner is paused meanwhile
    const camp = (S ? S.campaigns : []).find(c => c.game_name === mu.game && c.active && c.drops.some(x => !x.claimed));
    const nd = camp && camp.drops.find(x => !x.claimed && x.current < x.required);
    const pct = nd && nd.required ? Math.min(100, Math.round(nd.current / nd.required * 100)) : 0;
    box.innerHTML = `<h2>Now mining <span class="tag">Muted mode</span></h2>
      ${nd ? `<div class="ndrop">${img(nd.image, "rimg")}<div style="min-width:0"><div class="t">${esc(nd.name)}</div><div class="muted">${esc(camp.game_name)}, ${esc(camp.name)}</div></div></div>
      ${bigBar(pct)}
      <div class="nmeta"><span>${nd.current} / ${nd.required} minutes</span><span>about ${hm(nd.required - nd.current)} to go (updates every 2 min)</span></div>`
      : `<div class="nidle">Watching ${esc(mu.channel)} for ${esc(mu.game)}.</div>`}`;
  } else if (!d) {
    // say why: the first game in the mining order that's waiting, plus how many more are
    const W = NOW.waits || {}, names = RUN_NAMES.filter(n => W[n]), top = names[0];
    const why = top ? `<div class="nwhy"><b>${esc(top)}</b> <span class="faint">#${RUN_NAMES.indexOf(top) + 1} in your mining order</span>
        <div>${esc(waitText(W[top]))}</div></div>
      <span class="faint">${W[top].code === "paused" ? "Resume the miner to carry on." : "It starts by itself the moment a stream goes live, and any other game with a live stream gets mined meanwhile."}${names.length > 1 ? ` ${names.length - 1} more game${names.length === 2 ? " is" : "s are"} waiting too (see Running drops).` : ""}</span>`
      : `<span class="faint">${esc(NOW.status && NOW.status !== "Idle" ? NOW.status : "Waiting for a live campaign for one of your games.")}</span>`;
    box.innerHTML = `<h2>Now mining</h2><div class="nidle"><span>${NOW.paused ? '<span class="tag soon">Paused</span> ' : ""}Not mining a drop right now.</span>${why}</div>`;
  } else {
    box.innerHTML = `<h2>Now mining <span class="tag live">Live</span><small>${esc(NOW.status || "")}</small></h2>
      <div class="ndrop">${img(d.image || boxArt(d.box_art, 92, 92), "rimg", d.drop_name)}
        <div style="min-width:0"><div class="t">${esc(d.drop_name)}</div><div class="muted">${esc(d.game_name)}, ${esc(d.campaign_name)}</div></div></div>
      ${bigBar(0, "nb")}
      <div class="nmeta"><span id="nmin"></span><span class="countdown">Time remaining <b id="ncd"></b></span></div>
      <div class="nfoot">
        ${d.drops_left ? `<span>${d.drops_left} drop${d.drops_left === 1 ? "" : "s"} left in this campaign, about ${hm(d.campaign_minutes_left)}</span>` : ""}
        ${d.ends_at ? `<span>Campaign ends in ${esc(until(d.ends_at))}</span>` : ""}
      </div>`;
    tickNow();
  }
  // channel
  const c = NOW.channel || (mu.state === "watching" ? { login: mu.channel, name: mu.channel, game: mu.game, muted: true } : null);
  cbox.innerHTML = `<h2>Watching${NOW.channel_count ? `<small>${NOW.channel_count} live channel${NOW.channel_count === 1 ? "" : "s"}</small>` : ""}</h2>` + (c ? `
    <div class="chan">${c.logo ? `<img src="${esc(c.logo)}" alt="" onerror="this.style.visibility='hidden'">` : '<span class="ph"></span>'}
      <div style="min-width:0"><div class="nm">${esc(c.name || c.login)}</div>
        <div class="tags"><span class="tag live">Live</span>${c.drops_enabled !== false ? '<span class="tag">Drops</span>' : ""}${c.muted ? '<span class="tag">Muted mode</span>' : ""}</div></div></div>
    <div class="nmeta"><span>${c.viewers != null ? `<b style="color:var(--text)">${Number(c.viewers).toLocaleString()}</b> viewers` : esc(c.game || "")}</span>
</div>
    <a class="btn" href="https://www.twitch.tv/${esc(c.login)}" target="_blank">Open on Twitch</a>`
    : `<div class="nidle">Not watching a channel.</div>`);
  // points
  const pts = NOW.points || [], curLogin = c && c.login ? c.login.toLowerCase() : "";
  pbox.innerHTML = `<h2>Channel points</h2>` + (pts.length ? `<div class="plist">${pts.map(p => `<div class="${p.login === curLogin ? "cur" : ""}">
      <a href="https://www.twitch.tv/${esc(p.login)}" target="_blank">${esc(p.login)}</a><b>${Number(p.balance).toLocaleString()}</b></div>`).join("")}</div>`
    : `<div class="nidle">Points you earn while watching show up here.</div>`);
}
function tickNow() {
  const d = NOW && NOW.drop; if (!d || !$("#ncd")) return;
  const left = Math.max(0, (d.remaining_seconds || 0) - (Date.now() - nowAt) / 1000);
  const total = (d.required_minutes || 0) * 60;
  const done = total ? Math.min(total, Math.max(d.current_minutes * 60, total - left)) : 0;
  const pct = total ? Math.min(100, done / total * 100) : 0;
  $("#ncd").textContent = mmss(left);
  $("#nb").style.width = pct.toFixed(2) + "%"; $$("#now-drop .bigbar span").forEach(el => el.textContent = Math.floor(pct) + "%");
  $("#nmin").textContent = `${Math.floor(done / 60)} / ${d.required_minutes} minutes`;
}
setInterval(tickNow, 1000);

function waitForRestart() {
  const startVersion = S && S.version; let seenDown = false, tries = 0, fresh = 0;  // the version changes a moment before the restart: wait for that
  const t = setInterval(async () => {
    tries++;
    try { const r = await fetch("/api/state"); if (!r.ok) throw 0;
      const j = await r.json();
      if (seenDown || (j.version !== startVersion && ++fresh > 10)) { clearInterval(t); location.reload(); }
    } catch { seenDown = true; }
    if (tries > 120) clearInterval(t);
  }, 1500);
}

async function refresh() {
  try { S = await api("/api/state"); S._at = Date.now(); render(); wizCheck(); }
  catch (e) { dot("#c-steam", "bad", "Loot Radar not running"); }
}

/* ---------------- first-start setup guide */
// Opens by itself the first time (brand-new install only), one step at a time, and remembers the
// step in this browser so it carries on after a reload. Closing it ("Finish later" or Finish) marks
// setup as done; the top of Settings has "Run the setup guide again".
const WIZ_STEPS = ["welcome", "steam", "extras", "miner", "link", "games"];
let WIZ = null, wizSig = "";

function wizCheck() {
  if (WIZ !== null || !S || S.remote || S.settings.setup_done) return;
  const saved = store("lr-wiz-step");
  if (Number.isInteger(saved)) return openWiz(saved);
  const st = S.settings;
  const used = S.miner_builtin || S.miner_status === "ok" || st.steam_api_key || st.discord_webhook
    || (S.games || []).length || st.steam_skipped || st.discord_skipped;
  if (used) { st.setup_done = true; api("/api/settings", { setup_done: true }).catch(() => {}); return; }  // set up before the guide existed
  openWiz(0);
}
function openWiz(i) { $("#wiz").classList.add("on"); document.body.style.overflow = "hidden"; wizGo(i); }
function wizGo(i) {
  WIZ = Math.max(0, Math.min(WIZ_STEPS.length - 1, i | 0)); store("lr-wiz-step", WIZ);
  wizSig = ""; renderWiz(); $("#wiz-box").scrollTop = 0;
}
async function closeWiz() {
  WIZ = null; store("lr-wiz-step", null);
  $("#wiz").classList.remove("on"); document.body.style.overflow = "";
  if (S) S.settings.setup_done = true;
  await api("/api/settings", { setup_done: true }).catch(() => {});
}
function wizState() {
  const st = S.settings, job = S.miner_job || {}, acc = S.miner_account || {};
  return { mOk: S.miner_status === "ok", bi: S.miner_builtin, job, busy: ["downloading", "installing"].includes(job.state),
           acc, signed: acc.state === "in", steamOk: !!(st.steam_api_key && st.steam_id) };
}
function wizSkippable(step, w) {
  return step === "miner" ? !(w.mOk && w.signed) : step === "steam" ? !w.steamOk : false;
}
function wizLiveHtml(step, w) {
  if (step === "miner") {
    const inst = w.busy ? `<div style="flex:1;min-width:180px"><div class="bar"><b style="width:${w.job.pct || 3}%"></b></div><span class="faint">${esc(w.job.note)}</span></div>`
      : w.bi ? (w.mOk ? `<span class="tag good">Installed</span><span class="faint">Running, version ${esc(w.bi.version || "?")}</span>`
                      : `<span class="tag soon">Installed</span><span class="faint">${S.miner_running ? "Starting…" : "Not running"}</span>${S.miner_running ? "" : '<button class="sm" data-act="miner-start">Start</button>'}`)
      : w.mOk ? `<span class="tag good">Found</span><span class="faint">Your own copy of the miner is running.</span>`
      : `<span class="tag warn">Not installed</span><button class="lime sm" data-act="miner-install">Install miner</button>`;
    const ml = S.miner_login || {};
    const login = w.signed ? `<span class="tag good">Signed in</span><span class="faint">as</span> <b>${esc(w.acc.user)}</b>`
      : ["waiting", "working"].includes(ml.state) ? `<span class="tag soon">Signing in</span><span class="faint">${ml.state === "waiting" ? "Sign in to Twitch in the window that opened." : "Passing the login to the miner…"}</span>`
      : `<span class="tag warn">Not signed in</span>${w.mOk ? '<button class="lime sm" data-wiz="login">Log in to Twitch</button>' : '<span class="faint">Install the miner first.</span>'}`
        + (ml.state === "error" ? `<span class="bad">${esc(ml.note)}</span>` : "");
    return `<div class="wstat"><b>Install</b>${inst}</div><div class="wstat"><b>Twitch</b>${login}</div>`;
  }
  if (step === "steam" && w.steamOk) return `<div class="wstat"><span class="tag good">Connected</span><span class="faint">${(S.games || []).length} games found.</span></div>`;
  return "";
}
function wizLive() {
  if (WIZ === null || !S) return;
  const step = WIZ_STEPS[WIZ], w = wizState(), html = wizLiveHtml(step, w), live = $("#wiz-live");
  if (live && html !== wizSig) { live.innerHTML = html; wizSig = html; }
  const next = $("#wiz-next"); if (!next) return;
  const skip = wizSkippable(step, w), last = WIZ === WIZ_STEPS.length - 1;
  next.textContent = last ? "Finish" : skip ? "Skip" : WIZ === 0 ? "Let's go" : "Next";
  next.className = skip ? "" : "lime"; next.dataset.wiz = skip ? "skip" : "next";
}
function renderWiz() {
  const st = S.settings, step = WIZ_STEPS[WIZ], LIVE = '<div id="wiz-live"></div>', MSG = '<div class="wmsg" id="wiz-msg"></div>';
  const body = {
    welcome: `<h2 id="wiz-title">Welcome to Loot Radar</h2>
      <p>Free games, better prices and loot, in one place. These are its pages:</p>
      <div class="wpages">${[["overview", "Home", "A bit of everything, every day. Search any game here."], ["discover", "Discover", "Trailers from the big shows, and a countdown to the games you're waiting for."],
        ["deals", "Loot", "Free games to keep, and the best prices for your wishlist."], ["browse-drops", "Drops", "In-game rewards from Twitch, collected for you in the background."]]
        .map(([i, n, t]) => `<div><img src="/brand/nav/${i}.png" alt=""><span><b>${n}</b><small>${t}</small></span></div>`).join("")}</div>
      <p>A few quick steps now. You can skip any of them and change everything later in Settings.</p>`,
    steam: `<h2 id="wiz-title">Steam <span class="tag">Optional</span></h2>
      <p>Loads your wishlist and your games, so Loot Radar can watch your prices and spot drops for games you own. Games from other launchers are found without signing in.</p>
      <details class="help"${st.steam_api_key ? "" : " open"}><summary>How to get these</summary><ol>
        <li>Open <a href="https://steamcommunity.com/dev/apikey" target="_blank" rel="noopener">steamcommunity.com/dev/apikey</a> and sign in.</li>
        <li>Domain name: type <b>localhost</b>, tick the box, click <b>Register</b> once.</li>
        <li class="callout"><b>Approve it in the Steam app on your phone</b> (under notifications). Steam only makes the key after that.</li>
        <li>Copy the key below, with your profile link. Your profile's <b>Game details</b> must be <b>Public</b>.</li></ol></details>
      <div class="field"><label for="w-key">Steam API key</label><input id="w-key" placeholder="32-character key" autocomplete="off" value="${esc(st.steam_api_key || "")}"></div>
      <div class="field"><label for="w-profile">Your Steam profile link</label><input id="w-profile" placeholder="https://steamcommunity.com/id/yourname" value="${esc(st.steam_profile_input || "")}"></div>
      <div class="row"><button class="lime" data-wiz="steam">Connect &amp; load games</button></div>${LIVE}${MSG}`,
    extras: `<h2 id="wiz-title">What Loot Radar may do <span class="tag">Optional</span></h2>
      <p>Tick what you'd like. Each one has more options in Settings.</p>
      <div class="wx">
        <label><input type="checkbox" id="w-x-deals"${st.deals_enabled || (!st.setup_done && st.steam_api_key && st.steam_id) ? " checked" : ""}><span><b>Watch prices</b><small>Shows what everything on your Steam wishlist costs, and tells you when a game is at the price you set. Add a free GG.deals key later for key-shop prices.</small></span></label>
        <label><input type="checkbox" id="w-x-win"${st.start_with_windows || !st.setup_done ? " checked" : ""}><span><b>Start with Windows</b><small>Quietly in the tray when you sign in, so you don't miss a free game or a drop.</small></span></label>
        <label><input type="checkbox" id="w-x-phone"${st.phone_access ? " checked" : ""}><span><b>Phone access</b><small>Loot Radar on your phone, with a PIN. Scan the QR code in Settings → Phone access. Windows may ask to allow Loot Radar on your network.</small></span></label>
      </div>
      <p>Want alerts in a Discord channel too? You can connect one any time in Settings → Setup.</p>${MSG}`,
    miner: `<h2 id="wiz-title">Twitch drops <span class="tag">Needed for Auto-mine</span></h2>
      <p>The drop miner does the watching for you. Loot Radar downloads it from its official GitHub (<a href="https://github.com/SimpliAj/twitchdropsminer" target="_blank" rel="noopener">Twitch Drops Miner</a> by SimpliAj), then you sign it in to Twitch once.</p>
      ${LIVE}${MSG}
      <div class="wwarn"><b>Good to know:</b> Auto-mine earns watch time without playing the video. That goes against Twitch's rules, so there's some risk to the Twitch account you use with it. Muted mode really watches the stream.</div>
      <p>Only want alerts, or muted mode? Skip this and install it later in Settings.</p>`,
    link: `<h2 id="wiz-title">Link your game accounts</h2>
      <p>Twitch only hands out drops for games whose account is linked to your Twitch account. You do this once per game, on Twitch's site.</p>
      <ol><li>Open the drops page below (signed in with the same Twitch account as the miner).</li>
        <li>Open a game's campaign and press <b>Connect</b> next to it.</li>
        <li>Loot Radar warns you when a running drop's game isn't linked yet.</li></ol>
      <div class="row"><a class="btn lime" href="https://www.twitch.tv/drops/campaigns" target="_blank" rel="noopener">Open twitch.tv/drops/campaigns</a></div>`,
    games: `<h2 id="wiz-title">Pick your drop games</h2>
      <p>For each game pick <b>Off</b>, <b>Alerts</b>, <b>Auto-mine</b> or <b>Muted</b>. Not after drops? Press Finish.</p>
      <div class="wpick">
        <button data-wiz="goto" data-page="#/drops/games"><b>My games</b><small>Your Steam games and the ones installed from other launchers</small></button>
        <button data-wiz="goto" data-page="#/drops/browse"><b>Browse drops</b><small>Every drop campaign on Twitch right now, Steam or not</small></button>
      </div>
      <p>Until you pick games, the miner mines any drop your linked accounts can get.</p>`,
  }[step];
  const dots = WIZ_STEPS.map((_, i) => `<i class="${i === WIZ ? "on" : i < WIZ ? "past" : ""}"></i>`).join("");
  $("#wiz-box").innerHTML = `<div class="whead"><span class="wstep">Step ${WIZ + 1} of ${WIZ_STEPS.length}</span><button class="sm ghost" data-wiz="later">${WIZ === WIZ_STEPS.length - 1 ? "Close" : "Finish later"}</button></div>
    ${body}
    <div class="wfoot"><div class="wdots" aria-hidden="true">${dots}</div>${WIZ ? '<button data-wiz="back">Back</button>' : ""}<button id="wiz-next"></button></div>`;
  wizLive();
}
async function wizExtras() {
  const st = S.settings, win = $("#w-x-win").checked, deals = $("#w-x-deals").checked, ph = $("#w-x-phone").checked;
  if (win !== !!st.start_with_windows) await api("/api/settings", { start_with_windows: win });
  if (deals !== !!st.deals_enabled) { await api("/api/settings", { deals_enabled: deals }); if (deals) api("/api/deals/check", {}).catch(() => {}); }
  if (ph !== !!st.phone_access) PHONE = await api("/api/phone/config", { enabled: ph });
  formsFilled = false;
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-wiz]"); if (!b) return;
  const a = b.dataset.wiz, msg = () => $("#wiz-msg");
  if (msg()) msg().textContent = "";
  try {
    if (a === "open") return openWiz(0);
    if (a === "later") return closeWiz();
    if (a === "back") return wizGo(WIZ - 1);
    if (a === "goto") { await closeWiz(); location.hash = b.dataset.page; return; }
    if (a === "login") { await api("/api/miner/login", {}); toast("A Twitch sign-in window is opening. Sign in there.", "ok"); refresh(); return; }
    if (a === "steam") {
      b.disabled = true; b.textContent = "Loading your games…";
      try { await api("/api/settings", { steam_api_key: $("#w-key").value, steam_profile_input: $("#w-profile").value, steam_skipped: false });
            const r = await api("/api/library/refresh", {}); toast(`Steam connected: ${r.count} games loaded.`, "ok"); gamesSig = ""; formsFilled = false; }
      finally { b.disabled = false; b.textContent = "Connect & load games"; }
      return refresh();
    }
    if (a === "skip" || a === "next") {
      const step = WIZ_STEPS[WIZ];
      if (a === "skip" && step === "steam") await api("/api/settings", { steam_skipped: true });
      if (step === "extras") await wizExtras();
      if (WIZ === WIZ_STEPS.length - 1) return closeWiz();
      wizGo(WIZ + 1); refresh();
    }
  } catch (err) { toast(err.message, "bad"); if (msg()) msg().textContent = err.message; }
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && WIZ !== null) closeWiz(); });
setInterval(() => { if (WIZ_STEPS[WIZ] === "miner") refresh(); }, 3000);  // miner step: follow the install and Twitch sign-in closely

/* ---------------- events */
document.addEventListener("click", async e => {
  const mv = e.target.closest("[data-move]");
  if (mv) { if (!mv.disabled) moveGame(mv.closest(".game").dataset.key, Number(mv.dataset.move)); return; }
  const st = e.target.closest("[data-streams]");
  if (st) { toggleStreams(st.dataset.streams, st.dataset.gameName); return; }
  const sa = e.target.closest("[data-streams-all]");
  if (sa) { const s = STREAMS[sa.dataset.streamsAll]; if (s) { s.all = true; STREAMS_V++; subsSig = ""; renderSubs(); } return; }
  const dt = e.target.closest("[data-done-toggle]");
  if (dt) {
    const box = dt.closest(".dgame"), game = box.dataset.doneGame;
    DONE_OPEN.has(game) ? DONE_OPEN.delete(game) : DONE_OPEN.add(game); store("lr-done-open", [...DONE_OPEN]);
    box.classList.toggle("open", DONE_OPEN.has(game)); dt.setAttribute("aria-expanded", DONE_OPEN.has(game)); doneExpandLabel(); return;
  }
  if (e.target.closest("#btn-done-expand")) {
    const all = $$(".dgame"), allOpen = all.every(g => g.classList.contains("open"));
    all.forEach(g => { const n = g.dataset.doneGame; allOpen ? DONE_OPEN.delete(n) : DONE_OPEN.add(n); g.classList.toggle("open", !allOpen); });
    store("lr-done-open", [...DONE_OPEN]); doneExpandLabel(); return;
  }
  const cl = e.target.closest("[data-chlist]");
  if (cl) {
    e.preventDefault();
    const game = cl.dataset.chlist, open = !CH_OPEN.has(game);
    open ? CH_OPEN.add(game) : CH_OPEN.delete(game); store("lr-chlist-open", [...CH_OPEN]);
    $$("[data-chlist]").filter(x => x.dataset.chlist === game).forEach(x => {
      x.setAttribute("aria-expanded", open); x.textContent = x.textContent.replace(/[▾▴]$/, open ? "▴" : "▾");
      x.nextElementSibling.hidden = !open;
    });
    return;
  }
  const wt = e.target.closest("[data-wtoggle]");
  if (wt) { WAIT_OPEN = !WAIT_OPEN; store("lr-waiting-open", WAIT_OPEN); $("#waiting").classList.toggle("open", WAIT_OPEN); wt.setAttribute("aria-expanded", WAIT_OPEN); return; }
  const row = e.target.closest(".grow");
  if (row && !e.target.closest("a")) {
    const name = row.parentElement.dataset.game;
    OPEN.has(name) ? OPEN.delete(name) : OPEN.add(name); store("lr-open", [...OPEN]);
    row.parentElement.classList.toggle("open", OPEN.has(name)); row.querySelector(".more").setAttribute("aria-expanded", OPEN.has(name));
    $("#btn-expand").textContent = $$(".game").every(g => g.classList.contains("open")) ? "Collapse all" : "Expand all";
    runSig = ""; return;
  }
  const et = e.target.closest("[data-ed-toggle]");
  if (et) {
    e.preventDefault();
    const k = et.dataset.edToggle;
    ED_OPEN.has(k) ? ED_OPEN.delete(k) : ED_OPEN.add(k);
    store("lr-ed-open", [...ED_OPEN].filter(x => x.startsWith("l:")));  // the list remembers; search doesn't
    k.startsWith("s:") ? renderDealSearch() : renderDeals();
    return;
  }
  const rm = e.target.closest("[data-deal-remove]");
  if (rm) {
    e.preventDefault();
    try { await api("/api/deals/watch", { game: rm.dataset.dealRemove, remove: true }); DEALS.rows = DEALS.rows.filter(r => String(r.appid) !== rm.dataset.dealRemove); renderDeals();
      (DEAL_SEARCH && DEAL_SEARCH.rows || []).forEach(x => { if (String(x.appid) === rm.dataset.dealRemove && x.watching === "added") x.watching = ""; }); renderDealSearch();
      toast("Removed.", "ok"); }
    catch (err) { toast(err.message, "bad"); }
    return;
  }
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.dealf) { setDealFilter(b.dataset.dealf); renderDeals(); return; }
  if (b.id === "btn-deal-search") { searchDeals(); return; }
  if (b.dataset.act === "deal-search-close") { DEAL_SEARCH = null; dealSearchN++; renderDealSearch(); return; }
  if (b.dataset.dealAlert) { b.disabled = true; await dealAlert(b.dataset.dealAlert); renderDeals(); return; }  // "Stop", under Alerts on
  if (b.dataset.dealWatch) {
    const id = b.dataset.dealWatch; b.disabled = true;
    try {
      await api("/api/deals/watch", { game: id });
      (DEAL_SEARCH && DEAL_SEARCH.rows || []).forEach(x => { if (String(x.appid) === id) x.watching = "added"; });
      renderDealSearch();
      toast(S && S.settings.deals_enabled ? "Added. Checking its prices… Press Set my price to get an alert." : "Added. Switch Deals on in Settings to watch its price.", "ok");
      setTimeout(loadDeals, 600);
    } catch (err) { b.disabled = false; toast(err.message, "bad"); }
    return;
  }
  if (["btn-deals-check", "btn-deals-save", "btn-deals-test"].includes(b.id)) {
    try {
      if (b.id === "btn-deals-check") { await api("/api/deals/check", {}); toast("Checking your wishlist deals…", "ok"); }
      else if (b.id === "btn-deals-save") { await saveDeals(); S.settings.deals_enabled = $("#s-deals").checked; toast("Deal settings saved.", "ok"); if ($("#s-deals").checked) api("/api/deals/check", {}).catch(() => {}); }
      else { await saveDeals(); await api("/api/deals/test", {}); toast("Test deal sent. Check your Discord channel.", "ok"); }
      setTimeout(loadDeals, 600);
    } catch (err) { toast(err.message, "bad"); }
    return;
  }
  if (b.dataset.phoneAddr) { PHONE_ADDR = b.dataset.phoneAddr; renderPhone(); return; }
  if (b.dataset.act === "ts-recheck") { TS = null; renderTailscale(); await loadPhone(); await loadTailscale(true); return; }
  if (b.dataset.act === "ts-show-qr") { if (TS && TS.ip) PHONE_ADDR = TS.ip; renderPhone(); $("#sec-phone").scrollIntoView({ behavior: "smooth" }); return; }
  if (b.dataset.act === "phone-new-pin") {
    if (confirm("Make a new PIN? Phones that are signed in will need to enter the new one.")) { PHONE_V++; setPhone({ new_pin: true }, "New PIN made. Phones are signed out."); }
    return;
  }
  try {
    if (b.closest(".seg[data-src=all]")) {
      const tr = b.closest(".it"), mode = b.dataset.m, name = tr.dataset.game;
      if (tr.dataset.appid && !tr.dataset.appid.startsWith("tw:")) await api(`/api/games/${encodeURIComponent(tr.dataset.appid)}`, { mode });
      else await api("/api/twitch-game", { name, mode, box_art: tr.dataset.art });
      const x = ALL.find(g => g.game_name === name); if (x) x.mode = mode;
      allSig = ""; renderAllDrops(); gamesSig = ""; toast(`${name}: ${MODE_LABEL[mode]}`, "ok"); setTimeout(loadAllDrops, 1500);
    } else if (b.closest(".seg")) {
      const appid = b.closest(".it").dataset.appid, mode = b.dataset.m;
      await api(`/api/games/${encodeURIComponent(appid)}`, { mode });
      const g = S.games.find(x => x.appid === appid); if (g) g.mode = mode; gamesSig = ""; renderGames();
      toast(`${g ? g.name : "Game"}: ${MODE_LABEL[mode]}`, "ok");
    } else if (b.dataset.f) {
      filter = b.dataset.f; $$("[data-f]").forEach(p => p.classList.toggle("on", p === b)); gamesSig = ""; renderGames(); return;
    } else if (b.dataset.df) {
      dfilter = b.dataset.df; $$("[data-df]").forEach(p => p.classList.toggle("on", p === b)); renderAllDrops(); return;
    } else if (b.dataset.rf) {
      rfilter = b.dataset.rf; $$("[data-rf]").forEach(p => p.classList.toggle("on", p === b)); runSig = ""; renderRunning(); return;
    } else if (b.id === "btn-expand") {
      const names = $$(".game").map(g => g.dataset.game), allOpen = names.every(n => OPEN.has(n));
      names.forEach(n => allOpen ? OPEN.delete(n) : OPEN.add(n)); store("lr-open", [...OPEN]); runSig = ""; renderRunning(); return;
    } else if (b.dataset.watch) {
      await api("/api/muted/watch", { game_name: b.dataset.watch }); toast("Opening a muted stream for " + b.dataset.watch + "…", "ok");
    } else if (b.dataset.act === "muted-stop") { await api("/api/muted/stop", {}); toast("Muted mode stopped.");
    } else if (b.dataset.act === "muted-resume") { await api("/api/muted/resume", {}); toast("Resuming muted mode…");
    } else if (b.dataset.act === "miner-install") {
      await api("/api/miner/install", {}); toast("Downloading the drop miner…", "ok");
    } else if (b.dataset.act === "miner-signin") { await api("/api/miner/login", {}); toast("A Twitch sign-in window is opening — sign in there.", "ok");
    } else if (b.dataset.act === "links-ok") { await api("/api/links/ok", {}); S.links_lost = null;
    } else if (b.dataset.recheck !== undefined) { recheckLinks(b.dataset.recheck); return;
    } else if (b.dataset.act === "miner-start") { await api("/api/miner/start", {}); toast("Starting the miner…", "ok");
    } else if (b.dataset.act === "miner-stop") { await api("/api/miner/stop", {}); toast("Miner stopped.");
    } else if (b.dataset.act === "miner-restart") { await api("/api/miner/stop", {}); await api("/api/miner/start", {}); toast("Miner restarted.", "ok");
    } else if (b.id === "btn-share-copy") {
      toast(await copyText(SHARE_URL) ? "Link copied. Paste it to a friend." : "Couldn't copy. Select the link and copy it instead.", "ok"); return;
    } else if (b.id === "btn-upd-check") { await api("/api/updates/check", {}); toast("Checking GitHub for updates…"); setTimeout(refresh, 5000);
    } else if (b.dataset.act === "lr-update") {
      await api("/api/updates/apply", {}); toast("Updating Loot Radar — it restarts by itself in a moment.", "ok"); waitForRestart();
    } else if (b.dataset.act === "lr-switch") {
      if (!confirm("Switch to the installer version?\n\nLoot Radar downloads LootRadarSetup.exe from GitHub, copies your settings and the drop miner to the new place, then opens the installer and closes this copy.\n\nWindows may warn that the installer is from an unknown publisher: click More info → Run anyway.\n\nThis folder stays as it is; delete it once the new one works.")) return;
      await api("/api/updates/switch", {}); toast("Downloading the installer… it opens in a moment.", "ok");
    } else if (b.dataset.act === "moved-ok") {
      await api("/api/settings", { migrated_note_done: true }); S.settings.migrated_note_done = true;
    } else if (b.id === "btn-clear-all") {
      const r = await api("/api/completed/clear", {}); toast(`Cleared ${r.cleared} completed drop${r.cleared === 1 ? "" : "s"}.`, "ok");
    } else if (b.id === "btn-clear-old") {
      const r = await api("/api/completed/clear", { older_than_hours: 24 }); toast(r.cleared ? `Cleared ${r.cleared} older drop${r.cleared === 1 ? "" : "s"}.` : "Nothing older than a day.", "ok");
    } else if (b.id === "btn-sort-ending") {
      const r = await api("/api/priority", { sort: "ending" }); S.settings.priority = r.priority; runSig = ""; renderRunning(); toast("Sorted by ending soonest.", "ok");
    } else if (b.id === "btn-check") { await api("/api/check", {}); toast("Checking drops and news now…"); setTimeout(refresh, 4000);
    } else if (b.id === "btn-load-drops") { await loadAllDrops(); toast("Twitch drops refreshed.", "ok");
    } else if (b.id === "btn-add-tw") {
      const name = $("#add-name").value.trim(); if (!name) throw new Error("Type the game's name exactly as Twitch shows it.");
      await api("/api/twitch-game", { name, mode: "miner" }); $("#add-name").value = ""; toast(`${name} added (Auto-mine).`, "ok"); gamesSig = ""; loadAllDrops();
    } else if (b.id === "btn-scan-pc") {
      b.disabled = true; b.textContent = "Scanning…";
      try { const r = await api("/api/library/scan", {}); const parts = Object.entries(r.by_source || {}).map(([k, n]) => `${STORE[k] || k} ${n}`);
            toast(r.total ? `Found ${r.total} games: ${parts.join(", ")}.` : "No games from other launchers found.", "ok"); gamesSig = ""; allSig = ""; loadAllDrops(); }
      finally { b.disabled = false; b.textContent = "Scan my PC"; }
    } else if (b.id === "btn-refresh-lib") { const r = await api("/api/library/refresh", {}); toast(`Loaded ${r.count} games from Steam.`, "ok"); gamesSig = "";
    } else if (b.id === "btn-save-steam") {
      b.disabled = true; b.textContent = "Loading your games…";
      try { await api("/api/settings", { steam_api_key: $("#f-key").value, steam_profile_input: $("#f-profile").value });
            await api("/api/library/refresh", {}); toast("Steam connected — your games are under Drops.", "ok"); gamesSig = ""; }
      finally { b.disabled = false; b.textContent = "Connect & load games"; }
    } else if (b.id === "btn-save-discord") { await api("/api/settings", { discord_webhook: $("#f-hook").value, sync_miner_webhook: $("#s-sync-hook").checked }); toast("Discord saved.", "ok");
    } else if (b.id === "btn-test-discord") { await api("/api/test-discord", { webhook: $("#f-hook").value }); toast("Test message sent — check your Discord channel.", "ok");
    } else if (b.id === "btn-test-popup") { await api("/api/test-popup", {}); toast("Pop-up sent. Look at the bottom right of your screen.", "ok"); return;
    } else if (["btn-al-seen", "btn-d-seen", "btn-dl-seen"].includes(b.id)) { await api("/api/alerts/seen", { ids: ALERTS.items.filter(i => i.kind === AL.kind && !i.seen).map(i => i.id) }); AL_NEW.clear(); refresh(); await loadAlerts(); toast("All marked as seen.", "ok");
    } else if (b.dataset.logf) { logFilter = b.dataset.logf; renderLog(); return;
    } else if (b.id === "btn-miner-login") { await api("/api/miner/login", { switch: (S.miner_account || {}).state === "in" }); toast("A Twitch sign-in window is opening — sign in there.", "ok");
    } else if (b.id === "btn-test-miner") { const r = await api("/api/test-miner", {}); toast(`Miner connected — it can see ${r.campaigns} drop campaigns.`, "ok"); api("/api/check", {});
    } else if (b.id === "btn-save-settings") {
      await api("/api/settings", { miner_url: $("#s-miner").value,
        miner_memory_limit_mb: $("#s-memlimit").value, miner_password: $("#s-miner-pw").value, sync_miner_webhook: $("#s-sync-hook").checked,
        auto_start_miner: $("#s-auto-start").checked, auto_update_miner: $("#s-auto-update").checked, miner_watchdog: $("#s-watchdog").checked });
      toast("Preferences saved.", "ok");
    } else return;
    refresh();
  } catch (err) { toast(err.message, "bad"); }
});

document.addEventListener("change", async e => {
  if (e.target.id === "s-auto-sort") {
    try { await api("/api/settings", { priority_auto_sort: e.target.checked });
          if (e.target.checked) { const r = await api("/api/priority", { sort: "ending" }); S.settings.priority = r.priority; await api("/api/settings", { priority_auto_sort: true }); }
          S.settings.priority_auto_sort = e.target.checked; runSig = ""; renderRunning();
          toast(e.target.checked ? "Always sorted by ending soonest." : "Your own order is kept.", "ok"); }
    catch (err) { toast(err.message, "bad"); }
    return;
  }
  if (e.target.id === "s-deals") {
    const on = e.target.checked;
    try { await saveDeals({ deals_enabled: on }); S.settings.deals_enabled = on;
          if (on) await api("/api/deals/check", {});
          toast(on ? "Deals on. Checking your wishlist now…" : "Deals off.", "ok"); setTimeout(loadDeals, 600); }
    catch (err) { e.target.checked = !on; toast(err.message, "bad"); }
    return;
  }
  if (e.target.id === "s-phone") {
    const on = e.target.checked;
    await setPhone({ enabled: on }, on ? "Phone access is on. Scan the QR code with your phone." : "Phone access is off.");
    return;
  }
  if (e.target.id === "s-skip-steam") {
    const key = "steam_skipped", on = e.target.checked;
    try { await api("/api/settings", { [key]: on }); S.settings[key] = on; render();
          toast(on ? "Skipped. You can connect it any time." : "Reminder back on.", "ok"); }
    catch (err) { e.target.checked = !on; toast(err.message, "bad"); }
    return;
  }
  if (e.target.id === "s-use-browser") {
    const on = e.target.checked;
    try { await api("/api/settings", { use_browser: on }); S.settings.use_browser = on;
          toast((on ? "Your browser it is." : "Loot Radar's own window it is.") + " Takes effect after a restart (tray icon → Restart).", "ok"); }
    catch (err) { e.target.checked = !on; toast(err.message, "bad"); }
    return;
  }
  if (e.target.id === "s-win-start") {
    const on = e.target.checked;
    try { await api("/api/settings", { start_with_windows: on });
          toast(on ? "Loot Radar will start when you sign in to Windows." : "Loot Radar won't start with Windows anymore.", "ok"); }
    catch (err) { e.target.checked = !on; toast(err.message, "bad"); }
    return;
  }
  if (["s-auto-start", "s-auto-update", "s-watchdog", "s-lib-alerts"].includes(e.target.id)) {
    try { await api("/api/settings", { auto_start_miner: $("#s-auto-start").checked, auto_update_miner: $("#s-auto-update").checked, miner_watchdog: $("#s-watchdog").checked, alert_library_drops: $("#s-lib-alerts").checked }); toast("Saved.", "ok"); }
    catch (err) { toast(err.message, "bad"); }
    return;
  }
  const one = { "s-free-notify": "free_notify", "s-open-in": "open_in", "s-trailers-in": "trailers_in", "s-news": "news_mode", "s-news-hours": "news_check_hours",
                "s-quiet": "quiet_hours", "s-quiet-from": "quiet_from", "s-quiet-to": "quiet_to" }[e.target.id];
  if (one) {  // Settings → Alerts: saved straight away
    const v = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    try { await api("/api/settings", { [one]: v }); S.settings[one] = v; toast("Saved.", "ok"); }
    catch (err) { toast(err.message, "bad"); formsFilled = false; fillForms(); }
    return;
  }
  if (e.target.dataset.alch) {
    const [row, col] = e.target.dataset.alch.split("."), on = e.target.checked;
    try { await api("/api/settings", { alert_channels: { [row]: { [col]: on } } }); S.settings.alert_channels[row][col] = on; renderSections(); toast("Saved.", "ok"); if (col === "app") refresh(); }
    catch (err) { e.target.checked = !on; toast(err.message, "bad"); }
    return;
  }
  if (e.target.id === "deal-sort") { store("lr-deal-sort", e.target.value); renderDeals(); return; }
  if (e.target.id === "s-season") {
    const v = e.target.value, was = S.settings.season_theme || "auto";
    try { await api("/api/settings", { season_theme: v }); S.settings.season_theme = v; seasonPreview = null; applySeason(); renderSeasonField();
          const s = seasonNow();
          toast(v === "off" ? "Seasonal look off." : s ? `${s.name} look on.` : "Seasonal look on. It shows up around the holidays.", "ok"); }
    catch (err) { e.target.value = was; toast(err.message, "bad"); }
    return;
  }
  if (!e.target.classList.contains("tw")) return;
  const appid = e.target.closest(".it").dataset.appid;
  try { await api(`/api/games/${encodeURIComponent(appid)}`, { twitch_name: e.target.value }); toast("Twitch name saved.", "ok"); } catch (err) { toast(err.message, "bad"); }
  e.target.blur(); gamesSig = ""; refresh();
});
$("#q").addEventListener("input", () => { gamesSig = ""; renderGames(); });
$("#dq").addEventListener("input", renderAllDrops);
$("#add-name").addEventListener("keydown", e => { if (e.key === "Enter") $("#btn-add-tw").click(); });
$("#deal-q").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); searchDeals(); } });

document.addEventListener("click", e => {  // Settings → Seasonal look → Preview (shown, not saved)
  const a = e.target.closest("[data-season-preview]"); if (!a) return;
  e.preventDefault();
  seasonPreview = seasonById(a.dataset.seasonPreview); applySeason(); renderSeasonField();
});

applySeason();  // the look from last time straight away; the saved setting follows with the first refresh
route();
refresh(); setInterval(() => { if (!pageHidden()) refresh(); }, 8000);  // nothing to draw while hidden
loadNow(); setInterval(loadNow, 5000);
window.addEventListener("hashchange", () => setTimeout(loadNow, 50));
document.addEventListener("visibilitychange", window.lrVisible);
// Safety net: a window you're using is never hidden (in case the message from window.py got lost).
["focus", "pointerdown"].forEach(ev => window.addEventListener(ev, () => {
  if (window.__lrHidden) { window.__lrHidden = false; window.lrVisible(); }
}));
setInterval(() => { if (S && (["downloading", "installing"].includes((S.miner_job || {}).state) || (S.update_job || {}).state === "working")) refresh(); }, 1500);
loadAllDrops(); setInterval(loadAllDrops, 5 * 60 * 1000);
