/**
 * The one brand source (review E4). An organization reskins GOALIE here and in the app's :root tokens.
 * The server writes brandHead() into the sign-in page and into the built index.html at BRAND_SLOT.
 * Host configuration serves the shared chrome at `chrome`.
 */
export const BRAND = { app: "Goalie", mark: "G", chrome: "/_xw/" } as const;

/** The owner setting skin (SPEC.md §12): a set of token values in the app's styles.css. default is the tokens on :root. */
export const SKINS = ["default", "glass"] as const;
export type Skin = (typeof SKINS)[number];

export function isSkin(value: unknown): value is Skin {
  return SKINS.includes(value as Skin);
}

/** The comment in web/index.html that the server replaces with brandHead(). */
export const BRAND_SLOT = "<!--goalie:brand-->";

export function escape(text: string): string {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/**
 * The head tags every page carries: title, icons, the shared chrome, and the brand the app reads from #goalie-brand.
 * A skin other than default sets data-skin on :root before the first paint. The default skin adds nothing.
 */
export function brandHead(skin: Skin = "default"): string {
  const { app, mark, chrome } = BRAND;
  const data = JSON.stringify({ app, mark }).replace(/</g, "\\u003c");
  const skinned = skin === "default" ? "" : `\n<script>document.documentElement.dataset.skin=${JSON.stringify(skin)}</script>`;
  return `<title>${escape(app)}</title>
<link rel="icon" type="image/svg+xml" href="${chrome}brand/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="${chrome}brand/favicon-32.png">
<link rel="stylesheet" href="${chrome}chrome.css">
<script src="${chrome}chrome.js" defer></script>
<meta name="xw-app" content="${escape(app)}">
<script id="goalie-brand" type="application/json">${data}</script>${skinned}`;
}
