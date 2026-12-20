/*
 * Family Chore Tracker card for Home Assistant.
 *
 * A checkable list of chores where each card has its own filters for due
 * date, person and area. It reads sensor.chores_due (from the Family Chore Tracker
 * integration) and marks chores done with the family_chore_tracker.complete_chore
 * action, which credits whoever is signed in.
 *
 * The Add card menu lists five ready-made versions ("Chores: my chores
 * today", "due this week", "one area", "one person", "all chores"). They
 * differ only in their starting settings and share one settings form.
 *
 * Card options (all optional):
 *   type: custom:family-chore-tracker-card   (or family-chore-tracker-my-chores-card, ...)
 *   entity: sensor.chores_due  # leave out to find the Family Chore Tracker sensor itself
 *   title: Chores
 *   due: all | overdue | today | week | month | <number of days ahead>
 *   person: "" (everyone) | a member's name | "me" (whoever is signed in) | Anyone
 *   area: "" (all areas) | an area's name or id | No area
 *   include_anyone: true     # with a person filter, also show chores anyone can do
 *   show_filters: true       # dropdowns that change only this card, remembered on this device
 *   show_area: true
 *   show_person: true
 *   show_add: true           # an Add chore button that opens a form in the card
 */

const CARD_VERSION = "1.3.1";

// The newest Home Assistant connection any card has seen; the settings form
// uses it to offer the list's members.
let latestHass = null;

const PREVIEW_LIST_HEIGHT = 260;
const DUE_LIMITS = { all: null, overdue: -1, today: 0, week: 7, month: 30 };
const DUE_LABELS = {
  all: "Any time",
  overdue: "Overdue",
  today: "Due today or overdue",
  week: "Due within a week",
  month: "Due within a month",
};
const ANYONE = "Anyone";
const NO_AREA = "No area";

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Today's date in this device's time zone, as YYYY-MM-DD. */
function todayString() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function dueLimit(due) {
  if (due === undefined || due === null || due === "") return null;
  if (due in DUE_LIMITS) return DUE_LIMITS[due];
  const days = Number(due);
  return Number.isFinite(days) ? days : null;
}

/** Return true when a chore passes the filters. */
function choreMatches(chore, filters) {
  const area = filters.area || "";
  if (area && chore.area !== area && chore.area_name !== area) return false;

  const person = filters.person || "";
  if (person) {
    const isAnyone = chore.owner_name === ANYONE;
    if (person === ANYONE) {
      if (!isAnyone) return false;
    } else if (
      chore.owner_name !== person &&
      chore.helper_name !== person &&
      !(isAnyone && filters.include_anyone !== false)
    ) {
      return false;
    }
  }

  const limit = dueLimit(filters.due);
  return limit === null || chore.days_until_due <= limit;
}

/** Turn a due date into words: "2 days overdue", "Today", "Tomorrow", "Fri", "Mon Jan 4". */
function dueText(chore) {
  const days = chore.days_until_due;
  if (days < 0) return `${-days} ${days === -1 ? "day" : "days"} overdue`;
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  const [y, m, d] = String(chore.due).split("-").map(Number);
  const date = new Date(y, m - 1, d);
  if (days < 7) return date.toLocaleDateString(undefined, { weekday: "long" });
  return date.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}

/**
 * What a card does when an option isn't in its settings. The editor shows
 * these, so a switch that is on in practice also shows as on.
 */
const DEFAULTS = {
  title: "Chores",
  due: "all",
  include_anyone: true,
  show_filters: true,
  show_area: true,
  show_person: true,
  show_add: true,
};

class ChoreTrackerCard extends HTMLElement {
  static cardVersion = CARD_VERSION;

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._busy = new Set();
    this._local = null;
  }

  /** Find the Family Chore Tracker sensor, whatever its entity id is. */
  static _sensor(hass) {
    const states = hass?.states ?? {};
    const ids = Object.keys(states).filter((id) => id.startsWith("sensor."));
    const entity =
      ids.find((id) => states[id]?.attributes?.integration === "family_chore_tracker") ||
      ids.find((id) => id.endsWith("chores_due") && Array.isArray(states[id]?.attributes?.chores)) ||
      ids.find((id) => Array.isArray(states[id]?.attributes?.chores) && Array.isArray(states[id]?.attributes?.need_helper)) ||
      "sensor.chores_due";
    return { entity, state: states[entity] };
  }

  /** The sensor this card reads: the one set in `entity`, or the one found. */
  _entityId() {
    const set = this._config?.entity;
    if (set && this._hass?.states?.[set]) return set;
    return ChoreTrackerCard._sensor(this._hass).entity;
  }

  /** The starting settings when the card is picked in Add card. */
  static getStubConfig(hass) {
    if (hass) latestHass = hass;
    return { title: "All chores", due: "all" };
  }

  /** The settings editor: a form that shows the card's defaults. */
  static getConfigElement() {
    return document.createElement("family-chore-tracker-card-editor");
  }

  static getConfigForm() {
    const state = ChoreTrackerCard._sensor(latestHass).state;
    const members = state?.attributes?.members || [];
    const personOptions = [
      { value: "me", label: "Me (whoever is looking)" },
      ...members.map((name) => ({ value: name, label: name })),
      { value: ANYONE, label: "Chores anyone can do" },
    ];
    return {
      schema: [
        { name: "entity", selector: { entity: { filter: { integration: "family_chore_tracker", domain: "sensor" } } } },
        { name: "title", selector: { text: {} } },
        {
          name: "due",
          selector: {
            select: {
              mode: "dropdown",
              options: Object.entries(DUE_LABELS).map(([value, label]) => ({ value, label })),
            },
          },
        },
        {
          name: "person",
          selector: { select: { mode: "dropdown", custom_value: true, options: personOptions } },
        },
        { name: "area", selector: { area: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "show_filters", selector: { boolean: {} } },
            { name: "include_anyone", selector: { boolean: {} } },
            { name: "show_area", selector: { boolean: {} } },
            { name: "show_person", selector: { boolean: {} } },
            { name: "show_add", selector: { boolean: {} } },
          ],
        },
      ],
      computeLabel: (field) =>
        ({
          entity: "Family Chore Tracker sensor",
          title: "Title",
          due: "Due",
          person: "Person",
          area: "Area",
          show_filters: "Show filter dropdowns",
          include_anyone: "Include chores anyone can do",
          show_area: "Show area",
          show_person: "Show whose turn",
          show_add: "Show Add chore button",
        })[field.name],
      computeHelper: (field) =>
        ({
          entity: "Leave empty to find it automatically.",
          title: `Card version ${CARD_VERSION}`,
          person: "Leave empty for everyone.",
          area: "Leave empty for all areas.",
          show_filters: "Lets you change this card's filters on the dashboard. Remembered on each device.",
        })[field.name],
    };
  }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = {
      entity: "",
      person: "",
      area: "",
      ...DEFAULTS,
      ...config,
    };
    this._storageKey =
      "family-chore-tracker-card:" +
      JSON.stringify([this._config.title, this._config.due, this._config.person, this._config.area]);
    this._local = this._loadLocal();
    this._lastState = undefined;
    this._render();
  }

  connectedCallback() {
    this._fitToCell();
  }

  disconnectedCallback() {
    this._watchCell(null);
  }

  /**
   * In a sections dashboard, a card given a fixed height sits in a grid cell
   * of that height (a div with the class "fit-rows"). Home Assistant's
   * wrappers between that cell and the card don't pass the height on, so
   * measure the cell and give the card the same height; its chores then
   * scroll inside it. With an auto height there's no fixed cell, and the
   * card grows to fit.
   */
  _findCell() {
    let node = this;
    for (let i = 0; i < 8 && node; i++) {
      node = node.parentElement || node.parentNode?.host || null;
      if (node?.tagName === "DIV" && node.classList.contains("card")) return node;
    }
    return null;
  }

  /** True inside the Add card menu's preview of this card. */
  _inPicker() {
    const parent = this.parentElement;
    return !!parent?.classList.contains("preview") && !!parent.parentElement?.classList.contains("card");
  }

  _fitToCell() {
    const cell = this.isConnected ? this._findCell() : null;
    if (cell !== this._cell) this._watchCell(cell);
    this._preview = this.isConnected && this._inPicker();
    const height = cell?.classList.contains("fit-rows") ? cell.clientHeight : 0;
    this._cellHeight = height;
    const wanted = height ? `${height}px` : "";
    if (this.style.height !== wanted) this.style.height = wanted;
    // Anything that still doesn't fit is cut off at the cell's edge.
    const overflow = height ? "hidden" : "";
    if (this.style.overflow !== overflow) this.style.overflow = overflow;
    this._sizeBody();
  }

  /**
   * Give the chore list (and the Add chore form) the room left in the cell
   * under the title and filters, so it scrolls even if a theme changes how
   * tall the card's frame is.
   */
  _sizeBody() {
    const body = this.shadowRoot?.querySelector(".body");
    if (!body) return;
    let wanted = "";
    if (this._preview) {
      // The Add card menu sets its previews side by side, each in the middle
      // of the tallest one's height. A card listing every chore would push the
      // others out of sight, so a preview shows only the first few chores.
      wanted = `${PREVIEW_LIST_HEIGHT}px`;
    } else if (this._cellHeight) {
      const top = body.getBoundingClientRect().top - this.getBoundingClientRect().top;
      const card = this.shadowRoot.querySelector("ha-card");
      const bottom = card ? parseFloat(getComputedStyle(card).paddingBottom) || 0 : 0;
      wanted = `${Math.max(48, Math.floor(this._cellHeight - top - bottom))}px`;
    }
    if (body.style.maxHeight !== wanted) body.style.maxHeight = wanted;
    const overflow = this._preview ? "hidden" : "";
    if (body.style.overflowY !== overflow) body.style.overflowY = overflow;
  }

  _watchCell(cell) {
    this._cellResize?.disconnect();
    this._cellChange?.disconnect();
    this._cellResize = this._cellChange = null;
    this._cell = cell;
    if (!cell) return;
    if (typeof ResizeObserver !== "undefined") {
      this._cellResize = new ResizeObserver(() => this._fitToCell());
      this._cellResize.observe(cell);
    }
    if (typeof MutationObserver !== "undefined") {
      // The cell's class changes when its height is switched to or from auto.
      this._cellChange = new MutationObserver(() => this._fitToCell());
      this._cellChange.observe(cell, { attributes: true, attributeFilter: ["class", "style"] });
    }
  }

  set hass(hass) {
    this._hass = hass;
    latestHass = hass;
    this._fitToCell();
    const state = this._config ? hass.states[this._entityId()] : undefined;
    if (state !== this._lastState) {
      this._lastState = state;
      // While the Add chore form is open, leave it alone so typing isn't lost.
      if (this._draft && this.shadowRoot.querySelector(".list")) this._renderList();
      else this._render();
    }
  }

  getCardSize() {
    return 2 + Math.min(this._visible?.length ?? 3, 8);
  }

  /**
   * Size in a sections dashboard. By default ("auto" rows) the card grows
   * with its chores. Given a fixed size in the card's Layout settings, it
   * keeps to that size and its chores scroll inside it.
   */
  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto", min_rows: 2 };
  }

  _loadLocal() {
    try {
      return JSON.parse(window.localStorage.getItem(this._storageKey)) || null;
    } catch (_err) {
      return null;
    }
  }

  _saveLocal() {
    try {
      if (this._local) window.localStorage.setItem(this._storageKey, JSON.stringify(this._local));
      else window.localStorage.removeItem(this._storageKey);
    } catch (_err) {
      /* Storage can be unavailable in private windows; filters then reset on reload. */
    }
  }

  /** The filters in use: the card's settings, changed by its dropdowns if any. */
  _filters() {
    const config = this._config;
    let person = config.person || "";
    if (person.toLowerCase?.() === "me") person = this._hass?.user?.name || "";
    const base = { due: config.due, person, area: config.area || "", include_anyone: config.include_anyone };
    return config.show_filters && this._local ? { ...base, ...this._local } : base;
  }

  _areaLabel(areaValue, chores) {
    if (!areaValue) return "";
    const match = chores.find((c) => c.area === areaValue);
    return match ? match.area_name : this._hass?.areas?.[areaValue]?.name || areaValue;
  }

  _render() {
    if (!this._config) return;
    const config = this._config;
    const entity = this._entityId();
    const state = this._hass?.states?.[entity];
    if (!state) {
      this.shadowRoot.innerHTML = `<ha-card><div class="empty">${escapeHtml(
        `${config.entity || "The chores sensor"} isn't available. Check that Family Chore Tracker is set up.`,
      )}</div></ha-card>${STYLE}`;
      return;
    }
    const chores = state.attributes.chores || [];
    const filters = this._filters();
    // Keep the scroll position when a card with a fixed size redraws.
    const scrollTop = this.shadowRoot.querySelector(".body")?.scrollTop || 0;
    const filterBar = config.show_filters ? this._filterBar(state, chores, filters) : "";
    const addButton =
      config.show_add && !this._draft
        ? `<button class="add" title="Add a chore"><ha-icon icon="mdi:plus"></ha-icon><span>Add chore</span></button>`
        : "";

    this.shadowRoot.innerHTML = `
      <ha-card>
        <div class="header">
          <div class="title">${escapeHtml(config.title)}</div>
          <div class="badge-slot"></div>
          ${addButton}
        </div>
        ${filterBar}
        <div class="body">
          <div class="form-slot"></div>
          <div class="list"></div>
        </div>
      </ha-card>${STYLE}`;

    this.shadowRoot.querySelectorAll(".filters select").forEach((select) =>
      select.addEventListener("change", () => this._setLocal(select.dataset.kind, select.value)),
    );
    this.shadowRoot.querySelector("button.reset")?.addEventListener("click", () => {
      this._local = null;
      this._saveLocal();
      this._render();
    });
    this.shadowRoot.querySelector("button.add")?.addEventListener("click", () => this._openForm());
    this._renderForm();
    this._renderList();
    this._sizeBody();
    const body = this.shadowRoot.querySelector(".body");
    if (body && scrollTop) body.scrollTop = scrollTop;
  }

  /** Redraw the chores and the due count, leaving the rest of the card as it is. */
  _renderList() {
    const state = this._hass?.states?.[this._entityId()];
    const list = this.shadowRoot.querySelector(".list");
    if (!state || !list) return;
    const chores = state.attributes.chores || [];
    const visible = chores.filter((c) => choreMatches(c, this._filters()));
    this._visible = visible;
    const dueNow = visible.filter((c) => c.days_until_due <= 0).length;
    this.shadowRoot.querySelector(".badge-slot").innerHTML = dueNow
      ? `<div class="badge" title="Due today or overdue">${dueNow}</div>`
      : "";
    list.innerHTML = visible.length
      ? visible.map((c) => this._row(c)).join("")
      : `<div class="empty">Nothing matches these filters.</div>`;
    list.querySelectorAll("button.check").forEach((button) =>
      button.addEventListener("click", () => this._complete(button.dataset.id, button.dataset.name)),
    );
    list.querySelectorAll("button.edit").forEach((button) =>
      button.addEventListener("click", () => this._openEdit(button.dataset.edit)),
    );
  }

  // ----- Add chore form -------------------------------------------------

  _people() {
    const attrs = this._hass?.states?.[this._entityId()]?.attributes || {};
    const members = attrs.members || [];
    const needHelper = attrs.need_helper || [];
    return { members, needHelper, grownUps: members.filter((m) => !needHelper.includes(m)) };
  }

  /** Open the form, starting from this card's own filters. */
  _openForm() {
    const { members, needHelper, grownUps } = this._people();
    const chores = this._hass?.states?.[this._entityId()]?.attributes?.chores || [];
    const filters = this._filters();
    const me = this._hass?.user?.name;
    const areaName = this._areaLabel(filters.area, chores);
    const draft = {
      mode: "add",
      name: "",
      area: areaName && areaName !== NO_AREA ? areaName : "",
      repeats: "yes",
      schedule: "done",
      frequency: 1,
      unit: "weeks",
      owner_mode: grownUps.length >= 2 ? "alternate" : grownUps.length === 1 ? "fixed" : "anyone",
      person: grownUps[0] || members[0] || "",
      people: [...grownUps],
      first: grownUps.includes(me) ? me : grownUps[0] || "",
      helper: "",
      next_due: todayString(),
      notes: "",
      error: "",
      saving: false,
    };
    if (filters.person === ANYONE) {
      draft.owner_mode = "anyone";
    } else if (members.includes(filters.person)) {
      draft.owner_mode = "fixed";
      draft.person = filters.person;
    }
    if (needHelper.includes(draft.person) || draft.people.some((p) => needHelper.includes(p))) {
      draft.helper = grownUps.includes(me) ? me : grownUps[0] || "";
    }
    this._draft = draft;
    this._render();
    this.shadowRoot.querySelector('.add-form [data-field="name"]')?.focus();
  }

  /** Open the form for one chore, to change it or mark it done on a past day. */
  _openEdit(choreId) {
    const chores = this._hass?.states?.[this._entityId()]?.attributes?.chores || [];
    const chore = chores.find((c) => c.id === choreId);
    if (!chore) return;
    const { members, grownUps } = this._people();
    const people = chore.people_names || [];
    this._draft = {
      mode: "edit",
      id: chore.id,
      original: chore.name,
      name: chore.name,
      area: chore.area_name && chore.area_name !== NO_AREA ? chore.area_name : "",
      repeats: chore.one_time ? "once" : "yes",
      schedule: chore.schedule || "done",
      frequency: chore.every || 1,
      unit: chore.one_time ? "weeks" : chore.unit || "weeks",
      owner_mode: chore.owner_mode || "anyone",
      person: people[0] || grownUps[0] || members[0] || "",
      people: chore.owner_mode === "alternate" ? [...people] : [...grownUps],
      first: chore.owner_mode === "alternate" ? chore.owner_name : grownUps[0] || "",
      helper: chore.helper_member || "",
      next_due: chore.due,
      notes: chore.notes || "",
      done_on: todayString(),
      confirm_delete: false,
      error: "",
      saving: false,
    };
    this._render();
    this.shadowRoot.querySelector(".body")?.scrollTo?.(0, 0);
  }

  _chosenPeople(draft = this._draft) {
    if (draft.owner_mode === "fixed") return draft.person ? [draft.person] : [];
    if (draft.owner_mode === "alternate") return draft.people;
    return [];
  }

  _renderForm() {
    const slot = this.shadowRoot.querySelector(".form-slot");
    if (!slot) return;
    const draft = this._draft;
    if (!draft) {
      slot.innerHTML = "";
      return;
    }
    const { members, needHelper, grownUps } = this._people();
    const areas = this._hass?.states?.[this._entityId()]?.attributes?.areas || [];
    const option = (value, label, selected) =>
      `<option value="${escapeHtml(value)}"${selected ? " selected" : ""}>${escapeHtml(label)}</option>`;
    const chosen = this._chosenPeople();
    const needsHelper = chosen.some((p) => needHelper.includes(p));
    const disabled = draft.saving ? " disabled" : "";
    const oneTime = draft.repeats === "once";
    const editing = draft.mode === "edit";

    let whoFields = "";
    if (draft.owner_mode === "fixed") {
      whoFields = `
        <label class="wide"><span>Person</span>
          <select data-field="person" data-redraw>${members.map((m) => option(m, m, draft.person === m)).join("")}</select>
        </label>`;
    } else if (draft.owner_mode === "alternate") {
      const boxes = members
        .map(
          (m) => `<label class="box"><input type="checkbox" data-person="${escapeHtml(m)}"${
            draft.people.includes(m) ? " checked" : ""
          }> ${escapeHtml(m)}</label>`,
        )
        .join("");
      const firstOptions = draft.people.map((m) => option(m, m, draft.first === m)).join("");
      whoFields = `
        <div class="wide"><span class="caption">Who takes turns</span><div class="boxes">${boxes}</div></div>
        <label class="wide"><span>Whose turn it is first</span>
          <select data-field="first">${firstOptions}</select>
        </label>`;
    }
    const helperField = needsHelper
      ? `<label class="wide"><span>Helper for ${escapeHtml(chosen.filter((p) => needHelper.includes(p)).join(" and "))}</span>
          <select data-field="helper">${option("", "Choose a helper", !draft.helper)}${grownUps
            .map((m) => option(m, m, draft.helper === m))
            .join("")}</select>
        </label>`
      : "";

    slot.innerHTML = `
      <form class="add-form">
        ${editing ? `<div class="form-title wide">Edit ${escapeHtml(draft.original)}</div>` : ""}
        <label class="wide"><span>Chore</span>
          <input data-field="name" type="text" value="${escapeHtml(draft.name)}" placeholder="Wipe the counters" required>
        </label>
        <label><span>Area</span>
          <select data-field="area">${option("", NO_AREA, !draft.area)}${areas
            .map((a) => option(a, a, draft.area === a))
            .join("")}</select>
        </label>
        <div class="repeat">
          <label><span>Repeats</span>
            <select data-field="repeats" data-redraw>
              ${option("yes", "Repeats", !oneTime)}
              ${option("once", "One time", oneTime)}
            </select>
          </label>
          ${
            oneTime
              ? ""
              : `<label><span>Every</span>
            <input data-field="frequency" type="number" min="1" max="365" value="${escapeHtml(draft.frequency)}">
          </label>
          <label><span>&nbsp;</span>
            <select data-field="unit">${[
              ["days", "days"],
              ["weeks", "weeks"],
              ["months", "months"],
            ]
              .map(([v, l]) => option(v, l, draft.unit === v))
              .join("")}</select>
          </label>`
          }
        </div>
        ${
          oneTime
            ? ""
            : `<label class="wide"><span>Next due date counts from</span>
          <select data-field="schedule">
            ${option("done", "The day it was done", draft.schedule !== "due")}
            ${option("due", "The day it was due", draft.schedule === "due")}
          </select>
        </label>`
        }
        <label class="wide"><span>Who does it</span>
          <select data-field="owner_mode" data-redraw>
            ${option("fixed", "Always the same person", draft.owner_mode === "fixed")}
            ${option("alternate", "Take turns", draft.owner_mode === "alternate")}
            ${option("anyone", "Anyone", draft.owner_mode === "anyone")}
          </select>
        </label>
        ${whoFields}
        ${helperField}
        <label><span>${oneTime ? "Due" : "Next due"}</span>
          <input data-field="next_due" type="date" value="${escapeHtml(draft.next_due)}">
        </label>
        <label class="wide"><span>Notes</span>
          <textarea data-field="notes" rows="2">${escapeHtml(draft.notes)}</textarea>
        </label>
        ${
          editing
            ? `<div class="done-on wide">
          <label><span>Done on</span>
            <input data-field="done_on" type="date" max="${todayString()}" value="${escapeHtml(draft.done_on)}">
          </label>
          <button type="button" class="mark-done"${disabled}>Mark done</button>
        </div>`
            : ""
        }
        ${draft.error ? `<div class="error wide" role="alert">${escapeHtml(draft.error)}</div>` : ""}
        ${
          editing && draft.confirm_delete
            ? `<div class="confirm-delete wide" role="alert">
          <span>Delete ${escapeHtml(draft.original)}? This can't be undone.</span>
          <div class="confirm-buttons">
            <button type="button" class="keep"${disabled}>Keep it</button>
            <button type="button" class="delete-yes"${disabled}>${draft.deleting ? "Deleting…" : "Delete chore"}</button>
          </div>
        </div>`
            : ""
        }
        <div class="actions wide">
          ${editing && !draft.confirm_delete ? `<button type="button" class="delete"${disabled}>Delete</button>` : ""}
          <button type="button" class="cancel"${disabled}>Cancel</button>
          <button type="submit" class="save"${disabled}>${
            draft.saving ? (editing ? "Saving…" : "Adding…") : editing ? "Save changes" : "Add chore"
          }</button>
        </div>
      </form>`;

    const form = slot.querySelector("form");
    form.querySelectorAll("[data-field]").forEach((field) => {
      const update = () => {
        this._draft[field.dataset.field] = field.value;
        if (field.dataset.field === "person") this._fixHelper();
        if (field.hasAttribute("data-redraw")) {
          this._fixHelper();
          this._renderForm();
        }
      };
      field.addEventListener(field.tagName === "SELECT" ? "change" : "input", update);
    });
    form.querySelectorAll("[data-person]").forEach((box) =>
      box.addEventListener("change", () => {
        const name = box.dataset.person;
        const people = this._draft.people.filter((p) => p !== name);
        if (box.checked) people.push(name);
        // Keep the members' order, so turns go round the same way.
        this._draft.people = members.filter((m) => people.includes(m));
        if (!this._draft.people.includes(this._draft.first)) this._draft.first = this._draft.people[0] || "";
        this._fixHelper();
        this._renderForm();
      }),
    );
    form.querySelector(".mark-done")?.addEventListener("click", () => this._markDone());
    form.querySelector(".delete")?.addEventListener("click", () => {
      this._draft.confirm_delete = true;
      this._draft.error = "";
      this._renderForm();
    });
    form.querySelector(".keep")?.addEventListener("click", () => {
      this._draft.confirm_delete = false;
      this._renderForm();
    });
    form.querySelector(".delete-yes")?.addEventListener("click", () => this._deleteChore());
    form.querySelector(".cancel").addEventListener("click", () => {
      this._draft = null;
      this._render();
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._saveDraft();
    });
  }

  /** Suggest a helper when someone who needs one is picked. */
  _fixHelper() {
    const { needHelper, grownUps } = this._people();
    const draft = this._draft;
    const needs = this._chosenPeople().some((p) => needHelper.includes(p));
    if (!needs) draft.helper = "";
    else if (!grownUps.includes(draft.helper)) {
      const me = this._hass?.user?.name;
      draft.helper = grownUps.includes(me) ? me : grownUps[0] || "";
    }
  }

  /** Check the form; return a message, or "" when it's fine. */
  _draftProblem() {
    const draft = this._draft;
    const { needHelper } = this._people();
    const chosen = this._chosenPeople();
    const frequency = Number(draft.frequency);
    if (!draft.name.trim()) return "Enter a name for the chore.";
    if (draft.repeats !== "once" && (!Number.isInteger(frequency) || frequency < 1 || frequency > 365))
      return "Every needs a whole number from 1 to 365.";
    if (draft.owner_mode === "fixed" && chosen.length !== 1) return "Pick the person who does it.";
    if (draft.owner_mode === "alternate" && chosen.length < 2) return "Pick at least two people to take turns.";
    if (chosen.some((p) => needHelper.includes(p)) && !draft.helper) return "Choose a helper.";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.next_due)) return "Pick the due date.";
    return "";
  }

  async _saveDraft() {
    const draft = this._draft;
    const problem = this._draftProblem();
    if (problem) {
      draft.error = problem;
      this._renderForm();
      return;
    }
    let people = this._chosenPeople();
    if (draft.owner_mode === "alternate" && draft.first) {
      // The service starts with the first person listed.
      const start = people.indexOf(draft.first);
      if (start > 0) people = [...people.slice(start), ...people.slice(0, start)];
    }
    const editing = draft.mode === "edit";
    const data = {
      name: draft.name.trim(),
      frequency: draft.repeats === "once" ? 1 : Number(draft.frequency),
      unit: draft.repeats === "once" ? "once" : draft.unit,
      schedule: draft.schedule === "due" ? "due" : "done",
      owner_mode: draft.owner_mode,
      next_due: draft.next_due,
      notes: draft.notes.trim(),
    };
    if (editing) {
      // Changing a chore: say which one, and clear what was taken away.
      data.chore = draft.id;
      data.area = draft.area || "";
      data.helper = draft.helper || "";
      if (draft.owner_mode !== "anyone") data.people = this._chosenPeople();
      if (draft.owner_mode === "alternate" && draft.first) data.turn = draft.first;
    } else {
      if (draft.owner_mode !== "anyone") data.people = people;
      if (draft.area) data.area = draft.area;
      if (draft.helper) data.helper = draft.helper;
    }
    draft.saving = true;
    draft.error = "";
    this._renderForm();
    try {
      await this._hass.callService("family_chore_tracker", editing ? "update_chore" : "add_chore", data);
      this._draft = null;
      this._render();
    } catch (err) {
      draft.saving = false;
      draft.error = `Couldn't ${editing ? "save" : "add"} the chore: ${err?.message || err}`;
      this._renderForm();
    }
  }

  /** Mark the chore being edited as done on the day picked in the form. */
  async _markDone() {
    const draft = this._draft;
    if (!draft || draft.mode !== "edit") return;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.done_on || "")) {
      draft.error = "Pick the day it was done.";
      this._renderForm();
      return;
    }
    if (draft.done_on > todayString()) {
      draft.error = "Pick a day that has already come.";
      this._renderForm();
      return;
    }
    draft.saving = true;
    draft.error = "";
    this._renderForm();
    try {
      await this._hass.callService("family_chore_tracker", "complete_chore", { chore: draft.id, date: draft.done_on });
      this._draft = null;
      this._render();
    } catch (err) {
      draft.saving = false;
      draft.error = `Couldn't mark it done: ${err?.message || err}`;
      this._renderForm();
    }
  }

  /** Delete the chore being edited, once the form's question was answered. */
  async _deleteChore() {
    const draft = this._draft;
    if (!draft || draft.mode !== "edit" || !draft.confirm_delete) return;
    draft.saving = true;
    draft.deleting = true;
    draft.error = "";
    this._renderForm();
    try {
      await this._hass.callService("family_chore_tracker", "remove_chore", { chore: draft.id });
      this._draft = null;
      this._render();
    } catch (err) {
      draft.saving = false;
      draft.deleting = false;
      draft.confirm_delete = false;
      draft.error = `Couldn't delete the chore: ${err?.message || err}`;
      this._renderForm();
    }
  }

  _filterBar(state, chores, filters) {
    const members = state.attributes.members || [];
    const areas = state.attributes.areas || [];
    const option = (value, label, selected) =>
      `<option value="${escapeHtml(value)}"${selected ? " selected" : ""}>${escapeHtml(label)}</option>`;
    const currentArea = this._areaLabel(filters.area, chores) || filters.area;
    const dueSelect = Object.entries(DUE_LABELS)
      .map(([value, label]) => option(value, label, String(filters.due) === value))
      .join("");
    const customDue =
      filters.due && !(filters.due in DUE_LABELS) ? option(filters.due, `Within ${filters.due} days`, true) : "";
    const personSelect = [
      option("", "Everyone", !filters.person),
      ...members.map((name) => option(name, name, filters.person === name)),
      option(ANYONE, ANYONE, filters.person === ANYONE),
    ].join("");
    const areaSelect = [
      option("", "All areas", !filters.area),
      ...areas.map((name) => option(name, name, currentArea === name)),
      option(NO_AREA, NO_AREA, filters.area === NO_AREA),
    ].join("");
    return `
      <div class="filters">
        <label><span>Due</span><select data-kind="due" aria-label="Due">${customDue}${dueSelect}</select></label>
        <label><span>Person</span><select data-kind="person" aria-label="Person">${personSelect}</select></label>
        <label><span>Area</span><select data-kind="area" aria-label="Area">${areaSelect}</select></label>
        ${this._local ? `<button class="reset" title="Back to this card's settings">Reset</button>` : ""}
      </div>`;
  }

  _row(chore) {
    const config = this._config;
    const busy = this._busy.has(chore.id);
    const parts = [];
    if (config.show_area && chore.area_name && chore.area_name !== NO_AREA) parts.push(chore.area_name);
    if (config.show_person) {
      parts.push(chore.helper_name ? `${chore.owner_name} with ${chore.helper_name}` : chore.owner_name);
    }
    if (chore.one_time) parts.push("One time");
    const when = dueText(chore);
    return `
      <div class="row ${escapeHtml(chore.status)}">
        <button class="check" data-id="${escapeHtml(chore.id)}" data-name="${escapeHtml(chore.name)}"
          ${busy ? "disabled" : ""} title="Mark done" aria-label="Mark ${escapeHtml(chore.name)} done">
          <ha-icon icon="${busy ? "mdi:check-circle" : "mdi:checkbox-blank-circle-outline"}"></ha-icon>
        </button>
        <button class="info edit" data-edit="${escapeHtml(chore.id)}" title="Edit or mark done on another day"
          aria-label="Edit ${escapeHtml(chore.name)}">
          <div class="name">${escapeHtml(chore.name)}</div>
          <div class="sub">${escapeHtml(parts.join(" · "))}</div>
        </button>
        <div class="due">${escapeHtml(when)}</div>
      </div>`;
  }

  _setLocal(kind, value) {
    const filters = this._filters();
    this._local = {
      due: filters.due,
      person: filters.person,
      area: kind === "area" ? value : this._areaLabel(filters.area, this._lastState?.attributes?.chores || []) || filters.area,
      include_anyone: filters.include_anyone,
    };
    this._local[kind] = value;
    this._saveLocal();
    this._render();
  }

  async _complete(choreId, name) {
    if (!choreId || this._busy.has(choreId)) return;
    this._busy.add(choreId);
    this._render();
    try {
      await this._hass.callService("family_chore_tracker", "complete_chore", { chore: choreId });
    } catch (err) {
      this.dispatchEvent(
        new CustomEvent("hass-notification", {
          detail: { message: `Couldn't mark ${name} done: ${err?.message || err}` },
          bubbles: true,
          composed: true,
        }),
      );
    } finally {
      this._busy.delete(choreId);
      this._render();
    }
  }
}

const STYLE = `
<style>
  /* In a sections dashboard, a card given a fixed height sits in a cell
     with --row-size rows. Size the card from that directly, as the cell's
     height doesn't reach the card through the wrappers around it. With an
     auto height, --row-size isn't set, the calc is invalid, and the height
     falls back to auto: the card grows to fit its chores. */
  :host { display: block; height: calc(var(--row-size) * (var(--row-height, 56px) + var(--row-gap, 8px))
    - var(--row-gap, 8px)); }
  ha-card { padding: 12px 0 8px; height: 100%; box-sizing: border-box; display: flex;
    flex-direction: column; overflow: hidden; }
  .header, .filters { flex: none; }
  .body { flex: 1 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
  .header { display: flex; align-items: center; gap: 8px; padding: 0 16px 8px; }
  .title { font-size: 1.2em; font-weight: 500; flex: 1; color: var(--primary-text-color); }
  .badge { min-width: 22px; height: 22px; padding: 0 6px; border-radius: 11px; box-sizing: border-box;
    display: flex; align-items: center; justify-content: center; font-size: 0.85em;
    background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 16px 8px; align-items: flex-end; }
  .filters label { display: flex; flex-direction: column; flex: 1 1 110px; font-size: 0.75em;
    color: var(--secondary-text-color); }
  .filters select { margin-top: 2px; padding: 6px 4px; border-radius: 6px; font: inherit; font-size: 1.25em;
    border: 1px solid var(--divider-color); background: var(--card-background-color);
    color: var(--primary-text-color); }
  .filters .reset { border: none; background: none; color: var(--primary-color); cursor: pointer;
    font: inherit; padding: 6px 4px; }
  .row { display: flex; align-items: center; gap: 8px; padding: 6px 16px 6px 8px; }
  .row + .row { border-top: 1px solid var(--divider-color); }
  .check { border: none; background: none; padding: 6px; cursor: pointer; border-radius: 50%;
    color: var(--secondary-text-color); display: flex; }
  .check:hover { background: var(--secondary-background-color); }
  .check[disabled] { color: var(--success-color, #43a047); cursor: default; }
  .info { flex: 1; min-width: 0; }
  button.info { border: none; background: none; padding: 0; margin: 0; font: inherit; color: inherit;
    text-align: left; cursor: pointer; display: block; }
  .name { color: var(--primary-text-color); }
  .sub { font-size: 0.85em; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  .due { font-size: 0.85em; color: var(--secondary-text-color); white-space: nowrap; }
  .row.overdue .due { color: var(--error-color, #db4437); font-weight: 500; }
  .row.due .due { color: var(--warning-color, #ffa600); font-weight: 500; }
  .empty { padding: 8px 16px 4px; color: var(--secondary-text-color); }
  .add { display: flex; align-items: center; gap: 4px; border: none; border-radius: 18px; cursor: pointer;
    padding: 4px 12px 4px 8px; font: inherit; background: var(--secondary-background-color);
    color: var(--primary-color); }
  .add ha-icon { --mdc-icon-size: 18px; }
  .add-form { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 12px; margin: 0 16px 12px;
    padding: 12px; border-radius: 12px; background: var(--secondary-background-color); }
  .add-form label, .add-form .wide { display: flex; flex-direction: column; font-size: 0.8em;
    color: var(--secondary-text-color); }
  .add-form .wide { grid-column: 1 / -1; }
  .add-form .repeat { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .add-form input, .add-form select, .add-form textarea { margin-top: 3px; padding: 7px 6px; border-radius: 6px;
    font: inherit; font-size: 1.2em; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); box-sizing: border-box;
    width: 100%; }
  .add-form .boxes { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 4px; }
  .add-form label.box { flex-direction: row; align-items: center; gap: 6px; font-size: 1.1em;
    color: var(--primary-text-color); }
  .add-form label.box input { width: auto; margin: 0; }
  .add-form .error { color: var(--error-color, #db4437); font-size: 0.95em; }
  .add-form .form-title { font-size: 1em; font-weight: 500; color: var(--primary-text-color); }
  .add-form .done-on { flex-direction: row; align-items: flex-end; gap: 8px; padding-top: 8px;
    border-top: 1px solid var(--divider-color); }
  .add-form .done-on label { flex: 1; }
  .add-form .mark-done { border: none; border-radius: 6px; padding: 8px 12px; font: inherit; cursor: pointer;
    background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .add-form .actions { flex-direction: row; justify-content: flex-end; gap: 8px; }
  .add-form .actions button { border: none; border-radius: 18px; padding: 8px 16px; font: inherit;
    cursor: pointer; }
  .add-form .cancel { background: none; color: var(--primary-color); }
  .add-form .actions .delete { background: none; color: var(--error-color, #db4437); margin-right: auto; }
  .add-form .confirm-delete { flex-direction: column; gap: 8px; padding: 8px; border-radius: 6px;
    border: 1px solid var(--error-color, #db4437); color: var(--primary-text-color); }
  .add-form .confirm-buttons { display: flex; justify-content: flex-end; gap: 8px; }
  .add-form .confirm-buttons button { border: none; border-radius: 18px; padding: 8px 16px; font: inherit;
    cursor: pointer; }
  .add-form .keep { background: none; color: var(--primary-color); }
  .add-form .delete-yes { background: var(--error-color, #db4437); color: #fff; }
  .add-form .save { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .add-form button[disabled] { opacity: 0.6; cursor: default; }
</style>`;

/* Ready-made versions for the Add card menu. Each starts with different
   settings; all of them have the same settings form. */

function firstArea(hass, state) {
  const withChores = (state?.attributes?.chores || []).find((c) => c.area);
  if (withChores) return { id: withChores.area, name: withChores.area_name };
  const area = Object.values(hass?.areas ?? {})[0];
  if (area) return { id: area.area_id, name: area.name };
  const name = (state?.attributes?.areas || [])[0];
  return name ? { id: name, name } : null;
}

class ChoreTrackerMyChoresCard extends ChoreTrackerCard {
  static getStubConfig(hass) {
    return { ...super.getStubConfig(hass), title: "My chores today", person: "me", due: "today" };
  }
}

class ChoreTrackerDueSoonCard extends ChoreTrackerCard {
  static getStubConfig(hass) {
    return { ...super.getStubConfig(hass), title: "Due this week", due: "week" };
  }
}

class ChoreTrackerAreaCard extends ChoreTrackerCard {
  static getStubConfig(hass) {
    const stub = super.getStubConfig(hass);
    const area = firstArea(hass, this._sensor(hass).state);
    return area
      ? { ...stub, title: `${area.name} chores`, area: area.id, due: "week", show_filters: false }
      : { ...stub, title: "Chores by area", due: "week" };
  }
}

class ChoreTrackerPersonCard extends ChoreTrackerCard {
  static getStubConfig(hass) {
    const stub = super.getStubConfig(hass);
    const members = this._sensor(hass).state?.attributes?.members || [];
    const me = hass?.user?.name;
    const person = [...members].reverse().find((name) => name !== me) || members[0];
    return person
      ? { ...stub, title: `${person}'s chores`, person, due: "week", include_anyone: false, show_filters: false }
      : { ...stub, title: "Chores by person", due: "week" };
  }
}

/**
 * The card's settings form. Home Assistant's built-in form shows an option
 * that isn't in the settings as empty, so a switch for an option that is on
 * by default showed as off. This editor fills in the defaults before showing
 * the form, and leaves an untouched default out of the saved settings.
 */
class ChoreTrackerCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (hass) latestHass = hass;
    if (this._form && first && this._config) this._render();
    else if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => this._changed(ev));
      this.appendChild(this._form);
    }
    const { schema, computeLabel, computeHelper } = ChoreTrackerCard.getConfigForm();
    const data = { ...DEFAULTS, ...this._config };
    // A number of days ahead, set in YAML, isn't one of the Due choices: add it.
    const due = String(data.due);
    const shownSchema = schema.map((item) =>
      item.name === "due" && !(due in DUE_LABELS)
        ? {
            ...item,
            selector: {
              select: {
                ...item.selector.select,
                options: [{ value: due, label: `Within ${due} days` }, ...item.selector.select.options],
              },
            },
          }
        : item,
    );
    // The area picker works with area ids; the card also takes an area's name.
    const areas = Object.values(this._hass?.areas || {});
    if (data.area && !areas.some((a) => a.area_id === data.area)) {
      const match = areas.find((a) => a.name?.toLowerCase() === String(data.area).toLowerCase());
      if (match) data.area = match.area_id;
    }
    this._shown = data;
    Object.assign(this._form, { hass: this._hass, schema: shownSchema, computeLabel, computeHelper, data });
  }

  _changed(ev) {
    ev.stopPropagation();
    const value = ev.detail?.value || {};
    const config = { ...this._config };
    for (const [key, item] of Object.entries(value)) {
      // A cleared option goes back to its default. Options the form doesn't
      // show (layout, visibility) aren't in `value`, so they stay as they are.
      if (item === undefined || item === null) delete config[key];
      else if (!(key in this._config) && item === DEFAULTS[key]) continue;
      else if (key in this._config && item === this._shown?.[key]) continue;
      else config[key] = item;
    }
    // An option cleared in the form can also be left out of `value`.
    const fields = (schema) => schema.flatMap((item) => (item.schema ? fields(item.schema) : [item.name]));
    for (const key of fields(ChoreTrackerCard.getConfigForm().schema)) {
      if (!(key in value)) delete config[key];
    }
    this._config = config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
  }
}

const CARDS = [
  [
    "family-chore-tracker-my-chores-card",
    ChoreTrackerMyChoresCard,
    "Chores: my chores today",
    "What's due today or overdue for whoever is looking, with chores anyone can do. Check them off right in the card.",
  ],
  [
    "family-chore-tracker-due-soon-card",
    ChoreTrackerDueSoonCard,
    "Chores: due this week",
    "Everyone's chores due in the next 7 days, with filter dropdowns for this card.",
  ],
  [
    "family-chore-tracker-area-card",
    ChoreTrackerAreaCard,
    "Chores: one area",
    "Chores in one area, such as the kitchen. Pick the area in the card's settings.",
  ],
  [
    "family-chore-tracker-person-card",
    ChoreTrackerPersonCard,
    "Chores: one person",
    "One person's chores, including the ones they help with. Pick the person in the card's settings.",
  ],
  [
    "family-chore-tracker-card",
    ChoreTrackerCard,
    "Chores: all chores",
    "Every chore, with filter dropdowns for due date, person and area that change only this card.",
  ],
];

/**
 * If an older copy of this file already defined the cards (for example from a
 * page or resource the browser kept from before an update), the names can't be
 * defined again. Give the existing cards this version's code instead, so the
 * dashboard doesn't keep running the old one until the page is reloaded.
 */
function takeOver(oldClass, newClass) {
  for (const [target, source, skip] of [
    [oldClass.prototype, newClass.prototype, ["constructor"]],
    [oldClass, newClass, ["length", "name", "prototype"]],
  ]) {
    for (const key of Object.getOwnPropertyNames(source)) {
      if (skip.includes(key)) continue;
      Object.defineProperty(target, key, Object.getOwnPropertyDescriptor(source, key));
    }
  }
}

const editorType = "family-chore-tracker-card-editor";
const existingEditor = customElements.get(editorType);
if (!existingEditor) customElements.define(editorType, ChoreTrackerCardEditor);
else if (existingEditor !== ChoreTrackerCardEditor) takeOver(existingEditor, ChoreTrackerCardEditor);

window.customCards = window.customCards || [];
for (const [type, cardClass, name, description] of CARDS) {
  const existing = customElements.get(type);
  if (existing) {
    if (existing !== cardClass && existing.cardVersion !== CARD_VERSION) takeOver(existing, cardClass);
    continue;
  }
  customElements.define(type, cardClass);
  window.customCards.push({ type, name, description, preview: true });
}
console.info(`%c FAMILY-CHORE-TRACKER-CARD %c ${CARD_VERSION} `, "background:#3f51b5;color:#fff", "");

window.ChoreTrackerCardHelpers = { choreMatches, dueText, dueLimit };
