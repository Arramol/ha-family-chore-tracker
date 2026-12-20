import { JSDOM } from "jsdom";
import fs from "fs";
import assert from "assert/strict";

const src = fs.readFileSync(process.argv[2], "utf8");
const dom = new JSDOM(`<!doctype html><body></body>`, { runScripts: "outside-only", url: "http://localhost/" });
const { window } = dom;
window.eval(src);
const { choreMatches, dueText } = window.ChoreTrackerCardHelpers;

const chores = [
  { id: "1", name: "Dishes", area: "kitchen", area_name: "Kitchen", status: "overdue", due: "2026-12-17", days_until_due: -2, owner_name: "Jordan", helper_name: null },
  { id: "2", name: "Feed dog", area: "kitchen", area_name: "Kitchen", status: "due", due: "2026-12-19", days_until_due: 0, owner_name: "Sam", helper_name: "Taylor" },
  { id: "3", name: "Recycling", area: null, area_name: "No area", status: "due", due: "2026-12-19", days_until_due: 0, owner_name: "Anyone", helper_name: null },
  { id: "4", name: "Wipe <b>counters</b>", area: "kitchen", area_name: "Kitchen", status: "upcoming", due: "2026-12-23", days_until_due: 4, owner_name: "Taylor", helper_name: null },
  { id: "5", name: "Mow", area: "yard", area_name: "Yard", status: "upcoming", due: "2027-01-20", days_until_due: 32, owner_name: "Jordan", helper_name: null },
];
const names = (f) => chores.filter((c) => choreMatches(c, f)).map((c) => c.id).join("");
assert.equal(names({}), "12345");
assert.equal(names({ due: "today" }), "123");
assert.equal(names({ due: "overdue" }), "1");
assert.equal(names({ due: "week" }), "1234");
assert.equal(names({ due: "10" }), "1234");
assert.equal(names({ person: "Taylor" }), "234");
assert.equal(names({ person: "Taylor", include_anyone: false }), "24");
assert.equal(names({ person: "Anyone" }), "3");
assert.equal(names({ area: "Kitchen" }), "124");
assert.equal(names({ area: "kitchen", due: "today" }), "12");
assert.equal(names({ area: "No area" }), "3");
assert.equal(dueText(chores[0]), "2 days overdue");
assert.equal(dueText(chores[1]), "Today");
assert.match(dueText(chores[4]), /Jan/);

// The element.
const calls = [];
const state = { entity_id: "sensor.chores_due", state: "3", attributes: { chores, members: ["Jordan", "Taylor", "Sam"], need_helper: ["Sam"], areas: ["Kitchen", "Yard"] } };
const hass = {
  user: { name: "Taylor" },
  states: { "sensor.chores_due": state },
  callService: async (d, s, data) => { calls.push([d, s, data]); },
};
const Card = window.customElements.get("family-chore-tracker-card");
assert.ok(Card, "defined");
const j = (o) => JSON.stringify(o);
assert.equal(j(window.customCards.map((c) => c.type)), j([
  "family-chore-tracker-my-chores-card", "family-chore-tracker-due-soon-card", "family-chore-tracker-area-card",
  "family-chore-tracker-person-card", "family-chore-tracker-card"]));
assert.ok(window.customCards.every((c) => c.preview && c.name.startsWith("Chores: ") && c.description));
const stub = (type) => j(window.customElements.get(type).getStubConfig(hass));
assert.equal(stub("family-chore-tracker-card"), j({ title: "All chores", due: "all" }));
assert.equal(stub("family-chore-tracker-my-chores-card"), j({ title: "My chores today", due: "today", person: "me" }));
assert.equal(stub("family-chore-tracker-due-soon-card"), j({ title: "Due this week", due: "week" }));
assert.equal(stub("family-chore-tracker-area-card"), j({ title: "Kitchen chores", due: "week", area: "kitchen", show_filters: false }));
assert.equal(stub("family-chore-tracker-person-card"), j({ title: "Sam's chores", due: "week", person: "Sam", include_anyone: false, show_filters: false }));
// Each picker entry renders with its stub config (as the Add card preview does).
for (const c of window.customCards) {
  const el = window.document.createElement(c.type);
  el.setConfig(window.customElements.get(c.type).getStubConfig(hass));
  el.hass = hass;
  assert.ok(el.shadowRoot.querySelector(".title").textContent.length > 0, c.type);
}
const form = Card.getConfigForm();
const personField = form.schema.find((f) => f.name === "person");
assert.equal(j(personField.selector.select.options.map((o) => o.value)), j(["me", "Jordan", "Taylor", "Sam", "Anyone"]));
assert.equal(personField.selector.select.custom_value, true);
assert.equal(window.customElements.get("family-chore-tracker-area-card").getConfigForm().schema.length, form.schema.length);

const card = window.document.createElement("family-chore-tracker-card");
window.document.body.appendChild(card);
card.setConfig({ title: "My chores", person: "me", due: "today" });
card.hass = hass;
const root = card.shadowRoot;
const rowNames = () => [...root.querySelectorAll(".row .name")].map((e) => e.textContent);
assert.deepEqual(rowNames(), ["Feed dog", "Recycling"]);
assert.equal(root.querySelector(".badge").textContent, "2");
assert.equal(root.querySelectorAll(".row .sub")[0].textContent, "Kitchen · Sam with Taylor");
// Change this card's filter: person -> Everyone, due -> week.
const sel = (k) => root.querySelector(`select[data-kind="${k}"]`);
assert.equal(sel("person").value, "Taylor");
sel("person").value = ""; sel("person").dispatchEvent(new window.Event("change"));
assert.deepEqual(rowNames(), ["Dishes", "Feed dog", "Recycling"]);
sel("due").value = "week"; sel("due").dispatchEvent(new window.Event("change"));
assert.deepEqual(rowNames(), ["Dishes", "Feed dog", "Recycling", "Wipe <b>counters</b>"]);
assert.equal(root.querySelector("b"), null, "escaped");
sel("area").value = "Kitchen"; sel("area").dispatchEvent(new window.Event("change"));
assert.deepEqual(rowNames(), ["Dishes", "Feed dog", "Wipe <b>counters</b>"]);
// Remembered on this device for a new card with the same settings.
const card2 = window.document.createElement("family-chore-tracker-card");
card2.setConfig({ title: "My chores", person: "me", due: "today" });
card2.hass = hass;
assert.equal(card2.shadowRoot.querySelectorAll(".row").length, 3);
// A second card with other settings is unaffected.
const card3 = window.document.createElement("family-chore-tracker-card");
card3.setConfig({ title: "Yard", area: "yard", show_filters: false });
card3.hass = hass;
assert.deepEqual([...card3.shadowRoot.querySelectorAll(".row .name")].map((e) => e.textContent), ["Mow"]);
assert.equal(card3.shadowRoot.querySelector("select"), null);
// Reset.
root.querySelector("button.reset").dispatchEvent(new window.Event("click"));
assert.deepEqual(rowNames(), ["Feed dog", "Recycling"]);
// Check off.
root.querySelector('button.check[data-id="2"]').dispatchEvent(new window.Event("click"));
await new Promise((r) => setTimeout(r, 0));
assert.equal(JSON.stringify(calls), JSON.stringify([["family_chore_tracker", "complete_chore", { chore: "2" }]]));
// An entity that doesn't exist falls back to the chores sensor that does.
const card4 = window.document.createElement("family-chore-tracker-card");
card4.setConfig({ entity: "sensor.nope" }); card4.hass = hass;
assert.ok(card4.shadowRoot.querySelectorAll(".row").length > 0);
// A renamed sensor is found by its marker attribute.
const renamed = { ...hass, states: { "sensor.something_else": { ...state, entity_id: "sensor.something_else", attributes: { ...state.attributes, integration: "family_chore_tracker" } } } };
const card5 = window.document.createElement("family-chore-tracker-card");
card5.setConfig({}); card5.hass = renamed;
assert.equal(card5.shadowRoot.querySelectorAll(".row").length, chores.length);
// No chores sensor at all.
const card6 = window.document.createElement("family-chore-tracker-card");
card6.setConfig({}); card6.hass = { ...hass, states: {} };
assert.match(card6.shadowRoot.textContent, /isn't available/);
// Layout: grows by default, and the list scrolls inside a fixed size.
assert.equal(card5.getGridOptions().rows, "auto");
assert.ok(card5.getGridOptions().min_rows >= 1);
assert.ok(card5.shadowRoot.querySelector("ha-card > .body > .list"), "list inside the scrolling body");
assert.match(card5.shadowRoot.querySelector("style").textContent, /\.body \{[^}]*overflow-y: auto/);
assert.match(card5.shadowRoot.querySelector("style").textContent, /ha-card \{[^}]*height: 100%/);
// In a fixed-height grid cell, the card takes the cell's height.
const cell = window.document.createElement("div");
cell.className = "card fit-rows";
Object.defineProperty(cell, "clientHeight", { value: 312 });
const wrapper = window.document.createElement("hui-card");
cell.appendChild(wrapper);
window.document.body.appendChild(cell);
const fitted = window.document.createElement("family-chore-tracker-card");
fitted.setConfig({});
wrapper.appendChild(fitted);
fitted.hass = hass;
assert.equal(fitted.style.height, "312px");
assert.equal(fitted.style.overflow, "hidden");
assert.match(fitted.shadowRoot.querySelector(".body").style.maxHeight, /^\d+px$/);
// Switched back to auto height: the card grows to fit again.
cell.className = "card";
await new Promise((r) => setTimeout(r, 0));
assert.equal(fitted.style.height, "");
assert.equal(fitted.style.overflow, "");
assert.equal(fitted.shadowRoot.querySelector(".body").style.maxHeight, "");
cell.remove();
assert.equal(fitted._cell, null);
// The version shows in the card's settings form.
const helper = window.customElements.get("family-chore-tracker-card").getConfigForm().computeHelper({ name: "title" });
assert.match(helper, /Card version \d+\.\d+\.\d+/);
// The settings editor shows the card's defaults: switches that are on by
// default show as on, and untouched defaults stay out of the saved settings.
const editor = window.customElements.get("family-chore-tracker-card").getConfigElement();
assert.equal(editor.tagName.toLowerCase(), "family-chore-tracker-card-editor");
const saved = [];
editor.addEventListener("config-changed", (ev) => saved.push(ev.detail.config));
editor.hass = { ...hass, areas: { kitchen: { area_id: "kitchen", name: "Kitchen" } } };
editor.setConfig({ type: "custom:family-chore-tracker-card", title: "All chores", due: "10", area: "Kitchen", person: "Sam", grid_options: { rows: 5 } });
const haForm = editor.querySelector("ha-form");
for (const key of ["show_filters", "show_area", "show_person", "show_add", "include_anyone"]) {
  assert.equal(haForm.data[key], true, `${key} shows as on`);
}
assert.equal(haForm.data.title, "All chores");
assert.equal(haForm.data.area, "kitchen", "area name shown as the picker's area");
assert.equal(haForm.schema.find((f) => f.name === "due").selector.select.options[0].value, "10");
// Turn one switch off and clear the person.
const { person: _cleared, ...formValue } = { ...haForm.data, show_area: false };
haForm.dispatchEvent(new window.CustomEvent("value-changed", { detail: { value: formValue } }));
assert.equal(j(saved.at(-1)), j({ type: "custom:family-chore-tracker-card", title: "All chores", due: "10", area: "Kitchen", grid_options: { rows: 5 }, show_area: false }));

// Add card menu previews: every entry shows its card, with a short list, so
// a card listing every chore doesn't push the others out of sight.
for (const entry of window.customCards.filter((c) => c.type.startsWith("family-chore-tracker"))) {
  const el = window.document.createElement(entry.type);
  el.setConfig({ type: `custom:${entry.type}`, ...window.customElements.get(entry.type).getStubConfig(hass) });
  el.hass = hass;
  const pickerCard = window.document.createElement("div");
  pickerCard.className = "card";
  const preview = window.document.createElement("div");
  preview.className = "preview";
  pickerCard.appendChild(preview);
  preview.appendChild(el);
  window.document.body.appendChild(pickerCard);
  assert.ok(el.shadowRoot.querySelector(".title").textContent, `${entry.type} has a title`);
  assert.ok(el.shadowRoot.querySelectorAll(".row").length > 0 || el.shadowRoot.querySelector(".empty"), `${entry.type} shows chores or says none match`);
  assert.equal(el.shadowRoot.querySelector(".body").style.maxHeight, "260px", `${entry.type} preview is short`);
  pickerCard.remove();
}
// On a dashboard, the list isn't cut short.
assert.equal(card5.shadowRoot.querySelector(".body").style.maxHeight, "");

// A newer copy of the file takes over cards an older copy already defined.
const newer = src.replace(/const CARD_VERSION = "[^"]+";/, 'const CARD_VERSION = "9.9.9";');
window.eval(`(function () {${newer}\n})()`);
assert.equal(window.customElements.get("family-chore-tracker-card").cardVersion, "9.9.9");
assert.match(window.customElements.get("family-chore-tracker-card").getConfigForm().computeHelper({ name: "title" }), /9\.9\.9/);
assert.equal(window.customCards.filter((c) => c.type === "family-chore-tracker-card").length, 1);

// A fixed height in a sections dashboard comes from the cell's --row-size.
assert.match(card5.shadowRoot.querySelector("style").textContent, /:host \{[^}]*height: calc\(var\(--row-size\)/);

// ----- Add chore form -----
calls.length = 0;
const fc = window.document.createElement("family-chore-tracker-card");
fc.setConfig({ title: "Kitchen", area: "kitchen", show_filters: false });
fc.hass = hass;
const fr = fc.shadowRoot;
const field = (name) => fr.querySelector(`.add-form [data-field="${name}"]`);
const setField = (name, value) => {
  const el = field(name); el.value = value;
  el.dispatchEvent(new window.Event(el.tagName === "SELECT" ? "change" : "input"));
};
fr.querySelector("button.add").dispatchEvent(new window.Event("click"));
assert.ok(fr.querySelector(".add-form"), "form opens");
assert.equal(fr.querySelector("button.add"), null, "add button hidden while form open");
assert.equal(field("area").value, "Kitchen", "area from card filter");
assert.equal(field("owner_mode").value, "alternate");
assert.equal(j([...fr.querySelectorAll("[data-person]")].filter((b) => b.checked).map((b) => b.dataset.person)), j(["Jordan", "Taylor"]));
assert.equal(field("first").value, "Taylor", "signed-in user goes first");
assert.equal(field("helper"), null);
// Empty name is refused without calling the service.
fr.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
assert.match(fr.querySelector(".add-form .error").textContent, /name/);
assert.equal(calls.length, 0);
setField("name", "Wipe counters");
// Add Sam to the rotation: helper field appears, defaulting to the signed-in grown-up.
const samBox = fr.querySelector('[data-person="Sam"]');
samBox.checked = true; samBox.dispatchEvent(new window.Event("change"));
assert.equal(field("name").value, "Wipe counters", "typing kept after redraw");
assert.equal(field("helper").value, "Taylor");
setField("first", "Sam");
setField("frequency", "2");
setField("unit", "days");
setField("notes", "Use the spray");
// A sensor update while the form is open keeps the form as it is.
hass.states = { "sensor.chores_due": { ...state } };
fc.hass = { ...hass };
assert.equal(field("name").value, "Wipe counters");
fr.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
await new Promise((r) => setTimeout(r, 0));
assert.equal(j(calls), j([["family_chore_tracker", "add_chore", {
  name: "Wipe counters", frequency: 2, unit: "days", schedule: "done", owner_mode: "alternate",
  next_due: calls[0][2].next_due, notes: "Use the spray",
  people: ["Sam", "Jordan", "Taylor"], area: "Kitchen", helper: "Taylor" }]]));
assert.match(calls[0][2].next_due, /^\d{4}-\d{2}-\d{2}$/);
assert.equal(fr.querySelector(".add-form"), null, "form closes after adding");

// Person card prefill: Sam's card -> fixed Sam with a helper.
calls.length = 0;
const pc = window.document.createElement("family-chore-tracker-person-card");
pc.setConfig({ person: "Sam", show_filters: false });
pc.hass = hass;
pc.shadowRoot.querySelector("button.add").dispatchEvent(new window.Event("click"));
const pf = (n) => pc.shadowRoot.querySelector(`.add-form [data-field="${n}"]`);
assert.equal(pf("owner_mode").value, "fixed");
assert.equal(pf("person").value, "Sam");
assert.equal(pf("helper").value, "Taylor");
assert.equal(pf("area").value, "");
// Switch to Anyone: no people, no helper sent.
pf("owner_mode").value = "anyone"; pf("owner_mode").dispatchEvent(new window.Event("change"));
pf("name").value = "Recycle"; pf("name").dispatchEvent(new window.Event("input"));
pc.shadowRoot.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
await new Promise((r) => setTimeout(r, 0));
assert.equal(calls[0][2].owner_mode, "anyone");
assert.ok(!("people" in calls[0][2]) && !("helper" in calls[0][2]));

// One-time chore: no "Every" fields, unit "once", and the list marks it.
calls.length = 0;
const oc = window.document.createElement("family-chore-tracker-card");
oc.setConfig({ show_filters: false }); oc.hass = hass;
oc.shadowRoot.querySelector("button.add").dispatchEvent(new window.Event("click"));
const of = (n) => oc.shadowRoot.querySelector(`.add-form [data-field="${n}"]`);
assert.ok(of("frequency") && of("unit"));
of("name").value = "Hang pictures"; of("name").dispatchEvent(new window.Event("input"));
of("repeats").value = "once"; of("repeats").dispatchEvent(new window.Event("change"));
assert.equal(of("frequency"), null);
assert.equal(of("unit"), null);
assert.equal(of("name").value, "Hang pictures", "typing kept after redraw");
assert.match(oc.shadowRoot.querySelector(".add-form").textContent, /\bDue\b/);
oc.shadowRoot.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
await new Promise((r) => setTimeout(r, 0));
assert.equal(calls[0][2].unit, "once");
assert.equal(calls[0][2].frequency, 1);
const onceState = { ...state, attributes: { ...state.attributes, chores: [{ ...chores[2], one_time: true }] } };
const lc = window.document.createElement("family-chore-tracker-card");
lc.setConfig({ show_filters: false }); lc.hass = { ...hass, states: { "sensor.chores_due": onceState } };
assert.match(lc.shadowRoot.querySelector(".sub").textContent, /One time/);

// Editing a chore from the card: tap its name.
calls.length = 0;
const editState = {
  ...state,
  attributes: {
    ...state.attributes,
    chores: [{ ...chores[1], every: 1, unit: "weeks", schedule: "done", owner_mode: "alternate",
      people_names: ["Sam", "Taylor"], helper_member: "Jordan", notes: "Bowl by the door" }],
  },
};
const ec2 = window.document.createElement("family-chore-tracker-card");
ec2.setConfig({ show_filters: false });
ec2.hass = { ...hass, states: { "sensor.chores_due": editState } };
const er = ec2.shadowRoot;
const ef2 = (n) => er.querySelector(`.add-form [data-field="${n}"]`);
er.querySelector('button.edit[data-edit="2"]').dispatchEvent(new window.Event("click"));
assert.match(er.querySelector(".add-form .form-title").textContent, /Edit Feed dog/);
assert.equal(ef2("name").value, "Feed dog");
assert.equal(ef2("area").value, "Kitchen");
assert.equal(ef2("schedule").value, "done");
assert.equal(ef2("owner_mode").value, "alternate");
assert.equal(ef2("first").value, "Sam");
assert.equal(ef2("helper").value, "Jordan");
assert.equal(ef2("next_due").value, "2026-12-19");
assert.equal(ef2("notes").value, "Bowl by the door");
// Rename it, move its due date, and count from the due date.
ef2("name").value = "Feed the dog"; ef2("name").dispatchEvent(new window.Event("input"));
ef2("next_due").value = "2026-12-22"; ef2("next_due").dispatchEvent(new window.Event("input"));
ef2("schedule").value = "due"; ef2("schedule").dispatchEvent(new window.Event("change"));
er.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
await new Promise((r) => setTimeout(r, 0));
assert.equal(j(calls), j([["family_chore_tracker", "update_chore", {
  name: "Feed the dog", frequency: 1, unit: "weeks", schedule: "due", owner_mode: "alternate",
  next_due: "2026-12-22", notes: "Bowl by the door", chore: "2", area: "Kitchen", helper: "Jordan",
  people: ["Sam", "Taylor"], turn: "Sam" }]]));
assert.equal(er.querySelector(".add-form"), null, "form closes after saving");
// Mark it done on an earlier day.
calls.length = 0;
er.querySelector('button.edit[data-edit="2"]').dispatchEvent(new window.Event("click"));
ef2("done_on").value = "2026-12-18"; ef2("done_on").dispatchEvent(new window.Event("input"));
er.querySelector(".add-form .mark-done").dispatchEvent(new window.Event("click"));
await new Promise((r) => setTimeout(r, 0));
assert.equal(j(calls), j([["family_chore_tracker", "complete_chore", { chore: "2", date: "2026-12-18" }]]));
assert.equal(er.querySelector(".add-form"), null);
// A day that hasn't come yet is refused in the form.
calls.length = 0;
er.querySelector('button.edit[data-edit="2"]').dispatchEvent(new window.Event("click"));
ef2("done_on").value = "2999-01-01"; ef2("done_on").dispatchEvent(new window.Event("input"));
er.querySelector(".add-form .mark-done").dispatchEvent(new window.Event("click"));
await new Promise((r) => setTimeout(r, 0));
assert.equal(calls.length, 0);
assert.match(er.querySelector(".add-form .error").textContent, /already come/);
// Delete asks first; Keep it backs out, Delete chore removes it.
er.querySelector(".add-form .cancel").dispatchEvent(new window.Event("click"));
calls.length = 0;
er.querySelector('button.edit[data-edit="2"]').dispatchEvent(new window.Event("click"));
assert.equal(er.querySelector(".add-form .delete-yes"), null);
er.querySelector(".add-form .delete").dispatchEvent(new window.Event("click"));
assert.match(er.querySelector(".add-form .confirm-delete").textContent, /Delete Feed dog\? This can't be undone/);
assert.equal(calls.length, 0, "nothing deleted before the second tap");
er.querySelector(".add-form .keep").dispatchEvent(new window.Event("click"));
assert.equal(er.querySelector(".add-form .confirm-delete"), null);
assert.ok(er.querySelector(".add-form .delete"));
er.querySelector(".add-form .delete").dispatchEvent(new window.Event("click"));
er.querySelector(".add-form .delete-yes").dispatchEvent(new window.Event("click"));
await new Promise((r) => setTimeout(r, 0));
assert.equal(j(calls), j([["family_chore_tracker", "remove_chore", { chore: "2" }]]));
assert.equal(er.querySelector(".add-form"), null, "form closes after deleting");
// The Add form has no Delete button.
er.querySelector("button.add")?.dispatchEvent(new window.Event("click"));
assert.equal(er.querySelector(".add-form .delete"), null);
er.querySelector(".add-form .cancel")?.dispatchEvent(new window.Event("click"));
er.querySelector('button.edit[data-edit="2"]').dispatchEvent(new window.Event("click"));
// One-time chores have no "counts from" choice.
ef2("repeats").value = "once"; ef2("repeats").dispatchEvent(new window.Event("change"));
assert.equal(ef2("schedule"), null);

// Server error stays in the form.
const failing = { ...hass, callService: async () => { throw new Error("There's already a chore with that name."); } };
const ec = window.document.createElement("family-chore-tracker-card");
ec.setConfig({ show_filters: false }); ec.hass = failing;
ec.shadowRoot.querySelector("button.add").dispatchEvent(new window.Event("click"));
const ef = (n) => ec.shadowRoot.querySelector(`.add-form [data-field="${n}"]`);
ef("name").value = "Dishes"; ef("name").dispatchEvent(new window.Event("input"));
ec.shadowRoot.querySelector(".add-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
await new Promise((r) => setTimeout(r, 0));
assert.match(ec.shadowRoot.querySelector(".add-form .error").textContent, /already a chore/);
assert.equal(ef("name").value, "Dishes");
ec.shadowRoot.querySelector(".add-form .cancel").dispatchEvent(new window.Event("click"));
assert.equal(ec.shadowRoot.querySelector(".add-form"), null);
// show_add: false hides the button.
const nc = window.document.createElement("family-chore-tracker-card");
nc.setConfig({ show_add: false }); nc.hass = hass;
assert.equal(nc.shadowRoot.querySelector("button.add"), null);
console.log("card tests passed");
