"""A goal's pull requests on the Excaliwire seed, with made-up repositories. The goal page test, the Home test, and the browser test share it.

XW-0004 names example/onboarding. Its sub-goal XW-0005 names example/billing. github_ref holds what GitHub last said about four of them.
XW-0004 lists, in order: #11 draft (fresh), #13 merged (read ten minutes ago), #15 (never read), then XW-0005's #21 closed and #22 open.
It does not list the issue #12, the Deleted work item's #14, or #31 in example/legacy, which XW-0004 named when the link was written and names no more.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from goalie_cli import Store, update

ONBOARDING = "https://github.com/example/onboarding"
BILLING = "https://github.com/example/billing"
LEGACY = "https://github.com/example/legacy"


def _ok(result: Any) -> Any:
    if not result.get("ok"):
        raise AssertionError(result)
    return result


def _name_repos(store: Store, goal: str, repos: list[str]) -> None:
    row = store.read("goal", goal)
    kept = [entry for entry in (row.get("work_product") or []) if "repo" not in entry]
    _ok(store.write("tig", update("goal", goal, row["version"], {"work_product": [*kept, *({"repo": f"github.com/{r}"} for r in repos)]}, "Name the repositories")))


def _item(store: Store, goal: str, title: str, links: list[str], status: str = "In Progress") -> str:
    result = _ok(store.write("chelsea", {"op": "create", "kind": "work_item", "fields": {"goal": goal, "title": title, "owner": "chelsea", "status": status, "links": links}, "reason": "Filed"}))
    return next(e["entity"] for e in result["events"])


def _remember(store: Store, repo: str, number: int, title: str, state: str, *, merged: bool = False, draft: bool = False, age_ms: int = 0) -> None:
    with sqlite3.connect(store.path) as db:
        db.execute(
            "INSERT INTO github_ref (repo, number, kind, title, state, merged, draft, updated_at, fetched_at) VALUES (?, ?, 'pull', ?, ?, ?, ?, NULL, ?)",
            (repo, number, title, state, int(merged), int(draft), int(time.time() * 1000) - age_ms),
        )
    db.close()


def with_pull_requests(store: Store) -> dict[str, str]:
    """Write the goals' repositories, the work items, and the stored states. Return each work item's key by a short name."""
    settings = store.read("owner_settings", "owner")
    _ok(store.write("tig", update("owner_settings", "owner", settings["version"], {"settings": {**settings["settings"], "github_repos": ["example/onboarding", "example/billing", "example/legacy"]}})))
    _name_repos(store, "XW-0004", ["example/onboarding", "example/legacy"])
    _name_repos(store, "XW-0005", ["example/billing"])
    items = {
        "rows": _item(store, "XW-0004", "Draw the pull request rows", [f"{ONBOARDING}/pull/11", f"{ONBOARDING}/issues/12"]),
        "count": _item(store, "XW-0004", "Count the pull requests by state", [f"{ONBOARDING}/pull/13", f"{ONBOARDING}/pull/11"]),
        "dropped": _item(store, "XW-0004", "Dropped work", [f"{ONBOARDING}/pull/14"], status="Deleted"),
        "legacy": _item(store, "XW-0004", "Move the old sign-up form", [f"{LEGACY}/pull/31"]),
        "unread": _item(store, "XW-0004", "Show a pull request GOALIE has not read", [f"{ONBOARDING}/pull/15"]),
        "closed": _item(store, "XW-0005", "Try the first invoice layout", [f"{BILLING}/pull/21"]),
        "open": _item(store, "XW-0005", "Send the invoice email", [f"{BILLING}/pull/22"]),
    }
    _name_repos(store, "XW-0004", ["example/onboarding"])
    _remember(store, "example/onboarding", 11, "Draw pull request rows on the goal page", "open", draft=True)
    _remember(store, "example/onboarding", 13, "Count pull requests by state", "closed", merged=True, age_ms=10 * 60 * 1000)
    _remember(store, "example/billing", 21, "First invoice layout", "closed")
    _remember(store, "example/billing", 22, "Invoice email", "open")
    return items
