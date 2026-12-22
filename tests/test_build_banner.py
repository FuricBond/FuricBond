"""Tests for scripts/build_banner.py. Run: python -m unittest discover -s tests -v"""

import datetime as dt
import importlib.util
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_banner", ROOT / "scripts" / "build_banner.py")
bb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bb)

# Real calendar for FuricBond, fetched 2026-12-20 (one year, Sunday-start weeks).
SAMPLE = {
    "total": 735,
    "first_date": "2025-12-21",
    "counts": (
        "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,"
        "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,7,4,0,0,0,0,0,0,"
        "0,0,0,0,0,0,0,0,0,0,0,2,0,0,0,0,1,0,0,3,0,0,1,0,0,0,5,1,0,0,0,0,6,0,1,1,0,0,0,0,0,1,"
        "0,3,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,0,"
        "0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,3,0,0,0,0,0,0,0,0,0,0,3,0,2,3,0,0,2,0,"
        "0,0,0,0,0,0,0,0,0,0,3,1,3,4,2,3,8,1,2,0,4,2,2,2,2,4,15,6,6,4,11,2,3,1,2,3,4,5,8,1,2,"
        "2,5,2,9,4,2,13,5,0,8,7,6,0,2,10,4,1,1,1,8,6,12,5,0,1,1,3,10,12,12,7,0,0,4,14,7,8,10,"
        "8,4,18,2,0,0,22,8,8,0,6,4,38,8,0,8,0,2,15,33,12,9,0,0,3,0,15,31,6,4,0,0,0,0,0,0,0,0,"
        "0,11,4,1,0,0,0,25,11,0,0,0,0,0,0,10,0,0,0,0,0,1,0,4,7,2,0,0,0,0,21,0,0,0,0,0,0,4"
    ),
    "levels": (
        "000000000000000000000000000000000000000000000000000000000000000000000000000011000000"
        "000000000001000010010010001100001011000001010000000000000000000000010000000100000000"
        "000000000000000000000001000000000010110010000000000011111121101111112111211111112111"
        "112112102110121111212101112221001212221310032201142020124220010241100000000021100042"
        "00000020000010111000030000001"
    ),
}

LEVEL_NAMES = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
ROLES = "ML Engineer / MLOps Builder / Full-stack Dev"


def make_payload(first_date: str, counts: list, levels: str, total: int) -> dict:
    """Build the GraphQL response shape: Sunday-start weeks of contribution days."""
    start = dt.date.fromisoformat(first_date)
    weeks, week = [], []
    for i, (c, lv) in enumerate(zip(counts, levels)):
        d = start + dt.timedelta(days=i)
        if d.weekday() == 6 and week:  # Sunday starts a new week
            weeks.append({"contributionDays": week})
            week = []
        week.append({"date": d.isoformat(), "contributionCount": c, "contributionLevel": LEVEL_NAMES[int(lv)]})
    if week:
        weeks.append({"contributionDays": week})
    cal = {"totalContributions": total, "weeks": weeks}
    return {"data": {"user": {"contributionsCollection": {"contributionCalendar": cal}}}}


def sample_payload() -> dict:
    counts = [int(x) for x in SAMPLE["counts"].split(",")]
    return make_payload(SAMPLE["first_date"], counts, SAMPLE["levels"], SAMPLE["total"])


def sparse_payload(active_offsets: list, n_days: int = 365) -> dict:
    """A year with contributions only on the given day offsets (counted from the first day)."""
    counts = [1 if i in active_offsets else 0 for i in range(n_days)]
    levels = "".join("1" if c else "0" for c in counts)
    return make_payload(SAMPLE["first_date"], counts, levels, sum(counts))


def load_glyphs() -> dict:
    return json.loads((ROOT / "assets" / "glyphs.json").read_text(encoding="utf8"))


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class LandingTests(unittest.TestCase):
    def setUp(self):
        self.cal = bb.parse_calendar(sample_payload())

    def test_parse_reads_total_and_days(self):
        self.assertEqual(self.cal.total, 735)
        self.assertEqual(len(self.cal.days), 365)
        self.assertEqual(self.cal.days[-1].date, "2026-12-20")
        self.assertEqual(self.cal.days[-1].count, 4)
        self.assertEqual(self.cal.days[-1].level, 1)

    def test_partial_last_week_has_no_future_cells(self):
        cols = bb.grid_window(self.cal.days, 26)
        self.assertEqual(len(cols), 26)
        self.assertTrue(all(len(c) == 7 for c in cols))
        self.assertEqual(cols[-1][0].date, "2026-12-20")  # Sunday
        self.assertEqual(cols[-1][1:], [None] * 6)
        self.assertEqual(sum(d is not None for c in cols for d in c), 25 * 7 + 1)
        self.assertEqual(cols[0][0].date, "2026-06-28")

    def test_landings_only_on_active_days(self):
        for weeks in (26, 12):
            cols = bb.grid_window(self.cal.days, weeks)
            for col, row in bb.pick_landings(cols):
                self.assertGreater(cols[col][row].count, 0, (weeks, col, row))

    def test_last_landing_is_latest_active_day(self):
        for weeks in (26, 12):
            cols = bb.grid_window(self.cal.days, weeks)
            col, row = bb.pick_landings(cols)[-1]
            self.assertEqual(cols[col][row].date, "2026-12-20")

    def test_first_landing_is_oldest_active_day_and_order_is_chronological(self):
        cols = bb.grid_window(self.cal.days, 26)
        dates = [cols[c][r].date for c, r in bb.pick_landings(cols)]
        self.assertEqual(dates, sorted(dates))
        active = [d.date for c in cols for d in c if d and d.count > 0]
        self.assertEqual(dates[0], active[0])

    def test_landing_count_between_9_and_11(self):
        for weeks in (26, 12):
            n = len(bb.pick_landings(bb.grid_window(self.cal.days, weeks)))
            self.assertTrue(9 <= n <= 11, (weeks, n))

    def test_few_active_days(self):
        cal = bb.parse_calendar(sparse_payload([300, 320, 340, 350, 360]))
        cols = bb.grid_window(cal.days, 26)
        landings = bb.pick_landings(cols)
        self.assertEqual(len(landings), 5)
        col, row = landings[-1]
        self.assertEqual(cols[col][row].date, cal.days[360].date)

    def test_zero_active_days(self):
        cal = bb.parse_calendar(sparse_payload([5]))  # only active long before the window
        cols = bb.grid_window(cal.days, 12)
        self.assertEqual(bb.pick_landings(cols), [])
        svg = bb.render_banner(cal, bb.PHONE, load_glyphs())
        self.assertIn("<svg", svg)
        self.assertNotIn('class="lit', svg)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cal = bb.parse_calendar(sample_payload())
        cls.glyphs = load_glyphs()
        cls.outputs = bb.build_all(cls.cal, cls.glyphs)

    def test_builds_both_files(self):
        self.assertEqual(sorted(self.outputs), ["banner-phone.svg", "banner.svg"])

    def test_same_data_same_bytes(self):
        again = bb.build_all(bb.parse_calendar(sample_payload()), load_glyphs())
        self.assertEqual(again, self.outputs)

    def test_no_script_no_external_urls(self):
        for name, svg in self.outputs.items():
            low = svg.lower()
            self.assertNotIn("<script", low, name)
            self.assertNotIn("javascript:", low, name)
            self.assertNotIn("@import", low, name)
            self.assertNotIn("<image", low, name)
            self.assertNotIn("<foreignobject", low, name)
            urls = re.findall(r"https?://[^\s\"')]+", svg)
            self.assertEqual(set(urls), {"http://www.w3.org/2000/svg"}, name)
            for ref in re.findall(r"url\(([^)]*)\)", svg):
                self.assertTrue(ref.startswith("#"), (name, ref))
            for ref in re.findall(r'href="([^"]*)"', svg):
                self.assertTrue(ref.startswith("#"), (name, ref))

    def test_svgs_under_150kb(self):
        for name, svg in self.outputs.items():
            self.assertLess(len(svg.encode("utf8")), 150 * 1024, name)

    def test_title_has_name_roles_total(self):
        for name, svg in self.outputs.items():
            title = re.search(r"<title>(.*?)</title>", svg, re.S).group(1)
            self.assertIn("Vidal Deo", title, name)
            self.assertIn(ROLES, title, name)
            self.assertIn("735", title, name)

    def test_grid_cell_count_matches_window(self):
        self.assertEqual(self.outputs["banner.svg"].count('class="cell'), 25 * 7 + 1)
        self.assertEqual(self.outputs["banner-phone.svg"].count('class="cell'), 11 * 7 + 1)

    def test_one_lit_square_per_landing(self):
        for name, layout in (("banner.svg", bb.DESKTOP), ("banner-phone.svg", bb.PHONE)):
            n = len(bb.pick_landings(bb.grid_window(self.cal.days, layout.weeks)))
            self.assertEqual(self.outputs[name].count('class="lit'), n, name)

    def test_reduced_motion_turns_animation_off(self):
        for name, svg in self.outputs.items():
            self.assertIn("prefers-reduced-motion", svg, name)

    def test_loop_length_between_12_and_15_seconds(self):
        for name, svg in self.outputs.items():
            secs = {float(s) for s in re.findall(r"animation:[^;]*?([\d.]+)s", svg)}
            self.assertTrue(secs, name)
            self.assertTrue(all(12 <= s <= 15 for s in secs), (name, secs))


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        (self.out / "banner.svg").write_text("OLD DESKTOP", encoding="utf8")
        (self.out / "banner-phone.svg").write_text("OLD PHONE", encoding="utf8")

    def tearDown(self):
        self.tmp.cleanup()

    def assert_unchanged(self):
        self.assertEqual((self.out / "banner.svg").read_text(encoding="utf8"), "OLD DESKTOP")
        self.assertEqual((self.out / "banner-phone.svg").read_text(encoding="utf8"), "OLD PHONE")
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["banner-phone.svg", "banner.svg"])

    def run_main(self, fetch, token="test-token"):
        env = {"GITHUB_TOKEN": token} if token else {}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch("sys.stderr", new_callable=io.StringIO), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            return bb.main(["--out-dir", str(self.out)], fetch=fetch)

    def test_failed_fetch_leaves_images_unchanged(self):
        def boom(login, token):
            raise bb.FetchError("network down")
        self.assertNotEqual(self.run_main(boom), 0)
        self.assert_unchanged()

    def test_graphql_errors_leave_images_unchanged(self):
        body = json.dumps({"data": None, "errors": [{"message": "Bad credentials"}]}).encode()
        opener = lambda req, timeout=None: FakeResponse(body)
        with self.assertRaises(bb.FetchError):
            bb.fetch_calendar("FuricBond", "t", opener=opener)
        self.assertNotEqual(self.run_main(lambda login, token: bb.fetch_calendar(login, token, opener=opener)), 0)
        self.assert_unchanged()

    def test_empty_calendar_is_rejected(self):
        empty = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 0, "weeks": []}}}}}
        with self.assertRaises(bb.FetchError):
            bb.parse_calendar(empty)
        self.assertNotEqual(self.run_main(lambda login, token: empty), 0)
        self.assert_unchanged()

    def test_missing_token_leaves_images_unchanged(self):
        self.assertNotEqual(self.run_main(lambda login, token: sample_payload(), token=None), 0)
        self.assert_unchanged()

    def test_render_failure_writes_nothing(self):
        real = bb.render_banner

        def flaky(cal, layout, glyphs):
            if layout is bb.PHONE:
                raise RuntimeError("phone render broke")
            return real(cal, layout, glyphs)

        with mock.patch.object(bb, "render_banner", flaky):
            self.assertNotEqual(self.run_main(lambda login, token: sample_payload()), 0)
        self.assert_unchanged()

    def test_success_writes_both_and_reports_unchanged_second_time(self):
        self.assertEqual(self.run_main(lambda login, token: sample_payload()), 0)
        first = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.assertTrue(first["banner.svg"].startswith(b"<svg"))
        self.assertEqual(self.run_main(lambda login, token: sample_payload()), 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, first)


def oklab_lightness(hex_colour: str) -> float:
    r, g, b = _linear(hex_colour)
    lms = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
           0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
           0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    x, y, z = (v ** (1 / 3) for v in lms)
    return 0.2104542553 * x + 0.7936177850 * y - 0.0040720468 * z


def _linear(hex_colour: str) -> list:
    chans = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]


def contrast(a: str, b: str) -> float:
    ya, yb = (0.2126 * r + 0.7152 * g + 0.0722 * bl for r, g, bl in (_linear(a), _linear(b)))
    return (max(ya, yb) + 0.05) / (min(ya, yb) + 0.05)


def blend(top: str, bottom: str, opacity: float) -> str:
    mix = [round(int(top[i:i + 2], 16) * opacity + int(bottom[i:i + 2], 16) * (1 - opacity)) for i in (1, 3, 5)]
    return "#" + "".join(f"{v:02X}" for v in mix)


class ColourTests(unittest.TestCase):
    def test_portfolio_colours_are_untouched(self):
        self.assertEqual((bb.BG, bb.PANEL, bb.TEXT, bb.ACCENT), ("#07060B", "#0D0B14", "#ECEAF5", "#A07BFF"))
        self.assertEqual(bb.LEVEL_FILL[4], bb.ACCENT)

    def test_levels_rise_in_even_lightness_steps(self):
        lightness = [oklab_lightness(c) for c in bb.LEVEL_FILL]
        steps = [b - a for a, b in zip(lightness, lightness[1:])]
        self.assertLess(max(steps) - min(steps), 0.008, steps)

    def test_empty_days_stay_visible_but_quiet(self):
        self.assertTrue(1.15 <= contrast(bb.LEVEL_FILL[0], bb.BG) <= 1.3)

    def test_small_labels_have_strong_contrast(self):
        self.assertGreaterEqual(contrast(blend(bb.TEXT, bb.BG, float(bb.LABEL_OPACITY)), bb.BG), 7.0)

    def test_border_shows_on_github_dark(self):
        self.assertGreaterEqual(contrast(bb.BORDER, "#0D1117"), 1.5)


if __name__ == "__main__":
    unittest.main()
