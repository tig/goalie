"""The goal page lists the goal's pull requests under Pull requests, with one line that counts them by state, and Home's goal row shows that count (SPEC.md section 6.7).
Measured in headless Chrome on the built app, signed in as Chelsea, with GitHub not configured: a state comes only from what GOALIE stored."""

from __future__ import annotations

import unittest

from pull_requests_store import with_pull_requests
from test_web_work_item_edit import scenario
from web_browser import signed_app

SECTION = scenario("""
  await sleep(600);
  const section = document.querySelector(".gpulls");
  if (!section) return { section: false };
  const rows = [...section.querySelectorAll(".prow")].map((row) => ({
    mark: row.querySelector(".pmark")?.className ?? null,
    title: row.querySelector("a.ptitle")?.textContent ?? null,
    href: row.querySelector("a.ptitle")?.getAttribute("href") ?? null,
    state: row.querySelector(".pstate")?.textContent ?? null,
    key: row.querySelector("a.pkey")?.textContent ?? null,
    keyHref: row.querySelector("a.pkey")?.getAttribute("href") ?? null,
  }));
  const after = section.previousElementSibling?.classList.contains("gwork") ?? false;
  return { section: true, heading: section.querySelector("h2")?.textContent ?? null, count: section.querySelector(".pcount")?.textContent ?? null, rows, after };
""", ready=".gwork")

NO_SECTION = scenario("""
  return { section: Boolean(document.querySelector(".gpulls")) };
""", ready=".gwork")

HOME = scenario("""
  const count = (id) => document.querySelector(`.row[data-gid="${id}"] a.title .pulls`)?.getAttribute("title") ?? null;
  return { xw3: count("XW-0003"), xw4: count("XW-0004"), xw1: count("XW-0001") };
""", ready='.row[data-gid="XW-0004"]')

# Rule 19b: the count is one line in every Home view. Where the words do not fit, each state's mark and number show, and the words stay for a screen reader.
ONE_LINE = scenario("""
  await sleep(400);
  const lines = [...document.querySelectorAll(".row[data-gid] .pulls")].filter((el) => el.offsetParent !== null).map((el) => {
    const one = parseFloat(getComputedStyle(el).lineHeight) || 16;
    return { id: el.closest(".row").dataset.gid, oneLine: el.getBoundingClientRect().height <= one * 1.5, compact: el.classList.contains("compact"),
      marks: el.querySelectorAll(".pmarks .pmark").length, spoken: el.querySelector(".vh")?.textContent ?? null, title: el.getAttribute("title") };
  });
  return lines.length ? { lines } : null;
""", ready='.row[data-gid="XW-0004"]')


class PullRequestScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        holder: dict[str, dict[str, str]] = {}
        with signed_app(prepare=lambda store: holder.setdefault("items", with_pull_requests(store))) as (open_page, _api):
            cls.items = holder["items"]
            cls.page = open_page(1280, SECTION, "/goals/XW-0004")
            cls.none = open_page(1280, NO_SECTION, "/goals/XW-0001")
            cls.home = open_page(1280, HOME, "/?view=list")
            cls.lines = {f"{view} {width}": open_page(width, ONE_LINE, f"/?view={view}") for view in ("timeline", "list") for width in (1440, 1100, 390)}

    def test_the_section_is_under_the_work_items(self) -> None:
        self.assertTrue(self.page["section"])
        self.assertTrue(self.page["after"])
        self.assertTrue(self.page["heading"].startswith("Pull requests"))

    def test_the_count_line_leaves_a_zero_out(self) -> None:
        self.assertEqual(self.page["count"], "1 open · 1 draft · 1 merged · 1 closed")

    def test_each_row_has_a_mark_the_title_the_state_word_and_the_work_item(self) -> None:
        rows = self.page["rows"]
        self.assertEqual(len(rows), 5)
        first = rows[0]
        self.assertIn("draft", first["mark"])
        self.assertEqual(first["title"], "Draw pull request rows on the goal page")
        self.assertEqual(first["href"], "https://github.com/example/onboarding/pull/11")
        self.assertEqual(first["state"], "draft")
        self.assertEqual(first["key"], self.items["rows"])
        self.assertEqual(first["keyHref"], f"/work/{self.items['rows']}")
        self.assertEqual([r["state"] for r in rows], ["draft", "merged", "", "closed", "open"])

    def test_a_pull_request_not_read_yet_shows_its_short_name_and_no_state(self) -> None:
        unread = self.page["rows"][2]
        self.assertEqual(unread["title"], "onboarding#15")
        self.assertEqual(unread["state"], "")

    def test_the_section_is_absent_with_no_pull_requests(self) -> None:
        self.assertFalse(self.none["section"])

    def test_home_shows_the_count_on_the_goal_row(self) -> None:
        self.assertEqual(self.home["xw4"], "Pull requests: 1 open · 1 draft · 1 merged · 1 closed")
        self.assertEqual(self.home["xw3"], "Pull requests: 1 open · 1 draft · 1 merged · 1 closed")
        self.assertIsNone(self.home["xw1"])

    def test_the_count_is_one_line_in_every_home_view(self) -> None:
        for name, seen in self.lines.items():
            for line in seen["lines"]:
                with self.subTest(view=name, goal=line["id"]):
                    self.assertTrue(line["oneLine"], line)
                    self.assertEqual(line["title"], "Pull requests: 1 open · 1 draft · 1 merged · 1 closed")
                    if line["compact"]:
                        self.assertEqual(line["marks"], 4)
                        self.assertEqual(line["spoken"], line["title"])

    def test_the_timeline_at_1440_keeps_the_count_on_one_line(self) -> None:
        lines = self.lines["timeline 1440"]["lines"]
        self.assertTrue(lines)
        self.assertTrue(all(line["oneLine"] for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
