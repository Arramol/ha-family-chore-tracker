# Changelog

## 1.3.1

- The card's edit form (tap a chore's name) has a **Delete** button. It asks before deleting, since a deleted chore can't be brought back.
- New action `family_chore_tracker.remove_chore` deletes a chore by name or id.

## 1.3.0

- Each repeating chore now has a **Next due date counts from** setting: **the day it was done** (new default) or **the day it was due** (how 1.1 to 1.2 worked). It's in the card's forms, in **Configure**, and in the actions as `schedule: done` or `schedule: due`.
- **Chores saved by earlier versions switch to counting from the day they're done.** To keep one on its own days, edit it and pick **The day it was due**.
- Tap a chore's name on a card to edit it: rename it, move its next due date, or change any other setting.
- The edit form's **Mark done** button records a chore done on an earlier day (**Done on**). The `complete_chore` action's `date` does the same, and a day that hasn't come yet is refused.
- New action `family_chore_tracker.update_chore` changes a chore's settings.
- `sensor.chores_due` shows each chore's settings (`every`, `unit`, `schedule`, `people_names`, `helper_member`, `notes`) for the cards' edit form.

## 1.2.6

- Fixed: in the **Add card** menu, only "Chores: all chores" seemed to have a preview. Its preview listed every chore and was very tall, and the menu centres each preview in that height, so the other chore cards' previews sat far down, out of sight. Previews now show only the first few chores.

## 1.2.5

- Fixed: in a card's settings, the switches for options that are on by default (filter dropdowns, chores anyone can do, area, whose turn, Add chore button) showed as off until switched off and on again. The settings now show each option as the card uses it, and leave untouched defaults out of the card's saved settings.
- The settings also show a Due of a number of days set in YAML, and an area given by name.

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
