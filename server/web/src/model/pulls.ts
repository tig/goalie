import type { ApiPull, PullCounts } from "../../../src/api.ts";
import { githubIssues, refStateWord, type RefFound } from "./markdown.ts";

/** A goal's pull requests on screen (SPEC.md §6.7). The words are GitHub's: open, draft, merged, closed. */

export type PullState = ReturnType<typeof refStateWord>;

/** The order the count line and the marks use. */
export const PULL_STATES: readonly PullState[] = ["open", "draft", "merged", "closed"];

/** One row as drawn: a read from GOALIE, when the app made one, wins over the stored state. No state when GOALIE has not read it. */
export type PullRow = { url: string; title: string; name: string; state: PullState | null; workItem: string };

export function pullRow(pull: ApiPull, read: RefFound | undefined, repos: string[]): PullRow {
  const ref = read ?? pull.ref;
  const name = githubIssues([pull.url], repos)[0]?.label ?? `${pull.repo}#${pull.number}`;
  return { url: pull.url, title: ref?.title || name, name, state: ref ? refStateWord(ref) : null, workItem: pull.workItem };
}

/** The count of rows by state. A row with no state is in no count. */
export function countRows(rows: Pick<PullRow, "state">[]): PullCounts {
  const counts: PullCounts = { open: 0, draft: 0, merged: 0, closed: 0 };
  for (const row of rows) if (row.state !== null) counts[row.state] += 1;
  return counts;
}

/** "2 open · 1 draft · 5 merged". A zero is left out. Empty when every count is zero. */
export function pullCountLine(counts: PullCounts | undefined): string {
  if (counts === undefined) return "";
  return PULL_STATES.filter((state) => counts[state] > 0)
    .map((state) => `${counts[state]} ${state}`)
    .join(" · ");
}
