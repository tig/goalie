import { useEffect, useMemo, useRef, useState } from "react";
import type { ApiError, ApiGoal, ApiTile, GoalPageResponse, GoalsResponse, Health, PrioritiesResponse } from "../../src/api.ts";
import { monthYear } from "../../src/dates.ts";
import { labelSizers, rangeLabel } from "./model/labels.ts";
import { calendarMonth } from "./model/calendar.ts";
import { filterPriorities, isFiltering, notInView } from "./model/filter.ts";
import { parseScreen, screenQuery, ZOOM_ORDER, type Screen, type View } from "./model/query.ts";
import { filterTiles } from "./model/tiles.ts";
import { NeedsYou, TilesBoard, TilesHeader } from "./TilesView.tsx";
import { moveFrom, timelineWindow } from "./model/timeline.ts";
import { fieldsBatch } from "./model/commands.ts";
import { arrangeBatch, moveFields, quarterOf, type Spot } from "./model/arrange.ts";
import { getJson, postCommands, useJson } from "./data.ts";
import { Cards, HealthCounts } from "./Cards.tsx";
import { CalendarView } from "./CalendarView.tsx";
import { ListView } from "./ListView.tsx";
import { Avatar, avatarStyle, BRAND, PopMenu } from "./parts.tsx";
import { Search } from "./Search.tsx";
import { TimelineView } from "./TimelineView.tsx";
import { usePhone, useScreen } from "./useScreen.ts";
import { GoalPage } from "./GoalPage.tsx";
import { NewGoal } from "./NewGoal.tsx";
import { WorkItemPage } from "./WorkItemPage.tsx";
import { WorkPage } from "./WorkPage.tsx";
import { MyGoalsPage, NotInView } from "./MyGoalsPage.tsx";
import { GitHubPage } from "./GitHubPage.tsx";
import { Feedback, openFeedback } from "./Feedback.tsx";
import { encodeFocus } from "./model/feedback.ts";
import { backPath, MY_GOALS_PATH, newGoalPath, workPath } from "./model/route.ts";
import { homeSearch, Link, navigate, rememberHome, useRoute } from "./router.tsx";

/**
 * The Home screen (ADR 0010). It reads GET /api/priorities once and draws it. It holds no rule and writes nothing.
 * The filter, the search, the zoom, the window, and the view live in the URL query, so a link reopens the same screen.
 */

type Load = { state: "loading" } | { state: "ok"; data: PrioritiesResponse } | { state: "refused"; status: number; reason: string };

async function load(): Promise<Load> {
  const reply = await fetch("/api/priorities", { headers: { accept: "application/json" } });
  if (reply.ok) return { state: "ok", data: (await reply.json()) as PrioritiesResponse };
  const error = (await reply.json().catch(() => ({ reason: reply.statusText }))) as Partial<ApiError>;
  return { state: "refused", status: reply.status, reason: error.reason ?? reply.statusText };
}

/** The top bar's pages: Home, My goals, and Work items. The one you are on is filled. */
function TopTabs() {
  const route = useRoute();
  const homeOff = route.page === "work" || route.page === "workitem" || route.page === "github" || route.page === "mine";
  return (
    <nav className="toptabs" aria-label="Pages">
      <Link to={backPath(route.page === "home" ? location.search : homeSearch())} className={`tab${homeOff ? " off" : ""}`}>
        Home
      </Link>
      <Link to={MY_GOALS_PATH} className={`tab${route.page === "mine" ? "" : " off"}`}>
        My goals
      </Link>
      <Link to={workPath()} className={`tab${route.page === "work" || route.page === "workitem" ? "" : " off"}`}>
        Work items
      </Link>
    </nav>
  );
}

/** Github... on the GOALIE owner's avatar. It opens the GitHub page. Anyone else keeps the name tooltip. Tab closes the menu from the avatar. */
function OwnerMenu({ actor }: { actor: PrioritiesResponse["me"] }) {
  const route = useRoute();
  return (
    <PopMenu name={actor.name} wrapClass="me" buttonClass="av" buttonStyle={avatarStyle(actor.id)} focus={encodeFocus({ kind: "actor", id: actor.id, label: actor.name })} menuClass="usermenu" menuLabel={actor.name} button={actor.name.slice(0, 1)}>
      <Link to="/github" role="menuitem" aria-current={route.page === "github" ? "page" : undefined}>
        Github...
      </Link>
    </PopMenu>
  );
}

/** The skin the server set on :root before the first paint (SPEC.md §12). With glass, the bottom bar takes the top bar's place on every page. */
const GLASS = document.documentElement.dataset.skin === "glass";

const GEAR = (
  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="3.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
    <path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
);

/**
 * The bottom bar (glass skin): the Workspace name, the find field, and Menu. The find field is Search goals: it filters Home, and on another page it opens Home with the text.
 * Cmd K and Ctrl K put focus in it. Before the first read, it holds only the app name and Menu with Feedback.
 */
function BottomBar({ data }: { data?: PrioritiesResponse }) {
  const route = useRoute();
  const find = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k" && find.current) {
        e.preventDefault();
        find.current.focus();
      }
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, []);
  const home = data?.homeView ?? "timeline";
  const onHome = route.page === "home";
  const screen = parseScreen(onHome ? location.search : homeSearch(), home);
  // HOME-19: while you keep typing on Home the address is replaced, so Back does not step through each letter.
  const go = (values: Partial<Screen>, typing: boolean) => navigate(`/${screenQuery(parseScreen(screenQuery({ ...screen, ...values }, home), home), home)}`, typing && onHome);
  const name = data?.org.name ?? BRAND.app;
  return (
    <footer className="bottombar">
      <span className="wsname">
        <span className="wsmark" aria-hidden="true">
          {name.slice(0, 1)}
        </span>
        <span className="wsword">{name}</span>
      </span>
      <div className="findwrap">{data && <Search className="find" q={screen.q} health={screen.health} placeholder="Find, do, or ask" keys="⌘ K" inputRef={find} onSearch={(q) => go({ q }, Boolean(screen.q) === Boolean(q.replace(/\s+/g, " ").trim()))} onClear={() => go({ health: undefined, q: undefined }, false)} />}</div>
      <Feedback bare />
      <PopMenu name="Menu" wrapClass="barmenu" buttonClass="barset" menuClass="upmenu" menuLabel="Menu" button={GEAR}>
        {data && (
          <>
            <Link to={backPath(onHome ? location.search : homeSearch())} role="menuitem" aria-current={onHome ? "page" : undefined}>
              Home
            </Link>
            {(["timeline", "list", "calendar"] as const).map((view) => (
              <Link key={view} to={`/${screenQuery({ ...screen, view }, home)}`} role="menuitem" aria-current={onHome && screen.view === view ? "page" : undefined}>
                {VIEW_LABELS[view]}
              </Link>
            ))}
            <Link to={MY_GOALS_PATH} role="menuitem" aria-current={route.page === "mine" ? "page" : undefined}>
              My goals
            </Link>
            <Link to={workPath()} role="menuitem" aria-current={route.page === "work" || route.page === "workitem" ? "page" : undefined}>
              Work items
            </Link>
            <Link to={newGoalPath()} role="menuitem" aria-current={route.page === "new" ? "page" : undefined}>
              New goal
            </Link>
          </>
        )}
        <button
          type="button"
          role="menuitem"
          onClick={(e) => {
            // Focus goes back to Menu when the dialog closes.
            const back = e.currentTarget.closest(".barmenu")?.querySelector(".barset") ?? null;
            openFeedback(back);
          }}
        >
          Feedback
        </button>
        {data?.goalieOwner && (
          <Link to="/github" role="menuitem" aria-current={route.page === "github" ? "page" : undefined}>
            Github...
          </Link>
        )}
      </PopMenu>
    </footer>
  );
}

function TopBar({ data }: { data?: PrioritiesResponse }) {
  return (
    <header className="top">
      <span className="logo">{BRAND.mark}</span>
      <span className="brand">{BRAND.app}</span>
      {data && <span className="org">/ {data.org.name}</span>}
      {data && <TopTabs />}
      {/* Feedback is in the top bar on every page, before New goal (#56). */}
      <Feedback />
      {/* NG1: New goal is in the top bar on every page, before the avatar; on a phone a 44 px + named "New goal". */}
      {data && (
        <Link to={newGoalPath()} className="btn primary topnew" aria-label="New goal">
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M7 2v10M2 7h10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <span className="topnewword">New goal</span>
        </Link>
      )}
      {data && (data.goalieOwner ? <OwnerMenu actor={data.me} /> : (
        <span className="me">
          <Avatar actor={data.me} />
        </span>
      ))}
    </header>
  );
}

/** A 401 reloads the page once, so the server answers with its own sign-in page (review E5). The mark stops a second reload within a minute. */
const RELOADED = "goalie-reloaded";

function reloadOnce(): boolean {
  try {
    const at = Number(sessionStorage.getItem(RELOADED) ?? 0);
    if (Date.now() - at < 60_000) return false;
    sessionStorage.setItem(RELOADED, String(Date.now()));
  } catch {
    return false;
  }
  location.reload();
  return true;
}

/** The screen's shape while /api/priorities loads: the cards and the board as soft blocks. */
function Skeleton() {
  return (
    <main aria-busy="true">
      <div className="skel skel-title" />
      <section className="cards">
        {[0, 1, 2].map((i) => (
          <div key={i} className="card">
            <div className="skel skel-line short" />
            <div className="skel skel-line" />
            <div className="skel skel-line" />
          </div>
        ))}
      </section>
      <section className="card board">
        <div className="skel skel-line short" />
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="skel skel-row" />
        ))}
      </section>
    </main>
  );
}

export function App() {
  usePhone();
  const [loaded, setLoaded] = useState<Load>({ state: "loading" });
  // A reload after a save (rule 26) keeps the page on screen until the new answer arrives.
  const [round, setRound] = useState(0);
  useEffect(() => {
    load().then(
      (result) => {
        if (result.state === "refused" && result.status === 401 && reloadOnce()) return;
        setLoaded(result);
      },
      (e: Error) => setLoaded({ state: "refused", status: 0, reason: e.message }),
    );
  }, [round]);
  if (loaded.state === "ok") return <Pages data={loaded.data} reload={() => setRound((n) => n + 1)} />;
  return (
    <>
      {GLASS ? <BottomBar /> : <TopBar />}
      {loaded.state === "loading" ? (
        <Skeleton />
      ) : (
        <main className="signin">
          <p className="small">{loaded.reason}</p>
        </main>
      )}
    </>
  );
}

const VIEW_LABELS: Record<View, string> = { timeline: "Timeline", list: "List", calendar: "Calendar", tiles: "Tiles" };

/** The page the URL names. Home stays the data source for every page until the goal API lands. */
function Pages({ data, reload }: { data: PrioritiesResponse; reload: () => void }) {
  const route = useRoute();
  return (
    <>
      {!GLASS && <TopBar data={data} />}
      {route.page === "goal" ? (
        <GoalPage goalKey={route.key} viewName={data.view.name} />
      ) : route.page === "workitem" ? (
        <WorkItemPage itemKey={route.key} />
      ) : route.page === "work" ? (
        <WorkPage data={data} owner={route.owner} />
      ) : route.page === "new" ? (
        <NewGoal key={route.parent ?? route.unit ?? ""} parent={route.parent} unit={route.unit} viewName={data.view.name} />
      ) : route.page === "mine" ? (
        <MyGoalsPage />
      ) : route.page === "github" ? (
        <GitHubPage />
      ) : (
        <Home data={data} reload={reload} />
      )}
      {GLASS && <BottomBar data={data} />}
    </>
  );
}

function Home({ data, reload }: { data: PrioritiesResponse; reload: () => void }) {
  const [screen, change] = useScreen(data.homeView);
  rememberHome(location.search);
  const [hot, setHot] = useState<Health | undefined>();
  const [home, setHome] = useState(0);
  const phone = usePhone();
  const filter = { health: screen.health, q: screen.q };
  const filtering = isFiltering(filter);
  const funded = useMemo(() => filterPriorities(data.funded, { health: screen.health, q: screen.q }), [data, screen.health, screen.q]);
  const backlog = useMemo(() => filterPriorities(data.backlog, { health: screen.health, q: screen.q }), [data, screen.health, screen.q]);
  const all = useMemo(() => [...data.funded, ...data.backlog], [data]);
  const window = useMemo(() => timelineWindow(all, data.today, screen.zoom, screen.from), [all, data.today, screen.zoom, screen.from]);
  const [range, setRange] = useState({ first: window.first, last: window.last });
  const month = useMemo(() => calendarMonth([...funded, ...backlog], data.today, screen.from), [funded, backlog, data.today, screen.from]);
  const sizers = useMemo(() => labelSizers(data.today), [data.today]);
  // On a phone the timeline is hidden, and the List stands in for it.
  const view: View = phone && screen.view === "timeline" ? "list" : screen.view;

  const search = <Search q={screen.q} health={screen.health} onSearch={(q) => change({ q }, Boolean(screen.q) === Boolean(q.trim()))} onClear={() => change({ health: undefined, q: undefined })} />;
  // Rule 35b: goals with no Priority show last, as No priority. Unfiltered, a goal its owner may change is dragged to arrange it.
  const none = useMemo(() => filterPriorities([{ id: "none", version: 0, rank: 0, title: "No priority", period: "", cut_line: false, goals: data.unprioritized ?? [] }], { health: screen.health, q: screen.q })[0]?.goals ?? [], [data, screen.health, screen.q]);
  // Rule 10b: each top goal on a Priority shows its number, its place in the whole list, even while a filter hides some. `split` is how many are above the cut line.
  const numbered = useMemo(() => [...data.funded, ...data.backlog].flatMap((p) => p.goals.map((g) => g.id)), [data]);
  // The numbered goals above the cut line (SPEC.md §6.3); the rest show under Backlog.
  const split = data.funded.flatMap((p) => p.goals).length;
  const arrange = filtering
    ? undefined
    : {
        may: (g: { owner: { id: string } }) => g.owner.id === data.me.id || data.goalieOwner,
        // A goal takes a number only for an actor who may rank the list's Priorities (SPEC.md §6.3).
        rank: data.mayRank,
        save: async (goal: string, spot: Spot, reason: string) => {
          // A number, or a numbered goal leaving the list for a ranker, is one batch over the whole list, so the numbers close up and an emptied Priority retires.
          const lists = [...data.funded, ...data.backlog];
          if (spot.kind === "at" || (data.mayRank && numbered.includes(goal))) {
            const find = (list: ApiGoal[]): ApiGoal | undefined => list.reduce<ApiGoal | undefined>((hit, g) => hit ?? (g.id === goal ? g : find(g.children)), undefined);
            const moving = find([...lists.flatMap((p) => p.goals), ...(data.unprioritized ?? [])]);
            if (!moving) return "Reload and try again.";
            const { body } = await postCommands(arrangeBatch(lists, moving, spot, split, { org_unit: data.org.id, period: lists[0]?.period ?? quarterOf(data.today) }, reason));
            if (body.ok) {
              reload();
              return undefined;
            }
            return body.error === "invalid" ? body.violations.map((v) => v.message).join(" ") : body.error === "stale" ? "Someone changed the goals after you opened the page. Reload and try again." : body.message;
          }
          // The Home tree holds no versions, so the move reads the goal first and writes on that version.
          const page = await getJson<GoalPageResponse>(`/api/goals/${encodeURIComponent(goal)}`);
          if (page.state !== "ok") return page.state === "refused" ? page.reason : "Try again.";
          const { body } = await postCommands(fieldsBatch(page.data.goal, moveFields(spot), reason));
          if (body.ok) {
            reload();
            return undefined;
          }
          return body.error === "invalid" ? body.violations.map((v) => v.message).join(" ") : body.error === "stale" ? "Someone changed this goal after you opened the page. Reload and try again." : body.message;
        },
      };
  const tree = { funded, backlog, numbered, split, me: data.me, today: data.today, filtering, selected: screen.health, hot, none, arrange };
  const zoomAt = ZOOM_ORDER.indexOf(screen.zoom);
  const zoomStep = (to: number, label: string, sign: string) => {
    const zoom = ZOOM_ORDER[to];
    return (
      <button type="button" className={`gbtn${zoom ? "" : " off"}`} aria-label={label} aria-disabled={!zoom} onClick={() => zoom && change({ zoom })}>
        {sign}
      </button>
    );
  };
  const step = (direction: -1 | 1) =>
    // The Calendar stops at December 9999 (review Q10).
    !(view === "calendar" && direction > 0 && month.later > "9999-12-31") &&
    change({ from: view === "calendar" ? (direction < 0 ? month.earlier : month.later) : moveFrom(range.first, screen.zoom, direction) });
  const today = () => {
    change({ from: undefined });
    setHome((n) => n + 1);
  };
  const tiles = filterTiles(data.tiles, filter);
  const onHealth = (health: Exclude<Health, null> | undefined) => change({ health });
  const board = <TilesBoard tiles={tiles} today={data.today} lit={{ selected: screen.health, hot }} filtering={filtering} />;

  // The Tiles view with the glass skin is drawn as Chelsea drew it: no cards, no toolbar, the tiles on the left and Needs you on the right (SPEC.md §8.2).
  if (GLASS && view === "tiles") {
    return (
      <main className="tilespage">
        <div className="tilesleft">
          <TilesHeader data={data} filter={filter} onHealth={onHealth} onHot={setHot} />
          {board}
          {screen.q && <SearchHits q={screen.q} data={data} tiles={tiles} />}
        </div>
        <NeedsYou />
      </main>
    );
  }

  return (
    <>
      <main>
        <h1>{data.org.name}</h1>
        <Cards data={data} filter={filter} onHealth={(health) => change({ health })} onHot={setHot} />
        {/* On a phone the health counts also sit above Priorities, so the first screen answers how things stand (review X5, X17). */}
        {phone && (
          <div className="phonesum">
            <HealthCounts data={data} filter={filter} onHealth={(health) => change({ health })} onHot={setHot} />
          </div>
        )}
        <section className="card board" data-view={view}>
          {/* One toolbar for every view (rules 25 to 25c, V1, V4). The left cluster never moves; the right cluster is anchored right. */}
          <div className="toolbar">
            <h2>{data.view.name}</h2>
            <span className="tabs" role="group" aria-label="View">
              {(Object.keys(VIEW_LABELS) as View[]).map((v) => (
                <button key={v} type="button" className={`vtab vtab-${v}${view === v ? " on" : ""}`} aria-pressed={view === v} onClick={() => change({ view: v })}>
                  {VIEW_LABELS[v]}
                </button>
              ))}
            </span>
            {/* When one row does not fit, a break puts the search box and the right cluster together on a second row (rule 25b). */}
            <span className="tbreak" aria-hidden="true" />
            {/* With glass, the bottom bar's find field is the search (SPEC.md §8.2). */}
            {!GLASS && search}
            <span className="tright">
              {view === "timeline" && (
                <span className="pgroup zoom">
                  {zoomStep(zoomAt + 1, "Zoom out", "−")}
                  {zoomStep(zoomAt - 1, "Zoom in", "+")}
                </span>
              )}
              {(view === "timeline" || view === "calendar") && (
                <nav className="range" aria-label={view === "calendar" ? "Month" : "Timeline"}>
                  <span className="pgroup">
                    <button type="button" className="gbtn" aria-label="Earlier" onClick={() => step(-1)}>
                      ‹
                    </button>
                    <span className="rangelbl">
                      {sizers.map((t) => (
                        <span key={t} className="sizer" aria-hidden="true">
                          {t}
                        </span>
                      ))}
                      <span className="now">{view === "calendar" ? monthYear(month.month) : rangeLabel(range.first, range.last, data.today)}</span>
                    </span>
                    <button type="button" className="gbtn" aria-label="Later" onClick={() => step(1)}>
                      ›
                    </button>
                  </span>
                  <button type="button" className="btn" onClick={today}>
                    Today
                  </button>
                </nav>
              )}
            </span>
          </div>
          {view === "timeline" && <TimelineView {...tree} window={window} home={home} onRange={setRange} />}
          {view === "list" && <ListView {...tree} columns={data.view.columns} />}
          {view === "calendar" && <CalendarView month={month} today={data.today} none={filtering && !funded.length && !backlog.length} filtering={filtering} selected={screen.health} hot={hot} />}
          {view === "tiles" && (
            <div className="tilesin">
              <div className="tilesleft">{board}</div>
              <NeedsYou />
            </div>
          )}
        </section>
        {screen.q && <SearchHits q={screen.q} data={data} tiles={view === "tiles" ? tiles : undefined} />}
      </main>
    </>
  );
}

/** #71: search reads every goal. The hits Home does not draw, such as a closed goal, are listed under the board. */
function SearchHits({ q, data, tiles }: { q: string; data: PrioritiesResponse; tiles?: ApiTile[] }) {
  const [loaded] = useJson<GoalsResponse>(`/api/goals?q=${encodeURIComponent(q)}`);
  if (loaded.state !== "ok") return null;
  // On Tiles a tile draws its top goals only, so a sub-goal that matches is listed here.
  if (tiles) return <NotInView name="Tiles" hits={notInView(loaded.data.goals, tiles.map((t) => ({ id: t.id, version: 0, rank: 0, title: t.name, period: "", cut_line: false, goals: t.goals.map((g) => ({ ...g, children: [] })) })))} />;
  return <NotInView name={data.view.name} hits={notInView(loaded.data.goals, [...data.funded, ...data.backlog], data.unprioritized ?? [])} />;
}

