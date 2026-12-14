"""The built app in headless Chrome on the Excaliwire seed. Shared by the browser tests. The default actor is Chelsea."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from goalie_cli import SERVER, Store, update
from live_server import get, running_server, signed

MEASURE = Path(__file__).resolve().parent / "measure_page.mjs"
BUILD = SERVER / "web" / "dist" / "index.html"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

Open = Callable[..., Any]


def chrome() -> str | None:
    found = os.environ.get("CHROME") or next((p for p in map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")) if p), None)
    return found or (MAC_CHROME if Path(MAC_CHROME).is_file() else None)


@contextmanager
def signed_app(*seeds: str, actor: str = "chelsea", ranks: bool = False, settings: dict[str, Any] | None = None) -> Iterator[tuple[Open, Callable[[str], Any]]]:
    """Yield open(width, expression, path="/"), which loads the page in a fresh Chrome and returns what the expression gives, and api(path), which reads the API as actor.
    Each of seeds (a path under server/) loads after the Excaliwire seed. With ranks, actor owns the Excaliwire org unit, so it ranks its Priorities.
    The GOALIE owner adds settings to the seed's owner settings before the server starts.
    CI builds the app and has Chrome, so there a missing one fails. A local run without them skips."""
    browser = chrome()
    missing = "no Chrome (set CHROME)" if not browser else "no build (run npm run build --prefix server)" if not BUILD.is_file() else ""
    if missing:
        if os.environ.get("CI"):
            raise AssertionError(missing)
        raise unittest.SkipTest(missing)
    store = Store()
    try:
        for seed in ("", *seeds):
            code, result = store.run("seed", *([seed] if seed else []))
            assert code == 0, result
        who = store.read("actor", actor)
        subject = f"sub-{actor}"
        assert store.write("tig", update("actor", actor, who["version"], {"subject": subject}))["ok"]
        if ranks:
            unit = store.read("org_unit", "excaliwire")
            assert store.write("tig", update("org_unit", "excaliwire", unit["version"], {"owner": actor}))["ok"]
        if settings:
            owner = store.read("owner_settings", "owner")
            assert store.write("tig", update("owner_settings", "owner", owner["version"], {"settings": {**owner["settings"], **settings}}))["ok"]
        token, env = signed(subject)
        with running_server(store.path, env) as (proc, port):
            assert get(proc, port, "/health").status == 200

            def open_page(width: int, expression: str, path: str = "/") -> Any:
                done = subprocess.run(["node", str(MEASURE), str(browser), f"http://127.0.0.1:{port}{path}", str(width), "812", expression], capture_output=True, text=True, timeout=90, env={**os.environ, "GOALIE_TOKEN": token})
                if done.returncode != 0:
                    raise AssertionError(done.stderr)
                return json.loads(done.stdout)

            def api(path: str) -> Any:
                reply = get(proc, port, path, {"Authorization": f"Bearer {token}"})
                assert reply.status == 200, reply.body
                return json.loads(reply.body)

            yield open_page, api
    finally:
        store.close()
