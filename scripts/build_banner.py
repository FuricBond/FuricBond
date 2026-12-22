"""Build the animated profile banner from the real GitHub contribution calendar.

Reads the calendar from the GitHub GraphQL API (token from GITHUB_TOKEN) and writes
assets/banner.svg (desktop) and assets/banner-phone.svg. Standard library only.
If anything fails, it exits with an error and leaves the existing images untouched.

    python scripts/build_banner.py                 # fetch and write both banners
    python scripts/build_banner.py --input x.json  # build from a saved API response
"""

import argparse
import datetime as dt
import json
import math
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
LOGIN = "FuricBond"
NAME = "Vidal Deo"
ROLES = "ML Engineer / MLOps Builder / Full-stack Dev"
GREETING = "hello_world, i'm"
TOTAL_LABEL = "contributions in the last year"
API_URL = "https://api.github.com/graphql"

# --- palette (matches the portfolio) -------------------------------------------
BG = "#07060B"
PANEL = "#0D0B14"
TEXT = "#ECEAF5"
ACCENT = "#A07BFF"
BORDER = "#39334F"  # 1.6:1 on GitHub dark, so the card edge stays visible
# contribution levels: near-background up to the accent, mixed from PANEL to ACCENT
# in equal OKLCH lightness steps, one hue; tests/test_build_banner.py checks this
LEVEL_FILL = ("#1C1A26", "#3A2E5C", "#5A4690", "#7D60C6", ACCENT)
LABEL_OPACITY = ".66"  # small mono labels: 7.4:1 on BG
LIT = "#D6C6FF"  # a landed square: a lighter tint of the same violet

# robot neutrals, derived from TEXT and PANEL (not extra accents)
SHELL = TEXT
SHELL_SHADE = "#C4BFD6"
LIMB = "#8E88A6"
SCREEN = PANEL

QUERY = (
    "query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{"
    "totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}"
)
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


# --- data ----------------------------------------------------------------------
@dataclass(frozen=True)
class Day:
    date: str
    count: int
    level: int


@dataclass(frozen=True)
class Calendar:
    total: int
    days: tuple


class FetchError(Exception):
    """The calendar could not be fetched or was empty or malformed."""


def fetch_calendar(login: str, token: str, opener=urllib.request.urlopen) -> dict:
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "Authorization": f"bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "profile-banner-builder",
    })
    try:
        with opener(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FetchError(f"request to the GitHub API failed: {e}") from e
    if not isinstance(payload, dict) or payload.get("errors") or not payload.get("data"):
        msg = payload.get("errors") if isinstance(payload, dict) else payload
        raise FetchError(f"the GitHub API returned an error: {msg}")
    parse_calendar(payload)  # validate before handing it on
    return payload


def parse_calendar(payload: dict) -> Calendar:
    try:
        cal = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        total = int(cal["totalContributions"])
        days = [Day(d["date"], int(d["contributionCount"]), LEVELS[d["contributionLevel"]])
                for w in cal["weeks"] for d in w["contributionDays"]]
    except (KeyError, TypeError, ValueError) as e:
        raise FetchError(f"unexpected calendar data: {e!r}") from e
    if not days:
        raise FetchError("the calendar has no days")
    return Calendar(total, tuple(sorted(days, key=lambda d: d.date)))


def grid_window(days, weeks: int) -> list:
    """The last `weeks` Sunday-start columns, 7 rows each; None where there is no day."""
    last = dt.date.fromisoformat(days[-1].date)
    last_sunday = last - dt.timedelta(days=(last.weekday() + 1) % 7)
    start = last_sunday - dt.timedelta(weeks=weeks - 1)
    by_date = {d.date: d for d in days}
    return [[by_date.get((start + dt.timedelta(days=7 * w + r)).isoformat()) for r in range(7)]
            for w in range(weeks)]


def pick_landings(columns, count: int = 10) -> list:
    """(col, row) of up to `count` active days, oldest to newest, spread evenly,
    always ending on the latest active day."""
    active = [(c, r) for c, col in enumerate(columns) for r, d in enumerate(col) if d is not None and d.count > 0]
    n = min(len(active), count)
    if n == 0:
        return []
    if n == 1:
        return [active[-1]]
    return [active[int(k * (len(active) - 1) / (n - 1) + 0.5)] for k in range(n)]


# --- small helpers -------------------------------------------------------------
def n(v: float) -> str:
    """Stable, compact number formatting (2 decimals at most)."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Type:
    """Text as outlined glyphs: one <path> per glyph in <defs>, placed with <use>."""

    def __init__(self, data: dict):
        self.fonts = data["fonts"]
        self.ids = {}

    def _advances(self, face: str, text: str, tracking: float):
        f = self.fonts[face]
        out, pos = [], 0.0
        for i, ch in enumerate(text):
            g = f["glyphs"][ch]
            out.append((ch, pos))
            pos += g["adv"] + tracking * f["upm"]
            if i + 1 < len(text):
                pos += f["kern"].get(ch + text[i + 1], 0)
        return out, pos - (tracking * f["upm"] if text else 0)

    def width(self, face: str, text: str, size: float, tracking: float = 0.0) -> float:
        return self._advances(face, text, tracking)[1] * size / self.fonts[face]["upm"]

    def run(self, face, text, x, y, size, fill, opacity=None, anchor="start", tracking=0.0) -> str:
        f = self.fonts[face]
        placed, total = self._advances(face, text, tracking)
        if anchor == "end":
            x -= total * size / f["upm"]
        uses = []
        for ch, pos in placed:
            if not f["glyphs"][ch]["d"]:
                continue
            key = (face, ch)
            if key not in self.ids:
                self.ids[key] = f"g{len(self.ids)}"
            uses.append(f'<use href="#{self.ids[key]}" x="{n(pos)}"/>')
        s = size / f["upm"]
        op = f' opacity="{opacity}"' if opacity is not None else ""
        return (f'<g transform="translate({n(x)} {n(y)}) scale({s:.5f} {-s:.5f})" fill="{fill}"{op}>'
                + "".join(uses) + "</g>")

    def defs(self) -> str:
        return "".join(f'<path id="{gid}" d="{self.fonts[face]["glyphs"][ch]["d"]}"/>'
                       for (face, ch), gid in self.ids.items())


# --- robot ---------------------------------------------------------------------
ROBOT_H = 52  # units from feet to the top of the antenna light
EYE_Y = -31.75


def robot_parts() -> str:
    """The robot in its own coordinates: feet centre at (0, 0), y grows downward.

    About 40 units wide and 52 tall. Class names are animation hooks:
    rb-legs (tuck in the air), rb-light (antenna), rb-look / rb-blink / rb-eyes (eyes).
    """
    e = EYE_Y
    return (
        # legs and feet
        '<g class="rb-legs">'
        f'<g fill="{BG}" stroke="{BG}" stroke-width="3" stroke-linejoin="round">'
        '<rect x="-8" y="-9" width="5" height="8" rx="2.5"/><rect x="3" y="-9" width="5" height="8" rx="2.5"/>'
        '<rect x="-10.5" y="-3" width="8.5" height="3" rx="1.5"/><rect x="2" y="-3" width="8.5" height="3" rx="1.5"/></g>'
        f'<rect x="-8" y="-9" width="5" height="8" rx="2.5" fill="{LIMB}"/>'
        f'<rect x="3" y="-9" width="5" height="8" rx="2.5" fill="{LIMB}"/>'
        f'<rect x="-10.5" y="-3" width="8.5" height="3" rx="1.5" fill="{SHELL_SHADE}"/>'
        f'<rect x="2" y="-3" width="8.5" height="3" rx="1.5" fill="{SHELL_SHADE}"/>'
        "</g>"
        # outline of the body, head, antenna and bow tie
        f'<g fill="{BG}" stroke="{BG}" stroke-width="3" stroke-linejoin="round">'
        '<rect x="-10" y="-20" width="20" height="13" rx="5.5"/><rect x="-15.5" y="-43" width="31" height="23" rx="8"/>'
        '<path d="M0 -42v-6" stroke-width="4.8" stroke-linecap="round"/><circle cx="0" cy="-50" r="2.8"/>'
        '<path d="M0 -20L-8 -24Q-9.4 -20 -8 -16ZM0 -20L8 -24Q9.4 -20 8 -16Z" stroke-width="4"/></g>'
        # body with a soft lower shade
        f'<rect x="-10" y="-20" width="20" height="13" rx="5.5" fill="{SHELL}"/>'
        f'<path d="M-10 -12.5h20a5.5 5.5 0 0 1-5.5 5.5h-9a5.5 5.5 0 0 1-5.5-5.5z" fill="{SHELL_SHADE}"/>'
        # antenna with a glowing light
        f'<path d="M0 -42v-6" stroke="{LIMB}" stroke-width="1.8" stroke-linecap="round"/>'
        '<g class="rb-light">'
        f'<circle cx="0" cy="-50" r="4.2" fill="{ACCENT}" opacity=".45" filter="url(#rb-glow)"/>'
        f'<circle cx="0" cy="-50" r="2.8" fill="{ACCENT}"/>'
        "</g>"
        # head: shell, a shade that follows the rounded bottom, screen
        f'<rect x="-15.5" y="-43" width="31" height="23" rx="8" fill="{SHELL}"/>'
        f'<path d="M-15.25 -26H15.25A8 8 0 0 1 7.5 -20H-7.5A8 8 0 0 1 -15.25 -26Z" fill="{SHELL_SHADE}"/>'
        f'<rect x="-12" y="-39.5" width="24" height="15.5" rx="5" fill="{SCREEN}"/>'
        # eyes, drawn around their own centre so they can look, blink and dim
        f'<g transform="translate(0 {e})"><g class="rb-look"><g class="rb-blink"><g class="rb-eyes">'
        f'<g fill="{ACCENT}" opacity=".7" filter="url(#rb-glow)">'
        '<rect x="-7.5" y="-4.25" width="5" height="8.5" rx="2.5"/><rect x="2.5" y="-4.25" width="5" height="8.5" rx="2.5"/>'
        "</g>"
        f'<rect x="-7" y="-3.75" width="4" height="7.5" rx="2" fill="{ACCENT}"/>'
        f'<rect x="3" y="-3.75" width="4" height="7.5" rx="2" fill="{ACCENT}"/>'
        f'<rect x="-6.2" y="-2.85" width="1.3" height="2.2" rx=".65" fill="{TEXT}" opacity=".85"/>'
        f'<rect x="3.8" y="-2.85" width="1.3" height="2.2" rx=".65" fill="{TEXT}" opacity=".85"/>'
        "</g></g></g></g>"
        # bow tie on the neck
        f'<path d="M0 -20L-8 -24Q-9.4 -20 -8 -16Z" fill="{ACCENT}" stroke="{ACCENT}" stroke-width="1" stroke-linejoin="round"/>'
        f'<path d="M0 -20L8 -24Q9.4 -20 8 -16Z" fill="{ACCENT}" stroke="{ACCENT}" stroke-width="1" stroke-linejoin="round"/>'
        f'<rect x="-2.2" y="-22.2" width="4.4" height="4.4" rx="1.6" fill="{ACCENT}"/>'
        f'<rect x="-2.2" y="-22.2" width="4.4" height="4.4" rx="1.6" fill="{SCREEN}" opacity=".22"/>'
    )


ROBOT_DEFS = (
    '<filter id="rb-glow" x="-1" y="-1" width="3" height="3">'
    '<feGaussianBlur stdDeviation="1.4"/></filter>'
)

# pose -> (scale x, scale y, leg lift); used for previews
POSES = {
    "stand": (1.0, 1.0, 0.0),
    "crouch": (1.07, 0.88, 0.0),
    "air": (0.95, 1.06, 3.0),
    "land": (1.12, 0.85, 0.0),
}


def robot_svg(pose: str) -> str:
    """Static robot in one pose, for previews."""
    sx, sy, lift = POSES[pose]
    parts = robot_parts()
    if lift:
        parts = parts.replace('<g class="rb-legs">', f'<g class="rb-legs" transform="translate(0 -{lift})">', 1)
    return f'<g transform="scale({sx} {sy})">{parts}</g>'


# --- animation -----------------------------------------------------------------
LINEAR = "linear"
OUT_QUAD = "cubic-bezier(.33,.67,.67,1)"   # exact quadratic ease-out (rising)
IN_QUAD = "cubic-bezier(.33,0,.67,.33)"    # exact quadratic ease-in (falling)
SOFT = "cubic-bezier(.45,0,.55,1)"         # gentle in-out
SNAP = "cubic-bezier(.2,.8,.3,1)"          # quick out, soft settle
LOOK_FWD, LOOK_BACK = 1.3, -1.8


class Track:
    """One animated property as keyframes: (time, value, easing into the next key)."""

    def __init__(self, value):
        self.keys = [[0.0, value, LINEAR]]

    @property
    def value(self):
        return self.keys[-1][1]

    def to(self, t: float, value, ease: str = SOFT):
        last = self.keys[-1]
        if t <= last[0] + 1e-6:
            t = last[0] + 0.001
        last[2] = ease
        self.keys.append([t, value, LINEAR])

    def hold(self, t: float):
        if t > self.keys[-1][0] + 1e-6:
            self.to(t, self.value, LINEAR)

    def css(self, name: str, total: float, fmt) -> str:
        frames = []
        keys = self.keys + ([[total, self.value, LINEAR]] if self.keys[-1][0] < total - 1e-6 else [])
        for t, v, ease in keys:
            pct = f"{min(t, total) / total * 100:.3f}".rstrip("0").rstrip(".")
            tf = f";animation-timing-function:{ease}" if ease != LINEAR else ""
            frames.append(f"{pct}%{{{fmt(v)}{tf}}}")
        return f"@keyframes {name}{{{''.join(frames)}}}"


def tx(v):
    return f"transform:translateX({n(v)}px)"


def ty(v):
    return f"transform:translateY({n(v)}px)"


def sc(v):
    return f"transform:scale({n(v[0])},{n(v[1])})"


def rot(v):
    return f"transform:rotate({n(v)}deg)"


def op(v):
    return f"opacity:{n(v)}"


def scy(v):
    return f"transform:scaleY({n(v)})"


@dataclass(frozen=True)
class Layout:
    file: str
    w: int
    h: int
    weeks: int
    pad: float
    pitch: float
    gap: float
    grid_top: float
    robot_scale: float
    phone: bool


DESKTOP = Layout("banner.svg", 1200, 540, 26, 84, 40, 8, 236, 1.22, False)
PHONE = Layout("banner-phone.svg", 480, 578, 12, 28, 35.92, 7, 306, 1.22, True)


def header(lay: Layout, ty_: Type, total: int):
    """Header text and the 'ceiling' zones the robot must stay under: [(x0, x1, y)]."""
    x, parts = lay.pad, []
    if not lay.phone:
        right = lay.w - lay.pad
        num = f"{total:,}"
        parts.append(ty_.run("mono", ">", x, 62, 22, ACCENT))
        parts.append(ty_.run("mono", GREETING, x + ty_.width("mono", "> ", 22), 62, 22, TEXT, LABEL_OPACITY))
        parts.append(ty_.run("mono", TOTAL_LABEL, right, 62, 22, TEXT, LABEL_OPACITY, anchor="end"))
        parts.append(ty_.run("display-bold", NAME, x - 3, 134, 70, TEXT, tracking=-0.01))
        parts.append(ty_.run("display-bold", num, right, 134, 58, TEXT, anchor="end", tracking=-0.01))
        parts.append(ty_.run("display-medium", ROLES, x, 180, 28, TEXT, ".74"))
        left_w = max(ty_.width("display-bold", NAME, 70), ty_.width("display-medium", ROLES, 28))
        right_w = max(ty_.width("display-bold", num, 58), ty_.width("mono", TOTAL_LABEL, 22))
        zones = [(x - 30, x + left_w + 30, 188), (right - right_w - 30, right + 30, 142)]
    else:
        num = f"{total:,}"
        parts.append(ty_.run("mono", ">", x, 52, 22, ACCENT))
        parts.append(ty_.run("mono", GREETING, x + ty_.width("mono", "> ", 22), 52, 22, TEXT, LABEL_OPACITY))
        parts.append(ty_.run("display-bold", NAME, x - 2, 118, 64, TEXT, tracking=-0.01))
        first, second = ROLES.rsplit(" / ", 1)
        parts.append(ty_.run("display-medium", first + " /", x, 156, 26, TEXT, ".74"))
        parts.append(ty_.run("display-medium", second, x, 188, 26, TEXT, ".74"))
        parts.append(ty_.run("display-bold", num, x, 250, 44, TEXT, tracking=-0.01))
        lx = x + ty_.width("display-bold", num, 44, -0.01) + 14
        first_l, second_l = TOTAL_LABEL.split(" ", 1)
        parts.append(ty_.run("mono", first_l, lx, 230, 21, TEXT, LABEL_OPACITY))
        parts.append(ty_.run("mono", second_l, lx, 253, 21, TEXT, LABEL_OPACITY))
        zones = [(0, lay.w, 260)]
    return "".join(parts), zones


def ceiling_at(zones, x: float, half_w: float) -> float:
    c = 18.0
    for x0, x1, y in zones:
        if x + half_w > x0 and x - half_w < x1:
            c = max(c, y)
    return c


def arc(y0, y1, h):
    """Apex height above the higher end, and the time fraction of the apex."""
    ya = min(y0, y1) - h
    r0, r1 = math.sqrt(y0 - ya), math.sqrt(y1 - ya)
    return ya, r0 / (r0 + r1)


def arc_y(t, y0, y1, ya, ta):
    if t <= ta:
        u = t / ta
        return y0 - (y0 - ya) * (1 - (1 - u) ** 2)
    u = (t - ta) / (1 - ta)
    return ya + (y1 - ya) * u * u


def safe_hop_height(x0, y0, x1, y1, zones, tall, half_w) -> float:
    h = min(58.0, 18.0 + 0.2 * abs(x1 - x0))
    while h > 6:
        ya, ta = arc(y0, y1, h)
        if all(arc_y(i / 40, y0, y1, ya, ta) - tall >= ceiling_at(zones, x0 + (x1 - x0) * i / 40, half_w)
               for i in range(1, 40)):
            return h
        h *= 0.85
    return 6.0


def animate(points, zones, lay: Layout, total_min=12.0, total_max=14.6):
    """Build every track for one loop. Returns (tracks, loop seconds, landing times)."""
    tall = ROBOT_H * lay.robot_scale
    half_w = 20 * lay.robot_scale
    X, Y = Track(points[0][0]), Track(points[0][1])
    S, R, O = Track((1.0, 1.0)), Track(0.0), Track(0.0)
    LOOK, LEGS, EYES, LIGHT = Track(LOOK_FWD), Track(0.0), Track(1.0), Track(1.0)
    land_times = []

    def land(t):
        S.to(t + 0.06, (1.14, 0.84), SNAP)
        S.to(t + 0.18, (0.97, 1.03), SOFT)
        S.to(t + 0.28, (1.0, 1.0), SOFT)
        LEGS.to(t + 0.04, 0.0, SNAP)
        land_times.append(t)
        return t + 0.28

    # drop in above the first landing
    x0, y0 = points[0]
    drop = max(8.0, min(70.0, y0 - tall - ceiling_at(zones, x0, half_w) - 2))
    Y.keys[0][1] = y0 - drop
    S.keys[0][1] = (0.94, 1.07)
    LEGS.keys[0][1] = -3.0
    t = 0.35
    O.hold(t)
    O.to(t + 0.2, 1.0, SNAP)
    Y.hold(t + 0.05)
    t_land = t + 0.05 + math.sqrt(drop / 70) * 0.42
    Y.to(t_land, y0, IN_QUAD)
    S.hold(t_land - 0.001)
    t = land(t_land)

    mid = len(points) // 2 if len(points) >= 3 else None
    for i in range(1, len(points)):
        (xa, ya_), (xb, yb) = points[i - 1], points[i]
        t += 0.04  # dwell
        S.hold(t)
        S.to(t + 0.16, (1.08, 0.86), SOFT)  # crouch
        t += 0.16
        h = safe_hop_height(xa, ya_, xb, yb, zones, tall, half_w)
        apex, ta = arc(ya_, yb, h)
        air = max(0.32, min(0.62, 0.26 + 0.1 * math.sqrt(h / 20) + 0.0007 * abs(xb - xa)))
        S.to(t + 0.07, (0.93, 1.08), SNAP)   # stretch on take-off
        S.to(t + air * 0.5, (1.0, 1.0), SOFT)
        S.to(t + air, (0.95, 1.06), SOFT)    # stretch while falling
        X.hold(t)
        X.to(t + air, xb, LINEAR)
        Y.hold(t)
        Y.to(t + air * ta, apex, OUT_QUAD)
        Y.to(t + air, yb, IN_QUAD)
        LEGS.hold(t + 0.04)
        LEGS.to(t + 0.12, -3.0, SNAP)
        LEGS.hold(t + air - 0.06)
        t = land(t + air)
        if i == mid:  # pause halfway and look back along the trail
            LOOK.hold(t + 0.1)
            R.hold(t + 0.1)
            LOOK.to(t + 0.32, LOOK_BACK, SOFT)
            R.to(t + 0.32, -7.0, SOFT)
            LOOK.hold(t + 0.85)
            R.hold(t + 0.85)
            LOOK.to(t + 1.05, LOOK_FWD, SOFT)
            R.to(t + 1.05, 0.0, SOFT)
            t += 1.05
    hops_end = t

    # a small happy bounce on the latest day
    xl, yl = points[-1]
    room = yl - tall - ceiling_at(zones, xl, half_w) - 2
    big = max(4.0, min(20.0, room))
    t += 0.2
    for height in (big, big * 0.55):
        S.hold(t)
        S.to(t + 0.1, (1.07, 0.88), SOFT)
        t += 0.1
        S.to(t + 0.06, (0.95, 1.06), SNAP)
        up = 0.16 * math.sqrt(height / 20)
        Y.hold(t)
        Y.to(t + up, yl - height, OUT_QUAD)
        Y.to(t + 2 * up, yl, IN_QUAD)
        S.to(t + 2 * up, (0.97, 1.04), SOFT)
        t = land(t + 2 * up)
        land_times.pop()  # bounces do not light new squares
    happy = (hops_end + 0.2, t)
    # power down: eyes close to a dim line, the antenna light fades, a small slump
    t += 0.25
    EYES.hold(t)
    LIGHT.hold(t)
    S.hold(t)
    EYES.to(t + 0.55, 0.3, SOFT)
    LIGHT.to(t + 0.55, 0.12, SOFT)
    S.to(t + 0.55, (1.03, 0.95), SOFT)
    t += 0.55 + 0.3
    fade_start = t
    t += 0.7  # the trail fades, oldest first
    O.hold(t)
    O.to(t + 0.4, 0.0, SOFT)
    t += 0.4
    # reset while invisible so the loop starts exactly where it began
    for tr, v in ((EYES, 1.0), (LIGHT, 1.0), (S, (0.94, 1.07)), (LEGS, -3.0)):
        tr.hold(t + 0.02)
        tr.to(t + 0.04, v, LINEAR)
    X.hold(t + 0.02)
    X.to(t + 0.04, points[0][0], LINEAR)
    Y.hold(t + 0.02)
    Y.to(t + 0.04, points[0][1] - drop, LINEAR)
    total = max(total_min, t + 0.3)
    if total > total_max:  # keep the loop inside the limit by speeding everything up evenly
        f = total_max / total
        for tr in (X, Y, S, R, O, LOOK, LEGS, EYES, LIGHT):
            for key in tr.keys:
                key[0] *= f
        land_times[:] = [lt * f for lt in land_times]
        happy = (happy[0] * f, happy[1] * f)
        fade_start *= f
        total = total_max

    # blinks: a few quick ones, plus happy squints during the bounce
    BLINK = Track(1.0)
    for bt in sorted({2.3, round((happy[0] - 1.0) * 0.5 + 1.0, 2), round(happy[0] - 0.7, 2)}):
        if bt + 0.2 < happy[0]:
            BLINK.hold(bt)
            BLINK.to(bt + 0.07, 0.12, SOFT)
            BLINK.to(bt + 0.17, 1.0, SOFT)
    BLINK.hold(happy[0])
    BLINK.to(happy[0] + 0.12, 0.55, SOFT)
    BLINK.hold(happy[1] + 0.25)
    BLINK.to(happy[1] + 0.8, 0.35, SOFT)
    BLINK.hold(total - 0.3 + 0.02)
    BLINK.to(total - 0.3 + 0.04, 1.0, LINEAR)

    tracks = {"x": X, "y": Y, "s": S, "r": R, "o": O, "look": LOOK, "legs": LEGS,
              "eyes": EYES, "light": LIGHT, "blink": BLINK}
    return tracks, total, land_times, fade_start


# --- banner --------------------------------------------------------------------
def render_banner(cal: Calendar, lay: Layout, glyphs: dict) -> str:
    type_ = Type(glyphs)
    cols = grid_window(cal.days, lay.weeks)
    landings = pick_landings(cols)
    cell = lay.pitch - lay.gap
    radius = cell * 0.22

    def cell_xy(c, r):
        return lay.pad + c * lay.pitch, lay.grid_top + r * lay.pitch

    def feet(c, r):
        x, y = cell_xy(c, r)
        return x + cell / 2, y + cell * 0.7

    head_svg, zones = header(lay, type_, cal.total)

    # the grid, grouped by level
    by_level = {lv: [] for lv in range(5)}
    for c, col in enumerate(cols):
        for r, d in enumerate(col):
            if d is not None:
                x, y = cell_xy(c, r)
                by_level[d.level].append(f'<rect class="cell" x="{n(x)}" y="{n(y)}" width="{n(cell)}" height="{n(cell)}" rx="{n(radius)}"/>')
    grid = "".join(f'<g fill="{LEVEL_FILL[lv]}">{"".join(rects)}</g>' for lv, rects in by_level.items() if rects)

    css = [
        ".rb-look,.rb-blink,.rb-legs,.r-s,.r-r,.ring{transform-box:view-box;transform-origin:0 0}",
    ]
    anim = []
    lit, rings, robot = [], [], ""
    if landings:
        points = [feet(c, r) for c, r in landings]
        tracks, total, land_times, fade_start = animate(points, zones, lay)
        T = f"{total:.2f}s"
        for k, (c, r) in enumerate(landings):
            x, y = cell_xy(c, r)
            lit.append(f'<rect class="lit l{k}" x="{n(x)}" y="{n(y)}" width="{n(cell)}" height="{n(cell)}" rx="{n(radius)}"/>')
            rings.append(f'<g transform="translate({n(x + cell / 2)} {n(y + cell / 2)})">'
                         f'<rect class="ring q{k}" x="{n(-cell / 2)}" y="{n(-cell / 2)}" width="{n(cell)}" height="{n(cell)}" rx="{n(radius)}"/></g>')
            tl = land_times[k]
            L = Track(0.0)
            L.hold(tl)
            L.to(tl + 0.14, 1.0, SNAP)
            fs = fade_start + 0.05 * k
            L.hold(fs)
            L.to(fs + 0.45, 0.0, SOFT)
            Q = Track((1.0, 0.0))
            Q.hold(tl)
            Q.to(tl + 0.02, (1.0, 0.85), LINEAR)
            Q.to(tl + 0.6, (1.7, 0.0), SNAP)
            anim.append(L.css(f"l{k}", total, op))
            anim.append(Q.css(f"q{k}", total, lambda v: f"transform:scale({n(v[0])});opacity:{n(v[1])}"))
            anim.append(f".l{k}{{animation:l{k} {T} infinite}}.q{k}{{animation:q{k} {T} infinite}}")
        fmts = {"x": tx, "y": ty, "s": sc, "r": rot, "o": op, "look": tx, "legs": ty,
                "eyes": op, "light": op, "blink": scy}
        cls = {"x": "r-x", "y": "r-y", "s": "r-s", "r": "r-r", "o": "r-o", "look": "rb-look",
               "legs": "rb-legs", "eyes": "rb-eyes", "light": "rb-light", "blink": "rb-blink"}
        for key, tr in tracks.items():
            anim.append(tr.css(f"k{key}", total, fmts[key]))
            anim.append(f".{cls[key]}{{animation:k{key} {T} infinite}}")
        # the still picture (reduced motion): on the latest active day, trail lit
        xl, yl = points[-1]
        css.append(f".r-x{{transform:translateX({n(xl)}px)}}.r-y{{transform:translateY({n(yl)}px)}}"
                   f".rb-look{{transform:translateX({n(LOOK_FWD)}px)}}")
        css.append(f".lit{{fill:{LIT}}}.ring{{fill:none;stroke:{LIT};stroke-width:2;opacity:0}}")
        robot = (f'<g class="r-x"><g class="r-y"><g class="r-o"><g class="r-r">'
                 f'<g transform="scale({lay.robot_scale})"><g class="r-s">{robot_parts()}</g></g>'
                 "</g></g></g></g>")
    if anim:
        css.append("@media (prefers-reduced-motion:no-preference){" + "".join(anim) + "}")

    title = (f"{NAME}: {ROLES}. {cal.total:,} contributions in the last year. "
             f"A small robot hops across the last {lay.weeks} weeks of the contribution grid.")
    body = (
        f'<rect x=".75" y=".75" width="{lay.w - 1.5}" height="{lay.h - 1.5}" rx="26" fill="{BG}" stroke="{BORDER}" stroke-width="1.5"/>'
        + head_svg + grid + '<g filter="url(#lit-glow)">' + "".join(lit) + "</g>" + "".join(rings) + robot
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{lay.w}" height="{lay.h}" viewBox="0 0 {lay.w} {lay.h}" '
        f'role="img"><title>{esc(title)}</title>'
        f"<style>{''.join(css)}</style>"
        f"<defs>{ROBOT_DEFS}"
        '<filter id="lit-glow" x="-.5" y="-.5" width="2" height="2"><feGaussianBlur in="SourceGraphic" stdDeviation="4.5" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        f"{type_.defs()}</defs>{body}</svg>"
    )


def build_all(cal: Calendar, glyphs: dict) -> dict:
    return {lay.file: render_banner(cal, lay, glyphs) for lay in (DESKTOP, PHONE)}


def write_outputs(outputs: dict, out_dir: Path) -> list:
    """Write each file atomically, only if its content changed. Returns changed names."""
    out_dir.mkdir(parents=True, exist_ok=True)
    changed = []
    for name, svg in sorted(outputs.items()):
        path, data = out_dir / name, svg.encode("utf8")
        if path.exists() and path.read_bytes() == data:
            continue
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        changed.append(name)
    return changed


def main(argv=None, fetch=None) -> int:
    ap = argparse.ArgumentParser(description="Build the animated profile banner.")
    ap.add_argument("--login", default=LOGIN)
    ap.add_argument("--out-dir", default=str(ASSETS))
    ap.add_argument("--input", help="build from a saved GraphQL response instead of calling the API")
    args = ap.parse_args(argv)
    try:
        if args.input:
            payload = json.loads(Path(args.input).read_text(encoding="utf8"))
        else:
            token = os.environ.get("GITHUB_TOKEN", "").strip()
            if not token:
                raise FetchError("GITHUB_TOKEN is not set")
            payload = (fetch or fetch_calendar)(args.login, token)
        cal = parse_calendar(payload)
        glyphs = json.loads((ASSETS / "glyphs.json").read_text(encoding="utf8"))
        outputs = build_all(cal, glyphs)
    except Exception as e:  # any failure keeps the current images
        print(f"error: {e}\nThe existing banner images were left unchanged.", file=sys.stderr)
        return 1
    changed = write_outputs(outputs, Path(args.out_dir))
    print(f"total {cal.total}; changed: {', '.join(changed) if changed else 'nothing'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
