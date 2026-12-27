// The Robot list of a page that has one robot or several (issue #781): Raspbot Control, Raspbot Monitor, ROS 2 Control.
// The page's address names its robot (?robot=raspbot2), so a bookmark and a reload keep it. Without a name the brain
// chooses: the first one that is connected, else the first (lab_os/plugins/robot_pages.py). With one robot there is no
// list, and the address stays as it is.
//   robotList(label, letGo)   `label`: the page's <label class="robot-list" hidden>. letGo(): let go of every button
//     .url(path)              the path for this page's robot, for its WebSocket and its camera stream
//     .show(robots, name)     the status's "robots" [{name, connected}], and the robot that this page shows
//   withRobot(path, name)     a path with ?robot=
// A change opens the page again with the new robot: the old one is let go first and holds still, no held button, label
// or picture of it stays, and a key that is still down drives nothing (it only repeats: a new press is needed).

export function withRobot(path, name) {
  return name ? `${path}${path.includes("?") ? "&" : "?"}robot=${encodeURIComponent(name)}` : path;
}

/** The page's own address with this robot; its other parts (?device=) stay. */
export function addressOf(name, at = location) {
  const query = new URLSearchParams(at.search);
  query.set("robot", name);
  return `${at.pathname}?${query}${at.hash || ""}`;
}

export function robotList(label, letGo = () => {}) {
  let mine = new URLSearchParams(location.search).get("robot") || "", shown = "";
  const select = document.createElement("select"), word = document.createElement("span");
  word.textContent = "Robot";
  label.replaceChildren(word, select);
  select.addEventListener("change", () => {
    if (!select.value || select.value === mine) return;
    letGo();
    location.replace(addressOf(select.value));
  });
  return {
    url: (path) => withRobot(path, mine),
    show(robots, name) {
      const known = robots.some((r) => r.name === name);
      label.hidden = robots.length < 2 && known;
      if (robots.length > 1 && known && name !== mine) { // the brain chose it: the page stays on it from now on
        mine = name;
        history.replaceState(history.state, "", addressOf(name));
      }
      const names = JSON.stringify([robots.map((r) => r.name), known]);
      const option = (value) => Object.assign(document.createElement("option"), { value, textContent: "Choose a robot" });
      if (names !== shown) { // built once: a list that a person has open stays open
        shown = names;
        select.replaceChildren(...(known ? [] : [option("")]), ...robots.map((r) => option(r.name)));
        select.value = known ? name : "";
      }
      for (const r of robots) {
        const o = [...select.options].find((x) => x.value === r.name), text = r.connected ? r.name : `${r.name} (Not connected)`;
        if (o.textContent !== text) o.textContent = text;
      }
    },
  };
}
