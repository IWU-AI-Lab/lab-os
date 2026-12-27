// A ROS 2 robot's 3D model (issue #478): the URDF that devices.yaml names (ros2: urdf), or a box.
import * as THREE from "three";
import { withRobot } from "/web/robot-list.js";
import { loadRobotUrdf, queueModelLoad, zUp } from "/web/robot-urdf.js";

function box() {
  return new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.1, 0.15), new THREE.MeshStandardMaterial({ roughness: 0.7 }));
}

/** The plug-in's model loader (issue #477): the System Map and the other 3D views call it. `robot`: its name. */
export async function loadModel(_kind, { robot: name = "" } = {}) {
  let urdf = "";
  try {
    urdf = (await (await fetch(withRobot("/api/ros2/status", name))).json()).urdf || "";
  } catch { /* no robot: the box */ }
  if (!urdf) return { object: box() };
  return queueModelLoad(async () => {
    const robot = await loadRobotUrdf(urdf);
    return { object: zUp(robot), robot };
  });
}
