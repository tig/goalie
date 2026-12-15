import type { DatabaseSync } from "node:sqlite";
import type { ApiWorkItem, GoalRef, NeedsYouResponse, NeedsYouRow } from "./api.ts";
import { daysBetween } from "./dates.ts";
import { currentDate, isOpen, judgedDate, PROMOTION_MILESTONE_TYPE, resolvedGoal } from "./goal.ts";
import { actorsById, readAll, workItemsOn } from "./read.ts";
import type { Row } from "./rules.ts";
import { githubRepos } from "./github.ts";
import { workQueue } from "./work.ts";

/**
 * Needs you, the right column of the Tiles view (SPEC.md §8.2): what waits on the signed-in actor, and what the agents they operate are working on.
 * The goal page's needsYou line reads the same two rules, lateFor and missingPtg.
 */

/** A Promotion Milestone of theirs is due when its date is today or within this many days. */
export const PROMOTION_DUE_DAYS = 7;

/** A work item that waits on `me`: theirs, open, and past its due date. */
export const lateFor = (item: Pick<ApiWorkItem, "late" | "owner">, me: string) => item.late && item.owner === me;

/** A goal of `me`'s that is YELLOW or RED with no Path to Green. */
export const missingPtg = (goal: Row, me: string) => goal.owner === me && (goal.health === "YELLOW" || goal.health === "RED") && goal.path_to_green == null;

export function needsYou(db: DatabaseSync, me: string, today: string): NeedsYouResponse {
  const goals = new Map(readAll(db, "goal").map((g) => [g.id as string, g]));
  const getGoal = (id: string) => goals.get(id);
  const ref = (id: string): GoalRef => ({ id, summary: (goals.get(id)?.summary as string) ?? id });
  const rows: NeedsYouRow[] = [];
  for (const g of goals.values()) {
    if (g.owner !== me || !isOpen(g)) continue;
    const goal = ref(g.id as string);
    if (missingPtg(g, me)) rows.push({ kind: "ptg", goal, health: g.health as "RED" | "YELLOW" });
    // A sub-goal that takes its parent's date shares the parent's slip; only a goal with its own date shows one.
    const judged = g.due_date != null ? judgedDate(resolvedGoal(g, getGoal), getGoal, today) : undefined;
    if (judged?.slipDays !== undefined) rows.push({ kind: "slip", goal, date: judged.date, dateKind: judged.kind as "Committed" | "Promotion Milestone", days: judged.slipDays });
    const date = currentDate(g);
    if (g.type === PROMOTION_MILESTONE_TYPE && date !== undefined) {
      const days = daysBetween(today, date);
      if (days >= 0 && days <= PROMOTION_DUE_DAYS) rows.push({ kind: "promotion", goal, date, days });
    }
  }
  // With the owner setting work_items off, there are no work items to wait on (D7).
  const queue = workItemsOn(db) ? workQueue(db, me, today, me) : { items: [] };
  for (const item of queue.items) {
    if (lateFor(item, me) && item.due_date) rows.push({ kind: "late", goal: ref(item.goal), item: { id: item.id, title: item.title, due_date: item.due_date } });
  }
  const actors = actorsById(db);
  const agents = queue.items
    .filter((w) => w.status === "In Progress" && actors[w.owner]?.kind === "agent" && actors[w.owner]?.operator === me)
    .map((item) => ({ item, goal: ref(item.goal), agent: { id: item.owner, name: actors[item.owner].name } }));
  return { me: { id: me, name: actors[me]?.name ?? me }, today, rows, agents, githubScope: githubRepos(db) };
}
