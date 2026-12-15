"""The owner setting skin (SPEC.md §12) reaches the page as data-skin on :root, which sets the skin's tokens. With skin unset, :root has no data-skin and keeps the default tokens. Measured in headless Chrome on the built app."""

from __future__ import annotations

import unittest

from web_browser import signed_app

# Null until the app has drawn the top bar.
ROOT = """(async () => {
  if (!document.querySelector("header.top, footer.bottombar")) return null;
  const root = getComputedStyle(document.documentElement);
  return {
    skin: document.documentElement.dataset.skin ?? null,
    card: root.getPropertyValue("--card").trim(),
    radius: root.getPropertyValue("--radius").trim(),
    page: getComputedStyle(document.body).backgroundImage,
  };
})()"""


class SkinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with signed_app() as (open_page, _):
            cls.unset = open_page(1440, ROOT)
        with signed_app(settings={"skin": "glass"}) as (open_page, _):
            cls.glass = open_page(1440, ROOT)

    def test_with_skin_unset_root_keeps_the_default_tokens(self) -> None:
        self.assertIsNone(self.unset["skin"], self.unset)
        # The build writes #ffffff as #fff.
        self.assertEqual(self.unset["card"], "#fff")
        self.assertEqual(self.unset["radius"], "16px")
        self.assertEqual(self.unset["page"], "none")

    def test_glass_sets_data_skin_and_changes_the_tokens_on_root(self) -> None:
        self.assertEqual(self.glass["skin"], "glass", self.glass)
        self.assertNotEqual(self.glass["card"], self.unset["card"])
        self.assertNotEqual(self.glass["radius"], self.unset["radius"])
        self.assertIn("radial-gradient", self.glass["page"])


if __name__ == "__main__":
    unittest.main()
