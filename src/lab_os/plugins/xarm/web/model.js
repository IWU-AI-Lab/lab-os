// The xArm 1S's 3D model (issue #477: moved from teleop/web/arm/arm-model.js):
//   loadModel("xarm1s", { style: "mesh" | "stick" })   xArm 1S URDF (models/xarm/; issue #473)
import * as THREE from "three";
import { ArmModel, COLORS, DEG, addSkeleton, material, stick } from "/static/arm/arm-model.js";
import { loadRobotUrdf, queueModelLoad, zUp } from "/web/robot-urdf.js";
import { color } from "/web/theme.js";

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

export function loadModel(_kind, { style } = {}) {
  return queueModelLoad(() => loadXarm(style === "stick" ? "stick" : "mesh"));
}
