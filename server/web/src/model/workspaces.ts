import type { CommandsRequest, CommandsResponse, Workspace } from "../../../src/api.ts";

/**
 * A person's other Workspaces (SPEC.md §8.2, §12) as one batch for POST /api/commands.
 * Version 0 means the person has no user settings row yet, so the batch creates it. The server checks every rule: the app holds no copy of the address rule.
 */
export function workspacesBatch(me: string, version: number, workspaces: Workspace[], check = false): CommandsRequest {
  const command = version === 0 ? { op: "create" as const, kind: "user_settings" as const, id: me, fields: { workspaces } } : { op: "update" as const, kind: "user_settings" as const, id: me, base_version: version, fields: { workspaces } };
  return check ? { commands: [command], check: true } : { commands: [command] };
}

/** The list with one more entry, its name and address trimmed. */
export const withWorkspace = (list: Workspace[], name: string, url: string): Workspace[] => [...list, { name: name.trim(), url: url.trim() }];

/** Why the server refused a save of the list, in its own words. "" when it took it. */
export function workspacesRefusal(body: CommandsResponse): string {
  if (body.ok) return "";
  if (body.error === "invalid") return body.violations.map((v) => v.message).join(" ");
  if (body.error === "stale") return "This list changed in another tab. Reload and try again.";
  return body.message;
}
