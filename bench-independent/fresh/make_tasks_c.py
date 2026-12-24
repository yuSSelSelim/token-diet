#!/usr/bin/env python3
"""Generate 12 large-file reading tasks: python3 make_tasks.py OUT"""
import csv
import datetime as dt
import io
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

TASKS = []


def task(fn):
    TASKS.append(fn)
    return fn


def names(files):
    return ", ".join("files/" + n for n in files)


def prompt(files, question, keys):
    return "%s\n\nFiles: %s.\n\nReply with ONLY a JSON object with the keys: %s." % (question, names(files), keys)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S")


# ---------------------------------------------------------------- 1 Python
@task
def energy_tou_billing():
    r = random.Random(101)
    tariffs = ['"""Published retail tariff schedules. Prices are in cents per kWh."""',
               "from dataclasses import dataclass", "", "",
               "@dataclass(frozen=True)", "class Tariff:", "    code: str", "    title: str",
               "    peak_start: int", "    peak_end: int", "    peak_cents: float",
               "    offpeak_cents: float", "    daily_supply_cents: float", "", "", "TARIFFS = {}", "", "",
               "def register(tariff):", "    TARIFFS[tariff.code] = tariff", ""]
    towns = ["Ashby", "Brindle", "Carrow", "Dunmore", "Elstow", "Farleigh", "Garnet", "Hollin", "Ivel",
             "Jarrow", "Kestrel", "Lindow", "Marram", "Norbury", "Orme", "Pinfold", "Quorn", "Rushden", "Selby", "Thorne"]
    for town in towns:
        for suffix, label in (("A", "residential flat"), ("C", "small commercial"), ("E", "EV overnight")):
            code = "%s-TOU-%s" % (town[:3].upper(), suffix)
            s = r.choice([14, 15, 17])
            tariffs += ["", "register(Tariff(", '    code="%s",' % code, '    title="%s %s",' % (town, label),
                        "    peak_start=%d," % s, "    peak_end=%d," % (s + r.choice([3, 4, 5])),
                        "    peak_cents=%.2f," % r.uniform(31, 49), "    offpeak_cents=%.2f," % r.uniform(12, 22),
                        "    daily_supply_cents=%.2f," % r.uniform(80, 140), "))"]
    for code, title, s, e in (("RES-TOU-A", "Residential time of use (closed to new customers)", 17, 20),
                              ("RES-TOU-B", "Residential time of use", 16, 21)):
        tariffs += ["", "register(Tariff(", '    code="%s",' % code, '    title="%s",' % title,
                    "    peak_start=%d," % s, "    peak_end=%d," % e, "    peak_cents=42.10,",
                    "    offpeak_cents=18.35,", "    daily_supply_cents=104.50,", "))"]
    engine = '''"""Turn smart meter interval data into bill lines.

Meter data follows the market convention: each timestamp marks the END of the
interval it measures, in local time.
"""
import csv
from datetime import datetime, timedelta

from tariffs import TARIFFS

WEEKEND = (5, 6)


def load_intervals(path):
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            yield datetime.fromisoformat(row["interval_end"]), float(row["kwh"]), row["quality"]


def interval_start(interval_end, minutes=60):
    return interval_end - timedelta(minutes=minutes)


def is_business_day(moment, holidays):
    return moment.weekday() not in WEEKEND and moment.date() not in holidays


def classify_interval(interval_end, tariff, holidays):
    if not is_business_day(interval_start(interval_end), holidays):
        return "offpeak"
    if tariff.peak_start <= interval_end.hour < tariff.peak_end:
        return "peak"
    return "offpeak"


def split_usage(intervals, tariff, holidays):
    totals = {"peak": 0.0, "offpeak": 0.0}
    for interval_end, kwh, quality in intervals:
        if quality == "X":
            continue
        totals[classify_interval(interval_end, tariff, holidays)] += kwh
    return totals


def supply_charge(tariff, days):
    return round(tariff.daily_supply_cents * days)


def energy_charge(totals, tariff):
    return round(totals["peak"] * tariff.peak_cents + totals["offpeak"] * tariff.offpeak_cents)


def build_bill(account, path, holidays=frozenset()):
    tariff = TARIFFS[account["tariff"]]
    intervals = list(load_intervals(path))
    totals = split_usage(intervals, tariff, holidays)
    days = len({interval_start(end).date() for end, _, _ in intervals})
    return {
        "account": account["id"],
        "tariff": tariff.code,
        "usage": totals,
        "cents": supply_charge(tariff, days) + energy_charge(totals, tariff),
    }
'''
    rows = ["interval_end,kwh,quality"]
    base = dt.datetime(2026, 3, 9)
    data = []
    for i in range(1, 24 * 5 + 1):
        t = base + dt.timedelta(hours=i)
        k = r.randint(1, 9)
        q = "E" if r.random() < 0.04 else "A"
        data.append((t, k, q))
        rows.append("%s,%d,%s" % (stamp(t), k, q))
    day = dt.date(2026, 3, 11)
    on_day = [(t, k) for t, k, q in data if (t - dt.timedelta(hours=1)).date() == day]
    billed = sum(k for t, k in on_day if 16 <= t.hour < 21)
    right = sum(k for t, k in on_day if 16 < t.hour <= 21)
    assert billed != right
    files = {"tariffs.py": "\n".join(tariffs) + "\n", "engine.py": engine,
             "meter_NMI4471.csv": "\n".join(rows) + "\n"}
    q = ("A customer on the current residential time-of-use plan (tariff RES-TOU-B) says their evening peak charges "
         "do not line up with the advertised hours. The meter export is for that account. There are no public "
         "holidays that week. Which function is responsible, how many kWh does the code as written bill at peak "
         "for usage that happened on 11 March 2026, and how many kWh should have been billed at peak that day? "
         "Give the function name without parentheses and both quantities as integers.")
    assert "def classify_interval" in engine and 'code="RES-TOU-B"' in files["tariffs.py"]
    return files, q, {"faulty_function": "classify_interval", "billed_peak_kwh": billed, "correct_peak_kwh": right}


# ---------------------------------------------------------------- 2 JavaScript
@task
def sports_standings():
    r = random.Random(202)
    teams = ["Harbour Rovers", "Harbour Athletic", "Millfield", "Northgate", "Quarry Lane", "Saltmarsh",
             "Tanners Cross", "Westbury", "Oakhurst", "Red Kite", "Foundry United", "Elm Park"]
    matches = []
    n = 0
    for h in teams:
        for a in teams:
            if h == a:
                continue
            n += 1
            strong = h in teams[:3]
            hg, ag = r.randint(0, 3) + (1 if strong else 0), r.randint(0, 3) + (1 if a in teams[:3] else 0)
            m = {"id": "M%03d" % n, "home": h, "away": a, "homeGoals": hg, "awayGoals": ag, "status": "played"}
            if n in (17, 64, 101):
                m.update(status="forfeit", forfeitedBy=h if n != 64 else a)
            if n in (33, 90):
                m["status"] = "abandoned"
            matches.append(m)
    js = """'use strict';

const rules = require('./season-rules.json');

const LEGACY_POINTS = { win: 2, draw: 1, loss: 0 };

function emptyRow(team) {
  return { team, played: 0, won: 0, drawn: 0, lost: 0, gf: 0, ga: 0, points: 0 };
}

function effectiveScore(match) {
  if (match.status === 'forfeit') {
    return match.forfeitedBy === match.home ? [0, rules.forfeitGoals] : [rules.forfeitGoals, 0];
  }
  if (match.status !== 'played') return null;
  return [match.homeGoals, match.awayGoals];
}

function apply(row, scored, conceded, points) {
  row.played += 1;
  row.gf += scored;
  row.ga += conceded;
  if (scored > conceded) { row.won += 1; row.points += points.win; }
  else if (scored === conceded) { row.drawn += 1; row.points += points.draw; }
  else { row.lost += 1; row.points += points.loss; }
}

function tally(matches, points) {
  const table = new Map();
  const rowFor = (team) => {
    if (!table.has(team)) table.set(team, emptyRow(team));
    return table.get(team);
  };
  for (const match of matches) {
    const score = effectiveScore(match);
    if (!score) continue;
    apply(rowFor(match.home), score[0], score[1], points);
    apply(rowFor(match.away), score[1], score[0], points);
  }
  return table;
}

const comparators = {
  points: (a, b) => b.points - a.points,
  goalDifference: (a, b) => (b.gf - b.ga) - (a.gf - a.ga),
  goalsFor: (a, b) => b.gf - a.gf,
  wins: (a, b) => b.won - a.won,
  name: (a, b) => a.team.localeCompare(b.team),
};

function standings(matches) {
  const points = rules.points || LEGACY_POINTS;
  const table = tally(matches, points);
  for (const penalty of rules.deductions) {
    if (penalty.suspended) continue;
    const row = table.get(penalty.team);
    if (row) row.points -= penalty.points;
  }
  const order = rules.tiebreakers.map((key) => comparators[key]).filter(Boolean);
  return [...table.values()].sort((a, b) => {
    for (const compare of order) {
      const result = compare(a, b);
      if (result !== 0) return result;
    }
    return 0;
  });
}

module.exports = { standings, tally, effectiveScore };
"""
    rules = {"season": "2026", "points": {"win": 3, "draw": 1, "loss": 0}, "forfeitGoals": 3,
             "tiebreakers": ["points", "wins", "goalDifference", "goalsFor", "name"],
             "deductions": [{"team": "Harbour Athletic", "points": 3, "reason": "ineligible player", "suspended": False},
                            {"team": "Harbour Rovers", "points": 6, "reason": "financial filing", "suspended": True},
                            {"team": "Millfield", "points": 1, "reason": "late team sheets", "suspended": False}]}
    table = {t: [0, 0, 0, 0] for t in teams}  # points, wins, gd, gf
    for m in matches:
        if m["status"] == "abandoned":
            continue
        hg, ag = m["homeGoals"], m["awayGoals"]
        if m["status"] == "forfeit":
            hg, ag = (0, 3) if m["forfeitedBy"] == m["home"] else (3, 0)
        for t, f, c in ((m["home"], hg, ag), (m["away"], ag, hg)):
            row = table[t]
            row[0] += 3 if f > c else (1 if f == c else 0)
            row[1] += f > c
            row[2] += f - c
            row[3] += f
    table["Harbour Athletic"][0] -= 3
    table["Millfield"][0] -= 1
    order = sorted(teams, key=lambda t: ([-x for x in table[t]], t))
    text = "[\n" + ",\n".join("  " + json.dumps(m) for m in matches) + "\n]\n"
    files = {"standings.js": js, "season-rules.json": json.dumps(rules, indent=2) + "\n", "results-2026.json": text}
    q = ("Before we publish the final 2026 league table, run through what our standings code would produce from "
         "this season's results and rules. Who tops the table, who is second, and how many points does the top "
         "side finish on? Use team names exactly as written and give points as an integer.")
    assert len(json.loads(text)) == 132 and all(t in text for t in order[:2])
    return files, q, {"champion": order[0], "runner_up": order[1], "champion_points": table[order[0]][0]}


# ---------------------------------------------------------------- 3 C
@task
def plant_thermal_trip():
    r = random.Random(303)
    rows, limits = [], []
    parts = ["barrel", "nozzle", "die", "platen", "manifold", "hopper", "chiller"]
    for z in range(1, 65):
        trip = r.choice([200, 200, 200, 300, 500, 200, 1000])
        if z == 7:
            trip = 500
        limits.append(trip)
        rows.append("    /* zone %2d */\n    {\n        .name = \"line%d_%s_%02d\",\n        .adc_channel = %d,\n"
                    "        .setpoint_c = %d,\n        .limit_c = %d,\n        .trip_delay_ms = %d,\n"
                    "        .kp = %.2ff,\n        .ki = %.3ff,\n        .heater_output = %d,\n    },"
                    % (z, 1 + (z - 1) // 10, r.choice(parts), z, z - 1, r.randrange(140, 230, 5),
                       r.randrange(245, 290, 5), trip, r.uniform(1, 4), r.uniform(0.01, 0.2), 100 + z))
    header = """#ifndef ZONES_H
#define ZONES_H

#include <stdbool.h>
#include <stdint.h>

#define ZONE_COUNT 64
#define SCAN_PERIOD_MS 100

struct zone_config {
    const char *name;
    uint8_t adc_channel;
    int16_t setpoint_c;
    int16_t limit_c;
    uint16_t trip_delay_ms;
    float kp;
    float ki;
    uint16_t heater_output;
};

extern const struct zone_config ZONES[ZONE_COUNT];

#endif
"""
    table = '#include "zones.h"\n\nconst struct zone_config ZONES[ZONE_COUNT] = {\n' + "\n".join(rows) + "\n};\n"
    code = """#include <stdio.h>
#include <string.h>

#include "hal.h"
#include "zones.h"

struct zone_state {
    float integral;
    int16_t last_temp_c;
    uint8_t over_ms;
    uint16_t open_sensor_count;
    bool tripped;
};

static struct zone_state state[ZONE_COUNT];
static uint32_t scan_counter;

static int16_t adc_to_celsius(uint16_t raw)
{
    return (int16_t)(((uint32_t)raw * 400u) / 4095u);
}

static void trip_zone(int index, const char *reason)
{
    const struct zone_config *cfg = &ZONES[index];

    state[index].tripped = true;
    hal_output_write(cfg->heater_output, 0);
    hal_contactor_open(index);
    hal_log("TRIP %s temp=%d reason=%s", cfg->name, state[index].last_temp_c, reason);
}

static void check_sensor(int index, uint16_t raw)
{
    struct zone_state *s = &state[index];

    if (raw > 4080u) {
        if (++s->open_sensor_count >= 3u) {
            trip_zone(index, "open_sensor");
        }
    } else {
        s->open_sensor_count = 0;
    }
}

static void check_overtemperature(int index)
{
    const struct zone_config *cfg = &ZONES[index];
    struct zone_state *s = &state[index];

    if (s->last_temp_c > cfg->limit_c) {
        s->over_ms += SCAN_PERIOD_MS;
        if (s->over_ms >= cfg->trip_delay_ms) {
            trip_zone(index, "overtemperature");
        }
    } else {
        s->over_ms = 0;
    }
}

static void regulate(int index)
{
    const struct zone_config *cfg = &ZONES[index];
    struct zone_state *s = &state[index];
    float error = (float)(cfg->setpoint_c - s->last_temp_c);
    float duty;

    s->integral += error * cfg->ki;
    if (s->integral > 100.0f) {
        s->integral = 100.0f;
    } else if (s->integral < 0.0f) {
        s->integral = 0.0f;
    }
    duty = cfg->kp * error + s->integral;
    if (duty > 100.0f) {
        duty = 100.0f;
    } else if (duty < 0.0f) {
        duty = 0.0f;
    }
    hal_output_write(cfg->heater_output, (uint8_t)duty);
}

void control_init(void)
{
    memset(state, 0, sizeof state);
    scan_counter = 0;
}

void control_scan(void)
{
    int i;

    for (i = 0; i < ZONE_COUNT; i++) {
        uint16_t raw;

        if (state[i].tripped) {
            continue;
        }
        raw = hal_adc_read(ZONES[i].adc_channel);
        state[i].last_temp_c = adc_to_celsius(raw);
        check_sensor(i, raw);
        if (!state[i].tripped) {
            check_overtemperature(i);
        }
        if (!state[i].tripped) {
            regulate(i);
        }
    }
    scan_counter++;
    if (scan_counter % 600u == 0u) {
        hal_log("heartbeat scans=%lu", (unsigned long)scan_counter);
    }
}
"""
    reach = max((k * 100) % 256 for k in range(1, 257))
    never = sum(1 for t in limits if t > reach)
    files = {"control.c": code, "zones.c": table, "zones.h": header}
    q = ("During commissioning, zone 7 sat well above its temperature limit for minutes and the heater was never "
         "cut. Find the cause. Assume the sensor reads correctly and control_scan runs every scan period. Report "
         "the name of the struct member at fault, its declared C type, and how many of the configured zones can "
         "never trip on overtemperature for this reason (integer).")
    assert [int(x) for x in re.findall(r"trip_delay_ms = (\d+)", table)] == limits and "uint8_t over_ms;" in code
    return files, q, {"member": "over_ms", "type": "uint8_t", "zones_that_cannot_trip": never}


# ---------------------------------------------------------------- 4 Java
@task
def lease_rent_java():
    r = random.Random(404)
    lines = []
    streets = ["Alder Way", "Bishop Street", "Cable Wharf", "Dyer Row", "Exchange Court", "Fuller Mews"]
    leases = {}
    for i in range(2150, 2290):
        lid = "L-%d" % i
        cls = r.choice(["RETAIL", "OFFICE", "INDUSTRIAL", "RESIDENTIAL"])
        start = dt.date(r.randint(2019, 2025), r.randint(1, 12), 1)
        rent, idx, bays = r.randrange(90000, 900000, 500), r.choice([250, 300, 350, 450, 500]), r.randint(0, 6)
        if i == 2217:
            cls, start, rent, idx, bays = "OFFICE", dt.date(2022, 6, 1), 487500, 450, 3
        if i == 2271:
            cls, start, rent, idx, bays = "RETAIL", dt.date(2023, 6, 1), 478500, 450, 2
        leases[lid] = (cls, start, rent, idx, bays)
        lines.append('        add("%s", "%d %s", PropertyClass.%s, LocalDate.of(%d, %d, %d), %dL, %d, %d);'
                     % (lid, r.randint(1, 90), r.choice(streets), cls, start.year, start.month, start.day, rent, idx, bays))
    repo = """package estate.billing;

import java.time.LocalDate;
import java.util.HashMap;
import java.util.Map;

/** Seed data for the staging environment, exported from the property system. */
public final class LeaseRepository {
    private final Map<String, Lease> leases = new HashMap<>();

    public LeaseRepository() {
""" + "\n".join(lines) + """
    }

    private void add(String id, String address, PropertyClass type, LocalDate start,
                     long baseRentCents, int indexationBps, int parkingBays) {
        leases.put(id, new Lease(id, address, type, start, baseRentCents, indexationBps, parkingBays));
    }

    public Lease find(String id) {
        Lease lease = leases.get(id);
        if (lease == null) {
            throw new IllegalArgumentException("unknown lease " + id);
        }
        return lease;
    }
}
"""
    calc = """package estate.billing;

import java.time.LocalDate;
import java.time.YearMonth;
import java.time.temporal.ChronoUnit;

public final class RentCalculator {
    private static final long PARKING_BAY_CENTS = 14_500L;
    private static final long LEGACY_PARKING_BAY_CENTS = 12_000L;
    private static final LocalDate PARKING_REPRICE_DATE = LocalDate.of(2023, 1, 1);

    private final LeaseRepository repository;

    public RentCalculator(LeaseRepository repository) {
        this.repository = repository;
    }

    public long monthlyChargeCents(String leaseId, YearMonth month) {
        Lease lease = repository.find(leaseId);
        if (month.atEndOfMonth().isBefore(lease.start())) {
            return 0L;
        }
        return indexedRent(lease, month.atDay(1)) + parking(lease);
    }

    long indexedRent(Lease lease, LocalDate on) {
        long years = Math.max(0, ChronoUnit.YEARS.between(lease.start(), on));
        int bps = Math.min(lease.indexationBps(), lease.type().capBps());
        long rent = lease.baseRentCents();
        for (long year = 0; year < years; year++) {
            rent += (rent * bps + 5_000) / 10_000;
        }
        return rent;
    }

    long parking(Lease lease) {
        long rate = lease.start().isBefore(PARKING_REPRICE_DATE)
                ? LEGACY_PARKING_BAY_CENTS
                : PARKING_BAY_CENTS;
        return rate * Math.max(0, lease.parkingBays() - lease.type().freeBays());
    }
}
"""
    enum = """package estate.billing;

public enum PropertyClass {
    RETAIL(500, 0),
    OFFICE(350, 1),
    INDUSTRIAL(400, 2),
    RESIDENTIAL(300, 1);

    private final int capBps;
    private final int freeBays;

    PropertyClass(int capBps, int freeBays) {
        this.capBps = capBps;
        this.freeBays = freeBays;
    }

    public int capBps() {
        return capBps;
    }

    public int freeBays() {
        return freeBays;
    }
}
"""
    cls, start, rent, idx, bays = leases["L-2217"]
    years = 4  # 2022-06-01 to 2027-03-01
    for _ in range(years):
        rent += (rent * 350 + 5000) // 10000
    total = rent + 12000 * (bays - 1)
    files = {"RentCalculator.java": calc, "LeaseRepository.java": repo, "PropertyClass.java": enum}
    q = ("A tenant on lease L-2217 is asking what they will be invoiced for March 2027. Trace the code and tell me "
         "the total monthly charge in cents (integer), how many annual increases have been applied by then "
         "(integer), and the yearly increase rate actually used, in basis points (integer).")
    assert 'add("L-2217"' in repo and "PropertyClass.OFFICE, LocalDate.of(2022, 6, 1), 487500L, 450, 3" in repo
    return files, q, {"charge_cents": total, "increases_applied": years, "rate_bps": 350}


# ---------------------------------------------------------------- 5 irrigation log
@task
def farm_irrigation_log():
    r = random.Random(505)
    zones = ["A1", "A2", "B1", "B3", "B8", "C2", "C4", "D1"]
    out = []
    t = dt.datetime(2026, 7, 1, 4, 0, 0)
    for c in range(1, 231):
        t += dt.timedelta(minutes=r.randint(20, 80), seconds=r.randint(0, 59))
        z = r.choice(zones)
        mode = "flush" if r.random() < 0.07 else "schedule"
        target = r.randrange(800, 4000, 50)
        out.append("%s irrigd[412]: cycle=%04d valve=%s OPEN mode=%s target_l=%d" % (stamp(t), c, z, mode, target))
        if r.random() < 0.15:
            out.append("%s sensord[398]: WARN probe=soil-%s reading stale age_s=%d, using last value"
                       % (stamp(t), r.choice(zones), r.randint(60, 600)))
        t += dt.timedelta(minutes=r.randint(2, 15))
        abort = r.random() < (0.35 if z == "C4" else 0.07)
        if abort:
            vol = r.randint(50, target // 2)
            reason = r.choice(["LOW_PRESSURE", "LOW_PRESSURE", "LOW_PRESSURE", "RAIN_HOLD"])
            out.append("%s irrigd[412]: cycle=%04d valve=%s ABORT reason=%s delivered_l=%d" % (stamp(t), c, z, reason, vol))
        else:
            vol = target + r.randint(-20, 20)
            out.append("%s irrigd[412]: cycle=%04d valve=%s CLOSE delivered_l=%d" % (stamp(t), c, z, vol))
    text = "\n".join(out) + "\n"
    modes = dict(re.findall(r"cycle=(\d+) valve=\w+ OPEN mode=(\w+)", text))
    water, aborts = 0, Counter()
    for c, z, kind, reason, vol in re.findall(
            r"cycle=(\d+) valve=(\w+) (ABORT|CLOSE)(?: reason=(\w+))? delivered_l=(\d+)", text):
        if z == "B3" and modes[c] == "schedule":
            water += int(vol)
        if reason == "LOW_PRESSURE":
            aborts[z] += 1
    top = aborts.most_common(2)
    assert top[0][1] > top[1][1]
    q = ("From the July irrigation controller log: how much water did valve B3 put on the field through scheduled "
         "irrigation (count what got through before any cut-off, leave out line flushing), how many cycles across "
         "all valves were cut short because of poor water pressure, and which valve suffered that most? Litres "
         "and counts as integers, valve as its code.")
    return ({"irrigation-2026-07.log": text}, q,
            {"b3_scheduled_litres": water, "pressure_aborts": sum(aborts.values()), "worst_valve": top[0][0]})


# ---------------------------------------------------------------- 6 media pipeline
@task
def media_transcode_trace():
    r = random.Random(606)
    words = ["Tide", "Lantern", "Orchard", "Signal", "Harvest", "Glass", "Winter", "Copper", "Night", "River"]
    ingest, work = [], []
    t = dt.datetime(2026, 11, 3, 6, 0, 0)
    bad_job = "tx-58213"
    for i in range(110):
        t += dt.timedelta(seconds=r.randint(30, 200))
        job = "tx-%d" % (58150 + i)
        asset = "AST-%05d" % r.randint(10000, 99999)
        title = "%s %s ep%02d" % (r.choice(words), r.choice(words), r.randint(1, 9))
        if job == bad_job:
            title = "The Salt Road ep04"
        ingest.append('%sZ INFO ingest asset=%s title="%s" job=%s source_mb=%d subtitles=%s'
                      % (stamp(t), asset, title, job, r.randint(300, 9000),
                         "cy" if job == bad_job else r.choice(["en", "none", "fr"])))
        hosts = ["enc-02", "enc-04", "enc-05", "enc-09"]
        u = t
        for stage in ("probe", "audio-normalise", "video-encode", "subtitle-burn", "package", "publish"):
            u += dt.timedelta(seconds=r.randint(3, 90))
            host = r.choice(hosts)
            if job == bad_job and stage == "subtitle-burn":
                for attempt, h in enumerate(("enc-07", "enc-07", "enc-07"), 1):
                    work.append((u, "INFO worker=%s job=%s stage=%s attempt=%d start" % (h, job, stage, attempt)))
                    work.append((u, 'WARN worker=%s job=%s ffmpeg: fontselect: failed to find "Noto Sans Cymru", '
                                    'no usable fallback' % (h, job)))
                    u += dt.timedelta(seconds=40)
                    work.append((u, "ERROR worker=%s job=%s stage=%s attempt=%d exit=1" % (h, job, stage, attempt)))
                work.append((u, "ERROR scheduler job=%s state=parked retries_exhausted" % job))
                break
            work.append((u, "INFO worker=%s job=%s stage=%s attempt=1 start" % (host, job, stage)))
            if r.random() < 0.08:
                work.append((u, 'WARN worker=%s job=%s ffmpeg: fontselect: "Arial" not found, using "DejaVu Sans"'
                             % (host, job)))
            if r.random() < 0.04:
                work.append((u, "ERROR worker=%s job=%s stage=%s attempt=0 lease renewal timed out, retrying"
                             % (host, job, stage)))
            u += dt.timedelta(seconds=r.randint(5, 60))
            work.append((u, "INFO worker=%s job=%s stage=%s done" % (host, job, stage)))
    work.sort(key=lambda x: x[0])
    files = {"ingest.log": "\n".join(ingest[:]) + "\n",
             "workers.log": "\n".join("%sZ %s" % (stamp(a), b) for a, b in work) + "\n"}
    if len(files["workers.log"]) + len(files["ingest.log"]) > 58000:
        keep = {"tx-%d" % (58150 + i) for i in range(45, 85)}
        for k in files:
            files[k] = "".join(l + "\n" for l in files[k].splitlines() if re.search(r"tx-\d+", l).group() in keep)
    assert 'title="The Salt Road ep04" job=%s' % bad_job in files["ingest.log"]
    assert "job=%s stage=subtitle-burn attempt=3 exit=1" % bad_job in files["workers.log"]
    q = ("Episode 4 of The Salt Road never showed up on the platform. Using the ingest and worker logs, tell me "
         "the transcode job id, the pipeline stage it died in (as named in the logs), the worker host where it "
         "failed, and the exact name of the typeface that was missing.")
    return files, q, {"job_id": bad_job, "stage": "subtitle-burn", "host": "enc-07", "missing_font": "Noto Sans Cymru"}


# ---------------------------------------------------------------- 7 payroll log
@task
def hr_payroll_run_log():
    r = random.Random(707)
    ids = ["E%05d" % x for x in r.sample(range(10000, 99999), 190)]
    bad = ids[137]
    out = []
    t = dt.datetime(2026, 11, 27, 22, 0, 0)

    def log(level, comp, msg):
        nonlocal t
        t += dt.timedelta(milliseconds=r.randint(40, 900))
        out.append("%s.%03d %-5s [%s] %s" % (stamp(t).replace("T", " "), t.microsecond // 1000, level, comp, msg))

    log("INFO", "PayrollJob", "run=PR-2026-11-A mode=DRY_RUN employees=190")
    for e in ids[:60]:
        log("DEBUG", "Calculator", "simulated emp=%s gross=%d.%02d" % (e, r.randint(2100, 9800), r.randint(0, 99)))
    log("INFO", "PayrollJob", "run=PR-2026-11-A finished status=OK")
    log("INFO", "PayrollJob", "run=PR-2026-11-B mode=COMMIT employees=190")
    count = 0
    for e in ids:
        if e == bad:
            break
        if r.random() < 0.06:
            log("WARN", "Calculator", "emp=%s cost centre missing, defaulted to CC-000" % e)
        if r.random() < 0.05:
            log("INFO", "Calculator", "emp=%s skipped reason=unpaid_leave" % e)
            continue
        log("INFO", "Ledger", "committed emp=%s net=%d.%02d" % (e, r.randint(1700, 7600), r.randint(0, 99)))
        count += 1
    log("ERROR", "PayrollJob", "run=PR-2026-11-B aborted while processing emp=%s" % bad)
    out += ["com.northwind.payroll.RunAbortedException: batch PR-2026-11-B aborted",
            "\tat com.northwind.payroll.PayrollJob.execute(PayrollJob.java:214)",
            "\tat com.northwind.payroll.Scheduler.fire(Scheduler.java:88)",
            "Caused by: java.lang.ArithmeticException: / by zero",
            "\tat com.northwind.payroll.ProRata.dailyRate(ProRata.java:41)",
            "\tat com.northwind.payroll.Calculator.gross(Calculator.java:127)",
            "\t... 2 more"]
    log("INFO", "Ledger", "partial batch retained, committed entries are not rolled back")
    log("INFO", "Notifier", "paged on-call=payroll-ops")
    log("INFO", "PayrollJob", "run=PR-2026-11-C mode=DRY_RUN employees=1 filter=%s" % bad)
    log("WARN", "Calculator", "emp=%s contract working_days=0 effective=2026-11-01" % bad)
    log("ERROR", "PayrollJob", "run=PR-2026-11-C finished status=FAILED")
    text = "\n".join(out) + "\n"
    seg = text.split("run=PR-2026-11-B mode=COMMIT")[1].split("aborted while")[0]
    assert len(re.findall(r"committed emp=", seg)) == count
    q = ("The November payroll run fell over. Looking at the application log: which employee's record broke it, "
         "what was the root exception (simple class name without the package), and how many employees had already "
         "had a real payment committed in that run before it stopped (integer)?")
    return ({"payroll-2026-11-27.log": text}, q,
            {"employee_id": bad, "root_exception": "ArithmeticException", "committed_count": count})


# ---------------------------------------------------------------- 8 grain CSV
@task
def farm_grain_tickets():
    r = random.Random(808)
    growers = []
    for i in range(1, 41):
        growers.append(("G%03d" % i, "%s %s" % (r.choice(["North", "South", "Low", "High", "Old", "Long"]),
                        r.choice(["Field", "Acre", "Down", "Brook", "Ridge", "Holt"])) + " Farm %d" % i,
                        r.choice(["member", "member", "non-member"])))
    member = {g: m for g, _, m in growers}
    rows = []
    for i in range(1, 421):
        g = r.choice(growers)[0]
        gross, tare = r.randrange(24000, 44000, 20), r.randrange(12000, 17000, 20)
        status = r.choices(["accepted", "void", "rejected"], [90, 5, 5])[0]
        rows.append(["T%05d" % (7000 + i), "", (dt.date(2026, 8, 1) + dt.timedelta(days=i // 12)).isoformat(), g,
                     r.choice(["wheat", "wheat", "barley", "oats"]), gross, tare, "%.1f" % r.uniform(11, 17), status])
    for k, i in enumerate(r.sample(range(0, 400), 14)):
        old = rows[i]
        new = list(old)
        new[0], new[1], new[5], new[8] = "T%05d" % (7421 + k), old[0], old[5] - r.randrange(200, 1500, 20), "accepted"
        rows.append(new)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow("ticket,replaces_ticket,date,grower_id,crop,gross_kg,tare_kg,moisture_pct,status".split(","))
    w.writerows(rows)
    gbuf = "grower_id,farm_name,coop_status\n" + "".join("%s,%s,%s\n" % g for g in growers)
    data = list(csv.DictReader(io.StringIO(buf.getvalue())))
    replaced = {d["replaces_ticket"] for d in data}
    good = [d for d in data if d["status"] == "accepted" and d["ticket"] not in replaced
            and d["crop"] == "wheat" and member[d["grower_id"]] == "member"]
    net = lambda d: int(d["gross_kg"]) - int(d["tare_kg"])
    best = sorted(good, key=net, reverse=True)
    assert net(best[0]) > net(best[1])
    q = ("For the harvest dividend I need the wheat that co-op members actually delivered. Only accepted loads "
         "count, and where a weighbridge ticket was reissued, the new one replaces the old. Give the number of "
         "qualifying loads, their total net weight in kg (truck full minus truck empty, no moisture adjustment), "
         "and the ticket number of the single largest qualifying load. Integers for the count and kg.")
    return ({"weighbridge_2026.csv": buf.getvalue(), "growers.csv": gbuf}, q,
            {"loads": len(good), "total_net_kg": sum(map(net, good)), "largest_ticket": best[0]["ticket"]})


# ---------------------------------------------------------------- 9 quality JSON
@task
def factory_quality_json():
    r = random.Random(909)
    batches = []
    for i in range(1, 121):
        units = r.randrange(200, 1200, 10)
        insp = []
        for rev in range(1, r.choice([1, 1, 1, 2, 3]) + 1):
            d = r.randint(0, int(units * 0.07))
            insp.append({"revision": rev, "inspector": r.choice(["KM", "AO", "RS", "JT"]),
                         "defective": d, "scrapped": r.randint(0, d)})
        batches.append({"batch": "B-%04d" % (3300 + i), "line": r.choice(["press-1", "press-2", "press-3", "press-4"]),
                        "product": r.choice(["bracket-40", "bracket-40L", "flange-12", "housing-7"]),
                        "units": units, "inspections": insp})
    text = '{"month": "2026-10", "batches": [\n' + ",\n".join(json.dumps(b) for b in batches) + "\n]}\n"
    data = json.loads(text)["batches"]
    tot, de = defaultdict(int), defaultdict(int)
    scrap, worst = 0, []
    for b in data:
        last = max(b["inspections"], key=lambda x: x["revision"])
        tot[b["line"]] += b["units"]
        de[b["line"]] += last["defective"]
        scrap += last["scrapped"]
        worst.append((last["defective"] / b["units"], b["batch"]))
    worst.sort(reverse=True)
    rate = sorted(tot, key=lambda k: de[k] / tot[k], reverse=True)
    assert worst[0][0] > worst[1][0] and de[rate[0]] / tot[rate[0]] > de[rate[1]] / tot[rate[1]]
    q = ("Summarise October's quality data for the plant review. When a batch was re-inspected, only the latest "
         "revision stands. Which line has the highest overall defect rate (all defective units divided by all "
         "units made on that line), how many units were scrapped in total (integer), and which batch had the "
         "highest share of defective units? Use line and batch ids as written.")
    return ({"inspections-2026-10.json": text}, q,
            {"worst_line": rate[0], "total_scrapped": scrap, "worst_batch": worst[0][1]})


# ---------------------------------------------------------------- 10 legal
@task
def legal_services_agreement():
    r = random.Random(1010)
    clauses = [
        ("Definitions", "In this Agreement, Affiliate means an entity controlling, controlled by or under common control with a party. Business Day means a day other than a Saturday, Sunday or bank holiday in England. Deliverables means the work product described in a Statement of Work."),
        ("Structure", "This Agreement sets the terms on which the Supplier provides services under Statements of Work. If documents conflict, a later amendment prevails over an earlier one, any amendment prevails over this Agreement, and this Agreement prevails over a Statement of Work."),
        ("Services", "The Supplier shall perform the services with reasonable skill and care, in accordance with good industry practice and applicable law, and shall allocate personnel who are suitably qualified."),
        ("Client obligations", "The Client shall give timely access to information, premises and decision makers reasonably required. The Supplier is not liable for delay to the extent caused by a failure to do so."),
        ("Change control", "Either party may propose a change to a Statement of Work. No change binds either party until recorded in writing and signed by authorised representatives."),
        ("Fees and invoicing", "Fees are as stated in each Statement of Work and exclude value added tax. The Supplier shall invoice monthly in arrears unless a Statement of Work provides otherwise."),
        ("Payment", "The Client shall pay each undisputed invoice within 45 days of its date. Interest on late payment accrues at 4 per cent above the Bank of England base rate."),
        ("Intellectual property", "Rights in Deliverables pass to the Client upon payment in full. The Supplier retains its pre-existing materials and grants a perpetual, royalty free licence to use them as embedded in Deliverables."),
        ("Confidentiality", "Each party shall keep the other's confidential information secret for five years after termination and shall use it only for the purposes of this Agreement."),
        ("Data protection", "Where the Supplier processes personal data for the Client it acts as processor and shall follow documented instructions, apply appropriate security measures and notify breaches within 48 hours."),
        ("Liability", "The total aggregate liability of each party under this Agreement shall not exceed GBP 250,000. Nothing limits liability for death or personal injury caused by negligence, or for fraud."),
        ("Insurance", "The Supplier shall maintain professional indemnity insurance of not less than GBP 2,000,000 per claim for six years after completion."),
        ("Term", "This Agreement begins on 1 February 2024 and continues until terminated in accordance with its terms."),
        ("Termination for convenience", "The Client may terminate this Agreement or any Statement of Work on 90 days' written notice."),
        ("Termination for breach", "Either party may terminate with immediate effect if the other commits a material breach and fails to remedy it within 30 days of written notice."),
        ("Consequences of termination", "On termination the Client shall pay for services properly performed up to the effective date. Accrued rights are unaffected."),
        ("Non-solicitation", "Neither party shall knowingly solicit for employment any person engaged in the services for 6 months after their involvement ends."),
        ("Disputes", "A dispute shall first be escalated to the parties' directors, who shall meet within 10 Business Days. Failing resolution the courts of England and Wales have exclusive jurisdiction."),
        ("Notices", "Notices must be in writing and delivered by hand, recorded post or email to the address last notified. Email notice is effective on the next Business Day."),
        ("General", "No waiver is effective unless written. If any provision is unenforceable the remainder continues. No person other than the parties has rights under this Agreement."),
    ]
    msa = "MASTER SERVICES AGREEMENT\n\nBetween Calder & Vane Advisory LLP (Supplier) and Ostrander Holdings Limited (Client)\n"
    for i, (h, b) in enumerate(clauses, 1):
        msa += "\n%d. %s\n\n%d.1 %s\n" % (i, h.upper(), i, b)
    kinds = ["employment advice", "lease review", "regulatory filing", "contract drafting", "due diligence",
             "trade mark prosecution", "litigation support", "policy audit"]
    units = ["Property", "Finance", "People", "Operations", "Marketing", "Technology"]
    fees, sows = {}, "SCHEDULE OF STATEMENTS OF WORK\nStatus as maintained by the contracts office, 30 November 2026.\n"
    for i in range(1, 49):
        status = r.choices(["active", "completed", "cancelled before start"], [5, 4, 2])[0]
        fee = r.randrange(4000, 26000, 400)
        fees[i] = (status, fee)
        k = r.choice(kinds)
        sows += ("\nSOW-%02d: %s for the %s division\nSigned: %d %s 2025\nStatus: %s\nFixed fee: GBP %s\n"
                 "Scope: The Supplier will provide %s, attend up to %d review meetings and deliver a written report "
                 "with recommended actions. Expenses above GBP %d require prior approval.\n"
                 % (i, k.capitalize(), r.choice(units), r.randint(1, 28), r.choice(["March", "May", "July", "October"]),
                    status, format(fee, ","), k, r.randint(2, 8), r.randrange(100, 900, 50)))
    am = """AMENDMENT No. 1 (effective 1 March 2025)

1. Clause 7.1 is amended by replacing "45 days" with "30 days".
2. Clause 14.1 is replaced with: "The Client may terminate this Agreement or any Statement of Work on 60 days' written notice."
3. Clause 11.1 is amended by replacing "GBP 250,000" with "GBP 400,000".
4. All other terms remain in force.

AMENDMENT No. 2 (effective 1 January 2026)

1. The first sentence of clause 11.1 is replaced with: "The total aggregate liability of each party under this Agreement shall not exceed the greater of GBP 400,000 and 125 per cent of the total fixed fees of all Statements of Work which have not been cancelled."
2. Clause 15.1 is amended by replacing "30 days" with "20 Business Days".
3. All other terms remain in force.

DRAFT AMENDMENT No. 3 (circulated for comment, unsigned)

1. The notice period in clause 14.1 to become 30 days.
2. The percentage in clause 11.1 to become 150 per cent.
"""
    total = sum(f for s, f in fees.values() if s != "cancelled before start")
    cap = max(400000, total * 125 // 100)
    assert cap > 400000 and total * 125 % 100 == 0 and "60 days" in am
    q = ("Our client Ostrander wants to know where things stand today under the Calder & Vane agreement. What is "
         "the current liability ceiling in pounds (integer, no symbols or commas), how many days' notice does "
         "Ostrander need to walk away without cause (integer), and within how many days of invoice date must "
         "undisputed bills be paid (integer)?")
    return ({"master_agreement.txt": msa, "amendments.txt": am, "sow_schedule.txt": sows}, q,
            {"liability_cap_gbp": cap, "termination_notice_days": 60, "payment_days": 30})


# ---------------------------------------------------------------- 11 HR policy
@task
def hr_leave_policy():
    r = random.Random(1111)
    text = """GROUP LEAVE AND ABSENCE POLICY (version 7)

1. Scope
This policy applies to all permanent and fixed-term employees. Country schedules in section 5 set local entitlements. Where a country schedule differs from the general rules, the schedule prevails. Bulletins issued after this version prevail over both.

2. General rules
2.1 The leave year is the calendar year.
2.2 Annual leave is the country base entitlement plus any grade supplement and service supplement, excluding public holidays.
2.3 Grade supplement: grades 1 to 4 receive none; grades 5 to 7 receive 2 days; grade 8 and above receive 4 days.
2.4 Service supplement: one day for each full three years of continuous service completed before 1 January of the leave year, to a maximum of 3 days.
2.5 Unused leave may be carried into the next year up to 5 days and must be used by 31 March.
2.6 Requests for more than 5 consecutive working days need 15 working days' notice.
2.7 Employees who join during a year receive a pro-rata entitlement rounded up to the next half day.

3. Sickness absence
Employees must tell their manager before their normal start time on the first day. A fit note is required from the eighth calendar day. Sickness during annual leave may be reclassified if evidenced.

4. Other leave
Jury service is paid in full. Bereavement leave is up to 5 days for close family. Volunteering leave is 2 days a year. Unpaid leave of up to 3 months may be granted at director discretion.

5. Country schedules
"""
    countries = ["Austria", "Belgium", "Canada", "Denmark", "Estonia", "Finland", "Germany", "Hungary", "Ireland",
                 "Italy", "Japan", "Latvia", "Netherlands", "Norway", "Poland", "Portugal", "Romania", "Spain",
                 "Sweden", "Switzerland"]
    for i, c in enumerate(countries, 1):
        base, carry, note = r.randint(20, 26), r.choice([3, 5, 8, 10]), r.choice([10, 15, 20])
        if c == "Portugal":
            base, carry, note = 23, 8, 20
        text += ("\n5.%d %s\nBase annual leave entitlement is %d days. Carry-over limit is %d days, to be taken by %s. "
                 "Notice for absences longer than 5 consecutive working days is %d working days. Payroll cut-off for "
                 "leave adjustments is the %dth of each month. Local public holidays follow the national calendar and "
                 "are published by the %s people team each November. Requests are approved by the line manager; "
                 "disagreements go to the country HR lead within %d working days. Parental leave follows statute, "
                 "with company top-up to full pay for the first %d weeks.\n"
                 % (i, c, base, carry, r.choice(["31 March", "30 April"]), note, r.randint(10, 19), c,
                    r.randint(5, 10), r.randint(6, 18)))
    text += "\n6. Records\nLeave is recorded in the HR system. Paper forms are not accepted.\n"
    filler = [("Office closure", "will close between 24 and 31 December; staff use three days of annual leave unless rostered."),
              ("System change", "moves to the new HR portal; balances transfer automatically and history remains readable."),
              ("Wellbeing", "offers one additional wellbeing day, to be booked at least a week ahead."),
              ("Travel", "reminds staff that travel time on a rest day is compensated with time off in lieu.")]
    bul = "PEOPLE TEAM BULLETINS\n"
    for n in range(1, 33):
        c = r.choice([x for x in countries if x != "Portugal"])
        h, b = r.choice(filler)
        bul += ("\nBulletin %02d/2026: %s (%s)\nFrom this month the %s office %s Managers should confirm that their "
                "teams have read this notice. Questions go to the local people partner.\n" % (n, h, c, c, b))
        if n == 9:
            bul += ("\nBulletin 2026-P1: Portugal entitlement\nWith effect from the 2027 leave year the Portugal base "
                    "entitlement is 25 days. The carry-over limit is unchanged by this bulletin.\n")
        if n == 27:
            bul += ("\nBulletin 2026-G4: Carry-over, all countries\nFor leave carried from 2027 into 2028, any country "
                    "limit above 6 days is reduced to 6 days.\n")
    assert "Base annual leave entitlement is 23 days. Carry-over limit is 8 days" in text
    assert "Notice for absences longer than 5 consecutive working days is 20" in text.split("Portugal")[1]
    assert "above 6 days is reduced to 6 days" in bul
    assert "Portugal entitlement is 25" not in text and "base entitlement is 25 days" in bul
    q = ("Inês works in our Lisbon office, is on grade 6, and joined the company on 14 May 2019 with no break since. "
         "What is their total annual leave for 2027 (integer days, not counting public holidays), the most they can "
         "carry from 2027 into 2028 (integer days), and how many working days of notice do they need to book a "
         "two-week holiday (integer)?")
    # base 25 + grade 2 + service: 7 full years before 2027 -> 2
    return ({"leave_policy_v7.txt": text, "people_bulletins_2026.txt": bul}, q,
            {"annual_leave_days": 29, "carry_over_days": 6, "notice_working_days": 20})


# ---------------------------------------------------------------- 12 publishing config
@task
def publisher_paywall_config():
    r = random.Random(1212)
    sections = ["politics", "business", "culture", "sport", "science", "travel", "opinion", "local", "weather",
                "books", "food", "money", "tech", "climate", "health", "education", "film", "music", "gardening",
                "motoring", "property", "obituaries", "puzzles", "podcasts", "newsletters", "archive", "video",
                "live", "elections", "farming"]
    sections += [s + "-" + edition for edition in ("weekend", "international") for s in sections[:24]]

    def block(name, ttl, limit):
        return ("  %s:\n    path: /%s\n    owner: desk-%s@example.org\n    cache_ttl_seconds: %d\n"
                "    metered: %s\n    free_articles_per_month: %d\n    ad_slots: %d\n    comments: %s\n"
                % (name, name, name, ttl, r.choice(["true", "false"]), limit, r.randint(1, 6),
                   r.choice(["open", "closed", "members"])))

    base = ("# Defaults shared by every environment.\npaywall:\n  free_articles_per_month: 10\n  window_days: 30\n"
            "search:\n  index: articles_v2\n  timeout_ms: 800\ncdn:\n  default_ttl_seconds: 300\nsections:\n")
    for s in sections:
        base += block(s, r.choice([60, 120, 300, 900]), r.randint(3, 15))
    prod = ("extends: base.yaml\npaywall:\n  free_articles_per_month: 6\nsearch:\n  index: articles_v3\ncdn:\n"
            "  default_ttl_seconds: 600\nsections:\n  business:\n    cache_ttl_seconds: 120\n"
            "    free_articles_per_month: 4\n  sport:\n    cache_ttl_seconds: 45\nregions:\n")
    for reg in ["uk", "ie", "us", "ca", "au", "nz", "in", "za", "de", "fr", "es", "it", "nl", "se", "no", "dk"]:
        lim, ttl = r.randint(3, 12), r.choice([90, 180, 240, 420])
        if reg == "ie":
            prod += "  ie:\n    cdn:\n      default_ttl_seconds: 180\n    sections:\n      business:\n        free_articles_per_month: 5\n"
        else:
            prod += ("  %s:\n    paywall:\n      free_articles_per_month: %d\n    cdn:\n"
                     "      default_ttl_seconds: %d\n    search:\n      timeout_ms: %d\n"
                     % (reg, lim, ttl, r.choice([500, 700, 900])))
    deploy = """#!/bin/sh
# Usage: deploy.sh <environment>
#
# How the site builds its settings, lowest priority first:
#   1. base.yaml
#   2. <environment>.yaml
#   3. the matching block under "regions" in <environment>.yaml
#   4. environment variables named SITE__<PATH>, "__" separating levels
# Mappings are merged key by key. In the merged result, a value set on a
# section beats the global value of the same kind.
set -eu

case "$1" in
  staging)
    export SITE__SEARCH__INDEX=articles_v5_canary
    export SITE__SECTIONS__BUSINESS__CACHE_TTL_SECONDS=10
    ;;
  production)
    export SITE__SEARCH__INDEX=articles_v4
    export SITE__SECTIONS__SPORT__CACHE_TTL_SECONDS=30
    ;;
esac

exec gunicorn --workers 8 --bind 0.0.0.0:8000 site.wsgi
"""
    assert "  business:\n    cache_ttl_seconds: 120\n    free_articles_per_month: 4" in prod
    assert "        free_articles_per_month: 5\n" in prod and "SITE__SEARCH__INDEX=articles_v4" in deploy
    q = ("A reader in Ireland (region code ie) is browsing the business section of our production site. With the "
         "way we deploy, how many free business articles a month do they get, how long in seconds is a business "
         "page cached (the section's cache TTL), and which search index is being queried? Integers for numbers, "
         "index name as written.")
    return ({"base.yaml": base, "production.yaml": prod, "deploy.sh": deploy}, q,
            {"free_articles": 5, "cache_ttl_seconds": 120, "search_index": "articles_v4"})


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: make_tasks.py OUT")
    out = Path(sys.argv[1])
    assert len(TASKS) == 12
    for build in TASKS:
        files, question, expect = build()
        assert 1 <= len(files) <= 3
        tid = build.__name__
        total = sum(len(v) for v in files.values())
        assert 15000 <= total <= 60000, (tid, total)
        assert 2 <= len(expect) <= 5 and all(type(v) in (str, int) for v in expect.values()), tid
        folder = out / tid / "files"
        folder.mkdir(parents=True, exist_ok=True)
        for name, body in files.items():
            (folder / name).write_text(body, encoding="utf-8")
        data = {"prompt": prompt(files, question, ", ".join(expect)), "expect": expect}
        (out / tid / "task.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(tid, total, len(files), json.dumps(expect))


if __name__ == "__main__":
    main()
