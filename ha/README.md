# Home Assistant pieces for the Ioniq 6

Everything the phone app needs on the Home Assistant side lives here.

| Path | What it is |
| --- | --- |
| `automations/27_ioniq6_walkaway_lock.yaml` | Walk-away lock. Live (really locks) since 2026-12-05; turn `input_boolean.walk_away_lock_dry_run` on to go back to notify-only. |
| `automations/28_ioniq6_locate_on_park.yaml` | Asks the car where it's parked when your phone leaves it. |
| `automations/29_ioniq6_departure_prep.yaml` | Departure prep: 30 min before a timed Google Calendar event with a location, works out which car you'll take and starts 15 min of climate only if it's the Ioniq 6. A tag in the event ("Ioniq"/"i6" or "VF9"/"VinFast") decides; otherwise it checks whether your phone is by each car and whether each car's range covers the round trip (distance from the Google Travel Time integration), and asks for a tag when it can't tell. Skips events whose place is an online meeting, a link, or somewhere Google Maps can't route to. Dry run (notify only) unless the toggle helper `input_boolean.ioniq6_departure_prep_live` exists and is on. |
| `automations/30_ioniq6_ha_watchdog.yaml` | HA watchdog: notifies the phone when the Hyundai integration is unavailable or hasn't read Bluelink for 2 hours, reloads it once, and says whether that fixed it. Never sends car commands. |
| `custom_components/ioniq6_extras/` | The "Ioniq 6 Extras" add-on: parked location, valet mode, battery warming, the 360 camera and the off-peak charging window. |
| `install.sh` | Copies all of it into `/opt/homeassistant`, backing up whatever it replaces. |

## Install or update (on the Pi)

```sh
git clone -b app-v1 https://github.com/arshad1416/ioniq6-app ~/ioniq6-app   # first time only
git -C ~/ioniq6-app pull
sudo ~/ioniq6-app/ha/install.sh
```

The first time, after Home Assistant restarts: Settings > Devices & services >
Add integration > "Ioniq 6 Extras". There's nothing to fill in.

## Ioniq 6 Extras

Bluelink Canada supports these, but the Hyundai / Kia Connect integration
doesn't expose them. The add-on borrows that integration's login, so there is
still only one Bluelink sign-in.

| Entity or service | Notes |
| --- | --- |
| `device_tracker.ioniq_6_parked` | Last parked position. The state is the zone (`home`), and `address` has the street (from OpenStreetMap). |
| `ioniq6_extras.locate` | Asks the car where it is (Find My Car). Read only. |
| `switch.ioniq_6_valet_mode` | Valet mode. Switching it is a car command and needs the PIN, which the integration already holds. |
| `image.ioniq_6_360_front`, `_rear`, `_left`, `_right`, `_top` | The latest stored 360 shots. Re-read every 30 minutes and on `ioniq6_extras.refresh`. |
| `switch.ioniq_6_battery_preconditioning` | Warms the battery for fast charging (Bluelink evc/prcndtngon, off). A car command. |
| `ioniq6_extras.take_360_shots` | Asks the car for new shots. Wakes the car and counts against Bluelink's daily and monthly limits. |
| `ioniq6_extras.set_off_peak_charging` | Sets the off-peak window (`start`, `end` as 24-hour `HH:MM`) and `mode` (`off`, `prefer`, `only`), keeping the departure times. A car command, sent as the MyHyundai app sends it: `evc/srcfs` with the whole schedule, or `v2/rc/ev/reschargeset` on a Gen3 car. |
| `ioniq6_extras.charge_schedule_info` | Read only. Returns the car's generation, which of those two requests a change would use, and the stored schedule. |

Tests for the Bluelink client and the departure-prep car choice: `python -m pytest ha/tests` (needs pytest, Pillow, Jinja2 and PyYAML).
