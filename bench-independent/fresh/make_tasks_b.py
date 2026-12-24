#!/usr/bin/env python3
"""Generate a 10-task benchmark for agents that must read large files.

Usage: python3 make_tasks.py OUT
"""
import csv
import datetime as dt
import io
import json
import math
import random
import re
import shutil
import sys
from pathlib import Path

SEED = 41020
TASKS = {}


def task(name):
    def register(fn):
        TASKS[name] = fn
        return fn
    return register


def rng_for(name):
    return random.Random("%d:%s" % (SEED, name))


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("@@" + key + "@@", str(value))
    assert "@@" not in template, template[template.index("@@"):][:40]
    return template


def line_of(text, needle, after=None):
    """1-based number of the only line containing needle (optionally after a marker)."""
    start = text.index(after) if after else 0
    if after is None:
        assert text.count(needle) == 1, needle
    pos = text.index(needle, start)
    return text.count("\n", 0, pos) + 1


def ask(body, keys):
    return body.strip() + " Reply with ONLY a JSON object with the keys: " + ", ".join(keys) + "."


# ---------------------------------------------------------------------------
# 1. JavaScript front end: stale results because a cache key omits a filter
# ---------------------------------------------------------------------------
STORE_JS = r'''// Catalogue search store used by the public library web front end.
import { DEFAULTS } from './defaults.js';

const listeners = new Set();

export function createSearchStore(options = {}) {
  const config = { ...DEFAULTS, ...options };
  const cache = new Map();
  let sequence = 0;
  let controller = null;

  let state = {
    query: '',
    page: 1,
    sort: 'relevance',
    branch: 'all',
    format: 'any',
    availableOnly: false,
    status: 'idle',
    results: [],
    total: 0,
    error: null,
  };

  function emit() {
    for (const listener of listeners) listener(state);
  }

  function setState(patch) {
    state = { ...state, ...patch };
    emit();
  }

  function buildQueryString(s) {
    const params = new URLSearchParams();
    params.set('q', s.query.trim());
    params.set('page', String(s.page));
    params.set('size', String(config.pageSize));
    params.set('sort', s.sort);
    if (s.branch !== 'all') params.set('branch', s.branch);
    if (s.format !== 'any') params.set('format', s.format);
    if (s.availableOnly) params.set('available', '1');
    return params.toString();
  }

  function cacheKeyFor(s) {
    const parts = [
      s.query.trim().toLowerCase(),
      s.page,
      s.sort,
      s.format,
      s.availableOnly ? 'avail' : 'all',
    ];
    return parts.join('|');
  }

  function readCache(key) {
    const hit = cache.get(key);
    if (!hit) return null;
    if (config.now() - hit.storedAt > config.cacheTtlMs) {
      cache.delete(key);
      return null;
    }
    cache.delete(key);
    cache.set(key, hit);
    return hit.value;
  }

  function writeCache(key, value) {
    cache.set(key, { value, storedAt: config.now() });
    while (cache.size > config.cacheEntries) {
      cache.delete(cache.keys().next().value);
    }
  }

  async function runSearch() {
    const snapshot = state;
    if (snapshot.query.trim().length < config.minQueryLength) {
      setState({ status: 'idle', results: [], total: 0, error: null });
      return;
    }

    const mine = ++sequence;
    const key = cacheKeyFor(snapshot);
    const cached = readCache(key);
    if (cached) {
      setState({ status: 'ready', results: cached.items, total: cached.total, error: null });
      return;
    }

    if (controller) controller.abort();
    controller = new AbortController();
    setState({ status: 'loading', error: null });

    try {
      const response = await config.fetch(
        config.endpoint + '?' + buildQueryString(snapshot),
        { signal: controller.signal, headers: { Accept: 'application/json' } },
      );
      if (!response.ok) throw new Error('search failed: ' + response.status);
      const body = await response.json();
      if (mine !== sequence) return;
      writeCache(key, body);
      setState({ status: 'ready', results: body.items, total: body.total });
    } catch (err) {
      if (err.name === 'AbortError' || mine !== sequence) return;
      setState({ status: 'error', error: err.message });
    }
  }

  let timer = null;
  function schedule(delay) {
    clearTimeout(timer);
    timer = setTimeout(runSearch, delay);
  }

  return {
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    setQuery(query) {
      setState({ query, page: 1 });
      schedule(config.debounceMs);
    },
    setPage(page) {
      setState({ page: Math.max(1, page) });
      schedule(0);
    },
    setSort(sort) {
      setState({ sort, page: 1 });
      schedule(0);
    },
    setBranch(branch) {
      setState({ branch, page: 1 });
      schedule(0);
    },
    setFormat(format) {
      setState({ format, page: 1 });
      schedule(0);
    },
    toggleAvailableOnly() {
      setState({ availableOnly: !state.availableOnly, page: 1 });
      schedule(0);
    },
    refresh() {
      cache.clear();
      schedule(0);
    },
  };
}
'''

DEFAULTS_JS = r'''export const DEFAULTS = {
  endpoint: '/api/v2/catalogue/search',
  pageSize: 20,
  minQueryLength: 2,
  debounceMs: 250,
  cacheTtlMs: 5 * 60 * 1000,
  cacheEntries: 50,
  now: () => Date.now(),
  fetch: (...args) => window.fetch(...args),
};
'''

APP_JS = r'''import { createSearchStore } from './searchStore.js';
import { BRANCHES } from './branches.js';

const root = document.querySelector('#catalogue');
const input = root.querySelector('input[type=search]');
const branchSelect = root.querySelector('select[name=branch]');
const list = root.querySelector('ol.results');
const summary = root.querySelector('p.summary');

export const store = createSearchStore({
  cacheTtlMs: @@TTL@@ * 1000,
  debounceMs: 300,
});

function branchSearchKey(branch) {
  return [branch.id, branch.district].join(':');
}

for (const branch of BRANCHES) {
  const option = document.createElement('option');
  option.value = branch.id;
  option.textContent = branch.name;
  option.dataset.key = branchSearchKey(branch);
  branchSelect.append(option);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"]/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]
  ));
}

function render(state) {
  root.classList.toggle('is-loading', state.status === 'loading');
  if (state.status === 'error') {
    summary.textContent = 'Something went wrong. Please try again.';
    list.innerHTML = '';
    return;
  }
  summary.textContent = state.total === 1 ? '1 title' : state.total + ' titles';
  list.innerHTML = state.results
    .map((item) => '<li><a href="/item/' + item.id + '">' + escapeHtml(item.title) + '</a> '
      + '<span>' + escapeHtml(item.author) + '</span></li>')
    .join('');
}

store.subscribe(render);
input.addEventListener('input', (e) => store.setQuery(e.target.value));
branchSelect.addEventListener('change', (e) => store.setBranch(e.target.value));
root.querySelector('select[name=sort]').addEventListener('change', (e) => store.setSort(e.target.value));
root.querySelector('select[name=format]').addEventListener('change', (e) => store.setFormat(e.target.value));
root.querySelector('input[name=available]').addEventListener('change', () => store.toggleAvailableOnly());
'''

STREETS = ["Mill Lane", "Station Road", "Harbour Street", "Orchard Way", "Chapel Hill",
           "Foundry Row", "Meadow Close", "Kiln Street", "Tannery Walk", "Bridge Parade"]
PLACES = ["Ashby", "Brackenfield", "Carrow", "Dunmere", "Eastholt", "Fernleigh", "Garside",
          "Hollowell", "Inchmoor", "Juniper Cross", "Kelbrook", "Larkfield", "Marlow End",
          "Netherby", "Oakridge", "Penrose", "Quarrington", "Ravensworth", "Saltby",
          "Thornley", "Upper Weir", "Valebridge", "Westcote", "Yarnfield", "Alderholt",
          "Birchover", "Coldharbour", "Denholme", "Elmsett", "Foxcote"]


@task("t01_js_catalogue_filter")
def t01():
    r = rng_for("t01")
    ttl = 90
    out = ["export const BRANCHES = ["]
    for i, place in enumerate(PLACES):
        hours = ",\n".join(
            "      %s: '%02d:00-%02d:00'" % (day, r.choice([8, 9, 10]), r.choice([16, 17, 18, 19]))
            for day in ["mon", "tue", "wed", "thu", "fri", "sat"])
        out.append(
            "  {\n    id: 'br-%02d',\n    name: '%s Library',\n    district: '%s',\n"
            "    address: '%d %s, %s',\n    stepFreeAccess: %s,\n    publicComputers: %d,\n"
            "    hours: {\n%s,\n    },\n  },"
            % (i + 1, place, r.choice(["north", "south", "east", "west"]), r.randint(1, 180),
               r.choice(STREETS), place, r.choice(["true", "false"]), r.randint(2, 24), hours))
    out.append("];\n")
    inline_defaults = DEFAULTS_JS.replace("export const", "const")
    files = {
        "searchStore.js": STORE_JS.replace("import { DEFAULTS } from './defaults.js';\n", inline_defaults),
        "main.js": fill(APP_JS, TTL=ttl),
        "branches.js": "\n".join(out),
    }
    store = files["searchStore.js"]
    line = line_of(store, "return parts.join('|');")
    prompt = ask(
        "Readers on our library website say that when they pick a different branch in the dropdown, "
        "the list sometimes keeps showing the previous branch's titles. The front-end code is in "
        "searchStore.js, main.js and branches.js. Find the cause. Give: faulty_function (bare name of "
        "the function whose logic is wrong, no parentheses), missing_field (the state property, spelled "
        "as in the code, that it fails to take into account), return_line (integer, 1-based line number "
        "in searchStore.js of that function's return statement), and stale_window_seconds (integer: the "
        "longest age in seconds a remembered result can have and still be reused in the running app).",
        ["faulty_function", "missing_field", "return_line", "stale_window_seconds"])
    expect = {"faulty_function": "cacheKeyFor", "missing_field": "branch",
              "return_line": line, "stale_window_seconds": ttl}

    def check():
        body = re.search(r"function cacheKeyFor\(s\) \{(.*?)\n  \}", store, re.S).group(1)
        assert "s.branch" not in body and "s.sort" in body
        assert store.split("\n")[line - 1].strip() == "return parts.join('|');"
        assert "cacheTtlMs: %d * 1000" % ttl in files["main.js"]
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 2. Java health care: trace a dose calculation
# ---------------------------------------------------------------------------
CALC_JAVA = r'''package org.stbrigid.meds.dosing;

import java.util.Optional;

/** Computes a single administration dose for the electronic prescribing screen. */
public final class DoseCalculator {

    private final Formulary formulary;
    private final WardProtocols protocols;

    public DoseCalculator(Formulary formulary, WardProtocols protocols) {
        this.formulary = formulary;
        this.protocols = protocols;
    }

    public DoseResult calculate(Patient patient, String drugCode) {
        Formulary.Entry entry = formulary.find(drugCode)
                .orElseThrow(() -> new IllegalArgumentException("unknown drug " + drugCode));
        Optional<WardProtocols.Override> override = protocols.lookup(patient.wardCode(), drugCode);

        double mgPerKg = override.map(WardProtocols.Override::mgPerKg).orElse(entry.mgPerKg());
        int intervalHours = override.map(WardProtocols.Override::intervalHours)
                .orElse(entry.intervalHours());

        intervalHours = adjustForRenalFunction(patient, entry, intervalHours);

        double raw = mgPerKg * dosingWeight(patient, entry);
        double capped = Math.min(raw, entry.maxSingleMg());
        double rounded = roundDown(capped, entry.roundingMg());

        int dosesPerDay = 24 / intervalHours;
        double dailyLimit = Math.min(entry.maxDailyMg(), entry.maxDailyMgPerKg() * patient.weightKg());
        if (rounded * dosesPerDay > dailyLimit) {
            rounded = roundDown(dailyLimit / dosesPerDay, entry.roundingMg());
        }
        return new DoseResult(drugCode, rounded, intervalHours, dosesPerDay, rounded * dosesPerDay);
    }

    private double dosingWeight(Patient patient, Formulary.Entry entry) {
        if (entry.useIdealWeight() && patient.weightKg() > 1.2 * patient.idealWeightKg()) {
            return patient.idealWeightKg();
        }
        return patient.weightKg();
    }

    private int adjustForRenalFunction(Patient patient, Formulary.Entry entry, int intervalHours) {
        if (entry.renalThreshold() > 0 && patient.egfr() < entry.renalThreshold()) {
            return Math.max(intervalHours, entry.renalIntervalHours());
        }
        return intervalHours;
    }

    private static double roundDown(double value, double step) {
        return Math.floor(value / step + 1e-9) * step;
    }

    public record Patient(String mrn, String wardCode, double weightKg, double idealWeightKg, int egfr) {}

    public record DoseResult(String drugCode, double doseMg, int intervalHours, int dosesPerDay,
                             double dailyTotalMg) {}
}
'''

PROTO_JAVA = r'''package org.stbrigid.meds.dosing;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;

/** Ward level dosing protocols approved by the Drugs and Therapeutics Committee. */
public final class WardProtocols {

    public record Override(double mgPerKg, int intervalHours) {}

    private final Map<String, Override> overrides = new HashMap<>();

    public WardProtocols() {
@@PUTS@@
    }

    private void put(String ward, String drugCode, double mgPerKg, int intervalHours) {
        overrides.put(ward + "/" + drugCode, new Override(mgPerKg, intervalHours));
    }

    public Optional<Override> lookup(String wardCode, String drugCode) {
        Override exact = overrides.get(wardCode + "/" + drugCode);
        if (exact != null) {
            return Optional.of(exact);
        }
        int dash = wardCode.indexOf('-');
        if (dash > 0) {
            return Optional.ofNullable(overrides.get(wardCode.substring(0, dash) + "/" + drugCode));
        }
        return Optional.empty();
    }
}
'''

DRUGS = ["Paracetamol", "Ibuprofen", "Amoxicillin", "Gentamicin", "Vancomycin", "Cefotaxime",
         "Ceftriaxone", "Metronidazole", "Flucloxacillin", "Clarithromycin", "Ondansetron",
         "Morphine", "Oxycodone", "Fentanyl", "Midazolam", "Levetiracetam", "Phenytoin",
         "Caffeine", "Furosemide", "Spironolactone", "Omeprazole", "Ranitidine", "Aciclovir",
         "Fluconazole", "Meropenem", "Piperacillin", "Teicoplanin", "Amikacin", "Salbutamol",
         "Prednisolone", "Dexamethasone", "Hydrocortisone", "Chlorphenamine", "Lorazepam",
         "Clonidine", "Ketamine", "Naloxone", "Azithromycin", "Trimethoprim", "Nitrofurantoin"]


@task("t02_java_paed_dose")
def t02():
    r = rng_for("t02")
    entries = []
    for name in DRUGS:
        for route in ["PO", "IV"]:
            code = name[:4].upper() + "-" + route
            entries.append(dict(code=code, name=name, route=route,
                                mg=r.choice([1, 2, 5, 7.5, 10, 20, 25]), iv=r.choice([4, 6, 8, 12, 24]),
                                single=r.choice([250, 400, 500, 1000, 2000]), daily=r.choice([2000, 3000, 4000, 6000]),
                                dkg=r.choice([40, 60, 80, 100]), rnd=r.choice([0.5, 1, 5, 10]),
                                ideal=r.random() < 0.2, th=r.choice([0, 0, 30, 50]), ri=r.choice([12, 24])))
    target = dict(code="PARA-IV", name="Paracetamol", route="IV", mg=15, iv=4, single=1000,
                  daily=4000, dkg=60, rnd=5.0, ideal=False, th=30, ri=8)
    oral = dict(target, code="PARA-PO", route="PO", single=1000, rnd=10.0, th=10, ri=6)
    entries = [target if e["code"] == "PARA-IV" else oral if e["code"] == "PARA-PO" else e for e in entries]
    lines = []
    for e in entries:
        lines.append('        add(new Entry("%s", "%s", Route.%s, %s, %d,\n'
                     '                %d, %d, %d, %s, %s, %d, %d));'
                     % (e["code"], e["name"], e["route"], float(e["mg"]), e["iv"], e["single"], e["daily"],
                        e["dkg"], float(e["rnd"]), str(e["ideal"]).lower(), e["th"], e["ri"]))
    formulary = (
        "package org.stbrigid.meds.dosing;\n\nimport java.util.LinkedHashMap;\nimport java.util.Map;\n"
        "import java.util.Optional;\n\npublic final class Formulary {\n\n"
        "    public enum Route { PO, IV }\n\n"
        "    public record Entry(String code, String name, Route route, double mgPerKg, int intervalHours,\n"
        "                        int maxSingleMg, int maxDailyMg, int maxDailyMgPerKg, double roundingMg,\n"
        "                        boolean useIdealWeight, int renalThreshold, int renalIntervalHours) {}\n\n"
        "    private final Map<String, Entry> entries = new LinkedHashMap<>();\n\n"
        "    public Formulary() {\n" + "\n".join(lines) + "\n    }\n\n"
        "    private void add(Entry entry) {\n        entries.put(entry.code(), entry);\n    }\n\n"
        "    public Optional<Entry> find(String code) {\n"
        "        return Optional.ofNullable(entries.get(code));\n    }\n}\n")
    ov = {("PAED", "PARA-IV"): (15.0, 6), ("PAED-HDU", "PARA-IV"): (12.5, 6),
          ("PAED-HDU", "PARA-PO"): (15.0, 4), ("NICU", "PARA-IV"): (7.5, 8),
          ("PAED-ONC", "PARA-IV"): (10.0, 6)}
    for ward in ["PAED", "PAED-HDU", "NICU", "ED", "ICU", "PAED-ONC", "SURG"]:
        for e in r.sample(entries, 7):
            ov.setdefault((ward, e["code"]), (float(r.choice([5, 7.5, 10, 15])), r.choice([6, 8, 12])))
    puts = "\n".join('        put("%s", "%s", %s, %d);' % (w, c, m, h) for (w, c), (m, h) in ov.items())
    files = {"DoseCalculator.java": CALC_JAVA, "Formulary.java": formulary,
             "WardProtocols.java": fill(PROTO_JAVA, PUTS=puts)}
    weight, egfr = 23.5, 27
    mgkg, interval = ov[("PAED-HDU", "PARA-IV")]
    if egfr < target["th"]:
        interval = max(interval, target["ri"])
    dose = math.floor(min(mgkg * weight, target["single"]) / target["rnd"] + 1e-9) * target["rnd"]
    n = 24 // interval
    limit = min(target["daily"], target["dkg"] * weight)
    if dose * n > limit:
        dose = math.floor(limit / n / target["rnd"]) * target["rnd"]
    prompt = ask(
        "A nurse on our paediatric high dependency unit is checking what the prescribing screen will "
        "propose. Using DoseCalculator.java, Formulary.java and WardProtocols.java, work out what "
        "calculate() returns for intravenous paracetamol (drug code PARA-IV) for a child on ward "
        "PAED-HDU who weighs 23.5 kg (ideal weight 22 kg) with an eGFR of 27. Give dose_mg (integer, mg "
        "per administration), interval_hours (integer) and daily_total_mg (integer).",
        ["dose_mg", "interval_hours", "daily_total_mg"])
    expect = {"dose_mg": int(dose), "interval_hours": interval, "daily_total_mg": int(dose * n)}

    def check():
        assert 'put("PAED-HDU", "PARA-IV", 12.5, 6);' in files["WardProtocols.java"]
        assert 'new Entry("PARA-IV", "Paracetamol", Route.IV, 15.0, 4,\n                1000, 4000, 60, 5.0, false, 30, 8)' in formulary
        assert expect == {"dose_mg": 290, "interval_hours": 8, "daily_total_mg": 870}
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 3. C telecoms: RTP jitter buffer and sequence wraparound
# ---------------------------------------------------------------------------
JB_C = r'''#include <stdio.h>
#include <string.h>

#include "codecs.h"

#define JB_MAX_DEPTH 128
#define JB_DEFAULT_DEPTH 16

struct jb_slot {
    int used;
    uint16_t seq;
    uint32_t timestamp;
    uint16_t len;
    unsigned char payload[320];
};

struct jitter_buffer {
    struct jb_slot slots[JB_MAX_DEPTH];
    int depth;
    int primed;
    uint16_t next_seq;
    uint16_t highest_seq;
    unsigned long received;
    unsigned long played;
    unsigned long late;
    unsigned long overflow;
    unsigned long duplicate;
    unsigned long concealed;
};

/* RFC 3550 style serial number comparison: is a newer than b? */
static int seq_newer(uint16_t a, uint16_t b)
{
    return (int16_t)(a - b) > 0;
}

void jb_init(struct jitter_buffer *jb, int depth)
{
    memset(jb, 0, sizeof(*jb));
    if (depth <= 0)
        depth = JB_DEFAULT_DEPTH;
    if (depth > JB_MAX_DEPTH)
        depth = JB_MAX_DEPTH;
    jb->depth = depth;
}

static void jb_note_highest(struct jitter_buffer *jb, uint16_t seq)
{
    if (seq_newer(seq, jb->highest_seq))
        jb->highest_seq = seq;
}

int jb_insert(struct jitter_buffer *jb, uint16_t seq, uint32_t timestamp,
              const unsigned char *data, uint16_t len)
{
    struct jb_slot *slot;

    jb->received++;
    if (!jb->primed) {
        jb->primed = 1;
        jb->next_seq = seq;
        jb->highest_seq = seq;
    }

    if (seq < jb->next_seq) {
        jb->late++;
        return -1;
    }

    if ((uint16_t)(seq - jb->next_seq) >= jb->depth) {
        jb->overflow++;
        return -2;
    }

    slot = &jb->slots[seq % jb->depth];
    if (slot->used && slot->seq == seq) {
        jb->duplicate++;
        return -3;
    }

    slot->used = 1;
    slot->seq = seq;
    slot->timestamp = timestamp;
    slot->len = len > sizeof(slot->payload) ? sizeof(slot->payload) : len;
    memcpy(slot->payload, data, slot->len);
    jb_note_highest(jb, seq);
    return 0;
}

int jb_pop(struct jitter_buffer *jb, unsigned char *out, uint16_t *len)
{
    struct jb_slot *slot;

    if (!jb->primed)
        return 0;

    slot = &jb->slots[jb->next_seq % jb->depth];
    if (!slot->used || slot->seq != jb->next_seq) {
        jb->concealed++;
        jb->next_seq++;
        *len = 0;
        return 0;
    }

    memcpy(out, slot->payload, slot->len);
    *len = slot->len;
    slot->used = 0;
    jb->next_seq++;
    jb->played++;
    return 1;
}

void jb_report(const struct jitter_buffer *jb, FILE *fp)
{
    fprintf(fp, "rx=%lu played=%lu late=%lu overflow=%lu dup=%lu plc=%lu highest=%u\n",
            jb->received, jb->played, jb->late, jb->overflow, jb->duplicate,
            jb->concealed, jb->highest_seq);
}
'''

SESSION_C = r'''#include <stdlib.h>

#include "codecs.h"

#include "jitter_buffer.c"

#define SESSION_JB_DEPTH @@DEPTH@@

struct media_session {
    const struct codec_profile *codec;
    struct jitter_buffer jb;
    char call_id[64];
};

const struct codec_profile *codec_by_payload_type(int payload_type)
{
    size_t i;

    for (i = 0; i < codec_count; i++) {
        if (codec_table[i].payload_type == payload_type)
            return &codec_table[i];
    }
    return NULL;
}

struct media_session *session_open(const char *call_id, int payload_type)
{
    const struct codec_profile *codec = codec_by_payload_type(payload_type);
    struct media_session *s;

    if (codec == NULL)
        return NULL;
    s = calloc(1, sizeof(*s));
    if (s == NULL)
        return NULL;
    s->codec = codec;
    snprintf(s->call_id, sizeof(s->call_id), "%s", call_id);
    jb_init(&s->jb, SESSION_JB_DEPTH);
    return s;
}

/* Nominal audio held by a completely full buffer, in milliseconds. */
int session_buffer_ms(const struct media_session *s)
{
    return s->jb.depth * s->codec->ptime_ms;
}

void session_close(struct media_session *s, FILE *log)
{
    if (s == NULL)
        return;
    fprintf(log, "call %s codec=%s ", s->call_id, s->codec->name);
    jb_report(&s->jb, log);
    free(s);
}
'''


@task("t03_c_rtp_wraparound")
def t03():
    r = rng_for("t03")
    depth, pt, ptime = 32, 111, 20
    rows = [(0, "PCMU", 8000, 20), (8, "PCMA", 8000, 20), (9, "G722", 8000, 30), (18, "G729", 8000, 10)]
    rows.append((pt, "opus", 48000, ptime))
    families = ["AMR", "AMR-WB", "iLBC", "speex", "G726-32", "EVS", "L16", "SILK", "GSM-EFR", "G723"]
    used = {x[0] for x in rows}
    for p in range(1, 128):
        if p not in used:
            rows.append((p, "%s/%s" % (r.choice(families), r.choice("abcdefgh")),
                         r.choice([8000, 16000, 32000, 48000]), r.choice([10, 20, 30, 40, 60])))
    rows.sort()
    table = ("#pragma once\n#include <stddef.h>\n#include <stdint.h>\n\nstruct codec_profile {\n"
             "    int payload_type;\n    const char *name;\n    int clock_rate;\n    int ptime_ms;\n"
             "    int max_bitrate;\n};\n\nstatic const struct codec_profile codec_table[] = {\n")
    for p, name, rate, pm in rows:
        table += ("    {\n        .payload_type = %d,\n        .name = \"%s\",\n        .clock_rate = %d,\n"
                  "        .ptime_ms = %d,\n        .max_bitrate = %d,\n    },\n"
                  % (p, name, rate, pm, r.choice([8000, 13200, 24400, 32000, 64000])))
    table += "};\n\nstatic const size_t codec_count = sizeof(codec_table) / sizeof(codec_table[0]);\n"
    jb = JB_C
    files = {"jitter_buffer.c": jb, "media_session.c": fill(SESSION_C, DEPTH=depth), "codecs.h": table}
    start, count = 65524, 26
    nxt, late, over = start, 0, 0
    for i in range(count):
        seq = (start + i) % 65536
        if seq < nxt:
            late += 1
        elif (seq - nxt) % 65536 >= depth:
            over += 1
    line = line_of(jb, "if (seq < jb->next_seq) {")
    prompt = ask(
        "Long calls on our voice gateway occasionally go silent even though the network shows no loss. "
        "The media code is jitter_buffer.c, media_session.c and codecs.h. Find the defect, then "
        "trace this case: a session is opened with payload type 111, and %d packets arrive strictly in "
        "order with none lost, sequence numbers starting at %d, all inserted before any is popped. Give "
        "bug_line (integer, 1-based line in jitter_buffer.c of the faulty condition), rejected_packets "
        "(integer, how many of those inserts are refused) and full_buffer_ms (integer, what "
        "session_buffer_ms() returns for that session)." % (count, start),
        ["bug_line", "rejected_packets", "full_buffer_ms"])
    expect = {"bug_line": line, "rejected_packets": late + over, "full_buffer_ms": depth * ptime}

    def check():
        assert jb.split("\n")[line - 1].strip() == "if (seq < jb->next_seq) {"
        assert late == count - (65536 - start) == 14 and over == 0
        assert "#define SESSION_JB_DEPTH 32" in files["media_session.c"]
        assert '.payload_type = 111,\n        .name = "opus",\n        .clock_rate = 48000,\n        .ptime_ms = 20,' in table
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 4. Ruby education: who gets the freed course seat
# ---------------------------------------------------------------------------
SERVICE_RB = r'''# frozen_string_literal: true

require 'date'
require_relative 'registry_data'

module Registry
  class EnrolmentService
    CREDIT_LIMIT = 60
    HOLD_THRESHOLD_PENCE = @@HOLD@@

    attr_reader :audit

    def initialize(students: STUDENTS, courses: COURSES, waitlists: WAITLISTS)
      @students = students
      @courses = courses
      @waitlists = waitlists
      @audit = []
    end

    def drop(student_id, course_code)
      student = @students.fetch(student_id)
      return false unless student[:enrolled].delete(course_code)

      @audit << [:dropped, student_id, course_code]
      promote(course_code)
      true
    end

    def promote(course_code)
      queue = ordered_waitlist(course_code)
      queue.each do |entry|
        student = @students.fetch(entry[:student])
        reason = block_reason(student, course_code)
        if reason
          @audit << [:skipped, entry[:student], reason]
          next
        end
        student[:enrolled] << course_code
        @waitlists[course_code].delete(entry)
        @audit << [:promoted, entry[:student], course_code]
        return entry[:student]
      end
      nil
    end

    def ordered_waitlist(course_code)
      @waitlists.fetch(course_code, []).sort_by do |entry|
        [-priority_for(entry, course_code), Date.parse(entry[:joined]), entry[:student]]
      end
    end

    def priority_for(entry, course_code)
      student = @students.fetch(entry[:student])
      course = @courses.fetch(course_code)
      score = 0
      score += 2 if student[:programme] == course[:owning_programme]
      score += 1 if student[:year] >= 3
      score
    end

    def block_reason(student, course_code)
      course = @courses.fetch(course_code)
      return :financial_hold if student[:balance_pence] > HOLD_THRESHOLD_PENCE
      return :missing_prerequisite unless (course[:requires] - student[:passed]).empty?
      return :credit_limit if credits_of(student) + course[:credits] > CREDIT_LIMIT
      return :timetable_clash if clash?(student, course)

      nil
    end

    def credits_of(student)
      student[:enrolled].sum { |code| @courses.fetch(code)[:credits] }
    end

    def clash?(student, course)
      student[:enrolled].any? do |code|
        other = @courses.fetch(code)
        other[:day] == course[:day] &&
          other[:start] < course[:start] + course[:hours] &&
          course[:start] < other[:start] + other[:hours]
      end
    end
  end
end
'''


@task("t04_ruby_waitlist")
def t04():
    r = rng_for("t04")
    hold = 25000
    courses = {}

    def course(code, prog, credits, day, start, hours, requires):
        courses[code] = dict(prog=prog, credits=credits, day=day, start=start, hours=hours, requires=requires)

    course("CS305", "computing", 15, "tue", 10, 2, ["CS201", "MA110"])
    course("CS350", "computing", 15, "tue", 11, 2, ["CS201"])
    course("CS315", "computing", 15, "tue", 12, 2, [])
    course("CS201", "computing", 15, "mon", 9, 2, [])
    course("MA110", "mathematics", 15, "wed", 9, 2, [])
    for i, code in enumerate(["HI210", "HI220", "EC230", "EC240"]):
        course(code, "history" if i < 2 else "economics", 15, ["mon", "thu", "fri", "wed"][i], 14, 2, [])
    course("PH330", "physics", 30, "fri", 9, 3, [])
    for i in range(14):
        course("GE%d" % (101 + i), "general", 15, r.choice(["mon", "wed", "thu", "fri"]), r.choice([9, 11, 13, 16]), 1, [])
    students = {}

    def student(sid, prog, year, balance, passed, enrolled):
        students[sid] = dict(prog=prog, year=year, balance=balance, passed=passed, enrolled=enrolled)

    first = ["Amara", "Bilal", "Chloe", "Dmitri", "Elif", "Farid", "Greta", "Hamza", "Ines", "Jonas",
             "Kavya", "Liam", "Mei", "Noor", "Oskar", "Priya", "Quentin", "Rosa", "Sanjay", "Tove"]
    for i in range(75):
        sid = "S%04d" % (4100 + i)
        student(sid, r.choice(["computing", "history", "economics", "physics"]), r.randint(1, 4),
                r.choice([0, 0, 0, 1200, 18000, 31000]),
                r.sample(["CS201", "MA110", "GE101", "GE102", "GE103"], r.randint(0, 3)),
                r.sample([c for c in courses if c[:2] in ("GE", "HI", "EC")], r.randint(1, 3)))
    both = ["CS201", "MA110", "GE104"]
    # waitlist for CS305, in the order the service will rank them
    student("S4107", "computing", 3, 31500, both, ["GE101"])
    student("S4152", "computing", 4, 0, ["CS201", "GE101"], ["GE102"])
    student("S4133", "computing", 3, 4000, both, ["CS350", "GE103"])
    student("S4168", "computing", 2, 0, both, ["PH330", "HI210", "GE105"])
    student("S4121", "computing", 1, 25000, both, ["CS315", "HI220"])
    student("S4115", "physics", 4, 0, both, ["EC230"])
    student("S4142", "history", 2, 0, both, ["GE106"])
    student("S4102", "computing", 3, 0, both, ["CS305", "GE107"])
    wait = [("S4107", "2026-09-01"), ("S4152", "2026-09-03"), ("S4133", "2026-09-09"),
            ("S4168", "2026-09-02"), ("S4121", "2026-09-08"), ("S4115", "2026-08-20"),
            ("S4142", "2026-08-18")]
    r.shuffle(wait)
    waitlists = {"CS305": wait}
    for code in ["CS350", "PH330", "HI210", "EC240", "GE103"]:
        waitlists[code] = [(s, "2026-09-%02d" % r.randint(1, 20)) for s in r.sample(sorted(students), 6)]

    def syms(xs):
        return "%w[" + " ".join(xs) + "]"

    data = "# frozen_string_literal: true\n\n# Extract from the student record system, autumn term.\nmodule Registry\n  COURSES = {\n"
    for code, c in courses.items():
        data += ("    '%s' => { owning_programme: '%s', credits: %d, day: :%s, start: %d, hours: %d,\n"
                 "                 requires: %s },\n" % (code, c["prog"], c["credits"], c["day"], c["start"], c["hours"], syms(c["requires"])))
    data += "  }\n\n  STUDENTS = {\n"
    for sid in sorted(students):
        s = students[sid]
        data += ("    '%s' => {\n      name: '%s %s.', programme: '%s', year: %d, balance_pence: %d,\n"
                 "      passed: %s,\n      enrolled: %s.dup\n    },\n"
                 % (sid, r.choice(first), r.choice("ABCDEFGHJKLMNPRSTW"), s["prog"], s["year"], s["balance"], syms(s["passed"]), syms(s["enrolled"])))
    data += "  }\n\n  WAITLISTS = {\n"
    for code, entries in waitlists.items():
        data += "    '%s' => [\n" % code
        data += "".join("      { student: '%s', joined: '%s' },\n" % e for e in entries)
        data += "    ],\n"
    data += "  }\nend\n"
    files = {"enrolment_service.rb": fill(SERVICE_RB, HOLD=hold), "registry_data.rb": data}

    # mirror of the Ruby logic
    def prio(sid):
        s = students[sid]
        return (2 if s["prog"] == "computing" else 0) + (1 if s["year"] >= 3 else 0)

    skipped, winner = [], None
    for sid, _ in sorted(wait, key=lambda e: (-prio(e[0]), e[1], e[0])):
        s, c = students[sid], courses["CS305"]
        clash = any(courses[o]["day"] == c["day"] and courses[o]["start"] < c["start"] + c["hours"]
                    and c["start"] < courses[o]["start"] + courses[o]["hours"] for o in s["enrolled"])
        if (s["balance"] > hold or set(c["requires"]) - set(s["passed"])
                or sum(courses[o]["credits"] for o in s["enrolled"]) + c["credits"] > 60 or clash):
            skipped.append(sid)
            continue
        winner = sid
        break
    prompt = ask(
        "Student S4102 has just withdrawn from CS305 and the lecturer wants to know who will be moved "
        "off the waiting list into that place. Trace drop('S4102', 'CS305') through enrolment_service.rb "
        "with the data in registry_data.rb. Give promoted_student (the student ID such as S4000), "
        "passed_over (integer, how many waiting students are skipped before that one) and "
        "first_passed_over_reason (the reason symbol recorded for the first skipped student, without the "
        "leading colon).",
        ["promoted_student", "passed_over", "first_passed_over_reason"])
    expect = {"promoted_student": winner, "passed_over": len(skipped), "first_passed_over_reason": "financial_hold"}

    def check():
        assert winner == "S4121" and skipped == ["S4107", "S4152", "S4133", "S4168"]
        assert "'%s' => {" % winner in data and "HOLD_THRESHOLD_PENCE = 25000" in files["enrolment_service.rb"]
        assert "balance_pence: 31500" in data
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 5. Security: SSH authentication log
# ---------------------------------------------------------------------------
@task("t05_log_ssh_intrusion")
def t05():
    r = rng_for("t05")
    start = dt.datetime(2026, 11, 14, 0, 0, 3)
    events = []
    pid = [2100]

    def add(t, proc, msg, p=None):
        pid[0] += r.randint(1, 9)
        events.append((t, len(events), "%s bastion01 %s[%d]: %s" % (t.strftime("%b %d %H:%M:%S"), proc, p or pid[0], msg)))

    def at(h, m, s):
        return start.replace(hour=h, minute=m, second=s)

    def fail(t, user, ip, invalid=False):
        add(t, "sshd", "Failed password for %s%s from %s port %d ssh2"
            % ("invalid user " if invalid else "", user, ip, r.randint(30000, 61000)))

    def ok(t, user, ip, method="publickey"):
        add(t, "sshd", "Accepted %s for %s from %s port %d ssh2" % (method, user, ip, r.randint(30000, 61000)))
        add(t + dt.timedelta(seconds=1), "sshd", "pam_unix(sshd:session): session opened for user %s by (uid=0)" % user)

    attacker, noisy, scanner = "203.0.113.47", "203.0.113.74", "198.51.100.23"
    for _ in range(34):
        t = at(0, 0, 0) + dt.timedelta(seconds=r.randint(60, 17000))
        u = r.choice(["admin", "oracle", "test", "pi", "ubnt", "postgres"])
        fail(t, u, noisy, invalid=True)
    for _ in range(22):
        fail(at(1, 0, 0) + dt.timedelta(seconds=r.randint(0, 20000)), "root", scanner)
    attack_n = 0
    for i in range(19):
        fail(at(0, 41, 0) + dt.timedelta(minutes=i * 7, seconds=r.randint(0, 50)), r.choice(["deploy", "backup", "jenkins"]), attacker)
        attack_n += 1
    t = at(3, 12, 5)
    for i in range(12):
        t += dt.timedelta(seconds=r.randint(4, 11))
        fail(t, "svc-backup", attacker)
        attack_n += 1
    success = t + dt.timedelta(seconds=9)
    ok(success, "svc-backup", attacker, "password")
    add(success + dt.timedelta(seconds=40), "sudo", "svc-backup : TTY=pts/2 ; PWD=/home/svc-backup ; USER=root ; COMMAND=/usr/bin/cat /etc/shadow")
    for i in range(6):
        fail(at(5, 2, 0) + dt.timedelta(minutes=i * 3), "svc-backup", attacker)
        attack_n += 1
    for k in range(3):
        fail(at(8, 58, 10 + k * 8), "mwhitfield", "192.0.2.14")
    ok(at(8, 58, 40), "mwhitfield", "192.0.2.14", "password")
    users = ["mwhitfield", "jokafor", "lchen", "deploy", "asingh", "ansible"]
    for i in range(70):
        t = at(0, 0, 0) + dt.timedelta(seconds=r.randint(100, 86000))
        u = r.choice(users)
        ip = "10.20.%d.%d" % (r.randint(1, 4), r.randint(2, 250))
        ok(t, u, ip)
        end = t + dt.timedelta(seconds=r.randint(20, 900))
        add(end, "sshd", "Received disconnect from %s port %d:11: disconnected by user" % (ip, r.randint(30000, 61000)))
        add(end, "sshd", "pam_unix(sshd:session): session closed for user %s" % u)
        if r.random() < 0.3:
            add(t + dt.timedelta(seconds=15), "sudo", "%s : TTY=pts/0 ; PWD=/srv/app ; USER=root ; COMMAND=/bin/systemctl status nginx" % u)
    for m in range(0, 1440, 15):
        add(at(0, 0, 0) + dt.timedelta(minutes=m, seconds=1), "CRON", "pam_unix(cron:session): session opened for user monitoring by (uid=0)")
    log = "\n".join(e[2] for e in sorted(events)) + "\n"
    files = {"auth.log": log}
    prompt = ask(
        "I think someone got into our bastion host on 14 November. Please go through auth.log and tell "
        "me: compromised_account (the account an outsider successfully guessed their way into), "
        "attacker_ip, failed_attempts_from_ip (integer: how many 'Failed password' lines come from that "
        "address across the whole file, against any account) and break_in_time (the time of the "
        "successful login, as HH:MM:SS).",
        ["compromised_account", "attacker_ip", "failed_attempts_from_ip", "break_in_time"])
    expect = {"compromised_account": "svc-backup", "attacker_ip": attacker,
              "failed_attempts_from_ip": attack_n, "break_in_time": success.strftime("%H:%M:%S")}

    def check():
        assert sum(1 for l in log.splitlines() if "Failed password" in l and " from %s " % attacker in l) == attack_n
        hits = re.findall(r"(\d\d:\d\d:\d\d) .*Accepted password for (\S+) from (203\.\S+|198\.\S+)", log)
        assert hits == [(expect["break_in_time"], "svc-backup", attacker)]
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 6. Telecoms: SIP signalling trace
# ---------------------------------------------------------------------------
@task("t06_trace_sip_calls")
def t06():
    r = rng_for("t06")
    n = 48
    kinds = (["ok"] * 23 + ["busy"] * 5 + ["cancel"] * 4 + ["notfound"] * 2 + ["gw_b"] * 7
             + ["gw_c"] * 3 + ["failover"] * 4)
    assert len(kinds) == n
    r.shuffle(kinds)
    gws = {"gw-a": "10.50.0.11", "gw-b": "10.50.0.12", "gw-c": "10.50.0.13"}
    msgs, calls = [], []
    base = dt.datetime(2026, 12, 2, 9, 0, 0)

    for i, kind in enumerate(kinds):
        cid = "%08x@sbc1" % r.getrandbits(32)
        t = base + dt.timedelta(seconds=i * 7, milliseconds=r.randint(0, 999))
        src = "+4420%08d" % r.randint(0, 99999999)
        dst = "+44%010d" % r.randint(1000000000, 1999999999)
        first = {"gw_b": "gw-b", "gw_c": "gw-c", "failover": "gw-b"}.get(kind, r.choice(list(gws)))

        def m(line, sender, receiver, cseq="1 INVITE", extra=""):
            nonlocal t
            t += dt.timedelta(milliseconds=r.randint(20, 900))
            msgs.append((t, len(msgs), "%s %s -> %s | %s | Call-ID: %s | CSeq: %s%s"
                         % (t.strftime("%H:%M:%S.%f")[:-3], sender, receiver, line, cid, cseq, extra)))

        invite = "INVITE sip:%s@carrier SIP/2.0" % dst
        m(invite, "pbx", "sbc1", extra=" | From: %s" % src)
        m("SIP/2.0 407 Proxy Authentication Required", "sbc1", "pbx")
        m("ACK sip:%s@carrier SIP/2.0" % dst, "pbx", "sbc1", "1 ACK")
        m(invite, "pbx", "sbc1", "2 INVITE", " | From: %s" % src)
        m("SIP/2.0 100 Trying", "sbc1", "pbx", "2 INVITE")
        m(invite, "sbc1", first, "2 INVITE")
        final_gw = first
        if kind in ("gw_b", "gw_c", "failover"):
            m("SIP/2.0 503 Service Unavailable", first, "sbc1", "2 INVITE",
              " | Reason: Q.850;cause=%d" % r.choice([34, 42]))
            if kind == "failover":
                final_gw = "gw-a"
                m(invite, "sbc1", final_gw, "2 INVITE")
        if kind in ("ok", "failover"):
            m("SIP/2.0 180 Ringing", final_gw, "sbc1", "2 INVITE")
            m("SIP/2.0 200 OK", final_gw, "sbc1", "2 INVITE")
            m("SIP/2.0 200 OK", "sbc1", "pbx", "2 INVITE")
            m("BYE sip:%s@carrier SIP/2.0" % dst, "pbx", "sbc1", "3 BYE")
            m("SIP/2.0 200 OK", "sbc1", "pbx", "3 BYE")
            code = 200
        elif kind == "cancel":
            m("SIP/2.0 180 Ringing", final_gw, "sbc1", "2 INVITE")
            m("CANCEL sip:%s@carrier SIP/2.0" % dst, "pbx", "sbc1", "2 CANCEL")
            m("SIP/2.0 200 OK", "sbc1", "pbx", "2 CANCEL")
            m("SIP/2.0 487 Request Terminated", "sbc1", "pbx", "2 INVITE")
            code = 487
        else:
            code, text = {"busy": (486, "Busy Here"), "notfound": (404, "Not Found")}.get(kind, (503, "Service Unavailable"))
            if code != 503:
                m("SIP/2.0 %d %s" % (code, text), final_gw, "sbc1", "2 INVITE")
            m("SIP/2.0 %d %s" % (code, text), "sbc1", "pbx", "2 INVITE")
        calls.append((cid, kind, code, t))
    log = "\n".join(x[2] for x in sorted(msgs)) + "\n"
    files = {"sbc1_sip_trace.log": log}
    lost = [c for c in calls if c[2] == 503]
    b_503 = sum(1 for k in kinds if k in ("gw_b", "failover"))
    prompt = ask(
        "Users complain that some outbound calls just fail. Look at the signalling capture "
        "sbc1_sip_trace.log (sbc1 sits between our pbx and the carrier gateways). Give: "
        "calls_lost_503 (integer: number of calls where the caller's pbx finally received a 503), "
        "worst_gateway (the gateway name, e.g. gw-x, that sent the most 503 responses), "
        "worst_gateway_503s (integer: how many 503 responses it sent, including calls later rescued "
        "elsewhere) and answered_calls (integer: distinct calls that were answered).",
        ["calls_lost_503", "worst_gateway", "worst_gateway_503s", "answered_calls"])
    answered = sum(1 for c in calls if c[2] == 200)
    expect = {"calls_lost_503": len(lost), "worst_gateway": "gw-b", "worst_gateway_503s": b_503,
              "answered_calls": answered}

    def check():
        rows = log.splitlines()
        assert len({l.split("Call-ID: ")[1].split()[0] for l in rows if "sbc1 -> pbx | SIP/2.0 503" in l}) == len(lost) == 10
        assert sum(1 for l in rows if "gw-b -> sbc1 | SIP/2.0 503" in l) == b_503 == 11
        assert sum(1 for l in rows if "gw-c -> sbc1 | SIP/2.0 503" in l) == 3
        assert len({l.split("Call-ID: ")[1].split()[0] for l in rows
                    if "sbc1 -> pbx | SIP/2.0 200 OK" in l and "CSeq: 2 INVITE" in l}) == answered == 27
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 7. Health care: HL7 interface engine log
# ---------------------------------------------------------------------------
@task("t07_log_hl7_results")
def t07():
    r = rng_for("t07")
    lines = []
    base = dt.datetime(2026, 12, 9, 6, 0, 0)
    mrns = r.sample(range(700100, 709999), 125)
    dead = {17: ("K", "HH", "UNKNOWN_PATIENT_LOCATION"), 52: ("NA", "N", "DUPLICATE_ORDER_ID"),
            88: ("CREA", "H", "UNMAPPED_TEST_CODE")}
    recovered = {9: ("K", "HH"), 33: ("K", "HH"), 61: ("TROP", "HH"), 101: ("K", "LL")}
    out = []

    def log(t, level, comp, msg):
        out.append((t, len(out), "%s %-5s [%s] %s" % (t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3], level, comp, msg)))

    for i, mrn in enumerate(mrns):
        t = base + dt.timedelta(seconds=i * 41 + r.randint(0, 20))
        code, flag = r.choice(["K", "NA", "CREA", "HB", "CRP", "TROP"]), r.choice(["N", "N", "N", "H", "L"])
        if i in dead:
            code, flag = dead[i][0], dead[i][1]
        if i in recovered:
            code, flag = recovered[i]
        ctl = "LAB%07d" % (5521000 + i)
        value = round(r.uniform(2.8, 160), 1)
        if code == "K":
            value = {"HH": 6.8, "LL": 2.4}.get(flag, round(r.uniform(3.5, 5.2), 1))
        log(t, "INFO", "lis-inbound", "received ORU^R01 ctl=%s mrn=%d obx=%s value=%s flag=%s" % (ctl, mrn, code, value, flag))
        log(t + dt.timedelta(milliseconds=80), "INFO", "transform", "ctl=%s mapped to EPR schema v2.5.1" % ctl)
        fails = 3 if i in dead else (r.choice([1, 2]) if i in recovered or r.random() < 0.07 else 0)
        for a in range(1, min(fails + 1, 3) + 1):
            when = t + dt.timedelta(seconds=(a - 1) * 120 + 1)
            log(when, "INFO", "epr-outbound", "send ctl=%s attempt=%d/3" % (ctl, a))
            if a <= fails:
                reason = dead[i][2] if i in dead else r.choice(["RECEIVER_BUSY", "UNKNOWN_PATIENT_LOCATION", "SOCKET_TIMEOUT"])
                log(when + dt.timedelta(milliseconds=350), "WARN", "epr-outbound", "ACK ctl=%s MSA-1=AE error=%s" % (ctl, reason))
            else:
                log(when + dt.timedelta(milliseconds=350), "INFO", "epr-outbound", "ACK ctl=%s MSA-1=AA" % ctl)
                break
        if i in dead:
            log(t + dt.timedelta(seconds=245), "ERROR", "dead-letter", "ctl=%s moved to DLQ after 3 attempts" % ctl)
        if r.random() < 0.08:
            log(t + dt.timedelta(seconds=3), "WARN", "monitor", "queue depth %d above soft limit" % r.randint(50, 90))
    text = "\n".join(x[2] for x in sorted(out)) + "\n"
    files = {"interface_engine.log": text}
    prompt = ask(
        "A ward says a dangerously abnormal potassium result never showed up in the patient record on "
        "9 December. Our lab-to-EPR interface log is interface_engine.log. Give: missed_mrn (string of "
        "digits: the patient whose critical potassium, flag HH or LL, was never accepted by the record "
        "system), error_code (the error name returned for that message), control_id (the message control "
        "ID, starting LAB) and total_undelivered (integer: all messages in the file that were never "
        "accepted).",
        ["missed_mrn", "error_code", "control_id", "total_undelivered"])
    expect = {"missed_mrn": str(mrns[17]), "error_code": dead[17][2], "control_id": "LAB%07d" % (5521000 + 17),
              "total_undelivered": len(dead)}

    def check():
        sent = set(re.findall(r"received ORU\^R01 ctl=(\S+)", text))
        acked = set(re.findall(r"ACK ctl=(\S+) MSA-1=AA", text))
        missing = sent - acked
        assert len(missing) == 3
        crit = [(c, m) for c, m, code, flag in re.findall(r"ctl=(\S+) mrn=(\d+) obx=(\S+) value=\S+ flag=(\S+)", text)
                if code == "K" and flag in ("HH", "LL") and c in missing]
        assert crit == [(expect["control_id"], expect["missed_mrn"])]
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 8. Education: exam results CSV plus assessment regulations
# ---------------------------------------------------------------------------
REGS = '''# Faculty of Engineering: Undergraduate Assessment Regulations

Edition 2025/26, as amended by Senate. Applies to all taught modules unless a programme
specification approved by Senate says otherwise.

## 1. Purpose and scope

1.1 These regulations govern how component marks are combined, when a module is passed, what
happens after failure and how marks are reported to examination boards.

1.2 Module leaders may not vary weightings or thresholds locally. Guidance circulated by schools
is advisory and yields to this document.

## 2. Definitions

- **Coursework mark**: the aggregate of all in-term assessed work, out of 100.
- **Examination mark**: the mark for the timetabled end-of-module examination, out of 100.
- **Module mark**: the weighted combination of the two, rounded to the nearest whole number, with
  halves rounded upwards.
- **Sit type**: FIRST for a first attempt, RESIT for a reassessment after failure, DEFERRED for a
  first attempt taken late with approved extenuating circumstances.

## 3. Weighting

3.1 Unless amended in Part 9, the coursework mark and the examination mark each contribute 50 per
cent of the module mark.

3.2 A component that was not submitted counts as zero. The record system shows such a component as
an empty field.

## 4. Passing a module

4.1 A student passes a module when the module mark is at least 40 and, in addition, the examination
mark is at least 30 (the qualifying mark), subject to Part 9.

4.2 A student who reaches the module mark but not the qualifying mark has failed the module.

## 5. Reassessment

5.1 A student who fails is offered one reassessment in the next reassessment period.

5.2 The module mark recorded for a passed RESIT is capped at 40. The cap applies to the recorded
mark only; it does not change whether the student has passed.

5.3 A DEFERRED sitting counts as a first attempt and is never capped.

## 6. Extenuating circumstances

6.1 Claims must be submitted within seven working days of the assessment concerned, with evidence.

6.2 The panel may defer an assessment or waive a late penalty. It may not raise a mark.

6.3 Claims submitted after marks are published are considered only where the student could not
reasonably have claimed earlier.

## 7. Academic misconduct

7.1 Cases are handled under the Student Conduct Procedure. Where a penalty is applied, the mark in
the record system already reflects it and no further deduction is made by the board.

## 8. Examination boards

8.1 The board receives, for every module, the number of candidates, the number passing, the number
referred to reassessment and the highest recorded module mark.

8.2 A student withdrawn from the module (status WITHDRAWN) is not a candidate. They are excluded
from all counts and statistics.

8.3 The board may not alter an individual mark. It may scale a whole cohort only on the written
recommendation of the external examiner, minuted with reasons.

8.4 Minutes are retained by the Faculty Office and are confidential to members of the board.

## 9. Amendments in force from 1 September 2025

9.1 Paragraph 3.1 is replaced: coursework contributes @@CW@@ per cent and the examination @@EX@@ per
cent of the module mark.

9.2 In paragraph 4.1 the qualifying examination mark is raised from 30 to 35.

9.3 The module pass mark of 40 is unchanged.

9.4 These amendments apply to every sitting recorded in the 2025/26 session, including resits of
work first attempted in an earlier session.

## 10. Appeals

10.1 An appeal may be lodged within fifteen working days of publication on grounds of procedural
irregularity or bias. Disagreement with academic judgement is not a ground of appeal.

10.2 The outcome of an appeal is communicated in writing and completes the internal process.
'''


@task("t08_data_module_board")
def t08():
    r = rng_for("t08")
    cw_w, ex_w = 40, 60
    ids = r.sample(range(250100, 259999), 620)
    rows = []
    for i, sid in enumerate(ids):
        cw = min(92, max(5, int(r.gauss(56, 15))))
        ex = min(91, max(5, int(r.gauss(49, 17))))
        sit = r.choices(["FIRST", "RESIT", "DEFERRED"], [85, 10, 5])[0]
        status = "WITHDRAWN" if r.random() < 0.05 else "ACTIVE"
        if r.random() < 0.02:
            ex = ""
        rows.append([str(sid), cw, ex, sit, status])
    rows[137] = [rows[137][0], 94, 96, "FIRST", "ACTIVE"]
    rows[455] = [rows[455][0], 99, 99, "FIRST", "WITHDRAWN"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["student_id", "module", "coursework", "exam", "sit_type", "status"])
    for row in rows:
        w.writerow([row[0], "ENG2041"] + row[1:])
    text = buf.getvalue()
    regs = fill(REGS, CW=cw_w, EX=ex_w)
    files = {"eng2041_marks.csv": text, "assessment_regulations.md": regs}

    cands = passes = 0
    best = []
    for sid, cw, ex, sit, status in rows:
        if status == "WITHDRAWN":
            continue
        cands += 1
        e = 0 if ex == "" else ex
        mark = (cw * cw_w + e * ex_w + 50) // 100
        passed = mark >= 40 and e >= 35
        passes += passed
        recorded = 40 if passed and sit == "RESIT" else mark
        best.append((recorded, sid))
    top = max(best)
    assert sum(1 for b in best if b[0] == top[0]) == 1
    prompt = ask(
        "I'm preparing the exam board summary for ENG2041. Apply the rules currently in force in "
        "assessment_regulations.md to the marks in eng2041_marks.csv and give: candidates (integer), "
        "passed (integer), referred (integer: candidates who did not pass), top_mark (integer: highest "
        "recorded module mark) and top_student (string, the student_id holding it).",
        ["candidates", "passed", "referred", "top_mark", "top_student"])
    expect = {"candidates": cands, "passed": passes, "referred": cands - passes, "top_mark": top[0],
              "top_student": top[1]}

    def check():
        data = [d for d in csv.DictReader(io.StringIO(text)) if d["status"] == "ACTIVE"]
        ok = sum(1 for d in data if int(d["exam"] or 0) >= 35
                 and int(int(d["coursework"]) * 0.4 + int(d["exam"] or 0) * 0.6 + 0.5 + 1e-9) >= 40)
        assert (len(data), ok) == (cands, passes)
        assert "coursework contributes 40 per cent" in regs and "from 30 to 35" in regs
        assert expect["top_student"] == rows[137][0] and expect["top_mark"] == 95
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 9. Public administration: permit application register
# ---------------------------------------------------------------------------
@task("t09_data_permit_register")
def t09():
    r = rng_for("t09")
    types = {"SKIP": (10, 62), "SCAFFOLD": (15, 118), "STREET_TRADING": (40, 340),
             "PAVEMENT_CAFE": (30, 275), "EVENT": (28, 190), "HOARDING": (20, 140)}
    as_of = dt.date(2026, 11, 30)
    names = ["Harker & Sons", "Bluebell Cafe", "R. Mensah", "Northgate Builders", "Pennywell Events",
             "T. Kowalski", "Corner Crumb Bakery", "Ridgeline Scaffolding", "A. Begum", "Fold Street Traders"]
    apps = []
    for i in range(140):
        kind = r.choice(list(types))
        received = dt.date(2026, 8, 1) + dt.timedelta(days=r.randint(0, 118))
        status = r.choices(["decided", "pending", "withdrawn", "awaiting_info"], [55, 30, 6, 9])[0]
        rec = {"reference": "PA-2026-%05d" % (3100 + i), "type": kind, "applicant": r.choice(names),
               "ward": r.choice(["Abbey", "Castle", "Docks", "Priory", "Weir"]),
               "received": received.isoformat(), "status": status,
               "fee": {"charged_gbp": types[kind][1], "paid_gbp": types[kind][1] if r.random() < 0.85 else r.choice([0, 20, 50])},
               "decision": None}
        if status == "decided":
            rec["decision"] = {"date": (received + dt.timedelta(days=r.randint(5, 45))).isoformat(),
                               "outcome": r.choice(["granted", "granted", "refused"])}
        apps.append(rec)
    note = [
        "# Permits team: service standards", "",
        "## Decision periods (calendar days from the date received)", "",
        "These periods were adopted by the Licensing Committee on 14 March 2024.", "",
        "| Type | Days |", "|---|---|",
    ]
    old = {"SKIP": 7, "SCAFFOLD": 15, "STREET_TRADING": 56, "PAVEMENT_CAFE": 42, "EVENT": 28, "HOARDING": 20}
    note += ["| %s | %d |" % kv for kv in old.items()]
    changed = {k: v[0] for k, v in types.items() if v[0] != old[k]}
    note += [
        "", "## How an application is counted", "",
        "- An application is overdue when it has status `pending` and the number of days between the",
        "  received date and the reporting date is greater than its decision period.",
        "- `awaiting_info` stops the clock and is never counted as overdue.",
        "- `decided` and `withdrawn` applications are closed.", "",
        "## Fees", "",
        "- The unpaid balance of an application is the amount charged less the amount paid.",
        "- Balances on withdrawn applications are written off and are not pursued.",
        "- All other balances remain collectable, whatever the status of the application.", "",
        "## Escalation", "",
        "Overdue cases are reviewed weekly by the team leader. Where an applicant asks why a decision",
        "is late, the case officer replies within five working days with an expected date.", "",
        "## Committee resolution of 9 June 2026", "",
        "The Committee resolved that, for applications received on or after 1 August 2026, the decision",
        "periods below replace those adopted in 2024. Types not listed keep their existing period.", "",
    ]
    note += ["- %s: %d days" % kv for kv in changed.items()]
    note = "\n".join(note) + "\n"

    def overdue_list(periods):
        return [a for a in apps if a["status"] == "pending"
                and (as_of - dt.date.fromisoformat(a["received"])).days > periods[a["type"]]]

    def excess(a):
        return (as_of - dt.date.fromisoformat(a["received"])).days - types[a["type"]][0]

    worst = max(overdue_list({k: v[0] for k, v in types.items()}), key=excess)
    # make the most-overdue case unique
    worst["received"] = "2026-08-01"
    worst["type"] = "SKIP"
    worst["fee"]["charged_gbp"] = types["SKIP"][1]
    worst["fee"]["paid_gbp"] = types["SKIP"][1]
    text = json.dumps({"register": "Highways and licensing permits", "exported": as_of.isoformat(),
                       "applications": apps}, indent=1) + "\n"
    files = {"permit_register.json": text, "service_standards.md": note}
    overdue = overdue_list({k: v[0] for k, v in types.items()})
    worst = max(overdue, key=excess)
    assert sum(1 for a in overdue if excess(a) == excess(worst)) == 1
    unpaid = sum(a["fee"]["charged_gbp"] - a["fee"]["paid_gbp"] for a in apps if a["status"] != "withdrawn")
    prompt = ask(
        "I need the monthly figures for the council's permits team as at 30 November 2026. The export is "
        "permit_register.json and the rules are in service_standards.md. Give: overdue_count (integer), "
        "furthest_past_deadline (the reference of the overdue application that is the most days beyond "
        "its own decision period), days_past_deadline (integer, for that application: days elapsed minus "
        "the decision period) and collectable_unpaid_gbp (integer, total still to be collected).",
        ["overdue_count", "furthest_past_deadline", "days_past_deadline", "collectable_unpaid_gbp"])
    expect = {"overdue_count": len(overdue), "furthest_past_deadline": worst["reference"],
              "days_past_deadline": excess(worst), "collectable_unpaid_gbp": unpaid}

    def check():
        data = json.loads(text)["applications"]
        assert sum(a["fee"]["charged_gbp"] - a["fee"]["paid_gbp"] for a in data if a["status"] != "withdrawn") == unpaid
        assert len(overdue_list({k: v[0] for k, v in types.items()})) == len(overdue) != len(overdue_list(old))
        assert all("- %s: %d days" % kv in note for kv in changed.items())
        assert worst["status"] == "pending" and worst["reference"] in text
    return files, prompt, expect, check


# ---------------------------------------------------------------------------
# 10. Configuration: single sign-on failing across several files
# ---------------------------------------------------------------------------
@task("t10_config_sso_redirect")
def t10():
    r = rng_for("t10")
    host = "https://parents.hillview-schools.example"
    env = "\n".join([
        "# Values injected into the parent portal bundle at build time (production)",
        "VITE_APP_NAME=Hillview Parent Portal",
        "VITE_PUBLIC_URL=" + host,
        "VITE_API_BASE=/api",
        "VITE_OIDC_ISSUER=https://id.hillview-schools.example/realms/families",
        "VITE_OIDC_CLIENT_ID=parent-portal",
        "VITE_OIDC_REDIRECT_PATH=/signin/callback",
        "VITE_OIDC_POST_LOGOUT_PATH=/signed-out",
        "VITE_OIDC_SCOPES=openid profile email guardian",
        "VITE_SESSION_WARNING_SECONDS=60",
        "VITE_FEATURE_PAYMENTS=true",
        "VITE_FEATURE_MESSAGING=true",
        "VITE_FEATURE_TRIPS=false",
        "VITE_SUPPORT_EMAIL=help@hillview-schools.example",
    ]) + "\n"

    def client(cid, name, uris, lifespan=None, enabled=True):
        c = {"clientId": cid, "name": name, "enabled": enabled, "protocol": "openid-connect",
             "publicClient": r.random() < 0.6, "standardFlowEnabled": True, "directAccessGrantsEnabled": False,
             "redirectUris": uris, "webOrigins": [uris[0].split("/", 3)[0] + "//" + uris[0].split("/", 3)[2]],
             "defaultClientScopes": ["openid", "profile", "email"], "attributes": {"pkce.code.challenge.method": "S256"}}
        if lifespan:
            c["attributes"]["access.token.lifespan"] = str(lifespan)
        return c

    clients = []
    for app in ["library", "timetable", "canteen", "transport", "homework", "attendance", "admissions",
                "clubs", "uniform-shop", "reports", "safeguarding", "staff-rota", "helpdesk", "trips",
                "consent-forms", "parents-evening", "lockers", "music-lessons"]:
        for suffix in ["", "-staging"]:
            h = "https://%s%s.hillview-schools.example" % (app, suffix)
            clients.append(client(app + suffix, app.replace("-", " ").title() + (" (staging)" if suffix else ""),
                                  [h + "/auth/callback", h + "/silent-renew.html"]))
    clients.append(client("parent-portal", "Parent Portal", [host + "/auth/callback", host + "/silent-renew.html"], 600))
    clients.append(client("parent-portal-staging", "Parent Portal (staging)",
                          ["https://parents-staging.hillview-schools.example/signin/callback"], 1800))
    clients.append(client("parent-portal-legacy", "Parent Portal 2023", [host + "/signin/callback"], 300, False))
    r.shuffle(clients)
    realm = json.dumps({"realm": "families", "enabled": True, "accessTokenLifespan": 300,
                        "ssoSessionIdleTimeout": 1800, "clients": clients}, indent=2) + "\n"
    ng = ["# Edge proxy for the school web applications", "server {", "    listen 443 ssl;",
          "    server_name parents.hillview-schools.example;",
          "    root /srv/parent-portal/dist;", "",
          "    location /api/ {", "        proxy_pass http://portal-api:8081/;",
          "        proxy_set_header Host $host;", "        proxy_set_header X-Forwarded-Proto $scheme;", "    }", "",
          "    location = /silent-renew.html {", "        add_header Cache-Control \"no-store\";", "    }", "",
          "    location / {", "        try_files $uri $uri/ /index.html;", "    }", "}"]
    files = {"portal.env.production": env, "families-realm.json": realm, "nginx.conf": "\n".join(ng) + "\n"}
    prompt = ask(
        "Since this morning's release, parents can't log in to the parent portal: the identity server "
        "shows 'Invalid parameter: redirect_uri' before they can type a password. The staff confirm the "
        "identity server's settings were not touched, and its registered addresses are what we want to "
        "keep. The files are portal.env.production, families-realm.json and nginx.conf. Give: client_id "
        "(the OIDC client the production portal signs in as), setting_to_change (the variable name in "
        "the env file), correct_value (the path it should have, starting with /) and "
        "token_lifetime_seconds (integer: the access token lifetime that applies to that client).",
        ["client_id", "setting_to_change", "correct_value", "token_lifetime_seconds"])
    expect = {"client_id": "parent-portal", "setting_to_change": "VITE_OIDC_REDIRECT_PATH",
              "correct_value": "/auth/callback", "token_lifetime_seconds": 600}

    def check():
        c = [x for x in json.loads(realm)["clients"] if x["clientId"] == "parent-portal"][0]
        assert host + "/auth/callback" in c["redirectUris"] and host + "/signin/callback" not in c["redirectUris"]
        assert c["attributes"]["access.token.lifespan"] == "600"
        assert "VITE_OIDC_REDIRECT_PATH=/signin/callback" in env and "VITE_OIDC_CLIENT_ID=parent-portal\n" in env
    return files, prompt, expect, check


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 make_tasks.py OUT")
    out = Path(sys.argv[1])
    assert len(TASKS) == 10
    for name, build in TASKS.items():
        files, prompt, expect, check = build()
        folder = out / name
        if (folder / "files").exists():
            shutil.rmtree(folder / "files")
        (folder / "files").mkdir(parents=True)
        for fname, content in files.items():
            (folder / "files" / fname).write_text(content, encoding="utf-8", newline="\n")
        (folder / "task.json").write_text(json.dumps({"prompt": prompt, "expect": expect}, indent=2) + "\n",
                                          encoding="utf-8")
        # verify what was written
        written = {p.name: p.read_text(encoding="utf-8") for p in (folder / "files").iterdir()}
        assert written == files, name
        total = sum(len(t) for t in written.values())
        check()
        assert 1 <= len(written) <= 3, (name, len(written))
        assert 15000 <= total <= 60000, (name, total)
        assert 2 <= len(expect) <= 5 and all(type(v) in (str, int) for v in expect.values()), name
        assert all(f in prompt for f in written), (name, "prompt must name every file")
        assert "Reply with ONLY a JSON object with the keys: " + ", ".join(expect) + "." in prompt, name
        print(name, total)


if __name__ == "__main__":
    main()
