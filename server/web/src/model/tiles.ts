import type { ApiPriority, ApiTile, ApiWorkItem, GoalDate, GoalRef, Health, NeedsYouRow, PtgStep, TileGoal } from "../../../src/api.ts";
import { shortDate } from "../../../src/dates.ts";
import { filterPriorities } from "./filter.ts";
import { daysLabel, healthWord, slipLabel } from "./labels.ts";
import { githubIssues } from "./markdown.ts";
import { HEALTHS, type Filter } from "./query.ts";
import { goalPath, workItemPath } from "./route.ts";

/**
 * The Tiles view (SPEC.md §8.2): one tile per org unit, bigger tile, bigger priority. The server sends the tiles and each goal's number; this file orders, sizes, and words them.
 * The grid is the canvas board's: 4 columns and 3 rows. Tiles after the fourth are one size, in more rows.
 */

export type TileSize = "full" | "xl" | "l" | "s";
export type PlacedTile = { tile: ApiTile; size: TileSize; column: string; row: string };

/** Where the first tiles sit for 1 to 4 units. A fifth and later tile is small and takes the next free cell. */
const GRID: Record<number, { size: TileSize; column: string; row: string }[]> = {
  1: [{ size: "full", column: "1 / span 4", row: "1 / span 3" }],
  2: [
    { size: "xl", column: "1 / span 2", row: "1 / span 3" },
    { size: "l", column: "3 / span 2", row: "1 / span 3" },
  ],
  3: [
    { size: "xl", column: "1 / span 2", row: "1 / span 3" },
    { size: "l", column: "3 / span 2", row: "1 / span 2" },
    { size: "s", column: "3 / span 2", row: "3" },
  ],
  4: [
    { size: "xl", column: "1 / span 2", row: "1 / span 3" },
    { size: "l", column: "3 / span 2", row: "1 / span 2" },
    { size: "s", column: "3", row: "3" },
    { size: "s", column: "4", row: "3" },
  ],
};

/** A tile's best number: the lowest number of its goals. A tile with none has none. */
const best = (tile: ApiTile) => Math.min(...tile.goals.map((g) => g.number ?? Infinity));

/** The tiles in priority order, each with its size and place. The unit with the lowest-numbered goal is first and largest. Units with no number keep their order, after the rest. */
export function tileLayout(tiles: ApiTile[]): PlacedTile[] {
  const ordered = tiles.map((tile, i) => ({ tile, i })).sort((a, b) => best(a.tile) - best(b.tile) || a.i - b.i).map((x) => x.tile);
  const grid = GRID[Math.min(ordered.length, 4)] ?? [];
  return ordered.map((tile, i) => ({ tile, ...(grid[i] ?? { size: "s" as const, column: "auto", row: "auto" }) }));
}

/** A tile's goals: the numbered ones in rank order, then the rest in the server's order. */
export function tileGoals<T extends Pick<TileGoal, "number">>(goals: T[]): T[] {
  return goals.map((g, i) => ({ g, i })).sort((a, b) => (a.g.number ?? Infinity) - (b.g.number ?? Infinity) || a.i - b.i).map((x) => x.g);
}

/**
 * The one line of status under a goal's summary: its first Path to Green step, else its slip, else its pull request count.
 * `pullRequests` is the count section 5 of the build plan adds. Until then no goal has one.
 */
export function statusLine(goal: { ptg?: PtgStep; dates: GoalDate[]; pullRequests?: number }): string | undefined {
  if (goal.ptg) return goal.ptg.text;
  const slip = goal.dates.find((d) => d.slipDays !== undefined);
  if (slip?.slipDays !== undefined) return slipLabel(slip.slipDays);
  if (goal.pullRequests) return `${goal.pullRequests} ${goal.pullRequests === 1 ? "pull request" : "pull requests"}`;
  return undefined;
}

/** The date a row shows with its Date Type: the goal's own Ambition or Fantasy date, else its Committed date, else its Promotion Milestone's. */
export function tileDate(dates: GoalDate[]): Pick<GoalDate, "date" | "kind"> | undefined {
  const pick = dates.find((d) => d.kind === "Ambition" || d.kind === "Fantasy") ?? dates.find((d) => d.kind === "Committed") ?? dates[0];
  return pick && { date: pick.date, kind: pick.kind };
}

/** The worst health on a tile: Off track, then At risk, then On track. None when no goal has one. */
export function worstHealth(goals: { health: Health }[]): Health {
  return HEALTHS.find((h) => goals.some((g) => g.health === h)) ?? null;
}

/** The three health counts over the tiles: the goals the Committed dates card would count (`counted`). */
export function tileCounts(tiles: ApiTile[]): Record<Exclude<Health, null>, number> {
  const goals = tiles.flatMap((t) => t.goals).filter((g) => g.counted);
  return { RED: goals.filter((g) => g.health === "RED").length, YELLOW: goals.filter((g) => g.health === "YELLOW").length, GREEN: goals.filter((g) => g.health === "GREEN").length };
}

/** The tiles a health filter or a search keeps, each with only its goals that match. The match is Home's (model/filter.ts). With no filter, every tile stays. */
export function filterTiles(tiles: ApiTile[], filter: Filter): ApiTile[] {
  if (!filter.health && !filter.q) return tiles;
  return tiles
    .map((tile) => {
      const asList: ApiPriority = { id: tile.id, version: 0, rank: 0, title: tile.name, period: "", cut_line: false, goals: tile.goals.map((g) => ({ ...g, children: [] })) };
      const kept = new Set((filterPriorities([asList], filter)[0]?.goals ?? []).filter((g) => g.match).map((g) => g.id));
      return { ...tile, goals: tile.goals.filter((g) => kept.has(g.id)) };
    })
    .filter((tile) => tile.goals.length > 0);
}

/** One Needs you row as drawn: the goal it is on, the one thing to do, and the one link to where it is done. */
export type NeedsYouLine = { key: string; goal: GoalRef; text: string; action: string; to: string };

const ORDER: Record<NeedsYouRow["kind"], number> = { ptg: 0, slip: 1, late: 2, promotion: 3 };

/** Worst first: Off track then At risk with no Path to Green, the longest slip, the oldest late work item, the nearest Promotion Milestone. */
function sortKey(row: NeedsYouRow): number {
  switch (row.kind) {
    case "ptg":
      return row.health === "RED" ? 0 : 1;
    case "slip":
      return -row.days;
    case "late":
      return Date.parse(row.item.due_date);
    case "promotion":
      return row.days;
  }
}

export function needsYouRows(rows: NeedsYouRow[], today: string): NeedsYouLine[] {
  return [...rows]
    .sort((a, b) => ORDER[a.kind] - ORDER[b.kind] || sortKey(a) - sortKey(b) || a.goal.id.localeCompare(b.goal.id))
    .map((row) => {
      const open = { action: "Open goal", to: goalPath(row.goal.id) };
      switch (row.kind) {
        case "ptg":
          return { key: `ptg-${row.goal.id}`, goal: row.goal, text: `${healthWord(row.health)} with no Path to Green. Write one.`, ...open };
        case "slip":
          return { key: `slip-${row.goal.id}`, goal: row.goal, text: `${slipLabel(row.days)} past ${row.dateKind} ${shortDate(row.date, today)}. Change the date or close the goal.`, ...open };
        case "late":
          return { key: `late-${row.item.id}`, goal: row.goal, text: `Work item ${row.item.title} was due ${shortDate(row.item.due_date, today)}. Close it or move its date.`, action: "Open work item", to: workItemPath(row.item.id) };
        case "promotion":
          return { key: `pm-${row.goal.id}`, goal: row.goal, text: `Promotion Milestone due ${row.days === 0 ? "today" : `${shortDate(row.date, today)}, in ${daysLabel(row.days)}`}. Close it or move its date.`, ...open };
      }
    });
}

/** Agents are working: each work item with its title, the first GitHub issue or pull request it links, and its page. By title. */
export function agentRows(agents: { item: Pick<ApiWorkItem, "id" | "title" | "links" | "owner">; goal: GoalRef; agent: { id: string; name: string } }[], repos: string[] = []) {
  return [...agents]
    .sort((a, b) => a.item.title.localeCompare(b.item.title))
    .map(({ item, goal, agent }) => ({ id: item.id, title: item.title, goal, agent, link: githubIssues(item.links, repos)[0]?.label, to: workItemPath(item.id) }));
}
