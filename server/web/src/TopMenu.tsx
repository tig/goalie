import { useCallback, useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import type { PrioritiesResponse, Workspace } from "../../src/api.ts";
import { encodeFocus, FEEDBACK_CHROME } from "./model/feedback.ts";
import { WORKSPACES_PATH } from "./model/route.ts";
import { avatarStyle } from "./parts.tsx";
import { Link, useRoute } from "./router.tsx";
import { useDismiss } from "./useScreen.ts";

/**
 * A menu that drops from a button in the top bar (rule TB3). The first item takes focus when it opens. Up and Down move between items.
 * Escape and Tab close it and put focus back on the button. A click outside or on an item closes it.
 */
function TopMenu({ box, button, menu, label, children }: { box: string; button: { className: string; style?: CSSProperties; focus?: string; label?: string; content: ReactNode }; menu: string; label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const holder = useRef<HTMLSpanElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useCallback((reason?: "escape" | "pointer") => {
    // The feedback menu is newer, so its Escape runs after this one. Ignore the key while that menu is open.
    if (reason === "escape" && document.querySelector(`${FEEDBACK_CHROME}[role=menu]`)) return;
    if (reason === "escape") trigger.current?.focus();
    setOpen(false);
  }, []);
  useDismiss(open, [holder], close);
  useEffect(() => {
    if (open) holder.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
  }, [open]);
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Tab") {
      trigger.current?.focus();
      close();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = [...e.currentTarget.querySelectorAll<HTMLElement>("[role=menuitem]")];
    const at = items.indexOf(document.activeElement as HTMLElement);
    items[(at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
  };
  return (
    <span className={box} ref={holder}>
      <button ref={trigger} type="button" className={button.className} style={button.style} data-focus={button.focus} aria-label={button.label} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        {button.content}
      </button>
      {open && (
        <div className={`ctxmenu ${menu}`} role="menu" aria-label={label} onKeyDown={onKeyDown} onClick={(e) => { if ((e.target as HTMLElement).closest("[role=menuitem]")) setOpen(false); }}>
          {children}
        </div>
      )}
    </span>
  );
}

const Chevron = () => (
  <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
    <path d="M2 3.5l3 3 3-3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

const Check = () => (
  <svg className="wscheck" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
    <path d="M2.5 6.5l2.5 2.5 4.5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

/**
 * This Workspace's name, at the left of the top bar (SPEC.md §8.2, rule TB1). With no other Workspace in the person's list it is plain text.
 * With some, it opens a menu: this Workspace first, marked current, then each other one as a plain link that opens in this tab (rule TB2).
 */
export function WorkspaceName({ name, others }: { name: string; others: Workspace[] }) {
  if (others.length === 0) return <span className="org">/ {name}</span>;
  return (
    <span className="org">
      /{" "}
      <TopMenu box="wsbox" button={{ className: "wsbtn", content: <>{name}<Chevron /></> }} menu="wsmenu" label="Workspaces">
        <span role="menuitem" tabIndex={-1} aria-current="true">
          {name}
          <Check />
        </span>
        {others.map((w) => (
          <a key={w.url} role="menuitem" href={w.url} title={w.url}>
            {w.name}
          </a>
        ))}
      </TopMenu>
    </span>
  );
}

/**
 * The signed-in avatar. For every human it opens a menu: Workspaces..., then Github... for the GOALIE owner (rule TB4). An agent keeps the plain avatar.
 */
export function AvatarMenu({ data }: { data: PrioritiesResponse }) {
  const route = useRoute();
  const actor = data.me;
  return (
    <TopMenu box="me" button={{ className: "av", style: avatarStyle(actor.id), focus: encodeFocus({ kind: "actor", id: actor.id, label: actor.name }), label: actor.name, content: actor.name.slice(0, 1) }} menu="usermenu" label={actor.name}>
      {data.userSettings && (
        <Link to={WORKSPACES_PATH} role="menuitem" aria-current={route.page === "workspaces" ? "page" : undefined}>
          Workspaces...
        </Link>
      )}
      {data.goalieOwner && (
        <Link to="/github" role="menuitem" aria-current={route.page === "github" ? "page" : undefined}>
          Github...
        </Link>
      )}
    </TopMenu>
  );
}
