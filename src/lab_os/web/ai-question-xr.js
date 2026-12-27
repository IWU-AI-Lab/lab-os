// The question of an AI in the headset (issue #777; the page's part: /web/ai-question.js): a window in front of you
// with the oldest question, Allow and Don't Allow. The hub's pointer gets {kind: "answer"} on a button, and
// `mesh.userData.press()` presses it.
//   const asks = new QuestionWindow();  scene.add(asks.group);  asks.targets()   the buttons, [] while nothing waits
import * as THREE from "three";
import { ALLOW, DONT_ALLOW, answerQuestion, onQuestions } from "/web/ai-question.js";
import { theme } from "/web/theme.js";

const C = theme.colors || {};
const FONT = theme.font?.family || "'Chakra Petch', system-ui, sans-serif";
const PX = 1000; // canvas pixels per metre

function plane(w, h) {
  const canvas = document.createElement("canvas");
  canvas.width = w * PX;
  canvas.height = h * PX;
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  // over every other window: it is never hidden behind the one that you look at
  const material = new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthTest: false });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), material);
  mesh.renderOrder = 50;
  return { mesh, canvas, texture, g: canvas.getContext("2d") };
}

function frame({ canvas, g }, color, fill) {
  g.clearRect(0, 0, canvas.width, canvas.height);
  g.globalAlpha = 0.95; g.fillStyle = C.surface || "#0b161c"; g.fillRect(0, 0, canvas.width, canvas.height);
  g.globalAlpha = fill; g.fillStyle = color; g.fillRect(0, 0, canvas.width, canvas.height); g.globalAlpha = 1;
  g.strokeStyle = color; g.lineWidth = 4; g.strokeRect(2, 2, canvas.width - 4, canvas.height - 4);
}

/** The words on as many lines as they need, smaller until all of them fit. */
function words(p, text) {
  const { canvas, g } = p, W = canvas.width - 60, H = canvas.height - 40;
  g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = C.text || "#d4eef5";
  for (let size = 46; ; size -= 4) {
    g.font = `600 ${size}px ${FONT}`;
    const lines = [""];
    for (const word of text.split(" ")) {
      const longer = `${lines.at(-1)} ${word}`.trim();
      if (g.measureText(longer).width <= W) lines[lines.length - 1] = longer;
      else lines.push(word);
    }
    if (lines.length * size * 1.25 > H && size > 18) continue;
    lines.forEach((line, i) => g.fillText(line, canvas.width / 2, canvas.height / 2 + (i - (lines.length - 1) / 2) * size * 1.25));
    return;
  }
}

export class QuestionWindow {
  constructor() {
    this.group = new THREE.Group();
    this.group.visible = false;
    this.question = null;
    this.said = "";
    this.text = plane(0.92, 0.3);
    this.group.add(this.text.mesh);
    this.buttons = [[ALLOW, C.ok || "#3ee07f", true], [DONT_ALLOW, C.accent || "#ff9a2e", false]].map(([name, color, allow], i) => {
      const p = plane(0.45, 0.11);
      p.mesh.position.set((i ? 1 : -1) * 0.235, -0.215, 0.002);
      p.mesh.userData.hit = { hit: () => ({ kind: "answer" }) };
      p.mesh.userData.press = () => this.answer(allow);
      p.draw = (hover) => {
        if (p.hover === hover) return;
        p.hover = hover;
        frame(p, color, hover ? 0.5 : 0.2);
        words(p, name);
        p.texture.needsUpdate = true;
      };
      p.draw(false);
      this.group.add(p.mesh);
      return p;
    });
    onQuestions("page", (questions) => this.show(questions[0] || null));
  }
  show(question) {
    if (question?.id !== this.question?.id) this.said = "";
    this.question = question;
    this.group.visible = !!question;
    if (question) this.paint();
  }
  paint() {
    frame(this.text, C.accent || "#ff9a2e", 0);
    words(this.text, `${this.question.text} ${this.said}`.trim());
    this.text.texture.needsUpdate = true;
  }
  async answer(allow) {
    const asked = this.question;
    if (!asked) return;
    const why = await answerQuestion(asked.id, allow);
    if (this.question?.id !== asked.id || !why) return;
    this.said = why;
    this.paint();
  }
  targets() { return this.group.visible ? this.buttons.map((p) => p.mesh) : []; }
  /** Each frame: the button that a pointer is on lights up. */
  step(hits) { for (const p of this.buttons) p.draw(hits.some((h) => h.obj === p.mesh)); }
}
