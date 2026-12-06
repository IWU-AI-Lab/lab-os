// The warning near STOP in the headset (issue #627; /web/stop-warning.js has the words): one amber line in a dark box,
// `w` × `h` metres, shown only while there is a warning. Arm Control's status box, the VR hub's windows and Raspbot
// Control in VR each put one beside their STOP.
import * as THREE from "three";
import { theme } from "/web/theme.js";
import { onStopWarning } from "/web/stop-warning.js";

const C = theme.colors || {};
const ACCENT = C.accent || "#ff9a2e";
const FONT = theme.font?.family || "'Chakra Petch', system-ui, sans-serif";

export function stopWarningPlane(w, h) {
  const canvas = document.createElement("canvas");
  canvas.height = 96;
  canvas.width = Math.round((96 * w) / h);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: texture, transparent: true }));
  onStopWarning((text) => {
    mesh.visible = !!text;
    if (!text) return;
    const g = canvas.getContext("2d"), W = canvas.width, H = canvas.height;
    g.clearRect(0, 0, W, H);
    g.globalAlpha = 0.92; g.fillStyle = C.background || "#05080b"; g.fillRect(0, 0, W, H); g.globalAlpha = 1;
    g.strokeStyle = ACCENT; g.lineWidth = 4; g.strokeRect(2, 2, W - 4, H - 4);
    g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = ACCENT;
    let size = H * 0.52; // smaller when the words are long, so nothing is cut
    g.font = `600 ${size}px ${FONT}`;
    size *= Math.min(1, (W - H * 0.5) / g.measureText(text).width);
    g.font = `600 ${size}px ${FONT}`;
    g.fillText(text, W / 2, H / 2);
    texture.needsUpdate = true;
  });
  return mesh;
}
