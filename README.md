# Family Chore Tracker for Home Assistant

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository in the Marketplace or HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Arramol&repository=ha-family-chore-tracker&category=integration)
<!-- ha-marketplace:exclude-end -->

Shared household chores in Home Assistant, repeating or one time, with dashboard cards you can check chores off in.

- **One list** of all chores, as a Home Assistant to-do list (`todo.chores`).
- Each chore has an **area** (from your Home Assistant areas) and **who does it**: always one person, taking turns, or anyone.
- **Members** are the people in Home Assistant, plus anyone else you add by name, such as a child without a Home Assistant account.
- Members can be marked as **needing a helper**. A chore given to them names a helper, who shows on their turns.
- Each chore repeats every so many **days, weeks or months**, and remembers when it was last done and by whom.
- A chore can also be **one time**: it stays on the list until it's done, then leaves the list. It keeps its due date (it doesn't move on when the date passes), and the completed event still says who did it.
- Checking a chore off records who did it (the person linked to the signed-in user), passes the turn on, and moves the due date to the chore's next time. The chore then shows as unchecked again with its new date. On a card you can also mark a chore done on an earlier day.
- Each repeating chore's **next due date counts from** one of two days, set per chore:
  - **The day it was done** (the default): a weekly chore done on Wednesday is next due the Wednesday after. A chore that isn't done stays due, and its overdue days add up.
  - **The day it was due**: the chore keeps to its own days. A weekly chore due Monday and done Wednesday is next due the following Monday. If it isn't done before its next time arrives, it moves to that time instead of piling up, and it stays the same person's turn, since nobody did it. Monthly chores on the 29th to 31st keep their day where the month has it (the 31st, then February 28, then March 31).
- For a turn-taking chore, the next turn goes to the member after whoever did it. If Jordan does a chore on Taylor's turn, it's still Taylor's turn next time.
- **Dashboard cards** with their own filters for due date, person and area, and an **Add chore** button. They show up in the dashboard's **Add card** menu.
- Actions and events for reminders and other automations.

Chores are kept in Home Assistant's own storage, so they're included in backups.

<!-- ha-marketplace:exclude-start -->
## Installation

### From the Marketplace or HACS

1. Use the button above. It opens this repository in the Marketplace of your Home Assistant (2026.11 and newer) or in HACS (older versions). Until Family Chore Tracker is in the catalog, it offers to add the repository first.
2. Install **Family Chore Tracker**.
3. Restart Home Assistant if you're asked to.

### By hand

1. Copy `custom_components/family_chore_tracker` from this repository into the `custom_components` folder of your Home Assistant configuration folder, so that you have `custom_components/family_chore_tracker/manifest.json`.
2. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

### Set up

1. **Settings > Devices & services > Add integration**, search for **Family Chore Tracker**.
2. Name the list (`Chores` is the default) and pick the people in Home Assistant who do chores. Under **Other members**, type the names of anyone else who does chores but has no Home Assistant account.
3. Next, pick the members who need a helper, if any.

Requires Home Assistant 2026.2 or newer. The integration's icon shows in Home Assistant 2026.3 and newer.

## What you get

| Entity | What it is |
|:--|:--|
| `todo.chores` | Every chore. Its state is how many are due today or overdue. |
| `todo.chores_filtered` | Only the chores that match the three filter selects below. |
| `select.chores_area_filter` | All areas, one area, or No area. |
| `select.chores_person_filter` | Everyone, one member, or Anyone. A member's filter includes chores they're helping with. |
| `select.chores_due_filter` | Any time, Overdue, Due today or overdue, Due within a week, Due within a month. |
| `sensor.chores_due` | How many chores are due, with every chore (area, whose turn, helper, due date), the members and the areas in its attributes. The dashboard cards read this. |

## Add chores

- **From a Family Chore Tracker card**: press **Add chore** on the card (see below).
- **From the integration's settings**: **Settings > Devices & services > Family Chore Tracker**, then **Configure** (the gear). The menu has **Add a chore**, **Edit a chore**, **Remove chores** and **Members and reminders**.
- **From a to-do list card** (quickest): type a chore into a to-do list card. On `todo.chores` it repeats weekly (the to-do list has no repeat setting, so make it one time under **Edit a chore** or add it from a card instead), and the members who don't need a helper take turns. On `todo.chores_filtered` it also takes the area and person from the current filters. Change the rest under **Edit a chore**.

Every way of adding a chore covers the area, how often it repeats (or one time), who does it, whose turn is first, the helper, the next due date and notes. From the to-do list you can also rename a chore, change its due date, add notes (the first line of the description is filled in for you; write notes below it) and delete it.

## Dashboard cards

The integration comes with its own dashboard cards: lists of chores you can check off, where **each card has its own filters** for due date, person and area. The integration adds the cards to your dashboards' resources by itself (and keeps that resource up to date after each update), so you don't need to add one. If your dashboard resources are written in YAML (`resource_mode: yaml`), it leaves them alone and loads the cards on every page instead.

Edit a dashboard, choose **Add card**, and search for **Chores**. Five ready-made cards show up, each with a live preview:

| In Add card | Starts as |
|:--|:--|
| Chores: my chores today | Whoever is looking: due today or overdue, plus chores anyone can do |
| Chores: due this week | Everyone's chores due in the next 7 days, with filter dropdowns |
| Chores: one area | One area's chores this week (starts with an area that has chores) |
| Chores: one person | One person's chores this week, including ones they help with |
| Chores: all chores | Every chore, with filter dropdowns |

Pick one, and its settings form opens: Title, Due, Person (a dropdown of the members, "Me", or "Chores anyone can do"), Area, and switches for the filter dropdowns, the Add chore button and what each row shows. All five use the same settings, so any of them can be changed into any other.

In YAML:

```yaml
type: custom:family-chore-tracker-card
title: My chores today
person: me          # a member's name, "me" for whoever is looking, or Anyone; leave out for everyone
due: today          # all, overdue, today, week, month, or a number of days ahead
area: Kitchen       # an area's name or id, or "No area"; leave out for all areas
include_anyone: true    # with a person, also show chores anyone can do
show_filters: true      # dropdowns that change only this card, remembered on each device
show_area: true
show_person: true
show_add: true          # the Add chore button
entity: sensor.chores_due   # optional; the card finds the Family Chore Tracker sensor by itself
```

**Size in a sections dashboard.** By default the card's height is set to **auto** in its **Layout** settings, and it grows to fit its chores. If you give it a fixed height instead, it keeps to that size: the title and filter dropdowns stay at the top, and the chores and the Add chore form scroll inside the card.

With `show_filters: true`, the card shows Due, Person and Area dropdowns. Changing them changes only that card, and each device remembers its own choice. **Reset** puts the card back to its settings.

**Add chore** opens a form in the card with every chore setting. It starts from the card's own filters: on a Kitchen card the area is Kitchen, and on a card for one person the chore is theirs. If that person needs a helper, the signed-in user is picked as the helper when they can help.

**Edit a chore** by tapping its name on a card. The same form opens with all of the chore's settings, so you can rename it, move its next due date, or change anything else. Its **Mark done** button, with a **Done on** day, records a chore done on an earlier day; its next due date then counts from that day (or from its due date, if the chore is set that way). The same changes can be made under **Configure > Edit a chore**. **Delete** removes the chore for good, after asking first.

If a chore is checked off by mistake, fix it in the card's edit form or under **Configure > Edit a chore** (change **Whose turn it is now** and **Next due**). Changing **Next due** or how often a chore repeats starts its schedule over from the new due date.

If the card doesn't show or still looks the same after an update, refresh the page or close and reopen the phone app. In the Android companion app, use **Settings > Companion app > Troubleshooting > Reset frontend cache**, and if that isn't enough, also clear the app's own cache in Android's settings (**Apps > Home Assistant > Storage > Clear cache**). The card's version shows under **Title** in its settings, so you can check which version is loaded. If you added the card as a resource by hand before version 1.2.1, you can leave it: the integration takes it over and keeps its version up to date, so it isn't loaded twice.

### Filtering with built-in cards only

- **To-do list card with shared filters.** Show `todo.chores_filtered` with the three filter selects above it. These filters are shared by everyone and every screen.
- **Markdown cards** can show chores from the `chores` attribute of `sensor.chores_due`, but you can't check chores off in them.

`examples/dashboard.yaml` is a whole dashboard view with Family Chore Tracker cards and the built-in versions.

## Automations

`examples/automations.yaml` has three automations to paste into the automation editor (**Edit in YAML**):

1. A morning reminder for each due or overdue chore, sent to whoever's turn it is. A child's chores go to their helper.
2. A "your turn next" message when a shared chore passes to someone.
3. Marking a chore done by scanning an NFC tag.

The examples use the people `person.jordan` and `person.taylor`, a child named Sam, and the phones `notify.mobile_app_jordan_phone` and `notify.mobile_app_taylor_phone`. Change them to your own.

### Events

`family_chore_tracker_chore_due` fires once a day at the reminder time (08:00 unless changed in **Members and reminders**), once for every chore that is due or overdue. `days_overdue` counts from the chore's most recent time. Data: `chore`, `chore_id`, `area`, `area_name`, `owner`, `owner_name`, `owner_person`, `helper`, `helper_name`, `helper_person`, `due`, `days_overdue`, `status`, `frequency` (such as "every 2 weeks" or "one time"), `one_time`, `last_done`, `last_done_by`.

`family_chore_tracker_chore_completed` fires whenever a chore is done. Data: `chore`, `chore_id`, `area`, `area_name`, `completed_by`, `completed_by_name`, `was_owner`, `was_helper`, `next_owner`, `next_owner_name`, `next_owner_person`, `next_helper`, `next_helper_name`, `next_helper_person`, `next_due`, `one_time`, `alternates`. For a one-time chore, `one_time` is true, the chore has left the list, and `next_due`, `next_owner` and the other `next_...` fields are empty.

`owner`, `helper` and similar fields are member keys: a person entity id (`person.jordan`) or a lowercase name (`sam`). The `..._person` fields are always a person entity id or empty, which is handy for picking whose phone to notify.

### Actions

```yaml
action: family_chore_tracker.complete_chore
data:
  chore: Feed the dog    # name, case doesn't matter
  completed_by: Sam      # optional; defaults to the user who ran it
  date: "2026-12-19"     # optional; the day it was done; defaults to today, can't be in the future
```

```yaml
action: family_chore_tracker.add_chore
data:
  name: Tidy room
  area: Kids' Room
  frequency: 1
  unit: weeks             # days, weeks or months, or once for a one-time chore
  owner_mode: fixed       # fixed, alternate or anyone
  people: [Sam]
  helper: Taylor
  next_due: "2026-12-21"
  schedule: done          # next due date counts from the day it was done (done) or was due (due)
```

```yaml
action: family_chore_tracker.update_chore
data:
  chore: Tidy room        # name or id
  name: Tidy bedroom      # any of the add_chore fields, plus turn; only those given change
  next_due: "2026-12-23"
  area: ""                # an empty area or helper clears it
```

```yaml
action: family_chore_tracker.remove_chore
data:
  chore: Tidy bedroom     # name or id; deletes the chore for good
```

For a one-time chore, set `unit: once` and leave out `frequency`. Without `next_due` it's due today.

The usual to-do actions work too: `todo.update_item` with `status: completed` completes a chore, and `todo.get_items` lists them.

## Development

- `custom_components/family_chore_tracker/`: the integration, with the dashboard cards in `frontend/` and the icon and logo in `brand/`.
- `examples/`: a dashboard view and automations to paste in.
- `dev/tests/`: tests. The Python tests use `pytest-homeassistant-custom-component` (run `pytest` from `dev/` with the repository root on the Python path). The card test runs with Node: run `npm install jsdom` in `dev/tests/`, then `node dev/tests/card.test.mjs custom_components/family_chore_tracker/frontend/family-chore-tracker-card.js` from the repository root.
- `.github/workflows/validate.yml` runs the HACS and hassfest checks on every push.
- Translations are in `translations/en.json`; custom integrations don't use `strings.json`.

## License

MIT. See [LICENSE](LICENSE).
