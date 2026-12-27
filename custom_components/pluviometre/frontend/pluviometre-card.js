/* Rain card of the Pluviomètre integration. */
const TEXT = {
  fr: {
    title: "Pluie", today: "Aujourd'hui", yesterday: "Hier", month: "Ce mois", year: "Cette année",
    raining: "Il pleut", dry: "Pas de pluie", last: "Dernière pluie",
    hour_view: "Heures", day_view: "Jours", month_view: "Mois", year_view: "Années",
    none: "Aucun pluviomètre trouvé. Ajoute d'abord l'intégration Pluviomètre.",
    error: "Historique indisponible", empty: "Pas encore d'historique", entity: "Capteur « Pluie totale »",
    description: "Pluie du jour, du mois, de l'année et historique",
  },
  en: {
    title: "Rain", today: "Today", yesterday: "Yesterday", month: "This month", year: "This year",
    raining: "Raining", dry: "No rain", last: "Last rain",
    hour_view: "Hours", day_view: "Days", month_view: "Months", year_view: "Years",
    none: "No rain gauge found. Add the Pluviomètre integration first.",
    error: "History unavailable", empty: "No history yet", entity: "“Total rain” sensor",
    description: "Rain today, this month, this year and history",
  },
};
const VIEWS = { hour: 24, day: 30, month: 12, year: 5 };
const words = (hass) => TEXT[(hass?.locale?.language || navigator.language || "en").split("-")[0]] || TEXT.en;

const STYLE = `
  :host { --rain: #2a78d6; display: block; height: 100%; }
  :host([dark]) { --rain: #3987e5; }
  ha-card { padding: 16px; box-sizing: border-box; height: 100%; container-type: inline-size; }
  .head { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .title { font-size: 1.15rem; font-weight: 500; flex: 1; }
  .state { color: var(--secondary-text-color); font-size: .85rem; display: flex; align-items: center; gap: 4px; }
  .state ha-icon { --mdc-icon-size: 18px; }
  .state.wet ha-icon { color: var(--rain); }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
  @container (max-width: 420px) { .tiles { grid-template-columns: repeat(2, 1fr); } }
  button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; }
  button:focus-visible, .col:focus-visible { outline: 2px solid var(--rain); outline-offset: 1px; }
  .tile { text-align: left; padding: 10px 12px; border-radius: 10px; background: var(--secondary-background-color); }
  .tile span { display: block; color: var(--secondary-text-color); font-size: .8rem; }
  .tile b { font-size: 1.35rem; font-weight: 500; }
  .tile small { color: var(--secondary-text-color); }
  .tabs { display: flex; gap: 4px; margin: 16px 0 8px; }
  .tabs button { padding: 6px 12px; border-radius: 16px; font-size: .85rem; color: var(--secondary-text-color); }
  .tabs button[aria-pressed=true] { background: var(--secondary-background-color); color: var(--primary-text-color); font-weight: 500; }
  .plot { display: grid; grid-template-columns: auto 1fr; column-gap: 8px; }
  .axis { position: relative; min-width: 28px; font-size: .7rem; color: var(--secondary-text-color); }
  .axis span { position: absolute; right: 0; transform: translateY(50%); white-space: nowrap; }
  .bars { position: relative; height: 150px; display: flex; border-bottom: 1px solid var(--divider-color); }
  .line { position: absolute; left: 0; right: 0; border-top: 1px solid var(--divider-color); opacity: .6; pointer-events: none; }
  .col { flex: 1; min-width: 0; display: flex; align-items: flex-end; justify-content: center; position: relative; }
  .bar { width: calc(100% - 2px); max-width: 24px; background: var(--rain); border-radius: 4px 4px 0 0; }
  .col:hover .bar, .col:focus .bar { filter: brightness(1.15); }
  .labels { grid-column: 2; display: flex; font-size: .7rem; color: var(--secondary-text-color); height: 18px; padding-top: 4px; }
  .labels span { flex: 1; min-width: 0; display: flex; justify-content: center; white-space: nowrap; overflow: visible; }
  .tip { position: absolute; bottom: 100%; transform: translate(-50%, 24px); z-index: 1; pointer-events: none; white-space: nowrap;
    padding: 4px 8px; border-radius: 6px; font-size: .8rem; background: var(--primary-text-color); color: var(--card-background-color); }
  .note { color: var(--secondary-text-color); font-size: .85rem; margin: 0; }
`;

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

class PluviometreCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._view = "day";
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    const t = words(document.querySelector("home-assistant")?.hass);
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "entity", selector: { entity: { filter: { integration: "pluviometre", domain: "sensor" } } } },
      ],
      computeLabel: (field) => (field.name === "entity" ? t.entity : undefined),
    };
  }

  setConfig(config) {
    this._config = config || {};
    this._key = undefined;
    this._rows = undefined;
    this._failed = false;
    if (this._hass) this.hass = this._hass;
  }

  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  connectedCallback() {
    this._timer = setInterval(() => this._load(), 300000);
    if (this._hass) this._load();
  }

  disconnectedCallback() { clearInterval(this._timer); }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const ids = this._entities();
    this.toggleAttribute("dark", !!hass.themes?.darkMode);
    const key = JSON.stringify([hass.locale, Object.values(ids).map((id) => hass.states[id]?.state)]);
    if (key === this._key) return;
    const total = ids.total && hass.states[ids.total]?.state;
    this._key = key;
    if (total !== this._total || !this._rows) {
      this._total = total;
      this._load();
    }
    this._render();
  }

  /* Entities of the same rain gauge, by role. */
  _entities() {
    const all = Object.values(this._hass.entities || {}).filter((e) => e.platform === "pluviometre");
    const chosen = this._config.entity
      ? all.find((e) => e.entity_id === this._config.entity)
      : all.find((e) => e.translation_key === "total");
    const ids = {};
    if (chosen) for (const e of all) if (e.device_id === chosen.device_id) ids[e.translation_key] = e.entity_id;
    return ids;
  }

  /* Start of the period that is `back` periods before the current one. */
  _start(view, back) {
    const now = new Date();
    if (view === "hour") return new Date(now.getFullYear(), now.getMonth(), now.getDate(), now.getHours() - back);
    if (view === "day") return new Date(now.getFullYear(), now.getMonth(), now.getDate() - back);
    if (view === "month") return new Date(now.getFullYear(), now.getMonth() - back, 1);
    return new Date(now.getFullYear() - back, 0, 1);
  }

  _bucket(view, time) {
    const d = new Date(time);
    if (view === "hour") return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}-${d.getHours()}`;
    if (view === "day") return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    if (view === "month") return `${d.getFullYear()}-${d.getMonth()}`;
    return `${d.getFullYear()}`;
  }

  async _load() {
    const id = this._entities().total;
    if (!id) return;
    const view = this._view;
    const ask = (period, start) => this._hass.callWS({
      type: "recorder/statistics_during_period", statistic_ids: [id], period,
      start_time: start.toISOString(), types: ["change", "state", "sum"], units: { distance: "mm" },
    }).then((r) => r[id] || []);
    try {
      /* The current hour mostly exists in the 5-minute statistics. */
      const [rows, live] = await Promise.all([
        ask(view, this._start(view, VIEWS[view] - 1)),
        view === "hour" ? ask("5minute", this._start("hour", 1)) : [],
      ]);
      if (view !== this._view) return;
      const sums = {};
      for (const row of rows) sums[this._bucket(view, row.start)] = Math.max(0, row.change || 0);
      if (view === "hour") {
        /* Compare with the last full hour: the first 5-minute row ever has no reliable change. */
        const now = this._bucket(view, this._start("hour", 0));
        const current = live.filter((r) => this._bucket(view, r.start) === now);
        const before = rows.filter((r) => this._bucket(view, r.start) !== now).pop();
        let amount = 0;
        if (current.length) {
          amount = before
            ? current[current.length - 1].sum - before.sum
            : current.reduce((s, r) => s + Math.max(0, r.change || 0), 0);
        }
        /* Rain since the last 5-minute row is not in the statistics yet. */
        const last = live[live.length - 1];
        const total = parseFloat(this._hass.states[id]?.state);
        if (Number.isFinite(total)) amount += Math.max(0, total - (last?.state ?? (rows.length ? total : 0)));
        sums[now] = Math.max(0, amount);
      }
      this._rows = sums;
      this._failed = false;
    } catch (err) {
      console.error("pluviometre-card", err);
      this._failed = true;
    }
    this._render();
  }

  _number(value, digits = 1) {
    return new Intl.NumberFormat(this._hass.locale?.language, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  }

  _date(date, options) { return new Intl.DateTimeFormat(this._hass.locale?.language, options).format(date); }

  _open(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = words(this._hass);
    const ids = this._entities();
    const value = (role) => {
      const n = parseFloat(this._hass.states[ids[role]]?.state);
      return Number.isFinite(n) ? n : null;
    };
    const card = el("ha-card");
    const head = el("div", "head");
    head.append(el("div", "title", this._config.title || t.title));
    card.append(head);

    if (!ids.total) {
      card.append(el("p", "note", t.none));
    } else {
      const wet = this._hass.states[ids.raining]?.state === "on";
      const state = el("div", wet ? "state wet" : "state");
      const icon = el("ha-icon");
      icon.setAttribute("icon", wet ? "mdi:weather-rainy" : "mdi:weather-cloudy");
      const last = new Date(this._hass.states[ids.last_rain]?.state);
      let text = wet ? t.raining : t.dry;
      if (!wet && !Number.isNaN(last.getTime())) {
        text = `${t.last} : ${this._date(last, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`;
      }
      state.append(icon, el("span", "", text));
      head.append(state);

      const tiles = el("div", "tiles");
      for (const role of ["today", "yesterday", "month", "year"]) {
        const n = value(role);
        const tile = el("button", "tile");
        const amount = el("b", "", n === null ? "–" : this._number(n));
        tile.append(el("span", "", t[role]), amount, el("small", "", " mm"));
        tile.addEventListener("click", () => this._open(ids[role]));
        tiles.append(tile);
      }
      card.append(tiles, this._tabs(t), this._chart(t, value));
    }
    const style = el("style", "", STYLE);
    const focus = this.shadowRoot.activeElement?.dataset?.view;
    this.shadowRoot.replaceChildren(style, card);
    if (focus) this.shadowRoot.querySelector(`[data-view=${focus}]`)?.focus();
  }

  _tabs(t) {
    const tabs = el("div", "tabs");
    for (const view of Object.keys(VIEWS)) {
      const tab = el("button", "", t[`${view}_view`]);
      tab.dataset.view = view;
      tab.setAttribute("aria-pressed", String(view === this._view));
      tab.addEventListener("click", () => {
        this._view = view;
        this._rows = undefined;
        this._load();
        this._render();
      });
      tabs.append(tab);
    }
    return tabs;
  }

  _chart(t, value) {
    if (this._failed) return el("p", "note", t.error);
    const view = this._view;
    const sums = this._rows || {};
    const live = { day: "today", month: "month", year: "year" }[view];
    const bars = [];
    for (let back = VIEWS[view] - 1; back >= 0; back -= 1) {
      const start = this._start(view, back);
      let amount = sums[this._bucket(view, start)] || 0;
      if (!back && live) amount = Math.max(amount, value(live) || 0);
      bars.push({ start, amount });
    }
    const top = Math.max(...bars.map((b) => b.amount));
    const plot = el("div", "plot");
    if (this._rows && top <= 0 && !Object.keys(sums).length) return el("p", "note", t.empty);

    /* Round axis: 1, 2 or 5 times a power of ten, at most four steps. */
    const rough = Math.max(top, 1) / 4;
    const power = 10 ** Math.floor(Math.log10(rough));
    const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough);
    const max = step * Math.ceil(Math.max(top, 1) / step);
    const axis = el("div", "axis");
    const area = el("div", "bars");
    for (let v = 0; v <= max + step / 100; v += step) {
      const mark = el("span", "", this._number(v, step < 1 ? 1 : 0) + (v + step > max + step / 100 ? " mm" : ""));
      mark.style.bottom = `${(v / max) * 100}%`;
      axis.append(mark);
      if (v > 0) {
        const line = el("div", "line");
        line.style.bottom = `${(v / max) * 100}%`;
        area.append(line);
      }
    }
    const short = { hour: { hour: "2-digit" }, day: { day: "numeric" }, month: { month: "narrow" }, year: { year: "numeric" } }[view];
    const long = {
      hour: { weekday: "short", hour: "2-digit", minute: "2-digit" }, day: { weekday: "short", day: "numeric", month: "long" },
      month: { month: "long", year: "numeric" }, year: { year: "numeric" },
    }[view];
    const every = { hour: 4, day: 5, month: 1, year: 1 }[view];
    const labels = el("div", "labels");
    bars.forEach(({ start, amount }, i) => {
      const col = el("div", "col");
      col.tabIndex = 0;
      col.setAttribute("role", "img");
      const text = `${this._date(start, long)} : ${this._number(amount)} mm`;
      col.setAttribute("aria-label", text);
      const bar = el("div", "bar");
      bar.style.height = `${(amount / max) * 100}%`;
      if (amount > 0) bar.style.minHeight = "2px";
      col.append(bar);
      const show = () => {
        area.querySelector(".tip")?.remove();
        const tip = el("div", "tip", text);
        tip.style.left = `${Math.min(80, Math.max(20, ((i + 0.5) / bars.length) * 100))}%`;
        area.append(tip);
      };
      const hide = () => area.querySelector(".tip")?.remove();
      col.addEventListener("pointerenter", show);
      col.addEventListener("focus", show);
      col.addEventListener("pointerleave", hide);
      col.addEventListener("blur", hide);
      area.append(col);
      labels.append(el("span", "", (bars.length - 1 - i) % every ? "" : this._date(start, short)));
    });
    plot.append(axis, area, labels);
    return plot;
  }
}

if (!customElements.get("pluviometre-card")) {
  customElements.define("pluviometre-card", PluviometreCard);
  window.customCards = window.customCards || [];
  const t = words();
  window.customCards.push({ type: "pluviometre-card", name: "Pluviomètre", description: t.description, preview: true });
}
