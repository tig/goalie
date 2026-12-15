"""The Tiles view (SPEC.md §8.2) and the glass bottom bar (rules T1 to T9). Measured in headless Chrome on the built app with tests/tiles_seed.json, signed in as Chelsea.
The mouse and the keys are real input through Chrome (measure_page.mjs). Cmd K is a synthetic keydown, because measure_page.mjs sends no modifier keys."""

from __future__ import annotations

import json
import unittest

from web_browser import signed_app

SEED = "tests/tiles_seed.json"
GLASS = {"skin": "glass", "home_view": "tiles"}

SETUP = """
  if (!document.querySelector(READY)) return null;
  await document.fonts.ready;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  await sleep(300);
  const input = (command) => new Promise((resolve, reject) => {
    window.__goalieInputDone ??= {};
    const id = Math.floor(Math.random() * 1e9);
    window.__goalieInputDone[id] = (error) => (error ? reject(new Error(error)) : resolve());
    window.goalieInput(JSON.stringify({ id, ...command }));
  });
  const at = (el) => { const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; };
  const click = async (el) => { el.scrollIntoView({ block: "center" }); await input({ mouse: "left", ...at(el) }); await sleep(250); };
  const type = async (text) => { await input({ text }); await sleep(400); };
  const key = async (name) => { await input({ key: name }); await sleep(150); };
  const names = () => [...document.querySelectorAll(".otile h2")].map((h) => h.textContent.trim());
  const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height }; };
  const until = async (test) => { for (let i = 0; i < 50; i++) { if (test()) return true; await sleep(100); } return false; };
"""


def scenario(steps: str, ready: str = ".tilegrid .otile") -> str:
    return f"(async () => {{ const READY = {json.dumps(ready)}; {SETUP} {steps} }})()"


LAYOUT = scenario("""
  const tiles = [...document.querySelectorAll(".otile")];
  const inside = (inner, outer) => inner.left >= outer.left - 0.5 && inner.right <= outer.right + 0.5 && inner.top >= outer.top - 0.5 && inner.bottom <= outer.bottom + 0.5;
  const clipped = tiles.flatMap((t) => [...t.querySelectorAll(".tiletop, .tilehealth, .tilerow:not(.over)")].filter((e) => !inside(box(e), box(t))).map((e) => e.className));
  const targets = [...document.querySelectorAll(".tileplus, .btn.nygo, .nyagent, .barset, .search.find, .tileacts .count, .btn.tilenew")].map((e) => [e.className, Math.round(box(e).width), Math.round(box(e).height)]);
  const bar = document.querySelector("footer.bottombar");
  const ny = document.querySelector("aside.needsyou");
  return {
    names: names(),
    sizes: tiles.map((t) => t.className.match(/size-(\\w+)/)[1]),
    widths: tiles.map((t) => Math.round(box(t).width)),
    tileTop: box(tiles[0]).top,
    needsTop: box(ny).top,
    hscroll: document.documentElement.scrollWidth - window.innerWidth,
    clipped,
    targets,
    topBar: !!document.querySelector("header.top"),
    bar: bar && { position: getComputedStyle(bar).position, bottom: Math.round(window.innerHeight - box(bar).bottom) },
    head: document.querySelector(".tilehead")?.innerText ?? "",
    cards: [...document.querySelectorAll(".nycard")].map((c) => c.querySelectorAll("a, button").length),
    agents: [...document.querySelectorAll(".nyagent")].map((a) => a.querySelector(".nytitle").textContent),
    tabs: !!document.querySelector("button.vtab"),
  };
""")

COUNT_FILTERS = scenario("""
  const before = names();
  await click([...document.querySelectorAll(".tileacts .count")].find((b) => b.textContent.includes("On track")));
  await until(() => location.search.includes("health"));
  return { before, after: names(), search: location.search };
""")

PLUS_OPENS_NEW_GOAL = scenario("""
  const tile = [...document.querySelectorAll(".otile")].find((t) => t.querySelector("h2").textContent === "Design");
  await click(tile.querySelector(".tileplus"));
  await until(() => document.querySelector("main form"));
  const details = [...document.querySelectorAll("main summary, main button")].find((b) => b.textContent.trim().startsWith("Details"));
  if (details) await click(details);
  const opened = await until(() => document.querySelector("main").innerText.includes("from Design"));
  return { path: location.pathname + location.search, opened, label: tile.querySelector(".tileplus").getAttribute("aria-label") };
""")

BAR_SEARCH = scenario("""
  const field = document.querySelector("footer.bottombar .search.find input");
  await click(field);
  await type("load");
  await until(() => location.search.includes("q=load"));
  return { names: names(), search: location.search, label: field.getAttribute("aria-label"), placeholder: field.placeholder };
""")

MENU = scenario("""
  const button = document.querySelector(".barset");
  await click(button);
  const items = [...document.querySelectorAll(".upmenu [role=menuitem]")].map((i) => i.textContent.trim());
  const first = document.activeElement?.textContent.trim();
  await key("Tab");
  const tabbed = { open: !!document.querySelector(".upmenu"), inMenu: !!document.activeElement?.closest(".upmenu") };
  await click(button);
  const reopened = !!document.querySelector(".upmenu");
  await key("Escape");
  const escaped = { open: !!document.querySelector(".upmenu"), focus: document.activeElement === button };
  await click(button);
  await click([...document.querySelectorAll(".upmenu [role=menuitem]")].find((i) => i.textContent.trim() === "List"));
  await until(() => document.querySelector(".board"));
  return { items, first, label: button.getAttribute("aria-label"), tabbed, reopened, escaped, after: location.search, closed: !document.querySelector(".upmenu") };
""")

CMD_K = scenario("""
  document.body.focus();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true, bubbles: true }));
  await sleep(100);
  const meta = document.activeElement?.closest(".search.find") !== null && document.activeElement?.tagName === "INPUT";
  document.activeElement.blur();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true, bubbles: true }));
  await sleep(100);
  return { meta, ctrl: document.activeElement?.closest(".search.find") !== null && document.activeElement?.tagName === "INPUT" };
""")

GOAL_PAGE_BAR = scenario("""
  return { bar: !!document.querySelector("footer.bottombar .search.find"), topBar: !!document.querySelector("header.top"), hscroll: document.documentElement.scrollWidth - window.innerWidth };
""", "main h1")

EMPTY = scenario("""
  return { names: names(), needs: document.querySelector("aside.needsyou")?.innerText ?? "" };
""", "aside.needsyou .note")

DEFAULT_SKIN = scenario("""
  const tab = (name) => [...document.querySelectorAll("button.vtab")].find((t) => t.textContent.trim() === name);
  const before = !!document.querySelector(".tilegrid");
  await click(tab("Tiles"));
  await until(() => document.querySelector(".tilegrid"));
  const on = { grid: !!document.querySelector(".tilegrid"), needs: !!document.querySelector(".tilesin aside.needsyou"), search: location.search, topBar: !!document.querySelector("header.top"), bar: !!document.querySelector("footer.bottombar") };
  await click(tab("Timeline"));
  await until(() => !document.querySelector(".tilegrid"));
  return { before, on, off: !document.querySelector(".tilegrid"), search: location.search };
""", "button.vtab")


class GlassTilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with signed_app(SEED, settings=GLASS) as (open_page, _):
            cls.wide = open_page(1440, LAYOUT)
            cls.phone = open_page(390, LAYOUT)
            cls.count = open_page(1440, COUNT_FILTERS)
            cls.plus = open_page(1440, PLUS_OPENS_NEW_GOAL)
            cls.search = open_page(1440, BAR_SEARCH)
            cls.menu = open_page(1440, MENU)
            cls.keys = open_page(1440, CMD_K)
            cls.goal = open_page(1440, GOAL_PAGE_BAR, "/goals/XW-0012")

    def test_the_home_view_setting_opens_home_on_tiles_with_the_header_and_no_top_bar(self) -> None:
        self.assertEqual(self.wide["names"], ["Excaliwire", "Engineering", "Design", "Finance"], self.wide)
        self.assertEqual(self.wide["sizes"], ["xl", "l", "s", "s"])
        self.assertFalse(self.wide["topBar"])
        self.assertFalse(self.wide["tabs"])
        self.assertIn("Bigger tile, bigger priority. Every date says its Date Type.", self.wide["head"])
        self.assertIn("New goal", self.wide["head"])

    def test_each_needs_you_row_has_one_action(self) -> None:
        self.assertEqual(self.wide["cards"], [1, 1, 1], self.wide)
        self.assertEqual(self.wide["agents"], ["Fix the login timeout", "Match receipts to payouts"])

    def test_nothing_is_clipped_and_nothing_scrolls_sideways(self) -> None:
        for name, page in (("1440", self.wide), ("phone", self.phone)):
            with self.subTest(width=name):
                self.assertLessEqual(page["hscroll"], 0, page)
                self.assertEqual(page["clipped"], [], page)

    def test_the_bottom_bar_is_fixed_at_the_foot_of_the_page(self) -> None:
        for page in (self.wide, self.phone):
            self.assertEqual(page["bar"]["position"], "fixed", page)
            self.assertGreaterEqual(page["bar"]["bottom"], 0)

    def test_a_phone_shows_needs_you_first_then_tiles_all_one_size(self) -> None:
        self.assertLess(self.phone["needsTop"], self.phone["tileTop"], self.phone)
        self.assertEqual(len(set(self.phone["widths"])), 1, self.phone["widths"])

    def test_every_target_on_a_phone_is_at_least_44_px(self) -> None:
        small = [t for t in self.phone["targets"] if t[1] < 44 or t[2] < 44]
        self.assertEqual(small, [], self.phone["targets"])

    def test_a_health_count_filters_the_tiles(self) -> None:
        self.assertEqual(self.count["search"], "?health=GREEN", self.count)
        self.assertEqual(self.count["after"], ["Design", "Excaliwire"])

    def test_a_tile_plus_opens_new_goal_in_its_org_unit(self) -> None:
        self.assertEqual(self.plus["path"], "/goals/new?unit=design", self.plus)
        self.assertTrue(self.plus["opened"], self.plus)
        self.assertEqual(self.plus["label"], "New goal in Design")

    def test_typing_in_the_bottom_bar_searches_goals(self) -> None:
        self.assertEqual(self.search["search"], "?q=load", self.search)
        self.assertEqual(self.search["names"], ["Engineering"])
        self.assertEqual(self.search["label"], "Search goals")
        self.assertEqual(self.search["placeholder"], "Find, do, or ask")

    def test_the_menu_holds_the_pages_and_keeps_the_menu_keys(self) -> None:
        self.assertEqual(self.menu["items"], ["Home", "Timeline", "List", "Calendar", "My goals", "Work items", "New goal", "Feedback"], self.menu)
        self.assertEqual(self.menu["label"], "Menu")
        self.assertEqual(self.menu["first"], "Home")
        # Tab closes the menu and moves on from the Menu button, as on the avatar menu.
        self.assertEqual(self.menu["tabbed"], {"open": False, "inMenu": False})
        self.assertTrue(self.menu["reopened"])
        self.assertEqual(self.menu["escaped"], {"open": False, "focus": True})
        self.assertEqual(self.menu["after"], "?view=list")
        self.assertTrue(self.menu["closed"])

    def test_cmd_k_and_ctrl_k_focus_the_find_field(self) -> None:
        self.assertEqual(self.keys, {"meta": True, "ctrl": True})

    def test_a_goal_page_shows_the_bottom_bar_in_place_of_the_top_bar(self) -> None:
        self.assertEqual(self.goal, {"bar": True, "topBar": False, "hscroll": 0})


class EmptyNeedsYouTests(unittest.TestCase):
    def test_with_nothing_to_do_needs_you_says_so(self) -> None:
        with signed_app(settings=GLASS) as (open_page, _):
            page = open_page(1440, EMPTY)
        self.assertEqual(page["names"], ["Excaliwire"], page)
        self.assertIn("Nothing needs you.", page["needs"])
        self.assertIn("No agent has a work item In Progress.", page["needs"])


class DefaultSkinTilesTests(unittest.TestCase):
    def test_tiles_is_a_fourth_view_tab_under_the_top_bar(self) -> None:
        with signed_app(SEED) as (open_page, _):
            page = open_page(1440, DEFAULT_SKIN)
        self.assertFalse(page["before"], page)
        self.assertEqual(page["on"], {"grid": True, "needs": True, "search": "?view=tiles", "topBar": True, "bar": False})
        self.assertTrue(page["off"])
        self.assertEqual(page["search"], "")


if __name__ == "__main__":
    unittest.main()
