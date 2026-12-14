/** The app's pages and their paths. The server answers index.html for every path that is not the API or an asset, so the app routes in the browser. */

export type Route = { page: "home" } | { page: "goal"; key: string } | { page: "new"; parent?: string } | { page: "work"; owner?: string } | { page: "workitem"; key: string } | { page: "github" } | { page: "mine" } | { page: "workspaces" };

/** The page for a path. A goal key is written upper case. A path the app does not know opens Home. */
export function parseRoute(pathname: string, search = ""): Route {
  const parts = pathname.split("/").filter(Boolean);
  if (parts[0] === "github" && parts.length === 1) return { page: "github" };
  if (parts[0] === "my-goals" && parts.length === 1) return { page: "mine" };
  if (parts[0] === "workspaces" && parts.length === 1) return { page: "workspaces" };
  if (parts[0] === "work" && parts.length === 1) {
    const owner = new URLSearchParams(search).get("owner");
    return owner ? { page: "work", owner } : { page: "work" };
  }
  if (parts[0] === "work" && parts.length === 2) return { page: "workitem", key: decodeURIComponent(parts[1]).toUpperCase() };
  if (parts[0] !== "goals" || parts.length !== 2) return { page: "home" };
  if (parts[1] === "new") {
    const parent = new URLSearchParams(search).get("parent")?.toUpperCase();
    return parent ? { page: "new", parent } : { page: "new" };
  }
  return { page: "goal", key: decodeURIComponent(parts[1]).toUpperCase() };
}

export const goalPath = (key: string) => `/goals/${encodeURIComponent(key)}`;

export const newGoalPath = (parent?: string) => (parent ? `/goals/new?parent=${encodeURIComponent(parent)}` : "/goals/new");

/** The back link to Home keeps the view's query: its filter, search, zoom, window, and view (rule G1). */
export const backPath = (homeSearch: string) => `/${homeSearch}`;

/** The work page: every queue, or one owner's (plan F6). */
export const workPath = (owner?: string) => (owner ? `/work?owner=${encodeURIComponent(owner)}` : "/work");

/** W8: one work item's page. */
export const workItemPath = (key: string) => `/work/${encodeURIComponent(key)}`;

/** The My goals view (SPEC.md §8.2): every open goal the signed-in actor owns. */
export const MY_GOALS_PATH = "/my-goals";

/** The signed-in person's list of other Workspaces (SPEC.md §8.2). */
export const WORKSPACES_PATH = "/workspaces";
