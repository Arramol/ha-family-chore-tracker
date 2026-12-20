# Changelog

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
