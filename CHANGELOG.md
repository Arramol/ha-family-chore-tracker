# Changelog

## 1.1.0

- The next due date now counts from the previous due date, not the day the chore was done.
- Only the most recent time of a chore is kept: a chore that isn't done before its next time moves to that time instead of piling up. Whose turn it is stays the same.
- Monthly chores on the 29th to 31st no longer drift to an earlier day after a short month.
- `days_overdue` in the `family_chore_tracker_chore_due` event counts from the chore's most recent time.

## 1.0.0

- First release.
