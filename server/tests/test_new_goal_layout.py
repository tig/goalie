"""New goal's layout (interaction rules NG7 to NG10) at 1440 px, at 960 px, and on a 390 px touch phone. At 1440 px the form is on the left and one 400 px rail is on the right, with Create goal and Cancel at its foot, and Details is one bar under Needed to save. At 960 px and on a phone it is one column with Create fixed to the bottom. At every width nothing is clipped and the page does not scroll sideways. On touch every control answers a 44 by 44 px tap. Measured in headless Chrome on the built app, in the skin default and in the skin glass."""

from __future__ import annotations

import unittest

from web_browser import signed_app

# Null until the form has drawn. The form is filled as Ambition with its Promotion Milestone date, so that block is measured too.
NEW_GOAL = """(async () => {
  if (!document.querySelector(".ngfound")) return null;
  await document.fonts.ready;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const input = (command) => new Promise((resolve, reject) => {
    window.__goalieInputDone ??= {};
    const id = Math.floor(Math.random() * 1e9);
    window.__goalieInputDone[id] = (error) => (error ? reject(new Error(error)) : resolve());
    window.goalieInput(JSON.stringify({ id, ...command }));
  });
  if (innerWidth < 500) { await input({ touch: "on" }); await sleep(200); }
  const set = (el, value) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, value); el.dispatchEvent(new Event("input", { bubbles: true })); };
  set(document.querySelector("#ng-summary input"), "Hire a second engineer");
  set(document.querySelector("#ng-due_date input"), "2027-03-01");
  await sleep(50);
  [...document.querySelectorAll("#ng-date_type .tile")].find((t) => t.textContent.startsWith("Ambition")).click();
  await sleep(100);
  set(document.querySelector("#ng-milestone_date input"), "2027-01-23");
  await sleep(900);
  const box = (sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height }; };
  const main = document.querySelector("main.newgoal");
  const shown = [...main.querySelectorAll("*")].filter((e) => e.getClientRects().length);
  const outside = shown.filter((e) => { const r = e.getBoundingClientRect(); return r.left < -0.5 || r.right > innerWidth + 0.5; }).map((e) => e.className || e.tagName);
  const clipped = shown.filter((e) => !e.matches("input, select, textarea, .vh") && getComputedStyle(e).overflowX !== "visible" && e.scrollWidth > e.clientWidth + 1).map((e) => e.className || e.tagName);
  // A control's tap area is its box, or its ::after area when it draws one (rule 29).
  const area = (e) => {
    const r = e.getBoundingClientRect();
    const after = getComputedStyle(e, "::after");
    const pad = after.content !== "none" && after.position === "absolute";
    return { width: Math.max(r.width, pad ? parseFloat(after.width) : 0), height: Math.max(r.height, pad ? parseFloat(after.height) : 0) };
  };
  const small = shown.filter((e) => e.matches("a, button, input, select, textarea, [role=radio]")).map((e) => ({ name: e.textContent.trim().slice(0, 30) || e.className || e.tagName, ...area(e) })).filter((a) => a.width < 44 || a.height < 44);
  const create = document.querySelector(".btn.create");
  return {
    viewport: document.documentElement.clientWidth,
    page: document.documentElement.scrollWidth,
    height: innerHeight,
    coarse: matchMedia("(pointer: coarse)").matches,
    outside, clipped, small,
    form: box(".ngform"), found: box(".ngfound"), details: box(".ngdetails"), rail: box(".ngrail"),
    create: box(".btn.create"), cancel: box(".ngrail .cancel"), createFixed: getComputedStyle(create).position === "fixed",
    railBody: (() => { const b = document.querySelector(".ngrailbody") ?? document.querySelector(".ngrail"); return { scroll: b.scrollWidth, client: b.clientWidth }; })(),
  };
})()"""

WIDTHS = (1440, 960, 390)


class NewGoalLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.got = {}
        for skin in ("default", "glass"):
            with signed_app(settings={"skin": skin} if skin == "glass" else None) as (open_page, _):
                for width in WIDTHS:
                    cls.got[(skin, width)] = open_page(width, NEW_GOAL, "/goals/new")

    def test_nothing_is_clipped_and_the_page_does_not_scroll_sideways(self) -> None:
        for key, got in self.got.items():
            self.assertLessEqual(got["page"], got["viewport"], key)
            self.assertEqual(got["outside"], [], key)
            self.assertEqual(got["clipped"], [], key)
            self.assertLessEqual(got["railBody"]["scroll"], got["railBody"]["client"] + 1, key)

    def test_at_1440_the_rail_is_on_the_right_with_create_and_cancel_at_its_foot(self) -> None:
        for skin in ("default", "glass"):
            got = self.got[(skin, 1440)]
            rail, create, cancel = got["rail"], got["create"], got["cancel"]
            self.assertGreaterEqual(rail["left"], got["form"]["right"], skin)
            self.assertAlmostEqual(rail["width"], 400, delta=1, msg=skin)
            self.assertLessEqual(rail["bottom"], got["height"], skin)
            self.assertFalse(got["createFixed"], skin)
            for button in (create, cancel):
                self.assertGreaterEqual(button["left"], rail["left"], skin)
                self.assertLessEqual(button["right"], rail["right"], skin)
                # The rail's padding is 22 px: the buttons sit on its bottom edge.
                self.assertAlmostEqual(button["bottom"], rail["bottom"] - 22, delta=1, msg=skin)
            self.assertLess(create["right"], cancel["left"], skin)

    def test_at_1440_details_is_one_bar_under_needed_to_save(self) -> None:
        for skin in ("default", "glass"):
            got = self.got[(skin, 1440)]
            self.assertGreater(got["details"]["top"], got["found"]["bottom"], skin)
            self.assertAlmostEqual(got["details"]["left"], got["found"]["left"], delta=1, msg=skin)
            # One bar: the 44 px head and at most two lines of values, with its padding.
            self.assertLessEqual(got["details"]["height"], 80, skin)

    def test_at_960_and_on_a_phone_it_is_one_column_with_create_fixed_to_the_bottom(self) -> None:
        for skin in ("default", "glass"):
            for width in (960, 390):
                got = self.got[(skin, width)]
                self.assertGreaterEqual(got["rail"]["top"], got["details"]["bottom"], (skin, width))
                self.assertTrue(got["createFixed"], (skin, width))
                self.assertLessEqual(got["create"]["bottom"], got["height"], (skin, width))
                self.assertGreaterEqual(got["create"]["height"], 48, (skin, width))

    def test_on_a_touch_phone_every_control_answers_a_44_px_tap(self) -> None:
        for skin in ("default", "glass"):
            got = self.got[(skin, 390)]
            self.assertTrue(got["coarse"], skin)
            self.assertEqual(got["small"], [], skin)


if __name__ == "__main__":
    unittest.main()
