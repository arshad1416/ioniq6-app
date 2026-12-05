"""Checks the car choice in automations/29_ioniq6_departure_prep.yaml.

Renders the automation's own templates with a small stand-in for Home Assistant's
Jinja environment (states, float defaults, distance, native types), so the logic
that picks the Ioniq 6 or the VF9 is tested without a running Home Assistant.

Run from ha/: python -m pytest tests
"""

import ast
import math
import re
from pathlib import Path

import jinja2
import pytest
import yaml

AUTOMATION = yaml.safe_load(
    (Path(__file__).parents[1] / "automations" / "29_ioniq6_departure_prep.yaml").read_text()
)[0]
ACTIONS = AUTOMATION["actions"]
HOME = (43.3445475, -79.8857416)
AWAY = (43.2557, -79.8711)  # about 10 km south


def ha_env(states):
    env = jinja2.Environment()

    def to_float(value, default=None):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def state_attr(entity, attr):
        return states.get(entity, {}).get("attrs", {}).get(attr)

    def distance(lat1, lon1, lat2, lon2):
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp, dl = p2 - p1, math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 6371 * 2 * math.asin(math.sqrt(a))

    env.filters["float"] = to_float
    env.filters["int"] = lambda v, d=0: int(to_float(v, d))
    env.filters["urlencode"] = lambda v: v
    env.filters["timestamp_custom"] = lambda v, f: "9:00 AM"
    env.tests["search"] = lambda v, pattern: re.search(pattern, v) is not None
    env.tests["number"] = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    env.globals.update(
        states=lambda e: states.get(e, {}).get("state", "unknown"),
        state_attr=state_attr,
        is_state=lambda e, s: states.get(e, {}).get("state") == s,
        as_timestamp=lambda v: 0,
        distance=distance,
        none=None,
    )
    return env


def render(env, template, variables):
    out = env.from_string(str(template)).render(**variables).strip()
    try:  # Home Assistant turns results that look like Python literals into them.
        return ast.literal_eval(out)
    except (ValueError, SyntaxError):
        return {"True": True, "False": False}.get(out, out)


def route(km):
    return {"routes": [{"distance_meters": km * 1000}]} if km is not None else {"routes": []}


def decide(*, title="Dinner", notes="", phone=HOME, ioniq=HOME, vf9=HOME,
           ioniq_range=291, vf9_range=424, ioniq_km=15, vf9_km=15):
    states = {
        "device_tracker.oneplus_13": {"attrs": dict(zip(("latitude", "longitude"), phone or ()))},
        "device_tracker.ioniq_6_parked": {"attrs": dict(zip(("latitude", "longitude"), ioniq or ()))},
        "sensor.vf9_rllv2cja5rh000847_vi_do_latitude": {"state": vf9[0] if vf9 else "unknown"},
        "sensor.vf9_rllv2cja5rh000847_kinh_do_longitude": {"state": vf9[1] if vf9 else "unknown"},
        "sensor.ioniq_6_ev_range": {"state": ioniq_range if ioniq_range is not None else "unknown"},
        "sensor.vf9_rllv2cja5rh000847_quang_duong_du_kien": {
            "state": vf9_range if vf9_range is not None else "unknown"},
        "sensor.ioniq_6_ev_battery_level": {"state": 70},
        "zone.home": {"attrs": {"latitude": HOME[0], "longitude": HOME[1]}},
    }
    env = ha_env(states)
    v = {"trigger": {"calendar_event": {
        "summary": title, "description": notes, "location": "Somewhere, Hamilton ON",
        "start": "2026-12-05T09:00:00-05:00", "all_day": False}}}
    for name, tpl in ACTIONS[0]["variables"].items():
        v[name] = render(env, tpl, v)
    v["ioniq_route"], v["vf9_route"] = route(ioniq_km), route(vf9_km)
    for name, tpl in ACTIONS[6]["variables"].items():
        v[name] = render(env, tpl, v)
    return v


def test_actions_are_where_the_test_expects():
    assert ACTIONS[3]["response_variable"] == "ioniq_route"
    assert ACTIONS[4]["response_variable"] == "vf9_route"
    assert ACTIONS[5]["condition"] == "template"
    assert "decision" in ACTIONS[6]["variables"]


@pytest.mark.parametrize("title,notes,tag", [
    ("Dinner (Ioniq)", "", "ioniq"),
    ("Dinner", "taking the i6", "ioniq"),
    ("Hockey - VF9", "", "vf9"),
    ("Hockey", "bring the vinfast", "vf9"),
    ("Ioniq or VF 9?", "", "both"),
    ("Dinner", "", "none"),
    ("Bionic lecture", "", "none"),  # 'ionic' inside a word isn't a tag
])
def test_tags(title, notes, tag):
    assert decide(title=title, notes=notes)["tag"] == tag


def test_tag_ioniq_wins_even_if_both_fit():
    v = decide(title="Dinner ioniq")
    assert v["pick"] == "ioniq" and "tagged" in v["why"]


def test_both_at_home_with_range_is_unsure():
    assert decide()["pick"] == "unsure"


def test_phone_away_with_the_ioniq():
    v = decide(phone=AWAY, ioniq=AWAY, vf9=HOME)
    assert v["pick"] == "ioniq" and "isn't where you are" in v["why"]


def test_phone_away_with_the_vf9():
    assert decide(phone=AWAY, ioniq=HOME, vf9=AWAY)["pick"] == "vf9"


def test_low_range_rules_a_car_out():
    # 150 km away: round trip needs 150*2*1.25+20 = 395 km. VF9 has 424, Ioniq 291.
    v = decide(ioniq_km=150, vf9_km=150)
    assert v["pick"] == "vf9" and "round trip" in v["why"]
    assert v["cars"]["ioniq"]["need"] == 395


def test_neither_can_go():
    assert decide(ioniq_km=400, vf9_km=400)["pick"] == "none"


def test_unknown_vf9_location_never_lets_it_guess():
    assert decide(vf9=None)["pick"] == "unsure"
    assert decide(vf9=None)["why"] == "some car data is missing"


def test_unknown_vf9_range_never_lets_it_guess():
    assert decide(vf9_range=None)["pick"] == "unsure"


def test_no_route_for_one_car_never_lets_it_guess():
    assert decide(vf9_km=None)["pick"] == "unsure"


def test_no_phone_location_never_lets_it_guess():
    assert decide(phone=None)["pick"] == "unsure"


def test_closer_car_wins_when_phone_is_near_both_but_one_is_closer_to_the_event():
    v = decide(ioniq_km=5, vf9_km=12)
    assert v["pick"] == "ioniq" and "closer" in v["why"]


def test_details_line_reads_well():
    d = decide(phone=AWAY, ioniq=AWAY)["details"]
    assert d.startswith("Ioniq 6: by you, 291 km range, round trip needs ~58 km. VF9: 10.0 km from you")


def where_ok(location, all_day=False):
    tpl = AUTOMATION["conditions"][0]["value_template"]
    trig = {"calendar_event": {"location": location, "all_day": all_day}}
    return render(ha_env({}), tpl, {"trigger": trig})


@pytest.mark.parametrize("location", [
    "", "Zoom Meeting", "https://meet.google.com/abc-defg-hij", "Microsoft Teams Meeting",
    "Online", "www.example.com", "Phone call", "TBD",
])
def test_skips_places_that_are_not_addresses(location):
    assert where_ok(location) is False


@pytest.mark.parametrize("location", [
    "123 Main St W, Hamilton, ON", "Costco Ancaster", "Jackson Square, Hamilton",
    "Calloway Dr, Waterdown",  # 'call' inside a word isn't a call
])
def test_keeps_real_places(location):
    assert where_ok(location) is True


def test_all_day_events_are_skipped():
    assert where_ok("123 Main St W, Hamilton, ON", all_day=True) is False


@pytest.mark.parametrize("ioniq_route,vf9_route,ok", [
    (route(None), route(None), False),
    (None, None, False),
    (route(12), route(None), True),
    (route(None), route(12), True),
])
def test_stops_when_google_cannot_route_to_the_place(ioniq_route, vf9_route, ok):
    v = {k: r for k, r in (("ioniq_route", ioniq_route), ("vf9_route", vf9_route)) if r is not None}
    assert render(ha_env({}), ACTIONS[5]["value_template"], v) is ok
