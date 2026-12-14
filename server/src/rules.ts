/**
 * The SPEC.md §8.1 validation rules the MLP uses. Each rule checks the committed result.
 * A rule returns violations. The write path rolls back when there is one.
 */

import { isDate, longDate } from "./dates.ts";
import { closesAs, COMPLETED_STATES, currentDate, DATE_TYPES, mayChangeGoal, PROMOTION_MILESTONE_TYPE, resolvedGoal, STATE_MOVES, WORK_ITEM_STATUSES, type State } from "./goal.ts";

export type Row = Record<string, unknown>;

/** A broken invariant. `rule` is a stable name a caller can match. `field` is the field it points to, when there is one. */
export type Violation = { rule: string; message: string; field?: string };

/** Read access the rules need. The write path supplies it inside its transaction. */
export interface Lookup {
  get(kind: string, id: string): Row | undefined;
  where(kind: string, field: string, value: unknown): Row[];
}


/** Kinds whose every change needs a reason (SPEC.md §13 item 24: every change is an Event with a reason). */
export const REASONED_KINDS: readonly string[] = ["goal", "work_item", "priority"];

/** Fields only the write path sets. A command must not name them. */
export const SYSTEM_FIELDS: Record<string, readonly string[]> = {
  goal: ["original_committed_date", "committed_plan_version"],
};

function isHuman(store: Lookup, id: unknown): boolean {
  return typeof id === "string" && store.get("actor", id)?.kind === "human";
}

function checkGoal(store: Lookup, own: Row): Violation[] {
  const found: Violation[] = [];
  const add = (rule: string, message: string, field: string) => found.push({ rule, message, field });
  // A sub-goal with no date of its own is checked on its parent's date, Date Type, Promotion Milestone, and plan (D2, DD3).
  const goal = resolvedGoal(own, (id) => store.get("goal", id));
  if (!isHuman(store, goal.owner)) {
    add("one-human-owner", `${goal.id}: the owner must be exactly one human actor.`, "owner");
  }
  if (goal.due_date == null || !(DATE_TYPES as readonly unknown[]).includes(goal.date_type)) {
    add("date-and-date-type", `${goal.id}: every goal has a date and a Date Type, its own or its parent's.`, goal.due_date == null ? "due_date" : "date_type");
  } else if (!isDate(goal.due_date)) {
    add("real-date", `${goal.id}: due_date ${String(goal.due_date)} is not a calendar date.`, "due_date");
  }
  if (goal.date_type === "Committed") {
    if (goal.promotion_milestone != null) {
      add("promotion-milestone", `${goal.id}: a Committed goal has no Promotion Milestone.`, "promotion_milestone");
    }
    // D1: a Promotion Milestone is committed on the plan of the goal it promotes.
    if (goal.type !== PROMOTION_MILESTONE_TYPE && (goal.plan_maturity !== "Pencil" || !goal.plan)) {
      add("committed-needs-pencil", `${goal.id}: a Committed date needs a Plan at Pencil.`, "plan_maturity");
    }
  } else if (goal.date_type != null) {
    const milestone = typeof goal.promotion_milestone === "string" ? store.get("goal", goal.promotion_milestone) : undefined;
    if (milestone === undefined) {
      add("promotion-milestone", `${goal.id}: an ${goal.date_type} date needs a Promotion Milestone.`, "promotion_milestone");
    } else {
      // QA item 5: each broken part says what it is and what to do, in plain words.
      const m = milestone.id as string;
      const parts: string[] = [];
      if (milestone.type !== PROMOTION_MILESTONE_TYPE) parts.push(`${m}, the Promotion Milestone of ${goal.id}, is not a Milestone (Commit). Pick a Milestone (Commit) goal as the Promotion Milestone.`);
      const kind = String(milestone.date_type);
      if (milestone.date_type !== "Committed") parts.push(`${m}, the Promotion Milestone of ${goal.id}, has ${/^[AEIOU]/.test(kind) ? "an" : "a"} ${kind} date. A Promotion Milestone has a Committed date. Promote the date of ${m} first.`);
      if (!isHuman(store, milestone.owner)) parts.push(`${m}, the Promotion Milestone of ${goal.id}, has no human owner. Give ${m} a human owner first.`);
      // With no current date there is nothing to compare; the Date Type sentence above says what to do.
      const date = currentDate(milestone);
      if (date !== undefined && !(date < (goal.due_date as string))) {
        const before = isDate(goal.due_date) ? longDate(goal.due_date) : String(goal.due_date);
        parts.push(`${m} is the Promotion Milestone of ${goal.id}, so its date must be before ${before}, the date of ${goal.id}. Pick a date before ${before}, or move the date of ${goal.id} first.`);
      }
      if (parts.length > 0) add("promotion-milestone", parts.join(" "), "promotion_milestone");
    }
  }
  if (own.changed_due_date != null && own.date_type !== "Committed") {
    add("changed-date-only-when-committed", `${goal.id}: only a Committed goal has a changed_due_date. It records a slip.`, "changed_due_date");
  } else if (own.changed_due_date != null && !isDate(own.changed_due_date)) {
    add("real-date", `${goal.id}: changed_due_date ${String(own.changed_due_date)} is not a calendar date.`, "changed_due_date");
  }
  if ((COMPLETED_STATES as readonly unknown[]).includes(goal.state) && goal.date_type !== "Committed") {
    add("completed-needs-committed", `${goal.id}: a ${goal.state} goal has a Committed date.`, "date_type");
  }
  if (isOwnAncestor(store, goal)) {
    add("parent-not-cycle", `${goal.id}: a goal cannot be its own ancestor.`, "parent");
  }
  if (goal.state === "In Progress" && goal.health == null) {
    add("health-while-in-progress", "An In Progress goal needs a health: GREEN, YELLOW, or RED.", "health");
  }
  if ((goal.health === "YELLOW" || goal.health === "RED") && !isPathToGreen(store, goal.path_to_green)) {
    add(
      "ptg-when-yellow-or-red",
      `${goal.id}: a ${goal.health} goal has a Path to Green: at least one step, each with text, a human owner, and a date, and criteria for GREEN.`,
      "path_to_green",
    );
  }
  return found;
}

/** The Path to Green shape (SPEC.md §6.1, D6). A missing trigger on YELLOW is a lint, not a rule. */
function isPathToGreen(store: Lookup, value: unknown): boolean {
  const ptg = value as { steps?: unknown; criteria?: unknown } | null;
  if (typeof ptg !== "object" || ptg === null || !Array.isArray(ptg.steps) || ptg.steps.length === 0) return false;
  const stepOk = (step: { text?: unknown; owner?: unknown; date?: unknown }) =>
    typeof step?.text === "string" && step.text.trim() !== "" && isHuman(store, step.owner) && isDate(step.date);
  return (ptg.steps as { text?: unknown; owner?: unknown; date?: unknown }[]).every(stepOk) && typeof ptg.criteria === "string" && ptg.criteria.trim() !== "";
}

/** The work-item extension (SPEC.md §6.7): on only by the owner setting work_items (D7). */
function checkWorkItem(store: Lookup, item: Row): Violation[] {
  const settings = store.get("owner_settings", "owner")?.settings as Row | undefined;
  if (settings?.work_items !== true) {
    return [{ rule: "work-items-off", message: "work items are off for this deployment. The GOALIE owner turns them on (owner setting work_items)." }];
  }
  const found: Violation[] = [];
  if (!(WORK_ITEM_STATUSES as readonly unknown[]).includes(item.status)) {
    found.push({ rule: "work-item-status", message: `${item.id}: status is one of ${WORK_ITEM_STATUSES.join(", ")}.`, field: "status" });
  }
  if (item.due_date != null && !isDate(item.due_date)) {
    found.push({ rule: "real-date", message: `${item.id}: due_date ${String(item.due_date)} is not a calendar date.`, field: "due_date" });
  }
  if (item.start_date != null && !isDate(item.start_date)) {
    found.push({ rule: "real-date", message: `${item.id}: start_date ${String(item.start_date)} is not a calendar date.`, field: "start_date" });
  } else if (item.start_date != null && isDate(item.due_date) && (item.start_date as string) > (item.due_date as string)) {
    found.push({ rule: "start-on-or-before-due", message: `${item.id}: the start date ${String(item.start_date)} is after the due date ${String(item.due_date)}.`, field: "start_date" });
  }
  return found;
}

function isOwnAncestor(store: Lookup, goal: Row): boolean {
  const seen = new Set<unknown>();
  for (let at = goal.parent; typeof at === "string" && !seen.has(at); at = store.get("goal", at)?.parent) {
    if (at === goal.id) return true;
    seen.add(at);
  }
  return false;
}


function checkOrgUnit(store: Lookup, unit: Row): Violation[] {
  return isHuman(store, unit.owner)
    ? []
    : [{ rule: "one-human-owner", message: `${unit.id}: the owner must be exactly one human actor.`, field: "owner" }];
}

function checkActor(store: Lookup, actor: Row): Violation[] {
  const ok = actor.kind === "agent" ? isHuman(store, actor.operator) : actor.operator == null;
  const found: Violation[] = ok
    ? []
    : [{ rule: "agent-operator", message: `${actor.id}: an agent names a human operator, and a human has none.`, field: "operator" }];
  // ADR 0005: one sign-in maps to one actor. A human signs in by subject, an agent by app id (Codebase QA P6).
  for (const field of ["subject", "app_id"] as const) {
    if (actor[field] == null) continue;
    const taken = store.where("actor", field, actor[field]).find((other) => other.id !== actor.id);
    if (taken) found.push({ rule: "one-actor-per-sign-in", message: `${actor.id}: ${field === "subject" ? "subject" : "app id"} ${String(actor[field])} already maps to ${String(taken.id)}. One sign-in maps to one actor.`, field });
  }
  return found;
}

/** SPEC.md §6.3: the org unit's owner, or the GOALIE owner, changes its Priorities. The one home: checkAuthor and the Priorities view's mayRank. */
export function mayRankPriorities(actor: string, goalieOwner: string | undefined, unit: Row | undefined): boolean {
  return actor === goalieOwner || (unit !== undefined && actor === unit.owner);
}

/** After a re-rank: an org unit's Current Priorities for one period rank 1 to n, with no tie and no gap. */
export function checkRanks(store: Lookup, orgUnit: string, period: string): Violation[] {
  const current = store.where("priority", "org_unit", orgUnit).filter((p) => p.status === "Current" && p.period === period);
  const ties = current.flatMap((p) => checkPriority(store, p));
  if (ties.length > 0) return [ties[0]];
  const ranks = current.map((p) => p.rank as number).sort((a, b) => a - b);
  return ranks.every((r, i) => r === i + 1)
    ? []
    : [{ rule: "ranks-one-to-n", message: `${orgUnit}: its ${current.length} Priorities for ${period} rank 1 to ${current.length}, with no gap. They rank ${ranks.join(", ")}.`, field: "rank" }];
}

function checkPriority(store: Lookup, priority: Row): Violation[] {
  if (priority.status !== "Current") return [];
  const tied = store
    .where("priority", "org_unit", priority.org_unit)
    .filter((p) => p.id !== priority.id && p.status === "Current" && p.period === priority.period && p.rank === priority.rank);
  return tied.length === 0
    ? []
    : [{ rule: "no-rank-ties", message: `${priority.id}: rank ${priority.rank} is already held by ${tied[0].id}.`, field: "rank" }];
}

/** The most Workspaces one list holds, and the longest name (SPEC.md §8.2, §12). */
export const MAX_WORKSPACES = 12;
export const MAX_WORKSPACE_NAME = 40;

/** A Workspace address is https, or http on this machine (SPEC.md §8.2). A link to anything else is refused, so a list cannot hold a script or a plain-text address. */
function isWorkspaceAddress(value: unknown): boolean {
  if (typeof value !== "string") return false;
  try {
    const url = new URL(value);
    if (url.username !== "" || url.password !== "") return false;
    return url.protocol === "https:" || (url.protocol === "http:" && (url.hostname === "localhost" || url.hostname === "127.0.0.1"));
  } catch {
    return false;
  }
}

/** A short name: text, not blank, at most MAX_WORKSPACE_NAME characters. */
const isWorkspaceName = (value: unknown) => typeof value === "string" && value.trim() !== "" && [...value].length <= MAX_WORKSPACE_NAME;

/** The user setting workspaces: at most 12 entries, each only a name and an address, and no address twice (SPEC.md §8.2, §12). */
function checkWorkspaces(list: unknown): Violation[] {
  const refuse = (message: string) => [{ rule: "workspaces", message, field: "workspaces" }];
  if (!Array.isArray(list)) return refuse("Workspaces is a list of names and addresses.");
  if (list.length > MAX_WORKSPACES) return refuse(`A list holds at most ${MAX_WORKSPACES} Workspaces.`);
  const seen = new Set<string>();
  for (const entry of list as unknown[]) {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry) || Object.keys(entry).some((k) => k !== "name" && k !== "url")) return refuse("A Workspace is a name and an address.");
    const { name, url } = entry as Row;
    if (!isWorkspaceName(name)) return refuse(`A Workspace needs a name of 1 to ${MAX_WORKSPACE_NAME} characters.`);
    if (!isWorkspaceAddress(url)) return refuse("An address must start with https://, or be an http:// address on localhost or 127.0.0.1.");
    const key = new URL(url as string).href;
    if (seen.has(key)) return refuse(`${String(url)} is in the list already.`);
    seen.add(key);
  }
  return [];
}

/** The owner setting workspace_name, when set, is a short name (SPEC.md §12). */
function checkWorkspaceName(settings: unknown): Violation[] {
  if (typeof settings !== "object" || settings === null || !Object.hasOwn(settings, "workspace_name")) return [];
  if (isWorkspaceName((settings as Row).workspace_name)) return [];
  return [{ rule: "workspace-name", message: `The Workspace name is 1 to ${MAX_WORKSPACE_NAME} characters.`, field: "settings" }];
}

/** Check one written entity, and every goal whose rules read it. */
export function checkWrite(store: Lookup, kind: string, row: Row): Violation[] {
  switch (kind) {
    case "goal":
      return [
        ...checkGoal(store, row),
        ...store.where("goal", "promotion_milestone", row.id).flatMap((g) => checkGoal(store, g)),
      ];
    case "org_unit":
      return checkOrgUnit(store, row);
    case "actor":
      // A change of kind can break the rules of what the actor owns or operates.
      return [
        ...checkActor(store, row),
        ...store.where("goal", "owner", row.id).flatMap((g) => checkWrite(store, "goal", g)),
        ...store.where("org_unit", "owner", row.id).flatMap((u) => checkOrgUnit(store, u)),
        ...store.where("actor", "operator", row.id).flatMap((a) => checkActor(store, a)),
      ];
    case "priority":
      return checkPriority(store, row);
    case "work_item":
      return checkWorkItem(store, row);
    case "user_settings":
      return checkWorkspaces(row.workspaces);
    case "owner_settings":
      return checkWorkspaceName(row.settings);
    default:
      return [];
  }
}

/** Transition rules: they compare the row before and after a write (SPEC.md §5, §7). `today` is the org's day, so the rule stays pure. */
export function checkTransition(kind: string, before: Row | undefined, after: Row, today: string, getGoal: (id: string) => Row | undefined): Violation[] {
  if (kind !== "goal" || before === undefined) return [];
  const found: Violation[] = [];
  const from = DATE_TYPES.indexOf(before.date_type as never);
  const to = DATE_TYPES.indexOf(after.date_type as never);
  if (before.date_type === "Committed" && after.date_type !== "Committed") {
    found.push({ rule: "committed-not-demotable", message: `${after.id}: a Committed date can't be demoted. A missed date is a slip.`, field: "date_type" });
  } else if (before.date_type === "Committed" && before.due_date !== after.due_date) {
    // SPEC.md §6.1: no silent re-baselines. Rewriting due_date would erase the slip.
    found.push({ rule: "no-silent-re-baseline", message: `${after.id}: a Committed date moves only as a slip: set changed_due_date, with a reason.`, field: "due_date" });
  } else if (from !== -1 && to - from > 1) {
    found.push({ rule: "date-lifecycle", message: `${after.id}: a ${before.date_type} date is promoted one step, to ${DATE_TYPES[from + 1]}.`, field: "date_type" });
  } else if (before.date_type === "Fantasy" && after.date_type === "Ambition" && after.promotion_milestone === before.promotion_milestone) {
    // SPEC.md §5: the milestone that promoted Fantasy to Ambition is met; Ambition needs the next one.
    found.push({ rule: "promotion-new-milestone", message: `${after.id}: a promotion to Ambition names a new Promotion Milestone.`, field: "promotion_milestone" });
  }
  const expected = closesAs(resolvedGoal(after, getGoal), today);
  if (before.state !== after.state && (COMPLETED_STATES as readonly unknown[]).includes(after.state) && expected !== null && after.state !== expected) {
    // SPEC.md §7.2: Completed is met on or before the Original Committed Date, Completed Late after it.
    found.push({ rule: "completed-on-time", message: `${after.id}: met ${expected === "Completed" ? "on time" : "late"}, so it is ${expected}.`, field: "state" });
  }
  // A slip moves the date later, a pull-in earlier but not before today (SPEC.md §4, §7.1). Neither is a re-baseline.
  // Codebase QA Q12: a changed date is kept, so no one clears it to step around it.
  if (before.changed_due_date != null && after.changed_due_date == null && after.date_type === "Committed") {
    found.push({ rule: "changed-date-kept", message: `${after.id}: a changed date is kept. Record a slip or a pull-in from ${String(before.changed_due_date)}.`, field: "changed_due_date" });
  }
  if (after.changed_due_date != null && after.changed_due_date !== before.changed_due_date) {
    const current = (before.changed_due_date ?? before.due_date) as string;
    const date = after.changed_due_date as string;
    if (typeof current === "string" && date === current) {
      found.push({ rule: "date-moves", message: `${after.id}: the date is already ${current}. A slip moves it later, a pull-in earlier.`, field: "changed_due_date" });
    } else if (typeof current === "string" && date < current && date < today) {
      found.push({ rule: "pull-in-not-before-today", message: `${after.id}: a pull-in moves the date no earlier than today, ${today}.`, field: "changed_due_date" });
    }
  }
  const moves = STATE_MOVES[before.state as State];
  if (before.state !== after.state && moves !== undefined && !(moves as readonly unknown[]).includes(after.state)) {
    found.push({ rule: "state-lifecycle", message: `${after.id}: a ${before.state} goal cannot move to ${after.state}.`, field: "state" });
  }
  return found;
}

const sameValue = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/**
 * SPEC.md §6.7: the agent a deployment names for a GitHub notice, when its operator is the GOALIE owner.
 * `named` is that actor id. The caller reads it from process configuration. This rule does not.
 */
export function isGitHubAgent(actor: Row, owner: string | undefined, named: string | undefined): boolean {
  const id = named?.trim();
  return id !== undefined && id !== "" && actor.id === id && actor.kind === "agent" && owner !== undefined && actor.operator === owner;
}

/**
 * That agent may set status on a work item it does not own.
 * Every other field stays as it was. A create is not this case.
 */
function githubStatusOnly(actor: Row, owner: string | undefined, before: Row | undefined, after: Row, named: string | undefined): boolean {
  if (before === undefined || !isGitHubAgent(actor, owner, named) || sameValue(before.status, after.status)) return false;
  const rest = (row: Row) => Object.fromEntries(Object.entries(row).filter(([key]) => key !== "id" && key !== "version" && key !== "status"));
  return sameValue(rest(before), rest(after));
}

/**
 * Who may write what (SPEC.md §6.9, §10, §12; ADR 0011). `actor` is the writer's row; `before` is the row the write replaces.
 * `owner` is the GOALIE owner, or undefined before the owner settings exist.
 */
export function checkAuthor(actor: Row, owner: string | undefined, kind: string, before: Row | undefined, after: Row, store: Pick<Lookup, "get">, githubActor: string | undefined): Violation[] {
  const getGoal = (id: string) => store.get("goal", id);
  if (actor.kind === "agent" && (kind === "goal" || kind === "priority")) {
    return [{ rule: "agent-writes-a-draft", message: `${actor.id} is an agent. An agent proposes a change to a ${kind} as a Draft.` }];
  }
  if (kind === "goal") {
    // SPEC.md §6.1 owners-change-goal: a change needs the right on the goal as it was; a goal placed under a parent needs the right on that parent.
    const id = actor.id as string;
    const newParent = typeof after.parent === "string" && after.parent !== before?.parent ? getGoal(after.parent) : undefined;
    const allowed = (before === undefined || mayChangeGoal(id, owner, before, getGoal)) && (newParent === undefined || mayChangeGoal(id, owner, newParent, getGoal));
    if (!allowed) {
      return [{ rule: "owners-change-goal", message: `${id}: only the goal's owner, an owner of a goal above it, or the GOALIE owner changes it. Anyone may comment.` }];
    }
  }
  // SPEC.md §6.3: the list's owner is the org unit's owner. A Priority moved to another unit needs the right on both.
  if (kind === "priority") {
    const units = new Set([before?.org_unit, after.org_unit].filter((u) => typeof u === "string"));
    if (![...units].every((u) => mayRankPriorities(actor.id as string, owner, store.get("org_unit", u as string)))) {
      return [{ rule: "owner-ranks-priorities", message: `${actor.id}: only the org unit's owner or the GOALIE owner changes its Priorities.` }];
    }
  }
  // An actor row maps a token to an actor, and an org unit holds the goals. A write there could take over another actor.
  if ((kind === "actor" || kind === "org_unit") && (actor.kind !== "human" || (owner !== undefined && actor.id !== owner))) {
    return [{ rule: "owner-writes-actors", message: `${actor.id}: only the GOALIE owner writes actors and org units.` }];
  }
  // A Draft is its agent's proposal (SPEC.md §6.9). Only that agent writes it, and its actor never changes.
  // SPEC.md §6.7, story 29: an agent works its own work items. It may file one for itself.
  // The GitHub agent is the one exception, and only for status (SPEC.md §6.7).
  if (kind === "work_item" && actor.kind === "agent" && !githubStatusOnly(actor, owner, before, after, githubActor) && (after.owner !== actor.id || (before !== undefined && before.owner !== actor.id))) {
    return [{ rule: "agent-own-work-items", message: `${actor.id}: an agent writes only the work items it owns.`, field: "owner" }];
  }
  if (kind === "draft" && (actor.kind !== "agent" || after.actor !== actor.id || (before !== undefined && before.actor !== actor.id))) {
    return [{ rule: "draft-by-its-agent", message: `${actor.id}: only the agent that proposed a Draft writes it.` }];
  }
  if (kind === "owner_settings" && actor.id !== (before ?? after).owner) {
    return [{ rule: "owner-settings", message: `${actor.id}: only the GOALIE owner changes owner settings.` }];
  }
  if (kind === "user_settings" && (actor.kind !== "human" || actor.id !== after.id)) {
    return [{ rule: "user-settings", message: `${actor.id}: a human changes only their own user settings.` }];
  }
  return [];
}


/** The §6.1 description parts, each with words that show it is there. A heuristic: it flags, it does not block. */
const DESCRIPTION_PARTS: { words: RegExp; hint: string }[] = [
  { words: /key result/i, hint: "Add the key results" },
  { words: /metric|measure/i, hint: "Add the metrics and how often they are reviewed" },
  { words: /why|matters|contributes/i, hint: "Add why it matters" },
  { words: /responsib|shares|joint owner/i, hint: "Add who shares responsibility" },
];

/** Lints from SPEC.md §6.1, as hints at the field they point to. They flag; they never block (§8.1). */
export function goalLints(goal: Row): { field: string; text: string }[] {
  const hints: { field: string; text: string }[] = [];
  const words = String(goal.summary ?? "").trim().split(/\s+/).filter(Boolean).length;
  if (words < 5) hints.push({ field: "summary", text: "A good summary has a verb and 5 words or more." });
  const description = String(goal.description ?? "");
  for (const part of DESCRIPTION_PARTS) if (!part.words.test(description)) hints.push({ field: "description", text: part.hint });
  const ptg = goal.path_to_green as { trigger?: unknown } | null;
  if (goal.health === "YELLOW" && (typeof ptg?.trigger !== "string" || ptg.trigger.trim() === "")) {
    hints.push({ field: "path_to_green", text: "Name the trigger that turns this RED." });
  }
  const product = goal.work_product;
  if (goal.type === "Milestone (Launch)" && goal.state === "In Progress" && (!Array.isArray(product) || product.length === 0)) {
    hints.push({ field: "work_product", text: "Link the work product." });
  }
  return hints;
}
