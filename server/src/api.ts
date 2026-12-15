/**
 * The JSON contract between the server and the React app (ADR 0003, ADR 0010).
 * Every type here is exported on purpose, as part of the contract, even when only this file names it (Codebase QA Q16).
 * The server builds these values from the store. The app draws them and holds no rule.
 * Dates are ISO strings (YYYY-MM-DD). Labels are made in the app.
 */

import type { Changer, State, WORK_ITEM_STATUSES } from "./goal.ts";

export type Health = "GREEN" | "YELLOW" | "RED" | null;

/** How firm a date is (SPEC.md §5). A Promotion Milestone date is a Committed date that backs another goal's uncommitted date. */
type DateKind = "Committed" | "Promotion Milestone" | "Ambition" | "Fantasy";

/** One date of a goal. `slipDays` is set when a Committed date has passed while the goal is open. */
export type GoalDate = { date: string; kind: DateKind; slipDays?: number };

export type ActorRef = { id: string; name: string };

/** The first step of a Path to Green (SPEC.md §6.1). */
export type PtgStep = { text: string; owner?: ActorRef; date?: string };

export type ApiGoal = {
  id: string;
  /** The base_version a move on Home sends (rule 35b). */
  version: number;
  summary: string;
  owner: ActorRef;
  state: State;
  health: Health;
  /** The goal's own dates, then its Promotion Milestone's. Empty when they are the same as its parent's. */
  dates: GoalDate[];
  /** When the goal started: its first move to In Progress, else its first Event. */
  started: string;
  /** Set when health is YELLOW or RED. The first step of the goal's Path to Green. */
  ptg?: PtgStep;
  /** True when the Committed dates card counts this goal: at the top of its tree, In Progress, above the cut line (plan E-9). The app filters by it. */
  counted: boolean;
  children: ApiGoal[];
};

/** `version` is the base_version a re-rank sends. */
export type ApiPriority = { id: string; version: number; rank: number; title: string; period: string; cut_line: boolean; goals: ApiGoal[] };

export type ApiSummary = {
  counts: { RED: number; YELLOW: number; GREEN: number };
  /** One health per goal in progress above the cut line, in rank order. */
  healths: Health[];
  slips: { goal: string; summary: string; date: string; kind: "Committed" | "Promotion Milestone"; days: number }[];
  /** Drafts waiting on an owner. */
  drafts: number;
  nextPromotion?: { milestone: string; date: string; days: number; goal: string; summary: string };
};

/** The four Home views (SPEC.md §8.2), as the address writes them. The owner setting home_view names the one Home opens in (SPEC.md §12). */
export const HOME_VIEWS = ["timeline", "list", "calendar", "tiles"] as const;
export type HomeView = (typeof HOME_VIEWS)[number];

/** A goal on a tile. `number` is its place in the view's numbered list, where the goals of every org unit that serve the view's Priorities count. No number when it serves none. */
export type TileGoal = ApiGoal & { number?: number };

/**
 * One tile of the Tiles view (SPEC.md §8.2): an org unit directly under the view's org unit, with the open top goals of that unit and of every unit under it.
 * The view's own unit is a tile when no unit is under it, or when it holds goals. `owner` is null when the unit names no actor.
 */
export type ApiTile = { id: string; name: string; owner: ActorRef | null; goals: TileGoal[] };

/** GET /api/priorities. The saved Priorities view (SPEC.md §8.2) for the org unit, with every goal. The app filters it. */
export type PrioritiesResponse = {
  org: { id: string; name: string; level: string };
  me: ActorRef;
  today: string;
  view: { name: string; columns: readonly string[] };
  /** True when the signed-in actor may re-rank these Priorities: the org unit's owner or the GOALIE owner (SPEC.md §6.3). */
  mayRank: boolean;
  /** True only when the signed-in actor is the GOALIE owner. */
  goalieOwner: boolean;
  /** Priorities above the cut line, in rank order. */
  funded: ApiPriority[];
  /** Priorities below the cut line, in rank order. */
  backlog: ApiPriority[];
  /** Open top goals of this view with no Priority, each with its tree. Home shows them as No priority (rule 35b). */
  unprioritized: ApiGoal[];
  summary: ApiSummary;
  /** The Tiles view's tiles: the view's own unit first, when it is a tile, then each unit under it by name. The app orders and sizes them. */
  tiles: ApiTile[];
  /** The owner setting home_view: the view Home opens in when the address names none. */
  homeView: HomeView;
};

/** One row of the My goals view: a goal with no tree. `priority` is the title of the Priority it serves, its own or its nearest parent's; null when it serves none. */
export type MyGoal = Omit<ApiGoal, "children" | "counted" | "started" | "version"> & { priority: string | null };

/** GET /api/my-goals. The My goals view (SPEC.md §8.2): every open goal the signed-in actor owns, with or without a Priority, sorted RED, YELLOW, GREEN, then no health. */
export type MyGoalsResponse = {
  me: ActorRef;
  today: string;
  view: { name: string; columns: readonly string[] };
  goals: MyGoal[];
};

/** One goal search finds: any goal, in any state, org unit, or level. */
export type GoalHit = { id: string; summary: string; owner: ActorRef; state: State; health: Health; priority: string | null };

/** GET /api/goals?q=. Goal search over every goal: the text is in its key or its summary, any case (#71). */
export type GoalsResponse = { goals: GoalHit[] };

/** GET /api/github/search?goal=<id>&q=<text>. A signed-in actor. A missing goal is 404, the same words as the goal page. Empty q returns no items. */
export type GitHubSearchItem = { kind: "issue" | "pull"; title: string; url: string };

/** The issues and pull requests the search found, in repository order. */
export type GitHubSearchResponse = { items: GitHubSearchItem[] };

/** GET /api/github/ref?goal=<id>&url=<one url>. A signed-in actor. A missing goal is 404, the same words as the goal page. A URL that is not an issue or pull request in github_repos and on that goal is 404 and does not call GitHub. The one repository in github_repos is read when the goal does not name it. state is open or closed. */
/** One issue or pull request as GitHub last said. merged is true only for a merged pull request. draft is true only for a draft pull request. */
export type GitHubRef = { title: string; state: "open" | "closed"; kind: "issue" | "pull"; merged: boolean; draft: boolean };

export type GitHubRefResponse = GitHubRef | { error: string };

/** GET /api/github/status. The GOALIE owner sees the repositories in github_repos, whether GitHub is configured, the last update, and the last signed notice. POST stores the app id, the installation id, the private key, and the public URL, and adds or removes the repositories when the body names them. The private key stays out of this. */
export type GitHubStatusResponse = {
  configured: boolean;
  repositories: string[];
  outbound: { ok: boolean; detail: string } | null;
  inbound: { ok: boolean; detail: string } | null;
  /** The stored app id, or null when the process name applies. */
  appId: string | null;
  /** The stored installation id, or null when the process name applies. */
  installationId: string | null;
  /** The stored public URL, or null when the process name applies. */
  publicUrl: string | null;
  /** True when a private key is stored. The key itself is absent. */
  privateKeySet: boolean;
  /** The App Create GitHub App made, or null (issue #109). */
  appSlug: string | null;
  /** The App's install page on GitHub, while the App has no stored installation. Otherwise null. */
  installUrl: string | null;
  /** True when a webhook secret is stored. The secret itself is absent. */
  webhookSecretSet: boolean;
  /** Why the last Create GitHub App or Install on GitHub did not finish, or null. */
  setupError: string | null;
};

/** POST /api/github/setup. The browser posts manifest, as the form field `manifest`, to action. */
export type GitHubSetupResponse = { action: string; manifest: string };

/** Every refusal from the API: 401 with no verified actor, 4xx for a bad request. */
export type ApiError = { error: string; reason: string };

/*
 * Goal page and goal creation (docs/engineering/goal-page-and-create.md).
 * Stored rows keep the SPEC.md §6 field names, so the app edits a field and sends it back under the same name.
 * Actor fields hold actor ids. Each response carries `actors`, which names every id it holds.
 */

export type DateType = "Committed" | "Ambition" | "Fantasy";
export type PlanMaturity = "Watercolor" | "Crayon" | "Pencil";
export type Origination = "New" | "Carryover" | "Repeating";
export type ActorKind = "human" | "agent";

/** An actor with its kind, so the app draws a human and an agent apart (SPEC.md §6.4). */
export type ApiActor = ActorRef & { kind: ActorKind; /** An agent's operating human (SPEC.md §6.4). Absent on a human. */ operator?: string };

/** A goal named from another goal: its key and summary. */
export type GoalRef = { id: string; summary: string };

/** The Path to Green (SPEC.md §6.1, D6): steps with a named human owner and a date, criteria for GREEN, and for YELLOW the trigger for RED. */
export type PathToGreen = { steps: { text: string; owner: string; date: string }[]; criteria: string; trigger?: string };

/** A typed link of a goal's Work Product (SPEC.md §6.1), for example { repo: "github.com/tig/goalie" }. */
export type WorkProductLink = Record<string, string>;

/** The writable fields of a goal (SPEC.md §6.1). A sub-goal with no date of its own has null due_date and date_type: it takes its parent's (D2). */
export type GoalFields = {
  summary: string;
  description: string;
  owner: string;
  org_unit: string;
  level: string;
  type: string;
  due_date: string | null;
  date_type: DateType | null;
  promotion_milestone: string | null;
  plan: string | null;
  plan_maturity: PlanMaturity;
  work_product: WorkProductLink[] | null;
  changed_due_date: string | null;
  severity: string;
  priority: string | null;
  state: State;
  health: Exclude<Health, null> | null;
  path_to_green: PathToGreen | null;
  origination: Origination;
  parent: string | null;
  visibility: string;
};

/** A goal as stored: its key, its version, the fields the system sets, and its writable fields. */
/** A Priority row as stored (SPEC.md §6.3). A stale re-rank answers it as `current`. */
export type StoredPriority = { id: string; version: number; org_unit: string; period: string; rank: number; title: string; description: string | null; cut_line: boolean | null; status: "Current" | "Retired" };

export type StoredGoal = GoalFields & {
  id: string;
  version: number;
  original_committed_date: string | null;
  committed_plan_version: number | null;
};

/** Work-item status values (D8): SPEC.md §6.1 State words. */
export type WorkItemStatus = (typeof WORK_ITEM_STATUSES)[number];

/** The writable fields of a work item (SPEC.md §6.7). `owner` may be an agent. `links` are plain URLs in the MLP. */
export type WorkItemFields = { goal: string; title: string; owner: string; status: WorkItemStatus; start_date: string | null; due_date: string | null; links: string[] | null; description: string | null };

/** A work item as stored, `late` when it is open and its due date has passed, and `github_error` when the last status push failed. */
export type ApiWorkItem = WorkItemFields & { id: string; version: number; late: boolean; github_error?: string };

/** One Event (SPEC.md §6.6). A comment is an Event with field "comment", old null, and the text as new. */
export type ApiEvent = {
  sequence: number;
  timestamp: string;
  actor: string;
  entity_kind: "goal" | "work_item";
  entity: string;
  field: string;
  old: unknown;
  new: unknown;
  reason: string | null;
};

/** A sub-goal as a card on its parent's page (G21). */
export type SubGoalCard = GoalRef & {
  owner: string;
  state: State;
  health: Health;
  /** Its own dates, as on Home. Empty when it takes this goal's date (D2). */
  dates: GoalDate[];
  /** True when it is this goal's Promotion Milestone. */
  promotionMilestone: boolean;
  subGoals: number;
  /** Completed of every work item not Deleted. Absent when work items are off. */
  workItems?: { completed: number; total: number };
};

/**
 * One thing that waits on the signed-in actor (SPEC.md §8.2, Tiles). `goal` is the goal it is on.
 * ptg: a goal of theirs At risk or Off track with no Path to Green. slip: a goal of theirs whose committed date passed while it is open.
 * late: a work item of theirs past its due date. promotion: a Promotion Milestone of theirs due within 7 days.
 * Section 5 of the build plan adds a row for an open pull request on a work item under a goal of theirs.
 */
export type NeedsYouRow =
  | { kind: "ptg"; goal: GoalRef; health: "RED" | "YELLOW" }
  | { kind: "slip"; goal: GoalRef; date: string; dateKind: "Committed" | "Promotion Milestone"; days: number }
  | { kind: "late"; goal: GoalRef; item: { id: string; title: string; due_date: string } }
  | { kind: "promotion"; goal: GoalRef; date: string; days: number };

/** GET /api/needs-you. What waits on the signed-in actor, and the work items In Progress of the agents they operate, each with its goal and agent. The app orders them. */
export type NeedsYouResponse = {
  me: ActorRef;
  today: string;
  rows: NeedsYouRow[];
  agents: { item: ApiWorkItem; goal: GoalRef; agent: ActorRef }[];
  /** The owner setting github_repos, so a link's short name is the one the goal page writes. */
  githubScope: string[];
};

/** GET /api/goals/:id. 404 with ApiError when there is no such goal. A Deleted goal answers like any other (SPEC.md §8.1). */
/** GET /api/goals/:id/events?before=<sequence>: the next 100 older Events of the goal's history, newest first (D1). olderEvents as on GoalPageResponse. */
export type GoalEventsResponse = { events: ApiEvent[]; olderEvents: number | null };

export type GoalPageResponse = {
  me: ApiActor;
  today: string;
  goal: StoredGoal;
  /** The dates as drawn (G5): the date health is judged on first, then the goal's own date. A slip carries slipDays. */
  dates: GoalDate[];
  /** True when the goal takes its parent's date and Date Type (D2). */
  inherited: boolean;
  /** When the goal started: its first move to In Progress. Null when it never moved there (Codebase QA N6). */
  started: string | null;
  /** The state a Close would record now: Completed, or Completed Late against original_committed_date (G15). Null when the goal cannot be completed. */
  closesAs: "Completed" | "Completed Late" | null;
  /** Rule owners-change-goal (SPEC.md §6.1): true when the signed-in actor may change this goal. Anyone may comment. */
  mayChange: boolean;
  /** The goals above this one through parent, nearest first, each with its owner's actor id (named in `actors`). Empty for a top goal. The breadcrumb (GP2-1). */
  above: { id: string; owner: string; summary: string }[];
  /** The parent's other sub-goals, not this goal, in the parent's order (GP2-12). Empty for a top goal. */
  siblings: GoalRef[];
  /** The goal whose Promotion Milestone this goal is (GP2-12). The first by key when more than one names it. Null when none does. */
  backs: GoalRef | null;
  /** Who may change the goal, for its page's line (product check 42): the owner, owners above nearest first, the GOALIE owner last; at most three, no actor twice. */
  changers: Changer[];
  /** True when someone who may change the goal is not in `changers`. */
  moreChangers: boolean;
  /** G15 Promote and close: the state an In Progress Ambition goal would close as, once promoted on its own date. Null otherwise. */
  closesAsPromoted: "Completed" | "Completed Late" | null;
  /** The goal's Promotion Milestone, and what is still open under it (G14). */
  promotionMilestone: (GoalRef & { version: number; state: State; health: Health | null; date: string; openSubGoals: number; openWorkItems: number }) | null;
  parent: GoalRef | null;
  priority: { id: string; rank: number; title: string } | null;
  orgUnit: { id: string; name: string; level: string };
  subGoals: SubGoalCard[];
  /** Null when the owner setting work_items is off (D7). */
  workItems: ApiWorkItem[] | null;
  /** The goal's history, newest first: its Events, its current and former Promotion Milestones' Events, and its work items' Events. Comments are among them. Past 1,000 Events, only the newest 100 (D1). */
  events: ApiEvent[];
  /** Null when `events` is the whole history. Otherwise the sequence of the oldest Event sent: GET /api/goals/:id/events?before=<it> sends the next page. */
  olderEvents: number | null;
  /** How many Events the whole history holds, paged or not. */
  eventCount: number;
  /** How many Activity rows each chip shows for the whole history, paged or not: a comment is one row, and one write's changes are one row (QA 4). */
  activityCount: { All: number; Comments: number; Changes: number };
  /** What waits on the signed-in actor here (G3a). */
  needsYou: { lateWorkItems: string[]; missingPtg: boolean };
  /** Lints: flagged, never blocked (SPEC.md §8.1). The app shows the text as a muted hint at the field. */
  hints: { field: string; text: string }[];
  actors: Record<string, ApiActor>;
  /** Repositories this goal names that github_repos covers, in that order. Add as Github Issue uses them. */
  githubRepos: string[];
  /** The owner setting github_repos. No list yet is the deployment repository. An empty list stays empty. A work item title's #N uses this when it names one repository. */
  githubScope: string[];
};

/** GET /api/options. What the New goal form, + Sub-goal, and + Work item offer, with the defaults the server writes. */
export type FormOptions = {
  me: ApiActor;
  today: string;
  orgUnit: { id: string; name: string; level: string };
  /** The next unused goal keys, in order: the first is this goal's, the next ones its Promotion Milestone's and its sub-goals' (N11, N12). */
  nextGoalKeys: string[];
  /** Humans may own a goal. Any actor may own a work item. */
  actors: ApiActor[];
  /** The org unit's current Priorities, in rank order (N4). */
  priorities: { id: string; rank: number; title: string }[];
  defaults: Pick<GoalFields, "description" | "org_unit" | "level" | "type" | "severity" | "state" | "origination" | "visibility" | "plan_maturity">;
  choices: { type: string[]; severity: string[]; level: string[]; plan_maturity: PlanMaturity[]; workItemStatus: WorkItemStatus[] };
  /** The owner setting work_items (D7). */
  workItems: boolean;
  /** The goal type every Promotion Milestone has (SPEC.md §6.1). */
  promotionMilestoneType: string;
};

/** A name for an entity a batch creates, written "$" and a word. A later command uses it as an id or a field value, and the server puts the key there. */
export type Ref = `$${string}`;

/** One command of POST /api/commands. Only goals and work items are written through the API in the MLP. */
export type ApiCommand =
  | { op: "create"; kind: "goal"; ref?: Ref; fields: Partial<GoalFields>; reason: string }
  | { op: "create"; kind: "work_item"; ref?: Ref; fields: Partial<WorkItemFields>; reason: string; github_repo?: string }
  | { op: "update"; kind: "goal"; id: string | Ref; base_version: number; fields: Partial<GoalFields>; reason?: string }
  | { op: "update"; kind: "work_item"; id: string | Ref; base_version: number; fields: Partial<WorkItemFields>; reason?: string }
  /** Drag to reorder on Home: one per moved Priority, in one batch. Its rank only (SPEC.md §6.3). */
  | { op: "update"; kind: "priority"; id: string; base_version: number; fields: { rank?: number; cut_line?: boolean; status?: "Retired" }; reason: string }
  /** Rule 35b: a goal placed among the numbered goals on Home gets its own Priority, titled with the goal's summary. */
  | { op: "create"; kind: "priority"; ref?: Ref; fields: { org_unit: string; period: string; rank: number; title: string; cut_line?: boolean }; reason: string }
  | { op: "comment"; kind: "goal" | "work_item"; id: string; text: string };

/**
 * POST /api/commands. The commands run in order, in one transaction: every one is stored, or none is.
 * With `check: true` the server runs the batch, rolls it back, and answers the same way, so the app holds no copy of the rules.
 */
export type CommandsRequest = { commands: ApiCommand[]; check?: true };

/** A lint on a goal in a check (NF2): flagged, never blocked. `at` is the command's index. Only a check carries them. */
export type BatchHint = { at: number; field: string; text: string };

/** A broken rule. `field` names the field it points to, when there is one. */
export type ApiViolation = { rule: string; message: string; field?: string };

/**
 * The answer to POST /api/commands. `at` is the index of the command that failed.
 * With check: true, an invalid answer also carries `all`: every violation of every refused command, each with its `at`.
 * A check also carries `hints`: every lint of every goal it writes, each with its `at`, on an ok and an invalid answer.
 * HTTP: 200 ok, 409 stale or exists, 422 invalid, 404 not_found, 400 bad_command, 403 unknown_actor.
 */
export type CommandsResponse =
  | { ok: true; ids: Record<Ref, string>; events: ApiEvent[]; hints?: BatchHint[] }
  | { ok: false; at: number; error: "stale"; current: StoredGoal | ApiWorkItem | StoredPriority }
  | { ok: false; at: number; error: "invalid"; violations: ApiViolation[]; all?: (ApiViolation & { at: number })[]; hints?: BatchHint[] }
  | { ok: false; at: number; error: "not_found" | "exists" | "bad_command" | "unknown_actor"; message: string };

/** GET /api/work, or GET /api/work?owner=<actor id> for one actor's queue. Every work item, or that actor's, with the goals and actors they name. */
/** GET /api/work-items/:key (W8). One work item, the goal it is under, the actors it names, and its own Events, newest first. */
export type WorkItemPageResponse = {
  me: ApiActor;
  today: string;
  item: ApiWorkItem;
  goal: GoalRef;
  actors: Record<string, ApiActor>;
  events: ApiEvent[];
  /** Repositories its goal names that github_repos covers. */
  githubRepos: string[];
  /** The owner setting github_repos. A title's #N uses this when it names one repository. */
  githubScope: string[];
};

export type WorkResponse = {
  me: ApiActor;
  today: string;
  items: ApiWorkItem[];
  goals: Record<string, GoalRef>;
  actors: Record<string, ApiActor>;
  /** The owner setting github_repos. No list yet is the deployment repository. An empty list stays empty. A work item title's #N uses this when it names one repository. */
  githubScope: string[];
};
