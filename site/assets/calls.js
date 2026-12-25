// One ball is one call. The 142 calls of the snapshot drift as a cloud, or settle into one group for each language.
(() => {
  const box = document.getElementById("calls"), cv = box && box.querySelector("canvas"), gl = cv && cv.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: true });
  if (!gl) return;
  const groups = [...box.querySelectorAll("[data-n]")].map((el) => ({ n: Number(el.dataset.n), rgb: el.dataset.rgb.split(",").map((x) => x / 255) }));
  const total = groups.reduce((n, g) => n + g.n, 0), still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const VS = `attribute vec3 p; attribute vec4 c; uniform vec2 S; uniform float D; varying vec3 k; varying float z;
void main() { float w = 4.2 - p.z; gl_Position = vec4(p.x * 3.2 / w * S.x, p.y * 3.2 / w * S.y, 0., 1.); gl_PointSize = c.a * D * 3.2 / w; k = c.rgb; z = p.z; }`;
  const FS = `precision mediump float; varying vec3 k; varying float z;
void main() { vec2 q = gl_PointCoord * 2. - 1.; float r = dot(q, q); if (r > 1.) discard; vec3 n = vec3(q.x, -q.y, sqrt(1. - r)), l = normalize(vec3(-.5, .8, .6));
  float d = max(dot(n, l), 0.), s = pow(max(dot(reflect(vec3(0., 0., -1.), n), l), 0.), 40.); vec3 c = k * (.5 + .62 * d) + s * .6; float a = smoothstep(1., .9, r) * smoothstep(-2.2, -.6, z);
  gl_FragColor = vec4(c * a, a); }`;
  const pr = gl.createProgram();
  for (const [t, src] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) { const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(pr, s); }
  gl.linkProgram(pr);
  if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return;
  gl.useProgram(pr);
  const buf = gl.createBuffer(), data = new Float32Array(total * 7), ap = gl.getAttribLocation(pr, "p"), ac = gl.getAttribLocation(pr, "c"), uS = gl.getUniformLocation(pr, "S"), uD = gl.getUniformLocation(pr, "D");
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.enableVertexAttribArray(ap); gl.vertexAttribPointer(ap, 3, gl.FLOAT, false, 28, 0);
  gl.enableVertexAttribArray(ac); gl.vertexAttribPointer(ac, 4, gl.FLOAT, false, 28, 12);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  const balls = []; let k = 0;
  groups.forEach((g, gi) => { for (let i = 0; i < g.n; i++, k++) {
    const j = (k * 61) % total, y = 1 - (2 * j + 1) / total, a = j * 2.39996, r = Math.sqrt(1 - y * y);   // spread evenly over a globe
    const ring = Math.sqrt(i + 0.5) * 0.1, th = i * 2.39996;                                               // or packed as a disc
    balls.push({ rgb: g.rgb, globe: [Math.cos(a) * r, y, Math.sin(a) * r], disc: [Math.cos(th) * ring, Math.sin(th) * ring, 0], g: gi, x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, lag: (k % 17) / 17 });
  } });
  let split = false, since = 0, raf = 0, last = 0, seen = false;
  const centre = [[-0.72, 0.4], [0.8, 0.5], [-0.72, -0.8], [0.12, -0.72], [0.85, -0.72]];                   // where each language settles

  function frame(now) {
    raf = 0;
    const calm = still.matches, t = calm ? 0 : now / 1000, dt = last ? Math.min(0.033, (now - last) / 1000) : 0.016; last = now;
    const s = Math.min(2, devicePixelRatio || 1), w = Math.round(cv.clientWidth * s), h = Math.round(cv.clientHeight * s), wide = w / h;
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const fit = split ? Math.min(1, (wide * 1.25) / 1.58) : 1, c = Math.cos(t * 0.35), q = Math.sin(t * 0.35);
    balls.forEach((b) => {
      const [x, y, z] = split ? [(centre[b.g][0] + b.disc[0]) * fit, (centre[b.g][1] + b.disc[1]) * fit, 0] : [(b.globe[0] * c + b.globe[2] * q) * 1.02, b.globe[1] * 1.02, b.globe[2] * c - b.globe[0] * q];
      if (calm) { b.x = x; b.y = y; b.z = z; return; }
      const pull = now - since < b.lag * 420 ? 0 : 46;                       // they leave one after another
      b.vx = (b.vx + (x - b.x) * pull * dt) * 0.86; b.vy = (b.vy + (y - b.y) * pull * dt) * 0.86; b.vz = (b.vz + (z - b.z) * pull * dt) * 0.86;
      b.x += b.vx * dt * 9; b.y += b.vy * dt * 9; b.z += b.vz * dt * 9;
    });
    balls.slice().sort((a, b) => a.z - b.z).forEach((b, i) => data.set([b.x, b.y, b.z, ...b.rgb, split ? 0.096 * fit : 0.135], i * 7));
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(uS, 1 / wide * 1.05, 1.05); gl.uniform1f(uD, h * 1.05);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.POINTS, 0, total);
    if (seen && !calm) raf = requestAnimationFrame(frame);
  }
  const wake = () => { if (!raf) { last = 0; raf = requestAnimationFrame(frame); } };
  box.querySelectorAll("[data-split]").forEach((b) => b.addEventListener("click", () => {
    split = b.dataset.split === "1"; since = performance.now();
    box.querySelectorAll("[data-split]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    box.classList.toggle("split-on", split);
    wake();
  }));
  addEventListener("resize", wake); still.addEventListener("change", wake);
  new IntersectionObserver((es) => { seen = es[es.length - 1].isIntersecting; if (seen) wake(); }).observe(cv);
})();
