// Bus Reminder: 1) keeps this browser connected and shows reminders on it, 2) the dashboard card.
const LS = "busReminderScreen";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const root = () => document.querySelector("home-assistant");
const shared = (window.busReminder = window.busReminder || {}); // a kiosk may set paused while its display is off

const T = {
  en: { title: "Buses", ago: "updated {n} s ago", wait: "Updating…", none: "Nothing is coming right now", min: "min", at: "at {t}", soon: "Arriving", next: "next", every: ["every", "min"], about: "approximately", unknown: "time unknown", add: "Add a stop in Settings → Devices & services → Bus Reminder", f_title: "Title", f_language: "Language", f_entities: "Stops (empty = all)", f_device: "Name of this device in the reminder settings" },
  ru: { title: "Автобусы", ago: "обновлено {n} с назад", wait: "Обновляется…", none: "Сейчас ничего не едет", min: "мин", at: "в {t}", soon: "Подъезжает", next: "следующий", every: ["раз в", "мин"], about: "примерно", unknown: "время неизвестно", add: "Добавьте остановку: Настройки → Устройства и службы → Bus Reminder", f_title: "Заголовок", f_language: "Язык", f_entities: "Остановки (пусто = все)", f_device: "Имя этого устройства в настройках напоминаний" },
  uz: { title: "Avtobuslar", ago: "{n} soniya oldin yangilandi", wait: "Yangilanmoqda…", none: "Hozir avtobus yoʻq", min: "daqiqa", at: "{t} da keladi", soon: "Kelyapti", next: "keyingisi", every: ["", "daqiqada bir"], about: "taxminan", unknown: "vaqti nomaʼlum", add: "Bekat qoʻshing: Sozlamalar → Qurilmalar va xizmatlar → Bus Reminder", f_title: "Sarlavha", f_language: "Til", f_entities: "Bekatlar (boʻsh = hammasi)", f_device: "Bu qurilmaning eslatma sozlamalaridagi nomi" },
};
const lang = (code) => { const c = String(code || "en").split("-")[0].toLowerCase(); return T[c] ? c : "en"; };

const COLORS = [["#16a34a", "#0b7a34"], ["#2563eb", "#1741a6"], ["#ea6a0c", "#b84a06"], ["#9333ea", "#6b21a8"], ["#db2777", "#9d174d"], ["#0891b2", "#0e6479"], ["#dc2626", "#991b1b"], ["#a16207", "#713f12"]];
const bus = (line, [a, b] = COLORS[0]) => {
  const n = String(line).length, fit = n > 5 ? ' textLength="39" lengthAdjust="spacingAndGlyphs"' : "";
  return `<svg viewBox="0 0 132 74" aria-hidden="true"><defs><linearGradient id="g${a.slice(1)}" x2="0" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>
<linearGradient id="glass" x2="1" y2="1"><stop stop-color="#e6f4ff"/><stop offset="1" stop-color="#9cc9ea"/></linearGradient></defs>
<ellipse cx="66" cy="69" rx="58" ry="4" opacity=".13"/><rect x="34" y="3" width="44" height="7" rx="3" fill="${b}"/>
<path d="M12 8h98c9 0 14 5 15.5 14l3 22v13c0 3-2 5-5 5H10c-3 0-5-2-5-5V15c0-4 3-7 7-7z" fill="url(#g${a.slice(1)})"/><path d="M5 46h123.500v5H5z" fill="#fff" opacity=".85"/>
<rect x="11" y="15" width="19" height="19" rx="3" fill="url(#glass)"/><rect x="81" y="15" width="16" height="43" rx="2.500" fill="url(#glass)" stroke="${b}" stroke-width="1.500"/><path d="M89 15v43" stroke="${b}" stroke-width="1.500"/>
<path d="M102 15h9c5 0 8 3 9 8l2.500 15H102z" fill="url(#glass)"/><rect x="34" y="14" width="43" height="21" rx="3.500" fill="#14181f"/>
<text x="55.500" y="30.300" text-anchor="middle" font-family="Roboto,Arial,sans-serif" font-weight="800" font-size="${[17, 17, 17, 17, 15, 12][n] || 11}" fill="#ffc83d"${fit}>${esc(line)}</text>
<rect x="123" y="47" width="6" height="6" rx="2" fill="#ffe08a"/><rect x="4" y="47" width="4" height="6" rx="1.500" fill="#ff6b5e"/>
<g fill="#1c2027"><circle cx="31" cy="61" r="9.500"/><circle cx="108" cy="61" r="9.500"/></g><g fill="#d5dae1"><circle cx="31" cy="61" r="4.500"/><circle cx="108" cy="61" r="4.500"/></g></svg>`;
};

// ---------------------------------------------------------------- reminder window
const WINDOW_CSS = `
dialog{all:initial;position:fixed;inset:0;box-sizing:border-box;width:100%;height:100%;max-width:none;max-height:none;margin:0;border:0;background:rgba(8,14,26,.72);display:none;overflow:auto;
 padding:max(8px,env(safe-area-inset-top)) max(8px,env(safe-area-inset-right)) max(8px,env(safe-area-inset-bottom)) max(8px,env(safe-area-inset-left));z-index:2147483647;font-family:var(--ha-font-family-body,Roboto,"Segoe UI",Arial,sans-serif)}
dialog[open]{display:flex;outline:none}dialog::backdrop{background:transparent}
.w{--bg:#fff;--fg:#101828;--dim:#526077;--soft:#e9eef6;margin:auto;box-sizing:border-box;width:100%;max-width:34em;font-size:16px;font-size:clamp(12px,min(2.7vw + 5px,3.3vh),40px);line-height:1.3;padding:1.2em;border-radius:1.4em;background:var(--bg);color:var(--fg);text-align:center;
 display:grid;gap:.5em 1.2em;grid-template-columns:minmax(0,1fr);overflow-wrap:anywhere;box-shadow:0 1em 3em rgba(0,0,0,.4)}
.dark{--bg:#1b212c;--fg:#f2f5fa;--dim:#aab6c8;--soft:#2c3544}
svg{display:block;width:min(9em,60%);margin:0 auto}
.t{font-size:1.35em;font-weight:700}.m{font-size:3.1em;font-weight:800;line-height:1.05;color:#16a34a;font-variant-numeric:tabular-nums}.dark .m{color:#4ade80}.a{color:var(--dim);font-size:1.05em}
.b{display:flex;flex-wrap:wrap;gap:.7em;margin-top:.5em}
button{all:unset;box-sizing:border-box;flex:1 1 11em;min-width:0;min-height:48px;padding:.6em .8em;border-radius:1em;cursor:pointer;text-align:center;font-weight:700;font-size:1.1em;background:var(--soft);color:var(--fg);touch-action:manipulation;-webkit-tap-highlight-color:transparent}
button small{display:block;font-weight:500;font-size:max(11px,.72em);opacity:.85}button.ok{background:#15803d;color:#fff}button:active{filter:brightness(.88)}button:focus-visible{outline:3px solid #60a5fa;outline-offset:2px}
.s{color:var(--dim);font-size:max(11px,.85em)}.s[hidden]{display:none}
@media (max-height:520px) and (min-aspect-ratio:4/3){.w{max-width:52em;font-size:clamp(13px,min(1.7vw,4.6vh),24px);grid-template-columns:minmax(0,2fr) minmax(0,3fr);align-items:center;padding:1em}.v{grid-row:1/4}.b,.s{grid-column:1/-1}}`;

shared.paused ??= false;
shared.name ??= "";

const reminder = {
  answered: new Map(),
  build() {
    const host = document.createElement("bus-reminder-window");
    this.root = host.attachShadow({ mode: "open" });
    this.root.innerHTML = `<style>${WINDOW_CSS}</style><dialog aria-labelledby="t" tabindex="-1" autofocus><div class="w"><div class="v"></div><div class="t" id="t"></div><div class="m" role="timer"></div><div class="a"></div>
<div class="b"><button class="ok"></button><button class="next"></button></div><div class="s" hidden>🔊 <span></span></div></div></dialog>`;
    document.body.append(host);
    this.$ = (s) => this.root.querySelector(s);
    this.box = this.$("dialog");
    this.$(".ok").onclick = () => this.answer("ok");
    this.$(".next").onclick = () => this.answer("next");
    this.box.addEventListener("cancel", (e) => e.preventDefault());
    this.box.addEventListener("pointerdown", () => this.blocked && this.play());
    this.audio = new Audio();
    this.audio.onended = () => this.signal("spoken");
  },
  signal(state) { window.dispatchEvent(new CustomEvent("bus-reminder", { detail: { state } })); },
  show(p) {
    if (this.answered.has(p.key)) return link.send({ type: "bus_reminder/state", key: p.key, answer: this.answered.get(p.key) });
    if (!this.root) this.build();
    const fresh = this.p?.key !== p.key;
    this.p = p;
    this.skew = p.now - Date.now() / 1000;
    const button = (c, text, hint) => { this.$(c).innerHTML = `${esc(text)}<small>${esc(hint)}</small>`; };
    this.$(".w").lang = p.lang;
    this.$(".w").classList.toggle("dark", !!root()?.hass?.themes?.darkMode);
    this.$(".v").innerHTML = bus(p.line, COLORS[0]);
    this.$(".t").textContent = p.title;
    this.$(".a").textContent = p.at;
    this.$(".s span").textContent = p.sound;
    button(".ok", p.ok, p.ok_hint); button(".next", p.next, p.next_hint);
    if (!this.box.open) { try { this.box.showModal(); this.box.focus(); } catch { this.box.setAttribute("open", ""); } }
    clearInterval(this.timer);
    this.timer = setInterval(() => this.tick(), 1000);
    this.tick();
    if (fresh) this.signal("show");
    link.send({ type: "bus_reminder/state", shown: p.key });
    if (fresh && p.speak) this.play();
  },
  tick() {
    const left = this.p.arrival - Date.now() / 1000 - this.skew;
    if (left < -40) return this.hide(); // also when the connection was lost
    const m = Math.round(left / 60), text = m < 1 ? this.p.soon : this.p.min.replace("{n}", m);
    if (this.$(".m").textContent !== text) this.$(".m").textContent = text;
    if (document.hidden) { // catches the eye in the tab bar
      this.title ??= document.title;
      document.title = document.title === this.title ? `🚌 ${this.p.line} · ${text}` : this.title;
    } else this.untitle();
  },
  untitle() { if (this.title != null) { document.title = this.title; this.title = null; } },
  async play() {
    this.blocked = false;
    try {
      const url = new URL(this.p.voice, link.base).href;
      if (this.audio.src !== url) this.audio.src = url;
      this.audio.currentTime = 0;
      await this.audio.play();
    } catch (e) { this.blocked = e.name === "NotAllowedError"; }
    this.$(".s").hidden = !this.blocked;
  },
  answer(a) {
    this.answered.set(this.p.key, a); // sent again if the connection is lost right now
    link.send({ type: "bus_reminder/state", key: this.p.key, answer: a });
    this.hide();
  },
  hide() {
    if (!this.p) return;
    clearInterval(this.timer);
    this.audio.pause();
    this.blocked = false;
    this.$(".s").hidden = true;
    if (this.box.close && this.box.open) this.box.close(); else this.box.removeAttribute("open");
    this.untitle();
    this.p = null;
    this.signal("hide");
  },
};

// Safari allows sound only for an element that was started by a tap once
if (/AppleWebKit/.test(navigator.userAgent) && !/Chrome|Android/.test(navigator.userAgent)) {
  document.addEventListener("pointerup", () => {
    if (!reminder.root) reminder.build();
    if (reminder.p) return;
    reminder.audio.src = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";
    reminder.audio.play().catch(() => {});
  }, { once: true });
}

// ---------------------------------------------------------------- connection
// Home Assistant closes its own connection in hidden tabs after 5 minutes, reminders need one that stays.
const deviceName = () => {
  const u = navigator.userAgent, app = u.match(/Home Assistant\/\S+ \(Android[^;]*; ([^);]+)/);
  if (app) return app[1].trim();
  const os = /iPad/.test(u) || (/Macintosh/.test(u) && navigator.maxTouchPoints > 1) ? "iPad" : /iPhone/.test(u) ? "iPhone" : /Android/.test(u) ? "Android" : /Windows/.test(u) ? "Windows" : /Mac OS/.test(u) ? "Mac" : /CrOS/.test(u) ? "ChromeOS" : "Linux";
  const br = /Home Assistant\//.test(u) ? "Home Assistant" : /Edg/.test(u) ? "Edge" : /OPR\//.test(u) ? "Opera" : /YaBrowser/.test(u) ? "Yandex" : /SamsungBrowser/.test(u) ? "Samsung" : /Firefox|FxiOS/.test(u) ? "Firefox" : /Chrome|CriOS/.test(u) ? "Chrome" : "Safari";
  return `${br} · ${os}`;
};
const screenId = () => {
  let id;
  try { id = localStorage.getItem(LS); } catch { /* storage is blocked */ }
  if (!/^[0-9a-f]{32}$/.test(id || "")) {
    id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
    try { localStorage.setItem(LS, id); } catch { /* new id on the next visit */ }
  }
  return id;
};

const link = {
  tries: 0, n: 1,
  get base() { return root()?.hass?.auth?.data?.hassUrl || location.origin; },
  send(m) {
    if (!this.ready) return false;
    this.ws.send(JSON.stringify({ id: ++this.n, ...m }));
    return true;
  },
  later(seconds) { clearTimeout(this.wait); this.wait = setTimeout(() => this.open(), seconds * 1000); },
  drop(seconds) {
    const ws = this.ws;
    this.ws = null; this.ready = false;
    if (ws) { ws.onmessage = ws.onclose = ws.onerror = null; try { ws.close(); } catch { /* closed already */ } }
    this.later(seconds ?? [1, 2, 5, 10][Math.min(this.tries++, 3)]);
  },
  async open() {
    if (this.ws || this.busy) return;
    const auth = root()?.hass?.auth;
    if (!auth?.wsUrl) return this.later(1);
    this.busy = true;
    try {
      if (auth.expired || this.denied) await auth.refreshAccessToken();
      this.denied = false;
      const ws = (this.ws = new WebSocket(auth.wsUrl));
      this.pinged = false;
      ws.onclose = ws.onerror = () => this.drop();
      ws.onmessage = (e) => { this.pinged = false; this.got(JSON.parse(e.data), auth); };
    } catch { this.later([5, 15, 30][Math.min(this.tries++, 2)]); }
    this.busy = false;
  },
  got(m, auth) {
    if (m.type === "auth_required") this.ws.send(JSON.stringify({ type: "auth", access_token: auth.accessToken }));
    else if (m.type === "auth_invalid") { this.denied = true; this.drop(60); } // slowly: failed logins may ban the address
    else if (m.type === "auth_ok") {
      this.ready = true;
      this.sub = ++this.n;
      this.ws.send(JSON.stringify({ id: this.sub, type: "bus_reminder/screen", screen: screenId(), name: deviceName(), agent: navigator.userAgent.slice(0, 400), visible: !document.hidden }));
    } else if (m.id === this.sub && m.type === "result") { if (m.success) this.tries = 0; else this.drop(15); }
    else if (m.id === this.sub && m.type === "event") this.event(m.event);
  },
  event(e) {
    if (e.name) {
      shared.name = e.name;
      const wanted = this.newName; // the connection was replaced before the new name arrived: send it once more
      this.newName = null;
      if (wanted && wanted.slice(0, 40) !== e.name) this.send({ type: "bus_reminder/state", name: wanted });
    }
    if (e.notice != null) this.notice(e.notice);
    if (e.show) reminder.show(e.show);
    if (e.hide) reminder.hide();
    if (e.bye) this.drop(1);
  },
  notice(text) { // Home Assistant's own message bar
    if (text === (this.shownNotice || "")) return;
    this.shownNotice = text;
    root()?.dispatchEvent(new CustomEvent("hass-notification", { detail: text ? { message: text, duration: -1, dismissable: true } : { message: "", duration: 0 } }));
  },
  check() {
    if (!this.ws) return;
    if (this.pinged) return this.drop(0);
    if (this.send({ type: "ping" })) this.pinged = true;
  },
};
shared.rename = (name) => { link.newName = name.trim(); link.send({ type: "bus_reminder/state", name }); };
document.addEventListener("visibilitychange", () => {
  link.send({ type: "bus_reminder/state", visible: !document.hidden });
  if (!document.hidden) { link.ws ? link.check() : link.later(0); if (reminder.p) reminder.tick(); }
});
window.addEventListener("online", () => link.drop(0));
setInterval(() => link.check(), 25000);
link.open();

// ---------------------------------------------------------------- card
const CARD_CSS = `:host{display:block;height:100%;container:bus-card/inline-size}ha-card{box-sizing:border-box;height:100%;padding:14px;display:flex;flex-direction:column;gap:12px;overflow:auto;color:var(--primary-text-color)}
ha-card.panel{height:auto;overflow:visible;min-height:calc(100vh - var(--header-height,56px) - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px));min-height:calc(100dvh - var(--header-height,56px) - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px));background:none;border:0;border-radius:0;box-shadow:none}
.h{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 14px}.h b{font-size:22px;overflow-wrap:anywhere}.h .u{margin-left:auto;font-size:14px;color:var(--secondary-text-color)}.h .c{font-size:22px;font-weight:700;font-variant-numeric:tabular-nums}
@container bus-card (max-width:430px){.h .c{margin-left:auto}.h .u{order:1;flex-basis:100%;margin:0}}
.g{flex:1;display:grid;grid-template-columns:repeat(var(--cols,1),minmax(0,1fr));grid-auto-rows:1fr;gap:12px}.g.single{grid-auto-rows:auto}
.k{container-type:inline-size;min-width:0;display:flex;flex-direction:column;gap:8px;box-sizing:border-box}.panel .k{padding:12px;border-radius:18px;background:var(--card-background-color,#fff);box-shadow:0 2px 10px rgba(20,40,80,.1)}
.n{display:flex;align-items:center;gap:8px;font-size:18px;font-size:clamp(16px,5cqi,26px);font-weight:600;line-height:1.25;overflow-wrap:anywhere}.n svg{width:1.3em;height:1.6em;flex:none}
.q{flex:1 0 auto;box-sizing:border-box;display:grid;grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"i d m" "i v m" "p p p";align-content:center;align-items:center;gap:2px 10px;padding:9px 12px;border-radius:14px;background:rgba(128,128,128,.1);background:color-mix(in srgb,var(--r) 10%,var(--card-background-color,#fff))}
.i{grid-area:i;width:22cqi;min-width:56px;max-width:150px}.i svg{display:block;width:100%}
.d{grid-area:d;align-self:end;font-size:15px;font-size:clamp(14px,4cqi,22px);line-height:1.2;color:var(--secondary-text-color);overflow-wrap:anywhere}
.v{grid-area:v;align-self:start;font-size:19px;font-size:clamp(16px,5.4cqi,30px);line-height:1.2;font-weight:700;font-variant-numeric:tabular-nums}.v small{font-size:.68em;font-weight:500;color:var(--secondary-text-color)}
.m{grid-area:m;text-align:right;font-size:34px;font-size:clamp(26px,9.500cqi,60px);font-weight:800;line-height:1;color:var(--r);color:color-mix(in srgb,var(--r) 80%,var(--primary-text-color));font-variant-numeric:tabular-nums}.m small{display:block;font-size:13px;font-size:max(12px,.34em);font-weight:600;margin:3px 0 0 auto;max-width:8em}.m .f{margin:0 0 3px auto}.m.z{font-size:17px;font-size:clamp(15px,4.8cqi,30px)}
.p{grid-area:p;display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;margin-top:5px}.x{flex:1 1 80px;height:6px;border-radius:3px;background:rgba(128,128,128,.25);overflow:hidden}.x i{display:block;height:100%;border-radius:3px;background:var(--r);transform-origin:left;transition:transform .6s}
.e{font-size:14px;font-size:clamp(13px,3.7cqi,20px);color:var(--secondary-text-color);font-variant-numeric:tabular-nums}.e b{color:var(--primary-text-color)}
.panel .q.one{grid-template-areas:"d d d" "i . m" "v v v" "p p p";row-gap:6px}.panel .q.one .i{width:36cqi;max-width:260px}.panel .q.one .m{font-size:clamp(34px,14cqi,96px)}.panel .q.one .m small{font-size:max(12px,.28em)}.panel .q.one .m.z{font-size:clamp(20px,7cqi,48px)}
@container (max-width:290px){.q,.panel .q.one{grid-template-columns:auto minmax(0,1fr);grid-template-areas:"i m" "d d" "v v" "p p"}.d,.v{align-self:auto}.i{min-width:44px}.m.z,.panel .q.one .m.z{font-size:13px}}
.j{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;padding:14px;color:var(--secondary-text-color);font-size:16px}`;
const STOP = `<svg viewBox="0 0 32 40" aria-hidden="true"><path d="M16 26v13" stroke="#8a94a3" stroke-width="3" stroke-linecap="round"/><rect x="3" y="2" width="26" height="25" rx="7" fill="#1f6feb"/><rect x="9" y="7" width="14" height="13" rx="3" fill="#fff"/><path d="M11 10h10v5H11z" fill="#1f6feb"/><circle cx="12.500" cy="20.500" r="1.800" fill="#fff"/><circle cx="19.500" cy="20.500" r="1.800" fill="#fff"/></svg>`;
const REFRESH = 40, STALE = 180, natural = (a, b) => a.localeCompare(b, "en", { numeric: true });

class BusReminderCard extends HTMLElement {
  static getStubConfig() { return {}; }
  static getConfigElement() { return document.createElement("bus-reminder-card-editor"); }
  getCardSize() { return 3 + 3 * (this.found?.length || 1); }
  getGridOptions() { return { columns: 12, min_columns: 4, rows: "auto" }; }

  setConfig(config) {
    if (config.entities && !Array.isArray(config.entities)) throw new Error("entities must be a list");
    this.config = config;
    this.html = null;
    if (this._hass) this.hass = this._hass;
  }
  set layout(v) { this._panel = v === "panel"; this.html = null; this.draw(); }
  set hass(h) {
    this._hass = h;
    if (!this.config) return;
    const ids = this.config.entities?.length ? this.config.entities : Object.keys(h.entities || {}).filter((i) => h.entities[i].platform === "bus_reminder" && h.entities[i].translation_key === "stop");
    const found = ids.map((i) => h.states[i]).filter(Boolean);
    const zone = h.locale?.time_zone === "local" ? undefined : h.config.time_zone, l = lang(this.config.language || h.language);
    if (this.found && zone === this.zone && l === this.l && found.length === this.found.length && found.every((s, i) => s === this.found[i])) return;
    if (!this.clock || zone !== this.zone) this.clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: zone });
    Object.assign(this, { found, zone, l });
    this.draw();
  }
  connectedCallback() {
    this.timer = setInterval(() => { this.draw(); this.refresh(); }, 1000);
    this.size = new ResizeObserver(([e]) => { this.width = e.contentRect.width; this.columns(); });
    this.size.observe(this);
    this.draw();
  }
  disconnectedCallback() { clearInterval(this.timer); this.size.disconnect(); }
  columns() { // as many as fit, preferably without an empty place in the last row
    const g = this.shadowRoot?.querySelector(".g"), n = this.found?.length || 1;
    if (!g || !this.width) return;
    const max = Math.max(1, Math.min(n, 4, Math.floor((this.width - 16) / 350)));
    let c = max;
    while (c > max * 0.6 && n % c) c--;
    g.style.setProperty("--cols", n % c ? max : c);
    g.classList.toggle("single", c < 2);
  }
  refresh() { // only while somebody can see the card
    const now = Date.now();
    if (document.hidden || shared.paused || !this._hass || now - (this.asked || 0) < REFRESH * 1000) return;
    this.asked = now;
    this._hass.callWS({ type: "bus_reminder/refresh" }).catch(() => {});
  }
  draw() {
    if (!this.found || !this.isConnected) return;
    const t = T[this.l], now = Date.now() / 1000, at = (s) => this.clock.format(s * 1000), newest = Math.max(0, ...this.found.map((s) => s.attributes.updated || 0));
    const lines = [...new Set(this.found.flatMap((s) => (s.attributes.rows || []).map((r) => r.r)))].sort(natural);
    this.known = [...new Set([...(this.known || []), ...lines])].sort(natural); // a line keeps its colour when it disappears for a while
    const stops = this.found.map((s) => this.stop(s, now, at, t));
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    if (this.html?.length !== stops.length) {
      this.shadowRoot.innerHTML = `<style>${CARD_CSS}</style><ha-card class="${this._panel ? "panel" : ""}"><div class="h"><b>${esc(this.config.title || t.title)}</b><span class="u"></span><span class="c"></span></div>
<div class="g">${stops.map(() => '<div class="k"></div>').join("") || `<div class="j">${t.add}</div>`}</div></ha-card>`;
      this.html = stops.map(() => "");
      this.columns();
    }
    const put = (s, x) => { const e = this.shadowRoot.querySelector(s); if (e.textContent !== x) e.textContent = x; };
    put(".c", at(now));
    put(".u", !stops.length ? "" : !newest || now - newest > STALE ? t.wait : t.ago.replace("{n}", Math.max(0, Math.round(now - newest))));
    const boxes = this.shadowRoot.querySelectorAll(".k");
    stops.forEach((h, i) => { if (h !== this.html[i]) { this.html[i] = h; boxes[i].innerHTML = h; } });
  }
  stop(s, now, at, t) {
    const a = s.attributes, rows = a.rows || [];
    const body = !a.updated || now - a.updated > STALE ? `<div class="j">${t.wait}</div>` : !rows.length ? `<div class="j">${t.none}</div>` : rows.map((r) => this.row(r, rows.length < 2, now, at, t)).join("");
    return `<div class="n">${STOP}<span>${esc(a.stop_name)}</span></div>${body}`;
  }
  row(r, one, now, at, t) {
    const v = r.v.filter((x) => x > now - 30), m = v.length ? Math.floor((v[0] - now) / 60) : null, color = COLORS[this.known.indexOf(r.r) % COLORS.length];
    const big = m === null ? (r.h ? `<div class="m">${t.every[0] && `<small class="f">${t.every[0]}</small>`}${r.h}<small>${t.every[1]}</small></div>` : '<div class="m">—</div>') : m < 1 ? `<div class="m z">${t.soon}</div>` : `<div class="m">${m}<small>${t.min}</small></div>`;
    const time = m === null ? `<small>${r.h ? t.about : t.unknown}</small>` : t.at.split("{t}").map((x) => (x.trim() ? `<small>${x}</small>` : x)).join(at(v[0]));
    const next = v[1] ? `<span class="e">${t.next} <b>${at(v[1])}</b> · ${Math.floor((v[1] - now) / 60)} ${t.min}</span>` : "";
    const part = m === null ? 0 : Math.round(Math.min(1, Math.max(0.03, 1 - (v[0] - now) / 1200)) * 50) / 50;
    return `<div class="q${one ? " one" : ""}" style="--r:${color[0]}"><div class="i">${bus(r.r, color)}</div><div class="d">→ ${esc(r.y)}</div><div class="v">${time}</div>${big}<div class="p"><div class="x"><i style="transform:scaleX(${part})"></i></div>${next}</div></div>`;
  }
}

class BusReminderCardEditor extends HTMLElement {
  setConfig(c) { this.config = c; this.draw(); }
  set hass(h) { this._hass = h; this.draw(); }
  async draw() {
    if (!this._hass || !this.config) return;
    const t = T[lang(this._hass.language)];
    if (!this.form) {
      this.form = document.createElement("ha-form");
      this.form.computeLabel = (s) => t[`f_${s.name}`];
      this.form.schema = [
        { name: "title", selector: { text: {} } },
        { name: "language", selector: { select: { mode: "dropdown", options: [{ value: "uz", label: "Oʻzbekcha" }, { value: "ru", label: "Русский" }, { value: "en", label: "English" }] } } },
        { name: "entities", selector: { entity: { multiple: true, filter: { integration: "bus_reminder", domain: "sensor" } } } },
        { name: "device", selector: { text: {} } },
      ];
      this.form.addEventListener("value-changed", (e) => {
        e.stopPropagation();
        const { device, ...config } = e.detail.value;
        if (device !== this.device) {
          this.device = device;
          clearTimeout(this.wait);
          this.wait = setTimeout(() => device?.trim() && shared.rename(device.trim()), 800);
          this.draw();
        }
        for (const k of Object.keys(config)) if (config[k] === "" || config[k] == null || config[k].length === 0) delete config[k];
        if (JSON.stringify(config) !== JSON.stringify(this.config)) this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this.form);
    }
    this.device ??= shared.name;
    this.form.hass = this._hass;
    this.form.data = { ...this.config, device: this.device };
  }
}

if (!customElements.get("bus-reminder-card")) {
  customElements.define("bus-reminder-card", BusReminderCard);
  customElements.define("bus-reminder-card-editor", BusReminderCardEditor);
  (window.customCards ||= []).push({ type: "bus-reminder-card", name: "Bus Reminder", description: "Live arrival times at your stops", preview: true });
}
