// The site's 3D objects. Each one is a formula (a signed distance function) drawn by a small WebGL shader, so any object
// can melt into any other: the HaanJi key becomes a shield, a card, a house. No library and no model files.
//
//   <div class="stage" data-stage="key" data-mode="gate"><img src="/assets/obj/key.webp" alt="…"><canvas aria-hidden="true"></canvas></div>
//
// The picture is what people see without WebGL, before the shader is ready, and in print. With "reduce motion" on, each
// object is drawn once and stands still. A slow computer gets a slightly softer picture (never under one pixel per page
// pixel), then one that stands still and is fully sharp. A short hiccup does not count, and lost sharpness comes back.
(() => {
  const HELPERS = `
float box(vec3 p, vec3 b, float r) { vec3 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r; }
float cyl(vec3 p, float r, float h, float e) { vec2 d = abs(vec2(length(p.xy), p.z)) - vec2(r, h) + e; return min(max(d.x, d.y), 0.) + length(max(d, 0.)) - e; }
float seg(vec3 p, vec3 a, vec3 b, float r) { vec3 q = p - a, s = b - a; return length(q - s * clamp(dot(q, s) / dot(s, s), 0., 1.)) - r; }
float tor(vec3 p, float R, float r) { return length(vec2(length(p.xy) - R, p.z)) - r; }
float ell(vec3 p, vec3 r) { float k = length(p / r); return k * (k - 1.) / length(p / (r * r)); }
float slab(vec3 p, vec2 b, float c, float h, float e) {
  vec2 q = abs(p.xy) - b + c; float d = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - c;
  vec2 w = vec2(d, abs(p.z) - h) + e; return min(max(w.x, w.y), 0.) + length(max(w, 0.)) - e;
}
float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
vec2 U(vec2 a, vec2 b) { return a.x < b.x ? a : b; }
vec2 spin(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x - s * p.y, s * p.x + c * p.y); }
float cap(vec3 p, float h, float r) { p.y -= clamp(p.y, -h, h); return length(p) - r; }
`;
  // materials: 0 plum, 1 white, 2 orange, 3 gold, 4 lilac, 5 ink, 6 voice bar (gold once the caller says yes), 7 gate bar
  const CARD = `
  vec2 r = vec2(slab(p, vec2(1.16, .74), .15, .05, .03), BODY);
  r = U(r, vec2(box(p - vec3(-.68, .1, .05), vec3(.17, .13, .03), .03), 3.));
  vec3 q = p - vec3(.62, .4, .06);
  r = U(r, vec2(min(min(cap(q - vec3(-.18, 0., 0.), .03, .035), cap(q - vec3(-.06, 0., 0.), .09, .035)), cap(q - vec3(.18, 0., 0.), .06, .035)), 1.));
  r = U(r, vec2(cap(q - vec3(.06, 0., 0.), .14, .035), BAR));
  q = p - vec3(0., -.28, .055); float g = clamp(floor(q.x / .44 + 2.), 0., 3.); q.x -= (g - 1.5) * .44; q.x = q.x - .085 * clamp(floor(q.x / .085 + .5), -1.5, 1.5);
  r = U(r, vec2(length(q) - .026, 1.));
  r = U(r, vec2(seg(p, vec3(-.8, -.52, .05), vec3(-.1, -.52, .05), .026), 1.));`;
  const card = (body, bar) => CARD.replace("BODY", body).replace("BAR", bar);
  const SHAPES = {
    key: `
  vec2 r = vec2(slab(p, vec2(1.), .45, .2, .08), 0.);
  r = U(r, vec2(min(min(cap(p - vec3(-.5, 0., .24), H.x, .115), cap(p - vec3(-.182, 0., .24), H.y, .115)), cap(p - vec3(.455, 0., .24), H.w, .115)), 6.));
  return U(r, vec2(cap(p - vec3(.136, 0., .24 + .2 * G), H.z, .115 + .02 * G), 7.));`,
    savings: `
  p.y += .12; vec3 m = vec3(p.x, p.y, abs(p.z)), l = vec3(abs(p.x + .02) - .42, p.y, abs(p.z) - .3);
  float b = smin(ell(p, vec3(.84, .64, .6)), seg(l, vec3(0., -.45, 0.), vec3(0., -.68, 0.), .13), .12);
  b = smin(b, cyl((p - vec3(-.84, .0, 0.)).zyx, .21, .12, .05), .08);
  b = smin(b, seg(m, vec3(-.42, .48, .27), vec3(-.54, .7, .36), .085), .07);
  vec2 r = vec2(b, 2.);
  r = U(r, vec2(tor(p - vec3(.9, .16, 0.), .1, .035), 2.));
  r = U(r, vec2(min(length(m - vec3(-.69, .2, .27)) - .055, length(m - vec3(-.97, .02, .08)) - .035), 5.));
  r = U(r, vec2(box(p - vec3(.04, .63, 0.), vec3(.24, .03, .045), .02), 5.));
  vec3 c = p - vec3(.04, 1.02 + .07 * sin(T * 1.8), 0.); c.xz = spin(c.xz, T * .9);
  r = U(r, vec2(cyl(c, .27, .045, .02), 3.));
  return U(r, vec2(cyl(c, .18, .06, .02), 7.));`,
    business: `
  vec2 r = vec2(box(p - vec3(0., -.22, 0.), vec3(.84, .62, .48), .04), 1.);
  r = U(r, vec2(box(p - vec3(0., -.88, .06), vec3(1.05, .05, .68), .04), 4.));
  r = U(r, vec2(box(p - vec3(0., .47, 0.), vec3(.93, .08, .56), .04), 0.));
  vec3 a = p - vec3(0., .22, .66); a.yz = spin(a.yz, -.55);
  r = U(r, vec2(box(a, vec3(.93, .045, .27), .04), mod(floor((p.x + .93) / .2325), 2.) < .5 ? 2. : 1.));
  r = U(r, vec2(box(p - vec3(0., .78, .2), vec3(.58, .19, .07), .06), 0.));
  r = U(r, vec2(min(min(cap(p - vec3(-.18, .78, .28), .03, .035), cap(p - vec3(-.06, .78, .28), .07, .035)), cap(p - vec3(.18, .78, .28), .05, .035)), 1.));
  r = U(r, vec2(cap(p - vec3(.06, .78, .28), .1, .035), 2.));
  r = U(r, vec2(box(p - vec3(.42, -.43, .48), vec3(.2, .4, .035), .02), 0.));
  return U(r, vec2(box(p - vec3(-.28, -.3, .48), vec3(.38, .26, .03), .02), 3.));`,
    deposits: `
  vec2 r = vec2(box(p, vec3(.86, .84, .56), .12), 0.);
  r = U(r, vec2(box(p - vec3(0., 0., .54), vec3(.68, .66, .07), .06), 4.));
  r = U(r, vec2(box(vec3(abs(p.x) - .55, p.y + .9, abs(p.z) - .3), vec3(.13, .08, .13), .03), 5.));
  vec3 q = p - vec3(0., 0., .72); q.xy = spin(q.xy, T * .5);
  float w = min(tor(q, .34, .05), cyl(q, .12, .07, .03)), a = atan(q.y, q.x), s = 1.0472; a = mod(a + s * .5, s) - s * .5;
  vec3 k = vec3(length(q.xy) * vec2(cos(a), sin(a)), q.z);
  w = min(w, seg(k, vec3(0.), vec3(.46, 0., 0.), .038));
  r = U(r, vec2(w, 3.));
  return U(r, vec2(box(vec3(p.x - .8, abs(p.y) - .4, p.z - .56), vec3(.05, .14, .05), .03), 3.));`,
    debit_card: card("0.", "2.") + "\n  return r;",
    credit_card: `
  vec3 z = p; p = z - vec3(.12, .2, -.16); p.xy = spin(p.xy, -.26);
  vec2 k = vec2(slab(p, vec2(1.1, .7), .15, .05, .03), 3.);
  k = U(k, vec2(box(p - vec3(0., .36, .04), vec3(1.09, .1, .015), .01), 5.));
  p = z - vec3(-.06, -.14, .14); p.xy = spin(p.xy, .12);` + card("2.", "3.") + "\n  return U(r, k);",
    home_loan: `
  p.y += .06; float x = abs(p.x);
  vec2 r = vec2(box(p - vec3(0., -.32, 0.), vec3(.72, .5, .55), .03), 1.);
  float f = max(max((x * .62 + (p.y - .92) * .785), .16 - p.y), abs(p.z) - .7) - .03; f = max(f, -max(x * .62 + (p.y - .76) * .785, abs(p.z) - 2.));
  r = U(r, vec2(f, 2.));
  r = U(r, vec2(max(max(x * .62 + (p.y - .8) * .785, .1 - p.y), abs(p.z) - .55), 1.));
  r = U(r, vec2(box(p - vec3(.44, .72, -.15), vec3(.1, .26, .1), .02), 0.));
  r = U(r, vec2(box(p - vec3(0., -.5, .55), vec3(.17, .32, .035), .02), 0.));
  r = U(r, vec2(length(p - vec3(.1, -.5, .6)) - .03, 3.));
  r = U(r, vec2(box(vec3(x - .46, p.y + .26, p.z - .55), vec3(.13, .14, .03), .02), 3.));
  return U(r, vec2(cyl(vec3(p.x, p.z, p.y + .87), 1.12, .05, .04), 4.));`,
    loans: `
  p.y += .05;
  vec2 r = vec2(smin(box(p - vec3(0., -.3, 0.), vec3(1.1, .25, .5), .17), box(p - vec3(-.02, -.02, 0.), vec3(.62, .2, .42), .16), .1), 2.);
  r = U(r, vec2(box(p - vec3(-.02, .1, 0.), vec3(.58, .15, .445), .1), 5.));
  r = U(r, vec2(box(p - vec3(-.02, .27, 0.), vec3(.52, .045, .4), .04), 2.));
  vec3 w = vec3(abs(p.x) - .62, p.y + .52, abs(p.z) - .47);
  r = U(r, vec2(cyl(w, .25, .1, .05), 5.)); r = U(r, vec2(cyl(w, .12, .12, .03), 4.));
  r = U(r, vec2(length(vec3(p.x - 1.05, p.y + .24, abs(p.z) - .3)) - .09, 3.));
  vec3 g = p - vec3(-.02, .66 + .05 * sin(T * 1.7), 0.); g.xz = spin(g.xz, .25 * sin(T * .7)); float t = 1. + .5 * (g.y + .13);
  return U(r, vec2(box(vec3(g.x * t, g.y, g.z * t), vec3(.44, .14, .24), .035) * .8, 3.));`,
    investments: `
  vec2 r = vec2(box(p - vec3(0., -.95, 0.), vec3(1.1, .07, .45), .05), 1.);
  float a = .3 + .03 * sin(T * 1.6), b = .56 + .04 * sin(T * 1.6 + 1.), c = .84 + .05 * sin(T * 1.6 + 2.);
  r = U(r, vec2(box(p - vec3(-.68, -.88 + a, 0.), vec3(.25, a, .25), .06), 4.));
  r = U(r, vec2(box(p - vec3(0., -.88 + b, 0.), vec3(.25, b, .25), .06), 2.));
  r = U(r, vec2(box(p - vec3(.68, -.88 + c, 0.), vec3(.25, c, .25), .06), 3.));
  float h = min(seg(p, vec3(-.82, .0, .42), vec3(-.12, .55, .42), .05), seg(p, vec3(-.12, .55, .42), vec3(.36, 1.06, .42), .05));
  h = min(h, min(seg(p, vec3(.36, 1.06, .42), vec3(.06, 1.04, .42), .05), seg(p, vec3(.36, 1.06, .42), vec3(.36, .76, .42), .05)));
  return U(r, vec2(h, 1.));`,
    insurance: `
  p.xy = spin(p.xy, .2); vec3 q = p + vec3(0., .12, 0.); float a = atan(q.z, q.x);
  float d = abs(length(vec3(q.x, q.y * 1.12, q.z)) - 1.08) - .03; d = max(d, .06 + .13 * abs(sin(a * 4.)) - q.y) * .8;
  vec2 r = vec2(d - .01, mod(floor(a / .7854 + 8.), 2.) < .5 ? 2. : 1.);
  r = U(r, vec2(seg(p, vec3(0., 1.02, 0.), vec3(0., -.88, 0.), .04), 0.));
  vec3 k = p - vec3(.17, -.88, 0.);
  r = U(r, vec2(max(tor(k, .17, .055), k.y), 0.));
  return U(r, vec2(length(p - vec3(0., 1.04, 0.)) - .07, 3.));`,
    safety: `
  float x = abs(p.x), y = p.y - .1;
  float s = y > 0. ? max(x - .86, y - .68 - .14 * x) : length(vec2(x + .5, y)) - 1.36;
  vec2 w = vec2(s, abs(p.z) - .15) + .08; vec2 r = vec2(min(max(w.x, w.y), 0.) + length(max(w, 0.)) - .08, 0.);
  w = vec2(s + .17, abs(p.z - .1) - .1) + .05; r = U(r, vec2(min(max(w.x, w.y), 0.) + length(max(w, 0.)) - .05, 1.));
  return U(r, vec2(min(seg(p, vec3(-.34, .02, .24), vec3(-.08, -.26, .24), .095), seg(p, vec3(-.08, -.26, .24), vec3(.38, .36, .24), .095)), 7.));`,
    mic: `
  p.y += .06;
  float b = seg(p, vec3(0., .18, 0.), vec3(0., .72, 0.), .37);
  vec2 r = vec2(b + .012 * sin(p.y * 42.) * step(.3, p.y), p.y > .3 ? 1. : 2.);
  r = U(r, vec2(max(tor(p - vec3(0., .2, 0.), .58, .065), p.y - .2), 0.));
  r = U(r, vec2(seg(vec3(abs(p.x), p.yz), vec3(.58, .2, 0.), vec3(.58, .34, 0.), .065), 0.));
  r = U(r, vec2(seg(p, vec3(0., -.4, 0.), vec3(0., -.88, 0.), .065), 0.));
  return U(r, vec2(cyl(vec3(p.x, p.z, p.y + .95), .52, .07, .05), 0.));`,
    bubble: `
  float b = smin(slab(p - vec3(0., .14, 0.), vec2(1.1, .72), .36, .2, .1), seg(p, vec3(-.5, -.45, 0.), vec3(-.78, -.92, 0.), .1), .2);
  vec2 r = vec2(b, 0.); vec3 q = p - vec3(0., .14, .24);
  r = U(r, vec2(min(min(cap(q - vec3(-.5, 0., 0.), H.x * .8, .1), cap(q - vec3(-.18, 0., 0.), H.y * .8, .1)), cap(q - vec3(.46, 0., 0.), H.w * .8, .1)), 6.));
  return U(r, vec2(cap(q - vec3(.14, 0., 0.), H.z * .8, .1), 7.));`,
    lock: `
  p.y += .1; vec2 r = vec2(slab(p - vec3(0., -.3, 0.), vec2(.78, .62), .22, .28, .1), 2.);
  vec3 q = p - vec3(0., .28 + .3 * Y, 0.);
  float s = max(tor(q - vec3(0., .2, 0.), .46, .115), -q.y + .2); s = min(s, seg(q, vec3(-.46, .2, 0.), vec3(-.46, -.3, 0.), .115)); s = min(s, seg(q, vec3(.46, .2, 0.), vec3(.46, -.2 + .1 * Y, 0.), .115));
  r = U(r, vec2(s, 0.));
  return U(r, vec2(min(cyl(p - vec3(0., -.2, .27), .13, .04, .02), seg(p, vec3(0., -.25, .27), vec3(0., -.5, .27), .055)), 5.));`,
    act: card("0.", "2.") + `
  vec3 k = p - vec3(.78, -.5, .16);
  r = U(r, vec2(cyl(k, .4, .09, .05), 3.));
  return U(r, vec2(min(seg(k, vec3(-.17, .0, .1), vec3(-.04, -.13, .1), .05), seg(k, vec3(-.04, -.13, .1), vec3(.19, .15, .1), .05)), 0.));`,
    chain: `
  p.xy = spin(p.xy, -.5); vec3 a = p + vec3(.72, 0., 0.), c = p - vec3(.72, 0., 0.), b = p.xzy;
  a.x -= clamp(a.x, -.16, .16); b.x -= clamp(b.x, -.2, .2); c.x -= clamp(c.x, -.16, .16);
  return U(U(vec2(tor(a, .32, .11), 0.), vec2(tor(b, .3, .11), 2.)), vec2(tor(c, .32, .11), 1.));`,
    agent: `
  p.y += .02; vec3 h = p - vec3(0., .42, 0.);
  vec2 r = vec2(length(h) - .42, 4.);
  r = U(r, vec2(smin(max(ell(p - vec3(0., -.98, 0.), vec3(.95, .84, .55)), -.98 - p.y), seg(p, vec3(0., -.3, 0.), vec3(0., .05, 0.), .15), .16), 0.));
  r = U(r, vec2(max(tor(h, .5, .055), -h.y), 2.));
  r = U(r, vec2(cyl(vec3(abs(h.x) - .47, h.y, h.z).zyx, .17, .08, .05), 2.));
  r = U(r, vec2(seg(p, vec3(.48, .34, .08), vec3(.2, .16, .5), .032), 2.));
  return U(r, vec2(length(p - vec3(.18, .16, .5)) - .07, 5.));`,
  };

  const fragment = (a, b) => `precision highp float;
uniform vec2 R; uniform vec3 A; uniform vec4 H; uniform float G, Y, B, P, T, M, Z; uniform vec3 F;
mat3 ry(float a) { float c = cos(a), s = sin(a); return mat3(c, 0., -s, 0., 1., 0., s, 0., c); }
mat3 rx(float a) { float c = cos(a), s = sin(a); return mat3(1., 0., 0., 0., c, s, 0., -s, c); }
${HELPERS}
vec2 oa(vec3 p) {${SHAPES[a]}
}
${b === a ? "" : `vec2 ob(vec3 p) {${SHAPES[b]}
}`}
float map(vec3 p) {
  ${b === a ? "return oa(p).x;" : "if (M <= 0.) return oa(p).x; if (M >= 1.) return ob(p).x; return mix(oa(p).x, ob(p).x, M) * .8 - .05 * sin(3.1416 * M);"}
}
vec3 skin(float id, vec3 gold) {
  if (id < .5) return vec3(.044, .014, .094);
  if (id < 1.5) return vec3(.88);
  if (id < 2.5) return vec3(.8, .1, .022);
  if (id < 3.5) return gold;
  if (id < 4.5) return vec3(.56, .44, .72);
  if (id < 5.5) return vec3(.014, .006, .03);
  if (id < 6.5) return mix(vec3(.88), gold, Y);
  return mix(vec3(.8, .1, .022), gold, Y);
}
vec3 grad(vec3 p) {
  vec3 n = vec3(0.);
  for (int i = 0; i < 4; i++) {
    vec3 e = i == 0 ? vec3(1., -1., -1.) : i == 1 ? vec3(-1., -1., 1.) : i == 2 ? vec3(-1., 1., -1.) : vec3(1.);
    n += e * map(p + e * .0015);
  }
  return normalize(n);
}
vec3 studio(vec3 d) {
  vec3 c = mix(F * .8, vec3(1.), smoothstep(-.5, .5, d.y)) * .5;
  float w = smoothstep(.0, .08, d.y - .28) * smoothstep(.0, .08, .8 - d.y) * smoothstep(.0, .1, .42 - abs(d.x + .35));
  return c + w * 2.2;
}
void main() {
  vec2 uv = (2. * gl_FragCoord.xy - R) / min(R.x, R.y);
  vec3 ro = vec3(0., .9, 5.2), fw = normalize(vec3(0., -.1, 0.) - ro), rt = normalize(cross(fw, vec3(0., 1., 0.))), up = cross(rt, fw);
  vec3 rd = normalize(uv.x * rt + uv.y * up + 3.55 * Z * fw);
  mat3 K = mat3(cos(A.z), sin(A.z), 0., -sin(A.z), cos(A.z), 0., 0., 0., 1.) * ry(A.x) * rx(A.y);
  vec3 o = (ro - vec3(0., B, 0.)) * K, d = rd * K;
  vec4 col = vec4(0.);
  if (rd.y < 0.) {
    vec3 s = ro + rd * ((-1.4 - ro.y) / rd.y);
    vec2 e = s.xz / vec2(1., .4);
    float a = max(0., .42 * exp(-1.6 * dot(e, e)) - .02);
    col = vec4(vec3(.1, .04, .16) * a, a);
  }
  float b = dot(o, d), q = b * b - dot(o, o) + 2.9;
  if (q > 0.) {
    float t = -b - sqrt(q), tm = -b + sqrt(q), px = 2. / (3.55 * Z * min(R.x, R.y)), best = 1., bt = t;
    for (int i = 0; i < 90; i++) {
      float h = map(o + d * t), k = h / (px * t);
      if (k < best) { best = k; bt = t; }
      if (h < .0008) { best = 0.; bt = t; break; }
      t += h * .92;
      if (t > tm) break;
    }
    if (best < 1.) {
      vec3 p = o + d * bt, n = grad(p), N = K * n, L = normalize(vec3(-.55, .85, .75)), l = L * K, gold = vec3(1., .5, .03);
      float sh = 1., s = .04;
      for (int i = 0; i < 14; i++) { float h = map(p + n * .012 + l * s); sh = min(sh, 7. * h / s); s += clamp(h, .03, .18); }
      sh = clamp(sh, 0., 1.);
      vec2 ia = oa(p); vec3 alb = skin(ia.y, gold); float glow = ia.y > 6.5 ? 1. : 0.;
      ${b === a ? "" : "if (M > 0.) { vec2 ib = ob(p); alb = mix(alb, skin(ib.y, gold), smoothstep(.25, .75, M)); glow = mix(glow, ib.y > 6.5 ? 1. : 0., M); }"}
      float df = max(dot(N, L), 0.) * sh, ao = clamp(map(p + n * .16) / .16, 0., 1.);
      vec3 rf = reflect(rd, N);
      float fr = .045 + .955 * pow(1. - max(dot(N, -rd), 0.), 5.);
      vec3 c = alb * (1.25 * df + ao * (.5 + .22 * N.y) + ao * .5 * F * max(-N.y, 0.));
      c += studio(rf) * fr * mix(.35, 1., ao) + pow(max(dot(rf, L), 0.), 70.) * .55 * sh;
      c += alb * glow * G * P * .55 * (1. - Y);
      c = pow(c / (1. + .18 * c), vec3(.4545));
      float cv = 1. - best;
      col = vec4(c * cv, cv) + col * (1. - cv);
    }
  }
  gl_FragColor = col;
}`;

  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const linear = (hex) => [1, 3, 5].map((i) => Math.pow(parseInt(hex.slice(i, i + 2), 16) / 255, 2.2));
  const REST = [0.07, 0.3, 0.48, 0.21];

  function mount(el) {
    const cv = el.querySelector("canvas"), max = Number(el.dataset.scale || 1.5);
    let gl = null;
    try { gl = cv.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "high-performance" }); } catch (_) {}
    let a = el.dataset.stage, b = a, want = a, mode = el.dataset.mode || "idle", m = 1, from = 0;
    const top = Math.min(max, window.devicePixelRatio || 1), low = Math.min(1.25, top);
    let scale = top, skip = 30, late = 0, raises = 0, raf = 0, last = 0, seen = false, slow = false, frames = 0, sum = 0, level = null, held = null, drag = 0, mx = 0, my = 0;
    const v = { h: [...REST], g: 0, y: 0, yaw: -0.5, pitch: 0.12, spin: 0, to: 0, roll: 0, vr: 0 }, zoom = Number(el.dataset.zoom || 1);
    let field = linear(el.dataset.field || "#FFBE2E"), tint = [...field];
    const api = {
      morph(name) { if (!SHAPES[name] || name === want) return; want = name; wake(); },
      mode(name) { if (name === mode) return; if (name === "done") v.to += Math.PI * 2; mode = name; wake(); },
      field(hex) { field = linear(hex); wake(); },
      level(x) { level = x; },
      get shape() { return want; },
    };
    el.stage = api;
    if (!gl) return api;

    const ext = gl.getExtension("KHR_parallel_shader_compile"), made = {};
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    function program(x, y) {                       // one small shader for each pair: compiled when needed, kept for next time
      const key = x + ">" + y;
      if (made[key]) return made[key];
      const pr = gl.createProgram(), add = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(pr, s); return s; };
      add(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }");
      const fs = add(gl.FRAGMENT_SHADER, fragment(x, y));
      gl.bindAttribLocation(pr, 0, "a");
      gl.linkProgram(pr);
      return (made[key] = { pr, fs, u: null, bad: false });
    }
    function ready(p) {                            // never wait for the compiler: the last object stays on screen meanwhile
      if (p.bad) return false;
      if (p.u) return true;
      if (ext && !gl.getProgramParameter(p.pr, ext.COMPLETION_STATUS_KHR)) return false;
      if (!gl.getProgramParameter(p.pr, gl.LINK_STATUS)) { p.bad = true; el.dataset.error = gl.getShaderInfoLog(p.fs) || "link"; return false; }
      p.u = {};
      for (const k of ["R", "A", "H", "G", "Y", "B", "P", "T", "M", "Z", "F"]) p.u[k] = gl.getUniformLocation(p.pr, k);
      return true;
    }
    let now0 = program(a, a);

    function tick(now) {
      raf = 0;
      const calm = still.matches, gap = last ? now - last : 16;
      last = now;
      if (skip > 0) skip--;                        // the first frames are slow on every computer: the page is still loading
      else if (!calm && !slow && m >= 1 && gap < 250) {
        sum += gap;
        if (++frames === 40) {
          const avg = sum / 40; frames = sum = 0;
          late = avg > 32 ? late + 1 : 0;
          if (late >= 2 && avg > 55) { slow = true; scale = top; }           // stands still from here, at full sharpness
          else if (late >= 2 && scale > low) { scale = Math.max(low, scale * 0.8); late = 0; }
          else if (avg < 20 && scale < top && raises < 2) { scale = Math.min(top, scale * 1.25); raises++; }
        }
      }
      const dt = Math.min(0.05, gap / 1000), t = calm ? 0 : now / 1000, near = (k) => (calm ? 1 : 1 - Math.exp(-dt * k));
      if (m >= 1 && want !== b) {                  // start the next change once its shader is ready
        const p = program(b, want);
        if (ready(p)) { a = b; b = want; m = 0; now0 = p; if (!calm) v.to += Math.PI * 0.5 * (from++ % 2 ? -1 : 1); }
        else if (p.bad) { want = b; }
      }
      if (m < 1) m = calm ? 1 : Math.min(1, m + dt / (want === b ? 0.8 : 0.35));
      const talk = mode === "listen" || mode === "speak", f = mode === "speak" ? 7.5 : 10;
      const aim = REST.map((r, i) => {
        if (talk && !calm) {
          const wave = Math.abs(Math.sin(t * f + i * 1.9) * Math.sin(t * f * 0.37 + i * 0.8));
          return level == null ? 0.05 + 0.5 * wave : 0.04 + Math.min(0.52, level * (0.5 + wave));
        }
        if (mode === "gate") return i === 2 ? 0.56 : 0.03;
        return r;
      });
      v.h = v.h.map((h, i) => h + (aim[i] - h) * near(talk ? 16 : 7));
      v.g += ((mode === "gate" ? 1 : 0) - v.g) * near(6);
      v.y += ((mode === "done" ? 1 : 0) - v.y) * near(5);
      if (m >= 1 && Math.abs(v.to - v.spin) < 0.02 && mode !== "done") v.to = Math.round(v.to / (Math.PI * 2)) * Math.PI * 2;   // face the front again
      v.spin = calm ? 0 : v.spin + (v.to - v.spin) * near(3.4);
      v.yaw += (-0.5 + mx * 0.55 + (calm ? 0 : 0.14 * Math.sin(t * 0.6)) - v.yaw) * near(5);
      v.pitch += (0.1 + my * 0.3 - v.pitch) * near(5);
      const lean = mode === "fell" ? 1.42 : 0;                                      // it tips over, and bounces once on the floor
      if (calm) v.roll = lean; else { v.vr = (v.vr + (lean - v.roll) * 60 * dt) * Math.exp(-dt * 5.5); v.roll += v.vr * dt; if (v.roll > 1.5) { v.roll = 1.5; v.vr *= -0.45; } }
      const nod = talk && want !== "key" && !calm ? 0.05 * Math.abs(Math.sin(t * 6.5) * Math.sin(t * 2.3)) : 0;   // objects without bars nod while HaanJi talks
      tint = tint.map((x, i) => x + (field[i] - x) * near(4));
      if (ready(now0)) {
        const w = Math.max(2, Math.min(1000, Math.round(cv.clientWidth * scale))), h = Math.max(2, Math.round((w * cv.clientHeight) / Math.max(1, cv.clientWidth))), u = now0.u;
        if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
        gl.viewport(0, 0, w, h);
        gl.useProgram(now0.pr);
        const e = m * m * (3 - 2 * m);
        gl.uniform2f(u.R, w, h); gl.uniform3f(u.A, v.yaw + v.spin + drag, v.pitch, v.roll); gl.uniform4f(u.H, ...v.h); gl.uniform3f(u.F, ...tint);
        gl.uniform1f(u.G, v.g); gl.uniform1f(u.Y, v.y); gl.uniform1f(u.B, (calm ? 0 : 0.035 * Math.sin(t * 1.1) * (1 - v.roll / 1.5) + nod) - 0.42 * v.roll);
        gl.uniform1f(u.P, calm ? 0.5 : 0.5 + 0.5 * Math.sin(t * 3)); gl.uniform1f(u.T, t); gl.uniform1f(u.M, a === b ? 0 : e); gl.uniform1f(u.Z, zoom);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        el.classList.add("on");
      }
      const busy = m < 1 || want !== b || !now0.u;
      if (seen && (busy || (!calm && (!slow || Math.abs(v.to - v.spin) > 0.02)))) raf = requestAnimationFrame(tick);
    }
    function wake() { if (gl && !raf) { last = 0; skip = Math.max(skip, 10); raf = requestAnimationFrame(tick); } }

    if (!el.hasAttribute("data-fixed")) {
      window.addEventListener("pointermove", (e) => {
        const r = cv.getBoundingClientRect();
        if (held != null) { drag += (e.clientX - held) * 0.01; held = e.clientX; }
        mx = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / 700));
        my = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / 500));
      }, { passive: true });
      cv.addEventListener("pointerdown", (e) => { held = e.clientX; });
      for (const k of ["pointerup", "pointercancel"]) window.addEventListener(k, () => { held = null; });
    }
    still.addEventListener("change", wake);
    window.addEventListener("resize", wake);
    cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); el.classList.remove("on"); seen = false; });
    new IntersectionObserver((es) => { seen = es[es.length - 1].isIntersecting; if (seen) wake(); }).observe(cv);
    return api;
  }

  window.Stage = { mount, shapes: Object.keys(SHAPES) };
  document.querySelectorAll("[data-stage]").forEach(mount);
})();
