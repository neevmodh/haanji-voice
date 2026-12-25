// Runs the 3D engine with a stand-in page. Argument "nogl": a browser without WebGL. Otherwise: a stand-in WebGL whose
// shaders always compile. Prints what the page would show, as JSON.
import fs from "node:fs";
import vm from "node:vm";
const nogl = process.argv[2] === "nogl", frames = [], sources = [], used = [];
const gl = new Proxy({}, { get: (_, k) => {
  if (k === "getProgramParameter" || k === "getShaderParameter") return () => true;
  if (k === "getExtension") return () => null;
  if (k === "createProgram") return () => ({ id: used.length });
  if (k === "shaderSource") return (_s, src) => { if (src.includes("gl_FragColor")) sources.push(src); };
  if (k === "useProgram") return (p) => used.push(p);
  return /^[A-Z_0-9]+$/.test(String(k)) ? 1 : () => ({});
} });
const canvas = { clientWidth: 300, clientHeight: 300, width: 0, height: 0, getContext: () => (nogl ? null : gl), addEventListener() {}, getBoundingClientRect: () => ({ left: 0, top: 0, width: 300, height: 300 }) };
const classes = new Set(), stage = { dataset: { stage: "key", mode: "gate" }, querySelector: () => canvas, hasAttribute: () => false, classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) } };
const window = { matchMedia: () => ({ matches: false, addEventListener() {} }), addEventListener() {}, devicePixelRatio: 1 };
const ctx = { window, document: { querySelectorAll: () => [stage] }, console, Math, Object, Number, Float32Array, parseInt, Proxy,
  IntersectionObserver: class { constructor(f) { this.f = f; } observe() { this.f([{ isIntersecting: true }]); } },
  requestAnimationFrame: (f) => frames.push(f), };
vm.runInNewContext(fs.readFileSync("site/assets/stage.js", "utf8"), ctx);
let t = 0; const run = (n) => { while (n-- && frames.length) frames.shift()((t += 16)); };
run(5);
const started = classes.has("on");
stage.stage.mode("speak"); stage.stage.field("#42265E"); stage.stage.morph("safety"); stage.stage.morph("no such object"); run(200);
console.log(JSON.stringify({ shapes: window.Stage.shapes, started, drawn: classes.has("on"), shape: stage.stage.shape, shaders: sources.length, mixes: sources.some((s) => s.includes("ob(p).x, M)")) }));
