// The seasonal looks: New Year, Christmas, Halloween and Easter. Loaded before app.js, which calls applySeason().
/* ---------------- seasonal looks
   The dashboard dresses up by itself around the holidays. Each season says when it's on (span(year)
   gives its first and last day, so moving dates like Easter work) and whether its look is built yet
   (ready). The look is the CSS under html[data-season="<id>"], illustration parts marked
   data-only / data-hide, and optional extras (snow, garland). Adding a season: an entry here, its id
   in SEASON_THEMES in lootradar.py, a CSS block, then ready: true. */
function easterSunday(y) {  // the Gregorian computus (anonymous algorithm)
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25),
        g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4,
        l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), n = h + l - 7 * m + 114;
  return new Date(y, Math.floor(n / 31) - 1, (n % 31) + 1);
}
const dayPlus = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const SEASONS = [
  { id: "newyear", name: "New Year", when: "1 to 31 January", ready: true, decorate: newYearDecorate,  // no sky: nothing falls, the banner has the fireworks
    span: y => [new Date(y, 0, 1), new Date(y, 0, 31)] },
  { id: "christmas", name: "Christmas", when: "1 to 31 December", ready: true, sky: "snow", garland: true, decorate: xmasDecorate,
    span: y => [new Date(y, 11, 1), new Date(y, 11, 31)] },
  { id: "halloween", name: "Halloween", when: "1 to 31 October", ready: true, sky: "embers",
    span: y => [new Date(y, 9, 1), new Date(y, 9, 31)] },
  { id: "easter", name: "Easter", when: "Palm Sunday to the Sunday after Easter", ready: true, sky: "light",
    span: y => { const e = easterSunday(y); return [dayPlus(e, -7), dayPlus(e, 7)]; } },
];
const seasonById = id => SEASONS.find(s => s.id === id && s.ready) || null;
function seasonFor(date = new Date()) {  // the season the calendar says, if its look is built
  const day = new Date(date.getFullYear(), date.getMonth(), date.getDate()), y = day.getFullYear();
  return SEASONS.find(s => s.ready && [y - 1, y].some(yy => { const [a, b] = s.span(yy); return day >= a && day <= b; })) || null;
}
// A preview shows a season without saving it: ?season=<id> in the address, or Preview in Settings.
let seasonPreview = seasonById((location.search.match(/[?&]season=(\w+)/) || [])[1]);
function seasonNow() {
  const pick = S ? (S.settings.season_theme || "auto") : null;
  if (seasonPreview) return seasonPreview;
  if (pick === null) return seasonById(document.documentElement.dataset.season);  // before the settings arrive
  return pick === "off" ? null : pick === "auto" ? seasonFor() : seasonById(pick);
}
function applySeason() {
  const s = seasonNow(), id = s ? s.id : "", root = document.documentElement;
  if ((root.dataset.season || "") !== id) { if (id) root.dataset.season = id; else delete root.dataset.season; }
  if (S && !seasonPreview) store("lr-season", id);  // for the first paint next time
  if (s && s.decorate && !s.decorated) { s.decorated = true; s.decorate(); }
  if (s && s.sky) Sky.start(s.sky); else Sky.stop();
  stillPictures();
  Garland.show(!!(s && s.garland));
  $(".brand img").title = s ? `${s.name} look · Settings → Preferences → Seasonal look` : "";
}

// New Year: the banner above Overview shows the year (a preview in December shows the coming one).
// It stays for as long as the New Year look does (all of January): there's no way to close it, on purpose.
function newYearDecorate() {
  const d = new Date(), y = d.getMonth() === 11 ? d.getFullYear() + 1 : d.getFullYear();
  $$(".ny-year").forEach(e => { e.setAttribute("aria-label", y);
    e.innerHTML = [...String(y)].map(n => `<img src="/brand/new-year/${n}.png" alt="">`).join(""); });
}

// Specks on a canvas behind the page: snow falling (Christmas), golden light rising (Easter), embers rising
// (Halloween). Never over text, ~30 frames a second, nothing while the window is hidden, and none at all
// with Windows' "Show animations" off (prefers-reduced-motion).
const CALM = matchMedia("(prefers-reduced-motion: reduce)");
const SKY = {
  snow:   { max: 120, per: 14000, colors: ["#eef7ff"], v: [10, 26], r: [.6, 1.7], a: [.18, .42], sway: [5, 12], twinkle: 0 },
  light:  { max: 70, per: 22000, colors: ["#ffe7a0", "#fff4cf", "#ffd27a"], v: [-6, -14], r: [.6, 1.6], a: [.2, .5], sway: [4, 10], twinkle: .5 },
  embers: { max: 70, per: 22000, colors: ["#ff8a1f", "#ffb347", "#ff6a1a", "#c486ff"], v: [-14, -34], r: [.6, 1.5], a: [.3, .55], sway: [6, 16], twinkle: .6 },
};
const Sky = (() => {
  const calm = CALM;
  let cv = null, ctx = null, flakes = [], raf = 0, last = 0, w = 0, h = 0, wanted = false, kind = SKY.snow;
  const flake = edge => { const z = Math.random(), k = kind, up = k.v[0] < 0;  // depth: far ones are small, slow and faint
    return { x: Math.random() * w, y: edge ? (up ? h + 4 : -4) : Math.random() * h, r: k.r[0] + z * k.r[1], v: k.v[0] + z * k.v[1], a: k.a[0] + z * k.a[1],
             c: k.colors[Math.floor(Math.random() * k.colors.length)], p: Math.random() * 6.28, ps: .3 + Math.random() * .7, sway: k.sway[0] + z * k.sway[1] }; };
  function fit() {
    if (!cv) return;
    const dpr = Math.min(2, devicePixelRatio || 1); w = innerWidth; h = innerHeight;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round(Math.min(kind.max, w * h / kind.per));
    while (flakes.length < n) flakes.push(flake(false)); flakes.length = n;
  }
  function frame(t) {
    if (!wanted || pageHidden()) { raf = 0; return; }  // applySeason() starts it again once you look
    raf = requestAnimationFrame(frame);
    if (t - last < 32) return;
    const dt = Math.min(.1, (t - last) / 1000); last = t;
    ctx.clearRect(0, 0, w, h);
    for (const f of flakes) {
      f.y += f.v * dt; f.p += f.ps * dt;
      if (f.y > h + 4 || f.y < -4) Object.assign(f, flake(true));
      ctx.fillStyle = f.c; ctx.globalAlpha = f.a * (1 - kind.twinkle * (.5 + .5 * Math.sin(f.p * 3)));
      ctx.beginPath(); ctx.arc(f.x + Math.sin(f.p) * f.sway, f.y, f.r, 0, 6.283); ctx.fill();
    }
  }
  function start(name) {
    if (SKY[name] && SKY[name] !== kind) { kind = SKY[name]; flakes = []; if (cv) fit(); }
    wanted = true;
    if (calm.matches) return stop(true);
    if (!cv) {
      cv = document.createElement("canvas"); cv.className = "snow"; cv.setAttribute("aria-hidden", "true");
      ctx = cv.getContext("2d"); document.body.prepend(cv); fit();
      addEventListener("resize", fit);
    }
    cv.style.display = "";
    if (!raf && !pageHidden()) { last = performance.now(); raf = requestAnimationFrame(frame); }
  }
  function stop(keepWanted) {
    wanted = !!keepWanted; cancelAnimationFrame(raf); raf = 0;
    if (cv) { ctx.clearRect(0, 0, w, h); cv.style.display = "none"; }
  }
  calm.addEventListener?.("change", () => { if (wanted) calm.matches ? stop(true) : start(); });
  return { start, stop: () => stop(false) };
})();

// The pictures' own movements (SMIL: turning wreath, crown, rays, portal, falling snow in the globe) stand
// still with Windows' "Show animations" off, like everything else.
function stillPictures() { $$("[data-only] svg, svg[data-only]").forEach(sv => sv.pauseAnimations && (CALM.matches ? sv.pauseAnimations() : sv.unpauseAnimations())); }
CALM.addEventListener?.("change", stillPictures);

// Fairy lights hanging under the menu bar, redrawn to its width.
const Garland = (() => {
  const COLORS = ["#ff3b4e", "#3fd667", "#ffc93d", "#5cc8ff", "#ff8a2a"];
  let el = null, drawnW = 0, ro = null;
  function draw() {
    const nav = $("nav.top"), W = Math.round(nav.getBoundingClientRect().width);
    if (!W || W === drawnW) return; drawnW = W;
    const n = Math.max(2, Math.round(W / 170)), seg = W / n, sag = 22;
    let d = "M0 4", bulbs = "", k = 0;
    for (let i = 0; i < n; i++) {
      const x0 = i * seg, x1 = x0 + seg, cx = x0 + seg / 2, cy = 4 + 2 * sag;
      d += ` Q${cx.toFixed(1)} ${cy} ${x1.toFixed(1)} 4`;
      for (const t of [.14, .38, .62, .86]) {  // a point on the curve, the bulb tilting with the wire a little
        const x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, y = (1 - t) ** 2 * 4 + 2 * (1 - t) * t * cy + t * t * 4;
        const tilt = ((t - .5) * -40).toFixed(0), c = COLORS[k % COLORS.length], delay = -((k * .77) % 3.2).toFixed(2); k++;
        bulbs += `<g class="bulb" style="color:${c}; animation-delay:${delay}s" transform="translate(${x.toFixed(1)} ${(y - 1).toFixed(1)}) rotate(${tilt})">`
          + `<circle cy="11" r="12" fill="url(#g-bulb)"/><rect x="-2.6" y="0" width="5.2" height="4.5" rx="1" fill="#2f4a3a"/>`
          + `<path d="M0 3.6 C4.8 5 5.2 11 0 17 C-5.2 11 -4.8 5 0 3.6 Z" fill="currentColor"/>`
          + `<ellipse cx="-1.6" cy="8" rx="1.1" ry="2.6" fill="#fff" opacity=".55"/></g>`;
      }
    }
    el.innerHTML = `<svg width="${W}" height="52" viewBox="0 0 ${W} 52"><path d="${d}" fill="none" stroke="#3d5f4b" stroke-width="1.6"/>${bulbs}</svg>`;
  }
  return { show(on) {
    if (!on) { if (el) { el.remove(); el = null; drawnW = 0; ro?.disconnect(); } return; }
    if (el) return;
    el = document.createElement("div"); el.className = "deco garland"; el.setAttribute("aria-hidden", "true");
    $("nav.top").appendChild(el); draw();
    if ("ResizeObserver" in window) { ro = ro || new ResizeObserver(() => el && draw()); ro.observe($("nav.top")); }
  } };
})();

/* Christmas decorations, made once the first time the look comes on: pine branches (drawn needle by
   needle from a fixed seed, so they look the same every time), presents, baubles, the advent
   wreath's greenery, and the small pictures the CSS uses along the cards (--x-*). */
function rng(seed) {  // small seeded random numbers (mulberry32)
  return () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const f1 = v => v.toFixed(1);
const svgUrl = (vb, inner) => `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}">${inner}</svg>`)}")`;
const FIR = ["#0d3520", "#1a5a32", "#2d7f47", "#3f9a58"];
function firNeedles(rand, x0, y0, ang, len, s, d) {
  for (let u = 0; u <= len; u += 2.3 * s) {
    const px = x0 + Math.cos(ang) * u, py = y0 + Math.sin(ang) * u, nl = s * (9 + rand() * 4) * (1 - .55 * u / len);
    for (const side of [-1, 1]) {
      const a = ang + side * (.7 + rand() * .5), c = Math.min(3, Math.floor(rand() * 3) + (side < 0 ? 1 : 0));
      d[c] += `M${f1(px)} ${f1(py)}l${f1(Math.cos(a) * nl)} ${f1(Math.sin(a) * nl)}`;
    }
  }
}
function firBranch(seed, x0, y0, ang, len, s = 1, snow = true) {
  const rand = rng(seed), d = ["", "", "", ""];
  let stem = `M${f1(x0)} ${f1(y0)}l${f1(Math.cos(ang) * len)} ${f1(Math.sin(ang) * len)}`, sd = "";
  firNeedles(rand, x0, y0, ang, len, s, d);
  for (let u = len * .16, side = 1; u < len * .8; u += len * (.15 + rand() * .08), side = -side) {
    const tx = x0 + Math.cos(ang) * u, ty = y0 + Math.sin(ang) * u, ta = ang + side * (.5 + rand() * .25), tl = len * (.3 + rand() * .14) * (1 - u / len * .5);
    stem += `M${f1(tx)} ${f1(ty)}l${f1(Math.cos(ta) * tl)} ${f1(Math.sin(ta) * tl)}`;
    firNeedles(rand, tx, ty, ta, tl, s * .8, d);
  }
  if (snow) for (let u = len * .08; u < len * .85; u += len * (.1 + rand() * .08)) {
    const px = x0 + Math.cos(ang) * u, py = y0 + Math.sin(ang) * u - 3 * s, rx = s * (4 + rand() * 4), ry = s * (1.8 + rand() * 1.3);
    sd += `M${f1(px - rx)} ${f1(py)}a${f1(rx)} ${f1(ry)} 0 1 0 ${f1(2 * rx)} 0a${f1(rx)} ${f1(ry)} 0 1 0 ${f1(-2 * rx)} 0`;
  }
  return `<path d="${stem}" stroke="#4a3020" stroke-width="${f1(1.8 * s)}" stroke-linecap="round" fill="none"/>`
    + d.map((p, i) => `<path d="${p}" stroke="${FIR[i]}" stroke-width="${(1.5 * s).toFixed(2)}" stroke-linecap="round" fill="none"/>`).join("")
    + (sd ? `<path d="${sd}" fill="#eef7ff" opacity=".92"/>` : "");
}
function bauble(x, y, r, kind, thread = 0) {
  return (thread ? `<path d="M${x} ${y - r - thread}V${y - r}" stroke="#ffd27a" stroke-opacity=".6" stroke-width=".8"/>` : "")
    + `<rect x="${f1(x - r * .35)}" y="${f1(y - r - 2.2)}" width="${f1(r * .7)}" height="3" rx=".8" fill="url(#g-gold)"/>`
    + `<circle cx="${x}" cy="${y}" r="${r}" fill="url(#g-bauble${kind ? "-" + kind : ""})"/>`
    + `<ellipse cx="${f1(x - r * .35)}" cy="${f1(y - r * .38)}" rx="${f1(r * .28)}" ry="${f1(r * .18)}" fill="#fff" opacity=".7"/>`;
}
const GIFT = { red: ["#d42437", "#8e1027", "#ff5a68", "#ffc94d"], gold: ["#f0b43a", "#a86e14", "#ffd978", "#d42437"], green: ["#2f9a4a", "#1b5e2e", "#4fc46a", "#ffc94d"] };
function gift(x, y, w, h, kind) {  // a present seen from the front-left, with a snowy lid and a bow
  const [body, side, top, rib] = GIFT[kind], dd = w * .34, dy = dd * .55, rw = w * .16, m = x + w / 2;
  const P = (...p) => `<polygon points="${p.map(([a, b]) => f1(a) + "," + f1(b)).join(" ")}"`;
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${body}"/>`
    + P([x + w, y], [x + w + dd, y - dy], [x + w + dd, y + h - dy], [x + w, y + h]) + ` fill="${side}"/>`
    + P([x, y], [x + dd, y - dy], [x + w + dd, y - dy], [x + w, y]) + ` fill="${top}"/>`
    + `<rect x="${f1(m - rw / 2)}" y="${y}" width="${f1(rw)}" height="${h}" fill="${rib}"/>`
    + P([x + w + dd * .42, y - dy * .42], [x + w + dd * .58, y - dy * .58], [x + w + dd * .58, y + h - dy * .58], [x + w + dd * .42, y + h - dy * .42]) + ` fill="${rib}" opacity=".8"/>`
    + P([m - rw / 2, y], [m + rw / 2, y], [m + rw / 2 + dd, y - dy], [m - rw / 2 + dd, y - dy]) + ` fill="${rib}"/>`
    + P([x + dd * .42, y - dy * .42], [x + w + dd * .42, y - dy * .42], [x + w + dd * .58, y - dy * .58], [x + dd * .58, y - dy * .58]) + ` fill="${rib}"/>`
    + `<path d="M${f1(x + 2)} ${f1(y - 1)} q${f1(w * .2)} -4 ${f1(w * .4)} -1 t${f1(w * .45)} -1 l${f1(dd * .7)} ${f1(-dy * .7)} q${f1(-w * .4)} 2 ${f1(-w - dd * .4)} 0 z" fill="#eef7ff" opacity=".9"/>`
    + `<g transform="translate(${f1(m + dd / 2)} ${f1(y - dy / 2)}) scale(${f1(w / 60)})" fill="${rib}">`
    + `<path d="M0 0 C-9 -12 -22 -13 -20 -5 C-19 1 -9 2 0 0 Z M0 0 C9 -12 22 -13 20 -5 C19 1 9 2 0 0 Z" stroke="rgba(0,0,0,.25)" stroke-width=".8"/><ellipse rx="4.5" ry="3.5"/></g>`;
}
function xmasDecorate() {
  const root = document.documentElement.style;
  const flake = `<g fill="none" stroke="#dff1ff" stroke-linecap="round"><path d="M0 -5V5M-4.3 -2.5L4.3 2.5M-4.3 2.5L4.3 -2.5" stroke-width="1.1"/><path d="M-1.4 -3.8L0 -2.6L1.4 -3.8M-1.4 3.8L0 2.6L1.4 3.8M-4.6 -.6L-3.3 -1.9M4.6 .6L3.3 1.9M4.6 -.6L3.3 -1.9M-4.6 .6L-3.3 1.9" stroke-width=".8"/></g>`;
  const wave = "M0 9C14 4 26 4 40 8S66 6 80 7S104 3 120 6S146 5 160 9";
  const holly = `<path d="M0 0C-7 -4 -15 -3 -20 2C-15 2 -14 7 -9 6C-8 10 -3 8 0 0Z" fill="#2f9a3e"/><path d="M0 0C4 -7 11 -11 18 -10C15 -6 17 -2 13 0C14 4 9 5 0 0Z" fill="#46b552"/>`
    + `<path d="M0 0L-15 3M0 0L13 -6" stroke="#1d6b2a" stroke-width=".8"/><g fill="#e3263b"><circle cx="-1.5" cy="3" r="3.4"/><circle cx="4" cy="2" r="3"/><circle cx="1.2" cy="-2" r="2.8"/></g>`
    + `<g fill="#fff" opacity=".6"><circle cx="-2.6" cy="1.9" r="1"/><circle cx="3" cy="1" r=".9"/><circle cx=".2" cy="-3" r=".8"/></g>`;
  const fl = (x, y, sc, o) => `<g transform="translate(${x} ${y}) scale(${sc})" opacity="${o}">${flake}</g>`;
  root.setProperty("--x-drift", svgUrl("0 0 160 16", `<path d="${wave}V16H0Z" fill="#e9f4fa"/><path d="${wave}" fill="none" stroke="#fff" stroke-width="1.4"/>`));
  root.setProperty("--x-holly", svgUrl("-24 -14 48 26", holly));
  root.setProperty("--x-flake", svgUrl("-6 -6 12 12", flake));
  root.setProperty("--x-flakes", svgUrl("0 0 220 160", fl(30, 26, 1.3, .12) + fl(150, 18, .9, .1) + fl(196, 92, 1.6, .09) + fl(84, 120, 1, .1)
    + `<g fill="#fff" opacity=".18"><circle cx="110" cy="60" r="1"/><circle cx="60" cy="84" r=".8"/><circle cx="178" cy="140" r="1"/><circle cx="14" cy="148" r=".7"/></g>`));
  root.setProperty("--x-hat", svgUrl("0 0 40 34", `<path d="M7 25C8 14 15 5 25 4.5C31 4.2 35.5 8 36 14.5L32.6 15.2C31.6 11.6 29.4 10.6 27.8 12C26 13.8 28 19.5 33 25Z" fill="#e3263b"/>`
    + `<path d="M22 25C24 19 26 14 27.8 12C26 13.8 28 19.5 33 25Z" fill="#a3172b"/><rect x="4" y="22.5" width="32" height="8.5" rx="4.25" fill="#f4f8fb"/><circle cx="35" cy="16.5" r="4" fill="#f4f8fb"/>`));
  root.setProperty("--x-gift-ic", svgUrl("0 0 16 16", `<rect x="2" y="7" width="12" height="8" rx="1" fill="#d42437"/><rect x="1" y="4.5" width="14" height="3.2" rx="1" fill="#ff5a68"/>`
    + `<rect x="7" y="4.5" width="2" height="10.5" fill="#fff"/><path d="M8 4.5C6 1 3 1.5 4 3.5C4.8 4.8 7 4.6 8 4.5ZM8 4.5C10 1 13 1.5 12 3.5C11.2 4.8 9 4.6 8 4.5Z" fill="#fff"/>`));
  const star = (x, y, R) => { let p = ""; for (let k = 0; k < 10; k++) { const a = (-90 + 36 * k) * Math.PI / 180, r = k % 2 ? R * .42 : R; p += `${f1(x + r * Math.cos(a))},${f1(y + r * Math.sin(a))} `; } return p; };
  root.setProperty("--x-tree", svgUrl("0 0 92 100", `<circle cx="47" cy="10" r="12" fill="#ffd25a" opacity=".25"/>`
    + `<path d="M47 12L63 37H55L69 59H59L75 83H19L35 59H25L39 37H31Z" fill="#1f6b38"/><path d="M47 12L63 37H55L69 59H59L75 83H47Z" fill="#17552c"/>`
    + `<path d="M31 37L39 40L47 37L55 40L63 37L57 35L47 38L37 35ZM25 59L35 62L47 58L59 62L69 59L61 57L47 60L33 57ZM19 83L33 85L47 81L61 85L75 83L67 80L47 83L27 80Z" fill="#eef7ff" opacity=".85"/>`
    + `<rect x="43" y="83" width="8" height="8" fill="#5a3a22"/>`
    + `<g><circle cx="43" cy="31" r="2.6" fill="#e3263b"/><circle cx="54" cy="49" r="2.8" fill="#ffc94d"/><circle cx="37" cy="52" r="2.6" fill="#e3263b"/><circle cx="60" cy="72" r="2.8" fill="#e3263b"/><circle cx="33" cy="75" r="2.6" fill="#ffc94d"/><circle cx="49" cy="68" r="2.4" fill="#5cc8ff"/></g>`
    + `<g fill="#fff3b0"><circle cx="50" cy="27" r="1"/><circle cx="40" cy="44" r="1"/><circle cx="58" cy="60" r="1"/><circle cx="42" cy="66" r="1"/><circle cx="66" cy="80" r="1"/><circle cx="27" cy="80" r="1"/></g>`
    + `<polygon points="${star(47, 11, 7)}" fill="#ffd25a" stroke="#fff3b0" stroke-width=".6"/>`
    + `<rect x="4" y="82" width="22" height="17" fill="#d42437"/><rect x="13" y="82" width="4" height="17" fill="#ffc94d"/><rect x="3" y="79" width="24" height="4" fill="#ff5a68"/><rect x="13" y="79" width="4" height="4" fill="#ffc94d"/><path d="M15 79C11 72 6 74 9 77ZM15 79C19 72 24 74 21 77Z" fill="#ffc94d"/>`
    + `<rect x="66" y="86" width="20" height="13" fill="#f0b43a"/><rect x="74" y="86" width="4" height="13" fill="#d42437"/><rect x="65" y="83" width="22" height="4" fill="#ffd978"/><rect x="74" y="83" width="4" height="4" fill="#d42437"/>`));

  // The advent wreath turns slowly around the candle. Greenery, baubles, lights and the bow sit on a flat
  // circle that turns and is squashed into the wreath's oval; each ornament turns back and un-squashes, so it
  // stays upright and round, and grows a little in front and shrinks at the back.
  const w = $("#xm-wreath");
  if (w) {
    const rand = rng(7), d = ["", "", "", ""], R = 80, K = 31 / 80, TURN = 30, TAU = Math.PI * 2;
    for (let i = 0; i < 170; i++) {
      const t = i / 170 * TAU;
      for (let j = 0; j < 7; j++) {
        const rr = R * (1 + (rand() - .5) * .27), px = rr * Math.cos(t), py = rr * Math.sin(t);
        const a = rand() * TAU, nl = 9 + rand() * 8, c = Math.min(3, Math.floor(rand() * 4));
        d[c] += `M${f1(px)} ${f1(py)}l${f1(Math.cos(a) * nl)} ${f1(Math.sin(a) * nl)}`;
      }
    }
    const loop = `dur="${TURN}s" repeatCount="indefinite"`, kt = Array.from({ length: 13 }, (_, k) => (k / 12).toFixed(4)).join(";");
    const ride = (a0, art) => {  // an ornament at angle a0 on the turning wreath
      const sc = [], op = [];
      for (let k = 0; k <= 12; k++) { const front = (1 + Math.sin(a0 + k / 12 * TAU)) / 2; sc.push((.62 + .4 * front).toFixed(3)); op.push((.68 + .32 * front).toFixed(2)); }
      return `<g transform="translate(${f1(R * Math.cos(a0))} ${f1(R * Math.sin(a0))})"><g><animateTransform attributeName="transform" type="rotate" from="0" to="-360" ${loop}/>`
        + `<g transform="scale(1 ${(1 / K).toFixed(4)})"><g><animateTransform attributeName="transform" type="scale" values="${sc.join(";")}" keyTimes="${kt}" ${loop}/>`
        + `<animate attributeName="opacity" values="${op.join(";")}" keyTimes="${kt}" ${loop}/>${art}</g></g></g></g>`;
    };
    let out = d.map((p, i) => `<path d="${p}" stroke="${FIR[i]}" stroke-width="1.7" stroke-linecap="round" fill="none" vector-effect="non-scaling-stroke"/>`).join("");
    const kinds = ["", "gold", "green", "", "gold", "green"];
    for (let i = 0; i < 20; i++) out += ride(i / 20 * TAU + .1, `<circle class="blink" r="1.6" fill="#ffe7a0" style="animation-delay:${-(i * .37 % 2.4).toFixed(2)}s"/>`);
    for (let i = 0; i < 12; i++) out += ride(i / 12 * TAU + .32, bauble(0, 0, 6, kinds[i % kinds.length]));
    out += ride(Math.PI / 2, `<g transform="scale(.62)"><path d="M0 0 C-12 -15 -29 -17 -27 -6 C-25.5 2 -12 3 0 0 Z M0 0 C12 -15 29 -17 27 -6 C25.5 2 12 3 0 0 Z" fill="url(#g-ribbon)" stroke="#8e1027" stroke-width="1"/>`
      + `<path d="M-2 2 L-12 18 L-6 16 L-5 22 L2 3 Z M2 2 L12 18 L6 16 L5 22 L-2 3 Z" fill="#c41d3a"/><ellipse rx="5.5" ry="4.5" fill="url(#g-ribbon)" stroke="#8e1027" stroke-width="1"/></g>`);
    w.insertAdjacentHTML("beforeend", `<g transform="translate(120 92) scale(1 ${K.toFixed(4)})"><g><animateTransform attributeName="transform" type="rotate" from="0" to="360" ${loop}/>${out}</g></g>`);
  }

  // pine branches in the menu bar's corners, presents in the window's bottom corners, snow along the bottom
  const add = (cls, host, vb, inner) => {
    const el = document.createElement("div"); el.className = "deco " + cls; el.dataset.only = "christmas"; el.setAttribute("aria-hidden", "true");
    el.innerHTML = `<svg width="100%" height="100%" viewBox="${vb}" preserveAspectRatio="${cls.includes("-r") || cls.endsWith(" r") ? "xMaxYMin" : "xMinYMin"} meet">${inner}</svg>`;
    host.appendChild(el); return el;
  };
  const nav = $("nav.top");
  add("nav-l", nav, "0 0 240 64", firBranch(21, -18, 3, .07, 175, .95) + firBranch(22, -12, -4, .95, 72, .95) + firBranch(23, 60, -8, .5, 60, .8)
    + bauble(132, 30, 5.5, "", 12) + bauble(30, 54, 4.5, "gold", 8));
  add("nav-r", nav, "0 0 230 64", firBranch(31, 248, 3, Math.PI - .07, 185, .95) + firBranch(32, 242, -4, Math.PI - .95, 72, .95) + firBranch(33, 170, -8, Math.PI - .5, 60, .8)
    + bauble(104, 32, 5.5, "gold", 14) + bauble(196, 54, 4.5, "", 8));
  const mound = "M0 150V134C26 124 52 126 84 132C116 138 148 139 184 146L196 150Z";
  add("x-corner l", document.body, "0 0 230 150", firBranch(11, -14, 152, -.98, 150, 1.05) + firBranch(12, -16, 116, -.3, 130, .95)
    + gift(24, 104, 56, 38, "red") + gift(94, 122, 36, 24, "gold") + `<path d="${mound}" fill="#e9f4fa"/>` + `<use href="#x-holly" transform="translate(150 140) scale(.8)"/>`);
  add("x-corner r", document.body, "0 0 230 150", `<g transform="translate(230 0) scale(-1 1)">${firBranch(41, -14, 152, -.98, 150, 1.05) + firBranch(42, -16, 116, -.3, 130, .95)}<path d="${mound}" fill="#e9f4fa"/></g>`
    + gift(126, 100, 58, 42, "gold") + gift(80, 120, 38, 26, "red") + gift(192, 126, 24, 18, "green"));
  const ground = document.createElement("div"); ground.className = "x-ground"; ground.dataset.only = "christmas"; document.body.appendChild(ground);
}

function renderSeasonField() {
  const sel = $("#s-season"); if (!sel || !S) return;
  const ready = SEASONS.filter(s => s.ready), pick = S.settings.season_theme || "auto";
  const opts = [["auto", "Automatic (follows the calendar)"], ["off", "Off"], ...ready.map(s => [s.id, `Always ${s.name}`])];
  const sig = opts.map(o => o[0]).join() + pick;
  if (sel.dataset.sig !== sig) { sel.innerHTML = opts.map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join(""); sel.value = pick; sel.dataset.sig = sig; }
  const cur = seasonNow();
  const others = ready.filter(s => s !== cur);
  $("#season-hint").innerHTML =
    (cur ? `Showing the <b>${esc(cur.name)}</b> look${seasonPreview ? " (preview, not saved)" : ""}.` : "Plain look right now.")
    + ` Automatic: ${ready.map(s => `${esc(s.name)}, ${esc(s.when)}`).join("; ")}.`
    + (others.length ? ` Preview: ${others.map(s => `<a href="#" data-season-preview="${s.id}">${esc(s.name)}</a>`).join(" · ")}.` : "")
    + (seasonPreview ? ` <a href="#" data-season-preview="">Stop preview</a>.` : "")
    + (matchMedia("(prefers-reduced-motion: reduce)").matches ? " Snow stays off because Windows' animations are off." : "");
}
