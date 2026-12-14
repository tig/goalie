import { useEffect, useState } from "react";
import type { PrioritiesResponse, Workspace } from "../../src/api.ts";
import { postCommands } from "./data.ts";
import { backPath } from "./model/route.ts";
import { withWorkspace, workspacesBatch, workspacesRefusal } from "./model/workspaces.ts";
import { homeSearch, Link } from "./router.tsx";

/**
 * Workspaces... (SPEC.md §8.2, rule TB5): the signed-in person's list of other GOALIE Workspaces. They add a name and an address, and remove one.
 * The list is theirs alone. The server checks each address; the add row asks it with check: true before Add is on.
 */
export function WorkspacesPage({ data, reload }: { data: PrioritiesResponse; reload: () => void }) {
  const settings = data.userSettings;
  return (
    <main className="workspacespage">
      <h1>Workspaces</h1>
      {settings ? (
        <List me={data.me.id} name={data.workspaceName} version={settings.version} list={settings.workspaces} reload={reload} />
      ) : (
        <p className="note">
          Only a person has a list of Workspaces. Go to <Link to={backPath(homeSearch())}>Home</Link>.
        </p>
      )}
    </main>
  );
}

function List({ me, name, version, list, reload }: { me: string; name: string; version: number; list: Workspace[]; reload: () => void }) {
  const [draftName, setDraftName] = useState("");
  const [draftUrl, setDraftUrl] = useState("");
  // The version a save made. Until the top bar's read brings it back, the list on screen is old, so the page takes no second save.
  const [expected, setExpected] = useState(version);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [checked, setChecked] = useState<{ key: string; reason: string } | undefined>();
  const ready = draftName.trim() !== "" && draftUrl.trim() !== "";
  const key = `${version}\u0000${draftName.trim()}\u0000${draftUrl.trim()}`;
  const busy = saving || version < expected;

  // Ask the server whether the new entry would save, 400 ms after the last change (as New goal does). The app holds no copy of the address rule.
  useEffect(() => {
    if (!ready) return;
    let live = true;
    const timer = setTimeout(() => {
      void postCommands(workspacesBatch(me, version, withWorkspace(list, draftName, draftUrl), true)).then(({ body }) => {
        if (live) setChecked({ key, reason: workspacesRefusal(body) });
      });
    }, 400);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [ready, key, me, version, list, draftName, draftUrl]);
  const refusal = ready && checked?.key === key ? checked.reason : "";
  const addOff = busy || !ready || checked?.key !== key || refusal !== "";

  async function save(next: Workspace[]): Promise<boolean> {
    setSaving(true);
    setError("");
    const { body } = await postCommands(workspacesBatch(me, version, next));
    setSaving(false);
    const reason = workspacesRefusal(body);
    if (reason !== "") {
      setError(reason);
      return false;
    }
    setExpected(version + 1);
    reload();
    return true;
  }
  async function add() {
    if (addOff) return;
    if (await save(withWorkspace(list, draftName, draftUrl))) {
      setDraftName("");
      setDraftUrl("");
    }
  }

  return (
    <section className="card">
      <p className="small">Other GOALIE Workspaces you use. A name opens that Workspace in this tab. On a wider screen, the Workspace name in the top bar opens them too. Only you see this list.</p>
      <div className="lbl">This Workspace</div>
      <p className="wsthis">{name}</p>
      <div className="lbl">Other Workspaces</div>
      {list.length === 0 ? (
        <p className="small">None yet.</p>
      ) : (
        <ul className="wslist">
          {list.map((w) => (
            <li key={w.url} className="wsrow">
              <span className="wsrowtext">
                <a href={w.url}>{w.name}</a>
                <span className="small">{w.url}</span>
              </span>
              <button type="button" className="btn" disabled={busy} onClick={() => void save(list.filter((other) => other.url !== w.url))}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="wsadd"
        onSubmit={(event) => {
          event.preventDefault();
          void add();
        }}
      >
        <label className="field">
          <span className="flabel">Name</span>
          <input value={draftName} aria-label="Name" autoComplete="off" placeholder="Example" maxLength={40} onChange={(event) => setDraftName(event.target.value)} />
        </label>
        <label className="field">
          <span className="flabel">Address</span>
          <input value={draftUrl} aria-label="Address" autoComplete="off" inputMode="url" placeholder="https://goalie.example.com" onChange={(event) => setDraftUrl(event.target.value)} />
        </label>
        <button type="submit" className="btn add" disabled={addOff}>
          Add
        </button>
      </form>
      {(refusal || error) !== "" && <p className="ferror">{refusal || error}</p>}
    </section>
  );
}
