/* Replays FreeShape's recorded OpenGL calls (py/glshim.py) on WebGL2, imitating the old fixed-function
   pipeline the desktop viewport uses: matrix stacks, two lights, glBegin/glEnd, client arrays, wide and
   dashed lines, round points, a clip plane, and FreeShape's own "shiny" shader. */
"use strict";

const TRI_VS = `#version 300 es
in vec3 aPos; in vec3 aNormal; in vec4 aColor;
uniform mat4 uProj, uMV; uniform float uPointSize;
out vec3 vN; out vec4 vC; out vec3 vEye;
void main() {
  vec4 e = uMV * vec4(aPos, 1.0);
  vEye = e.xyz; vN = mat3(uMV) * aNormal; vC = aColor;
  gl_Position = uProj * e; gl_PointSize = uPointSize;
}`;
const TRI_FS = `#version 300 es
precision highp float;
in vec3 vN; in vec4 vC; in vec3 vEye;
uniform int uMode;            // 0 flat colour, 1 fixed-function lights, 2 FreeShape's shiny shader
uniform float uShine, uShininess; uniform vec4 uAmbient, uL0pos, uL0dif, uL0spec, uL1pos, uL1dif, uL1spec, uMatSpec;
uniform int uL0on, uL1on, uClipOn, uRoundPoint; uniform vec4 uClip;
out vec4 frag;
void main() {
  if (uClipOn == 1 && dot(vec4(vEye, 1.0), uClip) < 0.0) discard;
  if (uRoundPoint == 1) { vec2 d = gl_PointCoord - 0.5; if (dot(d, d) > 0.25) discard; }
  if (uMode == 0) { frag = vC; return; }
  vec3 n = normalize(vN); vec3 v = vec3(0.0, 0.0, 1.0);
  if (dot(n, v) < 0.0) n = -n;
  if (uMode == 2) {
    vec3 L1 = normalize(vec3(0.55, 0.12, 1.0)), L2 = normalize(vec3(-0.6, 0.8, 0.3));
    float d1 = max(dot(n, L1), 0.0), d2 = max(dot(n, L2), 0.0);
    vec3 col = vC.rgb * (0.50 + 0.52 * d1 + 0.06 * d2);
    float s1 = pow(max(dot(n, normalize(L1 + v)), 0.0), 18.0), s2 = pow(max(dot(n, normalize(L2 + v)), 0.0), 18.0);
    float rim = pow(1.0 - max(dot(n, v), 0.0), 4.0);
    col += uShine * (0.36 * s1 + 0.08 * s2) * vec3(0.90, 0.96, 1.0) + uShine * 0.05 * rim;
    frag = vec4(min(col, vec3(1.0)), vC.a); return;
  }
  vec3 col = uAmbient.rgb * vC.rgb;
  if (uL0on == 1) { vec3 L = normalize(uL0pos.xyz); col += uL0dif.rgb * vC.rgb * max(dot(n, L), 0.0)
      + uL0spec.rgb * uMatSpec.rgb * pow(max(dot(n, normalize(L + v)), 0.0), max(uShininess, 1.0)); }
  if (uL1on == 1) { vec3 L = normalize(uL1pos.xyz); col += uL1dif.rgb * vC.rgb * max(dot(n, L), 0.0)
      + uL1spec.rgb * uMatSpec.rgb * pow(max(dot(n, normalize(L + v)), 0.0), max(uShininess, 1.0)); }
  frag = vec4(min(col, vec3(1.0)), vC.a);
}`;
// wide lines: each segment is an instance, drawn as a quad facing the screen
const LINE_VS = `#version 300 es
in vec2 aCorner; in vec3 aP0; in vec3 aP1; in vec4 aColor;
uniform mat4 uProj, uMV; uniform vec2 uView; uniform float uWidth;
out vec4 vC; out float vAlong; out vec3 vEye;
void main() {
  vec4 e0 = uMV * vec4(aP0, 1.0), e1 = uMV * vec4(aP1, 1.0);
  vec4 c0 = uProj * e0, c1 = uProj * e1;
  vec2 s0 = c0.xy / c0.w * uView * 0.5, s1 = c1.xy / c1.w * uView * 0.5;
  vec2 d = s1 - s0; float len = length(d); vec2 dir = len > 1e-6 ? d / len : vec2(1.0, 0.0);
  vec2 nrm = vec2(-dir.y, dir.x);
  float t = aCorner.x;
  vec4 c = mix(c0, c1, t);
  c.xy += nrm * aCorner.y * uWidth * 0.5 / (uView * 0.5) * c.w;
  gl_Position = c; vC = aColor; vAlong = t * len; vEye = mix(e0.xyz, e1.xyz, t);
}`;
const LINE_FS = `#version 300 es
precision highp float;
in vec4 vC; in float vAlong; in vec3 vEye;
uniform int uStippleOn, uPattern, uClipOn; uniform float uFactor; uniform vec4 uClip;
out vec4 frag;
void main() {
  if (uClipOn == 1 && dot(vec4(vEye, 1.0), uClip) < 0.0) discard;
  if (uStippleOn == 1) { int bit = int(mod(floor(vAlong / max(uFactor, 1.0)), 16.0));
    if (((uPattern >> bit) & 1) == 0) discard; }
  frag = vC;
}`;

const C = {
  BLEND: 0x0BE2, DEPTH_TEST: 0x0B71, LIGHTING: 0x0B50, LIGHT0: 0x4000, LIGHT1: 0x4001, COLOR_MATERIAL: 0x0B57,
  LINE_STIPPLE: 0x0B24, POLYGON_OFFSET_FILL: 0x8037, CLIP_PLANE0: 0x3000,
  VERTEX_ARRAY: 0x8074, NORMAL_ARRAY: 0x8075, COLOR_ARRAY: 0x8076, ARRAY_BUFFER: 0x8892, ELEMENT_ARRAY_BUFFER: 0x8893,
  MODELVIEW: 0x1700, PROJECTION: 0x1701, POSITION: 0x1203, DIFFUSE: 0x1201, SPECULAR: 0x1202, SHININESS: 0x1601,
  POINTS: 0, LINES: 1, LINE_LOOP: 2, LINE_STRIP: 3, TRIANGLES: 4,
};

const M4 = {
  id: () => new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]),
  mul(a, b) { const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; }
    return o; },
  ortho(l, r, b, t, n, f) { return new Float32Array([2 / (r - l), 0, 0, 0, 0, 2 / (t - b), 0, 0, 0, 0, -2 / (f - n), 0,
    -(r + l) / (r - l), -(t + b) / (t - b), -(f + n) / (f - n), 1]); },
  frustum(l, r, b, t, n, f) { return new Float32Array([2 * n / (r - l), 0, 0, 0, 0, 2 * n / (t - b), 0, 0,
    (r + l) / (r - l), (t + b) / (t - b), -(f + n) / (f - n), -1, 0, 0, -2 * f * n / (f - n), 0]); },
  translate(x, y, z) { const m = M4.id(); m[12] = x; m[13] = y; m[14] = z; return m; },
  invert(m) {  // general 4x4 inverse
    const inv = new Float32Array(16);
    inv[0] = m[5]*m[10]*m[15]-m[5]*m[11]*m[14]-m[9]*m[6]*m[15]+m[9]*m[7]*m[14]+m[13]*m[6]*m[11]-m[13]*m[7]*m[10];
    inv[4] = -m[4]*m[10]*m[15]+m[4]*m[11]*m[14]+m[8]*m[6]*m[15]-m[8]*m[7]*m[14]-m[12]*m[6]*m[11]+m[12]*m[7]*m[10];
    inv[8] = m[4]*m[9]*m[15]-m[4]*m[11]*m[13]-m[8]*m[5]*m[15]+m[8]*m[7]*m[13]+m[12]*m[5]*m[11]-m[12]*m[7]*m[9];
    inv[12] = -m[4]*m[9]*m[14]+m[4]*m[10]*m[13]+m[8]*m[5]*m[14]-m[8]*m[6]*m[13]-m[12]*m[5]*m[10]+m[12]*m[6]*m[9];
    inv[1] = -m[1]*m[10]*m[15]+m[1]*m[11]*m[14]+m[9]*m[2]*m[15]-m[9]*m[3]*m[14]-m[13]*m[2]*m[11]+m[13]*m[3]*m[10];
    inv[5] = m[0]*m[10]*m[15]-m[0]*m[11]*m[14]-m[8]*m[2]*m[15]+m[8]*m[3]*m[14]+m[12]*m[2]*m[11]-m[12]*m[3]*m[10];
    inv[9] = -m[0]*m[9]*m[15]+m[0]*m[11]*m[13]+m[8]*m[1]*m[15]-m[8]*m[3]*m[13]-m[12]*m[1]*m[11]+m[12]*m[3]*m[9];
    inv[13] = m[0]*m[9]*m[14]-m[0]*m[10]*m[13]-m[8]*m[1]*m[14]+m[8]*m[2]*m[13]+m[12]*m[1]*m[10]-m[12]*m[2]*m[9];
    inv[2] = m[1]*m[6]*m[15]-m[1]*m[7]*m[14]-m[5]*m[2]*m[15]+m[5]*m[3]*m[14]+m[13]*m[2]*m[7]-m[13]*m[3]*m[6];
    inv[6] = -m[0]*m[6]*m[15]+m[0]*m[7]*m[14]+m[4]*m[2]*m[15]-m[4]*m[3]*m[14]-m[12]*m[2]*m[7]+m[12]*m[3]*m[6];
    inv[10] = m[0]*m[5]*m[15]-m[0]*m[7]*m[13]-m[4]*m[1]*m[15]+m[4]*m[3]*m[13]+m[12]*m[1]*m[7]-m[12]*m[3]*m[5];
    inv[14] = -m[0]*m[5]*m[14]+m[0]*m[6]*m[13]+m[4]*m[1]*m[14]-m[4]*m[2]*m[13]-m[12]*m[1]*m[6]+m[12]*m[2]*m[5];
    inv[3] = -m[1]*m[6]*m[11]+m[1]*m[7]*m[10]+m[5]*m[2]*m[11]-m[5]*m[3]*m[10]-m[9]*m[2]*m[7]+m[9]*m[3]*m[6];
    inv[7] = m[0]*m[6]*m[11]-m[0]*m[7]*m[10]-m[4]*m[2]*m[11]+m[4]*m[3]*m[10]+m[8]*m[2]*m[7]-m[8]*m[3]*m[6];
    inv[11] = -m[0]*m[5]*m[11]+m[0]*m[7]*m[9]+m[4]*m[1]*m[11]-m[4]*m[3]*m[9]-m[8]*m[1]*m[7]+m[8]*m[3]*m[5];
    inv[15] = m[0]*m[5]*m[10]-m[0]*m[6]*m[9]-m[4]*m[1]*m[10]+m[4]*m[2]*m[9]+m[8]*m[1]*m[6]-m[8]*m[2]*m[5];
    let det = m[0]*inv[0]+m[1]*inv[4]+m[2]*inv[8]+m[3]*inv[12]; det = det ? 1 / det : 0;
    for (let i = 0; i < 16; i++) inv[i] *= det; return inv; },
};

const LINE_MODES = new Set([C.LINES, C.LINE_STRIP, C.LINE_LOOP]);
/* glBegin/glEnd data (n x (xyz rgba nxnynz)) as line segments: n x (p0 xyz, p1 xyz, rgba) */
function lineSegments(mode, d) {
  const n = d.length / 10, step = mode === C.LINES ? 2 : 1, last = mode === C.LINE_LOOP ? n : n - 1;
  const out = new Float32Array(Math.max(0, Math.ceil(last / step)) * 10);
  let w = 0;
  for (let i = 0; i < last; i += step) {
    const a = i * 10, b = ((i + 1) % n) * 10;
    for (let k = 0; k < 3; k++) { out[w + k] = d[a + k]; out[w + 3 + k] = d[b + k]; }
    for (let k = 0; k < 4; k++) out[w + 6 + k] = d[a + 3 + k];
    w += 10;
  }
  return out;
}

class GLPlayer {
  constructor(canvas) {
    const gl = this.gl = canvas.getContext("webgl2", { antialias: true, alpha: false, preserveDrawingBuffer: false });
    if (!gl) throw new Error("WebGL2 is not available");
    this.tri = this._prog(TRI_VS, TRI_FS);
    this.line = this._prog(LINE_VS, LINE_FS);
    this.buffers = new Map();                      // FreeShape buffer id -> WebGLBuffer
    this.scratch = gl.createBuffer();               // immediate-mode data
    this.scratchIdx = gl.createBuffer();
    this.keep = new Map();                          // array -> WebGLBuffer, while the same scene is drawn again
    this.keeping = false; this.again = false;
    this.corners = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 1, 1, 0, -1, 1, 1, 0, 1]), gl.STATIC_DRAW);
    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
  }
  _prog(vs, fs) {
    const gl = this.gl, p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const info = { p, a: {}, u: {} };
    for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES); i < n; i++) {
      const a = gl.getActiveAttrib(p, i); info.a[a.name] = gl.getAttribLocation(p, a.name); }
    for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) {
      const u = gl.getActiveUniform(p, i); info.u[u.name] = gl.getUniformLocation(p, u.name); }
    return info;
  }
  uploadBuffers(list, arrays) {
    const gl = this.gl;
    for (const [id, target, ref] of list) {
      let b = this.buffers.get(id);
      if (!b) { b = gl.createBuffer(); this.buffers.set(id, b); }
      const data = arrays[ref["@"]];
      const t = target === C.ELEMENT_ARRAY_BUFFER ? gl.ELEMENT_ARRAY_BUFFER : gl.ARRAY_BUFFER;
      gl.bindBuffer(t, b);
      gl.bufferData(t, data.byteLength ? data : new Uint8Array(4), gl.STATIC_DRAW);
    }
  }
  deleteBuffers(ids) { for (const id of ids) { const b = this.buffers.get(id); if (b) { this.gl.deleteBuffer(b); this.buffers.delete(id); } } }

  /* A whole frame's ops made ready to be drawn again and again while only the camera moves: each array in place of
     its number, and neighbouring glBegin/glEnd lines of the same width and dashes joined into one draw. */
  prepare(ops, arrays) {
    const out = [], stip = { on: false, v: [1, 0xFFFF] };
    let width = 1, open = null;
    for (const op of ops) {
      const o = op.map((v) => (v && v["@"] !== undefined ? arrays[v["@"]] : v));
      const k = o[0];
      if (k === "imm" && LINE_MODES.has(o[1])) {
        const key = `${width}|${stip.on ? stip.v : ""}`;
        if (!open || open.key !== key) { open = { key, parts: [], n: 0 }; out.push(["segs", open]); }
        const s = lineSegments(o[1], o[2]);
        open.parts.push(s); open.n += s.length;
        continue;
      }
      if (k === "lineWidth") width = o[1];
      else if (k === "stipple") stip.v = [o[1], o[2]];
      else if (k === "en" && o[1] === C.LINE_STIPPLE) stip.on = !!o[2];
      else if (k !== "color" && k !== "pointSize") open = null;      // (these three don't touch lines already begun)
      out.push(o);
    }
    for (const o of out) {
      if (o[0] !== "segs") continue;
      const b = o[1];
      b.data = new Float32Array(b.n);
      let at = 0;
      for (const p of b.parts) { b.data.set(p, at); at += p.length; }
      b.parts = null;
    }
    return out;
  }
  /* Arrays drawn from more than once are kept on the graphics card until the next whole frame. */
  _kept(data, target) {
    let b = this.keep.get(data);
    if (!b) {
      b = this.gl.createBuffer(); this.keep.set(data, b);
      this.gl.bindBuffer(target, b); this.gl.bufferData(target, data, this.gl.STATIC_DRAW);
    } else this.gl.bindBuffer(target, b);
  }
  dropKept() { for (const b of this.keep.values()) this.gl.deleteBuffer(b); this.keep.clear(); }

  play(ops, arrays) {
    const gl = this.gl;
    const S = this.s = {
      proj: M4.id(), mv: M4.id(), mode: C.MODELVIEW, color: [1, 1, 1, 1], en: new Set(), client: new Set(),
      ptr: {}, bound: { [C.ARRAY_BUFFER]: 0, [C.ELEMENT_ARRAY_BUFFER]: 0 }, lineWidth: 1, pointSize: 1,
      stipple: [1, 0xFFFF], light: [{ pos: [0, 0, 1, 0], dif: [1, 1, 1, 1], spec: [1, 1, 1, 1] },
        { pos: [0, 0, 1, 0], dif: [0, 0, 0, 1], spec: [0, 0, 0, 1] }], ambient: [0.2, 0.2, 0.2, 1],
      matSpec: [0, 0, 0, 1], shininess: 0, program: 0, shine: 1, clip: [0, 0, 0, 0], view: [0, 0, 1, 1],
    };
    const arr = (v) => (v && v["@"] !== undefined ? arrays[v["@"]] : v);
    for (const op of ops) {
      const [k, ...a] = op;
      switch (k) {
        case "en": a[1] ? S.en.add(a[0]) : S.en.delete(a[0]);
          if (a[0] === C.BLEND || a[0] === C.DEPTH_TEST || a[0] === C.POLYGON_OFFSET_FILL) a[1] ? gl.enable(a[0]) : gl.disable(a[0]);
          break;
        case "clearColor": gl.clearColor(...a); break;
        case "clear": gl.clear(a[0] & (gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)); break;
        case "viewport": gl.viewport(...a); S.view = a; break;
        case "lineWidth": S.lineWidth = a[0]; break;
        case "pointSize": S.pointSize = a[0]; break;
        case "depthRange": gl.depthRange(a[0], a[1]); break;
        case "depthMask": gl.depthMask(!!a[0]); break;
        case "depthFunc": gl.depthFunc(a[0]); break;
        case "colorMask": gl.colorMask(!!a[0], !!a[1], !!a[2], !!a[3]); break;
        case "polygonOffset": gl.polygonOffset(a[0], a[1]); break;
        case "blendFunc": gl.blendFuncSeparate(a[0], a[1], a[2], a[3]); break;
        case "blendColor": gl.blendColor(...a); break;
        case "stipple": S.stipple = a; break;
        case "ambient": S.ambient = a; break;
        case "light": { const L = S.light[a[0]]; if (!L) break;
          if (a[1] === C.POSITION) { const p = a.slice(2), m = S.mv;   // lights are given in eye space when MV is identity
            L.pos = [m[0]*p[0]+m[4]*p[1]+m[8]*p[2], m[1]*p[0]+m[5]*p[1]+m[9]*p[2], m[2]*p[0]+m[6]*p[1]+m[10]*p[2], 0]; }
          else if (a[1] === C.DIFFUSE) L.dif = a.slice(2); else if (a[1] === C.SPECULAR) L.spec = a.slice(2);
          break; }
        case "material": if (a[0] === C.SPECULAR) S.matSpec = a.slice(1); else if (a[0] === C.SHININESS) S.shininess = a[1]; break;
        case "clipPlane": { const inv = M4.invert(S.mv), p = a;   // plane in eye space: p * inverse(MV)
          S.clip = [0, 1, 2, 3].map((c) => p[0]*inv[c*4] + p[1]*inv[c*4+1] + p[2]*inv[c*4+2] + p[3]*inv[c*4+3]); break; }
        case "matrixMode": S.mode = a[0]; break;
        case "loadIdentity": this._setM(M4.id()); break;
        case "loadMatrix": this._setM(new Float32Array(a)); break;
        case "multMatrix": this._setM(M4.mul(this._m(), new Float32Array(a))); break;
        case "ortho": this._setM(M4.mul(this._m(), M4.ortho(...a))); break;
        case "frustum": this._setM(M4.mul(this._m(), M4.frustum(...a))); break;
        case "translate": this._setM(M4.mul(this._m(), M4.translate(...a))); break;
        case "color": S.color = a; break;
        case "mark": this.keeping = this.again && (a[0] & 1) === 1; break;   // after 1 and 3: what stays the same
        case "segs": this._segments(a[0].data); break;
        case "imm": this._imm(a[0], arr(a[1])); break;
        case "bindBuffer": S.bound[a[0]] = a[1]; break;
        case "client": { const n = { [C.VERTEX_ARRAY]: "v", [C.NORMAL_ARRAY]: "n", [C.COLOR_ARRAY]: "c" }[a[0]];
          if (n) a[1] ? S.client.add(n) : S.client.delete(n); break; }
        case "pointer": S.ptr[a[0]] = { buf: a[2], size: a[1], off: a[3] }; break;
        case "arrayData": S.ptr[a[0]] = { data: arr(a[2]), size: a[1], off: 0 }; break;
        case "drawArrays": this._drawArrays(a[0], a[1], a[2]); break;
        case "drawElements": this._drawElements(a[0], a[1], a[2], null); break;
        case "drawElementsData": this._drawElements(a[0], a[1], 0, arr(a[2])); break;
        case "useProgram": S.program = a[0]; break;
        case "shine": S.shine = a[0]; break;
      }
    }
  }
  _m() { return this.s.mode === C.PROJECTION ? this.s.proj : this.s.mv; }
  _setM(m) { if (this.s.mode === C.PROJECTION) this.s.proj = m; else this.s.mv = m; }

  _bindAttr(loc, ptr, size, stride, extraOff = 0, divisor = 0) {
    const gl = this.gl;
    if (loc === undefined || loc < 0) return;
    if (ptr.data && this.keeping) {
      this._kept(ptr.data, gl.ARRAY_BUFFER);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, stride, extraOff);
    } else if (ptr.data) {                // a plain array: each attribute needs a scratch buffer of its own
      this.attrScratch = this.attrScratch || {};
      const sb = this.attrScratch[loc] || (this.attrScratch[loc] = gl.createBuffer());
      gl.bindBuffer(gl.ARRAY_BUFFER, sb); gl.bufferData(gl.ARRAY_BUFFER, ptr.data, gl.STREAM_DRAW);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, stride, extraOff);
    } else {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers.get(ptr.buf) || null);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, stride, ptr.off + extraOff);
    }
    gl.enableVertexAttribArray(loc); gl.vertexAttribDivisor(loc, divisor);
  }
  _off(loc, ...v) { if (loc === undefined || loc < 0) return; this.gl.disableVertexAttribArray(loc); this.gl.vertexAttribDivisor(loc, 0); this.gl.vertexAttrib4f(loc, ...v); }

  _useTri(isPoint) {
    const gl = this.gl, S = this.s, P = this.tri;
    gl.useProgram(P.p);
    gl.uniformMatrix4fv(P.u.uProj, false, S.proj); gl.uniformMatrix4fv(P.u.uMV, false, S.mv);
    const mode = S.program === 1 ? 2 : S.en.has(C.LIGHTING) ? 1 : 0;
    gl.uniform1i(P.u.uMode, isPoint ? 0 : mode); gl.uniform1f(P.u.uShine, S.shine);
    gl.uniform1f(P.u.uPointSize, S.pointSize); gl.uniform1i(P.u.uRoundPoint, isPoint ? 1 : 0);
    gl.uniform4fv(P.u.uAmbient, S.ambient); gl.uniform4fv(P.u.uMatSpec, S.matSpec); gl.uniform1f(P.u.uShininess, S.shininess);
    S.light.forEach((L, i) => { gl.uniform4fv(P.u[`uL${i}pos`], L.pos); gl.uniform4fv(P.u[`uL${i}dif`], L.dif);
      gl.uniform4fv(P.u[`uL${i}spec`], L.spec); gl.uniform1i(P.u[`uL${i}on`], S.en.has(C.LIGHT0 + i) ? 1 : 0); });
    gl.uniform1i(P.u.uClipOn, S.en.has(C.CLIP_PLANE0) ? 1 : 0); gl.uniform4fv(P.u.uClip, S.clip);
    return P;
  }
  _useLine() {
    const gl = this.gl, S = this.s, P = this.line;
    gl.useProgram(P.p);
    gl.uniformMatrix4fv(P.u.uProj, false, S.proj); gl.uniformMatrix4fv(P.u.uMV, false, S.mv);
    gl.uniform2f(P.u.uView, S.view[2], S.view[3]); gl.uniform1f(P.u.uWidth, Math.max(1, S.lineWidth));
    const st = S.en.has(C.LINE_STIPPLE);
    gl.uniform1i(P.u.uStippleOn, st ? 1 : 0); gl.uniform1i(P.u.uPattern, S.stipple[1]); gl.uniform1f(P.u.uFactor, S.stipple[0]);
    gl.uniform1i(P.u.uClipOn, S.en.has(C.CLIP_PLANE0) ? 1 : 0); gl.uniform4fv(P.u.uClip, S.clip);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.corners);
    gl.vertexAttribPointer(P.a.aCorner, 2, gl.FLOAT, false, 0, 0);
    gl.enableVertexAttribArray(P.a.aCorner); gl.vertexAttribDivisor(P.a.aCorner, 0);
    return P;
  }
  _resetAttribs() { const gl = this.gl; for (let i = 0; i < 6; i++) { gl.disableVertexAttribArray(i); gl.vertexAttribDivisor(i, 0); } }

  // ---- glBegin/glEnd data: n x (xyz rgba nxnynz)
  _imm(mode, d) {
    const gl = this.gl, n = d.length / 10;
    this._resetAttribs();
    if (LINE_MODES.has(mode)) { this._segments(lineSegments(mode, d)); return; }
    const P = mode === C.POINTS ? this._useTri(true) : this._useTri(false);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.scratch); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STREAM_DRAW);
    gl.vertexAttribPointer(P.a.aPos, 3, gl.FLOAT, false, 40, 0); gl.enableVertexAttribArray(P.a.aPos);
    gl.vertexAttribPointer(P.a.aColor, 4, gl.FLOAT, false, 40, 12); gl.enableVertexAttribArray(P.a.aColor);
    if (P.a.aNormal !== undefined) { gl.vertexAttribPointer(P.a.aNormal, 3, gl.FLOAT, false, 40, 28); gl.enableVertexAttribArray(P.a.aNormal); }
    gl.drawArrays(mode, 0, n);
  }
  // segments: n x (p0 xyz, p1 xyz, rgba)
  _segments(f) {
    const gl = this.gl, P = this._useLine(), n = f.length / 10;
    if (!n) return;
    if (this.keeping) this._kept(f, gl.ARRAY_BUFFER);
    else { gl.bindBuffer(gl.ARRAY_BUFFER, this.scratch); gl.bufferData(gl.ARRAY_BUFFER, f, gl.STREAM_DRAW); }
    for (const [name, size, off] of [["aP0", 3, 0], ["aP1", 3, 12], ["aColor", 4, 24]]) {
      gl.vertexAttribPointer(P.a[name], size, gl.FLOAT, false, 40, off);
      gl.enableVertexAttribArray(P.a[name]); gl.vertexAttribDivisor(P.a[name], 1);
    }
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, n);
    this._resetAttribs();
  }
  _drawArrays(mode, first, count) {
    const gl = this.gl, S = this.s, v = S.ptr.v;
    if (!S.client.has("v") || !v || count <= 0) return;
    this._resetAttribs();
    if (mode === C.LINES || mode === C.LINE_STRIP || mode === C.LINE_LOOP) {
      const P = this._useLine();
      const stride = mode === C.LINES ? 24 : 12;
      const inst = mode === C.LINES ? Math.floor(count / 2) : count - 1;
      const base = first * 12;
      this._bindAttr(P.a.aP0, v, 3, stride, base, 1);
      this._bindAttr(P.a.aP1, v, 3, stride, base + 12, 1);
      if (S.client.has("c") && S.ptr.c && S.ptr.c.size >= 3) this._bindAttr(P.a.aColor, S.ptr.c, S.ptr.c.size, S.ptr.c.size * 4 * (stride / 12), first * S.ptr.c.size * 4, 1);
      else this._off(P.a.aColor, ...S.color);
      if (inst > 0) gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, inst);
      this._resetAttribs();
      return;
    }
    const P = this._useTri(mode === C.POINTS);
    this._bindAttr(P.a.aPos, v, 3, 0);
    if (S.client.has("n") && S.ptr.n) this._bindAttr(P.a.aNormal, S.ptr.n, 3, 0); else this._off(P.a.aNormal, 0, 0, 1, 0);
    if (S.client.has("c") && S.ptr.c) this._bindAttr(P.a.aColor, S.ptr.c, S.ptr.c.size, 0); else this._off(P.a.aColor, ...S.color);
    gl.drawArrays(mode, first, count);
    this._resetAttribs();
  }
  _drawElements(mode, count, offset, data) {
    const gl = this.gl, S = this.s, v = S.ptr.v;
    if (!S.client.has("v") || !v || count <= 0) return;
    this._resetAttribs();
    const P = this._useTri(mode === C.POINTS);
    this._bindAttr(P.a.aPos, v, 3, 0);
    if (S.client.has("n") && S.ptr.n) this._bindAttr(P.a.aNormal, S.ptr.n, 3, 0); else this._off(P.a.aNormal, 0, 0, 1, 0);
    if (S.client.has("c") && S.ptr.c) this._bindAttr(P.a.aColor, S.ptr.c, S.ptr.c.size, 0); else this._off(P.a.aColor, ...S.color);
    if (data && this.keeping) { this._kept(data, gl.ELEMENT_ARRAY_BUFFER); offset = 0; }
    else if (data) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.scratchIdx); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, data, gl.STREAM_DRAW); offset = 0; }
    else gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.buffers.get(S.bound[C.ELEMENT_ARRAY_BUFFER]) || null);
    gl.drawElements(mode, count, gl.UNSIGNED_INT, offset);
    this._resetAttribs();
  }
}
window.GLPlayer = GLPlayer;
