// The hub's secure (https) address, for a page opened over plain http (issue #444): the browser gives
// the microphone only to a secure page, so a wake-word screen tells the person to open this address,
// as the Phone Remote does. No imports, so the tests run it with node.

// The same page over https: the brain's https port (GET /api/remote → https_port; 0 = none).
export function secureAddress(loc, port) {
  return port ? `https://${loc.hostname}:${port}${loc.pathname}${loc.search}` : "";
}

// What the hub shows on a wake-word screen over http: the strip's link (label, href), its tooltip, and
// the note.
export function wakeNeedsHttps(address) {
  if (!address) {
    const why = "The wake word needs a secure page. The brain has no secure address now. Start it with --host 0.0.0.0.";
    return { label: "Wake word: no https", title: why, note: why, href: "" };
  }
  return {
    label: "Open the https address",
    href: address,
    title: `The wake word needs the secure address: ${address}. If the browser shows a warning, select Advanced, then Proceed.`,
    note: `The wake word needs the secure address. Open ${address}`,
  };
}
