// The Raspbot's 3D model in VR and AR (issue #458), drawn as the SO-101s are in Monitor (xr/modules.js →
// HoloArm): a see-through hologram with bright edges on a round floor grid with a scan ring. It moves as the
// real car does: the camera's head turns and tilts (pan_deg, tilt_deg) and the wheels turn while it drives
// (wheel_speeds), from the same status as the Raspbot Control page's 3D view (/web/raspbot-view.js).
import * as THREE from "three";
import { loadRaspbotModel } from "/web/raspbot-model.js";
import { C, GLOW } from "./draw.js";
import { floorGrid } from "./modules.js";

const SIZE = 0.3; // the model's longest side, metres
const WHEELS = ["l1_Joint", "l2_Joint", "r1_Joint", "r2_Joint"];
const SIGNS = [1, 1, -1, -1]; // the URDF turns the right wheels the other way (/web/raspbot-view.js)
const HEAD = new Set(["arm1_Link", "arm2_Link"]); // the camera's head: drawn brighter
const DEG = Math.PI / 180;

export class RaspbotHolo {
  constructor() {
    this.group = new THREE.Group();
    this.grid = floorGrid();
    this.grid.scale.setScalar(0.38);
    this.group.add(this.grid);
    this.turn = new THREE.Group();
    this.turn.rotation.y = -0.65; // three quarters from the front, so the head's turn reads at a glance
    this.group.add(this.turn);
    this.robot = null;
    this.failed = false;
    this.angles = [0, 0, 0, 0];
    this.look = { pan: 0, tilt: 0 };
  }
  async load() {
    if (this.robot || this.loading) return this.loading;
    this.loading = loadRaspbotModel().then(({ object, robot }) => {
      object.traverse((o) => {
        if (!o.isMesh) return;
        let head = false;
        for (let p = o; p; p = p.parent) if (HEAD.has(p.name)) head = true;
        o.material = new THREE.MeshBasicMaterial({ color: new THREE.Color(C.primary), transparent: true, opacity: head ? 0.22 : 0.1, ...GLOW, depthWrite: false });
        o.add(new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 25), new THREE.LineBasicMaterial({ color: new THREE.Color(head ? C.hot : C.primary), transparent: true, opacity: head ? 0.85 : 0.5, ...GLOW, depthWrite: false })));
      });
      // fit: the longest side SIZE metres, standing on the grid, in its middle
      const box = new THREE.Box3().setFromObject(object), size = box.getSize(new THREE.Vector3());
      const s = SIZE / Math.max(size.x, size.y, size.z, 1e-3), mid = box.getCenter(new THREE.Vector3());
      object.scale.setScalar(s);
      object.position.set(-mid.x * s, -box.min.y * s + 0.004, -mid.z * s);
      this.turn.add(object);
      this.robot = robot;
    }).catch(() => { this.failed = true; });
    return this.loading;
  }
  /** Each frame: the head follows the camera's angles; the wheels turn with their speeds. */
  step(dt, now, status) {
    this.grid.userData.step(now);
    if (!this.robot) return;
    const pan = status?.pan_deg ?? 0, tilt = status?.tilt_deg ?? 0;
    // a short glide to the new angle (status comes 5 times a second), like a real servo
    this.look.pan += (pan - this.look.pan) * Math.min(1, dt * 10);
    this.look.tilt += (tilt - this.look.tilt) * Math.min(1, dt * 10);
    this.robot.setJointValue("arm1_Joint", this.look.pan * DEG);
    this.robot.setJointValue("arm2_Joint", this.look.tilt * DEG);
    const speeds = status?.connected && status.wheel_speeds?.length === 4 ? status.wheel_speeds : null;
    if (!speeds) return;
    WHEELS.forEach((joint, i) => {
      this.angles[i] = (this.angles[i] + SIGNS[i] * speeds[i] * Math.PI * 2 * dt) % (Math.PI * 2);
      this.robot.setJointValue(joint, this.angles[i]);
    });
  }
}
