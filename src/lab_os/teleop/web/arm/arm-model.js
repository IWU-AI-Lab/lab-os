// 3D robot models, independent of any page: build one, add `model.object` to any three.js scene
// (the desktop views and the Quest's ghost arm), and call `model.setJoints({...degrees})`.
//
//   loadArmModel("so101", { style: "mesh" | "stick" })   any model a robot plug-in has (issue #477):
//   its script (MODELS in /plugins.js, e.g. src/lab_os/plugins/so101/web/model.js) builds it with
//   the shared parts below (ArmModel, material, stick, ball, addSkeleton).
//
// Joint names are shared across arms (shoulder_pan, shoulder_lift, elbow_flex, wrist_flex,
// wrist_roll, gripper), angles in degrees, exactly as the Python `Arm` driver receives them.
// Models never clamp: a command outside the model's limits is drawn as-is and reported.
import * as THREE from "three";
import { MODEL_CHOICES as CHOICES, MODELS } from "/plugins.js";
import { color } from "/web/theme.js";

export const DEG = Math.PI / 180;
// All colors come from config/theme.yaml (design tokens).
export const COLORS = {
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
export function material(color) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.05 });
}

/** A cylinder from point a to point b (local coordinates of whatever it's added to). */
export function stick(a, b, radius, color) {
  const from = new THREE.Vector3(...a);
  const to = new THREE.Vector3(...b);
  const length = from.distanceTo(to);
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, length, 12), material(color));
  mesh.position.copy(from).add(to).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.clone().sub(from).normalize());
  return mesh;
}

export function ball(radius, color) {
  return new THREE.Mesh(new THREE.SphereGeometry(radius, 16, 12), material(color));
}

/** Stick figure from the URDF's own joint frames, so it matches the mesh model exactly. */
export function addSkeleton(robot) {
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


// ---- Entry point ----------------------------------------------------------------------------
export const MODEL_CHOICES = CHOICES; // every plug-in's arm models: { kind, style, label }

/** A robot's 3D model by its driver's `model` ("so101", "xarm1s", "raspbot"): its plug-in's script. */
export async function loadArmModel(kind, { style } = {}) {
  const url = MODELS[kind];
  if (!url) throw new Error(`no 3D model for arm kind "${kind}"`);
  const m = await import(url);
  return m.loadModel(kind, { style });
}
