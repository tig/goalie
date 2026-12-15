"""The reads behind the Tiles view (SPEC.md §8.2): the tiles on GET /api/priorities, GET /api/needs-you, home_view, and New goal in a tile's org unit (GET /api/options?unit=)."""

from __future__ import annotations

import json
import unittest
from typing import Any

from goalie_cli import Store, update
from live_server import get, running_server, signed

SEED = "tests/tiles_seed.json"


def store_with(*seeds: str, settings: dict[str, Any] | None = None) -> Store:
    store = Store()
    for seed in ("", *seeds):
        code, result = store.run("seed", *([seed] if seed else []))
        assert code == 0, result
    chelsea = store.read("actor", "chelsea")
    assert store.write("tig", update("actor", "chelsea", chelsea["version"], {"subject": "sub-chelsea"}))["ok"]
    if settings:
        owner = store.read("owner_settings", "owner")
        assert store.write("tig", update("owner_settings", "owner", owner["version"], {"settings": {**owner["settings"], **settings}}))["ok"]
    return store


def read(store: Store, *paths: str) -> list[tuple[int, Any]]:
    token, env = signed("sub-chelsea")
    with running_server(store.path, env) as (proc, port):
        replies = [get(proc, port, path, {"Authorization": f"Bearer {token}"}) for path in paths]
    return [(r.status, json.loads(r.body)) for r in replies]


class TilesApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.store = store_with(SEED)
        (_, cls.body), (_, cls.needs), (cls.design_status, cls.design), (cls.nowhere_status, cls.nowhere) = read(cls.store, "/api/priorities", "/api/needs-you", "/api/options?unit=design", "/api/options?unit=nowhere")
        cls.tiles = {t["id"]: t for t in cls.body["tiles"]}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.store.close()

    def test_a_tile_per_unit_under_the_root_and_one_for_the_roots_own_goals(self) -> None:
        self.assertEqual([t["id"] for t in self.body["tiles"]], ["excaliwire", "design", "eng", "finance"])
        self.assertEqual(self.tiles["eng"]["name"], "Engineering")
        self.assertEqual(self.tiles["design"]["owner"], {"id": "chelsea", "name": "Chelsea"})

    def test_a_tile_holds_its_units_open_top_goals(self) -> None:
        self.assertEqual([g["id"] for g in self.tiles["excaliwire"]["goals"]], ["XW-0001", "XW-0002", "XW-0003"])
        self.assertEqual([g["id"] for g in self.tiles["design"]["goals"]], ["XW-0014", "XW-0016", "XW-0017"])
        self.assertEqual([g["id"] for g in self.tiles["finance"]["goals"]], ["XW-0015"])

    def test_one_numbered_list_counts_every_units_goals_that_serve_a_priority(self) -> None:
        numbers = {g["id"]: g.get("number") for t in self.body["tiles"] for g in t["goals"]}
        self.assertEqual(numbers, {"XW-0001": 1, "XW-0012": 2, "XW-0002": 3, "XW-0014": 4, "XW-0003": 5, "XW-0013": None, "XW-0015": None, "XW-0016": None, "XW-0017": None})

    def test_a_tile_goal_carries_its_path_to_green_and_its_slip(self) -> None:
        eng = {g["id"]: g for g in self.tiles["eng"]["goals"]}
        self.assertEqual(eng["XW-0012"]["ptg"]["text"], "Fix the login timeout")
        self.assertEqual(eng["XW-0013"]["dates"], [{"date": "2026-10-10", "kind": "Committed", "slipDays": 13}])
        self.assertTrue(eng["XW-0012"]["counted"])
        self.assertFalse(eng["XW-0013"]["counted"])

    def test_the_other_views_are_unchanged(self) -> None:
        # A child unit's goal is on no Priorities row of the root's view.
        ids = [g["id"] for p in self.body["funded"] + self.body["backlog"] for g in p["goals"]]
        self.assertEqual(ids, ["XW-0001", "XW-0002", "XW-0003"])
        self.assertEqual(self.body["summary"]["counts"], {"RED": 1, "YELLOW": 1, "GREEN": 1})

    def test_home_view_defaults_to_the_timeline(self) -> None:
        self.assertEqual(self.body["homeView"], "timeline")

    def test_needs_you_lists_what_waits_on_the_signed_in_actor(self) -> None:
        rows = sorted((r["kind"], r["goal"]["id"]) for r in self.needs["rows"])
        self.assertEqual(rows, [("late", "XW-0014"), ("promotion", "XW-0016"), ("slip", "XW-0015")])
        by = {r["kind"]: r for r in self.needs["rows"]}
        self.assertEqual(by["slip"]["days"], 8)
        self.assertEqual(by["promotion"]["days"], 4)
        self.assertEqual(by["late"]["item"]["title"], "Write the welcome copy")

    def test_agents_are_working_lists_their_work_items_in_progress(self) -> None:
        self.assertEqual(sorted(a["item"]["title"] for a in self.needs["agents"]), ["Fix the login timeout", "Match receipts to payouts"])
        self.assertEqual({a["agent"]["name"] for a in self.needs["agents"]}, {"Builder"})

    def test_new_goal_opens_in_the_org_unit_the_address_names(self) -> None:
        self.assertEqual(self.design_status, 200)
        self.assertEqual(self.design["orgUnit"], {"id": "design", "name": "Design", "level": "Program or Function"})
        self.assertEqual((self.design["defaults"]["org_unit"], self.design["defaults"]["level"]), ("design", "Program or Function"))

    def test_an_org_unit_that_does_not_exist_is_refused(self) -> None:
        self.assertEqual(self.nowhere_status, 404)
        self.assertEqual(self.nowhere["error"], "not_found")


class RootOnlyTests(unittest.TestCase):
    def test_with_no_unit_under_the_root_the_root_is_the_one_tile(self) -> None:
        store = store_with(settings={"home_view": "tiles"})
        try:
            (_, body), (_, needs) = read(store, "/api/priorities", "/api/needs-you")
        finally:
            store.close()
        self.assertEqual([(t["id"], t["name"]) for t in body["tiles"]], [("excaliwire", "Excaliwire")])
        self.assertEqual(body["homeView"], "tiles")
        self.assertEqual((needs["rows"], needs["agents"]), ([], []))


if __name__ == "__main__":
    unittest.main()
