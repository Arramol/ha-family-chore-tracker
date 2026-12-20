from datetime import date
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
import pytest
import yaml

from homeassistant import config_entries
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.template import Template
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

DOMAIN = "family_chore_tracker"
EX = next(
    p / "examples" for p in Path(__file__).resolve().parents if (p / "examples").is_dir()
)


@pytest.fixture
async def entry(hass: HomeAssistant, hass_admin_user, freezer: FrozenDateTimeFactory):
    await hass.config.async_set_time_zone("America/Chicago")
    freezer.move_to("2026-12-19 12:00:00-06:00")
    assert await async_setup_component(
        hass, "person",
        {"person": [{"id": "jordan", "name": "Jordan", "user_id": hass_admin_user.id},
                    {"id": "taylor", "name": "Taylor"}]},
    )
    areas = ar.async_get(hass)
    for name in ("Kitchen", "Yard", "Kids' Room"):
        areas.async_create(name)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["data_schema"]({})["people"] == ["person.jordan", "person.taylor"]
    bad = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Chores", "people": [], "other_members": [" "]}
    )
    assert bad["errors"] == {"base": "members_required"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Chores", "people": ["person.jordan", "person.taylor"], "other_members": ["Sam", "sam"]},
    )
    assert result["step_id"] == "helpers"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"need_helper": ["sam"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["other_members"] == ["Sam"]
    await hass.async_block_till_done()
    # Only one list.
    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert again["type"] is FlowResultType.ABORT
    return hass.config_entries.async_entries(DOMAIN)[0]


async def _items(hass, entity="todo.chores"):
    res = await hass.services.async_call(
        "todo", "get_items", {"entity_id": entity}, blocking=True, return_response=True
    )
    return res[entity]["items"]


async def _add(hass, **data):
    await hass.services.async_call(DOMAIN, "add_chore", data, blocking=True)


async def test_chores_helpers_and_filters(hass: HomeAssistant, entry, hass_admin_user, freezer):
    completed = async_capture_events(hass, "family_chore_tracker_chore_completed")
    due_events = async_capture_events(hass, "family_chore_tracker_chore_due")
    lst = entry.runtime_data

    await _add(hass, name="Dishes", area="Kitchen", frequency=1, unit="days")
    await _add(hass, name="Feed dog", area="Kitchen", owner_mode="fixed", people=["Sam"],
               helper="Taylor", next_due="2026-12-18")
    await _add(hass, name="Mow", area="yard", owner_mode="fixed", people=["person.jordan"],
               next_due="2026-12-24")
    await _add(hass, name="Tidy room", area="Kids' Room", owner_mode="alternate",
               people=["Sam", "Taylor"], helper="Jordan", next_due="2027-01-10")
    await _add(hass, name="Recycling", owner_mode="anyone", next_due="2026-12-21")
    with pytest.raises(ServiceValidationError):
        await _add(hass, name="Bad", owner_mode="fixed", people=["Sam"])  # no helper
    with pytest.raises(ServiceValidationError):
        await _add(hass, name="Bad", people=["Grandma"])
    with pytest.raises(ServiceValidationError):
        await _add(hass, name="Bad", area="Moon")

    items = await _items(hass)
    assert [i["summary"] for i in items] == ["Feed dog", "Dishes", "Recycling", "Mow", "Tidy room"]
    assert items[0]["description"] == "Kitchen · Sam's chore, Taylor helping · every week"
    assert items[1]["description"] == "Kitchen · Jordan's turn, then Taylor · every day"
    assert hass.states.get("todo.chores").state == "2"
    assert hass.states.get("todo.chores_filtered").state == "2"
    sensor = hass.states.get("sensor.chores_due")
    assert sensor.state == "2"
    assert sensor.attributes["due_by_person"] == {"Jordan": 1, "Sam": 1, "Taylor": 1}

    # Filters.
    area_sel = hass.states.get("select.chores_area_filter")
    assert area_sel.attributes["options"] == ["All areas", "Kids' Room", "Kitchen", "Yard", "No area"]
    person_sel = hass.states.get("select.chores_person_filter")
    assert person_sel.attributes["options"] == ["Everyone", "Jordan", "Taylor", "Sam", "Anyone"]

    async def pick(kind, option):
        await hass.services.async_call(
            "select", "select_option",
            {"entity_id": f"select.chores_{kind}_filter", "option": option}, blocking=True,
        )
        return [i["summary"] for i in await _items(hass, "todo.chores_filtered")]

    assert await pick("area", "Kitchen") == ["Feed dog", "Dishes"]
    assert await pick("person", "Taylor") == ["Feed dog"]  # helping Sam
    assert await pick("area", "All areas") == ["Feed dog"]
    assert await pick("person", "Sam") == ["Feed dog", "Tidy room"]
    assert await pick("due", "week") == ["Feed dog"]
    assert await pick("person", "Everyone") == ["Feed dog", "Dishes", "Recycling", "Mow"]
    assert await pick("due", "overdue") == ["Feed dog"]
    assert await pick("area", "No area") == []
    assert await pick("due", "all") == ["Recycling"]
    assert await pick("person", "Anyone") == ["Recycling"]
    shown = [c["name"] for c in hass.states.get("sensor.chores_due").attributes["chores"] if c["shown"]]
    assert shown == ["Recycling"]

    # Adding on the filtered list uses its filters.
    await pick("area", "Yard")
    await pick("person", "Sam")
    await hass.services.async_call(
        "todo", "add_item", {"entity_id": "todo.chores_filtered", "item": "Rake leaves"}, blocking=True
    )
    rake = lst.find("rake leaves")
    assert rake.people == ["sam"] and rake.helper == "person.jordan"
    assert lst.area_name(rake.area_id) == "Yard"
    await hass.services.async_call(
        "todo", "add_item", {"entity_id": "todo.chores", "item": "Sweep"}, blocking=True
    )
    sweep = lst.find("Sweep")
    assert sweep.people == ["person.jordan", "person.taylor"] and sweep.area_id is None

    # Filters survive a reload.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    lst = entry.runtime_data
    assert hass.states.get("select.chores_person_filter").state == "Sam"

    # Tidy room: Sam's turn with Jordan helping; Sam does it (via action), Taylor's turn next.
    await hass.services.async_call(
        DOMAIN, "complete_chore", {"chore": "tidy room", "completed_by": "Sam"}, blocking=True
    )
    ev = completed[-1].data
    assert ev["completed_by_name"] == "Sam" and ev["was_helper"] == "person.jordan"
    assert ev["next_owner"] == "person.taylor" and ev["next_helper"] is None
    # Checked off in the to-do list by the admin (Jordan).
    await hass.services.async_call(
        "todo", "update_item", {"entity_id": "todo.chores", "item": "Dishes", "status": "completed"},
        blocking=True, context=Context(user_id=hass_admin_user.id),
    )
    assert completed[-1].data["completed_by"] == "person.jordan"
    assert lst.find("Dishes").owner == "person.taylor"

    # Reminder events carry the helper's person for notifications.
    freezer.move_to("2026-12-20 08:00:00-06:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    feed = next(e.data for e in due_events if e.data["chore"] == "Feed dog")
    assert feed["owner_person"] is None and feed["helper_person"] == "person.taylor"
    assert feed["days_overdue"] == 2 and feed["area_name"] == "Kitchen"

    # Removing a filtered area falls back to all areas.
    ar.async_get(hass).async_delete(ar.async_get(hass).async_get_area_by_name("Yard").id)
    await hass.async_block_till_done()
    assert hass.states.get("select.chores_area_filter").state == "All areas"


async def test_options_flow(hass: HomeAssistant, entry):
    lst = entry.runtime_data
    kitchen = ar.async_get(hass).async_get_area_by_name("Kitchen").id
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["menu_options"] == ["add_chore", "settings"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_chore"}
    )
    form = {"name": "Mop", "area": kitchen, "frequency": 2, "unit": "weeks",
            "owner_mode": "alternate", "people": ["sam", "person.jordan"],
            "next_due": "2026-12-21", "notes": ""}
    bad = await hass.config_entries.options.async_configure(result["flow_id"], form)
    assert bad["errors"] == {"base": "helper_required"}
    done = await hass.config_entries.options.async_configure(
        result["flow_id"], form | {"helper": "person.taylor"}
    )
    assert done["type"] is FlowResultType.CREATE_ENTRY
    mop = lst.find("Mop")
    assert mop.owner == "sam" and mop.helper == "person.taylor" and mop.area_id == kitchen

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "edit_chore"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"chore": mop.id})
    assert result["step_id"] == "edit_chore_details"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        form | {"name": "Mop floors", "helper": "person.taylor", "turn": "person.jordan",
                "unit": "months", "next_due": "2026-12-22"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    mop = lst.find("Mop floors")
    assert mop.owner == "person.jordan" and mop.next_due == date(2026, 12, 22)

    # Members and reminders: add Grandma, reminder 7:30.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settings"})
    assert result["data_schema"]({})["other_members"] == ["Sam"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"people": ["person.jordan", "person.taylor"], "other_members": ["Sam", "Grandma"],
         "reminder_time": "07:30:00"},
    )
    assert result["step_id"] == "helpers"
    assert result["data_schema"]({})["need_helper"] == ["sam"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"need_helper": ["sam"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["reminder_time"] == "07:30:00"
    assert "Grandma" in hass.states.get("select.chores_person_filter").attributes["options"]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "remove_chores"})
    await hass.config_entries.options.async_configure(result["flow_id"], {"chore": [mop.id]})
    assert entry.runtime_data.chores == {}


async def test_remove_entry_clears_storage(hass: HomeAssistant, entry, hass_storage):
    await _add(hass, name="Dishes")
    assert "family_chore_tracker" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "family_chore_tracker" not in hass_storage


async def test_translations(hass: HomeAssistant, entry):
    for category in ("config", "options", "selector", "entity", "exceptions", "services"):
        assert await async_get_translations(hass, "en", category, [DOMAIN]), category
    tr = await async_get_translations(hass, "en", "entity", [DOMAIN])
    assert tr["component.family_chore_tracker.entity.select.due_filter.state.week"] == "Due within a week"


async def test_example_templates(hass: HomeAssistant, entry):
    await _add(hass, name="Dishes", area="Kitchen", frequency=1, unit="days", next_due="2026-12-17")
    await _add(hass, name="Feed dog", area="Kitchen", owner_mode="fixed", people=["Sam"],
               helper="Taylor", next_due="2026-12-19")
    await _add(hass, name="Wipe counters", area="Kitchen", owner_mode="fixed",
               people=["Taylor"], next_due="2026-12-23")
    await _add(hass, name="Recycling", owner_mode="anyone", next_due="2026-12-19")
    await _add(hass, name="Mow", area="Yard", owner_mode="fixed", people=["Jordan"], next_due="2027-01-20")
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": "select.chores_due_filter", "option": "week"}, blocking=True,
    )
    view = yaml.safe_load(open(f"{EX}/dashboard.yaml"))
    md = [c["content"] for s in view["sections"] for c in s["cards"] if c["type"] == "markdown"]
    out = [Template(m, hass).async_render({"user": "Taylor"}, parse_result=False) for m in md]
    for o in out:
        print(o, "\n-----")
    assert "| Feed dog | Kitchen | Sam (Taylor helping) | today |" in out[0]
    assert "| Wipe counters | Kitchen | Taylor | Wed Dec 23 |" in out[0]
    assert "Mow" not in out[0]
    assert len(out) == 1
    customs = [c for s in view["sections"] for c in s["cards"] if c["type"].startswith("custom:family-chore-tracker")]
    assert [c["title"] for c in customs] == ["My chores today", "Kitchen this week", "Sam's chores", "All chores"]

    docs = list(yaml.safe_load_all(open(f"{EX}/automations.yaml")))
    v = docs[0]["variables"]
    data = {"chore": "Feed dog", "area_name": "Kitchen", "owner_name": "Sam", "owner_person": None,
            "helper_name": "Taylor", "helper_person": "person.taylor", "days_overdue": 0}
    tv = {"trigger": {"event": {"data": data}}}
    assert Template(v["to"], hass).async_render(tv) == "person.taylor"
    msg = Template(v["message"], hass).async_render(tv, parse_result=False)
    print(msg)
    assert msg == "Feed dog (Kitchen): Sam's turn, Taylor helping, due today."


CARD = "/family_chore_tracker/family-chore-tracker-card.js"
URL = f"{CARD}?v=1.3.1"


def _card_resources(hass):
    from homeassistant.components.lovelace.const import LOVELACE_DATA

    items = hass.data[LOVELACE_DATA].resources.async_items()
    return [i for i in items if i["url"].split("?")[0] == CARD]


async def test_card_added_as_dashboard_resource(hass: HomeAssistant, entry):
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
    from homeassistant.components.lovelace.const import LOVELACE_DATA

    from custom_components.family_chore_tracker import CARD_FILE

    assert CARD_FILE.exists()
    assert [(i["type"], i["url"]) for i in _card_resources(hass)] == [("module", URL)]
    assert URL not in hass.data[DATA_EXTRA_MODULE_URL].urls
    # The sensor carries a marker, so the cards can find it whatever its id.
    assert hass.states.get("sensor.chores_due").attributes["integration"] == DOMAIN

    # A resource added by hand for an older version, plus a copy: after a
    # reload there is one resource, for this version.
    resources = hass.data[LOVELACE_DATA].resources
    first = _card_resources(hass)[0]
    await resources.async_update_item(first["id"], {"url": f"{CARD}?v=1.2.0"})
    await resources.async_create_item({"res_type": "module", "url": f"{CARD}?v=1.2.0"})
    other = await resources.async_create_item({"res_type": "module", "url": "/local/other.js"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert [i["url"] for i in _card_resources(hass)] == [URL]
    assert resources.async_items()[0]["id"] == first["id"]

    # Removing the integration removes its resource and nothing else.
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _card_resources(hass) == []
    assert other in resources.async_items()


async def test_card_in_yaml_resource_mode(hass: HomeAssistant, entry):
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
    from homeassistant.components.lovelace.const import LOVELACE_DATA

    # Dashboards with YAML resources are left alone; the card loads as an
    # extra page script instead.
    await hass.config_entries.async_unload(entry.entry_id)
    data = hass.data[LOVELACE_DATA]
    for item in _card_resources(hass):
        await data.resources.async_delete_item(item["id"])
    data.resource_mode = "yaml"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _card_resources(hass) == []
    assert URL in hass.data[DATA_EXTRA_MODULE_URL].urls
    await hass.config_entries.async_unload(entry.entry_id)
    assert URL not in hass.data[DATA_EXTRA_MODULE_URL].urls


async def test_sensor_members_and_areas(hass: HomeAssistant, entry):
    attrs = hass.states.get("sensor.chores_due").attributes
    assert attrs["members"] == ["Jordan", "Taylor", "Sam"]
    assert attrs["need_helper"] == ["Sam"]
    assert attrs["areas"] == ["Kids' Room", "Kitchen", "Yard"]


async def test_missed_times_roll_forward(hass: HomeAssistant, entry, freezer):
    due_events = async_capture_events(hass, "family_chore_tracker_chore_due")
    lst = entry.runtime_data
    # Weekly, first due two weeks ago: only the latest time (today) is kept.
    await _add(hass, name="Vacuum", owner_mode="alternate", people=["Jordan", "Taylor"],
               next_due="2026-12-05", schedule="due")
    assert lst.find("Vacuum").next_due == date(2026, 12, 19)
    # Weekly, due 4 days ago: still within its week, so it stays overdue.
    await _add(hass, name="Bins", owner_mode="fixed", people=["Taylor"], next_due="2026-12-15",
               schedule="due")
    assert lst.find("Bins").next_due == date(2026, 12, 15)
    assert hass.states.get("todo.chores").state == "2"

    # Bins done today, 4 days late: next time counts from its due date.
    await hass.services.async_call(
        DOMAIN, "complete_chore", {"chore": "Bins", "completed_by": "Taylor"}, blocking=True
    )
    assert lst.find("Bins").next_due == date(2026, 12, 22)

    # Nobody does Vacuum. After midnight on Dec 26 it moves to that day,
    # still Jordan's turn, and the reminder counts from the new time.
    freezer.move_to("2026-12-26 00:00:06-06:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    vacuum = lst.find("Vacuum")
    assert vacuum.next_due == date(2026, 12, 26) and vacuum.owner == "person.jordan"
    items = {i["summary"]: i for i in await _items(hass)}
    assert items["Vacuum"]["due"] == "2026-12-26"
    assert items["Bins"]["due"] == "2026-12-22"  # Bins' week hasn't come round again yet
    freezer.move_to("2026-12-26 08:00:00-06:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    days = {e.data["chore"]: e.data["days_overdue"] for e in due_events}
    assert days == {"Vacuum": 0, "Bins": 4}

    # A restart after a long time away rolls too.
    freezer.move_to("2027-01-20 12:00:00-06:00")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    lst = entry.runtime_data
    assert lst.find("Vacuum").next_due == date(2027, 1, 16)
    assert lst.find("Bins").next_due == date(2027, 1, 19)


async def test_one_time_chores(hass: HomeAssistant, entry, freezer, hass_admin_user):
    done = async_capture_events(hass, "family_chore_tracker_chore_completed")
    lst = entry.runtime_data
    # From the add_chore action, with a helper because Sam needs one.
    await _add(hass, name="Return library books", unit="once", owner_mode="fixed",
               people=["Sam"], helper="Taylor", area="Kids' Room", next_due="2026-12-16")
    # With no due date it's due today.
    await _add(hass, name="Hang pictures", unit="once", owner_mode="anyone")
    books = lst.find("Return library books")
    assert books.one_time and books.next_due == date(2026, 12, 16)
    assert lst.find("Hang pictures").next_due == date(2026, 12, 19)

    summary = {c["name"]: c for c in hass.states.get("sensor.chores_due").attributes["chores"]}
    assert summary["Return library books"]["one_time"] is True
    assert summary["Return library books"]["frequency"] == "one time"
    assert summary["Return library books"]["helper_name"] == "Taylor"
    items = {i["summary"]: i for i in await _items(hass)}
    assert " · one time" in items["Hang pictures"]["description"]

    # Days later it hasn't moved: one-time chores don't roll forward.
    freezer.move_to("2026-12-22 08:00:00-06:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert lst.find("Return library books").next_due == date(2026, 12, 16)

    # Notes edited on the to-do list keep it one-time.
    await hass.services.async_call(
        "todo", "update_item",
        {"entity_id": "todo.chores", "item": "Hang pictures", "description": "Hallway"},
        blocking=True,
    )
    assert lst.find("Hang pictures").notes == "Hallway" and lst.find("Hang pictures").one_time

    # Checking it off on the to-do list removes it and says who did it.
    await hass.services.async_call(
        "todo", "update_item",
        {"entity_id": "todo.chores", "item": "Hang pictures", "status": "completed"},
        blocking=True, context=Context(user_id=hass_admin_user.id),
    )
    assert lst.find("Hang pictures") is None
    assert "Hang pictures" not in {i["summary"] for i in await _items(hass)}
    event = done[-1].data
    assert event["chore"] == "Hang pictures" and event["completed_by"] == "person.jordan"
    assert event["one_time"] is True and event["next_due"] is None
    assert event["next_owner"] is None and not event["alternates"]

    # From the action, too; removal is saved, so a restart doesn't bring it back.
    await hass.services.async_call(
        DOMAIN, "complete_chore",
        {"chore": "Return library books", "completed_by": "Sam"}, blocking=True,
    )
    assert done[-1].data["completed_by_name"] == "Sam" and done[-1].data["was_helper"] == "person.taylor"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.chores == {}


async def test_one_time_in_options_flow(hass: HomeAssistant, entry):
    lst = entry.runtime_data
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_chore"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"name": "Fix fence", "frequency": 3, "unit": "once", "owner_mode": "fixed",
         "people": ["person.taylor"], "next_due": "2026-12-27", "notes": ""},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    fence = lst.find("Fix fence")
    assert fence.one_time and fence.next_due == date(2026, 12, 27)
    # Edited into a repeating chore, it repeats from its due date.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "edit_chore"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"chore": fence.id}
    )
    assert result["data_schema"]({})["unit"] == "once"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"name": "Fix fence", "frequency": 1, "unit": "months", "owner_mode": "fixed",
         "people": ["person.taylor"], "next_due": "2026-12-27", "notes": ""},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not fence.one_time
    await hass.services.async_call(
        DOMAIN, "complete_chore", {"chore": "Fix fence"}, blocking=True
    )
    # Counting from when it's done (the default): done today, Dec 19.
    assert lst.find("Fix fence").next_due == date(2027, 1, 19)


async def test_done_date_rename_due_date_and_schedule(hass: HomeAssistant, entry):
    lst = entry.runtime_data
    await _add(hass, name="Mop", frequency=1, unit="weeks", owner_mode="alternate",
               people=["Jordan", "Taylor"], next_due="2026-12-14")
    assert lst.find("Mop").schedule == "done"
    summary = {c["name"]: c for c in hass.states.get("sensor.chores_due").attributes["chores"]}
    assert summary["Mop"]["schedule"] == "done" and summary["Mop"]["every"] == 1
    assert summary["Mop"]["unit"] == "weeks"
    assert summary["Mop"]["people_names"] == ["Jordan", "Taylor"]

    # Done on Dec 17 (two days ago): next due a week after that.
    await hass.services.async_call(
        DOMAIN, "complete_chore", {"chore": "Mop", "completed_by": "Taylor", "date": "2026-12-17"},
        blocking=True,
    )
    mop = lst.find("Mop")
    assert mop.last_done == date(2026, 12, 17) and mop.next_due == date(2026, 12, 24)
    # A date that hasn't come yet is refused.
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "complete_chore", {"chore": "Mop", "date": "2026-12-20"}, blocking=True
        )

    # Rename it and move its due date.
    await hass.services.async_call(
        DOMAIN, "update_chore",
        {"chore": mop.id, "name": "Mop the floors", "next_due": "2026-12-27", "area": "Kitchen"},
        blocking=True,
    )
    assert lst.find("Mop") is None
    mop = lst.find("Mop the floors")
    assert mop.next_due == date(2026, 12, 27) and lst.area_name(mop.area_id) == "Kitchen"
    assert mop.people == ["person.jordan", "person.taylor"]  # unchanged

    # Switch it to count from the due date: done late, it keeps its day.
    await hass.services.async_call(
        DOMAIN, "update_chore", {"chore": "Mop the floors", "schedule": "due", "area": ""},
        blocking=True,
    )
    assert mop.schedule == "due" and mop.area_id is None
    await hass.services.async_call(
        DOMAIN, "complete_chore", {"chore": "Mop the floors", "date": "2026-12-19"}, blocking=True
    )
    assert mop.next_due == date(2027, 1, 3)

    # A new chore can count from its due date from the start.
    await _add(hass, name="Bins", owner_mode="anyone", schedule="due")
    assert lst.find("Bins").schedule == "due"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "update_chore", {"chore": "Bins", "name": "Mop the floors"}, blocking=True
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "update_chore", {"chore": "Nope", "name": "X"}, blocking=True
        )


async def test_remove_chore(hass: HomeAssistant, entry):
    lst = entry.runtime_data
    await _add(hass, name="Dust", owner_mode="anyone")
    await _add(hass, name="Sweep", owner_mode="anyone")
    dust = lst.find("Dust")
    await hass.services.async_call(DOMAIN, "remove_chore", {"chore": dust.id}, blocking=True)
    assert lst.find("Dust") is None and lst.find("Sweep") is not None
    # By name works too.
    await hass.services.async_call(DOMAIN, "remove_chore", {"chore": "Sweep"}, blocking=True)
    assert lst.find("Sweep") is None
    await hass.async_block_till_done()
    names = [c["name"] for c in hass.states.get("sensor.chores_due").attributes["chores"]]
    assert "Dust" not in names and "Sweep" not in names
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "remove_chore", {"chore": "Nope"}, blocking=True)
