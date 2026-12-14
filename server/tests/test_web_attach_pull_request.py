"""Attach pull request, beside Add on a goal page, files a work item for a pull request in a repository that is in github_repos and on that goal (SPEC.md §6.7).
Measured in headless Chrome on the built app, signed in as Chelsea, against a stand-in GitHub. The mouse and the keys are real input through Chrome (measure_page.mjs).

Prediction before the change: every test here fails, because the add row has no Attach pull request."""

from __future__ import annotations

import json
import threading
import unittest
from typing import Any

from goalie_cli import Store
from test_github_push import GOAL, GitHub, Handler, private_key, set_scope
from web_browser import signed_app

REPO = "example/onboarding"
PULL = f"https://github.com/{REPO}/pull/12"
TITLE = "Shorten the onboarding checklist"
OTHER_GOAL = "XW-0003"


class OnboardingHandler(Handler):
    """The stand-in GitHub, with an installation for the made-up repository."""

    def do_GET(self) -> None:
        if self._path() == f"/repos/{REPO}/installation":
            self._call()
            self._send(200, {"id": 77})
            return
        if self._path() == f"/repos/{REPO}/issues/12":
            self._call()
            self._send(200, {"title": TITLE, "state": "open", "pull_request": {"url": PULL}})
            return
        super().do_GET()


SETUP = """
  if (!document.querySelector(READY)) return null;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const input = (command) => new Promise((resolve, reject) => {
    window.__goalieInputDone ??= {};
    const id = Math.floor(Math.random() * 1e9);
    window.__goalieInputDone[id] = (error) => (error ? reject(new Error(error)) : resolve());
    window.goalieInput(JSON.stringify({ id, ...command }));
  });
  const at = (el) => { const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; };
  const click = async (el) => { el.scrollIntoView({ block: "center" }); await sleep(60); await input({ mouse: "left", ...at(el) }); await sleep(120); };
  const type = async (text) => { await input({ text }); await sleep(60); };
  const button = (text) => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === text);
  const wait = async (find) => { for (let i = 0; i < 40; i++) { const found = find(); if (found) return found; await sleep(100); } return null; };
  const holding = async () => (await (await fetch(GOAL_PATH)).json()).workItems.filter((i) => (i.links ?? []).includes(PULL));
"""


def scenario(steps: str) -> str:
    consts = f"const READY = '.gwork'; const GOAL_PATH = {json.dumps(f'/api/goals/{GOAL}')}; const PULL = {json.dumps(PULL)};"
    return f"(async () => {{ {consts} {SETUP} {steps} }})()"


# Open the add row on a goal with no repository in github_repos.
NO_REPOSITORY = scenario("""
  await click(button("+ Add work item"));
  return { add: Boolean(button("Add")), attach: Boolean(button("Attach pull request")) };
""")

# Attach pull request, type #onboarding, and pick the pull request. The search answers an issue too; the menu keeps only the pull request.
PICK = scenario("""
  await click(button("+ Add work item"));
  const attach = button("Attach pull request");
  if (!attach) return { attach: false };
  await click(attach);
  const field = document.querySelector("section[aria-label='Attach pull request'] input");
  if (!field) return { attach: true, field: false };
  await click(field);
  await type("#onboarding");
  const menu = await wait(() => document.querySelector("section[aria-label='Attach pull request'] [role=menu]"));
  if (!menu) return { attach: true, field: true, menu: false };
  const offered = [...menu.querySelectorAll("[role=menuitem]")].map((b) => b.textContent);
  await click(menu.querySelector("[role=menuitem]"));
  await wait(() => !document.querySelector("section[aria-label='Attach pull request']"));
  const row = await wait(() => [...document.querySelectorAll(".wrow2")].find((r) => r.querySelector(`a.wissue[href="${PULL}"]`)?.textContent.includes(" open")));
  const name = row?.querySelector(".wname");
  const link = row?.querySelector(`a.wissue[href="${PULL}"]`);
  const shown = row ? { cut: name.scrollWidth > name.clientWidth, link: link.textContent, label: link.getAttribute("aria-label") } : null;
  return { attach: true, field: true, menu: true, offered, filed: await holding(), shown };
""")

# The same pull request again, pasted this time, is offered with its title. Picking it files nothing and names the work item that holds it.
PICK_AGAIN = scenario("""
  await click(button("+ Add work item"));
  if (!button("Attach pull request")) return { attach: false };
  await click(button("Attach pull request"));
  await click(document.querySelector("section[aria-label='Attach pull request'] input"));
  await type(PULL + "/");
  const menu = await wait(() => document.querySelector("section[aria-label='Attach pull request'] [role=menu]"));
  if (!menu) return { menu: false };
  const offered = [...menu.querySelectorAll("[role=menuitem]")].map((b) => b.textContent);
  await click(menu.querySelector("[role=menuitem]"));
  const said = await wait(() => document.querySelector("section[aria-label='Attach pull request'] [role=status]"));
  await sleep(300);
  return { menu: true, offered, said: said?.textContent ?? null, filed: await holding() };
""")

# A pasted issue URL is refused under the field, and nothing is offered.
PASTE_ISSUE = scenario("""
  await click(button("+ Add work item"));
  if (!button("Attach pull request")) return { attach: false };
  await click(button("Attach pull request"));
  await click(document.querySelector("section[aria-label='Attach pull request'] input"));
  await type("https://github.com/example/onboarding/issues/3");
  await sleep(400);
  const box = document.querySelector("section[aria-label='Attach pull request']");
  return { reason: box.querySelector(".ferror")?.textContent ?? null, menu: Boolean(box.querySelector("[role=menu]")) };
""")


class AttachPullRequestTests(unittest.TestCase):
    github: GitHub
    no_repository: Any
    pick: Any
    again: Any
    pasted: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.github = GitHub()
        cls.github.RequestHandlerClass = OnboardingHandler
        cls.github.search = [
            {"html_url": f"https://github.com/{REPO}/issues/3", "title": "Onboarding takes too long"},
            {"html_url": PULL, "title": TITLE, "pull_request": {"url": PULL}},
        ]
        threading.Thread(target=cls.github.serve_forever, daemon=True).start()
        host, port = cls.github.server_address

        def prepare(store: Store) -> None:
            set_scope(store, [REPO], [{"repo": f"github.com/{REPO}"}])
            key = store._scratch.name + "/github.pem"  # noqa: SLF001
            with open(key, "w", encoding="utf-8") as handle:
                handle.write(private_key())
            env["GOALIE_GITHUB_PRIVATE_KEY_FILE"] = key

        env = {"GOALIE_GITHUB_APP_ID": "123456", "GOALIE_GITHUB_INSTALLATION_ID": "77", "GOALIE_GITHUB_API": f"http://{host}:{port}", "GOALIE_PUBLIC_URL": "http://goalie.test"}
        try:
            with signed_app("seed/build-team.json", env=env, prepare=prepare) as (open_page, _api):
                cls.no_repository = open_page(1280, NO_REPOSITORY, f"/goals/{OTHER_GOAL}")
                cls.pick = open_page(1280, PICK, f"/goals/{GOAL}")
                cls.again = open_page(1280, PICK_AGAIN, f"/goals/{GOAL}")
                cls.pasted = open_page(1280, PASTE_ISSUE, f"/goals/{GOAL}")
        finally:
            cls.github.shutdown()

    def test_the_button_is_hidden_when_the_goal_has_no_repository(self) -> None:
        self.assertEqual(self.no_repository, {"add": True, "attach": False})

    def test_the_search_offers_only_pull_requests(self) -> None:
        self.assertTrue(self.pick["menu"], self.pick)
        self.assertEqual(self.pick["offered"], [f"Pull request{TITLE}"])

    def test_a_pick_files_one_work_item_with_the_title_the_owner_and_the_link(self) -> None:
        filed = self.pick["filed"]
        self.assertEqual(len(filed), 1, filed)
        self.assertEqual((filed[0]["title"], filed[0]["owner"], filed[0]["links"]), (TITLE, "chelsea", [PULL]))

    def test_a_pasted_pull_request_url_is_offered_with_its_title(self) -> None:
        self.assertTrue(self.again["menu"], self.again)
        self.assertEqual(self.again["offered"], [f"Pull request{TITLE}"])

    def test_the_new_row_says_the_title_once_and_does_not_cut_it(self) -> None:
        """The link repeats no title that is the work item's own: it reads onboarding#12 open, and its accessible name keeps the title."""
        self.assertEqual(self.pick["shown"], {"cut": False, "link": "onboarding#12 open", "label": f"onboarding#12 {TITLE} open"})

    def test_a_second_pick_of_the_same_pull_request_files_nothing(self) -> None:
        self.assertTrue(self.again["menu"], self.again)
        self.assertEqual(len(self.again["filed"]), 1, self.again["filed"])
        self.assertEqual(self.again["said"], f"Already on {self.pick['filed'][0]['id']}.")

    def test_a_pasted_issue_url_is_refused_under_the_field(self) -> None:
        self.assertEqual(self.pasted, {"reason": "That is an issue. Paste a pull request.", "menu": False})


if __name__ == "__main__":
    unittest.main()
