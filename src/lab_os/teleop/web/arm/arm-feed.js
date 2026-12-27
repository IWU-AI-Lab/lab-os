// What an arm driver has been told, tracked from a link's status / arm_* messages (docs/dev/protocol.md).
// Shared by every view of the arm (desktop 3D panel, XR ghost arm) so they always agree:
//   joints       angles of the latest arm_command (unclamped), or the driver's state before any
//   lastCommand  that arm_command message (has seq, speed_scale, driver_joints), or null
//   frozen       arm_stop sent and not resumed
//   status       latest status message (clutch, speed, arm.model, ...), or null
//
// Several arms (status.arms: every open arm, each with its `hand`; issue #784): one feed for each arm. The "right"
// feed is the right hand's arm (status.arm), the "left" feed the left hand's one. Each takes only the arm_* messages
// whose `device` is its arm. The left feed's `status` is the status as one arm would have it (its own
// joints, limits, frozen, clutch, arm), and null while no arm is chosen for the left hand.
//
// The Monitor shows every arm, also one that no hand drives: a feed for a number (0, 1, 2, …) is the arm at that
// place: the right hand's, the left hand's, then the others. With a kind (/monitor/so101, /monitor/xarm; quick job
// 147), only the arms of that kind count ("right" is then the first one, "left" the second); null when there is none.
// Imports only kinds.js (no imports), so tests run it with node.
import { kindOf } from "./kinds.js";

export class ArmFeed {
  /** @param {"right"|"left"|number} side @param {string|null} kind */
  constructor(link, side = "right", kind = null) {
    this.side = side;
    this.kind = kind;
    this.joints = {};
    this.lastCommand = null;
    this.frozen = false;
    this.status = null;
    this.armId = null; // "name/model" of the connected arm; a change (or a reconnect) starts over
    this.heard = false; // a status came: a null status now means "no such arm", not "connecting"
    this._listeners = [];
    // A reconnect may be a restarted server with another arm: forget the old arm's commands.
    link.on("open", () => this._forget());
    link.on("status", (raw) => {
      const s = armView(raw, side, kind);
      const first = !this.heard;
      this.heard = true;
      const id = s ? `${s.arm?.name}/${s.arm?.model}` : null;
      if (id !== this.armId) {
        this._forget();
        this.armId = id;
        this.status = s;
        this._emit("arm");
      }
      this.status = s;
      if (!s) {
        if (first) this._emit("status"); // the page can say there is no such arm
        return;
      }
      this.frozen = s.frozen;
      if (!this.lastCommand) {
        this.lastCommand = s.last_command;
        this.joints = s.last_command ? s.last_command.joints : s.joints;
      }
      this._emit("status");
    });
    link.on("arm_command", (m) => {
      if (!this._mine(m)) return;
      this.lastCommand = m;
      this.joints = m.joints;
      this._emit("command");
    });
    link.on("arm_stop", (m) => {
      if (!this._mine(m)) return;
      this.frozen = true;
      this._emit("stop");
    });
    link.on("arm_resume", (m) => {
      if (!this._mine(m)) return;
      this.frozen = false;
      this._emit("resume");
    });
  }

  /** A message for this feed's arm: its `device` is the arm's name (known from the status). */
  _mine(m) {
    return !!this.status && m.device === this.status.arm?.name;
  }

  _forget() {
    this.lastCommand = null;
    this.joints = {};
    this.armId = null;
  }

  /** Frozen, but the arm didn't take the stop command: it may still move (issue #623). */
  get stopFailed() {
    return this.frozen && !!this.status?.stop_failed;
  }

  /** The 3D model kind the brain says this arm is ("so101", "xarm1s", ...). */
  get modelKind() {
    return this.status?.arm?.model;
  }

  /** fn(feed, why) on every change; why = "arm" (another arm connected, or none) | "status" | "command" | "stop" | "resume". */
  onChange(fn) {
    this._listeners.push(fn);
  }

  _emit(why) {
    for (const fn of this._listeners) fn(this, why);
  }
}

/** The left hand's arm in a status (one of its `arms`), or null. */
export const leftArm = (s) => s?.arms?.find((a) => a.hand === "left") || null;

/** The status as this one of its `arms` would have it alone. */
function viewOf(s, a) {
  if (!a) return null;
  if (a.name === s.arm?.name) return s; // the right hand's arm: the status is its own
  const { name, model, connected, problem, ...own } = a;
  return { ...s, ...own, arm: { name, model, connected, problem }, last_command: null, servos: null };
}

/** The arms of a kind in a status, or all of them: the right hand's, the left hand's, then the others. */
export function armsOf(s, kind = null) {
  const all = s?.arms || (s?.arm ? [s.arm] : []);
  return kind ? all.filter((a) => kindOf(a.model) === kind) : all;
}

/** The status as one arm would have it (see the top): of a hand, or at a place among the arms (of a kind). */
export function armView(raw, side = "right", kind = null) {
  if (!raw) return null;
  if (!kind && side === "right") return raw;
  if (!kind && side === "left") return viewOf(raw, leftArm(raw));
  return viewOf(raw, armsOf(raw, kind)[{ right: 0, left: 1 }[side] ?? side]);
}

const feeds = new Map();

/** One ArmFeed per link, side and kind, so modules on the same page share it. */
export function getArmFeed(link, side = "right", kind = null) {
  if (!feeds.has(link)) feeds.set(link, {});
  const mine = feeds.get(link);
  const key = `${side}/${kind || ""}`;
  if (!mine[key]) mine[key] = new ArmFeed(link, side, kind);
  return mine[key];
}
