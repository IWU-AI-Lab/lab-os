// The robot plug-ins that are on add their pages to Robots, after Monitor, and their icons (issue #477).
import { PLUGINS } from "/plugins.js";

const PLUGIN_PAGES = PLUGINS.flatMap((p) => p.pages);

export const PAGE_GROUPS = [
  ["Robots", ["teleop", "monitor", ...PLUGIN_PAGES.map((pg) => pg.id), "ai", "webcam"]],
  ["Cameras", ["cameras"]],
  ["The hub", ["hub", "settings", "wake-word", "diagnostics", "project", "spend", "commits", "devices", "system", "chat", "pages", "remote", "xr", "command"]],
];

// each page's icon: the Command Center and All Pages show the same ones (quick job 160)
export const VIEW_ICON = {
  teleop: "i-hand", diagnostics: "i-test", monitor: "i-screen", ai: "i-chip", cameras: "i-cam", webcam: "i-cam",
  hub: "i-hex", settings: "i-gear", pages: "i-apps", project: "i-next", spend: "i-coin", commits: "i-commit", devices: "i-net",
  system: "i-net", chat: "i-chat", "wake-word": "i-user", remote: "i-touch", xr: "i-headset", command: "i-target",
  ...Object.fromEntries(PLUGIN_PAGES.map((pg) => [pg.id, pg.icon])),
};
// the pages that "All to the Start Screen" leaves open: the ones that drive something (the plug-ins' own too)
export const KEEP_OPEN = new Set(["teleop", "webcam", "ai", "command", ...PLUGIN_PAGES.filter((pg) => pg.keep_open).map((pg) => pg.id)]);
// each group's icon
export const GROUP_ICON = { Robots: "i-arm", Cameras: "i-cam", "The hub": "i-hex", Other: "i-apps" };
