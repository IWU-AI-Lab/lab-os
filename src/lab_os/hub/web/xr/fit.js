// A name that must fit a box (issue #607, the Module Buttons): on one line, else on two at the same size;
// only a name that still does not fit gets a smaller size, in steps of 5 %, just enough. No imports, so the
// tests run it with node.

/** The words of `text` on lines no wider than `maxW` (a word wider than that gets its own line). */
export function lineBreak(g, text, maxW) {
  const out = [];
  let cur = "";
  for (const w of String(text || "").split(/\s+/).filter(Boolean)) {
    const t = cur ? `${cur} ${w}` : w;
    if (!cur || g.measureText(t).width <= maxW) cur = t;
    else { out.push(cur); cur = w; }
  }
  if (cur) out.push(cur);
  return out;
}

/** The largest size (from `size` down to `min` × it) at which `text` fits `lines` lines of `maxW`.
 *  `setFont(size)` sets the canvas's font at that size (and its letter spacing). It stays set. */
export function fitSize(g, text, maxW, setFont, size, lines = 2, min = 0.5) {
  for (let k = 1; k >= min - 1e-9; k -= 0.05) {
    const s = size * k;
    setFont(s);
    const ls = lineBreak(g, text, maxW);
    if (ls.length <= lines && ls.every((l) => g.measureText(l).width <= maxW)) return s;
  }
  setFont(size * min);
  return size * min;
}
