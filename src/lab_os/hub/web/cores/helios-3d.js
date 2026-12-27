// Helios as an object in three.js, for the 3D System Map and the headset (issue #778). The interface: cores-3d.js.
// The shapes, the shaders and the movements are the hub's (helios.js). A person can walk around it: the plates, the
// rails, the grains and the ribbons are where they are in 3D. The star in the middle turns to the viewer, but its sheet
// of gas keeps its place: from the side it is thin, from above it is round.
// Different from the hub's: no blurred copies of the picture (a headset has no time for them). A soft light around the
// star takes the place of the bloom. The scene has no picture of its own light to add up first, so each point makes its
// final color at once, and `screen` blending adds them: 1 - (1 - a)(1 - b) is the hub's 1 - exp(-light) of the sum.
import * as THREE from "three";
import { Brackets, hear } from "/hub/xr/core.js";
import { COMMON, CONCEPT_R, GAS, GRAINS, LEVELS, Motion, ORBITAL, REACH, RIBBON, SHELL, STAR, STILL_MS, STRIDE, heliosShape } from "./helios.js";

const MARK = "// Helios in 3D\n"; // finds its own shaders among the scene's
const EDGE = 1.6;     // the loose dust ends here (1 = the radius of the shell); the hub's canvas fades it out
const GLOW_R = 1.5;   // the star's square: half its side
const NEAR_PX = 2.8;  // the most a point grows, as on the hub

// the viewer's place. seen(): z = toward the eye from the middle, x = how far beside that line
const EYE = `
uniform mat4 modelViewMatrix,projectionMatrix;
vec4 project(vec3 p){return projectionMatrix*(modelViewMatrix*vec4(p,1.));}
vec3 seen(vec3 p){
 vec3 q=mat3(modelViewMatrix)*p/length(modelViewMatrix[0].xyz),w=normalize(-modelViewMatrix[3].xyz);
 float z=dot(q,w);
 return vec3(length(q-w*z),0.,z);
}
`;
// the light as the hub's last pass shows it: the state's color, then the tone. gain: the rings are a little brighter,
// because they have no bloom of their own
const shine = (gain) => `
uniform float mood;
vec4 shine(vec3 h){
 h*=${gain.toFixed(2)};
 float gray=dot(h,vec3(.2126,.7152,.0722));
 if(mood>1.5)h=gray*vec3(1.5,.36,.3);
 else if(mood>.5)h=vec3(gray*.45);
 return vec4(pow(1.-exp(-h),vec3(.86)),1.);
}
`;
const SHINE = shine(1.5);
// a square that turns to the eye and stays upright; lie: the sheet of gas as the eye sees it (its short axis, how round
// it looks, which way its far side bends). From the front, all of it is the hub's
const STAR_V = `
uniform float side;
out vec2 at;flat out vec4 lie;
void main(){
 int i=gl_VertexID;
 vec2 q=vec2(i==1||i==2||i==4?1.:-1.,i==2||i==4||i==5?1.:-1.);
 vec3 w=normalize(-transpose(mat3(modelViewMatrix))*modelViewMatrix[3].xyz);
 vec3 r=normalize(cross(vec3(0.,1.,0.),w)+vec3(1e-4,0.,0.)),u=cross(w,r);
 float open=.185+.058*sin(spin*.5),a=.19+.12*sin(spin*.32);
 vec3 n=vec3(sqrt(1.-open*open)*vec2(sin(a),cos(a)),open);
 float round=dot(normalize(mix(n,vec3(0.,0.,1.),focus)),w);
 vec2 axis=vec2(dot(n,r),dot(n,u))+vec2(0.,1e-4);
 lie=vec4(normalize(axis),mix(max(abs(dot(n,w)),.05),max(abs(round),.05),focus),clamp(dot(n,w)*10.,-1.,1.));
 at=q*side;
 gl_Position=project(r*at.x+u*at.y);
}`;
// the dark opening: it hides what is behind it
const OPENING = `
in vec2 at;out vec4 color;
void main(){
 float e=shut(length(at));
 color=vec4(0.,0.,0.,1.-(1.-.95*e)*dim(e));
}`;
const LIGHT = `
in vec2 at;flat in vec4 lie;out vec4 color;
uniform float side;
void main(){
 float r=length(at);
 if(r>side)discard;
 float e=shut(r);
 vec2 b=vec2(at.x*lie.y-at.y*lie.x,dot(at,lie.xy))/swell();
 vec3 h=sheet(at,b,lie.z,lie.w);
 // in place of the bloom: warm near the star, blue farther out
 vec3 haze=mix(vec3(.21,.085,.045),vec3(.07,.15,.22),focus)*exp(-r*r*2.4)+vec3(.012,.035,.065)*exp(-pow((r-1.08)*5.,2.));
 h+=glow*born*(vec3(.30,.15,.07)*exp(-r*5.5)+haze*mix(1.,lie.z,focus))*(1.+.5*energy+.6*breath);
 h=star(h*(1.-.95*e),at,r)*dim(e);
 color=shine(h*(1.-smoothstep(side*.6,side,r)));
}`;

const SCREEN = {
  blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcColorFactor,
  // the picture's opacity stays: in AR the light goes over the room (GLOW in xr/draw.js)
  blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
};
const BALL = new THREE.Sphere(new THREE.Vector3(), 2);

let arrays = null; // made once in a page
function shapes() {
  if (arrays) return arrays;
  const { plates, line, dust } = heliosShape(), kept = [];
  for (let i = 0; i < dust.length; i += STRIDE) { // 11 = the layer: 4 is the loose dust
    if (dust[i + 11] < 4 || Math.hypot(dust[i], dust[i + 1], dust[i + 2]) < EDGE) kept.push(...dust.subarray(i, i + STRIDE));
  }
  return (arrays = { plates: new Float32Array(plates), line: new Float32Array(line), dust: new Float32Array(kept) });
}
function shell(data) {
  const g = new THREE.BufferGeometry(), all = new THREE.InterleavedBuffer(data, STRIDE);
  [["position", 3, 0], ["orbit", 4, 3], ["light", 4, 7], ["tag", 2, 11]]
    .forEach(([name, size, at]) => g.setAttribute(name, new THREE.InterleavedBufferAttribute(all, size, at)));
  return g;
}
/** A geometry with no numbers: its shader makes every point from its index. */
function counted(n) {
  const g = new THREE.BufferGeometry();
  g.setDrawRange(0, n);
  return g;
}
function ribbons() {
  const g = new THREE.BufferGeometry(), index = [];
  for (let lane = 0; lane < 30; lane++) for (let i = 0; i < 383; i++) index.push(lane * 384 + i, lane * 384 + i + 1);
  g.setIndex(index);
  return g;
}

export default class Helios3D {
  constructor(unit = 0.005, quality = "full", { fail } = {}) {
    this.look = LEVELS[quality] || LEVELS.full;
    this.fail = fail;
    this.group = new THREE.Group();
    this.state = "idle"; this.loud = 0; this.voiceLoud = null; this.micLevel = null; this.spinBoost = 1;
    this.motion = new Motion();
    this.radius = 264 * SHELL * unit; // the shell, as large beside the hub's box as on the hub
    this.until = 0; this.was = "";
    this.shared = { mood: { value: 0 }, pixel: { value: 1 }, glow: { value: this.look.glow }, reach: { value: REACH } };
    for (const [k, v] of Object.entries(this.motion.uniforms())) this.shared[k] = { value: v };
    const { plates, line, dust } = shapes(), k = this.look;
    this.body = new THREE.Group();
    this.body.scale.setScalar(this.radius);
    this.group.add(this.body);
    this.thin = { value: 1 };
    // in the hub's order: what comes later goes over what came before
    let order = 20;
    const add = (kind, geometry, [v, f], own = {}, look = SCREEN) => {
      const m = new kind(geometry, new THREE.RawShaderMaterial({
        glslVersion: THREE.GLSL3, uniforms: { ...this.shared, ...own }, transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide, ...look,
        vertexShader: `${MARK}precision highp float;\n${COMMON}${EYE}${v}`, fragmentShader: `${MARK}precision highp float;\n${f}`,
      }));
      geometry.boundingSphere = BALL;
      m.renderOrder = order++;
      m.onBeforeRender = (renderer, _scene, camera) => this.seenBy(renderer, camera);
      this.body.add(m);
      return m;
    };
    const orbital = [ORBITAL[0], SHINE + ORBITAL[1]], one = { value: 1 };
    add(THREE.Mesh, shell(plates), orbital, { dots: { value: 0 }, thin: one });
    add(THREE.LineSegments, shell(line), orbital, { dots: { value: 0 }, thin: this.thin });
    add(THREE.Points, shell(dust), orbital, { dots: one, thin: one }).geometry.setDrawRange(0, Math.floor((dust.length / STRIDE) * k.dust));
    add(THREE.LineSegments, ribbons(), [RIBBON[0], SHINE + RIBBON[1]], { thin: this.thin });
    add(THREE.Points, counted(k.grains), [GRAINS[0], SHINE + GRAINS[1]], { gain: { value: Math.pow(84000 / k.grains, 0.6) } });
    add(THREE.Mesh, counted(6), [STAR_V, COMMON + STAR + OPENING], { side: { value: 0.2 } }, {});
    add(THREE.Mesh, counted(6), [STAR_V, `${COMMON}uniform float breath;${shine(1)}${GAS}${STAR}${LIGHT}`], { side: { value: GLOW_R } });
    this.brackets = new Brackets(unit);
    this.group.add(this.brackets.group);
    this.setRingsOn(true);
  }

  /** The sizes in this viewer's picture: a point or a line thinner than a pixel gets dimmer instead (GOTCHAS, #755). */
  seenBy(renderer, camera) {
    this.watch(renderer);
    const far = Math.max(camera.near || 0.01, EYE_AT.setFromMatrixPosition(camera.matrixWorld).distanceTo(MIDDLE.setFromMatrixPosition(this.body.matrixWorld)));
    const size = SCALE.setFromMatrixScale(this.body.matrixWorld).x;
    const px = (size * camera.projectionMatrix.elements[5] * renderer.getCurrentViewport(VIEW).w) / 2 / far / CONCEPT_R;
    this.shared.pixel.value = Math.min(px, NEAR_PX) * far; // a shader divides it by the point's distance
    this.thin.value = Math.min(1, px);
  }
  /** three.js finds an error in a shader only at the first picture. */
  watch(renderer) {
    if (this.watched) return;
    this.watched = true;
    const before = renderer.debug.onShaderError;
    renderer.debug.onShaderError = (gl, program, vertex, fragment) => {
      const log = [gl.getProgramInfoLog(program), gl.getShaderInfoLog(vertex), gl.getShaderInfoLog(fragment)].filter(Boolean).join(" ").trim();
      if (gl.getShaderSource(vertex)?.includes(MARK)) this.fail?.("its graphics program has an error");
      else before?.(gl, program, vertex, fragment);
      console.error(`three.js: a graphics program has an error (${log})`);
    };
  }

  // ---------- the arrival ----------
  setRingsOn(on) {
    if (!on) this.motion.restart();
    else if (!this.motion.age) this.motion.age = 1;
    this.body.visible = on;
  }
  lockRing() { this.body.visible = true; } // the first step starts the arrival; it takes 1.7 s
  lockOn(now) { this.brackets.start(now); }
  ignite() { /* the star lights up during the arrival */ }

  // ---------- each frame ----------
  persona() { /* it keeps its own colors and rings */ }
  face() { /* the star turns to the eye in its shader */ }
  step(dt, now) {
    hear(this, dt, now);
    const still = !!this.look.still, st = this.state, live = st === "speaking" || (st === "listening" && this.micLevel != null);
    if (st !== this.was) { this.was = st; this.until = now + STILL_MS; } // minimal: a change moves for a moment
    const turn = still ? Math.max(0, (this.until - now) / STILL_MS) : 1;
    if (this.body.visible && dt && turn) this.motion.step(dt, turn, st, live ? this.loud : 0, still);
    for (const [k, v] of Object.entries(this.motion.uniforms())) this.shared[k].value = v;
    this.shared.mood.value = st === "error" ? 2 : +(st === "offline");
    this.brackets.step(now);
  }
}
const EYE_AT = new THREE.Vector3(), MIDDLE = new THREE.Vector3(), SCALE = new THREE.Vector3(), VIEW = new THREE.Vector4();
