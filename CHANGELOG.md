# Changelog

## 1.2.4

- Fixed: a card given a fixed height in a sections dashboard could still grow past it. The card now measures the space it's given, sizes its chore list to fit under the title and filters, and cuts off anything past the edge, whatever the theme does to the card's frame.
- If a browser still has an older copy of the card loaded after an update, the new copy now takes over instead of being ignored.
- The card's settings show its version, under **Title**.

## 1.2.2

- Fixed: a card given a fixed height in a sections dashboard could still grow past it. The card now takes its height from its place in the section, so the chores scroll inside it. Cards with the default **auto** height still grow to fit.

## 1.2.1

- The cards now keep to the size set in a sections dashboard's **Layout** settings: with a fixed height, the chores and the Add chore form scroll inside the card. With the default **auto** height the card still grows to fit.
- The integration adds the cards to the dashboards' resources by itself, so they show up in **Add card** on every device. A resource added by hand is taken over and kept up to date instead of being loaded twice. Dashboards with YAML resources are left alone.
- The cards find the Family Chore Tracker sensor by themselves, even if its entity id was changed. `entity` is now optional.

## 1.2.0

- One-time chores: pick **One time** instead of a repeat (in Configure, the card's Add chore form, or `unit: once` in the `add_chore` action). A one-time chore stays on the list until it's done, keeps its due date (it doesn't move on when the date passes), and leaves the list when it's checked off. The `family_chore_tracker_chore_completed` event still says who did it.
- The completed event has a new `one_time` field. For a one-time chore, `next_due` and `next_owner` are empty.
- `sensor.chores_due` shows `one_time` for each chore, and the card marks one-time chores.
- Chores saved by earlier versions keep working as they are.

## 1.1.0

- The next due date now counts from the previous due date, not the day the chore was done.
- Only the most recent time of a chore is kept: a chore that isn't done before its next time moves to that time instead of piling up. Whose turn it is stays the same.
- Monthly chores on the 29th to 31st no longer drift to an earlier day after a short month.
- `days_overdue` in the `family_chore_tracker_chore_due` event counts from the chore's most recent time.

## 1.0.0

- First release.
