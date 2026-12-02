// 3D arm models, independent of any page: build one, add `model.object` to any three.js scene
// (the desktop views and the Quest's ghost arm), and call `model.setJoints({...degrees})`.
//
//   loadArmModel("so101", { style: "mesh" | "stick" })   real SO-101 URDF (models/so101/)
//   loadArmModel("so101-leader", { style: "mesh" | "stick" })   the SO-101 leader: a handle and a trigger
//                                                         in place of the jaw (models/so101/, issue #449)
//   loadArmModel("xarm1s", { style: "mesh" | "stick" })  xArm 1S URDF (models/xarm/; issue #473)
//
// Joint names are shared across arms (shoulder_pan, shoulder_lift, elbow_flex, wrist_flex,
// wrist_roll, gripper), angles in degrees, exactly as the Python `Arm` driver receives them.
// Models never clamp: a command outside the model's limits is drawn as-is and reported.
import * as THREE from "three";
import { loadRobotUrdf, queueModelLoad, zUp } from "/web/robot-urdf.js";
import { color } from "/web/theme.js";

const DEG = Math.PI / 180;
const SO101_URDF = "/models/so101/so101_new_calib.urdf";
const SO101_LEADER_URDF = "/models/so101/so101_leader_new_calib.urdf";
// All colors come from config/theme.yaml (design tokens).
const COLORS = {
  body: color("arm3d.body"),
  joint: color("colors.primary"),
  stick: color("arm3d.stick"),
  jaw: color("colors.accent"),
};
const HELD_RING = color("colors.text_dim"); // the "held still" ring around the base (dim, quick job 155)

export class ArmModel {
  /** @param {THREE.Object3D} object  @param {Record<string, {set(deg:number):void, lower:number, upper:number}>} joints */
  constructor(kind, style, object, joints) {
    this.kind = kind;
    this.style = style;
    this.object = object;
    this.joints = joints;
    this.jointNames = Object.keys(joints);
    this._materials = [];
    object.traverse((o) => {
      if (o.isMesh) {
        o.material = o.material.clone(); // own materials, so ghost/tint never leak between models
        o.material.userData.baseOpacity = o.material.opacity;
        this._materials.push(o.material);
      }
    });
  }

  /** Apply joint angles (degrees). Returns {unknown: [...names], outOfRange: [...names]}. */
  setJoints(degrees) {
    const unknown = [];
    const outOfRange = [];
    for (const [name, value] of Object.entries(degrees)) {
      const j = this.joints[name];
      if (!j) {
        unknown.push(name);
        continue;
      }
      j.set(value);
      if (value < j.lower - 0.01 || value > j.upper + 0.01) outOfRange.push(name); // 0.01° slack for float noise
    }
    return { unknown, outOfRange };
  }

  /** Ghost look for overlays: 1 = solid, e.g. 0.35 = see-through. */
  setOpacity(alpha) {
    for (const m of this._materials) {
      m.transparent = alpha < 1;
      m.opacity = m.userData.baseOpacity * alpha;
      m.depthWrite = alpha >= 1;
    }
  }

  /** A line on each sharp edge (AR: the see-through arm stays readable over a bright room; quick job 155).
   * Made once; `hex` null hides them. */
  setEdges(hex, opacity = 0.9) {
    if (!this._edges) {
      this._edges = [];
      const meshes = [];
      this.object.traverse((o) => { if (o.isMesh) meshes.push(o); });
      for (const mesh of meshes) {
        const lines = new THREE.LineSegments(
          new THREE.EdgesGeometry(mesh.geometry, 30),
          new THREE.LineBasicMaterial({ transparent: true, depthWrite: false }),
        );
        lines.renderOrder = 2;
        mesh.add(lines);
        this._edges.push(lines);
      }
    }
    for (const lines of this._edges) {
      lines.visible = hex != null;
      if (hex != null) { lines.material.color.set(hex); lines.material.opacity = opacity; }
    }
  }

  /** Tint the whole arm; null = normal colors. */
  setTint(hex) {
    for (const m of this._materials) if (m.emissive) m.emissive.setHex(hex ?? 0x000000);
  }

  /** Held still (the brain froze it): the body keeps its steel, and a ring in the dim text colour lies on the floor
   * around the base (docs/design/DESIGN.md → "Held"; quick job 153: a rust tint made the arm salmon pink). */
  setHeld(on) {
    if (!this._heldRing) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(0.075, 0.085, 48),
        new THREE.MeshBasicMaterial({ color: HELD_RING, transparent: true, opacity: 0.85, side: THREE.DoubleSide, depthWrite: false }),
      );
      ring.rotation.x = -Math.PI / 2; // flat on the floor: the scenes are y-up
      ring.position.y = 0.002;
      ring.renderOrder = 1;
      this._heldRing = ring;
    }
    if (on && !this._heldRing.parent) this.object.add(this._heldRing);
    else if (!on && this._heldRing.parent) this.object.remove(this._heldRing);
  }
}

// ---- Shared helpers --------------------------------------------------------------------
function material(color) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.05 });
}

/** A cylinder from point a to point b (local coordinates of whatever it's added to). */
function stick(a, b, radius, color) {
  const from = new THREE.Vector3(...a);
  const to = new THREE.Vector3(...b);
  const length = from.distanceTo(to);
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, length, 12), material(color));
  mesh.position.copy(from).add(to).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.clone().sub(from).normalize());
  return mesh;
}

function ball(radius, color) {
  return new THREE.Mesh(new THREE.SphereGeometry(radius, 16, 12), material(color));
}

// ---- SO-101 from its URDF -----------------------------------------------------------------
async function loadSo101(style, kind = "so101") {
  const url = kind === "so101-leader" ? SO101_LEADER_URDF : SO101_URDF;
  const robot = await loadRobotUrdf(url, { parseVisual: style === "mesh" });

  if (style === "stick") addSkeleton(robot);
  robot.traverse((o) => {
    if (o.isMesh && style === "mesh") o.material = new THREE.MeshStandardMaterial({ color: COLORS.body, roughness: 0.7 });
  });

  const joints = {};
  for (const [name, j] of Object.entries(robot.joints)) {
    if (j.jointType === "fixed") continue;
    j.ignoreLimits = true; // draw exactly what was commanded, even outside the limits
    joints[name] = {
      set: (deg) => robot.setJointValue(name, deg * DEG),
      lower: j.limit.lower / DEG,
      upper: j.limit.upper / DEG,
    };
  }
  return new ArmModel(kind, style, zUp(robot), joints);
}

/** Stick figure from the URDF's own joint frames, so it matches the mesh model exactly. */
function addSkeleton(robot) {
  robot.updateMatrixWorld(true);
  for (const link of Object.values(robot.links)) {
    for (const child of link.children) {
      if (!child.isURDFJoint) continue;
      link.add(stick([0, 0, 0], child.position.toArray(), 0.006, COLORS.stick));
      if (child.jointType !== "fixed") child.add(ball(0.011, COLORS.joint));
    }
  }
  // The moving jaw is a leaf link: draw it toward the fixed fingertip (as seen with all joints at 0).
  const jaw = robot.links.moving_jaw_so101_v1_link;
  const tip = robot.links.gripper_frame_link;
  if (jaw && tip) {
    const tipInJaw = jaw.worldToLocal(tip.getWorldPosition(new THREE.Vector3()));
    jaw.add(stick([0, 0, 0], tipInJaw.toArray(), 0.005, COLORS.jaw));
  }
  (robot.links.base_link || robot.links.xarm_base_link).add(new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.01, 32), material(COLORS.stick)).rotateX(Math.PI / 2));
}

// ---- xArm 1S from its URDF ------------------------------------------------------------------
// models/xarm/xarm.urdf (daira-ai/xArm_Lewansoul_ROS, GPL-2.0; issue #473): the base and servos 6 to 2,
// upright at all-zero, the meshes from a GrabCAD model. The URDF's arm bends in its y-z plane and faces
// +y (the base's long side), so the model turns -90° about z and faces +x, like the SO-101's views.
// lab-os's joints, with the same directions as before (+pan to the arm's right; +lift, +elbow and
// +wrist_flex forward and down): [the URDF's joint, sign, zero offset in degrees]. Checked against the
// boxes model (docs/archive/xarm-primitive-model-2026-11-30/) by tests/test_xarm_model.py.
// The URDF has no gripper (servo 1): the gripper and its fingers are boxes on the wrist's servo horn,
// as in the boxes model. Limits: the URDF's; gripper 0 = closed, 90 = open.
const XARM_URDF = "/models/xarm/xarm.urdf";
const XARM_PACKAGES = { xarm_description: "/models/xarm" };
const XARM_JOINTS = {
  shoulder_pan: ["xarm_6_joint", -1, 0],
  shoulder_lift: ["xarm_5_joint", -1, 0],
  elbow_flex: ["xarm_4_joint", -1, 0],
  wrist_flex: ["xarm_3_joint", -1, 0],
  wrist_roll: ["xarm_2_joint", 1, 0],
};
const XARM_COLORS = Object.fromEntries(["metal", "servo", "plate"].map((part) => [part, color(`arm3d.xarm.${part}`)]));
// each link's colour: the base plate, the servo parts dark, the arm's brackets light (all from theme.yaml)
const XARM_LINK_COLORS = {
  xarm_base_link: "plate", xarm_6_link: "servo", xarm_5_link: "metal", xarm_4_link: "metal", xarm_3_link: "metal", xarm_2_link: "servo",
};
const GRIP = { rollToPivot: 0.05, finger: 0.07, pivotY: 0.012, maxOpenDeg: 35 }; // the boxes model's gripper

/** A box from point a to point b (like stick(), but square-ish in section). */
function beam(a, b, w, d, color) {
  const from = new THREE.Vector3(...a);
  const to = new THREE.Vector3(...b);
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, from.distanceTo(to), d), material(color));
  mesh.position.copy(from).add(to).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.clone().sub(from).normalize());
  return mesh;
}

function box(size, color, pos) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(...size), material(color));
  m.position.set(...pos);
  return m;
}

function zCylinder(r, h, color, pos) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 28), material(color));
  m.rotation.x = Math.PI / 2;
  m.position.set(...pos);
  return m;
}

/** The gripper on the roll joint's frame (z along the arm, +x the arm's front, fingers in ±y), from the
 * boxes model. Returns the two finger frames (they turn about x). */
function addGripper(roll, stickMode) {
  const C = XARM_COLORS;
  const fingers = [1, -1].map((side) => {
    const g = new THREE.Group();
    g.position.set(0, side * GRIP.pivotY, GRIP.rollToPivot);
    roll.add(g);
    return g;
  });
  // the finger's outline: out and up, then the tip curls back in, like the claw
  const fingerPts = (side) => [[0, 0, 0], [0, side * 0.014, 0.045], [0, side * -0.01, GRIP.finger]];
  if (stickMode) {
    roll.add(stick([0, -GRIP.pivotY, GRIP.rollToPivot], [0, GRIP.pivotY, GRIP.rollToPivot], 0.004, COLORS.stick));
    roll.add(stick([0, 0, 0], [0, 0, GRIP.rollToPivot], 0.006, COLORS.stick));
    for (const [i, side] of [1, -1].entries()) {
      const [a, b, c] = fingerPts(side);
      fingers[i].add(stick(a, b, 0.004, COLORS.jaw), stick(b, c, 0.004, COLORS.jaw));
    }
  } else {
    // palm, gear plate, and the gripper servo (servo 1) sticking out the back
    roll.add(box([0.022, 0.056, 0.012], C.metal, [0, 0, 0.012]));
    roll.add(box([0.006, 0.044, 0.04], C.metal, [0.01, 0, 0.034]));
    roll.add(box([0.03, 0.02, 0.04], C.servo, [-0.022, 0, 0.032]));
    for (const [i, side] of [1, -1].entries()) {
      const [a, b, c] = fingerPts(side);
      fingers[i].add(beam(a, b, 0.008, 0.004, C.metal), beam(b, c, 0.008, 0.004, C.metal));
      fingers[i].add(zCylinder(0.006, 0.004, C.servo, [0, 0, 0]).rotateY(Math.PI / 2));
    }
  }
  return fingers;
}

async function loadXarm(style) {
  const stickMode = style === "stick";
  const robot = await loadRobotUrdf(XARM_URDF, { parseVisual: !stickMode, packages: XARM_PACKAGES });
  if (stickMode) addSkeleton(robot);
  else {
    for (const [name, part] of Object.entries(XARM_LINK_COLORS)) {
      const look = new THREE.MeshStandardMaterial({ color: XARM_COLORS[part], roughness: 0.6 });
      for (const visual of robot.links[name]?.children || []) { // the link's own meshes, not the next links
        if (!visual.isURDFJoint) visual.traverse((o) => { if (o.isMesh) o.material = look; });
      }
    }
  }
  // the gripper on the wrist's horn: the roll joint's frame, turned so its front is the arm's (+y here)
  const roll = new THREE.Group();
  roll.rotation.z = Math.PI / 2;
  robot.links.xarm_2_link.add(roll);
  const fingers = addGripper(roll, stickMode);

  const joints = {};
  for (const [name, [urdfName, sign, zero]] of Object.entries(XARM_JOINTS)) {
    const j = robot.joints[urdfName];
    j.ignoreLimits = true; // draw exactly what was commanded, even outside the limits
    const [a, b] = [j.limit.lower / DEG, j.limit.upper / DEG].map((v) => sign * (v - zero));
    joints[name] = { set: (deg) => robot.setJointValue(urdfName, (sign * deg + zero) * DEG), lower: Math.min(a, b), upper: Math.max(a, b) };
  }
  joints.gripper = {
    // both fingers swing out symmetrically: 0 = closed, 90 = fully open
    set: (deg) => {
      const a = (deg / 90) * GRIP.maxOpenDeg * DEG;
      fingers[0].quaternion.setFromAxisAngle(new THREE.Vector3(1, 0, 0), -a); // the +y finger opens toward +y
      fingers[1].quaternion.setFromAxisAngle(new THREE.Vector3(1, 0, 0), a);
    },
    lower: 0,
    upper: 90,
  };
  // face +x like the other arms (the URDF faces +y)
  const facing = new THREE.Group();
  facing.rotation.z = -Math.PI / 2;
  facing.add(robot);
  return new ArmModel("xarm1s", style, zUp(facing), joints);
}

// ---- Entry point ----------------------------------------------------------------------------
export const MODEL_CHOICES = [
  { kind: "so101", style: "mesh", label: "SO-101 (URDF meshes)" },
  { kind: "so101", style: "stick", label: "SO-101 (stick figure)" },
  { kind: "xarm1s", style: "mesh", label: "xArm 1S (URDF meshes)" },
  { kind: "xarm1s", style: "stick", label: "xArm 1S (stick figure)" },
];

export function loadArmModel(kind, { style } = {}) {
  return queueModelLoad(() => {
    if (kind === "so101" || kind === "so101-leader") return loadSo101(style || "mesh", kind);
    if (kind === "xarm1s") return loadXarm(style === "stick" ? "stick" : "mesh");
    throw new Error(`no 3D model for arm kind "${kind}"`);
  });
}
