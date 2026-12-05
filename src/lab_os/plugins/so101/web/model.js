// The SO-101's 3D model (issue #477: moved from teleop/web/arm/arm-model.js), from its URDF:
//   loadModel("so101", { style: "mesh" | "stick" })   the follower (models/so101/)
//   loadModel("so101-leader", { style })              the leader: a handle and a trigger in place of the
//                                                      jaw (models/so101/, issue #449)
// "stick" is the light model (issue #608): the same URDF with low-poly meshes (models/so101/assets/light/).
import * as THREE from "three";
import { ArmModel, COLORS, DEG } from "/static/arm/arm-model.js";
import { loadRobotUrdf, queueModelLoad, zUp } from "/web/robot-urdf.js";

const SO101_URDF = "/models/so101/so101_new_calib.urdf";
const SO101_LEADER_URDF = "/models/so101/so101_leader_new_calib.urdf";

async function loadSo101(style, kind = "so101") {
  const url = kind === "so101-leader" ? SO101_LEADER_URDF : SO101_URDF;
  const light = style === "stick";
  const robot = await loadRobotUrdf(url, { light });

  // the light model: a material without the full model's reflections (less work for each pixel)
  const look = () => light
    ? new THREE.MeshLambertMaterial({ color: COLORS.body })
    : new THREE.MeshStandardMaterial({ color: COLORS.body, roughness: 0.7 });
  robot.traverse((o) => {
    if (o.isMesh) o.material = look();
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


export function loadModel(kind, { style } = {}) {
  return queueModelLoad(() => loadSo101(style || "mesh", kind));
}
