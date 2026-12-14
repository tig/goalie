import type { DatabaseSync } from "node:sqlite";
import type { ApiPull, PullCounts } from "./api.ts";
import { canonicalPullUrl, githubRepos, goalRepos, repoInScope } from "./github.ts";
import { REF_FRESH_MS, storedPulls } from "./github_ref.ts";
import { decode, workItemsOn } from "./read.ts";
import type { Row } from "./rules.ts";

/**
 * A goal's pull requests (SPEC.md §6.7): the pull requests named in the links of its work items and of its sub-goals' work items,
 * in a repository that is in github_repos and on the goal that holds the work item. The state is what github_ref holds, at any age. Nothing here calls GitHub.
 */

const PULL = /^https:\/\/github\.com\/([^/]+)\/([^/]+)\/pull\/(\d+)$/;

/**
 * One read each of goals, work items that name a pull request, github_repos, and github_ref, then every goal's pull requests from memory.
 * Home reads every goal, so it reads once (measured: one stored-state query per pull request doubled the Home read at 400 pull requests).
 * Each goal's own work items come first, in key order, then each sub-goal's, depth first. One entry per URL: the first work item wins.
 * Empty for every goal when the owner setting work_items is off.
 */
export function pullsReader(db: DatabaseSync, now = Date.now()): (goalId: string) => ApiPull[] {
  if (!workItemsOn(db)) return () => [];
  const scopes = githubRepos(db);
  const stored = storedPulls(db);
  const goals = new Map<string, Row>();
  const children = new Map<string, string[]>();
  for (const raw of db.prepare("SELECT id, parent, work_product FROM goal ORDER BY id").all() as Row[]) {
    const goal = decode("goal", raw) as Row;
    goals.set(goal.id as string, goal);
    if (typeof goal.parent === "string") children.set(goal.parent, [...(children.get(goal.parent) ?? []), goal.id as string]);
  }
  const items = new Map<string, Row[]>();
  // Only a work item whose links name a pull request can add one.
  for (const raw of db.prepare("SELECT id, goal, links FROM work_item WHERE status != 'Deleted' AND links LIKE '%/pull/%' ORDER BY id").all() as Row[]) {
    const item = decode("work_item", raw) as Row;
    if (typeof item.goal === "string") items.set(item.goal, [...(items.get(item.goal) ?? []), item]);
  }
  /** The pull requests of one goal's own work items, with no sub-goal. */
  const own = new Map<string, ApiPull[]>();
  const ownPulls = (goalId: string): ApiPull[] => {
    const known = own.get(goalId);
    if (known !== undefined) return known;
    const onGoal = goalRepos(goals.get(goalId)?.work_product);
    const found: ApiPull[] = [];
    for (const item of items.get(goalId) ?? []) {
      for (const link of Array.isArray(item.links) ? item.links : []) {
        const url = typeof link === "string" ? canonicalPullUrl(link) : undefined;
        const match = url === undefined ? null : PULL.exec(url);
        if (url === undefined || match === null) continue;
        const repo = `${match[1]}/${match[2]}`;
        if (!repoInScope(repo, scopes) || !onGoal.has(repo.toLowerCase())) continue;
        const number = Number(match[3]);
        const read = stored(repo, number);
        found.push({ url, repo, number, workItem: item.id as string, goal: goalId, ref: read?.ref ?? null, fresh: read !== undefined && now - read.fetchedAt < REF_FRESH_MS });
      }
    }
    own.set(goalId, found);
    return found;
  };
  return (goalId) => {
    const seenGoals = new Set<string>();
    const seenUrls = new Set<string>();
    const out: ApiPull[] = [];
    const walk = (id: string) => {
      if (seenGoals.has(id)) return;
      seenGoals.add(id);
      for (const pull of ownPulls(id)) {
        if (seenUrls.has(pull.url)) continue;
        seenUrls.add(pull.url);
        out.push(pull);
      }
      for (const child of children.get(id) ?? []) walk(child);
    };
    walk(goalId);
    return out;
  };
}

/** One goal's pull requests. */
export function pullsOnGoal(db: DatabaseSync, goalId: string): ApiPull[] {
  return pullsReader(db)(goalId);
}

/** The count by GitHub's state words. A draft counts as draft, not open. A merged one counts as merged, not closed. One GOALIE has not read is in no count. */
export function pullCounts(pulls: ApiPull[]): PullCounts {
  const counts: PullCounts = { open: 0, draft: 0, merged: 0, closed: 0 };
  for (const { ref } of pulls) {
    if (ref === null) continue;
    if (ref.merged) counts.merged += 1;
    else if (ref.state === "closed") counts.closed += 1;
    else if (ref.draft) counts.draft += 1;
    else counts.open += 1;
  }
  return counts;
}
