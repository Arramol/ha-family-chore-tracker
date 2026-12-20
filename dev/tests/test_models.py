from datetime import date

from custom_components.family_chore_tracker.models import Chore, add_interval, validate_owner


def test_add_interval_months_clamps():
    assert add_interval(date(2027, 1, 31), 1, "months") == date(2027, 2, 28)
    assert add_interval(date(2026, 12, 15), 2, "months") == date(2027, 2, 15)
    assert add_interval(date(2026, 12, 19), 2, "weeks") == date(2027, 1, 2)


def test_alternate_rotation():
    c = Chore(name="Dishes", frequency=1, unit="days", owner_mode="alternate",
              people=["person.jordan", "person.taylor"], next_due=date(2026, 12, 19))
    assert c.owner == "person.jordan"
    c.complete(date(2026, 12, 19))
    assert c.owner == "person.taylor" and c.next_due == date(2026, 12, 20)
    # Jordan does it on Taylor's turn: Taylor is up next again.
    c.complete(date(2026, 12, 20), by="person.jordan")
    assert c.owner == "person.taylor"
    c.complete(date(2026, 12, 21), by="person.taylor")
    assert c.owner == "person.jordan"


def test_fixed_and_validation():
    c = Chore(name="Trash", owner_mode="fixed", people=["person.jordan"])
    c.complete(date(2026, 12, 19), by="person.taylor")
    assert c.owner == "person.jordan"
    assert validate_owner("fixed", ["a", "b"]) == "fixed_needs_one_person"
    assert validate_owner("alternate", ["a"]) == "alternate_needs_two_people"
    assert validate_owner("anyone", []) is None


def test_roundtrip():
    c = Chore(name="Mop", owner_mode="alternate", people=["person.a", "person.b"], turn=1,
              next_due=date(2026, 12, 1), last_done=date(2026, 11, 1), last_done_by="person.a")
    assert Chore.from_dict(c.as_dict()) == c


def test_helper_rules():
    need = frozenset({"sam"})
    assert validate_owner("fixed", ["sam"], None, need) == "helper_required"
    assert validate_owner("fixed", ["sam"], "sam", need) == "helper_needs_help"
    assert validate_owner("fixed", ["sam"], "person.jordan", need) is None
    c = Chore(name="Feed dog", owner_mode="alternate", people=["sam", "person.taylor"],
              helper="person.jordan", next_due=date(2026, 12, 19))
    assert c.current_helper(need) == "person.jordan"
    c.complete(date(2026, 12, 19))
    assert c.owner == "person.taylor" and c.current_helper(need) is None


def test_next_due_counts_from_due_date():
    c = Chore(name="Mop", frequency=1, unit="weeks", next_due=date(2026, 12, 14),
              schedule="due")  # a Monday
    c.complete(date(2026, 12, 16))  # done on Wednesday, two days late
    assert c.next_due == date(2026, 12, 21)  # the next Monday
    c.complete(date(2026, 12, 18))  # done early, on Friday
    assert c.next_due == date(2026, 12, 28)
    assert c.last_done == date(2026, 12, 18)


def test_missed_times_are_dropped_and_turn_kept():
    c = Chore(name="Bins", frequency=1, unit="weeks", owner_mode="alternate",
              people=["a", "b"], next_due=date(2026, 12, 1), schedule="due")
    assert c.roll_forward(date(2026, 12, 7)) == 0  # still the same time, now overdue
    assert c.next_due == date(2026, 12, 1)
    assert c.roll_forward(date(2026, 12, 20)) == 2  # Dec 8 and Dec 15 arrived
    assert c.next_due == date(2026, 12, 15)
    assert c.owner == "a"  # nobody did it, so nobody's turn passed
    c.complete(date(2026, 12, 20))
    assert c.next_due == date(2026, 12, 22) and c.owner == "b"
    # Completing long after: rolls first, so the next time is in the future.
    c.complete(date(2027, 2, 3))
    assert c.next_due == date(2027, 2, 9)


def test_month_end_and_leap_day_do_not_drift():
    c = Chore(name="Filter", frequency=1, unit="months", next_due=date(2027, 1, 31),
              schedule="due")
    seen = []
    for done in (date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)):
        c.complete(done)
        seen.append(c.next_due)
    assert seen == [date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)]
    leap = Chore(name="Gutters", frequency=12, unit="months", next_due=date(2028, 2, 29),
                 schedule="due")
    assert leap.roll_forward(date(2029, 3, 1)) == 1 and leap.next_due == date(2029, 2, 28)
    assert leap.roll_forward(date(2032, 3, 1)) == 3 and leap.next_due == date(2032, 2, 29)


def test_old_saved_chores_start_a_schedule():
    # Saved before 1.1 (no schedule) and before 1.3 (no "counts from"):
    # they count from when they're done.
    old = {"id": "x", "name": "Dust", "frequency": 2, "unit": "weeks", "next_due": "2026-12-10"}
    c = Chore.from_dict(old)
    assert c.anchor == date(2026, 12, 10) and c.step == 0 and c.schedule == "done"
    c.complete(date(2026, 12, 11))
    again = Chore.from_dict(c.as_dict())
    assert again == c and again.next_due == date(2026, 12, 25)
    # Saved by 1.2, counting from the due date: switched too.
    v12 = {**old, "anchor": "2026-12-10", "step": 0}
    assert Chore.from_dict(v12).schedule == "done"


def test_next_due_counts_from_when_done():
    c = Chore(name="Mop", frequency=1, unit="weeks", next_due=date(2026, 12, 14))
    assert c.schedule == "done"
    c.complete(date(2026, 12, 16))  # done on Wednesday, two days late
    assert c.next_due == date(2026, 12, 23) and c.last_done == date(2026, 12, 16)
    # Not done for weeks: it stays overdue instead of moving on.
    assert c.roll_forward(date(2027, 2, 1)) == 0 and c.next_due == date(2026, 12, 23)
    # Done on a past day: the next time counts from that day.
    c.complete(date(2027, 1, 30))
    assert c.next_due == date(2027, 2, 6)
    m = Chore(name="Filter", frequency=1, unit="months", next_due=date(2027, 1, 31))
    m.complete(date(2027, 1, 31))
    assert m.next_due == date(2027, 2, 28)


def test_one_time_chore():
    c = Chore(name="Return library books", unit="once", owner_mode="fixed",
              people=["person.jordan"], next_due=date(2026, 12, 10))
    assert c.one_time
    # It has no later time: it stays overdue instead of moving on.
    assert c.roll_forward(date(2027, 3, 1)) == 0
    assert c.next_due == date(2026, 12, 10) and c.status(date(2026, 12, 19)) == "overdue"
    c.complete(date(2026, 12, 19), by="person.taylor")
    assert c.last_done == date(2026, 12, 19) and c.last_done_by == "person.taylor"
    assert Chore.from_dict(c.as_dict()) == c


def test_old_chores_still_load():
    # A chore saved by version 1.1 (no one-time setting) still repeats.
    stored = {"id": "abc", "name": "Mop", "frequency": 2, "unit": "weeks",
              "next_due": "2026-12-19", "anchor": "2026-12-05", "step": 1}
    c = Chore.from_dict(stored)
    assert not c.one_time and c.next_due == date(2026, 12, 19)
