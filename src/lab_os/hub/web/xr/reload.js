// Does this page need a reload (issue #815)? The VR hub never reloads by itself for this: a reload ends VR or AR.
//   const page = new LoadedPage(theme);     what the page loaded
//   page.heard(status);                     each answer of /api/status, also when nobody is in VR yet
//   page.otherVenue(status) → read /theme.json, then page.tookVenue(status, theme)
//   page.message                            the words beside Reload, or ""
// No imports, so node can run it (tests/test_xr_reload.py).
export const STARTED_AGAIN = "lab-os started again and may be newer. Reload when you are ready, then enter again.";
export const OTHER_LOOK = "This venue has another look. Reload when you are ready, then enter again.";

// what the page reads from the theme only when it loads
const LOOK = ["colors", "font", "clock", "quality", "startup", "assistant"];
/** The same values, in any order of the keys. */
function same(a, b) {
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return a === b;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((k) => k in b && same(a[k], b[k]));
}
export const sameLook = (a, b) => LOOK.every((k) => same(a?.[k], b?.[k]));

export class LoadedPage {
  constructor(theme) {
    this.theme = theme;
    this.startId = null; // the brain that answered first after this page loaded
    this.startedAgain = false; // another one answered since: true until the reload
    this.venue = null; // the venue whose look was compared last ("": the normal values)
    this.otherLook = false;
  }
  heard(st) {
    this.startId ??= st.start_id;
    if (st.start_id !== this.startId) this.startedAgain = true;
    this.venue ??= st.venue || "";
  }
  otherVenue(st) { return (st.venue || "") !== this.venue; }
  tookVenue(st, theme) { this.venue = st.venue || ""; this.otherLook = !sameLook(this.theme, theme); }
  get message() { return this.startedAgain ? STARTED_AGAIN : this.otherLook ? OTHER_LOOK : ""; }
}
