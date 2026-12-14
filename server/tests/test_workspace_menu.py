"""The top bar names this Workspace. With other Workspaces in the person's list, the name opens a menu of them (SPEC.md §8.2).
Workspaces... on the avatar's menu opens the list, where the person adds and removes one. Measured in headless Chrome on the built app, with real input."""

from __future__ import annotations

import unittest

from web_browser import signed_app

SETUP = """
  if (!document.querySelector("header.top .org")) return null;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const input = (command) => new Promise((resolve, reject) => {
    window.__goalieInputDone ??= {};
    const id = Math.floor(Math.random() * 1e9);
    window.__goalieInputDone[id] = (error) => (error ? reject(new Error(error)) : resolve());
    window.goalieInput(JSON.stringify({ id, ...command }));
  });
  const at = (el) => { const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; };
  const click = async (el) => { await input({ mouse: "left", ...at(el) }); await sleep(150); };
  const type = async (text) => { await input({ text }); await sleep(60); };
  const key = async (name) => { await input({ key: name }); await sleep(150); };
  const until = async (read) => { for (let i = 0; i < 50; i++) { const value = read(); if (value) return value; await sleep(100); } return null; };
  const items = () => [...document.querySelectorAll("[role=menu] [role=menuitem]")].map((e) => ({ text: e.textContent.trim(), href: e.getAttribute("href"), current: e.getAttribute("aria-current") }));
"""


def scenario(steps: str) -> str:
    return f"(async () => {{ {SETUP} {steps} }})()"


ADD_AND_REMOVE = scenario("""
  const name = document.querySelector("header.top .org").textContent;
  const plain = !document.querySelector("header.top .wsbtn");
  await click(document.querySelector(".me button.av"));
  const avatar = items();
  await click([...document.querySelectorAll(".usermenu [role=menuitem]")].find((e) => e.textContent === "Workspaces..."));
  const page = location.pathname;
  await click(await until(() => document.querySelector("input[aria-label=Name]")));
  await type("Example");
  await click(document.querySelector("input[aria-label=Address]"));
  await type("http://example.com");
  const refused = await until(() => document.querySelector(".workspacespage .ferror")?.textContent);
  const offWhileRefused = document.querySelector(".workspacespage button.add").disabled;
  document.querySelector("input[aria-label=Address]").select();
  await type("https://goalie.example.com");
  await until(() => !document.querySelector(".workspacespage .ferror") && !document.querySelector(".workspacespage button.add").disabled);
  await click(document.querySelector(".workspacespage button.add"));
  const button = await until(() => document.querySelector("header.top .wsbtn"));
  await click(button);
  const menu = items();
  const focused = document.activeElement?.textContent?.trim();
  await key("Escape");
  const closed = !document.querySelector(".wsmenu");
  const back = document.activeElement === document.querySelector("header.top .wsbtn");
  await click(document.querySelector(".workspacespage .wsrow button"));
  const gone = await until(() => !document.querySelector("header.top .wsbtn"));
  return { name, plain, avatar, page, refused, offWhileRefused, menu, focused, closed, back, gone: Boolean(gone), after: document.querySelector("header.top .org").textContent };
""")

OWNER_MENU = scenario("""
  await click(document.querySelector(".me button.av"));
  return items();
""")


class WorkspaceMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with signed_app() as (open_page, _):
            cls.run_ = open_page(1280, ADD_AND_REMOVE)
        with signed_app(actor="tig") as (open_page, _):
            cls.owner = open_page(1280, OWNER_MENU)

    def test_with_no_other_workspace_the_name_is_plain_text(self) -> None:
        self.assertTrue(self.run_["plain"], self.run_)
        self.assertEqual(self.run_["name"], "/ Excaliwire")

    def test_every_human_has_workspaces_on_the_avatar_menu(self) -> None:
        self.assertEqual([i["text"] for i in self.run_["avatar"]], ["Workspaces..."])
        self.assertEqual(self.run_["page"], "/workspaces")

    def test_the_goalie_owner_keeps_github_under_workspaces(self) -> None:
        self.assertEqual([i["text"] for i in self.owner], ["Workspaces...", "Github..."])

    def test_the_server_check_refuses_an_address_before_add(self) -> None:
        self.assertIn("https://", self.run_["refused"] or "", self.run_)
        self.assertTrue(self.run_["offWhileRefused"])

    def test_an_added_workspace_is_a_link_in_the_menu_after_this_one(self) -> None:
        menu = self.run_["menu"]
        self.assertEqual(len(menu), 2, menu)
        self.assertEqual((menu[0]["text"], menu[0]["current"], menu[0]["href"]), ("Excaliwire", "true", None))
        self.assertEqual((menu[1]["text"], menu[1]["href"]), ("Example", "https://goalie.example.com"))
        self.assertEqual(self.run_["focused"], "Excaliwire")

    def test_escape_closes_the_menu_and_puts_focus_back(self) -> None:
        self.assertTrue(self.run_["closed"])
        self.assertTrue(self.run_["back"])

    def test_removing_the_last_one_leaves_plain_text(self) -> None:
        self.assertTrue(self.run_["gone"], self.run_)
        self.assertEqual(self.run_["after"], "/ Excaliwire")


if __name__ == "__main__":
    unittest.main()
