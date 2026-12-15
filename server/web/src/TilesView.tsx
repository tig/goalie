import { useLayoutEffect, useRef, useState } from "react";
import type { ApiTile, Health, NeedsYouResponse, PrioritiesResponse, TileGoal } from "../../src/api.ts";
import { shortDate } from "../../src/dates.ts";
import { HealthCounts } from "./Cards.tsx";
import { useJson } from "./data.ts";
import { encodeFocus } from "./model/feedback.ts";
import { isLit } from "./model/filter.ts";
import { nameHover } from "./model/goalpage.ts";
import { healthWord } from "./model/labels.ts";
import type { Filter } from "./model/query.ts";
import { goalPath, newGoalPath } from "./model/route.ts";
import { agentRows, needsYouRows, statusLine, tileCounts, tileDate, tileGoals, tileLayout, worstHealth, type PlacedTile } from "./model/tiles.ts";
import { HealthDot } from "./parts.tsx";
import { Link } from "./router.tsx";

/**
 * The Tiles view (SPEC.md §8.2): one tile per org unit on the left, bigger tile, bigger priority; Needs you on the right.
 * It draws the tiles from GET /api/priorities and the right column from GET /api/needs-you. It writes nothing.
 */

const PLUS = (
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
    <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
  </svg>
);

const LONG_DAY = new Intl.DateTimeFormat("en", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });

type Lit = { selected?: Health; hot?: Health };

/** The header of the Tiles view with the glass skin: the date, the Workspace name, the line, the three health counts, and New goal. */
export function TilesHeader({ data, filter, onHealth, onHot }: { data: PrioritiesResponse; filter: Filter; onHealth: (health: Exclude<Health, null> | undefined) => void; onHot: (health: Health | undefined) => void }) {
  const counts = tileCounts(data.tiles);
  return (
    <header className="tilehead">
      <div>
        <p className="tiledate">{LONG_DAY.format(Date.parse(`${data.today}T00:00:00Z`))}</p>
        <h1>{data.org.name}</h1>
        <p className="tileline">Bigger tile, bigger priority. Every date says its Date Type.</p>
      </div>
      <div className="tileacts">
        <HealthCounts data={{ ...data, summary: { ...data.summary, counts } }} filter={filter} onHealth={onHealth} onHot={onHot} />
        <Link to={newGoalPath()} className="btn primary tilenew">
          {PLUS}
          New goal
        </Link>
      </div>
    </header>
  );
}

/** The tiles, in the canvas grid. A filter keeps the tiles that hold a match, and lays them out again. */
export function TilesBoard({ tiles, today, lit, filtering }: { tiles: ApiTile[]; today: string; lit: Lit; filtering: boolean }) {
  const placed = tileLayout(tiles);
  if (!placed.length) return <p className="note muted tilenone">{filtering ? "No goals match." : "No goals here."}</p>;
  return (
    <section className={`tilegrid${placed.length > 4 ? " many" : ""}`} aria-label="Tiles">
      {placed.map((p, i) => (
        <Tile key={p.tile.id} placed={p} color={i % 4} today={today} lit={lit} />
      ))}
    </section>
  );
}

/** One tile: the unit's name and +, its worst health, owner, and count of goals, then its goals as rows. A row that does not fit whole is not drawn. */
function Tile({ placed, color, today, lit }: { placed: PlacedTile; color: number; today: string; lit: Lit }) {
  const { tile, size, column, row } = placed;
  const box = useRef<HTMLElement>(null);
  const [fit, setFit] = useState(Infinity);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      const bottom = el.getBoundingClientRect().bottom - parseFloat(getComputedStyle(el).paddingBottom);
      const rows = [...el.querySelectorAll<HTMLElement>(".tilerow")];
      const over = rows.findIndex((r) => r.getBoundingClientRect().bottom > bottom + 0.5);
      setFit(over < 0 ? Infinity : over);
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [tile]);
  const goals = tileGoals(tile.goals);
  const health = worstHealth(tile.goals);
  return (
    <article ref={box} className={`otile size-${size} tile-c${color}`} style={{ gridColumn: column, gridRow: row }} data-focus={encodeFocus({ kind: "org unit", id: tile.id, label: tile.name })} aria-label={tile.name}>
      <div className="tiletop">
        <h2>{tile.name}</h2>
        <Link to={newGoalPath(undefined, tile.id)} className="tileplus" aria-label={`New goal in ${tile.name}`} title="New goal">
          {PLUS}
        </Link>
      </div>
      <p className={`tilehealth ${health ?? "none"}`}>
        {health && (
          <>
            <HealthDot health={health} word="beside" />
            {healthWord(health)}{" "}
          </>
        )}
        <span className="muted">
          {health ? "· " : ""}
          {/* A small tile leaves the owner out, as drawn. */}
          {[size !== "s" && tile.owner && `Owner ${tile.owner.name}`, `${tile.goals.length} ${tile.goals.length === 1 ? "goal" : "goals"}`].filter(Boolean).join(" · ")}
        </span>
      </p>
      {goals.map((g, i) => (
        <GoalRowOnTile key={g.id} goal={g} today={today} lit={isLit({ ...g, match: true }, lit)} hidden={i >= fit} />
      ))}
    </article>
  );
}

/**
 * A goal row on a tile: the health mark, the summary, one line of status, and the date with its Date Type. A press opens the goal (HOME-41).
 * `pullRequests` on the row is where section 5 of the build plan puts the goal's pull request count.
 */
function GoalRowOnTile({ goal, today, lit, hidden }: { goal: TileGoal & { pullRequests?: number }; today: string; lit: boolean; hidden: boolean }) {
  const status = statusLine(goal);
  const date = tileDate(goal.dates);
  return (
    <Link to={goalPath(goal.id)} className={`tilerow${lit ? ` lit ${goal.health}` : ""}${hidden ? " over" : ""}`} title={nameHover(goal.id, goal.summary)} tabIndex={hidden ? -1 : undefined}>
      <span className="tilemark">
        <HealthDot health={goal.health} />
      </span>
      <span className="tilebody">
        <span className="tilesum" data-focus={encodeFocus({ kind: "goal", id: goal.id, label: goal.summary })}>
          {goal.summary}
        </span>
        {status && <span className={`tilestatus${goal.ptg ? "" : " late"}`}>{status}</span>}
        {date && (
          <span className="tilewhen">
            <span className={`dtmark ${date.kind.replace(/ /g, "-")}`} aria-hidden="true" />
            {shortDate(date.date, today)} · <b>{date.kind}</b>
          </span>
        )}
      </span>
    </Link>
  );
}

const WORKING = (
  <svg width="18" height="18" viewBox="0 0 16 16" aria-hidden="true">
    <circle cx="8" cy="8" r="6.5" fill="none" stroke="var(--fantasy-line)" strokeWidth="2" />
    <path d="M8 1.5a6.5 6.5 0 016.5 6.5" fill="none" stroke="var(--fantasy)" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

/** The right column for the signed-in person: Needs you, then Agents are working. Each row has one link to where the thing is done. */
export function NeedsYou() {
  const [loaded] = useJson<NeedsYouResponse>("/api/needs-you");
  const data = loaded.state === "ok" ? loaded.data : undefined;
  const rows = data ? needsYouRows(data.rows, data.today) : [];
  const agents = data ? agentRows(data.agents, data.githubScope) : [];
  return (
    <aside className="needsyou" aria-label="Needs you">
      <div className="nyhead">
        <h2>Needs you</h2>
        {data && rows.length > 0 && <span className="small muted">{rows.length}</span>}
      </div>
      {loaded.state === "loading" && <div className="skel skel-row" />}
      {loaded.state === "refused" && <p className="note">{loaded.reason}</p>}
      {data && !rows.length && <p className="note muted">Nothing needs you.</p>}
      {rows.map((r) => (
        <div key={r.key} className="nycard" data-focus={encodeFocus({ kind: "goal", id: r.goal.id, label: r.goal.summary })}>
          <p className="nygoal" title={nameHover(r.goal.id, r.goal.summary)}>
            {r.goal.summary}
          </p>
          <p className="nytext">{r.text}</p>
          <Link to={r.to} className="btn primary nygo">
            {r.action}
          </Link>
        </div>
      ))}
      {data && (
        <>
          <div className="nyhead nyagents">
            <h3>Agents are working</h3>
            {agents.length > 0 && <span className="small muted">{`${agents.length} ${agents.length === 1 ? "work item" : "work items"}`}</span>}
          </div>
          {!agents.length && <p className="note muted">No agent has a work item In Progress.</p>}
          {agents.map((a) => (
            <Link key={a.id} to={a.to} className="nyagent" title={`${a.agent.name} · ${a.goal.summary}`}>
              {WORKING}
              <span className="nytitle">{a.title}</span>
              {a.link && <span className="nylink">{a.link}</span>}
            </Link>
          ))}
        </>
      )}
    </aside>
  );
}
