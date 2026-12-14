"""server/src/pulls.ts counts a goal's pull requests by GitHub's state words (SPEC.md section 6.7)."""

from __future__ import annotations

import json
import subprocess
import unittest

from goalie_cli import SERVER

PROBE = """
import { pullCounts } from "./src/pulls.ts";
const pull = (ref) => ({ url: "https://github.com/example/onboarding/pull/1", repo: "example/onboarding", number: 1, workItem: "XW-0012", goal: "XW-0004", ref, fresh: true });
const ref = (state, merged, draft) => ({ title: "A change", state, kind: "pull", merged, draft });
process.stdout.write(JSON.stringify({
  each: [ref("open", false, false), ref("open", false, true), ref("closed", true, false), ref("closed", false, false)].map((r) => pullCounts([pull(r)])),
  // GitHub keeps draft on a pull request after it closes: a closed draft is closed, and a merged one is merged.
  closedDraft: pullCounts([pull(ref("closed", false, true)), pull(ref("closed", true, true))]),
  unread: pullCounts([pull(null)]),
  none: pullCounts([]),
}));
"""


class PullCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        proc = subprocess.run(["node", "--no-warnings", "--input-type=module", "-e", PROBE], cwd=SERVER, capture_output=True, timeout=30)
        if proc.returncode != 0:
            raise AssertionError(proc.stderr.decode())
        cls.out = json.loads(proc.stdout)

    def test_each_state_is_counted_once(self) -> None:
        self.assertEqual(
            self.out["each"],
            [
                {"open": 1, "draft": 0, "merged": 0, "closed": 0},
                {"open": 0, "draft": 1, "merged": 0, "closed": 0},
                {"open": 0, "draft": 0, "merged": 1, "closed": 0},
                {"open": 0, "draft": 0, "merged": 0, "closed": 1},
            ],
        )

    def test_draft_and_merged_are_counted_once(self) -> None:
        self.assertEqual(self.out["closedDraft"], {"open": 0, "draft": 0, "merged": 1, "closed": 1})

    def test_a_pull_request_not_read_yet_is_in_no_count(self) -> None:
        self.assertEqual(self.out["unread"], {"open": 0, "draft": 0, "merged": 0, "closed": 0})
        self.assertEqual(self.out["none"], {"open": 0, "draft": 0, "merged": 0, "closed": 0})


if __name__ == "__main__":
    unittest.main()
