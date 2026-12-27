// Arm Control's two lists (issue #784): the arm that the Right Hand drives, and the one that the Left Hand drives, or
// None. They show when there is something to choose: two arms or more. The brain keeps the choice
// (lab_os/teleop/arms.py) and checks it: only a screen that may drive the arms, and only while nobody drives.
//   status.choices   [{name, hand: "right" | "left" | "", connected, why}]: `why` = why it can't be chosen now, or ""
//   handOptions(s)   {right: [...], left: [...]}, each {value, label, enabled, on, why}; null: no lists. The headset's
//                    options (hub/web/xr/teleop-options.js) use it too
//   chosenArms(s, hand, name)   the message to the brain for this pick
//   handLists(box, link)        the page's lists, in `box`
// No imports, so the tests run it with node.

export function handOptions(s) {
  const choices = s?.choices || [];
  if (choices.length < 2) return null;
  const free = s.control !== "ai" && s.control !== "other";
  const may = (name) => !s.may_drive_arms || s.may_drive_arms.includes(name);
  const now = (hand) => choices.find((c) => c.hand === hand)?.name || "";
  const list = (hand) => {
    const other = now(hand === "right" ? "left" : "right"), mine = now(hand);
    const mayLeave = !mine || may(mine); // the arm that goes out of this hand counts too
    const arms = choices.map((c) => {
      const why = c.why || (c.name === other ? "It is in the other hand." : !may(c.name) ? "This screen may not drive it." : "");
      return {
        value: c.name, label: c.connected ? c.name : `${c.name} (Not connected)`, on: c.name === mine,
        enabled: c.name === mine || (free && mayLeave && c.connected && !why), why,
      };
    }).filter((o) => o.on || choices.find((c) => c.name === o.value).connected);
    const none = { value: "", label: "None", on: !mine, enabled: !mine || (free && mayLeave), why: "" };
    return hand === "left" ? [none, ...arms] : arms;
  };
  return { right: list("right"), left: list("left") };
}

export function chosenArms(s, hand, name) {
  const now = (h) => (s?.choices || []).find((c) => c.hand === h)?.name || "";
  return { type: "choose_arms", right: now("right"), left: now("left"), [hand]: name };
}

export function handLists(box, link) {
  let status = null, shown = "", refused = "";
  const line = document.createElement("p"), selects = {};
  line.className = "hint";
  line.setAttribute("aria-live", "polite");
  box.replaceChildren();
  for (const [hand, word] of [["right", "Right Hand"], ["left", "Left Hand"]]) {
    const label = document.createElement("label"), select = document.createElement("select"), name = document.createElement("span");
    name.textContent = word;
    label.className = "robot-list";
    label.append(name, select);
    box.append(label);
    selects[hand] = select;
    select.addEventListener("change", () => {
      refused = "";
      select.disabled = true; // until the brain answers: the green arm needs a moment to open
      if (!link.send(chosenArms(status, hand, select.value))) again();
    });
  }
  box.append(line);
  function again() { shown = ""; show(status); }
  function show(s) {
    status = s;
    const lists = handOptions(s);
    box.hidden = !lists;
    if (!lists) return;
    const key = JSON.stringify(lists);
    if (key !== shown) { // built only at a change: a list that a person has open stays open
      shown = key;
      for (const [hand, select] of Object.entries(selects)) {
        select.replaceChildren(...lists[hand].map((o) => Object.assign(document.createElement("option"), { value: o.value, textContent: o.label, disabled: !o.enabled, title: o.why })));
        select.value = lists[hand].find((o) => o.on)?.value ?? "";
        select.disabled = !lists[hand].some((o) => o.enabled && !o.on);
      }
    }
    const reasons = s.choices.filter((c) => c.why).map((c) => `${c.name}: ${c.why}`);
    const text = [refused, ...reasons].filter(Boolean).join(" ");
    if (line.textContent !== text) line.textContent = text;
    line.hidden = !text;
  }
  link.on("status", show);
  link.on("arms_chosen", (m) => { refused = m.ok ? "" : m.message; again(); });
  link.on("close", () => { for (const select of Object.values(selects)) select.disabled = true; shown = ""; });
}
