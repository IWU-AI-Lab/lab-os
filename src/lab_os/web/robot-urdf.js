import * as THREE from "three";
import URDFLoader from "/web/vendor/urdf-loader/URDFLoader.js";

// Concurrent loads can share a Three.js request and leave one loading manager unaware of it.
let queue = Promise.resolve();

export function queueModelLoad(load) {
  const next = queue.then(load);
  queue = next.catch(() => {});
  return next;
}

/** `packages`: where `package://<name>/` meshes are ({name: url}), as URDFLoader takes it.
 * `light`: each STL's low-poly copy, in the `light/` folder next to it (scripts/make_light_models.py,
 * issue #608). The URDF and its joints stay the same, so the light model moves as the full one. */
export function loadRobotUrdf(url, { parseVisual = true, packages = "", light = false } = {}) {
  return new Promise((resolve, reject) => {
    const manager = new THREE.LoadingManager();
    const loader = new URDFLoader(manager);
    loader.parseVisual = parseVisual;
    loader.packages = packages;
    if (light) {
      const full = loader.loadMeshCb;
      loader.loadMeshCb = (path, ...rest) => full(path.replace(/\/([^/]+\.stl)$/i, "/light/$1"), ...rest);
    }
    let robot;
    manager.onLoad = () => (robot ? resolve(robot) : reject(new Error(`could not load ${url}`)));
    manager.onError = (failedUrl) => reject(new Error(`could not load ${failedUrl}`));
    loader.load(url, (result) => (robot = result));
  });
}

// URDF is Z-up. The wrapper keeps the robot's joints in their original frames.
export function zUp(object) {
  const group = new THREE.Group();
  object.rotation.x = -Math.PI / 2;
  group.add(object);
  return group;
}
