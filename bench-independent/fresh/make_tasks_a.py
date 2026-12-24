#!/usr/bin/env python3
"""Generate a large-file reading benchmark: python make_tasks.py OUT"""
import csv
import datetime as dt
import io
import json
import math
import random
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def fill(template, **values):
    """Replace @name@ placeholders (safe with braces in source code)."""
    for key, value in values.items():
        template = template.replace("@" + key + "@", str(value))
    return template


def line_of(text, needle):
    hits = [i for i, line in enumerate(text.split("\n"), 1) if needle in line]
    assert len(hits) == 1, (needle, hits)
    return hits[0]


def ask(body, keys):
    return body + " Reply with ONLY a JSON object with the keys: " + ", ".join(keys) + "."


# ---------------------------------------------------------------- 1. C firmware
def task_firmware_c():
    board = """#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

/* Fleet tracker board support. */
#define BOARD_REV            3

#define SYSCLK_HZ            48000000UL
#define CONSOLE_BAUD         115200UL
#define MODEM_BAUD           460800UL

#define CONSOLE_RX_BUF_SIZE  128u
#define MODEM_RX_BUF_SIZE    256u
#define CAN_RX_BUF_SIZE      64u

#if BOARD_REV < 3
#define GNSS_BAUD            9600UL
#define GNSS_RX_BUF_SIZE     128u
#else
/* Rev 3 moved to the 10 Hz receiver; RAM budget was re-split. */
#define GNSS_BAUD            115200UL
#define GNSS_RX_BUF_SIZE     96u
#endif

#define I2C_RETRY_LIMIT      3
#define SENSOR_PERIOD_MS     250u

#endif
"""
    uart = """#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "board_config.h"
#include "hal.h"

typedef struct {
    volatile uint16_t head;
    volatile uint16_t tail;
    uint16_t mask;
    uint16_t size;
    uint8_t *data;
    uint32_t overruns;
} ringbuf_t;

#define RINGBUF_DEFINE(name, len) \\
    static uint8_t name##_storage[(len)]; \\
    static ringbuf_t name = { 0, 0, (len) - 1u, (len), name##_storage, 0 }

RINGBUF_DEFINE(rb_console, CONSOLE_RX_BUF_SIZE);
RINGBUF_DEFINE(rb_gnss, GNSS_RX_BUF_SIZE);
RINGBUF_DEFINE(rb_modem, MODEM_RX_BUF_SIZE);
RINGBUF_DEFINE(rb_can, CAN_RX_BUF_SIZE);

static inline bool rb_push(ringbuf_t *rb, uint8_t byte)
{
    uint16_t next = (uint16_t)((rb->head + 1u) & rb->mask);
    if (next == rb->tail) {
        rb->overruns++;
        return false;
    }
    rb->data[rb->head] = byte;
    rb->head = next;
    return true;
}

static inline bool rb_pop(ringbuf_t *rb, uint8_t *out)
{
    if (rb->tail == rb->head) {
        return false;
    }
    *out = rb->data[rb->tail];
    rb->tail = (uint16_t)((rb->tail + 1u) & rb->mask);
    return true;
}

static uint16_t rb_count(const ringbuf_t *rb)
{
    return (uint16_t)((rb->head - rb->tail) & rb->mask);
}
"""
    for port, rb, usart in (("console", "rb_console", "USART1"), ("gnss", "rb_gnss", "USART2"),
                            ("modem", "rb_modem", "USART3"), ("can", "rb_can", "CANBRIDGE")):
        uart += fill("""
void @port@_irq_handler(void)
{
    uint32_t status = @usart@->ISR;

    if (status & USART_ISR_ORE) {
        @usart@->ICR = USART_ICR_ORECF;
    }
    if (status & USART_ISR_FE) {
        @usart@->ICR = USART_ICR_FECF;
    }
    while (@usart@->ISR & USART_ISR_RXNE) {
        (void)rb_push(&@rb@, (uint8_t)@usart@->RDR);
    }
}

size_t @port@_read(uint8_t *dst, size_t cap)
{
    size_t n = 0;
    while (n < cap && rb_pop(&@rb@, &dst[n])) {
        n++;
    }
    return n;
}

uint16_t @port@_pending(void)
{
    return rb_count(&@rb@);
}

uint32_t @port@_overruns(void)
{
    return @rb@.overruns;
}
""", port=port, rb=rb, usart=usart)

    sensors = """#include <stdint.h>
#include "board_config.h"
#include "hal.h"
#include "i2c.h"
#include "log.h"
"""
    parts = [("bmp390", 0x76, 0x00, 6, "pressure"), ("sht41", 0x44, 0x89, 6, "humidity"),
             ("lis2dh", 0x19, 0x0F, 6, "accel"), ("lsm6dso", 0x6A, 0x0F, 12, "imu"),
             ("tmp117", 0x48, 0x0F, 2, "temperature"), ("veml7700", 0x10, 0x07, 2, "light"),
             ("ina219", 0x40, 0x00, 2, "supply_current"), ("max17048", 0x36, 0x08, 4, "fuel_gauge"),
             ("mmc5983", 0x30, 0x2F, 7, "magnetometer"), ("sgp41", 0x59, 0x36, 6, "voc"),
             ("ds3231", 0x68, 0x0F, 7, "rtc")]
    for name, addr, who, width, what in parts:
        sensors += fill("""
/* ---- @name@: @what@ ---------------------------------------------- */
#define @NAME@_ADDR        @addr@
#define @NAME@_REG_ID      @who@
#define @NAME@_FRAME_LEN   @width@u

static uint8_t @name@_frame[@NAME@_FRAME_LEN];
static uint32_t @name@_fail_count;

int @name@_probe(void)
{
    uint8_t id = 0;
    for (int attempt = 0; attempt < I2C_RETRY_LIMIT; attempt++) {
        if (i2c_read_reg(@NAME@_ADDR, @NAME@_REG_ID, &id, 1) == 0) {
            LOG_INFO("@name@ id=0x%02x", id);
            return 0;
        }
        delay_ms(2);
    }
    LOG_WARN("@name@ not responding");
    return -1;
}

int @name@_sample(sensor_record_t *rec)
{
    if (i2c_read_reg(@NAME@_ADDR, 0x01, @name@_frame, @NAME@_FRAME_LEN) != 0) {
        @name@_fail_count++;
        return -1;
    }
    rec->channel = CH_@WHAT@;
    rec->timestamp_ms = millis();
    rec->length = @NAME@_FRAME_LEN;
    for (uint32_t i = 0; i < @NAME@_FRAME_LEN; i++) {
        rec->payload[i] = @name@_frame[i];
    }
    return 0;
}
""", name=name, NAME=name.upper(), what=what, WHAT=what.upper(), addr="0x%02X" % addr,
                        who="0x%02X" % who, width=width)

    size = int(re.search(r"#else.*?GNSS_RX_BUF_SIZE\s+(\d+)u", board, re.S).group(1))
    head, used = 0, set()
    for _ in range(10 * size):
        used.add(head)
        head = (head + 1) & (size - 1)
    assert "RINGBUF_DEFINE(rb_gnss, GNSS_RX_BUF_SIZE)" in uart and "#define BOARD_REV            3" in board
    prompt = ask("Since we moved to the current board revision, NMEA sentences from the satellite receiver arrive with "
                 "chunks missing whenever the main loop is briefly busy, although the buffer should have plenty of room. "
                 "The firmware is in board_config.h, uart.c and sensors.c. Find the root cause. Give: the name of the "
                 "preprocessor macro whose value is at fault (macro), that value on the board we build for (value, integer), "
                 "and how many distinct byte positions of that receive buffer can ever be written (usable_slots, integer; "
                 "count positions touched, not queue capacity).",
                 ["macro", "value", "usable_slots"])
    return ({"board_config.h": board, "uart.c": uart, "sensors.c": sensors}, prompt,
            {"macro": "GNSS_RX_BUF_SIZE", "value": size, "usable_slots": len(used)})


# ---------------------------------------------------------------- 2. C# game
def task_game_cs():
    rng = random.Random(202)
    combat = """using System;
using System.Collections.Generic;

namespace Hollowmere.Combat
{
    public enum Element { Physical, Fire, Frost, Storm, Venom }
    public enum Status { None, Soaked, Burning, Chilled, Marked, Sundered }

    public sealed class Attack
    {
        public Hero Attacker;
        public Weapon Weapon;
        public Monster Target;
        public bool Critical;
        public HashSet<Status> TargetStatuses = new HashSet<Status>();
    }

    public static class DamageSystem
    {
        public const float BaseCritMultiplier = 1.5f;

        /// <summary>Resolves one hit and returns the damage to subtract from the target.</summary>
        public static int Resolve(Attack a)
        {
            float dmg = a.Weapon.BaseDamage + a.Weapon.PerLevel * a.Attacker.Level;
            dmg += a.Attacker.ClassBonus(a.Weapon);

            Element element = a.Weapon.Element;
            if (a.Critical)
            {
                float crit = BaseCritMultiplier + a.Weapon.CritBonus;
                dmg *= crit;
            }

            dmg = (float)Math.Floor(dmg);

            int armor = a.Target.Armor;
            if (a.TargetStatuses.Contains(Status.Sundered))
                armor /= 2;
            armor = Math.Max(0, armor - a.Weapon.ArmorPierce);
            dmg = Math.Max(1f, dmg - armor);

            dmg *= Affinity(element, a.Target, a.TargetStatuses);

            if (a.TargetStatuses.Contains(Status.Marked))
                dmg += 10f;

            return (int)Math.Floor(dmg);
        }

        private static float Affinity(Element element, Monster target, HashSet<Status> statuses)
        {
            float mult = 1.0f;
            if (target.Weakness == element) mult = 1.5f;
            if (target.Resistance == element) mult = 0.5f;

            // Wet targets conduct.
            if (element == Element.Storm && statuses.Contains(Status.Soaked)) mult *= 2.0f;
            if (element == Element.Fire && statuses.Contains(Status.Soaked)) mult *= 0.75f;
            return mult;
        }
    }

    public sealed partial class Hero
    {
        public string Name;
        public string Class;
        public int Level;

        public float ClassBonus(Weapon w)
        {
            switch (Class)
            {
                case "Ranger":
                    return w.Kind == "Bow" ? 2.0f * (Level / 3) : 0f;
                case "Warden":
                    return w.Kind == "Spear" ? 1.5f * Level : 0f;
                case "Duelist":
                    return w.Kind == "Blade" ? 12f : 0f;
                case "Arcanist":
                    return w.Kind == "Staff" ? Level : 0f;
                default:
                    return 0f;
            }
        }
    }
}
"""
    weapons = []
    prefixes = ["Ashen", "Gloam", "Thorn", "Cinder", "Mire", "Vigil", "Hollow", "Sable", "Briar", "Rime", "Dusk", "Iron"]
    kinds = ["Bow", "Spear", "Blade", "Staff"]
    elements = ["Physical", "Fire", "Frost", "Storm", "Venom"]
    for p in prefixes:
        for k in kinds:
            weapons.append((p + " " + {"Bow": "Longbow", "Spear": "Pike", "Blade": "Sabre", "Staff": "Rod"}[k], k,
                            rng.choice(elements), rng.randrange(18, 60), rng.choice([1.0, 1.5, 2.0, 2.5]),
                            rng.choice([0.0, 0.1, 0.25, 0.4]), rng.randrange(0, 12)))
    for row in (("Emberfall Longbow", "Bow", "Storm", 41, 2.5, 0.25, 7),
                ("Emberfall Shortbow", "Bow", "Fire", 33, 2.0, 0.4, 4),
                ("Emberfall Longbow (Legacy)", "Bow", "Fire", 48, 3.0, 0.5, 10)):
        weapons.insert(rng.randrange(len(weapons)), row)

    monsters = []
    for adj in ["Bog", "Crypt", "Ember", "Gale", "Thicket", "Salt", "Grave", "Glass"]:
        for noun in ["Stalker", "Brute", "Warden", "Shade"]:
            monsters.append((adj + " " + noun, rng.randrange(200, 900), rng.randrange(5, 45),
                             rng.choice(elements), rng.choice(elements)))
    for row in (("Frost Warden", 640, 38, "Storm", "Frost"), ("Frost Warden Elder", 1400, 55, "Fire", "Storm"),
                ("Frost Sentinel", 520, 20, "Fire", "Frost")):
        monsters.insert(rng.randrange(len(monsters)), row)

    catalog = """using System.Collections.Generic;

namespace Hollowmere.Combat
{
    public sealed class Weapon
    {
        public string Id, Name, Kind;
        public Element Element;
        public int BaseDamage, ArmorPierce;
        public float PerLevel, CritBonus;
        public bool Retired;
    }

    public sealed class Monster
    {
        public string Id, Name;
        public int MaxHp, Armor;
        public Element Weakness, Resistance;
    }

    public static class Catalog
    {
        public static readonly List<Weapon> Weapons = new List<Weapon>
        {
"""
    for name, kind, el, base, per, crit, pierce in weapons:
        wid = re.sub(r"[^a-z]+", "_", name.lower()).strip("_")
        catalog += fill("""            new Weapon
            {
                Id = "wpn_@id@", Name = "@name@", Kind = "@kind@",
                Element = Element.@el@, BaseDamage = @base@, PerLevel = @per@f,
                CritBonus = @crit@f, ArmorPierce = @pierce@, Retired = @retired@
            },
""", id=wid, name=name, kind=kind, el=el, base=base, per=per, crit=crit, pierce=pierce,
                        retired="true" if "Legacy" in name else "false")
    catalog += """        };

        public static readonly List<Monster> Monsters = new List<Monster>
        {
"""
    for name, hp, armor, weak, resist in monsters:
        catalog += fill("""            new Monster { Id = "mon_@id@", Name = "@name@", MaxHp = @hp@, Armor = @armor@,
                          Weakness = Element.@weak@, Resistance = Element.@resist@ },
""", id=name.lower().replace(" ", "_"), name=name, hp=hp, armor=armor, weak=weak, resist=resist)
    catalog += """        };
    }
}
"""
    level, base, per, critb, pierce, armor, hp = 14, 41, 2.5, 0.25, 7, 38, 640
    dmg = base + per * level + 2.0 * (level // 3)
    dmg = math.floor(dmg * (1.5 + critb))
    dmg = max(1, dmg - max(0, armor // 2 - pierce))
    dmg = math.floor(dmg * 1.5 * 2.0 + 10)
    assert 'Name = "Emberfall Longbow", Kind = "Bow",' in catalog and "Element.Storm, BaseDamage = 41" in catalog
    assert 'Name = "Frost Warden", MaxHp = 640, Armor = 38' in catalog
    prompt = ask("QA says a combat number looks wrong and I want to know what the code really does. Using DamageSystem.cs "
                 "and Catalog.cs: a level 14 Ranger shoots the Emberfall Longbow (the one still in the game) at a full-health "
                 "Frost Warden (the ordinary one). The shot is a critical, and the Warden is currently Soaked, Sundered and "
                 "Marked. How much damage does that single hit do (damage, integer), how much health does the Warden have left "
                 "(hp_left, integer), and which element is the hit (element, exactly as spelled in the enum)?",
                 ["damage", "hp_left", "element"])
    return ({"DamageSystem.cs": combat, "Catalog.cs": catalog}, prompt,
            {"damage": dmg, "hp_left": hp - dmg, "element": "Storm"})


# ---------------------------------------------------------------- 3. Fortran
def task_fortran():
    solver = """program heat1d
  use iso_fortran_env, only: dp => real64
  use diagnostics
  implicit none

  integer :: nx, output_every, n, step, nsteps
  real(dp) :: lx, t_end, cfl, t_left, t_right, dx, dt, alpha, t
  character(len=16) :: material
  real(dp), allocatable :: u(:), un(:)
  namelist /run/ nx, lx, t_end, material, t_left, t_right, output_every

  ! defaults, any of which the input deck may replace
  nx = 101
  lx = 1.0_dp
  t_end = 10.0_dp
  cfl = 0.8_dp
  material = 'steel'
  t_left = 0.0_dp
  t_right = 0.0_dp
  output_every = 100

  open(unit=10, file='run.nml', status='old', action='read')
  read(10, nml=run)
  close(10)

  select case (trim(material))
  case ('steel')
    alpha = 1.172e-5_dp
  case ('copper')
    alpha = 1.11e-4_dp
  case ('aluminium')
    alpha = 9.7e-5_dp
  case default
    error stop 'unknown material'
  end select

  allocate(u(nx), un(nx))
  dx = lx / real(nx - 1, dp)
  dt = cfl * dx**2 / (4.0_dp * alpha)
  nsteps = ceiling(t_end / dt)

  u = 300.0_dp
  u(1) = t_left
  u(nx) = t_right
  t = 0.0_dp

  do step = 1, nsteps
    un = u
    do n = 2, nx - 1
      u(n) = un(n) + alpha * dt / dx**2 * (un(n+1) - 2.0_dp*un(n) + un(n-1))
    end do
    t = t + dt
    if (mod(step, output_every) == 0) call report(step, t, u, dx)
  end do

  call report(nsteps, t, u, dx)
  write(*,'(a,es14.6)') 'stored thermal energy  ', thermal_energy(u, dx)
end program heat1d
"""
    quantities = [("thermal_energy", "u(i)", "rho_cp"), ("mean_temperature", "u(i)", "1.0_dp / ((size(u)-1) * dx)"),
                  ("square_norm", "u(i)**2", "1.0_dp"), ("entropy_measure", "log(max(u(i), tiny_t))", "rho_cp"),
                  ("first_moment", "u(i) * real(i-1, dp) * dx", "1.0_dp"),
                  ("second_moment", "u(i) * (real(i-1, dp) * dx)**2", "1.0_dp"),
                  ("excess_energy", "max(u(i) - ambient, 0.0_dp)", "rho_cp"),
                  ("deficit_energy", "max(ambient - u(i), 0.0_dp)", "rho_cp"),
                  ("absolute_area", "abs(u(i))", "1.0_dp"), ("radiative_proxy", "u(i)**4", "sigma_sb"),
                  ("exergy_proxy", "(u(i) - ambient)**2 / ambient", "rho_cp"),
                  ("arrhenius_dose", "exp(-activation / max(u(i), tiny_t))", "1.0_dp"),
                  ("cooling_load", "h_conv * (u(i) - ambient)", "1.0_dp"),
                  ("expansion_strain", "beta_exp * (u(i) - ambient)", "1.0_dp")]
    diag = """module diagnostics
  use iso_fortran_env, only: dp => real64
  implicit none
  private
  public :: report, thermal_energy, mean_temperature, square_norm

  real(dp), parameter :: rho_cp = 3.45e6_dp
  real(dp), parameter :: ambient = 293.15_dp
  real(dp), parameter :: tiny_t = 1.0e-12_dp
  real(dp), parameter :: sigma_sb = 5.670374e-8_dp
  real(dp), parameter :: activation = 5200.0_dp
  real(dp), parameter :: h_conv = 12.5_dp
  real(dp), parameter :: beta_exp = 1.7e-5_dp

contains
"""
    for name, expr, scale in quantities:
        half = "(1/2)" if name == "thermal_energy" else "0.5_dp"
        diag += fill("""
  !> Trapezoidal-rule integral: @label@.
  function @name@(u, dx) result(total)
    real(dp), intent(in) :: u(:)
    real(dp), intent(in) :: dx
    real(dp) :: total, weight, value
    integer :: i

    total = 0.0_dp
    do i = 1, size(u)
      value = @expr@
      weight = 1.0_dp
      if (i == 1 .or. i == size(u)) weight = @half@
      total = total + weight * value
    end do
    total = total * dx * (@scale@)
  end function @name@
""", label=name.replace("_", " "), name=name, expr=expr, half=half, scale=scale)
    for name, expr, scale in quantities:
        previous = re.sub(r"\bu\(i\)", "u(i-1)", expr).replace("real(i-1, dp)", "real(i-2, dp)")
        diag += fill("""
  !> Running integral of the @label@ from the left end, for profile plots.
  subroutine cumulative_@name@(u, dx, profile)
    real(dp), intent(in)  :: u(:)
    real(dp), intent(in)  :: dx
    real(dp), intent(out) :: profile(size(u))
    integer :: i

    profile(1) = 0.0_dp
    do i = 2, size(u)
      profile(i) = profile(i-1) + 0.5_dp * dx * (@scale@) * &
                   ((@previous@) + (@expr@))
    end do
  end subroutine cumulative_@name@
""", label=name.replace("_", " "), name=name, expr=expr, previous=previous, scale=scale)
    diag += """
  subroutine report(step, t, u, dx)
    integer, intent(in) :: step
    real(dp), intent(in) :: t, u(:), dx

    write(*,'(a,i8,a,f10.3)') 'step ', step, '  time ', t
"""
    for name, _, _ in quantities[1:]:
        diag += "    write(*,'(a,es14.6)') '  %-20s', %s(u, dx)\n" % (name, name)
    diag += """  end subroutine report

end module diagnostics
"""
    nml = """! copper bar, both ends held hot
&run
  nx = 81
  lx = 0.4
  t_end = 47.0
  material = 'copper'
  t_left = 450.0
  t_right = 450.0
  output_every = 250
/
"""
    ratio = 47.0 / (0.8 * (0.4 / 80) ** 2 / (4 * 1.11e-4))
    assert abs(ratio - round(ratio)) > 0.05
    bad = line_of(diag, "weight = (1/2)")
    prompt = ask("The stored energy our bar simulation prints at the end comes out a bit lower than the hand calculation, and "
                 "the gap shrinks when we refine the mesh. Sources are heat1d.f90 and diagnostics.f90, the input deck is "
                 "run.nml. Tell me the function containing the defect (function, its name), the line number in "
                 "diagnostics.f90 of the faulty statement (line, integer, 1-based), and how many time steps this input deck "
                 "makes the program take (time_steps, integer).",
                 ["function", "line", "time_steps"])
    return ({"heat1d.f90": solver, "diagnostics.f90": diag, "run.nml": nml}, prompt,
            {"function": "thermal_energy", "line": bad, "time_steps": math.ceil(ratio)})


# ---------------------------------------------------------------- 4. Kotlin / R8 config
def task_android_config():
    gradle = """plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.trailpack.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.trailpack.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 4120
        versionName = "4.12.0"
    }

    flavorDimensions += "store"
    productFlavors {
        create("play") {
            dimension = "store"
            versionCode = 14120
        }
        create("fdroid") {
            dimension = "store"
            applicationIdSuffix = ".foss"
            versionCode = 24120
        }
    }

    buildTypes {
        getByName("debug") {
            isMinifyEnabled = false
            applicationIdSuffix = ".debug"
        }
        create("qa") {
            initWith(getByName("debug"))
            isMinifyEnabled = false
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
}

dependencies {
    implementation("com.google.code.gson:gson:2.11.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("androidx.work:work-runtime-ktx:2.9.1")
    implementation("androidx.room:room-runtime:2.6.1")
}
"""
    rules = """# TrailPack R8 rules

-keepattributes Signature, *Annotation*, InnerClasses, EnclosingMethod
-keepattributes SourceFile,LineNumberTable

# Gson reads these reflectively
-keep class com.trailpack.app.model.** { <fields>; <init>(...); }
-keep class com.trailpack.app.net.dto.** { <fields>; <init>(...); }

# Enum names are sent to the server
-keepclassmembers enum com.trailpack.app.** {
    public static **[] values();
    public static ** valueOf(java.lang.String);
}

-keep class * extends androidx.work.ListenableWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}

-dontwarn okhttp3.internal.platform.**
-dontwarn org.conscrypt.**
"""
    repo = """package com.trailpack.app.sync

import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.trailpack.app.model.*
import com.trailpack.app.net.dto.*
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException

private const val BASE = "https://api.trailpack.example/v4"
"""
    names = [("Trail", "model"), ("Waypoint", "model"), ("PackItem", "model"), ("TripPlan", "model"),
             ("Campsite", "model"), ("WeatherSlot", "net.dto"), ("PermitQuota", "net.dto"),
             ("RouteSegment", "net.dto"), ("HazardNotice", "sync.wire"), ("UserProfile", "net.dto"),
             ("OfflineTile", "model"), ("Review", "net.dto"), ("Hut", "model"), ("WaterSource", "model"),
             ("ShuttleStop", "net.dto"), ("GearList", "model")]
    fields = ["name: String", "updatedAt: Long", "latitude: Double", "longitude: Double", "elevationM: Int",
              "regionCode: String", "notes: String?", "distanceKm: Double", "isArchived: Boolean", "ownerId: String"]
    rng = random.Random(404)
    dtos = {"model": "package com.trailpack.app.model\n", "net.dto": "package com.trailpack.app.net.dto\n",
            "sync.wire": ""}
    wire = ""
    for name, pkg in names:
        chosen = ["id: String"] + rng.sample(fields, 5)
        decl = "\n/** Server representation of a %s. */\ndata class %sDto(\n" % (name, name)
        decl += "".join("    val %s,\n" % f for f in chosen) + ")\n"
        if pkg == "sync.wire":
            wire += decl
        else:
            dtos[pkg] += decl
        repo += fill("""
class @n@Repository(private val client: OkHttpClient, private val gson: Gson, private val dao: @n@Dao) {

    suspend fun refresh(since: Long): Int {
        val request = Request.Builder()
            .url("$BASE/@path@?since=$since")
            .header("Accept", "application/json")
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw IOException("@path@ failed: ${response.code}")
            val body = response.body?.string().orEmpty()
            val type = object : TypeToken<List<@n@Dto>>() {}.type
            val items: List<@n@Dto> = gson.fromJson(body, type) ?: emptyList()
            dao.upsert(items.map { it.toEntity() })
            return items.size
        }
    }

    suspend fun purgeOlderThan(cutoff: Long) {
        dao.deleteOlderThan(cutoff)
    }
}
""", n=name, path=name.lower() + "s")
    wire = "package com.trailpack.app.sync.wire\n" + wire
    repo = repo.replace("import com.trailpack.app.net.dto.*\n", "import com.trailpack.app.net.dto.*\nimport com.trailpack.app.sync.wire.*\n")
    crash = """--- Play Console crash cluster (top frame), last 7 days, release builds only ---
java.lang.ClassCastException: com.google.gson.internal.LinkedTreeMap cannot be cast to a4.c
    at u3.b.a(SourceFile:41)
    at u3.f.doWork(SourceFile:27)
    at androidx.work.CoroutineWorker$a.invokeSuspend(SourceFile:68)
Not reproducible on debug or qa builds.
"""
    files = {"build.gradle.kts": gradle + "\n// Latest crash report attached by support:\n/*\n" + crash + "*/\n",
             "proguard-rules.pro": rules,
             "SyncLayer.kt": "// Three source files concatenated by the export script.\n\n// ===== model/Dtos.kt =====\n"
                             + dtos["model"] + "\n// ===== net/dto/Dtos.kt =====\n" + dtos["net.dto"]
                             + "\n// ===== sync/wire/Dtos.kt =====\n" + wire
                             + "\n// ===== sync/Repositories.kt =====\n" + repo}
    broken = [n for n, p in names if p == "sync.wire"]
    assert broken == ["HazardNotice"] and "sync.wire" not in rules
    code = int(re.search(r'create\("play"\).*?versionCode = (\d+)', gradle, re.S).group(1))
    prompt = ask("Our Android app crashes during background sync, but only in the builds users actually get. build.gradle.kts "
                 "(with the crash report pasted at the bottom), proguard-rules.pro and SyncLayer.kt are attached. Work out "
                 "which class is being mangled. Give its fully qualified name including package (class), the only build type "
                 "that runs the code shrinker (build_type), and the versionCode carried by the Google Play variant "
                 "(play_version_code, integer).",
                 ["class", "build_type", "play_version_code"])
    return (files, prompt, {"class": "com.trailpack.app.sync.wire.HazardNoticeDto", "build_type": "release",
                            "play_version_code": code})


# ---------------------------------------------------------------- 5. Serial boot log
def task_serial_log():
    rng = random.Random(505)
    lines, t = [], 0
    version = "2.7.1"
    resets = {5: "WDT", 11: "BROWNOUT", 17: "WDT", 23: "SW", 29: "WDT", 34: "BROWNOUT", 41: "WDT", 47: "SW", 52: "BROWNOUT"}
    ota = {23: "2.8.0", 47: "2.8.1"}
    last = None
    codes = {"WDT": "rst:0x8 (TG1WDT_SYS_RESET)", "BROWNOUT": "rst:0xf (BROWNOUT_RST)",
             "SW": "rst:0xc (SW_CPU_RESET)"}
    tasks = ["gnss_task", "lora_tx", "flash_logger", "display_task", "ble_adv"]

    def emit(level, tag, msg):
        nonlocal t
        t += rng.randrange(20, 900)
        lines.append("%s (%d) %s: %s" % (level, t, tag, msg))

    def boot(reason):
        nonlocal t
        t = 0
        lines.append("")
        lines.append("ets Jul 29 2019 12:21:46")
        lines.append(reason + ",boot:0x13 (SPI_FAST_FLASH_BOOT)")
        emit("I", "boot", "app version %s, slot ota_%d" % (version, len([k for k in ota if k <= segment]) % 2))
        emit("I", "heap", "free %d bytes" % rng.randrange(180000, 210000))

    segment = 0
    boot("rst:0x1 (POWERON_RESET)")
    for segment in range(1, 56):
        for _ in range(rng.randrange(4, 9)):
            kind = rng.randrange(7)
            if kind == 0:
                emit("I", "gnss", "fix sats=%d hdop=%.1f" % (rng.randrange(5, 14), rng.uniform(0.7, 2.5)))
            elif kind == 1:
                emit("I", "lora", "uplink seq=%d rssi=%d" % (rng.randrange(1, 60000), -rng.randrange(70, 120)))
            elif kind == 2:
                emit("W", "i2c", "NACK from 0x44, retry %d/3 ok" % rng.randrange(1, 3))
            elif kind == 3:
                emit("I", "batt", "vbat=%.2fV soc=%d%%" % (rng.uniform(3.5, 4.1), rng.randrange(20, 99)))
            elif kind == 4:
                emit("W", "wdt", "task %s slow to feed (%d ms of 5000), recovered" % (rng.choice(tasks), rng.randrange(3000, 4800)))
            elif kind == 5:
                emit("I", "flash", "wrote page %d, wear=%d" % (rng.randrange(0, 4096), rng.randrange(3, 90)))
            else:
                emit("I", "ble", "adv interval %d ms" % rng.choice([100, 250, 1000]))
        if segment in ota:
            emit("I", "ota", "image %s verified, rebooting to apply" % ota[segment])
            version = ota[segment]
        if segment in resets:
            cause = resets[segment]
            if cause == "WDT":
                culprit = {5: "lora_tx", 17: "gnss_task", 29: "display_task", 41: "flash_logger"}[segment]
                emit("E", "task_wdt", "Task watchdog got triggered. The following tasks did not reset in time:")
                emit("E", "task_wdt", " - %s (CPU %d)" % (culprit, rng.randrange(2)))
                last = (version, culprit)
            elif cause == "BROWNOUT":
                lines.append("Brownout detector was triggered")
            else:
                emit("I", "sys", "restart requested by %s" % ("ota" if segment in ota else "console"))
            boot(codes[cause])
    log = "\n".join(lines) + "\n"
    wdt = log.count("TG1WDT_SYS_RESET")
    bo = log.count("(BROWNOUT_RST)")
    assert wdt == 4 and bo == 3 and last == ("2.8.0", "flash_logger")
    prompt = ask("serial.log is a week of UART capture from one field unit that keeps rebooting. How many reboots were caused "
                 "by the watchdog (watchdog_resets, integer), how many by the supply voltage dipping (brownouts, integer), and "
                 "for the most recent watchdog reboot, which firmware version was running when it hung "
                 "(version, like 1.2.3) and which task stopped checking in (task, exact name)?",
                 ["watchdog_resets", "brownouts", "version", "task"])
    return ({"serial.log": log}, prompt,
            {"watchdog_resets": wdt, "brownouts": bo, "version": last[0], "task": last[1]})


# ---------------------------------------------------------------- 6. HPC job log
def task_hpc_log():
    rng = random.Random(606)
    out = ["SLURM_JOB_ID=884213  partition=gpu-long  nodes=gn[041-044]",
           "mdrun: solvated lipid bilayer, 412,908 atoms, dt=2 fs, target 500000 steps",
           "energy drift guard: warn above 0.050 kJ/mol/ps/atom, abort after 3 consecutive violations", ""]
    err = []
    first_bad, consecutive, last_ckpt, abort_step = None, 0, None, None
    ecc = {"gn041": 0, "gn042": 0, "gn043": 0, "gn044": 0}
    base = dt.datetime(2026, 11, 3, 4, 0, 0)
    for k in range(1, 401):
        step = k * 1000
        stamp = (base + dt.timedelta(seconds=37 * k)).strftime("%H:%M:%S")
        drift = rng.uniform(0.004, 0.038)
        if k in (97, 98, 203):
            drift = rng.uniform(0.055, 0.07)
        if k >= 331:
            drift = 0.051 + (k - 331) * 0.02 + rng.uniform(0, 0.005)
        out.append("[%s] step %7d  T=%.1f K  P=%6.1f bar  Epot=%.5e  drift=%.4f  ns/day=%.1f"
                   % (stamp, step, rng.gauss(310, 0.8), rng.gauss(1, 40), -5.1e6 + rng.gauss(0, 3000), drift,
                      rng.uniform(84, 91)))
        if drift > 0.05:
            consecutive += 1
            out.append("[%s] WARNING drift limit exceeded (%d/3)" % (stamp, consecutive))
            if first_bad is None:
                first_bad = step
        else:
            consecutive = 0
        if rng.random() < 0.09 or (k > 300 and rng.random() < 0.15):
            node = rng.choices(["gn041", "gn042", "gn043", "gn044"], [2, 2, 7, 3])[0]
            count = rng.randrange(1, 4)
            ecc[node] += count
            err.append("%s %s kernel: EDAC GPU%d: %d correctable ECC error(s) on HBM, page retired=no"
                       % (stamp, node, rng.randrange(4), count))
        if rng.random() < 0.06:
            err.append("%s gn041 mdrun: UCX WARN retransmit on mlx5_0 (harmless)" % stamp)
        if consecutive == 3:
            abort_step = step
            out.append("[%s] FATAL drift guard tripped at step %d, terminating" % (stamp, step))
            break
        if k % 25 == 0:
            out.append("[%s] checkpoint state_%d.cpt written and verified" % (stamp, step))
            last_ckpt = step
    job = "\n".join(out) + "\n"
    errtext = "\n".join(err) + "\n"
    totals = {n: 0 for n in ecc}
    for node, count in re.findall(r"(gn\d+) kernel: EDAC GPU\d: (\d+)", errtext):
        totals[node] += int(count)
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    assert totals == ecc and ranked[0][1] > ranked[1][1]
    assert abort_step == 333000 and first_bad == 97000 and last_ckpt == 325000
    assert "state_325000.cpt written" in job
    prompt = ask("Last night's molecular dynamics run died. job.out is the solver output and job.err the node messages. "
                 "I need: the first step at which the energy drift went over the limit at all (first_violation_step, integer), "
                 "the step of the last good checkpoint I can restart from (restart_step, integer), the node that logged the "
                 "most corrected memory errors, summing the counts and not just the messages (worst_node, hostname), and that "
                 "node's total (worst_node_errors, integer).",
                 ["first_violation_step", "restart_step", "worst_node", "worst_node_errors"])
    return ({"job.out": job, "job.err": errtext}, prompt,
            {"first_violation_step": first_bad, "restart_step": last_ckpt, "worst_node": ranked[0][0],
             "worst_node_errors": ranked[0][1]})


# ---------------------------------------------------------------- 7. Cold chain CSV
def task_cold_chain():
    rng = random.Random(707)
    loggers = [("LG-2201", "PAL-07", 0.0, "active"), ("LG-2202", "PAL-12", 0.3, "active"),
               ("LG-2203", "PAL-19", -0.4, "active"), ("LG-2204", "PAL-23", 0.0, "active"),
               ("LG-2188", "PAL-31", 0.2, "withdrawn"), ("LG-2207", "PAL-31", 0.5, "active")]
    meta = "logger_id,pallet,calibration_offset_c,status,note\n"
    notes = {"LG-2188": "battery fault; replaced before departure and its data must be disregarded",
             "LG-2207": "replacement for LG-2188"}
    for lid, pallet, off, status in loggers:
        meta += "%s,%s,%+.1f,%s,%s\n" % (lid, pallet, off, status, notes.get(lid, ""))
    start = dt.datetime(2026, 10, 5, 6, 0)
    # (first sample, length) of warm episodes
    episodes = {"LG-2201": [(30, 7), (110, 5)], "LG-2202": [(60, 11), (140, 4)], "LG-2203": [(45, 19)],
                "LG-2204": [(20, 6), (50, 6), (80, 6), (150, 6)], "LG-2188": [(10, 60)], "LG-2207": [(95, 14)]}
    rows = []
    for i in range(190):
        stamp = (start + dt.timedelta(minutes=5 * i)).strftime("%Y-%m-%dT%H:%MZ")
        for lid, _, off, _ in loggers:
            true = rng.uniform(3.0, 6.8)
            if any(a <= i < a + n for a, n in episodes[lid]):
                true = rng.uniform(8.3, 10.9)
            rows.append("%s,%s,%.1f,%d,%s" % (stamp, lid, true - off, rng.randrange(61, 99),
                                             "open" if rng.random() < 0.02 else "closed"))
    readings = "timestamp,logger_id,raw_temp_c,battery_pct,door\n" + "\n".join(rows) + "\n"
    offs = {r["logger_id"]: (Decimal(r["calibration_offset_c"]), r["pallet"], r["status"])
            for r in csv.DictReader(io.StringIO(meta))}
    run, best, total = {}, {}, 0
    for r in csv.DictReader(io.StringIO(readings)):
        off, pallet, status = offs[r["logger_id"]]
        if status != "active":
            continue
        hot = Decimal(r["raw_temp_c"]) + off > Decimal("8.0")
        run[pallet] = run.get(pallet, 0) + 1 if hot else 0
        best[pallet] = max(best.get(pallet, 0), run[pallet])
        total += hot
    ranked = sorted(best.items(), key=lambda kv: -kv[1])
    assert ranked[0][1] > ranked[1][1] and ranked[0][0] == "PAL-19"
    prompt = ask("We have to file a temperature deviation report for the vaccine reefer. readings.csv holds the 5-minute "
                 "logger samples and loggers.csv says which unit sat on which pallet, with its calibration offset (add the "
                 "offset to the raw value). Ignore any unit that was withdrawn. A sample is out of range if the corrected "
                 "temperature is above 8.0 C. Which pallet had the longest unbroken out-of-range stretch (pallet, like "
                 "PAL-00), how long was it counting 5 minutes per consecutive sample (longest_minutes, integer), and how many "
                 "out-of-range samples were there across all valid units together (out_of_range_samples, integer)?",
                 ["pallet", "longest_minutes", "out_of_range_samples"])
    return ({"readings.csv": readings, "loggers.csv": meta}, prompt,
            {"pallet": ranked[0][0], "longest_minutes": 5 * ranked[0][1], "out_of_range_samples": total})


# ---------------------------------------------------------------- 8. Level JSON
def task_level_json():
    rng = random.Random(808)
    themes = ["Flooded", "Collapsed", "Silent", "Burning", "Frozen", "Overgrown", "Sunken", "Forgotten"]
    places = ["Archive", "Cistern", "Gallery", "Foundry", "Chapel", "Barracks"]
    levels = []
    for i in range(1, 15):
        cut = i in (4, 11)
        rooms = []
        for j in range(1, rng.randrange(5, 8)):
            rid = "L%02d-R%02d" % (i, j)
            enemies = [{"type": rng.choice(["rat", "skeleton", "cultist", "ooze", "wisp"]), "count": rng.randrange(1, 5)}
                       for _ in range(rng.randrange(0, 4))]
            chests = [{"id": "%s-C%d" % (rid, c), "gold": rng.randrange(5, 240), "locked": rng.random() < 0.3,
                       "mimic": rng.random() < 0.15} for c in range(rng.randrange(0, 3))]
            rooms.append({"id": rid, "name": "%s %s" % (rng.choice(themes), rng.choice(places)),
                          "enemies": enemies, "chests": chests})
        levels.append({"id": "L%02d" % i, "status": "cut" if cut else "shipping", "rooms": rooms})
    # one clearly most crowded shipping room, and a busier one in a cut level
    levels[8]["rooms"][2]["enemies"] = [{"type": "skeleton", "count": 9}, {"type": "cultist", "count": 8}]
    levels[3]["rooms"][1]["enemies"] = [{"type": "ooze", "count": 30}]
    text = json.dumps({"campaign": "The Drowned Library", "schema": 3, "levels": levels}, indent=1) + "\n"
    data = json.loads(text)
    live = [r for lv in data["levels"] if lv["status"] == "shipping" for r in lv["rooms"]]
    gold = sum(c["gold"] for r in live for c in r["chests"] if not c["mimic"])
    skel = sum(e["count"] for r in live for e in r["enemies"] if e["type"] == "skeleton")
    crowd = sorted(((sum(e["count"] for e in r["enemies"]), r["id"]) for r in live), reverse=True)
    assert crowd[0][0] > crowd[1][0]
    prompt = ask("campaign.json is the level data for our dungeon crawler. For the balance sheet, only count levels that are "
                 "actually going to ship. What is the total gold a player can collect from chests (mimic chests are monsters "
                 "in disguise and pay nothing; locked ones still count) (total_gold, integer), how many skeletons are placed "
                 "in total (skeletons, integer), and which room has the most enemies of all kinds combined "
                 "(busiest_room, room id)?",
                 ["total_gold", "skeletons", "busiest_room"])
    return ({"campaign.json": text}, prompt, {"total_gold": gold, "skeletons": skel, "busiest_room": crowd[0][1]})


# ---------------------------------------------------------------- 9. Travel policy
def task_travel_policy():
    rng = random.Random(909)
    countries = [("Germany", "Berlin", 34, 150), ("France", "Lyon", 40, 160), ("Norway", "Bergen", 58, 190),
                 ("Spain", "Bilbao", 32, 130), ("Italy", "Turin", 36, 140), ("Poland", "Gdansk", 28, 110),
                 ("Netherlands", "Eindhoven", 38, 155), ("Sweden", "Lund", 46, 165), ("Finland", "Oulu", 44, 150),
                 ("Portugal", "Porto", 30, 125), ("Austria", "Graz", 37, 140), ("Denmark", "Aarhus", 52, 180),
                 ("Czechia", "Brno", 29, 105), ("Ireland", "Cork", 45, 175), ("Belgium", "Ghent", 39, 150),
                 ("Switzerland", "Basel", 66, 220)]
    policy = """# Field Engineering Travel and Expense Policy

Version 6.0, effective 1 January 2026. Amendments issued later take precedence over this text.

## 1. Scope and principles

This policy covers employees and long-term contractors who travel to customer sites, plants, test tracks and conferences. Spend as you would your own money. Where this policy is silent, ask your line manager before committing funds, not afterwards.

## 2. Booking

Flights and rail are booked through the travel desk. Economy class applies to all flights under six hours. Rail is preferred over air for any journey that takes under five hours door to door. Personal loyalty points may be kept, but must never influence the choice of carrier or property. A booking made outside the travel desk is reimbursable only if the desk was closed and the departure was within 24 hours.

## 3. Lodging

Lodging is reimbursed at actual cost up to the nightly ceiling for the country (see the country schedules in section 8). City tax is reimbursed on top of the ceiling. Breakfast included in the room rate reduces the meal allowance for that day by 20 percent of the full daily rate.

## 4. Meal allowance

The meal allowance is a flat daily amount that needs no receipts. The day of departure and the day of return each earn 75 percent of the daily rate; full days in between earn 100 percent. Deductions for meals provided by others are taken from the full daily rate: breakfast 20 percent, lunch 40 percent, dinner 40 percent.

## 5. Ground transport

Public transport is reimbursed at cost. Taxis are reimbursed when public transport is not practical, between 22:00 and 06:00, or when carrying test equipment heavier than 10 kg. Private car use is paid at 0.30 EUR per kilometre. Parking is reimbursed with receipts; fines never are.

## 6. Approval

Claims up to 1,000 EUR are approved by the line manager. Claims above 1,000 EUR and up to 2,500 EUR are approved by the department head. Claims above 2,500 EUR need the finance controller.

## 7. Submission

Claims must be submitted within 30 calendar days of the return date. Late claims are paid only with written finance approval. Receipts are required for every item other than the meal allowance and mileage.

## 8. Country schedules
"""
    customs = ["Ask for an itemised folio at check-out; card slips alone are rejected.",
               "Contactless public transport tickets should be supported by a screenshot of the journey history.",
               "Service is normally included in restaurant bills, so tips are not claimable.",
               "Hotels near the site fill early in trade fair weeks; book at least three weeks ahead.",
               "Rail strikes occur occasionally; keep the carrier's cancellation notice if you switch to a car.",
               "Winter tyres may be compulsory for hire cars; confirm with the travel desk.",
               "Some sites require safety boots to be collected at the gate, which needs photo identification.",
               "Card payment is accepted almost everywhere, so cash advances are not issued."]
    for n, (country, city, meal, hotel) in enumerate(countries, 1):
        notes = rng.sample(customs, 3)
        policy += fill("""
### 8.@n@ @country@

Daily meal allowance: @meal@ EUR. Lodging ceiling: @hotel@ EUR per night.

Usual engineering destination: @city@. Travellers should plan arrival the evening before site induction and register the trip in the safety portal at least @days@ working days ahead. @a@ @b@ @c@ The local emergency number is 112, and the company assistance line remains the first call for medical or security incidents.
""", n=n, country=country, meal=meal, hotel=hotel, city=city, days=rng.randrange(2, 8), a=notes[0], b=notes[1], c=notes[2])
    policy += """
## 9. Disruption

When a flight is cancelled or a connection is missed, rebook through the travel desk. An unplanned night is reimbursed within the lodging ceiling of the country where you are stranded. Compensation paid by a carrier to the traveller belongs to the traveller and is not deducted from the claim.

## 10. Items never reimbursed

Alcohol bought outside a customer hospitality event, in-room films, personal clothing, gym fees, seat upgrades for comfort, and travel insurance bought privately.

## 11. Currency and payment

Expenses in another currency are converted at the rate shown on the card statement. Where cash was used, take the central bank reference rate for the day of purchase and note it on the claim. Corporate card transactions appear in the expense tool within three working days and must be matched to a receipt even though no money is owed to the traveller. Personal charges made on the corporate card by mistake must be declared in the same claim and are recovered through payroll.

## 12. Cash advances

An advance may be requested for trips longer than ten nights or to destinations where cards are not widely accepted. The advance is settled against the next claim. A second advance is not issued while an earlier one is open.

## 13. Test equipment and excess baggage

Engineers carrying instruments, spare boards or batteries must tell the travel desk when booking, because carriers limit lithium cells by watt-hour rating and may require the items in the cabin. Excess baggage fees for company equipment are reimbursed with a receipt. Customs documents for temporary export are prepared by the logistics team, who need at least ten working days of notice. Never describe company hardware as a personal item at a border.

## 14. Health, safety and working time

Do not drive after a flight that lands later than 23:00 if the onward journey exceeds one hour; take a taxi or stay near the airport. Travel outside normal working hours is compensated with time off in lieu as described in the working time agreement, not through the expense tool. Report any incident on a customer site to the safety officer on the same day, even where nobody was hurt.

## 15. Conferences

Registration fees are paid from the training budget and need the department head to agree in advance. Social events bundled into the registration are accepted. Separately ticketed excursions are personal costs. Speakers may claim the printing of one poster.

## 16. Combining business and private travel

A private extension is allowed if the line manager agrees before booking and the business fare is not increased. Lodging, meals and local transport during private days are not claimable, and those days earn no meal allowance. Companions travel entirely at their own cost.

## 17. Audit

Finance samples claims every quarter. Keep original paper receipts for twelve months after payment. A missing receipt may be replaced by a signed declaration once per claim, up to 25 EUR. Repeated or deliberate misstatement is handled under the disciplinary procedure.

## Appendix A: rates that applied in 2025 (kept for late claims only)

| Country | Meal EUR | Lodging EUR |
|---|---|---|
"""
    for country, _, meal, hotel in countries:
        policy += "| %s | %d | %d |\n" % (country, meal - 4, hotel - 15)
    memo = """# Finance memo FM-2026-07

Issued 1 September 2026. Applies to trips that depart on or after 1 October 2026.

1. Norway: the daily meal allowance rises to 64 EUR and the lodging ceiling to 205 EUR.
2. Denmark: the lodging ceiling rises to 195 EUR. The meal allowance is unchanged.
3. Mileage rises to 0.35 EUR per kilometre.
4. The submission window is shortened from 30 to 21 calendar days.
5. All other provisions, including approval limits, are unchanged.
"""
    meal, cap = 64, 205
    nights = [228, 228, 228, 228]
    lodging = sum(min(n, cap) for n in nights)
    tax = 4 * 6
    meals = Decimal(meal) * (Decimal("0.75") * 2 + 3) - Decimal(meal) * Decimal("0.2") * 4 - Decimal(meal) * Decimal("0.4")
    car = Decimal("0.35") * 120
    total = Decimal(lodging + tax) + meals + car + 62
    total_int = int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    assert 1000 < total < 2500 and abs(total - total_int) < Decimal("0.45")
    deadline = (dt.date(2026, 11, 13) + dt.timedelta(days=21)).isoformat()
    assert "64 EUR" in memo and "205 EUR" in memo and "### 8.3 Norway" in policy
    prompt = ask("Please work out my expense claim from travel_policy.md and finance_memo.md. I flew to Bergen on Monday "
                 "9 November 2026 and came home on Friday 13 November 2026. Four hotel nights at 228 EUR each plus 6 EUR city "
                 "tax per night, breakfast included every night (so it covers the mornings of the 10th to the 13th). The "
                 "customer bought me lunch on Wednesday. I drove my own car 120 km in total for the airport runs and paid "
                 "62 EUR parking. Flights were booked and paid by the travel desk. Give the total reimbursable to me "
                 "(total_eur, integer, rounded to the nearest euro), who has to approve it (approver: one of \"line manager\", "
                 "\"department head\", \"finance controller\"), and the last date I can submit (deadline, YYYY-MM-DD).",
                 ["total_eur", "approver", "deadline"])
    return ({"travel_policy.md": policy, "finance_memo.md": memo}, prompt,
            {"total_eur": total_int, "approver": "department head", "deadline": deadline})


# ---------------------------------------------------------------- 10. HPC usage policy
def task_cluster_policy():
    rng = random.Random(1010)
    partitions = [("short", 4, 1.0, 40, 64, 0), ("standard", 48, 1.0, 120, 64, 0), ("long", 168, 1.2, 20, 64, 0),
                  ("highmem", 72, 2.0, 8, 96, 0), ("gpu", 48, 1.0, 16, 48, 4), ("gpu-preempt", 24, 0.5, 16, 48, 4),
                  ("debug", 1, 0.0, 2, 64, 0), ("viz", 8, 1.5, 4, 32, 1)]
    mem = {"short": 256, "standard": 256, "long": 256, "highmem": 1536, "gpu": 384, "gpu-preempt": 384,
           "debug": 256, "viz": 192}
    doc = """# Research Computing Cluster: Usage Policy and User Guide

Revision 9. Where the change log at the end differs from the body, the change log is newer and wins.

## 1. Accounts and allocations

Every project receives a yearly allocation of core-hours. Accounts are personal; sharing keys or passwords leads to suspension. A principal investigator may add or remove members at any time through the portal. Unused allocation expires on 31 December and is not carried over.

## 2. Charging

A job is charged for what it reserves, not for what it uses: nodes x cores per node x wall-clock hours actually elapsed x the partition's charge factor. Jobs are allocated whole nodes. On GPU partitions each GPU reserved additionally costs 8 core-hours per hour, also multiplied by the charge factor. Jobs that fail because of a hardware fault are refunded on request.

## 3. Partitions
"""
    traits = ["Array jobs are accepted up to 1000 elements.", "Fair-share priority decays with a half-life of two weeks.",
              "Interactive sessions are permitted but count against the same limits.",
              "Jobs that idle for more than 30 minutes may be cancelled by the operators.",
              "Backfill scheduling favours jobs with accurate wall-time requests.",
              "Dependencies between jobs are honoured across partitions.",
              "Node-local scratch is wiped as soon as the job ends."]
    for name, hours, factor, nodes, cores, gpus in partitions:
        picks = rng.sample(traits, 4)
        doc += fill("""
### Partition `@name@`

- Maximum wall time: @hours@ hours
- Charge factor: @factor@
- Nodes available: @nodes@
- Cores per node: @cores@
- Memory per node: @mem@ GB
- GPUs per node: @gpus@

Submit with `#SBATCH --partition=@name@`. @text@ Request only the nodes your code can use: scaling tests on the debug partition are strongly encouraged before large submissions, and support staff will help you read the results.
""", name=name, hours=hours, factor=factor, nodes=nodes, cores=cores, mem=mem[name], gpus=gpus, text=" ".join(picks))
    doc += "\n## 4. Storage\n\n| Area | Quota | Backed up | Files removed after |\n|---|---|---|---|\n"
    doc += "| /home | 50 GB | nightly | never |\n| /project | 5 TB | weekly | project end + 180 days |\n"
    doc += "| /scratch | 20 TB | no | 60 days without access |\n| /tmp on nodes | 800 GB | no | job end |\n\n## 5. Software modules\n"
    tools = ["gromacs", "lammps", "openfoam", "quantum-espresso", "cp2k", "paraview", "python", "julia", "r", "netcdf",
             "hdf5", "fftw", "petsc", "cuda", "openmpi", "intel-oneapi", "nwchem", "vasp", "amber", "wrf"]
    for tool in tools:
        v = "%d.%d" % (rng.randrange(2, 12), rng.randrange(0, 9))
        doc += fill("""
### @tool@

Load with `module load @tool@/@v@`. The previous release stays installed for six months for reproducibility. Record the output of `module list` in your job script so that results can be traced to a toolchain. Report build problems to the support queue with the full error text and the job identifier.
""", tool=tool, v=v)
    doc += """
## Frequently asked questions

### Why is my job still pending?

The scheduler shows a reason code next to each pending job. `Priority` means other projects are ahead of yours in the fair-share order. `Resources` means your job is next but the nodes are busy. `AssocGrpCPUMinutesLimit` means the project has too little allocation left to cover the requested wall time; reduce the request or ask the principal investigator to apply for a top-up. Asking for the shortest realistic wall time usually helps a job start sooner.

### How do I check what a job used?

Run `sacct -j <jobid> --format=JobID,Elapsed,MaxRSS,AllocCPUS,State` after the job ends. MaxRSS is reported per task, so multiply by the number of tasks on a node before comparing it with the memory of that node. If a job was killed with the state `OUT_OF_MEMORY`, the peak may be higher than the last sample shows.

### Can I run services on the login nodes?

No. Login nodes are for editing, compiling small programs and submitting jobs. Processes using more than one core for longer than ten minutes are stopped automatically. Databases, notebooks and licence servers belong in a batch job or on the virtual machine service run by the infrastructure team.

### How do I move large data sets in and out?

Use the dedicated transfer nodes with rsync or Globus. Pack directories containing many small files into an archive first, because the parallel file system handles a few large files far better than millions of tiny ones. Verify checksums on arrival and only then delete the source copy.

### Who fixes a broken environment?

If a module that used to work now fails, send the job script, the job identifier and the output of `module list` to the support queue. For personal Python or R environments, recreate them from the lock file; support staff do not repair hand-modified environments, but they are glad to help you write a reproducible specification.

## Data protection and acceptable use

Personal data may only be processed on the cluster after the data protection officer has approved the project. Health records and other special categories are not permitted on the shared file systems at all. Commercial work needs a separate agreement. Publications that relied on the cluster should carry the acknowledgement text shown in the portal, which helps to secure funding for the next hardware refresh. Security incidents, including a lost laptop that held a private key, must be reported within one working day so that the key can be revoked.

## Maintenance windows

Scheduled maintenance takes place on the first Tuesday of every second month from 08:00 to 18:00. Jobs whose requested wall time would overlap a window stay pending until it is over. Emergency maintenance is announced on the status page and by mail to all account holders. Running jobs are not checkpointed by the system, so long simulations should write their own restart files at regular intervals.
"""
    doc += """
## 6. Change log (newest first)

- 2026-11-01: /scratch files are now removed after 30 days without access (was 60).
- 2026-09-15: the `highmem` charge factor is lowered from 2.0 to 1.6.
- 2026-07-02: the `long` partition wall-time limit is lowered from 168 to 120 hours.
- 2026-03-10: the per-GPU surcharge stays at 8 core-hours; `gpu-preempt` jobs may now be requeued automatically.
"""
    # 600 GB per node rules out every partition except highmem
    assert [p for p in mem if mem[p] >= 600] == ["highmem"]
    hours, nodes = 50, 3
    charge = int(Decimal(nodes * 96 * hours) * Decimal("1.6"))
    assert "lowered from 2.0 to 1.6" in doc and "after 30 days" in doc and "Cores per node: 96" in doc
    prompt = ask("It is December 2026 and I am planning a genome assembly. It needs about 600 GB of RAM on each of 3 nodes "
                 "and will run for 50 hours. Going by cluster_guide.md, which partition can take it (partition, its name), "
                 "how many core-hours will my allocation be billed (core_hours, integer), and if I leave the outputs on "
                 "scratch and never touch them again, after how many days do they get deleted (scratch_days, integer)?",
                 ["partition", "core_hours", "scratch_days"])
    return ({"cluster_guide.md": doc}, prompt, {"partition": "highmem", "core_hours": charge, "scratch_days": 30})


TASKS = [
    ("01-gnss-ringbuffer-c", task_firmware_c),
    ("02-combat-trace-csharp", task_game_cs),
    ("03-heat-solver-fortran", task_fortran),
    ("04-r8-release-crash-kotlin", task_android_config),
    ("05-reboot-serial-log", task_serial_log),
    ("06-md-run-job-logs", task_hpc_log),
    ("07-cold-chain-csv", task_cold_chain),
    ("08-dungeon-level-json", task_level_json),
    ("09-travel-expense-policy", task_travel_policy),
    ("10-cluster-usage-guide", task_cluster_policy),
]


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python make_tasks.py OUT")
    out = Path(sys.argv[1])
    for task_id, build in TASKS:
        files, prompt, expect = build()
        folder = out / task_id / "files"
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (folder / name).write_text(content, encoding="utf-8", newline="\n")
        task = {"prompt": prompt, "expect": expect}
        (folder.parent / "task.json").write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")

        total = sum(len((folder / n).read_text(encoding="utf-8")) for n in files)
        assert 1 <= len(files) <= 3, task_id
        assert 15000 <= total <= 60000, (task_id, total)
        assert 2 <= len(expect) <= 5, task_id
        assert all(isinstance(v, (str, int)) for v in expect.values()), task_id
        assert all(n in prompt for n in files), task_id
        assert prompt.endswith("keys: " + ", ".join(expect) + "."), task_id
        print(task_id, total)


if __name__ == "__main__":
    main()
