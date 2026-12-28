// What the headset's teleop status panel says (xr-scene.js draws it; quick job 37): the state and how
// serious it is, the gripper's opening, the speed, and the hint. No imports, so tests run it with node.
//   level: normal (cyan) | following (green) | warning (amber) | held (dim, pause icon) | offline (gray)
//   | problem (red: a STOP that is not confirmed, issue #623, or not sent, issue #751)
// Plain words, no dot separators (docs/design/DESIGN.md → "Don't").

// Two arms at once (one of status.arms has the hand "left"): `left` is the left arm's {state, level}, and `state`
// says "Right …"; the panel draws the left one on the left. Bare hands drive only the right arm.

/** This screen may not drive this arm: none of them, or not this one of the two (issue #777). */
const viewOnly = (s, arm) => s.may_drive === false || (!!s.may_drive_arms && !s.may_drive_arms.includes(arm));

/** The left arm's state (two arms at once), from status.arms. `barred`: this screen drives only the right one. */
function leftText(l, barred) {
  return l.connected === false ? ["Left: Not connected", "offline"]
    : l.stop_failed ? ["Left: STOP not confirmed", "problem"]
    : barred ? ["Left: view only", "warning"]
    : l.stopped ? ["Left stopped", "held"] // a STOP is on (issue #750)
    : l.frozen ? [l.needs_release ? "Left stopped: let go" : "Left stopped", "held"]
    : l.clutch ? [l.one_to_one ? "Left following 1:1" : "Left following", "following"]
    : l.mode === "one_to_one" && l.hand_gap_cm != null && l.hand_gap_cm > l.capture_cm
      ? [`Left: reach the gripper ${Math.round(l.hand_gap_cm)} cm`, "normal"]
      : ["Left holding", "normal"];
}

/** From the teleop status (an ArmFeed): {state, level, gripper (% open or null), speed, hint: [parts],
 * left: {state, level} or null}. `moving`: two arms, Y held (the grips move the 3D arms). `off`: the
 * brain_off message once lab-os was shut down or restarts (quick job 44: the page's cover isn't seen in
 * the headset, so the panel says it). `notSent`: a STOP that the brain did not answer (issues #751, #772):
 * {rows: its words (/web/words.js → STOP_NOT_SENT_ROWS), closable: a press on the panel closes it}. */
export function panelText(feed, noController, source, moving = false, off = null, notSent = null) {
  if (off) {
    return off.restart
      ? { state: "lab-os is restarting", level: "offline", gripper: null, speed: null, hint: ["It comes back by itself"], left: null }
      : { state: "lab-os is off", level: "offline", gripper: null, speed: null, hint: ["The arm was let go", "Start it from its icon"], left: null };
  }
  const one = oneArmText(feed, noController, source);
  if (notSent) {
    delete one.release;
    const [state, how] = notSent.rows;
    return { ...one, state, level: "problem", hint: notSent.closable ? [how, "Press here to close"] : [how], left: null };
  }
  const l = feed?.status?.arms?.find((a) => a.hand === "left");
  if (!l || (noController && !l.stop_failed)) {
    delete one.release;
    return { ...one, left: null };
  }
  const barred = feed.status.may_drive !== false && viewOnly(feed.status, l.name);
  const [state, level] = leftText(l, barred);
  const hands = source === "hands";
  const oneToOne = (feed.status.hand_mode ?? feed.status.mode) === "one_to_one";
  // an arm that waits for its grip to be let go: the hint says it, as with one arm (issue #628)
  const { may_drive: may, control } = feed.status;
  const free = may !== false && control !== "ai" && control !== "other";
  const letGo = one.release || (!hands && free && !barred && l.connected !== false && l.frozen && l.needs_release);
  const hint = one.level === "problem" || level === "problem" ? stopAgain(hands)
    : feed.status.stopped || l.stopped ? stopOn(feed.status.stopped || l.stopped)
    : letGo && !moving ? letGoHint(hands)
    : hands ? ["Two arms: controllers only", "now: right arm", "left pinch = move"]
    : moving ? ["Y held: a grip moves its 3D arm", "the arms hold", "tap Y = in front of you"]
      : oneToOne ? ["1:1: each hand in its ball", "hold grip = move", "Y + grip = move 3D arm", "A or X = stop both"]
        : ["Grip = move its arm", "trigger = gripper", "Y + grip = move 3D arm", "A or X = stop both"];
  const right = one.release ? "Stopped: let go" : one.state;
  const words = feed.status.arm?.connected === false && !noController ? "Right: Not connected"
    : right.startsWith("Reach the gripper: ")
    ? `Right: reach the gripper ${right.slice("Reach the gripper: ".length)}`
    : one.level === "problem" ? `Right: ${right}`
    : `Right ${right.charAt(0).toLowerCase()}${right.slice(1)}`;
  delete one.release;
  return { ...one, state: words, hint, left: { state, level } };
}

/** The hint while a STOP is not confirmed. */
const stopAgain = (hands) => (hands ? ["Press STOP again"] : ["Press A or X again", "or press STOP"]);

/** The hint while a STOP is on: the brain's two sentences, which STOP and which Resume. */
const stopOn = (words) => words.split(/\. ?/).filter(Boolean);

/** The hint while a stopped arm waits for the grip (or the pinch) to be let go. */
const letGoHint = (hands) => (hands ? ["Let go of the pinch", "then pinch again"] : ["Let go of the grip", "then grab again"]);

function oneArmText(feed, noController, source) {
  const s = feed?.status, hands = source === "hands";
  // the arm didn't take the stop command (issue #623): before every other state, whoever drives
  const failed = !!s && s.arm?.connected !== false && feed.frozen && !!s.stop_failed;
  const [state, level] = failed ? ["STOP not confirmed", "problem"]
    : noController ? [hands ? "No right hand" : "No controller", "warning"]
    : !s ? ["Connecting…", "offline"]
    : s.arm?.connected === false ? ["Arm disconnected", "offline"]
    // one page drives at a time (quick jobs 76, 97): this one can't now, so it says who can
    : viewOnly(s, s.arm?.name) ? ["View only", "warning"]
    : s.motion_allowed === false ? ["Robots May Move is off", "warning"] // issue #624
    : s.stopped ? ["Stopped", "held"] // a STOP is on (issue #750)
    : s.control === "ai" ? ["The AI tools have control", "warning"]
    : s.control === "other" ? [s.driver ? `${s.driver} has control` : "Another page has control", "warning"]
    : feed.frozen ? ["Stopped", "held"] // what happened; what to do is the hint (quick job 66)
    : s.clutch && s.one_to_one && s.servos?.hot ? ["1:1 slowed: servos warm", "warning"]
    : s.clutch ? [s.one_to_one ? "Following 1:1" : "Following", "following"]
    : s.mode === "one_to_one" && s.hand_gap_cm != null && s.hand_gap_cm > s.capture_cm
      ? [`Reach the gripper: ${Math.round(s.hand_gap_cm)} cm`, "normal"]
      : ["Holding", "normal"];
  let gripper = null;
  if (s && feed.joints.gripper !== undefined && s.limits?.gripper) {
    const [lo, hi] = s.limits.gripper;
    gripper = Math.round(((feed.joints.gripper - lo) / (hi - lo)) * 100);
  }
  const oneToOne = s?.mode === "one_to_one";
  const speed = !s ? null
    : oneToOne ? { label: "Speed 1:1", value: Math.round(s.one_to_one_deg_per_s), unit: "°/s top" }
    : { label: "Speed", value: Math.round(s.speed_scale * 100), unit: "%" };
  // stopped, and it waits for the grip (or the pinch) to be let go: say what to do (quick job 66; it
  // said "frozen: release grip", which didn't say either)
  const release = !failed && !noController && !!s && s.arm?.connected !== false && feed.frozen && !!s.needs_release;
  const stopped = !failed && !noController && !!s?.stopped && s.arm?.connected !== false && !viewOnly(s, s.arm?.name);
  const taken = !stopped && !noController && !!s && s.arm?.connected !== false && (viewOnly(s, s.arm?.name) || s.motion_allowed === false || s.control === "ai" || s.control === "other");
  const hint = failed ? stopAgain(hands) : stopped ? stopOn(s.stopped) : taken ? viewOnly(s, s.arm?.name) ? ["Driven from the brain's computer", "The Command Center can allow it"] : s.motion_allowed === false ? ["Settings → Robots → Robots May Move"] : ["It must stop first"]
    : release ? letGoHint(hands)
    : oneToOne && !noController
    ? hands ? ["1:1: right wrist in the ball", "left pinch = move"] : ["1:1: hand in the ball", "hold grip = move", "A or X = stop"]
    : hands ? ["Hold left pinch = move", "right pinch = gripper"]
      : noController ? ["Pick up the controllers", "leave: palm up + pinch"]
        : ["Hold grip = move", "trigger = gripper", "A or X = stop"];
  return { state, level, gripper, speed, hint, release: release && !taken && !stopped };
}

