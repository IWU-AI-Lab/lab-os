// Desktop 3D view: scene, camera, orbit controls, lights, floor grid. Holds one ArmModel for each arm:
// place 0 (the right hand's arm) where it always was, and each next one (the left hand's, then the
// others) LEFT_OFFSET_M further to the left (fixed spots: the desktop doesn't know where the real arms
// stand), on a floor grid that is under all of them.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { drawRes } from "/web/screen.js";
import { color } from "/web/theme.js";

const DEG = Math.PI / 180;
export const LEFT_OFFSET_M = 0.4;

export function createArmView(container, { fromFront = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(drawRes()); // this screen's drawing resolution (Settings → This device, ?res=)
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(color("arm3d.light_sky"), color("arm3d.light_ground"), 2.2));
  const sun = new THREE.DirectionalLight(color("arm3d.sun"), 1.6);
  sun.position.set(0.6, 1.2, 0.8);
  scene.add(sun);
  // the floor grid: 0.6 m under one arm, wider under several (quick job 119), 5 cm cells
  let grid = null;
  function setGrid(places) {
    if (grid && grid.userData.places === places) return;
    if (grid) scene.remove(grid);
    const size = places < 2 ? 0.6 : 0.4 * (places + 1);
    grid = new THREE.GridHelper(size, size / 0.05, color("arm3d.grid_center"), color("arm3d.grid"));
    grid.material.transparent = true;
    grid.material.opacity = 0.6;
    grid.position.z = (-LEFT_OFFSET_M * (places - 1)) / 2; // the middle of the arms
    grid.userData.places = places;
    scene.add(grid);
  }
  setGrid(1);

  const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 10);
  // The arm faces +x. Show the gripper from the front on the SO-101 Monitor.
  camera.position.set(fromFront ? 0.56 : -0.46, 0.44, fromFront ? 0.46 : 0.32);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.1, 0.13, 0);
  controls.enableDamping = true;
  controls.update();
  let dirty = true; // render only when something changed (saves CPU/GPU, keeps the page responsive)
  controls.addEventListener("change", () => (dirty = true));

  function resize() {
    const w = container.clientWidth;
    const h = container.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    dirty = true;
  }
  new ResizeObserver(resize).observe(container);
  resize();

  const models = {}; // place (0, 1, 2, …) → ArmModel
  const places = () => Math.max(1, ...Object.keys(models).map((n) => Number(n) + 1));
  renderer.setAnimationLoop(() => {
    controls.update(); // fires "change" while damping settles
    if (!dirty) return;
    dirty = false;
    renderer.render(scene, camera);
  });

  /** Keep the viewing direction, but frame the models' reach (a sphere around their bases). */
  function frame() {
    const box = new THREE.Box3();
    for (const m of Object.values(models)) box.expandByObject(m.object);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3());
    const reach = Math.max(size.x, size.y, size.z, 0.25);
    const middle = box.getCenter(new THREE.Vector3());
    const target = new THREE.Vector3(0.08, Math.min(size.y, reach) * 0.4, places() > 1 ? middle.z : 0);
    const dir = camera.position.clone().sub(controls.target).normalize();
    const dist = (reach * 0.75) / Math.sin((camera.fov * DEG) / 2);
    controls.target.copy(target);
    camera.position.copy(target).addScaledVector(dir, dist);
    controls.update();
  }

  return {
    scene,
    /** Show `model` for the arm at `place` (0, 1, 2, … from right to left); null removes it. */
    setModel(model, place = 0) {
      const old = models[place];
      // frame again only when an arm type changes or an arm comes or goes, so user orbiting is kept
      const reframe = !old !== !model || (old && model && old.kind !== model.kind);
      if (old) scene.remove(old.object);
      if (model) {
        models[place] = model;
        model.object.position.z = -LEFT_OFFSET_M * place; // the robot's left is −z here
        scene.add(model.object);
      } else delete models[place];
      setGrid(places());
      if (reframe) frame();
      dirty = true;
    },
    /** Call after changing the model (joints, tint, opacity). */
    requestRender() {
      dirty = true;
    },
  };
}
