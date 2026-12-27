// A card swipe as keys, on a page where a person can type too (issue #785). The lab's USB card reader types the
// card's number like a keyboard, a few ms for each key, then Enter (the start screen's rule: design.html → startKey).
// The first key goes through, because a person can have typed it. The next ones of a fast run wait here: Enter makes
// the run a swipe, and the first key goes away again; with no Enter the page gets the keys that waited.
// The number goes only to `onSwipe`: never store it, log it or show it. No imports, so the tests run it with node.
//
//   swipeKeys({active, onSwipe, insert, undo})   a keydown handler. active(): does something wait for a card now?
//                                                insert(text), undo(first): the page's own way to type and to delete
export const GAP_MS = 50, MIN = 4;
const MODIFIERS = new Set(["Shift", "Control", "Alt", "Meta", "CapsLock", "AltGraph"]);

const editable = () => {
  const el = document.activeElement;
  return el && (el.matches('textarea, input:not([type]), input[type="text"], input[type="search"]')) ? el : null;
};
const typeIt = (text) => { if (editable()) document.execCommand("insertText", false, text); };
const deleteIt = (first) => {
  const el = editable();
  if (el && el.selectionStart === el.selectionEnd && el.value.slice(0, el.selectionEnd).endsWith(first)) document.execCommand("delete");
};

export function swipeKeys({ active, onSwipe, insert = typeIt, undo = deleteIt, now = () => performance.now(), later = setTimeout, cancel = clearTimeout }) {
  let run = null;  // {first, held, bad, n, last, timer}
  const end = () => { const r = run; cancel(r.timer); run = null; return r; };
  const release = () => { const r = end(); if (r.held) insert(r.held); };
  const stop = (e) => { e.preventDefault(); e.stopImmediatePropagation(); };
  return (e) => {
    if (MODIFIERS.has(e.key)) return;  // the reader holds Shift for ?
    if (run && (now() - run.last > GAP_MS || e.repeat || !active())) release();
    if (e.repeat || !active()) return;
    if (e.key === "Enter") {
      if (!run) return;
      if (run.n < MIN) return release();
      stop(e);
      const { first, held } = end(), number = /^;?(\d{4,32})\??$/.exec(first + held);
      undo(first);
      if (number) onSwipe(number[1]);
      return;
    }
    if (e.key.length !== 1 || e.ctrlKey || e.metaKey || e.altKey) { if (run) release(); return; }
    if (run) {
      stop(e);
      run.held += e.key;
      cancel(run.timer);
    } else {
      if (!/[\d;%]/.test(e.key)) return;  // a letter never starts a card's data
      run = { first: e.key, held: "", n: 0 };
    }
    run.n += 1;
    run.last = now();
    run.timer = later(release, GAP_MS + 10);
  };
}
