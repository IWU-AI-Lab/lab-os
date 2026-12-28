// The message with Reload at the top of the Core (issue #815): calm, over the Core, and only Reload can be pressed.
// The words: xr/reload.js. When it shows: HubView.step (xr/hub.js).
import * as THREE from "three";
import { C, CanvasPlane, FONT, rgba, spaced } from "./draw.js";
import { wrap } from "./panels.js";
import { cutRect } from "./way.js";

const PX = 1400;

export class ReloadNote {
  constructor() {
    this.group = new THREE.Group();
    this.words = new CanvasPlane(0.96, 0.15, PX);
    this.button = new CanvasPlane(0.34, 0.085, PX);
    this.button.mesh.position.set(0, -0.127, 0.002);
    this.button.mesh.userData.hit = { hit: () => ({ kind: "reload" }) };
    // the Core is nearer than the panels: the message is drawn over it, as on the screen
    for (const p of [this.words, this.button]) { p.mat.depthTest = false; p.mesh.renderOrder = 5; this.group.add(p.mesh); }
    this.group.visible = false;
  }
  /** `text`: "" hides it. */
  show(text, opacity, hover) {
    this.group.visible = !!text;
    if (!text) return;
    this.words.opacity = this.button.opacity = opacity;
    this.words.paint((g, w, h) => {
      cutRect(g, 2, 2, w - 4, h - 4, h * 0.16);
      g.fillStyle = rgba(C.bg, 0.9); g.fill();
      g.strokeStyle = rgba(C.primary, 0.4); g.lineWidth = 2; g.stroke();
      const size = h * 0.25;
      g.font = `500 ${size}px ${FONT.ui}`; g.fillStyle = C.text; g.textAlign = "center"; g.textBaseline = "middle";
      const lines = wrap(g, text, w - h * 0.5);
      lines.forEach((line, i) => g.fillText(line, w / 2, h / 2 + (i - (lines.length - 1) / 2) * size * 1.35));
    }, text);
    this.button.paint((g, w, h) => {
      cutRect(g, 2, 2, w - 4, h - 4, h * 0.22);
      g.fillStyle = rgba(C.bg, 0.92); g.fill();
      if (hover) { g.fillStyle = rgba(C.primary, 0.22); g.fill(); }
      g.strokeStyle = hover ? C.primary : rgba(C.primary, 0.7); g.lineWidth = 3; g.stroke();
      g.font = `600 ${h * 0.42}px ${FONT.ui}`; spaced(g, 0.06);
      g.fillStyle = hover ? C.hot : C.text; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText("Reload", w / 2, h / 2);
    }, hover);
  }
}
