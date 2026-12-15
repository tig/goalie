"""The React app's pure model (server/web/src/model/): dates, the URL query, filter and search, timeline geometry, zoom, the calendar month, and help placement."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

MODEL = Path(__file__).resolve().parents[1] / "web" / "src" / "model"
FIXTURE = Path(__file__).resolve().parents[1] / "web" / "fixtures" / "priorities.json"


def run(body: str) -> object:
    """Run an ES module that imports the model as `m` and the seed fixture as `api`, and return what it prints as JSON."""
    imports = "".join(f'import * as {name} from "{(MODEL / f"{name}.ts").as_uri()}";\n' for name in ("query", "filter", "timeline", "calendar", "popover", "labels", "scroll", "route", "goalpage", "commands", "newgoal", "markdown", "arrange", "tiles"))
    script = f"""{imports}
import {{ readFileSync }} from "node:fs";
const api = JSON.parse(readFileSync({json.dumps(str(FIXTURE))}, "utf-8"));
const TYPES = {{ goal: "Milestone (Launch)", milestone: "Milestone (Commit)" }};
const page = (key) => JSON.parse(readFileSync({json.dumps(str(FIXTURE.parent))} + "/goal-" + key + ".json", "utf-8"));
const out = await (async () => {{ {body} }})();
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class DateTests(unittest.TestCase):
    """The date math itself is server/src/dates.ts, tested in test_dates.py. These are the app's labels on top of it."""

    def test_new_goal_names_only_what_is_still_missing(self) -> None:
        cases = '[{ summary: "", due_date: "", date_type: "" }, { summary: "Ship", due_date: "", date_type: "Fantasy" }, { summary: "Ship", due_date: "2027-01-01", date_type: "" }, { summary: "Ship", due_date: "2027-01-01", date_type: "Fantasy" }]'
        self.assertEqual(run(f"return {cases}.map(labels.stillMissing);"), ["Write a summary, and choose a date and a Date Type.", "Choose a date.", "Choose a Date Type.", ""])

    def test_health_reads_in_chelseas_three_words_everywhere(self) -> None:
        got = run('return [["GREEN", "YELLOW", "RED"].map(labels.healthWord), goalpage.eventValue("YELLOW", "health"), labels.healthWord(null)];')
        self.assertEqual(got, [["On track", "At risk", "Off track"], "At risk", "None"])

    def test_a_date_label_carries_its_date_type(self) -> None:
        self.assertEqual(run('return labels.dateLabel({ date: "2026-11-06", kind: "Promotion Milestone" }, "2026-10-23");'), "Promotion Milestone Nov 6")

    def test_dates_are_written_in_the_lists_order(self) -> None:
        d = run("return [labels.listDates(api.funded[2].goals[0].dates), labels.listDates(api.funded[0].goals[0].dates)];")
        self.assertEqual([x["kind"] for x in d[0]["own"]], ["Fantasy"])  # type: ignore[index]
        self.assertEqual([x["kind"] for x in d[0]["pm"]], ["Promotion Milestone"])  # type: ignore[index]
        self.assertEqual(d[0]["judged"]["kind"], "Promotion Milestone")  # type: ignore[index]
        self.assertEqual(d[1]["judged"], {"date": "2026-10-01", "kind": "Committed", "slipDays": 22})  # type: ignore[index]

    def test_a_slip_is_written_in_one_place(self) -> None:
        self.assertEqual(run("return [labels.slipLabel(22), labels.slipLabel(1)];"), ["slip 22 days", "slip 1 day"])

    def test_a_count_of_days_is_singular_at_one(self) -> None:
        # QA 8: Home said "1 days to the Promotion Milestone".
        self.assertEqual(run("return [labels.daysLabel(1), labels.daysLabel(0), labels.daysLabel(14)];"), ["1 day", "0 days", "14 days"])


class QueryTests(unittest.TestCase):
    def test_a_link_reopens_the_same_screen(self) -> None:
        screen = run('return query.parseScreen("?health=RED&q=canon&zoom=months&from=2026-09-01&view=list");')
        self.assertEqual(screen, {"health": "RED", "q": "canon", "zoom": "months", "from": "2026-09-01", "view": "list"})
        self.assertEqual(run("return query.screenQuery(query.parseScreen('?view=list&from=2026-09-01&zoom=months&q=a%20b&health=RED'));"), "?health=RED&q=a%20b&zoom=months&from=2026-09-01&view=list")

    def test_a_value_that_is_not_valid_is_ignored(self) -> None:
        screen = run('return query.parseScreen("?health=PINK&zoom=hours&from=2026-13-45&view=grid&q=%20%20");')
        self.assertEqual(screen, {"zoom": "weeks", "view": "timeline"})

    def test_the_default_screen_has_no_query(self) -> None:
        self.assertEqual(run('return query.screenQuery({ zoom: "weeks", view: "timeline" });'), "")

    def test_a_from_outside_1970_to_9999_is_ignored(self) -> None:
        froms = run('return ["0099-01-01", "1969-12-31", "1970-01-01", "9999-12-31"].map((d) => query.parseScreen("?from=" + d).from ?? null);')
        self.assertEqual(froms, [None, None, "1970-01-01", "9999-12-31"])

    def test_search_collapses_repeated_spaces(self) -> None:
        self.assertEqual(run('return query.parseScreen("?q=" + encodeURIComponent("  spine   store ")).q;'), "spine store")

    def test_search_is_trimmed_to_100_characters(self) -> None:
        self.assertEqual(run('return query.parseScreen("?q=" + "x".repeat(150) + "%20").q.length;'), 100)

    def test_tiles_is_a_fourth_view_in_the_address(self) -> None:
        self.assertEqual(run('return [query.parseScreen("?view=tiles").view, query.screenQuery({ zoom: "weeks", view: "tiles" })];'), ["tiles", "?view=tiles"])

    def test_home_view_is_the_view_with_no_query(self) -> None:
        # The owner setting home_view names the view Home opens in when the address names none (SPEC.md §12).
        got = run('return [query.parseScreen("", "tiles").view, query.parseScreen("?view=timeline", "tiles").view, query.screenQuery({ zoom: "weeks", view: "tiles" }, "tiles"), query.screenQuery({ zoom: "weeks", view: "timeline" }, "tiles")];')
        self.assertEqual(got, ["tiles", "timeline", "", "?view=timeline"])


def titles(rows: object) -> list:
    """Each kept goal as [id, match], depth first."""
    out: list = []

    def walk(goals: list) -> None:
        for g in goals:
            out.append([g["id"], g["match"]])
            walk(g["children"])

    for p in rows:  # type: ignore[union-attr]
        walk(p["goals"])
    return out


class FilterTests(unittest.TestCase):
    def test_no_filter_keeps_every_goal(self) -> None:
        rows = run("return filter.filterPriorities(api.funded, {});")
        self.assertEqual(len(titles(rows)), 11)
        self.assertTrue(all(match for _, match in titles(rows)))

    def test_search_keeps_the_parents_of_a_match_dimmed(self) -> None:
        rows = run('return filter.filterPriorities(api.funded, { q: "SPINE" });')
        self.assertEqual(titles(rows), [["XW-0003", False], ["XW-0004", False], ["XW-0005", True]])
        self.assertEqual([p["id"] for p in rows], ["PRI-3"])  # type: ignore[union-attr]

    def test_a_health_filter_shows_only_that_health(self) -> None:
        self.assertEqual(titles(run('return filter.filterPriorities(api.funded, { health: "RED" });')), [["XW-0001", True]])

    def test_a_health_filter_selects_what_its_count_counts(self) -> None:
        # "1 GREEN" counts one top-level goal in progress above the cut line. Its GREEN sub-goals are not counted.
        self.assertEqual(titles(run('return filter.filterPriorities(api.funded, { health: "GREEN" });')), [["XW-0003", True]])

    def test_the_server_says_what_the_count_counts(self) -> None:
        # The app keeps no counting rule of its own (plan E-9): a goal the server marks counted is the one a health filter selects.
        rows = run('const funded = structuredClone(api.funded); funded[2].goals[0].counted = false; funded[2].goals[0].children[0].counted = true; return filter.filterPriorities(funded, { health: "GREEN" });')
        self.assertEqual(titles(rows), [["XW-0003", False], ["XW-0004", True]])

    def test_pointing_at_a_count_lights_what_it_counts(self) -> None:
        lit = run('return filter.flatten(filter.filterPriorities(api.funded, {}).flatMap((p) => p.goals)).filter((g) => filter.isLit(g, { hot: "GREEN" })).map((g) => g.id);')
        self.assertEqual(lit, ["XW-0003"])
        self.assertEqual(run('return filter.flatten(filter.filterPriorities(api.funded, { health: "RED" }).flatMap((p) => p.goals)).filter((g) => filter.isLit(g, { selected: "RED" })).map((g) => g.id);'), ["XW-0001"])

    def test_a_sub_goal_with_its_parents_date_inherits_it(self) -> None:
        kid = run("return filter.filterPriorities(api.funded, {})[2].goals[0].children[0].children[0];")
        self.assertEqual(kid["inherited"], [{"date": "2026-11-06", "kind": "Committed"}])  # type: ignore[index]
        self.assertEqual(run("return filter.filterPriorities(api.funded, {})[2].goals[0].inherited;"), [])

    def test_health_and_search_both_hold(self) -> None:
        self.assertEqual(titles(run('return filter.filterPriorities(api.funded, { health: "GREEN", q: "canon" });')), [])

    def test_depth_counts_from_the_top_goal(self) -> None:
        depths = run('return filter.flatten(filter.filterPriorities(api.funded, {}).flatMap((p) => p.goals)).map((g) => g.depth);')
        self.assertEqual(depths, [0, 0, 0, 1] + [2] * 7)


class TimelineTests(unittest.TestCase):
    def test_it_opens_early_enough_to_show_a_recent_slip(self) -> None:
        w = run('return timeline.timelineWindow(api.funded, "2026-10-23", "weeks");')
        self.assertEqual((w["open"], w["start"], w["end"]), ("2026-09-28", "2026-03-30", "2027-06-28"))  # type: ignore[index]
        self.assertEqual((w["weeks"], w["weekPx"], w["openPx"]), (65, 84, 26 * 84))  # type: ignore[index]
        self.assertEqual((w["first"], w["last"]), ("2026-09-28", "2026-12-27"))  # type: ignore[index]

    def test_the_board_is_wider_than_the_screen_at_every_zoom(self) -> None:
        sizes = run('return ["weeks", "months", "quarters"].map((z) => { const w = timeline.timelineWindow(api.funded, "2026-10-23", z); return [w.weeks, w.openPx, w.weeks * w.weekPx, w.open]; });')
        self.assertEqual(sizes, [[65, 26 * 84, 65 * 84, "2026-09-28"], [130, 52 * 30, 130 * 30, "2026-09-28"], [260, 104 * 14, 260 * 14, "2026-09-28"]])

    def test_days_zoom_draws_28_px_a_day_with_a_label_each_day(self) -> None:
        w = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "days"); return [w.weekPx, w.start, w.labels.slice(0, 3).map((l) => l.label), w.labels.length, w.weeks * 7, w.earlier, w.later, w.open];')
        self.assertEqual(w, [196, "2026-08-17", ["17", "18", "19"], 105, 105, "2026-09-21", "2026-10-05", "2026-09-28"])

    def test_days_zoom_names_months_in_a_band_above_the_days(self) -> None:
        # Rule 21a (98b32be): every day keeps its number; the month's short name sits above, from the 1st and at the start.
        m = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "days"); return w.months.map((x) => [x.date, x.label]);')
        self.assertEqual(m, [["2026-08-17", "Aug"], ["2026-09-01", "Sep"], ["2026-10-01", "Oct"], ["2026-11-01", "Nov"]])
        self.assertEqual(run('return timeline.timelineWindow(api.funded, "2026-10-23", "weeks").months;'), [])

    def test_the_board_opens_inside_its_scroll_range(self) -> None:
        self.assertEqual(run("return [timeline.openScroll(2184, 2300, 816, 5460, 1208), timeline.openScroll(2184, 2300, 816, 2500, 1200), timeline.openScroll(-5, 0, 816, 2500, 1200)];"), [2184, 1300, 0])

    def test_the_board_opens_with_today_in_the_left_third(self) -> None:
        # Wide: today is 300 px past the opening week, more than a third of 816, so the board scrolls 28 px on. Narrow: a third of 272 px.
        self.assertEqual(run("return [timeline.openScroll(2184, 2484, 816, 5460, 1208), Math.round(timeline.openScroll(2184, 2484, 272, 5460, 664))];"), [2212, 2393])

    def test_the_window_stays_inside_1970_to_9999(self) -> None:
        w = run('const a = timeline.timelineWindow(api.funded, "2026-10-23", "quarters", "9999-12-20"); const b = timeline.timelineWindow(api.funded, "2026-10-23", "quarters", "1970-01-01"); return [a.end, b.start, a.labels.some((l) => /1\\d{4}/.test(l.label))];')
        self.assertLessEqual(w[0], "9999-12-31")  # type: ignore[index]
        self.assertGreaterEqual(w[1], "1970-01-01")  # type: ignore[index]
        self.assertFalse(w[2])  # type: ignore[index]

    def test_an_axis_label_shows_only_when_it_fits_whole(self) -> None:
        self.assertEqual(run('const v = { left: 1000, right: 1800 }; return [timeline.fitsView(1100, 50, v), timeline.fitsView(990, 50, v), timeline.fitsView(1760, 50, v)];'), [True, False, False])

    def test_the_today_pill_stays_inside_the_screen(self) -> None:
        self.assertEqual(run('const v = { left: 1000, right: 1800 }; return [timeline.todayPill(1400, 34, v), timeline.todayPill(1010, 34, v), timeline.todayPill(1790, 34, v), timeline.todayPill(900, 34, v)];'), [1400, 1034, 1766, None])

    def test_with_no_recent_slip_it_opens_two_weeks_before_today(self) -> None:
        w = run('return timeline.timelineWindow(api.funded.slice(1), "2026-10-23", "weeks");')
        self.assertEqual(w["open"], "2026-10-05")  # type: ignore[index]

    def test_earlier_and_later_move_by_the_zoom_step(self) -> None:
        steps = run('return ["weeks", "months", "quarters"].map((z) => { const w = timeline.timelineWindow(api.funded, "2026-10-23", z, "2026-11-04"); return [w.open, w.earlier, w.later, w.weekPx]; });')
        self.assertEqual(steps, [["2026-11-02", "2026-10-05", "2026-11-30", 84], ["2026-11-02", "2026-08-03", "2027-02-01", 30], ["2026-11-02", "2026-05-04", "2027-05-03", 14]])

    def test_earlier_and_later_start_from_the_week_on_screen(self) -> None:
        moves = run('return [timeline.moveFrom("2026-10-21", "weeks", -1), timeline.moveFrom("2026-10-21", "months", 1), timeline.moveFrom("2026-10-21", "quarters", -1)];')
        self.assertEqual(moves, ["2026-09-21", "2027-01-18", "2026-04-20"])

    def test_the_axis_names_weeks_or_months(self) -> None:
        labels = run('return ["weeks", "months"].map((z) => timeline.timelineWindow(api.funded, "2026-10-23", z).labels);')
        self.assertEqual(len(labels[0]), 65)  # type: ignore[index]
        self.assertEqual(labels[0][26]["label"], "Sep 28")  # type: ignore[index]
        self.assertEqual([l["label"] for l in labels[1][:3]], ["Oct 2025", "Nov", "Dec"])  # type: ignore[index]
        self.assertIn("Jan 2026", [l["label"] for l in labels[1]])  # type: ignore[index]
        self.assertIn("Jan 2027", [l["label"] for l in labels[1]])  # type: ignore[index]

    def test_quarters_name_every_other_month(self) -> None:
        names = run('return timeline.timelineWindow(api.funded, "2026-10-23", "quarters").labels.map((l) => l.label);')
        self.assertEqual(names[:3], ["Oct 2024", "Dec", "Feb 2025"])  # type: ignore[index]
        self.assertIn("Feb 2027", names)  # type: ignore[operator]
        self.assertNotIn("Jan 2027", names)  # type: ignore[operator]

    def test_the_visible_range_follows_the_scroll(self) -> None:
        r = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return [timeline.visibleRange(w, w.openPx, 13 * 84), timeline.visibleRange(w, 0, 7 * 84)];')
        self.assertEqual(r, [{"first": "2026-09-28", "last": "2026-12-27"}, {"first": "2026-03-30", "last": "2026-05-17"}])

    def test_the_visible_range_names_the_day_cut_by_the_left_edge(self) -> None:
        r = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return timeline.visibleRange(w, w.openPx + 11, 13 * 84);')
        self.assertEqual(r["first"], "2026-09-28")  # type: ignore[index]

    def test_the_today_line_runs_through_the_middle_of_today(self) -> None:
        # Rule 20 (Chelsea, 2026-10-25): at every zoom, through the centre of today's column, not on the boundary before it.
        got = run('return ["days", "weeks", "months", "quarters"].map((z) => { const w = timeline.timelineWindow(api.funded, "2026-10-23", z); return [w.todayAt, (w.pos("2026-10-23") + w.pos("2026-10-24")) / 2]; });')
        for at, middle in got:  # type: ignore[union-attr]
            self.assertAlmostEqual(at, middle, places=9)
        # A bar that runs to today ends on the line, so they stay joined.
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return [timeline.laneOf({ ...api.funded[0].goals[0], started: "2026-09-01" }, w, "2026-10-23").slip.to, w.todayAt, w.pos("2026-10-23")];')
        self.assertEqual(lane[0], lane[1])  # type: ignore[index]
        self.assertNotEqual(lane[1], lane[2])  # type: ignore[index]

    def test_a_slip_runs_from_the_committed_date_to_today(self) -> None:
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); const l = timeline.laneOf({ ...api.funded[0].goals[0], started: "2026-09-01" }, w, "2026-10-23"); return { l, s: w.pos("2026-09-01"), d: w.pos("2026-10-01"), t: w.todayAt };')
        self.assertEqual(lane["l"]["slip"], {"from": lane["d"], "to": lane["t"], "days": 22, "over": False})  # type: ignore[index]
        self.assertEqual(lane["l"]["health"], {"from": lane["s"], "to": lane["d"]})  # type: ignore[index]
        self.assertEqual(lane["l"]["tick"]["date"]["kind"], "Committed")  # type: ignore[index]
        self.assertNotIn("ahead", lane["l"])  # type: ignore[operator]

    def test_a_goal_started_after_its_date_draws_health_under_the_slip(self) -> None:
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return { l: timeline.laneOf(api.funded[0].goals[0], w, "2026-10-23"), d: w.pos("2026-10-01"), t: w.todayAt };')
        self.assertEqual(lane["l"]["health"], {"from": lane["d"], "to": lane["t"]})  # type: ignore[index]
        self.assertTrue(lane["l"]["slip"]["over"])  # type: ignore[index]

    def chips(self, date: dict | None, end: dict | None, today: float = 1500, view: dict = {"left": 1000, "right": 1800}) -> dict:
        return run(f"return timeline.placeChips({json.dumps(date)} ?? undefined, {json.dumps(end)} ?? undefined, {today}, {json.dumps(view)});")  # type: ignore[return-value]

    def test_a_slip_chip_sits_just_right_of_the_today_line_however_long_the_slip(self) -> None:
        # Rule 23 (Chelsea, 2026-11-11): a 12-day slip's stripe could hold its chip, but the chip still sits by today, as a 1-day slip's must.
        long = self.chips({"atPx": 1100, "text": "Oct 30 · slip 12 days", "outside": None, "slip": True}, None)
        short = self.chips({"atPx": 1480, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, None)
        self.assertEqual([long["date"]["left"], short["date"]["left"]], [1506, 1506])  # type: ignore[index]
        self.assertIsNone(long["date"]["arrow"])  # type: ignore[index]

    def test_a_slip_chip_names_a_committed_date_past_the_left_edge_by_today(self) -> None:
        placed = self.chips({"atPx": 0, "text": "Oct 1 · slip 41 days", "outside": "before", "slip": True}, None)
        self.assertEqual((placed["date"]["left"], placed["date"]["arrow"]), (1506, None))  # type: ignore[index]

    def test_a_slip_chip_with_today_scrolled_off_goes_to_that_edge_with_an_arrow(self) -> None:
        placed = self.chips({"atPx": 900, "text": "Oct 1 · slip 41 days", "outside": None, "slip": True}, None, today=950)
        self.assertEqual((placed["date"]["left"], placed["date"]["arrow"]), (1030, "before"))  # type: ignore[index]

    def test_a_committed_date_chip_sits_right_of_its_tick_else_left(self) -> None:
        right = self.chips({"atPx": 1200, "text": "Nov 15", "outside": None, "slip": False}, None)
        left = self.chips({"atPx": 1780, "text": "Nov 15", "outside": None, "slip": False}, None)
        self.assertEqual([right["date"]["left"], left["date"]["left"]], [1206, 1780 - 6 - 58])  # type: ignore[index]

    def test_a_date_past_an_edge_is_a_chip_at_that_edge_with_an_arrow(self) -> None:
        placed = self.chips({"atPx": 100, "text": "Oct 1", "outside": None, "slip": False}, {"atPx": 2400, "text": "Nov 30", "outside": "after"})
        self.assertEqual((placed["date"]["left"], placed["date"]["arrow"]), (1030, "before"))  # type: ignore[index]
        self.assertEqual((placed["end"]["left"], placed["end"]["arrow"], placed["end"]["text"]), (1800 - 30 - 72, "after", "Nov 30"))  # type: ignore[index]

    def test_a_fantasy_chip_that_meets_the_slip_chip_becomes_an_arrow_alone(self) -> None:
        # Chelsea, 2026-11-11: the slip chip keeps its place by today; the Fantasy date past the edge shrinks to an arrow beside it.
        placed = self.chips({"atPx": 1580, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, {"atPx": 2400, "text": "Nov 30", "outside": "after"}, today=1600)
        self.assertEqual(placed["date"]["left"], 1606)  # type: ignore[index]
        self.assertEqual((placed["end"]["text"], placed["end"]["arrow"], placed["end"]["left"]), (None, "after", 1606 + 149 + 6))  # type: ignore[index]

    def test_a_fantasy_chip_on_screen_with_no_room_beside_the_slip_chip_shows_none(self) -> None:
        # Its mark still shows the date on hover.
        placed = self.chips({"atPx": 1480, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, {"atPx": 1640, "text": "Nov 17", "outside": None})
        self.assertNotIn("end", {k: v for k, v in placed.items() if v is not None})

    def test_a_fantasy_dot_under_the_slip_chip_puts_its_date_on_the_slip_chips_hover(self) -> None:
        # The slip chip (1506 to 1655) covers the dot at 1640; without this its date could not be reached at all.
        placed = self.chips({"atPx": 1480, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, {"atPx": 1640, "text": "Nov 17", "outside": None})
        self.assertTrue(placed.get("covered"))
        clear = self.chips({"atPx": 1480, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, {"atPx": 1700, "text": "Nov 17", "outside": None}, view={"left": 1000, "right": 1720})
        self.assertNotIn("end", {k: v for k, v in clear.items() if v is not None})
        self.assertFalse(clear.get("covered"))

    def test_an_arrow_alone_stays_on_a_narrow_screen(self) -> None:
        # A narrow board: neither side of the slip chip has room for the arrow.
        placed = self.chips({"atPx": 1050, "text": "Nov 10 · slip 12 days", "outside": None, "slip": True}, {"atPx": 2400, "text": "Nov 30", "outside": "after"}, today=1010, view={"left": 1000, "right": 1200})
        end = placed["end"]  # type: ignore[index]
        self.assertGreaterEqual(end["left"], 1000)
        self.assertLessEqual(end["left"] + end["width"], 1200)

    def test_an_end_chip_that_meets_the_date_chip_moves_to_the_other_side_of_its_dot(self) -> None:
        placed = self.chips({"atPx": 1780, "text": "Nov 15", "outside": None, "slip": False}, {"atPx": 1700, "text": "Nov 30", "outside": None})
        self.assertEqual((placed["end"]["left"], placed["end"]["text"]), (1700 - 6 - 58, "Nov 30"))  # type: ignore[index]

    def test_an_arrow_alone_past_the_left_edge_sits_left_of_the_date_chip(self) -> None:
        placed = self.chips({"atPx": 1040, "text": "Nov 15", "outside": None, "slip": False}, {"atPx": 500, "text": "Oct 1", "outside": "before"})
        self.assertEqual((placed["end"]["text"], placed["end"]["arrow"]), (None, "before"))  # type: ignore[index]
        self.assertLessEqual(placed["end"]["left"] + placed["end"]["width"] + 6, placed["date"]["left"])  # type: ignore[index]

    def test_a_slip_chip_with_today_past_the_right_edge_goes_there_with_an_arrow(self) -> None:
        placed = self.chips({"atPx": 1700, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, None, today=1900)
        self.assertEqual(placed["date"]["arrow"], "after")  # type: ignore[index]
        self.assertEqual(placed["date"]["left"] + placed["date"]["width"], 1800 - 30)  # type: ignore[index]

    def test_a_slip_chip_with_no_room_right_of_today_sits_left_of_it(self) -> None:
        placed = self.chips({"atPx": 1600, "text": "Nov 10 · slip 1 day", "outside": None, "slip": True}, None, today=1750)
        self.assertEqual(placed["date"]["left"], 1750 - 6 - 149)  # type: ignore[index]

    def test_a_fantasy_chip_with_room_keeps_its_date(self) -> None:
        placed = self.chips({"atPx": 1200, "text": "Nov 15", "outside": None, "slip": False}, {"atPx": 1600, "text": "Nov 30", "outside": None})
        self.assertEqual((placed["end"]["left"], placed["end"]["text"]), (1606, "Nov 30"))  # type: ignore[index]

    def test_a_label_width_is_estimated_from_its_text(self) -> None:
        self.assertEqual(run('return [timeline.labelWidth("Committed Nov 15"), timeline.labelWidth("")];'), [16 * 7, 0])

    def test_a_fantasy_date_draws_a_line_from_the_promotion_milestone(self) -> None:
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return timeline.laneOf(api.funded[2].goals[0], w, "2026-10-23");')
        self.assertEqual(lane["tick"]["date"]["kind"], "Promotion Milestone")  # type: ignore[index]
        self.assertEqual(lane["end"]["date"]["kind"], "Fantasy")  # type: ignore[index]
        self.assertEqual(lane["line"]["kind"], "Fantasy")  # type: ignore[index]
        self.assertEqual(lane["line"]["from"], lane["tick"]["at"])  # type: ignore[index]
        self.assertIn("ahead", lane)  # type: ignore[operator]

    def test_a_date_past_the_window_is_marked_at_its_edge(self) -> None:
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return timeline.laneOf({ ...api.funded[1].goals[0], dates: [{ date: "2027-09-01", kind: "Committed" }] }, w, "2026-10-23");')
        self.assertEqual((lane["tick"]["outside"], lane["tick"]["at"]), ("after", 100))  # type: ignore[index]

    def test_a_sub_goal_with_its_parents_date_draws_only_health(self) -> None:
        lane = run('const w = timeline.timelineWindow(api.funded, "2026-10-23", "weeks"); return timeline.laneOf(api.funded[2].goals[0].children[0].children[0], w, "2026-10-23");')
        self.assertEqual(sorted(lane), ["health"])  # type: ignore[arg-type]


class CalendarTests(unittest.TestCase):
    def test_a_month_starts_on_monday(self) -> None:
        m = run('return calendar.calendarMonth(filter.filterPriorities(api.funded, {}), "2026-10-23");')
        self.assertEqual((m["month"], m["earlier"], m["later"]), ("2026-10-01", "2026-09-01", "2026-11-01"))  # type: ignore[index]
        self.assertEqual([w[0]["date"] for w in m["weeks"]], ["2026-09-28", "2026-10-05", "2026-10-12", "2026-10-19", "2026-10-26"])  # type: ignore[index]
        self.assertEqual([d["inMonth"] for d in m["weeks"][0]], [False, False, False, True, True, True, True])  # type: ignore[index]
        self.assertEqual([d["date"] for w in m["weeks"] for d in w if d["today"]], ["2026-10-23"])  # type: ignore[index]

    def test_each_goal_date_sits_on_its_day(self) -> None:
        m = run('return calendar.calendarMonth(filter.filterPriorities(api.funded, {}), "2026-10-23", "2026-11-15");')
        days = {d["date"]: [(x["goal"]["id"], x["date"]["kind"]) for x in d["marks"]] for w in m["weeks"] for d in w if d["marks"]}  # type: ignore[index]
        self.assertEqual(len(m["weeks"]), 6)  # type: ignore[index]
        self.assertEqual(days, {"2026-11-06": [("XW-0003", "Promotion Milestone"), ("XW-0004", "Committed")], "2026-11-15": [("XW-0002", "Committed")], "2026-11-30": [("XW-0003", "Fantasy")]})

    def test_a_filter_draws_only_goals_that_match(self) -> None:
        m = run('return calendar.calendarMonth(filter.filterPriorities(api.funded, { q: "MLP" }), "2026-10-23", "2026-11-01");')
        marks = [(x["goal"]["id"], d["date"]) for w in m["weeks"] for d in w for x in d["marks"]]  # type: ignore[index]
        self.assertEqual(marks, [("XW-0004", "2026-11-06")])

    def test_a_day_shows_three_chips_and_counts_the_rest(self) -> None:
        self.assertEqual(run("return calendar.dayChips([1, 2, 3, 4, 5]);"), {"shown": [1, 2, 3], "more": [4, 5]})


class PopoverTests(unittest.TestCase):
    def place(self, anchor: dict, vw: int, vh: int, height: int = 150) -> dict:
        return run(f"return popover.placePopover({json.dumps(anchor)}, {height}, {{ width: {vw}, height: {vh} }});")  # type: ignore[return-value]

    def test_it_opens_beside_its_icon_on_the_right(self) -> None:
        self.assertEqual(self.place({"left": 200, "top": 160, "right": 218, "bottom": 178}, 1440, 900), {"left": 226, "top": 152, "width": 300})

    def test_with_no_room_on_the_right_it_opens_on_the_left(self) -> None:
        self.assertEqual(self.place({"left": 1150, "top": 160, "right": 1168, "bottom": 178}, 1440, 900)["left"], 1150 - 8 - 300)
        self.assertEqual(self.place({"left": 1050, "top": 160, "right": 1068, "bottom": 178}, 1100, 900)["left"], 1050 - 8 - 300)

    def test_with_no_room_on_either_side_it_opens_below(self) -> None:
        self.assertEqual(self.place({"left": 300, "top": 160, "right": 318, "bottom": 178}, 320, 900), {"left": 16, "top": 186, "width": 288})

    def test_it_stays_inside_the_bottom_edge(self) -> None:
        self.assertEqual(self.place({"left": 600, "top": 820, "right": 618, "bottom": 838}, 1440, 900)["top"], 900 - 16 - 150)

    def test_a_card_help_opens_beside_its_card(self) -> None:
        card = {"left": 96, "top": 147, "right": 636, "bottom": 291}
        q = {"left": 247, "top": 166, "right": 265, "bottom": 184}
        self.assertEqual(run(f"return popover.placePopover({json.dumps(q)}, 300, {{ width: 1440, height: 900 }}, {json.dumps(card)});")["left"], 644)  # type: ignore[index]
        right = {"left": 1006, "top": 147, "right": 1344, "bottom": 291}
        self.assertEqual(run(f"return popover.placePopover({json.dumps(q)}, 176, {{ width: 1440, height: 900 }}, {json.dumps(right)});")["left"], 1006 - 8 - 300)  # type: ignore[index]
        phone = {"left": 16, "top": 500, "right": 374, "bottom": 640}
        self.assertEqual(run(f"return popover.placePopover({json.dumps(q)}, 176, {{ width: 390, height: 900 }}, {json.dumps(phone)});"), {"left": 74, "top": 648, "width": 300})

    def test_its_width_is_one_number(self) -> None:
        self.assertEqual(run("return [popover.popoverWidth(1440), popover.popoverWidth(320)];"), [300, 288])


class LabelTests(unittest.TestCase):
    def test_the_range_names_a_year_only_outside_the_current_one(self) -> None:
        labels = run('return [["2026-09-28", "2026-12-04"], ["2026-09-28", "2027-04-05"], ["2027-04-21", "2027-06-27"], ["2025-12-29", "2027-01-03"]].map(([a, b]) => labels.rangeLabel(a, b, "2026-10-23"));')
        self.assertEqual(labels, ["Sep 28 – Dec 4", "Sep 28, 2026 – Apr 5, 2027", "Apr 21 – Jun 27, 2027", "Dec 29, 2025 – Jan 3, 2027"])

    def test_the_sizers_hold_the_longest_form_for_every_month(self) -> None:
        sizers = run('return labels.labelSizers("2026-10-23");')
        for month in ("Jan", "May", "Sep", "Dec"):
            self.assertIn(f"{month} 28, 2027 – {month} 28, 2028", sizers)
        for month in ("January", "May", "September", "December"):
            self.assertIn(f"{month} 2028", sizers)
        self.assertEqual(len(sizers), 24)


class ScrollTests(unittest.TestCase):
    def wheel(self, event: dict, left: int, max_left: int = 1000) -> object:
        return run(f"return scroll.wheelToScroll({json.dumps(event)}, {left}, {max_left});")

    def test_a_vertical_wheel_scrolls_sideways(self) -> None:
        self.assertEqual(self.wheel({"deltaX": 0, "deltaY": 100, "deltaMode": 0, "shiftKey": False}, 500), 100)
        self.assertEqual(self.wheel({"deltaX": 0, "deltaY": -3, "deltaMode": 1, "shiftKey": False}, 500), -48)

    def test_at_the_edge_a_vertical_wheel_scrolls_the_page(self) -> None:
        self.assertIsNone(self.wheel({"deltaX": 0, "deltaY": -100, "deltaMode": 0, "shiftKey": False}, 0))
        self.assertIsNone(self.wheel({"deltaX": 0, "deltaY": 100, "deltaMode": 0, "shiftKey": False}, 1000))

    def test_shift_and_a_vertical_wheel_scrolls_sideways(self) -> None:
        self.assertEqual(self.wheel({"deltaX": 0, "deltaY": 100, "deltaMode": 0, "shiftKey": True}, 500), 100)

    def test_a_sideways_swipe_is_left_to_the_browser(self) -> None:
        self.assertIsNone(self.wheel({"deltaX": 50, "deltaY": 10, "deltaMode": 0, "shiftKey": False}, 500))

    def test_the_arrows_move_one_week(self) -> None:
        self.assertEqual(run('return ["ArrowLeft", "ArrowRight", "ArrowUp", "a"].map((k) => scroll.arrowStep(k, 84));'), [-84, 84, None, None])

    def test_the_edge_fades_show_where_there_is_more(self) -> None:
        self.assertEqual(run("return [scroll.scrollEdges(0, 2000, 800), scroll.scrollEdges(600, 2000, 800), scroll.scrollEdges(1199.5, 2000, 800), scroll.scrollEdges(0, 800, 800)];"), [{"before": False, "after": True}, {"before": True, "after": True}, {"before": True, "after": False}, {"before": False, "after": False}])

    def test_a_drag_pans_once_it_passes_4_px(self) -> None:
        self.assertEqual(run("return [scroll.isDrag(3), scroll.isDrag(-5), scroll.dragLeft(500, 100, 160)];"), [False, True, 440])


class GoalPageTests(unittest.TestCase):
    def test_work_items_group_by_status_in_order(self) -> None:
        items = [{"id": "WI-0001", "status": "Completed"}, {"id": "WI-0002", "status": "In Progress"}, {"id": "WI-0003", "status": "Backlog"}, {"id": "WI-0004", "status": "In Progress"}, {"id": "WI-0009", "status": "Deleted"}]
        groups = run(f'return goalpage.groupWorkItems({json.dumps(items)}).map((g) => [g.status, g.items.map((i) => i.id)]);')
        self.assertEqual(groups, [["In Progress", ["WI-0002", "WI-0004"]], ["Backlog", ["WI-0003"]], ["Completed", ["WI-0001"]]])

    def test_an_event_value_reads_as_words(self) -> None:
        values = run('return [goalpage.eventValue(null), goalpage.eventValue("GREEN"), goalpage.eventValue(3), goalpage.eventValue({ steps: [1, 2], criteria: "x" }), goalpage.eventValue([{ repo: "github.com/tig/goalie" }])];')
        self.assertEqual(values, ["None", "GREEN", "3", "Path to Green, 2 steps", "github.com/tig/goalie"])

    def test_a_field_reads_as_its_spec_words(self) -> None:
        self.assertEqual(run('return ["due_date", "date_type", "path_to_green", "original_committed_date", "comment", "status"].map(goalpage.fieldLabel);'), ["Due Date", "Date Type", "Path to Green", "Original Committed Date", "Comment", "Status"])

    def test_an_actor_field_reads_as_the_name(self) -> None:
        self.assertEqual(run('return goalpage.eventValue("tig", "owner", { actors: page("XW-0003").actors });'), "Tig")

    def test_the_date_bar_spans_start_today_and_every_date(self) -> None:
        bar = run('return goalpage.dateBar("2026-10-23", "2026-10-23", [{ date: "2026-11-06", kind: "Promotion Milestone" }, { date: "2026-11-30", kind: "Fantasy" }]);')
        self.assertEqual(bar["start"], 0)  # type: ignore[index]
        self.assertEqual(bar["today"], 0)  # type: ignore[index]
        self.assertEqual([round(m["at"]) for m in bar["marks"]], [37, 100])  # type: ignore[index]

    def test_date_bar_labels_that_would_touch_drop_to_a_second_row(self) -> None:
        labels = '[{ at: 0, text: "In Progress since Oct 24", align: "start" }, { at: 37, text: "Nov 6", align: "center" }, { at: 100, text: "Nov 30", align: "end" }]'
        self.assertEqual(run(f"return goalpage.labelPlaces({labels}, 310).map((p) => p.row);"), [0, 1, 0])  # a phone
        self.assertEqual(run(f"return goalpage.labelPlaces({labels}, 990).map((p) => p.row);"), [0, 0, 0])  # 1440

    def test_date_bar_labels_stay_inside_the_bar(self) -> None:
        # tig/goalie#62: on XW-0001 the start label ran past the card's right edge and the first date past its left.
        labels = '[{ at: 0, text: "Oct 1", align: "center" }, { at: 72, text: "In Progress since Today", align: "start" }, { at: 100, text: "Today", align: "center" }]'
        places = run(f"return goalpage.labelPlaces({labels}, 268);")
        widths = [5 * 7, 23 * 7, 5 * 7]
        for p, w in zip(places, widths):  # type: ignore[arg-type]
            self.assertGreaterEqual(p["left"], 0)
            self.assertLessEqual(p["left"] + w, 268)

    def test_a_goal_never_in_progress_has_no_start_on_the_bar(self) -> None:
        bar = run('return goalpage.dateBar(null, "2026-10-25", [{ date: "2026-12-11", kind: "Committed" }]);')
        self.assertEqual((bar["start"], bar["today"], [round(m["at"]) for m in bar["marks"]]), (None, 0, [100]))  # type: ignore[index]

    def test_a_date_before_the_start_widens_the_bar(self) -> None:
        bar = run('return goalpage.dateBar("2026-10-23", "2026-10-23", [{ date: "2026-10-01", kind: "Committed" }]);')
        self.assertEqual((bar["marks"][0]["at"], bar["start"], bar["today"]), (0, 100, 100))  # type: ignore[index]

    def test_events_of_one_write_group_into_one_row(self) -> None:
        events = [
            {"sequence": 5, "timestamp": "t2", "actor": "tig", "field": "comment", "reason": "Hi", "entity": "XW-0003"},
            {"sequence": 4, "timestamp": "t1", "actor": "chelsea", "field": "health", "old": "GREEN", "reason": "Late", "entity": "XW-0003"},
            {"sequence": 3, "timestamp": "t1", "actor": "chelsea", "field": "path_to_green", "reason": "Late", "entity": "XW-0003"},
            {"sequence": 2, "timestamp": "t0", "actor": "chelsea", "field": "summary", "old": None, "reason": "Seeded", "entity": "XW-0003"},
            {"sequence": 1, "timestamp": "t0", "actor": "chelsea", "field": "owner", "old": None, "reason": "Seeded", "entity": "XW-0003"},
        ]
        rows = run(f"return goalpage.groupEvents({json.dumps(events)}).map((g) => [g.events.map((e) => e.sequence), g.created]);")
        self.assertEqual(rows, [[[5], False], [[4, 3], False], [[2, 1], True]])

    def test_an_in_progress_create_is_still_one_created_row(self) -> None:
        events = [
            {"sequence": 3, "timestamp": "t0", "actor": "chelsea", "field": "state", "old": "Backlog", "new": "In Progress", "reason": "New goal", "entity": "XW-0013"},
            {"sequence": 2, "timestamp": "t0", "actor": "chelsea", "field": "summary", "old": None, "new": "Ship it", "reason": "New goal", "entity": "XW-0013"},
            {"sequence": 1, "timestamp": "t0", "actor": "chelsea", "field": "owner", "old": None, "new": "chelsea", "reason": "New goal", "entity": "XW-0013"},
        ]
        self.assertEqual(run(f"return goalpage.groupEvents({json.dumps(events)}).map((g) => [g.events.length, g.created]);"), [[3, True]])

    def test_a_created_row_lists_each_field_once_at_its_final_value(self) -> None:
        events = [
            {"sequence": 3, "entity": "XW-0013", "field": "state", "old": "Backlog", "new": "In Progress"},
            {"sequence": 2, "entity": "XW-0013", "field": "summary", "old": None, "new": "Ship it"},
            {"sequence": 1, "entity": "XW-0013", "field": "state", "old": None, "new": "Backlog"},
        ]
        self.assertEqual(run(f"return goalpage.createdFields({json.dumps(events)}).map((e) => [e.field, e.new]);"), [["state", "In Progress"], ["summary", "Ship it"]])

    def test_a_created_row_lists_this_goal_before_the_others(self) -> None:
        events = [
            {"sequence": 3, "entity": "XW-0014", "field": "health", "old": None, "new": "GREEN"},
            {"sequence": 2, "entity": "XW-0015", "field": "summary", "old": None, "new": "Ship it"},
            {"sequence": 1, "entity": "XW-0014", "field": "summary", "old": None, "new": "Commit"},
        ]
        self.assertEqual(run(f"return goalpage.createdFields({json.dumps(events)}, 'XW-0015').map((e) => e.sequence);"), [2, 3, 1])

    def test_a_promote_is_one_row_naming_the_milestone_it_completed(self) -> None:
        w = {"timestamp": "t1", "actor": "chelsea", "reason": "Met"}
        events = [
            {**w, "sequence": 9, "entity": "XW-0013", "field": "promotion_milestone", "old": "XW-0012", "new": None},
            {**w, "sequence": 8, "entity": "XW-0013", "field": "date_type", "old": "Ambition", "new": "Committed"},
            {**w, "sequence": 7, "entity": "XW-0012", "field": "state", "old": "In Progress", "new": "Completed"},
            {**w, "sequence": 6, "entity": "XW-0012", "field": "health", "old": None, "new": "GREEN"},
            {**w, "sequence": 5, "entity": "XW-0012", "field": "state", "old": "Backlog", "new": "In Progress"},
            {"sequence": 4, "timestamp": "t0", "actor": "chelsea", "reason": "New goal", "entity": "XW-0013", "field": "summary", "old": None, "new": "Ship it"},
        ]
        rows = run(f"return goalpage.groupEvents({json.dumps(events)}).map((g) => [g.events.length, g.promoted]);")
        self.assertEqual(rows, [[5, {"milestone": "XW-0012"}], [1, None]])

    def test_a_former_milestone_is_named_by_its_latest_summary(self) -> None:
        events = [
            {"sequence": 3, "entity": "XW-0012", "field": "summary", "old": "Commit", "new": "Commit a date"},
            {"sequence": 2, "entity": "XW-0013", "field": "summary", "old": None, "new": "Ship it"},
            {"sequence": 1, "entity": "XW-0012", "field": "summary", "old": None, "new": "Commit"},
        ]
        self.assertEqual(run(f"return goalpage.historyNames({json.dumps(events)});"), {"XW-0012": "Commit a date", "XW-0013": "Ship it"})

    def test_the_read_only_line_reads_as_g25(self) -> None:
        cases = [(["Chelsea"], False), (["Chelsea", "Tig"], False), (["Chelsea", "Tig", "Ann"], False), (["Chelsea", "Tig", "Ann"], True)]
        self.assertEqual(run(f"return {json.dumps(cases)}.map(([n, m]) => goalpage.changeLine(n, m));"), [
            "Chelsea can change this goal. You can comment.",
            "Chelsea and Tig can change this goal. You can comment.",
            "Chelsea, Tig, and Ann can change this goal. You can comment.",
            "Chelsea, Tig, Ann, or an owner of a goal above it can change this goal. You can comment.",
        ])

    def test_a_promote_that_makes_the_next_milestone_is_promoted_not_created(self) -> None:
        w = {"timestamp": "t1", "actor": "chelsea", "reason": "Plan drafted"}
        events = [
            {**w, "sequence": 6, "entity": "XW-0003", "field": "promotion_milestone", "old": "XW-0004", "new": "XW-0021"},
            {**w, "sequence": 5, "entity": "XW-0003", "field": "date_type", "old": "Fantasy", "new": "Ambition"},
            {**w, "sequence": 4, "entity": "XW-0021", "field": "summary", "old": None, "new": "Commit"},
            {**w, "sequence": 3, "entity": "XW-0004", "field": "state", "old": "In Progress", "new": "Completed"},
        ]
        self.assertEqual(run(f"return goalpage.groupEvents({json.dumps(events)}).map((g) => [g.created, g.promoted]);"), [[False, {"milestone": "XW-0004"}]])

    def test_an_older_page_joins_the_history_once_and_one_save_stays_one_row(self) -> None:
        w = {"timestamp": "t1", "actor": "chelsea", "reason": "Met", "entity": "XW-0003"}
        newer = [{**w, "sequence": 9, "field": "state", "old": "In Progress", "new": "Completed"}, {**w, "sequence": 8, "field": "health", "old": "GREEN", "new": None}]
        older = [{**w, "sequence": 8, "field": "health", "old": "GREEN", "new": None}, {**w, "sequence": 7, "field": "date_type", "old": "Ambition", "new": "Committed"}, {"sequence": 6, "timestamp": "t0", "actor": "tig", "reason": "Hi", "entity": "XW-0003", "field": "comment", "new": "Hi"}]
        got = run(f"const all = goalpage.joinPages({json.dumps(newer)}, {json.dumps(older)}); return [all.map((e) => e.sequence), goalpage.groupEvents(all).map((g) => g.events.length)];")
        self.assertEqual(got, [[9, 8, 7, 6], [3, 1]])

    def test_a_path_to_green_change_says_what_changed_in_it(self) -> None:
        # GP2-9, GL5: never "Path to Green, 1 step -> Path to Green, 1 step".
        old = {"steps": [{"text": "Load the tree", "owner": "tig", "date": "2026-11-06"}], "criteria": "Loaded", "trigger": "Late"}
        new = {"steps": [{"text": "Load the tree", "owner": "chelsea", "date": "2026-11-13"}, {"text": "Check it", "owner": "tig", "date": "2026-11-20"}], "criteria": "Loaded and checked", "trigger": "Late"}
        names = {"actors": {"tig": {"name": "Tig"}, "chelsea": {"name": "Chelsea"}}}
        got = run(f"return goalpage.ptgChanges({json.dumps(old)}, {json.dumps(new)}, {json.dumps(names)});")
        self.assertEqual(got, ["Step 1 owner Tig → Chelsea", "Step 1 date Nov 6, 2026 → Nov 13, 2026", "Step 2 added: Check it", "When it is On track again: Loaded → Loaded and checked"])
        self.assertEqual(run(f"return goalpage.ptgChanges(null, {json.dumps(old)}, {json.dumps(names)});"), ["Step 1 added: Load the tree", "When it is On track again: Loaded", "What makes it Off track: Late"])
        self.assertEqual(run(f"return goalpage.ptgChanges({json.dumps(old)}, null, {json.dumps(names)});"), ["Path to Green cleared"])

    def test_activity_chips_split_comments_from_changes(self) -> None:
        events = [{"sequence": 3, "field": "comment"}, {"sequence": 2, "field": "health"}, {"sequence": 1, "field": "comment"}]
        got = run(f"return ['All', 'Comments', 'Changes'].map((c) => goalpage.activity({json.dumps(events)}, c).map((e) => e.sequence));")
        self.assertEqual(got, [[3, 2, 1], [3, 1], [2]])

    def test_a_value_reads_as_names_and_dates(self) -> None:
        ctx = {"actors": {"tig": {"name": "Tig"}}, "names": {"PRI-3": "Priority 3 Run Excaliwire on GOALIE", "excaliwire": "Excaliwire"}}
        v = run(f'const c = {json.dumps(ctx)}; return [goalpage.eventValue("2026-11-30", "due_date", c), goalpage.eventValue("PRI-3", "priority", c), goalpage.eventValue("excaliwire", "org_unit", c), goalpage.eventValue("tig", "owner", c), goalpage.eventValue("organization-wide", "visibility", c)];')
        self.assertEqual(v, ["Nov 30, 2026", "Priority 3 Run Excaliwire on GOALIE", "Excaliwire", "Tig", "Organization-wide"])

    def test_the_team_view_groups_by_owner_then_status(self) -> None:
        items = [{"id": "WI-1", "owner": "qa", "status": "Backlog"}, {"id": "WI-2", "owner": "chelsea", "status": "In Progress"}, {"id": "WI-3", "owner": "qa", "status": "In Progress"}, {"id": "WI-4", "owner": "qa", "status": "Deleted"}]
        actors = {"qa": {"id": "qa", "name": "QA", "kind": "agent"}, "chelsea": {"id": "chelsea", "name": "Chelsea", "kind": "human"}}
        q = run(f"return goalpage.queues({json.dumps(items)}, {json.dumps(actors)}, 'chelsea').map((q) => [q.owner.id, q.groups.map((g) => [g.status, g.items.map((i) => i.id)])]);")
        self.assertEqual(q, [["chelsea", [["In Progress", ["WI-2"]]]], ["qa", [["In Progress", ["WI-3"]], ["Backlog", ["WI-1"]]]]])

    def test_the_queue_order_holds_from_page_load(self) -> None:
        self.assertEqual(run('return [goalpage.keepOrder(null, ["bob", "ann"]), goalpage.keepOrder(["bob", "ann"], ["ann", "cat", "bob"])];'), [["bob", "ann"], ["bob", "ann", "cat"]])

    def test_people_with_work_in_progress_come_first(self) -> None:
        items = [{"id": "1", "owner": "ann", "status": "Completed"}, {"id": "2", "owner": "bob", "status": "In Progress"}, {"id": "3", "owner": "me", "status": "Backlog"}, {"id": "4", "owner": "cat", "status": "In Progress"}]
        actors = {k: {"id": k, "name": k.title(), "kind": "human"} for k in ("ann", "bob", "cat", "me")}
        self.assertEqual(run(f"return goalpage.queues({json.dumps(items)}, {json.dumps(actors)}, 'me').map((q) => q.owner.id);"), ["bob", "cat", "me", "ann"])

    def test_health_with_a_path_to_green_is_one_update(self) -> None:
        b = run('const g = page("XW-0003").goal; return commands.healthBatch(g, "YELLOW", { steps: [{ text: "Load the tree", owner: "chelsea", date: "2026-10-30" }], criteria: "Tree loaded", trigger: "Not loaded by Nov 2" }, "Seed is late");')
        self.assertEqual(b, {"commands": [{"op": "update", "kind": "goal", "id": "XW-0003", "base_version": 1, "fields": {"health": "YELLOW", "path_to_green": {"steps": [{"text": "Load the tree", "owner": "chelsea", "date": "2026-10-30"}], "criteria": "Tree loaded", "trigger": "Not loaded by Nov 2"}}, "reason": "Seed is late"}]})

    def test_back_to_green_drops_the_path_to_green(self) -> None:
        b = run('return commands.healthBatch(page("XW-0001").goal, "GREEN", null, "Done");')
        self.assertEqual(b["commands"][0]["fields"], {"health": "GREEN", "path_to_green": None})  # type: ignore[index]

    def test_a_slip_sets_the_changed_due_date_with_health(self) -> None:
        b = run('const g = page("XW-0001").goal; return commands.slipBatch(g, "2026-11-20", "RED", g.path_to_green, "Canon slipped");')
        self.assertEqual(sorted(b["commands"][0]["fields"]), ["changed_due_date", "health", "path_to_green"])  # type: ignore[index]
        self.assertEqual(b["commands"][0]["fields"]["changed_due_date"], "2026-11-20")  # type: ignore[index]

    def test_a_pull_in_sets_only_an_earlier_changed_due_date(self) -> None:
        # tig/goalie#64: health and the Path to Green stay as they are.
        b = run('const g = page("XW-0001").goal; return commands.pullInBatch(g, "2026-11-05", "Done ahead");')
        self.assertEqual(b["commands"][0]["fields"], {"changed_due_date": "2026-11-05"})  # type: ignore[index]
        self.assertEqual(b["commands"][0]["reason"], "Done ahead")  # type: ignore[index]

    def test_a_pull_in_refuses_a_later_date_and_names_the_slip(self) -> None:
        # QA item 1: the panel saved Nov 6 to Nov 20 as a pull-in. Today is 2026-10-23.
        got = run('return [["2026-11-20", "2026-11-06", "2026-10-22", "", "2026-11-01", "2026-10-23"].map((d) => commands.pullInProblem("2026-11-06", d, "2026-10-23"))];')
        self.assertEqual(got[0], [  # type: ignore[index]
            "A pull-in moves the date earlier than Nov 6. For a later date, record a slip.",
            "A pull-in moves the date earlier than Nov 6. For a later date, record a slip.",
            "A pull-in moves the date no earlier than today, Oct 23.",
            "Choose a date.",
            "",
            "",
        ])

    def test_the_date_row_is_named_for_the_date_it_shows(self) -> None:
        # QA item 3: an Ambition goal's row shows its Promotion Milestone's date, so it is not labelled Committed Date.
        self.assertEqual(run('return ["Committed", "Promotion Milestone"].map(goalpage.judgedLabel);'), ["Committed Date", "Promotion Milestone"])

    def test_a_changed_due_date_reads_as_a_slip_or_a_pull_in(self) -> None:
        # QA item 7: "Changed Due Date: None -> Nov 20" read as nothing. The first change starts from the committed date.
        got = run('return [goalpage.dateMove(null, "2026-11-03", "2026-11-06"), goalpage.dateMove(null, "2026-11-20", "2026-11-06"), goalpage.dateMove("2026-11-20", "2026-11-10", "2026-11-06")];')
        self.assertEqual(got, ["Pull-in: Nov 6, 2026 → Nov 3, 2026", "Slip: Nov 6, 2026 → Nov 20, 2026", "Pull-in: Nov 20, 2026 → Nov 10, 2026"])

    def test_promoting_fantasy_makes_a_new_milestone_first(self) -> None:
        b = run('const g = page("XW-0003").goal; return commands.promoteToAmbition(g, { summary: "Commit a date for the launch", due_date: "2026-12-01", owner: "chelsea" }, "2026-12-15", "Plan is clearer", "Milestone (Commit)");')
        c = b["commands"]  # type: ignore[index]
        self.assertEqual([x["op"] for x in c], ["create", "update"])
        self.assertEqual((c[0]["ref"], c[0]["fields"]["type"], c[0]["fields"]["date_type"]), ("$m", "Milestone (Commit)", "Committed"))
        self.assertEqual(c[1]["fields"], {"date_type": "Ambition", "promotion_milestone": "$m", "due_date": "2026-12-15"})
        self.assertEqual(c[0]["fields"]["parent"], "XW-0003")  # Q18: the next milestone sits under its goal, as New goal's does

    def test_promoting_fantasy_completes_the_met_milestone_first(self) -> None:
        c = run('return commands.promoteToAmbition(page("XW-0003").goal, { summary: "Next", due_date: "2026-12-01", owner: "chelsea" }, "2026-11-30", "Met", "Milestone (Commit)", { id: "XW-0004", version: 2 }).commands;')
        self.assertEqual([(x["op"], x.get("ref") or x.get("id")) for x in c], [("update", "XW-0004"), ("create", "$m"), ("update", "XW-0003")])  # type: ignore[union-attr]
        self.assertEqual(c[0]["fields"], {"state": "Completed"})  # type: ignore[index]

    def test_promoting_ambition_to_committed_completes_the_milestone_first(self) -> None:
        b = run('const g = { ...page("XW-0003").goal, date_type: "Ambition" }; return commands.promoteToCommitted(g, { id: "XW-0004", version: 3 }, "2026-11-30", "At Pencil");')
        c = b["commands"]  # type: ignore[index]
        self.assertEqual((c[0]["id"], c[0]["base_version"], c[0]["fields"], c[0]["reason"]), ("XW-0004", 3, {"state": "Completed"}, "At Pencil"))
        self.assertEqual((c[1]["id"], c[1]["fields"]), ("XW-0003", {"date_type": "Committed", "promotion_milestone": None}))

    def test_humans_are_the_human_actors(self) -> None:
        self.assertEqual(run('return goalpage.humans({ a: { id: "a", name: "A", kind: "human" }, b: { id: "b", name: "B", kind: "agent" } }).map((x) => x.id);'), ["a"])

    def test_close_and_pursue_set_the_state(self) -> None:
        c = run('const g = page("XW-0003").goal; return [commands.closeBatch(g, "Did Not Meet", "Dropped").commands[0].fields, commands.pursueBatch({ ...g, state: "Backlog" }, "GREEN", "Starting").commands[0].fields];')
        self.assertEqual(c, [{"state": "Did Not Meet", "health": None}, {"state": "In Progress", "health": "GREEN"}])  # review D3: a close clears health; History keeps it

    def test_promote_and_close_clears_health_as_it_closes(self) -> None:
        c = run('const g = { ...page("XW-0003").goal, date_type: "Ambition" }; return commands.promoteAndClose(g, { id: "XW-0004", version: 3, state: "In Progress" }, "Completed", "Shipped").commands.at(-1).fields;')
        self.assertEqual(c, {"state": "Completed", "health": None})

    def test_fields_send_only_what_changed(self) -> None:
        b = run('const g = page("XW-0003").goal; return commands.fieldsBatch(g, { ...g, severity: "sev2", plan: g.plan }, "Lower");')
        self.assertEqual(b["commands"][0]["fields"], {"severity": "sev2"})  # type: ignore[index]

    def test_a_comment_is_one_comment_command(self) -> None:
        self.assertEqual(run('return commands.commentBatch("goal", "XW-0003", " Looks right. ");'), {"commands": [{"op": "comment", "kind": "goal", "id": "XW-0003", "text": "Looks right."}]})

    def test_a_sub_goal_on_its_parents_date_sends_no_date(self) -> None:
        b = run('return commands.subGoalBatch(page("XW-0003").goal, { summary: "Load the tree", owner: "chelsea" }, TYPES);')
        self.assertEqual(b, {"commands": [{"op": "create", "kind": "goal", "ref": "$s1", "fields": {"summary": "Load the tree", "owner": "chelsea", "parent": "XW-0003", "type": "Milestone (Launch)", "org_unit": "excaliwire", "level": "Company", "severity": "sev1", "origination": "New", "visibility": "organization-wide", "plan_maturity": "Crayon", "state": "Backlog"}, "reason": "Sub-goal of XW-0003"}]})

    def test_a_committed_sub_goal_sends_its_own_plan(self) -> None:
        # tig/goalie#65: a sub-goal with its own Committed date needs a Plan at Pencil, so the form sends the plan with the date.
        b = run('return commands.subGoalBatch(page("XW-0004").goal, { summary: "Open a goal", owner: "chelsea", date: { due_date: "2026-12-01", date_type: "Committed" }, plan: { plan: "docs/plans/open.md", plan_maturity: "Pencil" } }, TYPES);')
        f = b["commands"][0]["fields"]  # type: ignore[index]
        self.assertEqual((f["date_type"], f["plan"], f["plan_maturity"]), ("Committed", "docs/plans/open.md", "Pencil"))

    def test_an_uncommitted_sub_goal_brings_its_own_milestone_in_the_create_order(self) -> None:
        b = run('return commands.subGoalBatch(page("XW-0004").goal, { summary: "Open a goal", owner: "chelsea", date: { due_date: "2026-12-01", date_type: "Ambition" }, milestone: { summary: "Commit a date for Open a goal", due_date: "2026-11-20", owner: "chelsea" } }, TYPES);')
        c = b["commands"]  # type: ignore[index]
        self.assertEqual([(x["op"], x.get("ref") or x.get("id")) for x in c], [("create", "$m1"), ("create", "$s1"), ("update", "$m1")])
        self.assertEqual(c[1]["fields"]["promotion_milestone"], "$m1")
        self.assertEqual((c[2]["base_version"], c[2]["fields"]), (1, {"parent": "$s1"}))

    def test_a_work_item_is_filed(self) -> None:
        b = run('return commands.workItemBatch("XW-0003", { title: "Draw the board", owner: "frontend-engineer", status: "In Progress", due_date: null });')
        self.assertEqual(b, {"commands": [{"op": "create", "kind": "work_item", "fields": {"goal": "XW-0003", "title": "Draw the board", "owner": "frontend-engineer", "status": "In Progress", "due_date": None}, "reason": "Filed"}]})

    def test_ticking_a_work_item_is_a_status_change_with_a_reason(self) -> None:
        b = run('return commands.workItemStatusBatch({ id: "WI-0001", version: 1 }, "Completed", "Shipped");')
        self.assertEqual(b, {"commands": [{"op": "update", "kind": "work_item", "id": "WI-0001", "base_version": 1, "fields": {"status": "Completed"}, "reason": "Shipped"}]})

    def test_editing_a_work_item_sends_only_the_changed_fields_with_a_reason(self) -> None:
        item = '{ id: "WI-0001", version: 3, title: "Draw the board", owner: "chelsea", due_date: null }'
        b = run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board again", owner: "chelsea", due_date: "2026-11-20" }}, "Tig asked");')
        self.assertEqual(b, {"commands": [{"op": "update", "kind": "work_item", "id": "WI-0001", "base_version": 3, "fields": {"title": "Draw the board again", "due_date": "2026-11-20"}, "reason": "Tig asked"}]})
        self.assertIsNone(run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", due_date: null }}, "No change");'))

    def test_editing_a_work_item_sends_a_changed_start_date(self) -> None:
        """#73: a start date is sent when it changes. An item read before start_date existed has none."""
        item = '{ id: "WI-0001", version: 3, title: "Draw the board", owner: "chelsea", due_date: "2026-11-20" }'
        b = run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", start_date: "2026-11-10", due_date: "2026-11-20" }}, "Work starts");')
        self.assertEqual(b["commands"][0]["fields"], {"start_date": "2026-11-10"})  # type: ignore[index]
        self.assertIsNone(run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", start_date: null, due_date: "2026-11-20" }}, "No change");'))

    def test_editing_a_work_item_sends_a_changed_description(self) -> None:
        """A description is sent when it changes. Blank is null, the same as none."""
        item = '{ id: "WI-0001", version: 3, title: "Draw the board", owner: "chelsea", due_date: null, description: null }'
        b = run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", due_date: null, description: "Use the pastel tokens." }}, "Said more");')
        self.assertEqual(b["commands"][0]["fields"], {"description": "Use the pastel tokens."})  # type: ignore[index]
        self.assertIsNone(run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", due_date: null, description: null }}, "No change");'))

    def test_a_work_row_shows_the_first_line_of_the_description_as_text(self) -> None:
        got = run(r"""return [goalpage.descriptionLine("## Repro\n\nOpen Home."), goalpage.descriptionLine("- **Got** a blank page\n- more"), goalpage.descriptionLine("  \n"), goalpage.descriptionLine(null)];""")
        self.assertEqual(got, ["Repro", "Got a blank page", "", ""])

    def test_an_edit_can_send_links(self) -> None:
        """The edit save sends links when a chosen issue or pull request is added."""
        item = '{ id: "WI-0001", version: 3, title: "Draw the board", owner: "chelsea", due_date: null, links: null }'
        issued = "https://github.com/tig/goalie/issues/72"
        pulled = "https://github.com/tig/goalie/pull/80"
        issue = run(f'return commands.workItemFieldsBatch({item}, {{ title: "Draw the board", owner: "chelsea", due_date: null, links: [{json.dumps(issued)}] }}, "Attach");')
        pull = run(f'return commands.workItemFieldsBatch({item}, {{ title: "Ship #72", owner: "chelsea", due_date: null, links: [{json.dumps(pulled)}] }}, "Attach");')
        self.assertEqual(issue["commands"][0]["fields"], {"links": [issued]})  # type: ignore[index]
        self.assertEqual(pull["commands"][0]["fields"], {"title": "Ship #72", "links": [pulled]})  # type: ignore[index]

    def test_a_human_may_edit_any_work_item_and_an_agent_only_its_own(self) -> None:
        # rules.ts: a human writes any work item; an agent writes only the ones it owns (agent-own-work-items).
        got = run("""
          const item = { owner: "frontend-engineer" };
          return [
            goalpage.mayEditWorkItem({ id: "chelsea", kind: "human" }, item),
            goalpage.mayEditWorkItem({ id: "frontend-engineer", kind: "agent" }, item),
            goalpage.mayEditWorkItem({ id: "backend-engineer", kind: "agent" }, item),
          ];
        """)
        self.assertEqual(got, [True, True, False])

    FORM = {
        "summary": "Launch the goal page", "description": "", "owner": "chelsea", "priority": "PRI-3",
        "due_date": "2027-02-28", "date_type": "Fantasy", "health": "GREEN", "path_to_green": None, "plan": None, "plan_maturity": "Watercolor",
        "more": {"type": "Milestone (Launch)", "severity": "sev2", "state": "In Progress", "origination": "New", "level": "Company", "visibility": "organization-wide", "org_unit": "excaliwire"},
        "milestone": {"summary": "Commit a date for Launch the goal page", "due_date": "2026-11-20", "owner": "chelsea"},
        "milestoneType": "Milestone (Commit)",
        "subGoals": [
            {"summary": "Draw the header", "owner": "chelsea"},
            {"summary": "Wire the panels", "owner": "tig", "date": {"due_date": "2027-01-15", "date_type": "Ambition"}, "milestone": {"summary": "Commit a date for Wire the panels", "due_date": "2026-12-01", "owner": "tig"}},
        ],
        "workItems": [{"title": "Sketch it", "goal": 1, "owner": "frontend-engineer", "due_date": None}],
    }

    def test_a_save_answered_with_a_page_not_json_says_so_in_plain_words(self) -> None:
        data = (MODEL.parent / "data.ts").as_uri()
        script = f"""import {{ postCommands }} from "{data}";
globalThis.fetch = async () => new Response("<html>Bad Gateway</html>", {{ status: 502, statusText: "Bad Gateway" }});
const a = await postCommands({{ commands: [] }});
globalThis.fetch = async () => {{ throw new TypeError("Failed to fetch"); }};
const b = await postCommands({{ commands: [] }});
process.stdout.write(JSON.stringify([a.body.message, b.body.message]));"""
        proc = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30, cwd=MODEL.parents[2])
        self.assertEqual(json.loads(proc.stdout or "null"), ["The server could not take the save (502). Try again.", "GOALIE could not reach the server. Try again."], proc.stderr)

    def test_an_answer_with_a_reason_and_no_message_still_says_why(self) -> None:
        got = run('return [commands.commandsAnswer({ error: "forbidden", reason: "No verified actor." }), commands.commandsAnswer({ ok: true, ids: {} })];')
        self.assertEqual(got, [{"ok": False, "at": 0, "error": "bad_command", "message": "No verified actor."}, {"ok": True, "ids": {}}])

    def test_a_command_the_check_could_not_run_is_not_a_fix(self) -> None:
        answer = {"ok": False, "at": 0, "error": "invalid", "violations": [{"rule": "required-field", "message": "Summary is required.", "field": "summary"}],
                  "all": [{"rule": "required-field", "message": "Summary is required.", "field": "summary", "at": 0}, {"rule": "not-checked", "message": "not checked yet: it names $m, whose create was refused", "at": 1}]}
        got = run(f"const a = {json.dumps(answer)}; const b = commands.createBatch({json.dumps(self.FORM)}); return [commands.refusals(a, b).map((v) => v.rule), commands.notChecked(a)];")
        self.assertEqual(got, [["required-field"], 1])

    def test_a_save_says_what_happened_naming_the_new_key(self) -> None:
        ev = lambda kind, ent, field: {"entity_kind": kind, "entity": ent, "field": field, "old": None, "new": "x"}
        cases = [
            ("subgoal", {"ok": True, "ids": {"$s1": "XW-0020"}, "events": []}, {}),
            ("workitem", {"ok": True, "ids": {}, "events": [ev("work_item", "WI-0050", "title")]}, {}),
            ("promote", {"ok": True, "ids": {"$m": "XW-0021"}, "events": []}, {"to": "Ambition"}),
            ("promote", {"ok": True, "ids": {}, "events": []}, {"to": "Committed"}),
            ("close", {"ok": True, "ids": {}, "events": []}, {"state": "Completed Late"}),
            ("promote-close", {"ok": True, "ids": {}, "events": []}, {"state": "Completed"}),
            ("slip", {"ok": True, "ids": {}, "events": []}, {"date": "Dec 4, 2026"}),
            ("pull-in", {"ok": True, "ids": {}, "events": []}, {"date": "Nov 5, 2026"}),
        ]
        self.assertEqual(run(f"return {json.dumps(cases)}.map(([k, a, x]) => commands.savedStatus(k, a, x));"), [
            "Added XW-0020 under this goal.",
            "Added WI-0050 to this goal.",
            "Promoted to Ambition. XW-0021 is the next Promotion Milestone.",
            "Promoted to Committed.",
            "Closed as Completed Late.",
            "Promoted to Committed and closed as Completed.",
            "Recorded a slip to Dec 4, 2026.",
            "Recorded a pull-in to Nov 5, 2026.",
        ])

    def test_reordering_priorities_sends_one_batch_of_the_ranks_that_changed(self) -> None:
        ps = [{"id": "PRI-1", "rank": 1, "version": 3}, {"id": "PRI-2", "rank": 2, "version": 1}, {"id": "PRI-3", "rank": 3, "version": 5}]
        b = run(f"return commands.rankBatch({json.dumps(ps)}, ['PRI-1', 'PRI-3', 'PRI-2'], 'Ship first');")
        self.assertEqual(b, {"commands": [
            {"op": "update", "kind": "priority", "id": "PRI-3", "base_version": 5, "fields": {"rank": 2}, "reason": "Ship first"},
            {"op": "update", "kind": "priority", "id": "PRI-2", "base_version": 1, "fields": {"rank": 3}, "reason": "Ship first"},
        ]})

    def test_a_dropped_priority_lands_at_the_drop_line(self) -> None:
        got = run("return [commands.moveTo(['a', 'b', 'c'], 'a', 3), commands.moveTo(['a', 'b', 'c'], 'c', 0), commands.moveTo(['a', 'b', 'c'], 'b', 1), commands.moveTo(['a', 'b', 'c'], 'b', 2)];")
        self.assertEqual(got, [["b", "c", "a"], ["c", "a", "b"], ["a", "b", "c"], ["a", "b", "c"]])

    def test_a_priority_moves_one_place_with_the_keyboard(self) -> None:
        got = run("return [commands.moveIn(['a', 'b', 'c'], 'c', -1), commands.moveIn(['a', 'b', 'c'], 'a', -1), commands.moveIn(['a', 'b', 'c'], 'a', 1)];")
        self.assertEqual(got, [["a", "c", "b"], ["a", "b", "c"], ["b", "a", "c"]])

    def test_a_keyboard_move_keeps_focus_on_the_handle(self) -> None:
        # Rule 35: the next arrow must move the Priority again, so a keyboard move does not send focus to the Reason line. A drop does.
        got = run("return [commands.focusAfterMove('key'), commands.focusAfterMove('pointer')];")
        self.assertEqual(got, ["handle", "reason"])

    def test_a_new_goal_is_sent_in_the_create_order(self) -> None:
        b = run(f"return commands.createBatch({json.dumps(self.FORM)});")
        steps = [(c["op"], c["kind"], c.get("ref") or c.get("id")) for c in b["commands"]]  # type: ignore[index]
        self.assertEqual(steps, [
            ("create", "goal", "$m"), ("create", "goal", "$m1"), ("create", "goal", "$goal"), ("update", "goal", "$m"),
            ("create", "goal", "$s1"), ("create", "goal", "$s2"), ("update", "goal", "$m1"), ("create", "work_item", None),
        ])

    def test_a_new_promotion_milestone_is_pursued_with_the_goals_health(self) -> None:
        c = run(f"return commands.createBatch({json.dumps(self.FORM)}).commands;")
        self.assertEqual(c[0]["fields"]["state"], "Backlog")  # type: ignore[index]
        self.assertEqual((c[3]["base_version"], c[3]["fields"]), (1, {"parent": "$goal", "state": "In Progress", "health": "GREEN"}))  # type: ignore[index]

    def test_each_create_names_its_refs(self) -> None:
        c = run(f"return commands.createBatch({json.dumps(self.FORM)}).commands;")
        goal, s1, s2, wi = c[2], c[4], c[5], c[7]  # type: ignore[index]
        self.assertEqual((goal["fields"]["promotion_milestone"], goal["fields"]["priority"], goal["fields"]["date_type"]), ("$m", "PRI-3", "Fantasy"))
        self.assertNotIn("due_date", s1["fields"])
        self.assertEqual((s1["fields"]["parent"], s2["fields"]["promotion_milestone"]), ("$goal", "$m1"))
        self.assertEqual((wi["fields"]["goal"], wi["reason"]), ("$s1", "Filed"))

    def test_a_committed_goal_has_no_milestone(self) -> None:
        form = {**self.FORM, "date_type": "Committed", "plan_maturity": "Pencil", "milestone": None, "subGoals": [], "workItems": []}
        c = run(f"return commands.createBatch({json.dumps(form)}).commands;")
        self.assertEqual([(x["op"], x.get("ref")) for x in c], [("create", "$goal")])  # type: ignore[union-attr]
        self.assertNotIn("promotion_milestone", c[0]["fields"])  # type: ignore[index]

    def test_a_refusal_points_back_to_its_part_of_the_form(self) -> None:
        places = run(f"const b = commands.createBatch({json.dumps(self.FORM)}); return b.commands.map((_, i) => commands.commandPlace(b, i));")
        self.assertEqual(places, ["milestone", "sub:1", "goal", "milestone", "sub:0", "sub:1", "sub:1", "workitem:0"])

    def test_a_new_goal_under_a_parent_names_it(self) -> None:
        form = {**self.FORM, "parent": "XW-0003", "subGoals": [], "workItems": []}
        self.assertEqual(run(f"return commands.createBatch({json.dumps(form)}).commands.find((c) => c.ref === '$goal').fields.parent;"), "XW-0003")

    def test_a_new_goal_under_a_parent_takes_the_parents_date(self) -> None:
        form = {**self.FORM, "parent": "XW-0004", "subGoals": [], "workItems": []}
        c = run(f"return commands.createBatch({json.dumps(form)}).commands;")
        self.assertEqual([(x["op"], x.get("ref")) for x in c], [("create", "$goal")])  # type: ignore[union-attr]
        fields = c[0]["fields"]  # type: ignore[index]
        self.assertEqual([k for k in ("due_date", "date_type", "priority", "promotion_milestone") if k in fields], [])
        self.assertEqual(fields["parent"], "XW-0004")

    def test_every_create_carries_the_required_fields(self) -> None:
        c = run(f"return commands.createBatch({json.dumps(self.FORM)}).commands.filter((x) => x.op === 'create' && x.kind === 'goal');")
        for x in c:  # type: ignore[union-attr]
            self.assertTrue({"severity", "state", "origination", "plan_maturity", "type"} <= set(x["fields"]), x["ref"])

    def test_the_check_asks_the_server_to_roll_back(self) -> None:
        self.assertTrue(run(f"return commands.createBatch({json.dumps(self.FORM)}, true).check;"))

    def test_a_stale_save_keeps_the_typed_values_beside_the_current_ones(self) -> None:
        m = run('const g = page("XW-0003").goal; return commands.staleMerge({ severity: "sev2", health: "YELLOW" }, { ...g, version: 4, severity: "sev3" });')
        self.assertEqual(m, {"base_version": 4, "current": {"severity": "sev3", "health": "GREEN"}})

    def test_add_as_github_issue_hides_when_there_is_no_repository(self) -> None:
        """Add as Github Issue sits beside Add. An empty repository list does not render it."""
        src = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        form = src.split("export function AddWorkItem", 1)[1].split("export function EditWorkItem", 1)[0]
        self.assertIn("Add as Github Issue", form)
        self.assertIn("repos.length === 0 ? null", form)
        self.assertLess(form.index("repos.length === 0 ? null"), form.index("Add as Github Issue"))

    def test_add_and_edit_send_the_start_date_with_the_due_date(self) -> None:
        """#73: Add work item and Edit work item show Start Date before Due Date, and send start_date. A start date stays on or before the due date."""
        src = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        add = src.split("export function AddWorkItem", 1)[1].split("export function EditWorkItem", 1)[0]
        edit = src.split("export function EditWorkItem", 1)[1].split("const STATUSES", 1)[0]
        for form in (add, edit):
            self.assertIn("description: description.trim() || null", form)
            self.assertIn('aria-label="Description"', form)
            self.assertIn("start_date: start || null", form)
            self.assertLess(form.index(">Start Date<"), form.index(">Due Date<"))
            self.assertIn("max={due || undefined}", form)
            self.assertIn("min={start || undefined}", form)

    def test_the_add_form_and_the_edit_form_render_the_search_menu_from_a_hash(self) -> None:
        """Add and edit render the search menu when the title has # and a query. Enter on that menu does not reach the section save."""
        src = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        add = src.split("export function AddWorkItem", 1)[1].split("export function EditWorkItem", 1)[0]
        edit = src.split("export function EditWorkItem", 1)[1].split("const STATUSES", 1)[0]
        self.assertIn("<GitHubAttach", add)
        self.assertIn("<GitHubAttach", edit)
        menu = src.split("function GitHubAttach", 1)[1].split("export function AddWorkItem", 1)[0]
        self.assertIn("/api/github/search", menu)
        self.assertIn('role="menu"', menu)
        self.assertIn("#(\\S+)", menu)
        self.assertIn('onKeyDown={(e) => e.key === "Enter" && e.stopPropagation()}', menu)

    def test_the_search_menu_waits_before_a_new_query(self) -> None:
        """The first query is sent at once. A changed query waits 300 ms with no further change."""
        src = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        menu = src.split("function GitHubAttachMenu", 1)[1].split("export function AddWorkItem", 1)[0]
        call = menu.split("useJson", 1)[1].split(");", 1)[0]
        self.assertNotIn("encodeURIComponent(query)", call)
        self.assertIn("encodeURIComponent(settled)", call)
        self.assertIn("300", menu)
        self.assertIn("clearTimeout", menu)

    def test_a_click_keeps_the_hash_that_found_the_hit(self) -> None:
        """While settled is not the title #, the menu renders no hits. A click stores that settled #, not the live title #."""
        src = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        menu = src.split("function GitHubAttachMenu", 1)[1].split("export function AddWorkItem", 1)[0]
        shown = menu.split("useJson", 1)[1].split('role="menu"', 1)[0]
        self.assertIn("if (settled !== query) return null;", shown)
        self.assertIn("onPick(settled, item)", menu.split('role="menu"', 1)[1])
        choice = src.split("function useGitHubChoice", 1)[1].split("function GitHubAttach", 1)[0]
        self.assertIn("(query, item) => setChoice({ query, item })", choice)
        self.assertNotIn("(item) => { if (query !== undefined) setChoice({ query, item }); }", choice)


class NotInViewTests(unittest.TestCase):
    """#71: search finds a goal the view does not draw, such as one with no Priority, and lists it under the view."""

    def test_a_hit_the_view_draws_is_left_out(self) -> None:
        hits = run('const hit = (id) => ({ id, summary: id, owner: { id: "tig", name: "Tig" }, state: "Backlog", health: null, priority: null }); return filter.notInView([hit("XW-0005"), hit("XW-0095")], [...api.funded, ...api.backlog]).map((g) => g.id);')
        self.assertEqual(hits, ["XW-0095"])

    def test_a_hit_drawn_under_no_priority_is_left_out(self) -> None:
        # Review of #87 with #90: Home draws a goal with no Priority under No priority, so the card does not list it again.
        hits = run('const hit = (id) => ({ id, summary: id, owner: { id: "tig", name: "Tig" }, state: "Backlog", health: null, priority: null }); const none = [{ id: "XW-0095", children: [{ id: "XW-0096", children: [] }] }]; return filter.notInView([hit("XW-0095"), hit("XW-0096"), hit("XW-0097")], [...api.funded, ...api.backlog], none).map((g) => g.id);')
        self.assertEqual(hits, ["XW-0097"])


class RouteTests(unittest.TestCase):
    def test_each_path_opens_its_page(self) -> None:
        pages = run('return ["/", "/goals/XW-0003", "/goals/new", "/goals/new?parent=XW-0003", "/goals/xw-0003/", "/nowhere"].map((p) => { const u = new URL(p, "http://x"); return route.parseRoute(u.pathname, u.search); });')
        self.assertEqual(pages, [{"page": "home"}, {"page": "goal", "key": "XW-0003"}, {"page": "new"}, {"page": "new", "parent": "XW-0003"}, {"page": "goal", "key": "XW-0003"}, {"page": "home"}])

    def test_the_work_page_opens_one_queue_or_every_queue(self) -> None:
        pages = run('return ["/work", "/work?owner=frontend-engineer", "/work/"].map((p) => { const u = new URL(p, "http://x"); return route.parseRoute(u.pathname, u.search); });')
        self.assertEqual(pages, [{"page": "work"}, {"page": "work", "owner": "frontend-engineer"}, {"page": "work"}])
        self.assertEqual(run('return [route.workPath(), route.workPath("qa")];'), ["/work", "/work?owner=qa"])

    def test_my_goals_has_its_own_path(self) -> None:
        pages = run('return ["/my-goals", "/my-goals/"].map((p) => { const u = new URL(p, "http://x"); return route.parseRoute(u.pathname, u.search); });')
        self.assertEqual(pages, [{"page": "mine"}, {"page": "mine"}])
        self.assertEqual(run("return route.MY_GOALS_PATH;"), "/my-goals")

    def test_a_goal_link_and_the_back_link(self) -> None:
        self.assertEqual(run('return [route.goalPath("XW-0003"), route.newGoalPath(), route.newGoalPath("XW-0003"), route.backPath("?view=list&health=RED"), route.backPath("")];'), ["/goals/XW-0003", "/goals/new", "/goals/new?parent=XW-0003", "/?view=list&health=RED", "/"])

    def test_new_goal_in_an_org_unit_has_its_own_address(self) -> None:
        # A tile's + opens New goal with that org unit set (SPEC.md §8.2, Tiles).
        got = run('return [route.newGoalPath(undefined, "design"), (() => { const u = new URL(route.newGoalPath(undefined, "design"), "http://x"); return route.parseRoute(u.pathname, u.search); })()];')
        self.assertEqual(got, ["/goals/new?unit=design", {"page": "new", "unit": "design"}])


def tile(id: str, goals: list, owner: str | None = "tig") -> dict:
    return {"id": id, "name": id.title(), "owner": {"id": owner, "name": owner.title()} if owner else None, "goals": goals}


def goal(id: str, number: int | None = None, health: str | None = "GREEN", **more: object) -> dict:
    g = {"id": id, "version": 1, "summary": f"Goal {id}", "owner": {"id": "tig", "name": "Tig"}, "state": "In Progress", "health": health, "dates": [], "started": "2026-10-01", "counted": number is not None, "children": [], **more}
    if number is not None:
        g["number"] = number
    return g


class TileTests(unittest.TestCase):
    """The Tiles view (SPEC.md §8.2): bigger tile, bigger priority."""

    def layout(self, tiles: list) -> list:
        return run(f"return tiles.tileLayout({json.dumps(tiles)}).map((t) => [t.tile.id, t.size]);")  # type: ignore[return-value]

    def test_one_unit_fills_the_board(self) -> None:
        self.assertEqual(self.layout([tile("root", [goal("A", 1)])]), [["root", "full"]])

    def test_two_units_the_better_ranked_is_larger(self) -> None:
        self.assertEqual(self.layout([tile("design", [goal("B", 3)]), tile("eng", [goal("A", 1)])]), [["eng", "xl"], ["design", "l"]])

    def test_four_units_follow_the_canvas_grid(self) -> None:
        got = run(f"""return tiles.tileLayout({json.dumps([tile("sales", [goal("D", 7)]), tile("eng", [goal("A", 1)]), tile("finance", [goal("C", 5)]), tile("design", [goal("B", 2)])])}).map((t) => [t.tile.id, t.size, t.column, t.row]);""")
        self.assertEqual(got, [["eng", "xl", "1 / span 2", "1 / span 3"], ["design", "l", "3 / span 2", "1 / span 2"], ["finance", "s", "3", "3"], ["sales", "s", "4", "3"]])

    def test_from_five_up_the_tiles_after_the_fourth_are_one_size(self) -> None:
        units = [tile(f"u{i}", [goal(f"G{i}", i)]) for i in range(6, 0, -1)]
        self.assertEqual(self.layout(units), [["u1", "xl"], ["u2", "l"], ["u3", "s"], ["u4", "s"], ["u5", "s"], ["u6", "s"]])

    def test_a_unit_with_no_numbered_goal_comes_last(self) -> None:
        # Units with no number keep the server's order, which is by name.
        got = self.layout([tile("admin", [goal("X")]), tile("blank", []), tile("eng", [goal("A", 4)])])
        self.assertEqual(got, [["eng", "xl"], ["admin", "l"], ["blank", "s"]])

    def test_a_tile_lists_its_numbered_goals_first_in_rank_order(self) -> None:
        got = run(f"""return tiles.tileGoals({json.dumps([goal("Z"), goal("B", 5), goal("A", 2), goal("Y")])}).map((g) => g.id);""")
        self.assertEqual(got, ["A", "B", "Z", "Y"])

    def test_the_status_line_is_the_first_step_then_the_slip_then_the_pull_requests(self) -> None:
        ptg = {"text": "Fix the login timeout", "owner": {"id": "tig", "name": "Tig"}, "date": "2026-10-29"}
        slip = [{"date": "2026-10-10", "kind": "Committed", "slipDays": 13}]
        got = run(f"""return [
          tiles.statusLine({{ ptg: {json.dumps(ptg)}, dates: {json.dumps(slip)}, pullRequests: 2 }}),
          tiles.statusLine({{ dates: {json.dumps(slip)}, pullRequests: 2 }}),
          tiles.statusLine({{ dates: [], pullRequests: 2 }}),
          tiles.statusLine({{ dates: [], pullRequests: 1 }}),
          tiles.statusLine({{ dates: [] }}) ?? null,
        ];""")
        self.assertEqual(got, ["Fix the login timeout", "slip 13 days", "2 pull requests", "1 pull request", None])

    def test_a_row_shows_its_own_date_with_its_date_type(self) -> None:
        got = run("""return [
          tiles.tileDate([{ date: "2026-11-01", kind: "Promotion Milestone" }, { date: "2027-01-15", kind: "Ambition" }]),
          tiles.tileDate([{ date: "2026-12-01", kind: "Committed" }]),
          tiles.tileDate([]) ?? null,
        ];""")
        self.assertEqual(got, [{"date": "2027-01-15", "kind": "Ambition"}, {"date": "2026-12-01", "kind": "Committed"}, None])

    def test_a_tile_shows_its_worst_health(self) -> None:
        got = run(f"""return [tiles.worstHealth({json.dumps([goal("A", 1, "GREEN"), goal("B", 2, "YELLOW")])}), tiles.worstHealth({json.dumps([goal("A", 1, "RED"), goal("B", 2, "YELLOW")])}), tiles.worstHealth({json.dumps([goal("A", None, None)])})];""")
        self.assertEqual(got, ["YELLOW", "RED", None])

    def test_the_counts_count_what_the_tiles_count(self) -> None:
        got = run(f"""return tiles.tileCounts({json.dumps([tile("a", [goal("A", 1, "RED"), goal("B", None, "RED")]), tile("b", [goal("C", 2, "GREEN"), goal("D", 3, "GREEN")])])});""")
        self.assertEqual(got, {"RED": 1, "YELLOW": 0, "GREEN": 2})

    def test_a_filter_keeps_the_tiles_with_a_match(self) -> None:
        units = [tile("eng", [goal("A", 1, "RED"), goal("B", 2, "GREEN")]), tile("design", [goal("C", 3, "GREEN")])]
        got = run(f"""const t = {json.dumps(units)};
          const ids = (list) => list.map((x) => [x.id, x.goals.map((g) => g.id)]);
          return [ids(tiles.filterTiles(t, {{ health: "RED" }})), ids(tiles.filterTiles(t, {{ q: "goal c" }})), ids(tiles.filterTiles(t, {{}}))];""")
        self.assertEqual(got, [[["eng", ["A"]]], [["design", ["C"]]], [["eng", ["A", "B"]], ["design", ["C"]]]])


class NeedsYouTests(unittest.TestCase):
    """Needs you (SPEC.md §8.2, Tiles): each row names the goal, says the one thing to do, and links to where it is done."""

    ROWS = [
        {"kind": "promotion", "goal": {"id": "XW-0016", "summary": "Brand refresh milestone"}, "date": "2026-10-27", "days": 4},
        {"kind": "late", "goal": {"id": "XW-0014", "summary": "New onboarding"}, "item": {"id": "XW-0020", "title": "Write the welcome copy", "due_date": "2026-10-20"}},
        {"kind": "slip", "goal": {"id": "XW-0015", "summary": "Close the books"}, "date": "2026-10-15", "dateKind": "Committed", "days": 8},
        {"kind": "slip", "goal": {"id": "XW-0013", "summary": "Pages load fast"}, "date": "2026-10-10", "dateKind": "Committed", "days": 13},
        {"kind": "ptg", "goal": {"id": "XW-0018", "summary": "Hire a designer"}, "health": "YELLOW"},
        {"kind": "ptg", "goal": {"id": "XW-0019", "summary": "Ship the pilot"}, "health": "RED"},
    ]

    def test_rows_come_worst_first(self) -> None:
        got = run(f"return tiles.needsYouRows({json.dumps(self.ROWS)}, '2026-10-23').map((r) => r.goal.id);")
        self.assertEqual(got, ["XW-0019", "XW-0018", "XW-0013", "XW-0015", "XW-0014", "XW-0016"])

    def test_each_row_says_one_thing_and_links_to_where_it_is_done(self) -> None:
        got = run(f"return tiles.needsYouRows({json.dumps(self.ROWS)}, '2026-10-23').map((r) => [r.text, r.action, r.to]);")
        self.assertEqual(got, [
            ["Off track with no Path to Green. Write one.", "Open goal", "/goals/XW-0019"],
            ["At risk with no Path to Green. Write one.", "Open goal", "/goals/XW-0018"],
            ["slip 13 days past Committed Oct 10. Change the date or close the goal.", "Open goal", "/goals/XW-0013"],
            ["slip 8 days past Committed Oct 15. Change the date or close the goal.", "Open goal", "/goals/XW-0015"],
            ["Work item Write the welcome copy was due Oct 20. Close it or move its date.", "Open work item", "/work/XW-0020"],
            ["Promotion Milestone due Oct 27, in 4 days. Close it or move its date.", "Open goal", "/goals/XW-0016"],
        ])

    def test_a_promotion_milestone_due_today_says_today(self) -> None:
        row = {"kind": "promotion", "goal": {"id": "XW-0016", "summary": "M"}, "date": "2026-10-23", "days": 0}
        self.assertEqual(run(f"return tiles.needsYouRows([{json.dumps(row)}], '2026-10-23')[0].text;"), "Promotion Milestone due today. Close it or move its date.")

    def test_agent_rows_name_their_first_github_link(self) -> None:
        agents = [
            {"item": {"id": "XW-0021", "title": "Speed up the list", "links": ["https://github.com/tig/goalie/issues/221"], "owner": "builder"}, "goal": {"id": "XW-0013", "summary": "Pages"}, "agent": {"id": "builder", "name": "Builder"}},
            {"item": {"id": "XW-0020", "title": "Fix login timeout", "links": ["https://github.com/tig/goalie/pull/214"], "owner": "builder"}, "goal": {"id": "XW-0012", "summary": "Pilot"}, "agent": {"id": "builder", "name": "Builder"}},
            {"item": {"id": "XW-0022", "title": "Match receipts", "links": None, "owner": "builder"}, "goal": {"id": "XW-0015", "summary": "Books"}, "agent": {"id": "builder", "name": "Builder"}},
        ]
        got = run(f"return tiles.agentRows({json.dumps(agents)}, ['tig/goalie']).map((r) => [r.title, r.link ?? null, r.to]);")
        self.assertEqual(got, [["Fix login timeout", "goalie#214", "/work/XW-0020"], ["Match receipts", None, "/work/XW-0022"], ["Speed up the list", "goalie#221", "/work/XW-0021"]])



class NewGoalV2Tests(unittest.TestCase):
    """New goal v2 (design NF1 to NF18): the To save list, Create will make, and the closed Details line."""

    BASE = {"summary": "", "owner": "chelsea", "due_date": "", "date_type": "", "milestone": None, "subGoals": [], "workItems": []}

    def lines(self, form: dict, answer: object = None, details: bool = False) -> object:
        return run(f"return newgoal.toSave({json.dumps({**self.BASE, **form})}, {json.dumps(answer)}, {json.dumps(details)}).map((l) => [l.key, l.text, l.done]);")

    def test_an_empty_form_lists_the_foundation_with_nothing_done(self) -> None:
        self.assertEqual(self.lines({}), [["summary", "Summary", False], ["due_date", "Date", False], ["date_type", "Date Type", False]])

    def test_new_goal_does_not_ask_for_a_priority(self) -> None:
        # NG4a: a goal gets its Priority on its own page, from the ladder, after it is made.
        self.assertNotIn("priority", [l[0] for l in self.lines({})])  # type: ignore[union-attr]
        self.assertEqual(self.lines({"summary": "Help text", "parent": "XW-0004"}), [["summary", "Summary", True]])

    def test_an_uncommitted_date_adds_the_milestone_date_and_a_committed_one_the_plan(self) -> None:
        fantasy = self.lines({"summary": "Ship it", "due_date": "2027-02-26", "date_type": "Fantasy", "milestone": {"summary": "Commit", "due_date": "", "owner": "chelsea"}})
        self.assertEqual(fantasy, [["summary", "Summary", True], ["due_date", "Date", True], ["date_type", "Date Type", True], ["milestone_date", "Promotion Milestone date", False]])
        committed = self.lines({"summary": "Ship it", "due_date": "2027-02-26", "date_type": "Committed"}, {"ok": True, "ids": {}, "events": []})
        self.assertEqual(committed[-1], ["plan_maturity", "Plan at Pencil", True])

    def test_a_refusal_undoes_its_line_in_plain_words_and_details_wait_until_opened(self) -> None:
        answer = {"ok": False, "at": 0, "error": "invalid", "violations": [], "all": [
            {"rule": "committed-needs-pencil", "message": "XW-0012: a Committed date needs a Plan at Pencil.", "field": "plan_maturity", "at": 0},
            {"rule": "health-while-in-progress", "message": "An In Progress goal needs a health: GREEN, YELLOW, or RED.", "field": "health", "at": 0},
            {"rule": "not-checked", "message": "not checked yet: it names $m", "at": 1},
        ]}
        form = {"summary": "Ship it", "due_date": "2027-02-26", "date_type": "Committed"}
        self.assertEqual(self.lines(form, answer)[-1], ["plan_maturity", "Plan at Pencil", False])
        self.assertNotIn("health", [l[0] for l in self.lines(form, answer)])  # type: ignore[union-attr]
        self.assertEqual(self.lines(form, answer, True)[-1], ["health", "Health", False])
        said = run(f"return newgoal.toSave({json.dumps({**self.BASE, **form})}, {json.dumps(answer)}, false).map((l) => l.sentence);")
        self.assertEqual(said[-1], "A Committed date needs a plan at Pencil.")  # type: ignore[index]

    def test_a_stale_answer_is_no_line(self) -> None:
        form = {"summary": "Ship it", "due_date": "2027-02-26", "date_type": "Committed", "priorityPicked": True}
        self.assertEqual([l[0] for l in self.lines(form, {"ok": False, "at": 3, "error": "stale", "current": {}})], ["summary", "due_date", "date_type", "plan_maturity"])  # type: ignore[union-attr]

    def test_a_check_that_could_not_run_keeps_the_last_list_and_never_reads_ready(self) -> None:
        invalid = {"ok": False, "at": 1, "error": "invalid", "violations": [], "all": [{"rule": "ptg-when-yellow-or-red", "message": "x", "field": "path_to_green", "at": 1}]}
        stale = {"ok": False, "at": 3, "error": "stale", "current": {}}
        got = run(f"return [newgoal.ruleAnswer({json.dumps(stale)}, {json.dumps(invalid)}).error, newgoal.ruleAnswer({json.dumps(invalid)}, null).error, newgoal.countLine(0, true), newgoal.countLine(0, false), newgoal.countLine(2, false)];")
        self.assertEqual(got, ["invalid", "invalid", "Could not check", "Ready to create", "To save: 2 to go"])

    def test_create_will_make_names_what_without_keys(self) -> None:
        form = {**self.BASE, "date_type": "Fantasy", "subGoals": [{"summary": "a", "owner": "chelsea"}, {"summary": "b", "owner": "chelsea"}], "workItems": [{"title": "t", "goal": 0, "owner": "chelsea", "due_date": None}]}
        self.assertEqual(run(f"return newgoal.makes({json.dumps(form)});"), "This goal · its Promotion Milestone · 2 sub-goals · 1 work item")
        self.assertEqual(run(f"return newgoal.makes({json.dumps({**self.BASE, 'date_type': 'Committed'})});"), "This goal")

    def test_closed_details_show_five_values_then_how_many_more(self) -> None:
        rows = [["Description", "None"], ["State", "Backlog"], ["Type", "Milestone (Launch)"], ["Severity", "sev2"], ["Origination", "New"], ["Visibility", "Organization-wide"], ["Work Product", "None"]]
        self.assertEqual(run(f"return newgoal.detailsLine({json.dumps(rows)});"), "Description · None   State · Backlog   Type · Milestone (Launch)   Severity · sev2   Origination · New   and 2 more")


if __name__ == "__main__":
    unittest.main()


class MarkdownTests(unittest.TestCase):
    """Issue #61: multi-line text is Markdown, and a GitHub issue or pull request reference is a link (GL8)."""

    def test_a_bare_name_with_no_associated_repo_stays_text(self) -> None:
        """A bare repo#N with no associated repository, or an empty list, stays text. It is not a link."""
        for call in (
            'markdown.markdown("See factory#172 now")',
            'markdown.markdown("See factory#172 now", [])',
        ):
            got = run(f"return {call};")
            self.assertEqual(got, [{"t": "p", "c": [{"t": "text", "v": "See factory#172 now"}]}])
            self.assertNotIn("link", json.dumps(got))

    def test_tig_s_example_links_to_the_factory_issue(self) -> None:
        got = run('return markdown.markdown("See factory/issues/172 now", ["excaliwire/factory"]);')
        self.assertEqual(got, [{"t": "p", "c": [{"t": "text", "v": "See "}, {"t": "link", "href": "https://github.com/excaliwire/factory/issues/172", "c": [{"t": "text", "v": "factory#172"}]}, {"t": "text", "v": " now"}]}])

    def test_every_reference_form_links_with_a_short_name(self) -> None:
        repos = ["excaliwire/factory", "excaliwire/web", "excaliwire/operations", "tig/goalie"]
        src = "factory#3 web/pull/9 excaliwire/operations#179 tig/goalie#56 goalie#57 someone/thing/issues/4 https://github.com/excaliwire/factory/pull/3192"
        got = run(f"return markdown.markdown({json.dumps(src)}, {json.dumps(repos)})[0].c.filter((x) => x.t === 'link').map((x) => [x.href, x.c[0].v]);")
        self.assertEqual(got, [
            ["https://github.com/excaliwire/factory/issues/3", "factory#3"],
            ["https://github.com/excaliwire/web/pull/9", "web#9"],
            ["https://github.com/excaliwire/operations/issues/179", "operations#179"],
            ["https://github.com/tig/goalie/issues/56", "goalie#56"],
            ["https://github.com/tig/goalie/issues/57", "goalie#57"],
            ["https://github.com/someone/thing/issues/4", "someone/thing#4"],
            ["https://github.com/excaliwire/factory/pull/3192", "factory#3192"],
        ])
        written = run('return markdown.markdown("See excaliwire/factory#172 now")[0].c.filter((x) => x.t === "link").map((x) => [x.href, x.c[0].v]);')
        self.assertEqual(written, [["https://github.com/excaliwire/factory/issues/172", "excaliwire/factory#172"]])

    def test_a_bare_name_uses_the_one_associated_repo(self) -> None:
        got = run('return markdown.markdown("factory#172", ["excaliwire/factory"])[0].c;')
        self.assertEqual(got, [{"t": "link", "href": "https://github.com/excaliwire/factory/issues/172", "c": [{"t": "text", "v": "factory#172"}]}])

    def test_two_associated_repos_with_one_name_stay_text(self) -> None:
        got = run('return markdown.markdown("factory#172", ["excaliwire/factory", "acme/factory"]);')
        self.assertEqual(got, [{"t": "p", "c": [{"t": "text", "v": "factory#172"}]}])

    def test_a_ref_label_names_the_title_and_the_state(self) -> None:
        got = run('return [markdown.refLabel("factory#172", { title: "Ship the gate", state: "open" }), markdown.refLabel("factory#172", null), markdown.refLabel("factory#172", { title: "Ship the gate", state: "closed" })];')
        self.assertEqual(got, ["factory#172 Ship the gate open", "factory#172", "factory#172 Ship the gate closed"])

    def test_a_ref_label_says_merged_or_draft_for_a_pull_request(self) -> None:
        """GitHub's words (issue #109): a merged pull request is merged, an open draft is draft, a closed draft is closed."""
        pull = '{ title: "Ship the cache", kind: "pull", merged: %s, draft: %s, state: "%s" }'
        cases = [pull % ("true", "false", "closed"), pull % ("false", "true", "open"), pull % ("false", "true", "closed")]
        got = run("return [" + ", ".join(f'markdown.refLabel("goalie#202", {c})' for c in cases) + "];")
        self.assertEqual(got, ["goalie#202 Ship the cache merged", "goalie#202 Ship the cache draft", "goalie#202 Ship the cache closed"])

    def test_a_number_alone_is_not_a_reference(self) -> None:
        got = run('return markdown.markdown("Priority #1 and C# and a/b").flatMap((b) => b.c).map((x) => x.t);')
        self.assertEqual(got, ["text"])

    def test_a_title_number_links_the_one_repository(self) -> None:
        """#96 in a work item title is tig/goalie#96 when that is the only repository. Prediction: titleParts is missing."""
        got = run('return markdown.titleParts("Get issue #96 done", ["tig/goalie"]);')
        self.assertEqual(got, [
            {"t": "text", "v": "Get issue "},
            {"t": "link", "href": "https://github.com/tig/goalie/issues/96", "label": "goalie#96"},
            {"t": "text", "v": " done"},
        ])

    def test_a_title_number_stays_text_when_the_repository_is_not_the_only_one(self) -> None:
        """Two repositories, none, or only a wildcard, leave #96 as text. Prediction: titleParts is missing."""
        for repos in (["tig/goalie", "acme/other"], [], ["tig/*"]):
            got = run(f"return markdown.titleParts('Get issue #96 done', {json.dumps(repos)});")
            self.assertEqual(got, [{"t": "text", "v": "Get issue #96 done"}])

    def test_the_work_item_title_and_editor_draw_the_one_repository(self) -> None:
        """The work list, the goal list, and the editor draw #N for the one repository. Prediction: the pages still print the title as text."""
        work = (MODEL.parent / "WorkPage.tsx").read_text(encoding="utf-8")
        goal = (MODEL.parent / "GoalPage.tsx").read_text(encoding="utf-8")
        edit = (MODEL.parent / "GoalAdd.tsx").read_text(encoding="utf-8")
        self.assertIn("<TitleBits", work)
        self.assertIn("work.githubScope", work)
        self.assertIn("<TitleBits", goal)
        self.assertIn("data.githubScope", goal)
        self.assertIn("<TitleBits", edit)

    def test_raw_html_stays_text_and_only_web_links_open(self) -> None:
        got = run('return markdown.markdown("<script>alert(1)</script> [x](javascript:void) [y](https://e.com/a)")[0].c;')
        self.assertEqual(got, [{"t": "text", "v": "<script>alert(1)</script> "}, {"t": "text", "v": "[x](javascript:void)"}, {"t": "text", "v": " "}, {"t": "link", "href": "https://e.com/a", "c": [{"t": "text", "v": "y"}]}])

    def test_blocks_and_emphasis(self) -> None:
        src = "# Key results\n\n- **one**\n- *two* and `code`\n\n1. first\n2. second\n\n> quoted\n\nline one\nline two\n\n```\nraw **not bold**\n```"
        got = run(f"return markdown.markdown({json.dumps(src)});")
        self.assertEqual([b["t"] for b in got], ["h", "ul", "ol", "quote", "p", "code"])  # type: ignore[index]
        self.assertEqual(got[1]["items"], [[{"t": "strong", "c": [{"t": "text", "v": "one"}]}], [{"t": "em", "c": [{"t": "text", "v": "two"}]}, {"t": "text", "v": " and "}, {"t": "code", "v": "code"}]])  # type: ignore[index]
        self.assertEqual(got[4]["c"], [{"t": "text", "v": "line one"}, {"t": "br"}, {"t": "text", "v": "line two"}])  # type: ignore[index]
        self.assertEqual(got[5], {"t": "code", "v": "raw **not bold**"})  # type: ignore[index]

    def test_a_bare_address_links_without_its_trailing_stop(self) -> None:
        got = run('return markdown.markdown("Read https://e.com/x.")[0].c;')
        self.assertEqual(got, [{"t": "text", "v": "Read "}, {"t": "link", "href": "https://e.com/x", "c": [{"t": "text", "v": "https://e.com/x"}]}, {"t": "text", "v": "."}])

    def test_a_work_item_link_list_names_each_github_issue_once(self) -> None:
        links = [
            "https://github.com/tig/goalie/issues/72",
            "https://github.com/tig/goalie/issues/72/",
            "notes",
            "https://github.com/excaliwire/factory/pull/9",
            "https://github.com/someone/thing/issues/4",
        ]
        got = run(f"return markdown.githubIssues({json.dumps(links)});")
        self.assertEqual(got, [
            {"href": "https://github.com/tig/goalie/issues/72", "label": "tig/goalie#72"},
            {"href": "https://github.com/excaliwire/factory/pull/9", "label": "excaliwire/factory#9"},
            {"href": "https://github.com/someone/thing/issues/4", "label": "someone/thing#4"},
        ])
        short = run(f"return markdown.githubIssues({json.dumps(links)}, {json.dumps(['tig/goalie', 'excaliwire/factory'])});")
        self.assertEqual(short, [
            {"href": "https://github.com/tig/goalie/issues/72", "label": "goalie#72"},
            {"href": "https://github.com/excaliwire/factory/pull/9", "label": "factory#9"},
            {"href": "https://github.com/someone/thing/issues/4", "label": "someone/thing#4"},
        ])
        self.assertEqual(run("return markdown.githubIssues(null);"), [])

    def test_an_issue_url_with_a_suffix_names_that_issue(self) -> None:
        links = [
            "https://github.com/tig/goalie/issues/72#issuecomment-123",
            "https://github.com/tig/goalie/issues/72?x=1",
            "https://github.com/excaliwire/factory/pull/9#discussion_r1",
        ]
        got = run(f"return markdown.githubIssues({json.dumps(links)});")
        self.assertEqual(got, [
            {"href": "https://github.com/tig/goalie/issues/72", "label": "tig/goalie#72"},
            {"href": "https://github.com/excaliwire/factory/pull/9", "label": "excaliwire/factory#9"},
        ])

    def test_a_saved_pull_request_stays_in_the_rendered_links(self) -> None:
        """A saved pull request stays visible. The href is the /pull/ URL. The label is the short name."""
        links = [
            "https://github.com/tig/goalie/pull/72",
            "https://github.com/tig/goalie/pull/72/",
            "https://github.com/someone/thing/pull/4",
            "notes",
        ]
        got = run(f"return markdown.githubIssues({json.dumps(links)});")
        self.assertEqual(got, [
            {"href": "https://github.com/tig/goalie/pull/72", "label": "tig/goalie#72"},
            {"href": "https://github.com/someone/thing/pull/4", "label": "someone/thing#4"},
        ])

    def test_issue_links_stay_in_the_title_and_answer_a_coarse_tap(self) -> None:
        src = MODEL.parent
        parts = (src / "parts.tsx").read_text(encoding="utf-8")
        css = (src / "styles.css").read_text(encoding="utf-8")
        self.assertIn('className="wissues"', parts)
        self.assertIn(".wissues{display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;min-width:0;flex:1 1 8em;margin-left:8px}", css)
        self.assertIn(".wissue{min-width:0;font-weight:700;text-decoration:none;overflow-wrap:anywhere}", css)
        self.assertIn("@media (pointer:coarse){.wissue{display:inline-flex;align-items:center;box-sizing:border-box;min-width:44px;min-height:44px}}", css)

    def test_a_milestone_comment_uses_its_own_goal(self) -> None:
        """A comment on another entity reads that entity and no repository list. A comment on this goal, or on one of its work items, reads this goal and its repositories."""
        got = run('return [goalpage.commentScope("XW-0002", "XW-0001", ["WI-0001"]), goalpage.commentScope("XW-0001", "XW-0001", ["WI-0001"]), goalpage.commentScope("WI-0001", "XW-0001", ["WI-0001"])];')
        self.assertEqual(got, [
            {"goal": "XW-0002", "repos": False},
            {"goal": "XW-0001", "repos": True},
            {"goal": "XW-0001", "repos": True},
        ])

    def test_an_http_ref_is_read_over_https(self) -> None:
        """An http GitHub issue or pull URL is read as https. A query, a fragment, and a trailing slash are not part of that URL. Any other address is not one."""
        got = run('return [markdown.canonicalRefUrl("http://github.com/tig/goalie/issues/72"), markdown.canonicalRefUrl("https://github.com/tig/goalie/pull/95/"), markdown.canonicalRefUrl("https://example.com/issues/1")];')
        self.assertEqual(got, ["https://github.com/tig/goalie/issues/72", "https://github.com/tig/goalie/pull/95", None])

    def test_a_new_event_rereads_a_ref(self) -> None:
        """A new Event changes the revision the goal page passes, and the title read depends on that revision."""
        src = MODEL.parent
        page = (src / "GoalPage.tsx").read_text(encoding="utf-8")
        parts = (src / "parts.tsx").read_text(encoding="utf-8")
        comment = page.split('e.field === "comment"', 1)[1].split("group.created", 1)[0]
        self.assertIn("revision={data.eventCount}", comment)
        hook = parts.split("function useRefTitles", 1)[1].split("export function IssueLinks", 1)[0]
        effect = hook.split("useEffect(", 1)[1]
        self.assertRegex(effect, r"\[[^\]\n]*\brevision\b[^\]\n]*\]")

    def test_a_work_queue_rereads_a_ref_when_status_changes(self) -> None:
        """A status change changes the revision the work queue passes. The same statuses do not."""
        got = run('return [goalpage.workRefRevision([{ id: "WI-0001", status: "Backlog" }]), goalpage.workRefRevision([{ id: "WI-0001", status: "Completed" }])];')
        self.assertEqual(got[0], "WI-0001:Backlog")
        self.assertNotEqual(got[1], got[0])
        work = (MODEL.parent / "WorkPage.tsx").read_text(encoding="utf-8")
        self.assertIn("<IssueLinks links={i.links} goal={i.goal} revision={workRefRevision(work.items)} />", work)

    def test_a_formatted_link_keeps_its_children(self) -> None:
        """A formatted link keeps its child spans. The title and the state word follow them. A work item's links stay plain."""
        parts = (MODEL.parent / "parts.tsx").read_text(encoding="utf-8")
        branch = parts.split('case "link":', 1)[1]
        self.assertNotIn("refLabel", branch)
        self.assertIn("<Spans of={x.c} titles={titles} />", branch)
        self.assertIn("found.title", branch)
        self.assertIn("refStateWord(found)", branch)
        issues = parts.split("export function IssueLinks", 1)[1].split("export const BRAND", 1)[0]
        self.assertIn("refLabel(", issues)


class HoverTests(unittest.TestCase):
    def test_a_name_hover_shows_the_id_and_keeps_a_full_name(self) -> None:
        got = run('return [goalpage.nameHover("WI-0002"), goalpage.nameHover("XW-0007", "Open a goal")];')
        self.assertEqual(got, ["WI-0002", "XW-0007 · Open a goal"])

    def test_a_clipped_goal_name_keeps_its_summary_in_the_tooltip(self) -> None:
        src = MODEL.parent
        tree = (src / "GoalTree.tsx").read_text(encoding="utf-8")
        page = (src / "GoalPage.tsx").read_text(encoding="utf-8")
        work = (src / "WorkPage.tsx").read_text(encoding="utf-8")
        self.assertIn("title={nameHover(g.id, g.summary)}", tree)
        self.assertIn("title={nameHover(goal.id, goal.summary)}", page)
        self.assertIn("title={nameHover(card.id, card.summary)}", page)
        self.assertIn("title={nameHover(i.goal, work.goals[i.goal]?.summary)}", work)


class GitHubPageTests(unittest.TestCase):
    def test_github_opens_from_the_owner_menu(self) -> None:
        """The GitHub tab is gone. Github... on the GOALIE owner's avatar opens the page. Tab closes that menu from the avatar. Escape leaves it open while feedback is open on it."""
        app = (MODEL.parent / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("Github...", app)
        self.assertIn("goalieOwner ? <OwnerMenu", app)
        self.assertNotIn('to="/github" className={`tab', app)
        css = (MODEL.parent / "styles.css").read_text(encoding="utf-8")
        rule = css.split(".me button.av{", 1)[1].split("}", 1)[0]
        self.assertNotIn("font", rule)
        item = css.split(".ctxmenu [role=menuitem]{", 1)[1].split("}", 1)[0]
        self.assertIn("box-sizing:border-box", item)
        owner = app.split("function OwnerMenu", 1)[1].split("function TopBar", 1)[0]
        self.assertIn('kind: "actor", id: actor.id, label: actor.name', owner)
        # The owner menu and the glass bottom bar's Menu share PopMenu in parts.tsx, which holds the keys.
        self.assertIn("<PopMenu name={actor.name}", owner)
        parts = (MODEL.parent / "parts.tsx").read_text(encoding="utf-8")
        menu = parts.split("export function PopMenu", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("button.current?.focus()", menu)
        tab = menu.split('if (e.key === "Tab")', 1)
        self.assertEqual(len(tab), 2)
        handler = tab[1].split("}", 1)[0]
        self.assertIn("button.current?.focus()", handler)
        self.assertIn("close()", handler)
        self.assertIn('reason === "escape" && document.querySelector(`${FEEDBACK_CHROME}[role=menu]`)', menu)

    def test_the_owner_menu_is_not_the_feedback_menu(self) -> None:
        """A right-click on Github... opens feedback. The owner menu is not the feedback menu."""
        feedback = (MODEL.parent / "Feedback.tsx").read_text(encoding="utf-8")
        self.assertNotIn('querySelector(".ctxmenu")', feedback)
        self.assertNotIn('closest(".ctxmenu")', feedback)
        self.assertIn("${FEEDBACK_CHROME}[role=menu]", feedback)

    def test_feedback_about_github_returns_to_the_avatar(self) -> None:
        """Feedback opened on Github... returns focus to the avatar. That link is gone when the dialog closes."""
        feedback = (MODEL.parent / "Feedback.tsx").read_text(encoding="utf-8")
        close = feedback.split("onClose={() => {", 1)[1].split("dialog.current?.close()", 1)[0]
        self.assertIn('back?.closest(".usermenu")', close)
        self.assertIn('querySelector<HTMLElement>(".me button.av")', close)

    def test_a_missing_key_still_shows_the_repositories(self) -> None:
        page = (MODEL.parent / "GitHubPage.tsx").read_text(encoding="utf-8")
        self.assertIn("data.repositories.length === 0", page)
        self.assertIn("data.repositories.map", page)
        self.assertIn(">none</p>", page)
        self.assertIn("{data.configured ? \"Configured.\" : \"Not configured.\"}", page)
        self.assertNotIn("data.repository ??", page)
        self.assertNotIn("data.configured &&", page)
        self.assertIn(">App id<", page)
        self.assertIn(">Installation id<", page)
        self.assertIn(">Private key<", page)
        self.assertIn(">Public URL<", page)
        self.assertIn("A key is saved.", page)
        self.assertIn(">Save<", page)
        self.assertIn("privateKeySet", page)
        self.assertNotIn("{data.privateKey}", page)
        self.assertNotIn("value={privateKeySet", page)
        self.assertIn(">Add<", page)
        self.assertIn(">Remove<", page)

    def test_create_github_app_posts_the_manifest_and_folds_the_four_fields(self) -> None:
        """Issue #109: Create GitHub App, then Install on GitHub, then Connected. The four fields sit under Use an existing App, open only for an App set up by hand."""
        page = (MODEL.parent / "GitHubPage.tsx").read_text(encoding="utf-8")
        self.assertIn(">Create GitHub App<", page)
        self.assertIn(">Install on GitHub<", page)
        self.assertIn("href={data.installUrl}", page)
        self.assertIn("Connected to GitHub", page)
        self.assertIn("<summary>Use an existing App</summary>", page)
        self.assertIn("open={initial.appId !== null && initial.appSlug === null}", page)
        self.assertIn("data.setupError", page)
        self.assertIn("postManifestToGitHub(started.data)", page)
        data = (MODEL.parent / "data.ts").read_text(encoding="utf-8")
        post = data.split("export function postManifestToGitHub", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('form.method = "post"', post)
        self.assertIn('field.name = "manifest"', post)
        self.assertIn("form.submit()", post)

    def test_the_connect_card_follows_a_save(self) -> None:
        """A save under Use an existing App updates the Connect card on the same page, with no reload."""
        page = (MODEL.parent / "GitHubPage.tsx").read_text(encoding="utf-8")
        self.assertIn("<Connect data={view} />", page)
        self.assertIn("onSaved={setView}", page)


class ArrangeTests(unittest.TestCase):
    """Rule 35b: on Home each top goal on a Priority shows a number. A goal is dragged between numbered goals, into a goal, beside a sub-goal, or to No priority."""

    def test_a_move_off_the_list_writes_its_parent_and_no_priority(self) -> None:
        got = run("""return [arrange.moveFields({ kind: "into", goal: "XW-0002" }), arrange.moveFields({ kind: "beside", parent: "XW-0003" }), arrange.moveFields({ kind: "none" })];""")
        self.assertEqual(got, [{"priority": None, "parent": "XW-0002"}, {"priority": None, "parent": "XW-0003"}, {"priority": None, "parent": None}])

    def test_a_goal_never_goes_into_itself_or_its_own_tree(self) -> None:
        got = run("""const trees = api.funded.flatMap((p) => p.goals);
          return [
            arrange.canMove(trees, "XW-0003", { kind: "into", goal: "XW-0003" }),
            arrange.canMove(trees, "XW-0003", { kind: "into", goal: "XW-0004" }),
            arrange.canMove(trees, "XW-0003", { kind: "beside", parent: "XW-0004" }),
            arrange.canMove(trees, "XW-0004", { kind: "into", goal: "XW-0002" }),
            arrange.canMove(trees, "XW-0002", { kind: "at", number: 1, backlog: false }),
          ];""")
        self.assertEqual(got, [False, False, False, True, True])

    def test_the_last_goal_above_the_cut_line_does_not_go_to_the_backlog(self) -> None:
        got = run("""const ids = ["a", "b", "c"];
          return [
            arrange.canMove([], "a", { kind: "at", number: 2, backlog: true }, ids, 1),
            arrange.canMove([], "b", { kind: "at", number: 2, backlog: true }, ids, 2),
            arrange.canMove([], "x", { kind: "at", number: 4, backlog: true }, ids, 3),
          ];""")
        self.assertEqual(got, [False, True, True])

    def test_the_list_after_a_move(self) -> None:
        got = run("""const ids = ["a", "b", "c"];
          return [arrange.placed(ids, "a", 3), arrange.placed(ids, "c", 0), arrange.placed(ids, "x", 1)];""")
        self.assertEqual(got, [["b", "c", "a"], ["c", "a", "b"], ["a", "x", "b", "c"]])

    def test_a_drop_where_the_goal_already_is_is_no_move(self) -> None:
        got = run("""return [
          arrange.changes({ index: 1, backlog: false, parent: null }, { kind: "at", number: 2, backlog: false }),
          arrange.changes({ index: 1, backlog: false, parent: null }, { kind: "at", number: 1, backlog: false }),
          arrange.changes({ index: 1, backlog: false, parent: null }, { kind: "at", number: 2, backlog: true }),
          arrange.changes({ index: null, backlog: false, parent: "XW-0003" }, { kind: "into", goal: "XW-0003" }),
          arrange.changes({ index: null, backlog: false, parent: null }, { kind: "none" }),
          arrange.changes({ index: 2, backlog: true, parent: null }, { kind: "none" }),
        ];""")
        self.assertEqual(got, [False, True, True, False, False, True])

    def test_the_middle_of_a_row_nests_and_its_edges_place_beside(self) -> None:
        self.assertEqual(run("return [arrange.zoneOf(10, 0, 40), arrange.zoneOf(20, 0, 40), arrange.zoneOf(35, 0, 40)];"), ["edge", "in", "edge"])
        self.assertEqual(run("return [arrange.edgeOf(5, 0, 40), arrange.edgeOf(35, 0, 40)];"), ["before", "after"])

    def test_the_spot_for_a_row_zone_and_edge_keeps_that_rows_part_of_the_list(self) -> None:
        got = run("""const ids = ["XW-0001", "XW-0002", "XW-0003"];
          return [
            arrange.spotAt({ goal: "XW-0002", parent: null, index: 1, backlog: false }, "in", "before", ids, "XW-0095"),
            arrange.spotAt({ goal: "XW-0002", parent: null, index: 1, backlog: false }, "edge", "before", ids, "XW-0095"),
            arrange.spotAt({ goal: "XW-0001", parent: null, index: 0, backlog: false }, "edge", "after", ids, "XW-0003"),
            arrange.spotAt({ goal: "XW-0003", parent: null, index: 2, backlog: true }, "edge", "before", ids, "XW-0001"),
            arrange.spotAt({ goal: "XW-0004", parent: "XW-0003", index: null, backlog: false }, "edge", "after", ids, "XW-0095"),
            arrange.spotAt({ goal: "XW-0095", parent: null, index: null, backlog: false }, "edge", "before", ids, "XW-0003"),
            arrange.backlogTop(ids, 2, "XW-0095"),
            arrange.backlogTop(ids, 2, "XW-0001"),
          ];""")
        self.assertEqual(got, [
            {"kind": "into", "goal": "XW-0002"},
            {"kind": "at", "number": 2, "backlog": False},
            {"kind": "at", "number": 2, "backlog": False},
            {"kind": "at", "number": 2, "backlog": True},
            {"kind": "beside", "parent": "XW-0003"},
            {"kind": "none"},
            {"kind": "at", "number": 3, "backlog": True},
            {"kind": "at", "number": 2, "backlog": True},
        ])

    def test_the_move_says_what_it_does_in_words(self) -> None:
        got = run("""const names = { goal: (id) => ({ "XW-0002": "Add two more humans to XW by Nov 15" })[id] ?? id };
          return [
            arrange.moveWords({ kind: "into", goal: "XW-0002" }, names),
            arrange.moveWords({ kind: "at", number: 1, backlog: false }, names),
            arrange.moveWords({ kind: "at", number: 4, backlog: true }, names),
            arrange.moveWords({ kind: "none" }, names),
            arrange.movedWords({ kind: "at", number: 3, backlog: false }, names),
            arrange.movedWords({ kind: "at", number: 4, backlog: true }, names),
            arrange.movedWords({ kind: "beside", parent: "XW-0002" }, names),
            arrange.movedWords({ kind: "none" }, names),
          ];""")
        self.assertEqual(got, [
            "Make it a sub-goal of Add two more humans to XW by Nov 15",
            "Make it number 1",
            "Move it to the Backlog as number 4",
            "Move it to No priority",
            "is now number 3.",
            "is now number 4, in the Backlog.",
            "is now a sub-goal of Add two more humans to XW by Nov 15.",
            "now has no priority.",
        ])

    def test_arrow_keys_step_through_the_numbers_the_backlog_and_no_priority(self) -> None:
        got = run("""const ids = ["a", "b", "c"];
          const at = (number, backlog = false) => ({ kind: "at", number, backlog });
          return [
            arrange.nextSpot(ids, 3, "b", at(2), -1),
            arrange.nextSpot(ids, 3, "b", at(2), 1),
            arrange.nextSpot(ids, 3, "a", at(1), -1),
            arrange.nextSpot(ids, 3, "c", at(3), 1),
            arrange.nextSpot(ids, 3, "x", { kind: "none" }, -1),
            arrange.nextSpot(ids, 3, "x", { kind: "none" }, 1),
            arrange.nextSpot(ids, 2, "b", at(2), 1),
            arrange.nextSpot(ids, 2, "c", at(3, true), -1),
            arrange.nextSpot(ids, 2, "c", at(3), 1),
            arrange.nextSpot(ids, 2, "x", { kind: "none" }, -1),
          ];""")
        self.assertEqual(got, [
            {"kind": "at", "number": 1, "backlog": False},
            {"kind": "at", "number": 3, "backlog": False},
            None,
            {"kind": "none"},
            {"kind": "at", "number": 4, "backlog": False},
            None,
            {"kind": "at", "number": 2, "backlog": True},
            {"kind": "at", "number": 3, "backlog": False},
            {"kind": "at", "number": 3, "backlog": True},
            {"kind": "at", "number": 4, "backlog": True},
        ])

    def test_a_goal_placed_among_the_numbers_gets_its_own_priority_and_the_list_numbers_one_to_n(self) -> None:
        got = run("""const p = (id, rank, goals) => ({ id, version: 1, rank, cut_line: false, goals: goals.map((g) => ({ id: g, version: 2, summary: "Goal " + g })) });
          const list = { org_unit: "excaliwire", period: "2026-Q4" };
          const lists = [p("PRI-1", 1, ["A"]), p("PRI-2", 2, ["B", "C"]), p("PRI-3", 3, []), p("PRI-4", 4, ["D"])];
          return [
            arrange.arrangeBatch(lists, { id: "N", version: 5, summary: "New goal" }, { kind: "at", number: 1, backlog: false }, 4, list, "Moved").commands,
            arrange.arrangeBatch(lists, { id: "D", version: 2, summary: "Goal D" }, { kind: "at", number: 2, backlog: false }, 4, list, "Moved").commands,
            arrange.arrangeBatch(lists, { id: "N", version: 5, summary: "New goal" }, { kind: "at", number: 3, backlog: false }, 4, list, "Moved").commands,
          ];""")
        new, up, inside = got
        # N takes number 1 with a new Priority, and the Priorities after it move down one. The empty PRI-3 ranks last.
        self.assertEqual([(c["op"], c["kind"], c.get("id", c.get("ref")), c["fields"]) for c in new], [
            ("update", "priority", "PRI-1", {"rank": 2}),
            ("update", "priority", "PRI-2", {"rank": 3}),
            ("update", "priority", "PRI-3", {"rank": 5}),
            ("create", "priority", "$p1", {"org_unit": "excaliwire", "period": "2026-Q4", "rank": 1, "title": "New goal"}),
            ("update", "goal", "N", {"priority": "$p1", "parent": None}),
        ])
        self.assertTrue(all(c["reason"] == "Moved" for c in new))
        self.assertEqual([(c["id"], c["fields"]) for c in up], [("PRI-4", {"rank": 2}), ("PRI-2", {"rank": 3}), ("PRI-3", {"rank": 4})])
        # Review of #90: the batch writes no goal but the moved one, so B and C keep their shared Priority. A drop between them lands after both.
        self.assertEqual([c["id"] for c in inside if c["kind"] == "goal"], ["N"])
        self.assertEqual([c["fields"]["rank"] for c in inside if c["op"] == "create"], [3])

    def test_a_goal_leaving_a_priority_it_held_alone_retires_it_and_the_rest_close_up(self) -> None:
        # Ported from #94: a Priority emptied by a move retires, so empty Priorities do not pile up after the list. An empty Priority the move did not empty stays.
        got = run("""const p = (id, rank, goals, cut_line = false) => ({ id, version: 1, rank, cut_line, goals: goals.map((g) => ({ id: g, version: 2, summary: "Goal " + g })) });
          const list = { org_unit: "excaliwire", period: "2026-Q4" };
          const lists = [p("PRI-1", 1, ["A"]), p("PRI-2", 2, ["B"], true), p("PRI-3", 3, ["C"]), p("PRI-4", 4, [])];
          const fields = (batch) => batch.commands.map((c) => [c.kind, c.id ?? c.ref, c.fields]);
          return [
            fields(arrange.arrangeBatch(lists, { id: "A", version: 2, summary: "Goal A" }, { kind: "none" }, 2, list, "Moved")),
            fields(arrange.arrangeBatch(lists, { id: "B", version: 2, summary: "Goal B" }, { kind: "into", goal: "C" }, 2, list, "Moved")),
          ];""")
        none, into = got
        self.assertEqual(none, [
            ["goal", "A", {"priority": None, "parent": None}],
            ["priority", "PRI-2", {"rank": 1}],
            ["priority", "PRI-3", {"rank": 2}],
            ["priority", "PRI-4", {"rank": 3}],
            ["priority", "PRI-1", {"status": "Retired"}],
        ])
        # B held the cut line: A is now the last goal above it, and B's Priority retires.
        self.assertEqual(into, [
            ["goal", "B", {"priority": None, "parent": "C"}],
            ["priority", "PRI-1", {"cut_line": True}],
            ["priority", "PRI-3", {"rank": 2}],
            ["priority", "PRI-4", {"rank": 3}],
            ["priority", "PRI-2", {"status": "Retired", "cut_line": False}],
        ])

    def test_a_move_inside_one_part_keeps_the_backlog_where_it_is(self) -> None:
        # Chelsea, 2026-11-06: moving the last goal above the cut line up put the goal after it under the line. The line now stays after the third goal.
        got = run("""const p = (id, rank, goals, cut_line = false) => ({ id, version: 1, rank, cut_line, goals: goals.map((g) => ({ id: g, version: 2, summary: "Goal " + g })) });
          const list = { org_unit: "excaliwire", period: "2026-Q4" };
          const lists = [p("PRI-1", 1, ["A"]), p("PRI-2", 2, ["B"]), p("PRI-3", 3, ["C"], true), p("PRI-4", 4, ["D"])];
          const fields = (batch) => batch.commands.map((c) => [c.id ?? c.ref, c.fields]);
          return [
            fields(arrange.arrangeBatch(lists, { id: "C", version: 2, summary: "Goal C" }, { kind: "at", number: 1, backlog: false }, 3, list, "Moved")),
            fields(arrange.arrangeBatch(lists, { id: "D", version: 2, summary: "Goal D" }, { kind: "at", number: 4, backlog: false }, 3, list, "Moved")),
            fields(arrange.arrangeBatch(lists, { id: "B", version: 2, summary: "Goal B" }, { kind: "at", number: 3, backlog: true }, 3, list, "Moved")),
            fields(arrange.arrangeBatch(lists, { id: "N", version: 1, summary: "Goal N" }, { kind: "at", number: 4, backlog: true }, 3, list, "Moved")),
          ];""")
        up, out, down, joined = got
        self.assertEqual(up, [["PRI-3", {"rank": 1, "cut_line": False}], ["PRI-1", {"rank": 2}], ["PRI-2", {"rank": 3, "cut_line": True}]])
        # D joins the goals above the line: the Backlog is empty, so no Priority has the cut line.
        self.assertEqual(out, [["PRI-3", {"cut_line": False}]])
        # B goes to the Backlog: C is now the last goal above the line and keeps it.
        self.assertEqual(down, [["PRI-3", {"rank": 2}], ["PRI-2", {"rank": 3}]])
        # A new goal dropped in the Backlog leaves the line where it is.
        self.assertEqual(joined, [["PRI-4", {"rank": 5}], ["$p4", {"org_unit": "excaliwire", "period": "2026-Q4", "rank": 4, "title": "Goal N"}], ["N", {"priority": "$p4", "parent": None}]])
