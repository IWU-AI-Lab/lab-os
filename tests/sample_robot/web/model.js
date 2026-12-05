// The sample robot's 3D model: a box (tests/sample_robot, docs/dev/add-a-robot.md).
import * as THREE from "three";

export async function loadModel() {
  const object = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.1, 0.15), new THREE.MeshStandardMaterial());
  return { object, setJoints() { return { unknown: [], outOfRange: [] }; } };
}
