// Add model.object to a Three.js scene. Set angles in radians on model.robot.
import * as THREE from "three";
import { loadRobotUrdf, queueModelLoad, zUp } from "/web/robot-urdf.js";
import { color } from "/web/theme.js";

const RASPBOT_URDF = "/models/raspbot/Raspbot-V2.urdf";
const WHEEL_LINKS = new Set(["l1_Link", "l2__Link", "r1_Link", "r2_Link"]);
// The wheel joints in the order of wheel_speeds (front left, back left, front right, back right).
export const WHEEL_JOINTS = ["l1_Joint", "l2_Joint", "r1_Joint", "r2_Joint"];
// +1 turns a wheel forward: the URDF's right wheels turn about -Y, the left ones about +Y.
export const WHEEL_SIGNS = [1, 1, -1, -1];
// Wheel turns per second at a speed of 1.0 (the program's SPEED_CAP, 120 of 255). An estimate:
// one turn per second looked slower than the real wheels (issue #460). Lab step RB.4 checks it.
export const WHEEL_TURNS_AT_CAP = 1.5;

export function loadRaspbotModel() {
  return queueModelLoad(async () => {
    const robot = await loadRobotUrdf(RASPBOT_URDF);
    const body = new THREE.MeshStandardMaterial({ color: color("raspbot3d.body"), roughness: 0.7 });
    const wheel = new THREE.MeshStandardMaterial({ color: color("raspbot3d.wheel"), roughness: 0.7 });
    for (const [name, link] of Object.entries(robot.links)) {
      const material = WHEEL_LINKS.has(name) ? wheel : body;
      for (const visual of link.children.filter((child) => child.isURDFVisual)) {
        visual.traverse((object) => {
          if (object.isMesh) object.material = material;
        });
      }
    }
    return { object: zUp(robot), robot };
  });
}

/** The plug-in's model loader (issue #477): the System Map and the other 3D views call it. */
export const loadModel = () => loadRaspbotModel();
