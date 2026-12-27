// Helios: the Core of docs/design/core-redesign-concept-codex-helios.html on the hub (issue #755). The interface:
// cores.js. The shapes, the shaders and the timing are the concept's: a furnace (a dark opening with a disk of gas),
// etched plates and rails on gimbals, a cloud of light grains in bands, and thin ribbons, drawn with WebGL 2 and a
// bloom. Left out: its projector, robots, text, sounds, pointer, flashes and sky. Different from the concept:
//   - the canvas is see-through, a little larger than the hub's box, and fades out before its edge;
//   - listening lays every ring flat (the concept did it for the outer grains only);
//   - speaking follows the real loudness (the concept had a sine);
//   - one look at every size (the docked Core is about a fifth of the concept's), and four Levels of Detail.
// Its version for the 3D System Map and the headset (helios-3d.js, issue #778) uses the same shapes, shaders and
// movements: what this file exports. A shader calls project(), seen() and shine(), and each version has its own.

const { PI, sin, cos, max, min } = Math, TAU = 2 * PI, rad = PI / 180;
const mix = (a, b, t) => a + (b - a) * t;
export const REACH = 1.9;     // the canvas reaches this far from the middle (1 = the radius of the Core's shell)
export const SHELL = 0.37;    // the shell's radius, as a part of the box's side: the outer rails end inside the box
export const CONCEPT_R = 255; // the shell's radius in pixels that the concept's point sizes are made for

// per Level of Detail: light grains, the part of the dust, the glow's strength and its blur steps, the most pixels
// per CSS pixel, the longest side in pixels, and frames a second. still: it moves only when the state changes
export const LEVELS = {
  maximal: { grains: 84000, dust: 1, glow: 1, blur: 6, ratio: 1.75, side: 1500, fps: 60 },
  full: { grains: 48000, dust: 0.6, glow: 0.75, blur: 6, ratio: 1.25, side: 1100, fps: 60 },
  reduced: { grains: 18000, dust: 0.3, glow: 0.45, blur: 4, ratio: 1, side: 800, fps: 30 },
  minimal: { grains: 9000, dust: 0.15, glow: 0, blur: 0, ratio: 1, side: 700, fps: 60, still: true },
};
export const STILL_MS = 1400; // minimal: how long a change of state moves
const TURN_BACK = 6000;      // the turn goes the other way past this: large angles lose their precision in a shader
const PACE = [[1, 1], [0.75, 1], [0.6, 2], [0.5, 3]]; // a slow screen: a part of the pixels, every n-th frame

const NO_GL = "this browser has no WebGL 2";
/** "" or why this browser cannot show Helios. */
export function whyNot() {
  const g = document.createElement("canvas").getContext("webgl2");
  g?.getExtension("WEBGL_lose_context")?.loseContext();
  return g ? "" : NO_GL;
}

/* ---------- the shaders ---------- */
const QUAD = `out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(2.*uv-1.,0.,1.);}`;
export const COMMON = `
uniform float time,energy,spin,hold,born,pixel,focus,reach,glow;
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
// listening: a turn goes to the nearest flat one (at: the turn when the listening began)
float lay(float a,float at){return mix(a,3.14159265*floor(at/3.14159265+.5),focus);}
float sat(float x){return clamp(x,0.,1.);}
float hash(vec2 x){vec3 p=fract(x.xyx*.1031);p+=dot(p,p.yzx+33.33);return fract((p.x+p.y)*p.z);}
float noise(vec2 p){vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
 return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);}
`;
// the hub's view: straight from the front, on its own canvas. seen(): a point as the viewer sees it (z: toward them);
// shine(): the light as the canvas keeps it (the last pass makes the colors)
const FRONT = `
vec4 project(vec3 p){float d=1.-p.z*.185;return vec4(p.xy/reach,-.18*p.z,d);}
vec3 seen(vec3 p){return p;}
`;
const LINEAR = `
vec4 shine(vec3 h){return vec4(h,1.);}
`;
const DOWN = `in vec2 uv;out vec4 color;
uniform sampler2D tx0;
void main(){
 vec2 d=.72/vec2(textureSize(tx0,0));vec2 k=vec2(d.x,-d.y);
 color=(texture(tx0,uv+d)+texture(tx0,uv-d)+texture(tx0,uv+k)+texture(tx0,uv-k))*.25;
}`;
// the star in the middle, over the light h that is there. shut(): how much of the dark opening covers a place;
// dim(): what is left there while it thinks (the bright star eclipses and shows the dark centre)
export const STAR = `
float shut(float r){
 float pupil=r*(.97+.03*sin(spin*1.55));
 float aperture=(.122+.018*focus)*(.16+.84*smoothstep(.0,.44,born));
 return 1.-smoothstep(aperture*.72,aperture,pupil);
}
float dim(float eclipse){return 1.-.988*smoothstep(.19,.92,energy)*eclipse;}
vec3 star(vec3 h,vec2 p,float r){
 float fire=r*(.98-.16*energy-.16*focus);
 h+=glow*vec3(.12,.64,1.)*born*(.012/(.002+fire*fire))*exp(-9.*fire);
 float a1=atan(p.y,p.x);
 h+=vec3(.03,.57,1.)*smoothstep(.052,.079,fire)*exp(-abs(fire-.088)*88.)*(.72+.4*sin(a1*6.-time*2.))*born;
 h+=vec3(.95,.94,.75)*born*2.8*exp(-38.*fire);
 return h;
}
`;
// the last pass: the light, its bloom, the star in the middle; see-through where there is no light
const FINISH = `in vec2 uv;out vec4 color;
${COMMON}${STAR}
uniform sampler2D tx0,tx1,tx2,tx3,tx4,tx5,tx6;
uniform float weight[6],mood;
void main(){
 vec2 p=(uv*2.-1.)*reach;float r=length(p);
 vec3 src=texture(tx0,uv).rgb;
 vec3 bloom=vec3(0.);
 if(glow>0.)bloom=texture(tx1,uv).rgb*weight[0]+texture(tx2,uv).rgb*weight[1]+texture(tx3,uv).rgb*weight[2]
  +texture(tx4,uv).rgb*weight[3]+texture(tx5,uv).rgb*weight[4]+texture(tx6,uv).rgb*weight[5];
 vec3 h=src+bloom*glow*vec3(.53,.425,.48);
 float eclipse=shut(r);
 h=star(h*(1.-.95*eclipse),p,r)*dim(eclipse);
 vec3 lit=1.-exp(-h);
 lit+=vec3(.10,.18,.29)*smoothstep(.85,4.,h.r)*smoothstep(.12,.82,h.g);
 vec3 c=pow(max(lit,0.),vec3(.86));
 c+=(hash(gl_FragCoord.xy)-.5)*.022*smoothstep(0.,.08,max(c.r,max(c.g,c.b)));
 c*=1.-smoothstep(reach*.78,reach*.98,r);
 float gray=dot(c,vec3(.2126,.7152,.0722));
 if(mood>1.5)c=gray*vec3(1.5,.36,.3);  // error
 else if(mood>.5)c=vec3(gray*.45);     // offline
 c=clamp(c,0.,1.);
 color=vec4(c,max(c.r,max(c.g,c.b)));
}`;
// the furnace: a dark opening, two images of the disk and a tilted sheet of gas. The noise follows the orbit
// sheet(): p from the middle; b: p along the sheet's long and short axis; open: how round the sheet looks (1 = from
// above); arch: which way its far side bends
export const GAS = `
float swell(){return (.97+.03*sin(spin*1.55))*(.16+.84*smoothstep(.0,.44,born));}
float flow(vec2 p){
 float r=length(p),a=atan(p.y,p.x);vec2 u=vec2(cos(a+spin*.6-r*7.),sin(a+spin*.6-r*7.));
 return .51*noise(u*4.+r*15.)+.3*noise(u*7.-r*42.)+.19*noise(u*16.+r*85.);
}
vec3 sheet(vec2 p,vec2 b,float open,float arch){
 vec3 col=vec3(0.);
 float t=spin,r=length(p);
 float growth=smoothstep(.0,.44,born);
 float bright=(.87+.11*sin(t*1.55)+energy*.24)*growth;
 float d=length(b),a=atan(b.y,b.x);
 float h=.122+.018*focus,gap=abs(d-h);
 vec3 gold=mix(vec3(1.,.26,.036),vec3(.14,.64,1.),focus*.88);
 if(d<.9){
  float f=flow(b),c=gap*145.;
  float edge=3./(1.+c*c)+.064/(.018+gap*7.);
  edge*=.24+f*1.33+.27*cos(a-.8);
  float bend=.057*exp(-abs(b.x)*7.)*smoothstep(.01,.13,d)*(1.-focus);
  vec2 q=vec2(b.x,(b.y+arch*bend*.52)/mix(open,1.,focus));
  float w=length(q),gas=flow(q*.86);
  float plume=smoothstep(.098,.157,w)*exp(-w*3.9)*(gas*gas*8.)*(1.-.55*focus);
  float vein=exp(-abs(q.y)*24.)*1.22*exp(-w*4.)*(.5+gas)*(1.-focus);
  float rim=smoothstep(h-.009,h+.009,d);
  float filaments=pow(f,3.)*2.4*exp(-d*3.3)*rim;
  col+=vec3(1.,.56,.16)*edge*(.16+.84*rim);
  col+=gold*(filaments+plume)+vec3(1.,.77,.44)*vein;
  col+=vec3(1.,.78,.36)*2.9*exp(-gap*750.);
  col*=1.-smoothstep(.58,.9,d);
 }
 col+=glow*gold*.006*exp(-r*2.3);
 float flare=exp(-abs(p.y+.016)*490.)+.15*exp(-abs(p.y+.016)*92.);
 col+=glow*vec3(1.,.51,.15)*.22*flare*exp(-abs(p.x)*2.5);
 col+=glow*vec3(.16,.59,1.)*.08*exp(-abs(p.y-.023)*550.)*exp(-abs(p.x)*1.3);
 // blue plasma curls around the opening the other way
 float corona=abs(d-.218-.046*cos(a*3.+spin));
 float fil=flow(rot(-spin*.37)*b*1.9);
 col+=vec3(.03,.68,1.)*pow(fil,3.)*exp(-corona*14.)*4.3;
 return col*(bright*.58);
}
`;
const FURNACE = `in vec2 uv;out vec4 color;
${COMMON}${GAS}
void main(){
 vec2 p=(uv*2.-1.)*reach;
 color=vec4(sheet(p,rot(.19+.12*sin(spin*.32))*p/swell(),.185+.058*sin(spin*.5),1.),1.);
}`;
// each circuit is etched on a curved plate: its own longitude, gimbal, speed and time to arrive
export const ORBITAL = [`
layout(location=0)in vec3 position;
layout(location=1)in vec4 orbit;
layout(location=2)in vec4 light;
layout(location=3)in vec2 tag;
uniform float dots,thin;
out vec3 flux;
void main(){
 vec3 p=position;
 float group=tag.x,s=tag.y;
 float a=orbit.x,b=orbit.y,c=orbit.z,phase=spin*orbit.w;
 float k=smoothstep(.04+.38*s,.91,born);
 float rad=length(p);
 if(group<3.5){
  p.xy=rot(phase+(1.-k)*(s-.52)*8.)*p.xy;
  p.yz=rot(lay(a+sin(spin*.23+c)*.19,a))*p.yz;
  p.xz=rot(lay(b+spin*.074,b+hold*.074))*p.xz;
  p.xy=rot(c)*p.xy;
  p.z*=1.-.94*focus;
  p*=1.+.012*sin(1.5*spin+rad*5.)-focus*.093;
  p*=mix(.08+2.7*step(.5,s),1.,k);
 }else{
  p.xy=rot(phase*.12)*p.xy;
  p.y+=.06*sin(spin*.32+s*100.);
 }
 vec3 view=seen(p);
 float depth=smoothstep(-.9,.93,view.z);
 float intensity=light.x*(.17+depth*1.23);
 if(group<3.5)intensity*=1.+1.7*pow(max(0.,cos(position.z*9.-spin*2.7-rad*17.)),32.);
 float glitter=.7+.3*cos(1.24*spin+s*43.+position.x*4.);
 float wave=smoothstep(.83,1.,cos(atan(p.y,p.x)*2.-spin*1.37-rad*4.+p.z));
 intensity*=glitter+wave*(group>3.5?.1:1.45);
 if(group<3.5){
  intensity*=k*(1.+energy*.54);
  intensity*=mix(.075,1.,smoothstep(.115,.51,length(view.xy)));
  intensity*=.73+.38*sin(p.z*8.+spin*.29)+.26*cos(p.y*14.+spin*.3);
  if(light.x>1.4)intensity*=1.55;
 }else intensity*=(.72+.28*sin(spin+s*97.))*born;
 float hot=light.y;
 vec3 tint=mix(vec3(1.,.16,.009),vec3(1.,.60,.20),sat(hot*hot+.04));
 if(hot<0.||group==3.)tint=mix(vec3(.09,.54,1.),vec3(.59,.9,1.),sat(-hot-.15));
 if(group<3.5){intensity*=.8;tint=mix(tint,vec3(.2,.76,1.),.74*focus);}
 gl_Position=project(p);
 // a point smaller than a pixel, or a line (always one pixel), gets dimmer instead: the same light at every size
 float px=light.z*pixel/gl_Position.w;
 gl_PointSize=max(1.,px);
 flux=tint*intensity*(dots>.5?min(1.,px*px):thin);
}`, `
in vec3 flux;out vec4 color;uniform float dots;
void main(){
 float f=1.;
 if(dots>.5){vec2 q=gl_PointCoord*2.-1.;float d=dot(q,q);f=exp(-4.8*d)+.045*max(0.,1.-d);}
 color=shine(f*flux);
}`];
// the cloud of light grains: nine bands, the outer three flat to the viewer; the outermost follows the voice
export const GRAINS = [`
uniform float breath,speak,gain;
out vec3 light;
void main(){
 float id=float(gl_VertexID);
 vec4 seed=vec4(hash(vec2(id,3.1)),hash(vec2(id,49.5)),hash(vec2(id,7.1)),hash(vec2(id,18.3)));
 float band=floor(seed.x*9.);
 float a=6.283185*seed.y+spin*(.12+.09*mod(band,4.))*sign(band-3.5);
 float limb=seed.z-.5;
 float jitter=(seed.w-.5)*(.015+.11*pow(abs(limb*2.),4.));
 float twist=sin(a*3.+spin*.81+band)*.05*(1.-focus);
 float r=.74+.038*band+jitter;
 float rail=step(5.5,band);
 if(rail>.5)r=1.018+(band-6.)*.086+jitter*.47;
 float ring=step(7.5,band);
 float voice=sin(18.*a+time*3.)*.43+.57*cos(11.*a-time*6.);
 r+=ring*(breath*.11+speak*.05)*voice;
 r*=1.-.113*focus;
 vec3 p=vec3(r*cos(a),r*sin(a),limb*.042+jitter);
 p.z+=twist*(1.-rail)*1.4;
 p.yz=rot(mix(.93+.42*sin(band*1.6+spin*.32),.02,ring)*(1.-focus))*p.yz;
 p.xz=rot((.61*sin(band+spin*.24))*(1.-ring)*(1.-focus))*p.xz;
 p.xy=rot(band*2.4+spin*.046)*p.xy;
 float birth=smoothstep(.06,.84,born);
 p*=1.+(1.-birth)*(.5+seed.z*3.);
 float arc=pow(.5+.5*cos(a*4.-spin*1.72+band*1.8),5.);
 float spark=pow(seed.w,18.);
 float depth=smoothstep(-1.,1.,seen(p).z);
 vec3 ice=vec3(.034,.58,1.),fire=vec3(1.,.39,.055);
 vec3 c=mix(ice,fire,step(2.5,band)*(1.-rail));
 c=mix(c,ice,.87*focus);
 float strength=(.035+.27*arc+.62*spark)*(.26+depth)*(.6+rail*.53);
 strength*=birth*(1.+energy+breath*1.9);
 if(ring>.5)strength*=.79+.53*breath;
 gl_Position=project(p);
 float px=(1.54+spark*2.7+arc*.82)*pixel/gl_Position.w;
 gl_PointSize=max(1.,px);
 light=c*strength*gain*min(1.,px*px);
}`, `
in vec3 light;out vec4 color;
void main(){vec2 q=gl_PointCoord*2.-1.;color=shine(light*exp(-3.6*dot(q,q)));}`];
// thin ribbons of light around the star
export const RIBBON = [`
uniform float breath,speak,thin;
out vec3 flux;
void main(){
 float lane=floor(float(gl_VertexID)/384.);
 float a=mod(float(gl_VertexID),384.)/383.*6.283185;
 float b=mod(lane,10.)/10.,id=floor(lane/10.);
 float swell=sin(3.*a+spin*.79+id*2.1+b*.73);
 float r=.57+.054*id+.077*b+.086*swell;
 float wave=cos(a*2.-spin*1.62+id);
 r*=1.-.11*focus;
 vec3 p=vec3(r*cos(a),r*sin(a),(.047*swell+.03*b)*(1.-focus));
 p.yz=rot((1.14+sin(spin*.24+id)*.32+b*.105)*(1.-focus))*p.yz;
 p.xz=rot(.43*cos(spin*.43+id*2.)*(1.-focus))*p.xz;
 p.xy=rot(id*2.094+spin*.12)*p.xy;
 flux=mix(vec3(.042,.62,1.),vec3(1.,.35,.034),step(1.5,id)*(1.-.8*focus));
 flux*=.073*(.65+.35*cos(b*5.))*(1.+3.6*pow(max(wave,0.),8.))*(1.+speak+breath);
 flux*=smoothstep(.05,.84,born)*(.69+.43*seen(p).z)*thin;
 gl_Position=project(p);
}`, `
in vec3 flux;out vec4 color;
void main(){color=shine(flux);}`];

/* ---------- the plates, the lines and the dust: the concept's own shape (a fixed seed: the same every time) ---------- */
let seed = 470;
function rnd(a = 0, b = 1) { seed = (Math.imul(1664525, seed) + 1013904223) >>> 0; return mix(a, b, seed / 4294967296); }
const SIZES = [3, 4, 4, 2];
export const STRIDE = 13;  // numbers per vertex: position, gimbal, light, layer and seed
// in a mixed order, so that the first part of the dust is a thinner cloud with the same shape
function shuffle(v) {
  const n = v.length / STRIDE, out = new Float32Array(v.length), order = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
  order.forEach((from, to) => { for (let k = 0; k < STRIDE; k++) out[to * STRIDE + k] = v[from * STRIDE + k]; });
  return out;
}
function construct(){
 seed=470;
 const line=[],dust=[],plates=[];let gimbal,layer,s;
 const at=(r,a,z)=>[r*cos(a),r*sin(a),z];
 const put=(arr,p,i,h,size=1)=>arr.push(...p,...gimbal,i,h,size,0,layer,s);
 function path(ps,i,h){for(let j=1;j<ps.length;j++){put(line,ps[j-1],i,h);put(line,ps[j],i,h)}}
 function arc(r,a,w,z,i,h){
  let n=Math.ceil(46*w),ps=[];for(let j=0;j<=n;j++)ps.push(at(r,a+w*j/n,z));path(ps,i,h)
 }
 function tile(r,a,w,z,thick,i,h,lip=0){
  let n=Math.ceil(40*w);
  for(let j=0;j<n;j++){
   let l=a+w*j/n,b=a+w*(j+1)/n;
   let A=at(r,l,z),B=at(r,b,z),C=at(r+thick,b,z+lip),D=at(r+thick,l,z+lip);
   for(let p of [A,B,C,A,C,D])put(plates,p,i,h)
  }
 }
 function circuit(r,a,w,z,h,power){
  let i=rnd(.06,.72)*power,th=rnd(.014,.071);
  arc(r,a,w,z,i,h);
  if(rnd()<.8)tile(r,a,w,z,th,i*rnd(.025,.19),h,rnd(-.022,.022));
  if(rnd()<.72)arc(r+th,a+w*.06,w*.86,z,i*.42,h);
  if(rnd()<.56){
   let j=a+w*rnd(.12,.77);
   path([at(r,j,z),at(r+th*.65,j+.021,z),at(r+th+.033,j+.021,z+.025),at(r+th+.033,a+w,z+.025)],i*.82,h);
   put(dust,at(r+th+.033,a+w,z+.025),i*7,h,rnd(3,9));
  }
  let n=Math.floor(w*r*rnd(25,145));
  for(let j=0;j<n;j++){
   let b=a+j*w/n;
   if(rnd()<.25)continue;
   if(j%7===0)path([at(r,b,z),at(r-th*.68,b,z)],i,h);
   else if(rnd()<.5)tile(r+.004,b,.46*w/n,z,th*rnd(.07,.78),i*rnd(.25,1.3),h);
   else put(dust,at(r+.011,b,z),i*3,h,2.1);
  }
  if(rnd()<.49){
   let b=a+w*.19;
   tile(r,b,w*.22,z,.0065,i*2.5,h);
   put(dust,at(r,b,z),i*6,h,6)
  }
  for(let j=0;j<55*w;j++){
   let b=a+rnd(0,w),p=at(r+rnd(-.016,.025),b,z+rnd(-.026,.026));
   put(dust,p,rnd(.04,1.5)*power,h,rnd(1,3.4));
  }
 }
 // Shells of broken latitudes, with depth between the faces and their traces.
 for(let k=0;k<66;k++){
  layer=1;s=rnd();
  let latitude=rnd(-1.24,1.24),radius=k<31?rnd(.884,1.025):k<51?rnd(.52,.78):rnd(.266,.49);
  let z=radius*sin(latitude),r=radius*cos(latitude);
  let bank=k%5;
  gimbal=[[1.16,.14,-.34,.16],[.45,-.34,.47,-.12],[.88,.86,1.34,.095],[.52,-.83,2.81,-.178],[.17,.14,.65,.225]][bank].slice();
  gimbal[3]*=rnd(.74,1.34);
  let h=rnd()<.084?-rnd(.2,1):rnd(.02,.85);
  for(let n=0;n<(k<31?5:3);n++){
   let a=rnd(0,TAU);
   circuit(r,a,rnd(.073,.67),z,h,rnd(.32,1.1)*(k>50?.67:1));
  }
 }
 // The large rails define the silhouette. Their marks have physical thickness.
 for(let l=0;l<14;l++){
  s=rnd();layer=l>=11?3:2;
  gimbal=[rnd(.18,1.42),rnd(-.7,.7),l*2.399,(l%2?1:-1)*rnd(.052,.21)];
  let r=l<8?rnd(.91,1.068):l<11?rnd(.38,.79):rnd(1.095,1.23),h=l===11||l===12||l===4?-.66:rnd(.28,.9);
  if(l===11)gimbal=[.12,.06,-.2,.048];
  if(l===12)gimbal=[1.34,.1,.19,.09];
  arc(r,0,TAU,0,l>10?.09:.14,h);
  let a=rnd();
  for(let j=0;j<8;j++){
   let w=rnd(.09,.69),i=rnd(.18,1.15)*(l>10?.47:1);
   arc(r,a,w,0,i,h);
   if(j%2===0){
    let thick=rnd(.003,.015);
    tile(r,a,w,0,thick,i*.86,h,.004);
    arc(r+.021,a,w*.9,.024,i*.52,h);
    put(dust,at(r,a,0),i*6,h,rnd(5,12));
   }
   for(let k=0;k<24;k++){
    let p=at(r+rnd(-.005,.005),a+rnd(0,w),rnd(-.012,.012));
    put(dust,p,i*rnd(.4,2.1),h,rnd(1,3));
   }
   a+=PI/4;
  }
  for(let k=0;k<360;k++){
   if((l%3===0||l===11)&&k%(l===11?2:1)===0){
    let b=k*rad;
    path([at(r+.009,b,0),at(r+(k%10?.021:.053),b,0)],k%10?.18:.64,h);
   }
  }
 }
 // Raised blue segments on two outer rails, rotating at different speeds.
 for(let j=0;j<2;j++){
  layer=3;s=.37;
  gimbal=j?[1.34,.1,.19,.09]:[.12,.06,-.2,.048];
  let r=j?1.184:1.143;
  for(let n=0;n<5;n++){
   let a=TAU*n/5;
   arc(r,a,.76,0,.26,-.59);
   tile(r,a,.29,0,.0065,1.23,-.71,.004);
   for(let b=0;b<13;b++)tile(r+.012,a+b*.023,.012,0,.011,.41,-.68);
  }
 }
 // Brass contact pads and traversing banks of tiny independent lamps
 for(let j=0;j<24;j++){
  s=rnd();layer=1;gimbal=[rnd(.17,1.2),rnd(-.8,.8),j*2.4,rnd(-.22,.22)];
  let a=rnd(0,TAU),r=rnd(.66,1.04),h=rnd(.18,.91);
  for(let k=0;k<26;k++){
   if(k%8===7)continue;
   let b=a+k*.014;
   tile(r,b,.008,0,.029,rnd(.09,1.75),h,.042);
   if(k%4===0)put(dust,at(r+.026,b,.04),rnd(.9,3),h,4);
  }
  arc(r-.006,a,.39,0,.37,h);
 }
 // Short radial bundles carry light between shells.
 for(let j=0;j<108;j++){
  layer=2;s=rnd();gimbal=[rnd(-1.4,1.4),rnd(-.7,.7),rnd(0,TAU),rnd(.03,.21)];
  let r=rnd(.32,.89),end=rnd(.95,1.19),h=rnd(.09,.88);
  for(let k=0;k<rnd(1,6);k++){
   let a=.009*k,i=rnd(.049,.3),b=end+rnd(-.06,.07);
   path([at(r,a,0),at(r+.07,a,0),at(r+.122,a+.048,.02),at(b,a+.048,.02)],i,h);
   put(dust,at(b,a+.048,.02),i*6,h,rnd(3,8));
  }
 }
 // Sparks suspended in clusters. Narrow trails drift out of the open seams.
 for(let j=0;j<120;j++){
  layer=1;s=rnd();gimbal=[rnd(0,PI),rnd(-1.,1.),rnd(0,TAU),rnd(-.23,.23)];
  let r=rnd(.35,1.08),h=rnd()<.13?-.76:rnd(.03,.96);
  for(let k=0;k<135;k++){
   let d=rnd()**3;
   put(dust,at(r+rnd(-.11,.14)*d,rnd(0,1.3),rnd(-.16,.16)*d),rnd(.035,1.07),h,rnd(1,3.1))
  }
 }
 for(let k=0;k<7600;k++){
  layer=4;s=rnd();gimbal=[0,0,0,rnd(-.12,.12)];
  let f=rnd(),r=rnd(.89,4.6),near=f>.985;
  const p=at(r,rnd(0,TAU),near?rnd(1.3,2):rnd(-2,1.1)),look=[near?rnd(.004,.036):.031+1.1*f**12,rnd()<.56?-.42:.51,near?rnd(5,21):rnd(1.2,4.3)];
  if(r<REACH*1.1)put(dust,p,...look);
 }
 return {plates,line,dust:shuffle(dust)}
}
let shape = null;  // made once in a page
/** The plates, the lines and the dust, STRIDE numbers for each vertex. */
export const heliosShape = () => (shape ||= construct());

/* ---------- the movements ---------- */
export class Motion {
  constructor() {
    this.age = 0;  // 0 to 1, the concept's own arrival (1.7 s)
    // the phase of every turn (it only grows or shrinks, never jumps), its direction, and its value when listening began
    this.phase = 0; this.way = 1; this.dir = 1; this.hold = 0; this.time = 0;
    this.listening = 0; this.thinking = 0; this.breath = 0; this.speak = 0;
  }
  /** Nothing of it has arrived. */
  restart() { this.age = 0; this.phase = this.hold = 0; }
  /** dt seconds later. turn: how much of the turning (minimal slows down to a stop); st: the state; l: the loudness. */
  step(dt, turn, st, l, still) {
    const ease = (k) => 1 - Math.exp(-k * dt), on = (name) => +(st === name);
    this.age = min(1, this.age + dt / 1.72);
    this.time = (this.time + dt) % TAU;  // used only in whole multiples
    // minimal has no loudness: one steady look while it speaks
    const loud = still ? 0.6 * on("speaking") : l;
    this.breath = mix(this.breath, loud, ease(14));
    this.speak = mix(this.speak, loud * on("speaking"), ease(14));
    this.listening = mix(this.listening, on("listening"), ease(5));
    this.thinking = mix(this.thinking, on("thinking"), ease(8));
    if (this.listening < 0.002) this.hold = this.phase;
    if (Math.abs(this.phase) > TURN_BACK) this.way = -Math.sign(this.phase);
    this.dir = mix(this.dir, this.way, ease(0.6));
    if (st !== "offline") this.phase += dt * turn * this.dir * (0.74 + this.thinking * 3.64 + this.listening * 0.33 + this.breath * 1.4);
  }
  uniforms() {
    return { time: this.time, spin: this.phase, hold: this.hold, energy: this.thinking, born: this.age, focus: this.listening,
      breath: this.breath, speak: this.speak };
  }
}

export default class Helios {
  constructor(box, { quality, state, fail }) {
    this.cv = document.createElement("canvas");
    this.cv.setAttribute("aria-hidden", "true");
    const side = REACH * 2 * SHELL * 100;  // the canvas is larger than the box: the glow reaches out of it
    Object.assign(this.cv.style, { position: "absolute", left: "50%", top: "50%", width: `${side}%`, height: `${side}%`, translate: "-50% -50%", pointerEvents: "none" });
    const g = (this.g = this.cv.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: "high-performance" }));
    if (!g) throw new Error(NO_GL);
    this.onLost = (e) => { e.preventDefault(); fail("its graphics stopped"); };
    this.cv.addEventListener("webglcontextlost", this.onLost);
    try {
      this.hdr = !!g.getExtension("EXT_color_buffer_float");
      this.draws = { down: this.program(QUAD, DOWN), finish: this.program(QUAD, FINISH), furnace: this.program(QUAD, FURNACE),
        ...Object.fromEntries(Object.entries({ orbital: ORBITAL, grains: GRAINS, ribbon: RIBBON })
          .map(([name, [v, f]]) => [name, this.program(COMMON + FRONT + v, LINEAR + f)])) };
      const shape = heliosShape();
      this.shell = [this.geometry(shape.plates, g.TRIANGLES), this.geometry(shape.line, g.LINES), this.geometry(shape.dust, g.POINTS)];
      this.empty = g.createVertexArray();
    } catch (e) { this.stop(); throw e; }
    this.targets = [];
    this.st = state; this.l = 0; this.live = false; this.px = 0; this.ratio = 1;
    this.shown = 0;  // how much has arrived
    this.motion = new Motion();
    this.wait = 0; this.drawn = 0; this.until = 0; this.dirty = true; this.n = 0; this.seen = true;
    this.pace = 0; this.slow = 0; this.frames = 0; this.last = 0;
    this.level(quality);
    box.prepend(this.cv);
  }
  stop() {
    this.cv.removeEventListener("webglcontextlost", this.onLost);
    this.g.getExtension("WEBGL_lose_context")?.loseContext();  // frees the graphics memory now
    this.cv.remove();
  }
  start(k) {
    if (!k) this.motion.restart();
    else if (k === 1 && !this.motion.age) this.motion.age = 1;  // all of it at once
    this.shown = k; this.move();
  }
  state(st) { this.st = st; this.move(); }
  loudness(l, live) { this.l = live ? l : 0; this.live = live; }
  size(px, ratio) { this.px = px; this.ratio = ratio; this.fit(); }
  level(q) { this.look = LEVELS[q] || LEVELS.full; this.pace = this.slow = this.frames = 0; this.fit(); this.move(); }
  /** Minimal: a change moves for a moment, then the picture is still. */
  move() { this.moved = true; this.dirty = true; }

  // ---------- WebGL ----------
  program(v, f) {
    const g = this.g, p = g.createProgram(), locs = {};
    for (const [kind, src] of [[g.VERTEX_SHADER, v], [g.FRAGMENT_SHADER, f]]) {
      const sh = g.createShader(kind);
      g.shaderSource(sh, "#version 300 es\nprecision highp float;\n" + src); g.compileShader(sh);
      if (!g.getShaderParameter(sh, g.COMPILE_STATUS)) throw new Error(`its graphics program has an error (${g.getShaderInfoLog(sh)})`);
      g.attachShader(p, sh); g.deleteShader(sh);
    }
    g.linkProgram(p);
    if (!g.getProgramParameter(p, g.LINK_STATUS)) throw new Error(`its graphics program has an error (${g.getProgramInfoLog(p)})`);
    return (uniforms) => {
      g.useProgram(p);
      for (const [name, value] of Object.entries(uniforms)) {
        const l = (locs[name] ??= g.getUniformLocation(p, name));
        if (l === null) continue;
        if (name.startsWith("tx")) { const i = +name[2]; g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, value); g.uniform1i(l, i); }
        else if (typeof value === "number") g.uniform1f(l, value);
        else g.uniform1fv(l, value);
      }
    };
  }
  geometry(data, mode) {
    const g = this.g, vao = g.createVertexArray(), total = data.length / STRIDE;
    g.bindVertexArray(vao);
    g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array(data), g.STATIC_DRAW);
    let off = 0;
    SIZES.forEach((s, i) => { g.enableVertexAttribArray(i); g.vertexAttribPointer(i, s, g.FLOAT, false, STRIDE * 4, off * 4); off += s; });
    g.bindVertexArray(null);
    return (part = 1) => { g.bindVertexArray(vao); g.drawArrays(mode, 0, Math.floor(total * part)); };
  }
  /** The canvas for the box's size now. A smaller box waits: the Core flies to its dock, still drawn large. */
  fit() {
    clearTimeout(this.later);
    if (!this.px || !this.look) return;
    const w = REACH * 2 * SHELL * this.px, k = this.look;
    // at least 440 pixels: the docked Core is drawn larger than it shows, so its thin lines stay smooth
    const side = Math.round(max(440, min(w * min(this.ratio, k.ratio), k.side) * PACE[this.pace][0]));
    if (this.targets.length && side < this.side && this.px !== this.fitted) {
      this.later = setTimeout(() => { this.fitted = this.px; this.fit(); }, 900);
      this.dirty = true;
      return;
    }
    this.fitted = this.px;
    if (side === this.side && this.blur === k.blur) return;
    const g = this.g;
    this.side = side; this.blur = k.blur;
    for (const t of this.targets) { g.deleteFramebuffer(t.fb); g.deleteTexture(t.tex); }
    this.cv.width = this.cv.height = side;
    this.targets = Array.from({ length: k.blur + 1 }, (_, i) => {
      const s = max(1, side >> i), tex = g.createTexture(), fb = g.createFramebuffer();
      g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, tex);
      g.texStorage2D(g.TEXTURE_2D, 1, this.hdr ? g.RGBA16F : g.RGBA8, s, s);
      for (const f of [g.TEXTURE_MAG_FILTER, g.TEXTURE_MIN_FILTER]) g.texParameteri(g.TEXTURE_2D, f, g.LINEAR);
      for (const f of [g.TEXTURE_WRAP_S, g.TEXTURE_WRAP_T]) g.texParameteri(g.TEXTURE_2D, f, g.CLAMP_TO_EDGE);
      g.bindFramebuffer(g.FRAMEBUFFER, fb); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, tex, 0);
      return { fb, tex, s };
    });
    // the concept's bloom weights, moved so that the glow keeps its size beside a smaller Core
    const all = [0.34, 0.41, 0.54, 0.77, 1.18, 1.65], shell = side / 2 / REACH;
    const steps = max(1, min(k.blur, Math.round(6 + Math.log2(shell / 282)))), skip = 6 - steps;
    this.weight = new Float32Array(6);
    for (let i = 0; i < 6; i++) this.weight[max(0, i - skip)] += all[i];
    this.dirty = true;
  }

  // ---------- each frame ----------
  frame(dt, now) {
    if (!this.shown || !this.targets.length) return;
    if (this.n++ % 10 === 0) this.seen = this.cv.checkVisibility?.({ visibilityProperty: true }) ?? true;
    if (!this.seen) return;
    const k = this.look;
    if (this.moved) { this.moved = false; this.until = now + STILL_MS; }
    if (k.still) {
      if (now < this.until) this.motion.step(dt, (this.until - now) / STILL_MS, this.st, this.l, true);
      else if (!this.dirty) return;
      this.draw();
      return;
    }
    this.keepPace(now);
    this.wait += dt;
    if (now - this.drawn < (1000 / k.fps) * PACE[this.pace][1] * 0.8 && !this.dirty) return;
    this.drawn = now;
    this.motion.step(this.wait, 1, this.st, this.l, false); this.wait = 0;
    this.draw();
  }
  /** The page's frames come late for 2 s: draw fewer pixels, then fewer frames, so that the controls stay quick. */
  keepPace(now) {
    const ms = now - this.last;
    this.last = now;
    if (this.motion.age < 1 || ms > 1000) return;
    this.frames++; if (ms > 28) this.slow++;
    if (this.frames < 90) return;
    if (this.slow > 55 && this.pace < PACE.length - 1) { this.pace++; this.fit(); }
    this.frames = this.slow = 0;
  }
  draw() {
    const g = this.g, k = this.look, shell = this.side / 2 / REACH, t = this.targets, d = this.draws;
    this.dirty = false;
    const u = { ...this.motion.uniforms(), reach: REACH, glow: k.glow, pixel: min(shell / CONCEPT_R, 1.75 * 1.6), thin: min(1, shell / CONCEPT_R),
      gain: Math.pow(84000 / k.grains, 0.6), mood: this.st === "error" ? 2 : +(this.st === "offline") };
    const to = (i) => { g.bindFramebuffer(g.FRAMEBUFFER, t[i]?.fb || null); g.viewport(0, 0, t[i]?.s || this.side, t[i]?.s || this.side); };
    to(0); g.disable(g.BLEND);
    g.bindVertexArray(this.empty);
    d.furnace(u); g.drawArrays(g.TRIANGLES, 0, 3);
    g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE);
    d.orbital({ ...u, dots: 0, thin: 1 }); this.shell[0]();
    d.orbital({ ...u, dots: 0 }); this.shell[1]();
    d.orbital({ ...u, dots: 1 }); this.shell[2](k.dust);
    g.bindVertexArray(this.empty);
    d.ribbon(u); for (let i = 0; i < 30; i++) g.drawArrays(g.LINE_STRIP, 384 * i, 384);
    d.grains(u); g.drawArrays(g.POINTS, 0, k.grains);
    g.disable(g.BLEND);
    for (let i = 1; i < t.length; i++) { to(i); d.down({ tx0: t[i - 1].tex }); g.drawArrays(g.TRIANGLES, 0, 3); }
    to(-1);
    const tx = {};
    for (let i = 0; i <= 6; i++) tx["tx" + i] = t[min(i, t.length - 1)].tex;
    d.finish({ ...u, ...tx, "weight[0]": this.weight }); g.drawArrays(g.TRIANGLES, 0, 3);
  }
}
