"""Constants for the Family Chore Tracker integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "family_chore_tracker"

CONF_HELPERS_NEEDED: Final = "need_helper"
CONF_MEMBERS: Final = "members"
CONF_OTHER_MEMBERS: Final = "other_members"
CONF_PEOPLE: Final = "people"
CONF_REMINDER_TIME: Final = "reminder_time"

DEFAULT_NAME: Final = "Chores"
DEFAULT_REMINDER_TIME: Final = "08:00:00"

# How a chore's owner is chosen.
OWNER_FIXED: Final = "fixed"
OWNER_ALTERNATE: Final = "alternate"
OWNER_ANYONE: Final = "anyone"
OWNER_MODES: Final = [OWNER_FIXED, OWNER_ALTERNATE, OWNER_ANYONE]

# Units for how often a chore repeats.
UNIT_DAYS: Final = "days"
UNIT_WEEKS: Final = "weeks"
UNIT_MONTHS: Final = "months"
# A one-time chore doesn't repeat: it leaves the list once it's done.
UNIT_ONCE: Final = "once"
UNITS: Final = [UNIT_DAYS, UNIT_WEEKS, UNIT_MONTHS, UNIT_ONCE]

# What a repeating chore's next due date counts from.
SCHEDULE_DONE: Final = "done"  # the day it was done
SCHEDULE_DUE: Final = "due"  # the day it was due
SCHEDULES: Final = [SCHEDULE_DONE, SCHEDULE_DUE]
DEFAULT_SCHEDULE: Final = SCHEDULE_DONE

# Filters shared by the filter selects and the filtered to-do list.
FILTER_AREA: Final = "area"
FILTER_PERSON: Final = "person"
FILTER_DUE: Final = "due"
ALL_AREAS: Final = "All areas"
NO_AREA: Final = "No area"
EVERYONE: Final = "Everyone"
ANYONE: Final = "Anyone"
DUE_ALL: Final = "all"
DUE_OVERDUE: Final = "overdue"
DUE_TODAY: Final = "today"
DUE_WEEK: Final = "week"
DUE_MONTH: Final = "month"
DUE_OPTIONS: Final = [DUE_ALL, DUE_OVERDUE, DUE_TODAY, DUE_WEEK, DUE_MONTH]
DEFAULT_FILTERS: Final = {FILTER_AREA: ALL_AREAS, FILTER_PERSON: EVERYONE, FILTER_DUE: DUE_ALL}

# Chore fields used by the options flow and the actions.
ATTR_AREA: Final = "area"
ATTR_CHORE: Final = "chore"
ATTR_COMPLETED_BY: Final = "completed_by"
ATTR_DATE: Final = "date"
ATTR_FREQUENCY: Final = "frequency"
ATTR_HELPER: Final = "helper"
ATTR_NAME: Final = "name"
ATTR_NEXT_DUE: Final = "next_due"
ATTR_NOTES: Final = "notes"
ATTR_OWNER_MODE: Final = "owner_mode"
ATTR_PEOPLE: Final = "people"
ATTR_SCHEDULE: Final = "schedule"
ATTR_TURN: Final = "turn"
ATTR_UNIT: Final = "unit"

# Events fired on the event bus.
EVENT_CHORE_COMPLETED: Final = "family_chore_tracker_chore_completed"
EVENT_CHORE_DUE: Final = "family_chore_tracker_chore_due"

# Actions.
SERVICE_ADD_CHORE: Final = "add_chore"
SERVICE_COMPLETE_CHORE: Final = "complete_chore"
SERVICE_UPDATE_CHORE: Final = "update_chore"
SERVICE_REMOVE_CHORE: Final = "remove_chore"

STORAGE_VERSION: Final = 1
STORAGE_KEY: Final = DOMAIN
