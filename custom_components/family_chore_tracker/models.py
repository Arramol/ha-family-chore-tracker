"""Chore model and scheduling rules for the Family Chore Tracker integration.

This module has no Home Assistant imports so the rules can be tested alone.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
import uuid

from .const import (
    OWNER_ALTERNATE,
    OWNER_ANYONE,
    OWNER_FIXED,
    OWNER_MODES,
    SCHEDULE_DONE,
    SCHEDULES,
    UNIT_DAYS,
    UNIT_MONTHS,
    UNIT_ONCE,
    UNIT_WEEKS,
    UNITS,
)


def add_interval(start: date, amount: int, unit: str) -> date:
    """Return the date `amount` units after `start`.

    Months keep the same day of the month where they can; a chore done on
    January 31 and repeating monthly is next due on the last day of February.
    """
    if unit == UNIT_DAYS:
        return start + timedelta(days=amount)
    if unit == UNIT_WEEKS:
        return start + timedelta(weeks=amount)
    if unit == UNIT_ONCE:
        return start
    if unit == UNIT_MONTHS:
        month_index = start.month - 1 + amount
        year = start.year + month_index // 12
        month = month_index % 12 + 1
        day = min(start.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)
    raise ValueError(f"Unknown unit: {unit}")


def describe_frequency(amount: int, unit: str) -> str:
    """Return a short English phrase such as 'every 2 weeks' or 'one time'."""
    if unit == UNIT_ONCE:
        return "one time"
    singular = unit.rstrip("s")
    if amount == 1:
        return f"every {singular}"
    return f"every {amount} {unit}"


def validate_owner(
    owner_mode: str,
    people: list[str],
    helper: str | None = None,
    need_helper: set[str] | frozenset[str] = frozenset(),
) -> str | None:
    """Return an error key when the owner settings don't fit together.

    `need_helper` holds the members (such as a child) who can't be given a
    chore without someone helping; such a chore needs a `helper` who
    doesn't need help themselves.
    """
    if owner_mode not in OWNER_MODES:
        return "invalid_owner_mode"
    if owner_mode == OWNER_FIXED and len(people) != 1:
        return "fixed_needs_one_person"
    if owner_mode == OWNER_ALTERNATE and len(people) < 2:
        return "alternate_needs_two_people"
    if owner_mode != OWNER_ANYONE and any(p in need_helper for p in people):
        if helper is None:
            return "helper_required"
        if helper in need_helper:
            return "helper_needs_help"
    return None


@dataclass
class Chore:
    """One chore: repeating, or one time (`unit` is "once")."""

    name: str
    frequency: int = 1
    unit: str = UNIT_WEEKS
    owner_mode: str = OWNER_ANYONE
    people: list[str] = field(default_factory=list)
    turn: int = 0
    next_due: date = field(default_factory=date.today)
    last_done: date | None = None
    last_done_by: str | None = None
    notes: str = ""
    area_id: str | None = None
    helper: str | None = None
    # The schedule: the chore falls due on `anchor`, then every `frequency`
    # units after it. `step` counts which of those times `next_due` is.
    # Counting each time from the anchor, rather than from the time before,
    # keeps a monthly chore on the 31st from drifting to the 28th after
    # February.
    anchor: date | None = None
    step: int = 0
    # What the next due date counts from: the day it was done, or the day it
    # was due (see `complete`).
    schedule: str = SCHEDULE_DONE
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        """Keep values in range."""
        if self.unit not in UNITS:
            raise ValueError(f"Unknown unit: {self.unit}")
        if self.owner_mode not in OWNER_MODES:
            raise ValueError(f"Unknown owner mode: {self.owner_mode}")
        if self.schedule not in SCHEDULES:
            raise ValueError(f"Unknown schedule: {self.schedule}")
        self.frequency = max(1, int(self.frequency))
        if self.people:
            self.turn %= len(self.people)
        else:
            self.turn = 0
        if self.anchor is None:
            self.restart_schedule(self.next_due)

    @property
    def one_time(self) -> bool:
        """Return True for a chore that doesn't repeat."""
        return self.unit == UNIT_ONCE

    def occurrence(self, step: int) -> date:
        """Return the date of the chore's `step`th time after its anchor."""
        assert self.anchor is not None
        return add_interval(self.anchor, step * self.frequency, self.unit)

    def restart_schedule(self, first_due: date) -> None:
        """Start the schedule over: due on `first_due`, then every interval."""
        self.anchor = first_due
        self.step = 0
        self.next_due = first_due

    def roll_forward(self, today: date) -> int:
        """Drop missed times, so only the latest time that has arrived is kept.

        When a chore isn't done and its next time arrives, it moves to that
        time instead of piling up. Whose turn it is stays the same, since
        nobody did it. Returns how many times were dropped.
        """
        if self.one_time or self.schedule == SCHEDULE_DONE:
            # A one-time chore has no later time, and a chore that counts from
            # when it's done has no next time until it's done: either stays
            # due until it's done.
            return 0
        dropped = 0
        while self.occurrence(self.step + 1) <= today:
            self.step += 1
            dropped += 1
        if dropped:
            self.next_due = self.occurrence(self.step)
        return dropped

    @property
    def owner(self) -> str | None:
        """Return the person entity whose turn it is, or None for anyone."""
        if self.owner_mode == OWNER_ANYONE or not self.people:
            return None
        if self.owner_mode == OWNER_FIXED:
            return self.people[0]
        return self.people[self.turn % len(self.people)]

    def current_helper(self, need_helper: set[str] | frozenset[str]) -> str | None:
        """Return who helps this time: only when the owner needs a helper."""
        owner = self.owner
        if owner is not None and owner in need_helper:
            return self.helper
        return None

    @property
    def next_owner(self) -> str | None:
        """Return who will own the chore after the next completion."""
        if self.owner_mode != OWNER_ALTERNATE or not self.people:
            return self.owner
        return self.people[(self.turn + 1) % len(self.people)]

    def days_until_due(self, today: date) -> int:
        """Return days until due; 0 is due today, negative is overdue."""
        return (self.next_due - today).days

    def is_due(self, today: date) -> bool:
        """Return True when the chore is due today or overdue."""
        return self.days_until_due(today) <= 0

    def status(self, today: date) -> str:
        """Return 'overdue', 'due' or 'upcoming'."""
        days = self.days_until_due(today)
        if days < 0:
            return "overdue"
        if days == 0:
            return "due"
        return "upcoming"

    def complete(self, on: date, by: str | None = None) -> None:
        """Mark the chore done on `on` and schedule the next time.

        Counting from when it was done (the default), a weekly chore done on
        Wednesday is next due the Wednesday after.

        Counting from the due date, a weekly chore due on Monday and done on
        Wednesday is next due the following Monday. Done early, it moves to
        the time after the one it was due. Either way the new due date is
        after `on`.

        For an alternating chore, the turn passes to the person after whoever
        did it. So if Jordan does a chore on Taylor's turn, the next turn is
        Taylor's again; if no one is named, it passes to the next person.

        A one-time chore only records who did it and when; the chore list
        then removes it.
        """
        if self.one_time:
            self.last_done = on
            self.last_done_by = by
            return
        if self.schedule == SCHEDULE_DONE:
            self.restart_schedule(add_interval(on, self.frequency, self.unit))
        else:
            self.roll_forward(on)
            self.step += 1
            self.next_due = self.occurrence(self.step)
        self.last_done = on
        self.last_done_by = by
        if self.owner_mode == OWNER_ALTERNATE and self.people:
            if by is not None and by in self.people:
                self.turn = (self.people.index(by) + 1) % len(self.people)
            else:
                self.turn = (self.turn + 1) % len(self.people)

    def set_turn(self, person: str) -> None:
        """Make it `person`'s turn, if they share this chore."""
        if person in self.people:
            self.turn = self.people.index(person)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict for storage."""
        return {
            "id": self.id,
            "name": self.name,
            "frequency": self.frequency,
            "unit": self.unit,
            "owner_mode": self.owner_mode,
            "people": list(self.people),
            "turn": self.turn,
            "next_due": self.next_due.isoformat(),
            "last_done": self.last_done.isoformat() if self.last_done else None,
            "last_done_by": self.last_done_by,
            "notes": self.notes,
            "area_id": self.area_id,
            "helper": self.helper,
            "anchor": self.anchor.isoformat() if self.anchor else None,
            "step": self.step,
            "schedule": self.schedule,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chore:
        """Build a chore from stored data."""
        return cls(
            id=data["id"],
            name=data["name"],
            frequency=data.get("frequency", 1),
            unit=data.get("unit", UNIT_WEEKS),
            owner_mode=data.get("owner_mode", OWNER_ANYONE),
            people=list(data.get("people", [])),
            turn=data.get("turn", 0),
            next_due=date.fromisoformat(data["next_due"]),
            last_done=(
                date.fromisoformat(data["last_done"])
                if data.get("last_done")
                else None
            ),
            last_done_by=data.get("last_done_by"),
            notes=data.get("notes", ""),
            area_id=data.get("area_id"),
            helper=data.get("helper"),
            # Chores saved before version 1.1 have no schedule yet: it then
            # starts at their next due date.
            anchor=date.fromisoformat(data["anchor"]) if data.get("anchor") else None,
            step=data.get("step", 0),
            # Chores saved before version 1.3 count from when they're done.
            schedule=data.get("schedule", SCHEDULE_DONE),
        )


def default_owner_mode(people: list[str]) -> str:
    """Pick an owner mode for a chore added from the to-do list."""
    if len(people) >= 2:
        return OWNER_ALTERNATE
    if len(people) == 1:
        return OWNER_FIXED
    return OWNER_ANYONE
