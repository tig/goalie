import type { DatabaseSync } from "node:sqlite";
import type { PrioritiesResponse, Workspace } from "./api.ts";
import { read, rootOrgUnit } from "./read.ts";

/**
 * What the top bar reads about Workspaces (SPEC.md §8.2, §12). It rides on GET /api/priorities, the one read the top bar makes on every page.
 * The name is this server's. The list is the signed-in human's own, so no one reads another person's list.
 */
export function workspacesView(db: DatabaseSync, actor: string): Pick<PrioritiesResponse, "workspaceName" | "userSettings"> {
  const settings = read(db, "owner_settings", "owner")?.settings as { workspace_name?: unknown } | undefined;
  const root = rootOrgUnit(db);
  const workspaceName = typeof settings?.workspace_name === "string" ? settings.workspace_name : root !== undefined ? String(read(db, "org_unit", root)?.name ?? "") : "";
  if (read(db, "actor", actor)?.kind !== "human") return { workspaceName, userSettings: null };
  const row = read(db, "user_settings", actor);
  return { workspaceName, userSettings: { version: (row?.version as number | undefined) ?? 0, workspaces: (row?.workspaces as Workspace[] | undefined) ?? [] } };
}
