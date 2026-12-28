"use strict";
// A small on-device viewer. The exported GLB is independent of this preview.
function orbitViewer(canvas) {
  const gl = canvas.getContext("webgl2", { antialias: true, alpha: true });
  if (!gl) throw Error("WebGL 2 is disabled. You can still save the GLB and open it in Blender.");
  function shader(type, src) {
    const obj = gl.createShader(type);
    gl.shaderSource(obj, src);
    gl.compileShader(obj);
    if (!gl.getShaderParameter(obj, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(obj));
    return obj;
  }
  const program = gl.createProgram();
  gl.attachShader(
    program,
    shader(
      gl.VERTEX_SHADER,
      `#version 300 es
  layout(location=0) in vec3 position;
  layout(location=1) in vec3 normal;
  layout(location=2) in vec4 color;
  uniform vec2 angles;
  uniform vec2 scale;
  uniform vec3 offset;
  out vec3 c;
  void main(){
    vec2 co=cos(angles),si=sin(angles);
    mat3 r=mat3(1,0,0,0,co.y,si.y,0,-si.y,co.y)
           *mat3(co.x,0,-si.x,0,1,0,si.x,0,co.x);
    vec3 p=r*(position-offset);
    vec3 n=normalize(r*normal);
    float light=0.70+0.36*max(dot(n,normalize(vec3(-0.55,0.8,1.0))),0.);
    c=color.rgb*light;
    gl_Position=vec4(p.xy*scale,-p.z*0.33,1.0);
  }`,
    ),
  );
  gl.attachShader(
    program,
    shader(
      gl.FRAGMENT_SHADER,
      `#version 300 es
  precision mediump float;
  in vec3 c;
  out vec4 outColor;
  void main(){outColor=vec4(c,1.0);}`,
    ),
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const vars = ["angles", "scale", "offset"].map((s) => gl.getUniformLocation(program, s));
  const buffers = Array.from({ length: 4 }, () => gl.createBuffer());
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(0, 0, 0, 0);
  let count = 0,
    yaw = 0,
    pitch = 0,
    zoom = 1,
    radius = 1,
    drag = null;
  function draw() {
    if (!count || canvas.hidden || !canvas.clientHeight) return;
    const d = Math.min(devicePixelRatio, 2),
      w = Math.floor(canvas.clientWidth * d),
      h = Math.floor(canvas.clientHeight * d);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.clear(gl.DEPTH_BUFFER_BIT | gl.COLOR_BUFFER_BIT);
    const s = (0.86 * zoom * Math.min(w, h)) / radius;
    gl.uniform2f(vars[0], yaw, pitch);
    gl.uniform2f(vars[1], s / w, s / h);
    gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, 0);
  }
  function reset() {
    yaw = 0;
    pitch = 0;
    zoom = 1;
    draw();
  }
  canvas.onpointerdown = (e) => {
    drag = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (drag) {
      yaw += (e.clientX - drag[0]) * 0.009;
      pitch = Math.max(-1.55, Math.min(1.55, pitch + (e.clientY - drag[1]) * 0.009));
      drag = [e.clientX, e.clientY];
      draw();
    }
  };
  canvas.onlostpointercapture =
    canvas.onpointerup =
    canvas.onpointercancel =
      () => {
        drag = null;
      };
  canvas.onwheel = (e) => {
    e.preventDefault();
    zoom = Math.max(0.4, Math.min(5, zoom * Math.exp(-e.deltaY * 0.001)));
    draw();
  };
  canvas.ondblclick = reset;
  new ResizeObserver(draw).observe(canvas);
  return (data) => {
    const [n, f] = new Uint32Array(data, 0, 2);
    if (8 + 28 * n + 12 * f !== data.byteLength) throw Error("Incomplete preview. Open the GLB file.");
    const vertices = new Float32Array(data, 8, n * 3);
    const low = [Infinity, Infinity, Infinity],
      high = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < vertices.length; i++) {
      let k = i % 3;
      low[k] = Math.min(low[k], vertices[i]);
      high[k] = Math.max(high[k], vertices[i]);
    }
    const center = low.map((x, i) => (x + high[i]) * 0.5);
    gl.uniform3fv(vars[2], center);
    radius = Math.max(...high.map((x, i) => x - center[i]), 0.01);
    [
      vertices,
      new Float32Array(data, 8 + 12 * n, n * 3),
      new Uint8Array(data, 8 + 24 * n, n * 4),
    ].forEach((a, i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffers[i]);
      gl.bufferData(gl.ARRAY_BUFFER, a, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, i === 2 ? 4 : 3, i === 2 ? gl.UNSIGNED_BYTE : gl.FLOAT, i === 2, 0, 0);
    });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers[3]);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(data, 8 + 28 * n, f * 3), gl.STATIC_DRAW);
    count = f * 3;
    reset();
  };
}
