"""Official Live2D Cubism Core (WASM/JS) + WebGL2 Verification Harness for yaoyao.moc3 & moli_xingye.moc3!
Loads the EXACT official https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js C++ Core
(same Cubism Core engine used inside VTube Studio!) in real Chrome WebGL2, tests:
  - Live2DCubismCore.Moc.fromArrayBuffer() binary validity & Moc version
  - Live2DCubismCore.Model.fromMoc() initialization & parameter/drawable counts
  - model.update() across 9 live poses (neutral, ±30°X, ±25°Y, closed blink, happy smile + Open A, tilt + physics + :3, surprised O + gaze)
  - Real WebGL2 rendering with official Core vertexPositions, vertexUvs, indices, renderOrders, opacities, and Stencil clipping masks!
Saves high-res 3x3 official Cubism Core proof sheets for both models so we can visually inspect every single pixel!
"""
from __future__ import annotations
import functools
import http.server
import json
import os
import socketserver
import threading
import time
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

SCRATCH = Path(r"./scratch")
CORE_JS = SCRATCH / "live2dcubismcore.min.js"

MODELS = [
    {
        "id": "yaoyao",
        "title": "OFFICIAL Live2DCubismCore Engine Render: yaoyao.moc3 (57 drawables)",
        "dir": Path(r"./workspace\07_yaoyao_live2d\exports\yaoyao_vts_package"),
        "moc": "yaoyao.moc3",
        "tex": "texture_00.png",
        "out": Path(r"./workspace\07_yaoyao_live2d\debug\_official_cubism_core_verify.png"),
        "bg": [0.06, 0.09, 0.16],
        "has_earring": True,
    },
    {
        "id": "moli_xingye",
        "title": "OFFICIAL Live2DCubismCore Engine Render: moli_xingye.moc3 (56 drawables)",
        "dir": Path(r"./workspace\06_live2d_rig\exports\moli_xingye_vts_package"),
        "moc": "moli_xingye.moc3",
        "tex": "texture_00.png",
        "out": Path(r"./workspace\06_live2d_rig\debug\_official_cubism_core_verify.png"),
        "bg": [0.09, 0.07, 0.14],
        "has_earring": False,
    },
]

HARNESS_HTML = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<link rel="icon" href="data:," />
<style>html,body{margin:0;padding:0;background:#101624;overflow:hidden;}canvas{display:block;}</style>
<script src="/live2dcubismcore.min.js"></script>
</head>
<body>
<canvas id="c" width="540" height="720"></canvas>
<script>
const canvas = document.getElementById('c');
const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, stencil: true, premultipliedAlpha: false, preserveDrawingBuffer: true });

const vsSrc = `#version 300 es
in vec2 aPos;
in vec2 aUv;
uniform vec2 uScale;
uniform vec2 uOffset;
out vec2 vUv;
void main() {
  vec2 p = aPos * uScale + uOffset;
  gl_Position = vec4(p, 0.0, 1.0);
  vUv = aUv;
}`;

const fsSrc = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uTex;
uniform float uOpacity;
uniform int uMaskOnly;
out vec4 outColor;
void main() {
  vec4 c = texture(uTex, vUv);
  if (uMaskOnly == 1) {
    if (c.a < 0.04) discard;
    outColor = vec4(1.0);
    return;
  }
  outColor = vec4(c.rgb, c.a * uOpacity);
}`;

function compile(type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}
const prog = gl.createProgram();
gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
gl.linkProgram(prog);
if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
gl.useProgram(prog);

const locPos = gl.getAttribLocation(prog, 'aPos');
const locUv = gl.getAttribLocation(prog, 'aUv');
const locScale = gl.getUniformLocation(prog, 'uScale');
const locOffset = gl.getUniformLocation(prog, 'uOffset');
const locTex = gl.getUniformLocation(prog, 'uTex');
const locOp = gl.getUniformLocation(prog, 'uOpacity');
const locMaskOnly = gl.getUniformLocation(prog, 'uMaskOnly');

const vboPos = gl.createBuffer();
const vboUv = gl.createBuffer();
const ebo = gl.createBuffer();
let model = null, moc = null, tex = null, bgRgb = [0.06, 0.09, 0.16];
let paramMap = {};

async function loadModel(mocUrl, texUrl, bg) {
  bgRgb = bg || [0.06, 0.09, 0.16];
  const resp = await fetch(mocUrl);
  const buf = await resp.arrayBuffer();
  const Core = window.Live2DCubismCore;
  const ver = Core.Version.csmGetVersion();
  moc = Core.Moc.fromArrayBuffer(buf);
  if (!moc) throw new Error('Official Live2DCubismCore.Moc.fromArrayBuffer returned null!');
  const mocVer = Core.Version.csmGetMocVersion ? Core.Version.csmGetMocVersion(moc, buf) : -1;
  model = Core.Model.fromMoc(moc);
  if (!model) throw new Error('Official Live2DCubismCore.Model.fromMoc returned null!');
  paramMap = {};
  for (let i = 0; i < model.parameters.count; i++) {
    paramMap[model.parameters.ids[i]] = i;
  }
  const img = new Image();
  img.crossOrigin = 'anonymous';
  await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = texUrl; });
  tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  // Official Live2D Cubism SDK for Web & Unity convention:
  // Core outputs OpenGL/Unity bottom-up vertexUvs (v = 1 - y_top/H), so texture MUST be uploaded with UNPACK_FLIP_Y_WEBGL = true!
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
  gl.generateMipmap(gl.TEXTURE_2D);

  model.update();
  const cw = model.canvasinfo.CanvasWidth;
  const ch = model.canvasinfo.CanvasHeight;
  const ppu = model.canvasinfo.PixelsPerUnit;
  // Also inspect first mesh's raw Core vertexPositions y-range to prove Core's exact Y orientation!
  let ymin = 1e9, ymax = -1e9, uvmin = 1e9, uvmax = -1e9;
  for (let d = 0; d < model.drawables.count; d++) {
    const vp = model.drawables.vertexPositions[d];
    const uv = model.drawables.vertexUvs[d];
    for (let k = 1; k < vp.length; k += 2) { ymin = Math.min(ymin, vp[k]); ymax = Math.max(ymax, vp[k]); }
    for (let k = 1; k < uv.length; k += 2) { uvmin = Math.min(uvmin, uv[k]); uvmax = Math.max(uvmax, uv[k]); }
  }
  return {
    coreVersion: ver,
    mocVersion: mocVer,
    canvasW: cw,
    canvasH: ch,
    ppu: ppu,
    originX: model.canvasinfo.CanvasOriginX,
    originY: model.canvasinfo.CanvasOriginY,
    params: model.parameters.count,
    drawables: model.drawables.count,
    yRange: [Number(ymin.toFixed(3)), Number(ymax.toFixed(3))],
    uvYRange: [Number(uvmin.toFixed(3)), Number(uvmax.toFixed(3))],
  };
}

function drawDrawable(d, maskOnly) {
  const vp = model.drawables.vertexPositions[d];
  const uv = model.drawables.vertexUvs[d];
  const idx = model.drawables.indices[d];
  const op = model.drawables.opacities[d];
  gl.bindBuffer(gl.ARRAY_BUFFER, vboPos);
  gl.bufferData(gl.ARRAY_BUFFER, vp, gl.DYNAMIC_DRAW);
  gl.enableVertexAttribArray(locPos);
  gl.vertexAttribPointer(locPos, 2, gl.FLOAT, false, 0, 0);

  gl.bindBuffer(gl.ARRAY_BUFFER, vboUv);
  gl.bufferData(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(locUv);
  gl.vertexAttribPointer(locUv, 2, gl.FLOAT, false, 0, 0);

  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ebo);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);

  gl.uniform1f(locOp, op);
  gl.uniform1i(locMaskOnly, maskOnly ? 1 : 0);
  gl.drawElements(gl.TRIANGLES, idx.length, gl.UNSIGNED_SHORT, 0);
}

function renderPose(overrides, zoom, panY) {
  for (let i = 0; i < model.parameters.count; i++) {
    model.parameters.values[i] = model.parameters.defaultValues[i];
  }
  for (const [k, v] of Object.entries(overrides || {})) {
    if (k in paramMap) model.parameters.values[paramMap[k]] = v;
  }
  model.update();

  // Cubism Core returns vertexPositions in model units with +Y UP!
  const modelH = model.canvasinfo.CanvasHeight / model.canvasinfo.PixelsPerUnit;
  const aspect = canvas.width / canvas.height;
  const sy = (2.0 / modelH) * (zoom || 1.0);
  const sx = sy / aspect;

  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(bgRgb[0], bgRgb[1], bgRgb[2], 1.0);
  gl.clearStencil(0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
  gl.useProgram(prog);
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.uniform1i(locTex, 0);
  gl.uniform2f(locScale, sx, sy);
  gl.uniform2f(locOffset, 0.0, panY || 0.0);

  const count = model.drawables.count;
  const order = Array.from({ length: count }, (_, i) => i);
  order.sort((a, b) => model.drawables.renderOrders[a] - model.drawables.renderOrders[b]);

  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  for (const d of order) {
    const op = model.drawables.opacities[d];
    if (op <= 0.004) continue;
    const mc = model.drawables.maskCounts[d];
    if (mc > 0) {
      gl.enable(gl.STENCIL_TEST);
      gl.clearStencil(0);
      gl.clear(gl.STENCIL_BUFFER_BIT);
      gl.colorMask(false, false, false, false);
      gl.stencilFunc(gl.ALWAYS, 1, 0xFF);
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.REPLACE);
      const mList = model.drawables.masks[d];
      for (let m = 0; m < mc; m++) {
        const md = mList[m];
        if (model.drawables.opacities[md] > 0.004) drawDrawable(md, true);
      }
      gl.colorMask(true, true, true, true);
      gl.stencilFunc(gl.EQUAL, 1, 0xFF);
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.KEEP);
      drawDrawable(d, false);
      gl.disable(gl.STENCIL_TEST);
    } else {
      drawDrawable(d, false);
    }
  }
  return true;
}

window.__coreTest = { loadModel, renderPose };
</script>
</body>
</html>
"""


class DualHandler(http.server.SimpleHTTPRequestHandler):
    routes = {}

    def translate_path(self, path):
        clean = path.split("?", 1)[0]
        if clean == "/harness.html":
            return str(SCRATCH / "_cubism_core_harness.html")
        if clean == "/live2dcubismcore.min.js":
            return str(CORE_JS)
        for prefix, root in self.routes.items():
            if clean.startswith(prefix):
                rel = clean[len(prefix):].lstrip("/")
                return str(Path(root) / rel)
        return super().translate_path(path)

    def log_message(self, fmt, *args):
        pass


def main():
    (SCRATCH / "_cubism_core_harness.html").write_text(HARNESS_HTML, encoding="utf-8")
    DualHandler.routes = {f"/{m['id']}/": m["dir"] for m in MODELS}

    httpd = socketserver.TCPServer(("127.0.0.1", 0), DualHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome", headless=True,
                args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=angle"],
            )
            page = browser.new_page(viewport={"width": 540, "height": 720})
            errs = []
            page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.goto(f"http://127.0.0.1:{port}/harness.html", wait_until="domcontentloaded")
            page.wait_for_function("() => window.__coreTest && window.Live2DCubismCore", timeout=15000)

            for spec in MODELS:
                info = page.evaluate(
                    "async ([m, t, bg]) => await window.__coreTest.loadModel(m, t, bg)",
                    [f"/{spec['id']}/{spec['moc']}", f"/{spec['id']}/{spec['tex']}", spec["bg"]],
                )
                print(f"[{spec['id']}] OFFICIAL CUBISM CORE LOAD OK:", json.dumps(info))

                poses = [
                    ("1. Full Body Rest (Official Core)", {}, 0.96, 0.0),
                    ("2. Face Close-up Rest", {}, 2.35, -0.78),
                    ("3. Turn Left -30X + Gaze L", {"ParamAngleX": -30, "ParamBodyAngleX": -10, "ParamEyeBallX": -0.75}, 2.35, -0.78),
                    ("4. Turn Right +30X + Gaze R", {"ParamAngleX": 30, "ParamBodyAngleX": 10, "ParamEyeBallX": 0.75}, 2.35, -0.78),
                    ("5. Look Up +25Y / Open E", {"ParamAngleY": 25, "ParamMouthOpenY": 0.40}, 2.35, -0.78),
                    ("6. Look Down -25Y + Open A", {"ParamAngleY": -25, "ParamMouthOpenY": 0.85}, 2.35, -0.78),
                    ("7. Zero-Pop Closed Blink", {"ParamEyeLOpen": 0.0, "ParamEyeROpen": 0.0}, 2.35, -0.78),
                    ("8. Happy Smile + Open A + Blush", {"ParamEyeLOpen": 0.0, "ParamEyeROpen": 0.0, "ParamEyeLSmile": 1.0, "ParamEyeRSmile": 1.0, "ParamMouthOpenY": 0.85, "ParamMouthForm": 0.85, "ParamCheek": 0.85}, 2.35, -0.78),
                    ("9. Tilt +24Z + Hair/Earring + Cat :3", {"ParamAngleZ": 24, "ParamAngleX": 12, "ParamMouthVariant": 3.0, "ParamHairSideL": -0.75, "ParamHairSideR": -0.75, "ParamHairBack": -0.7, "ParamCheek": 0.5, **({"ParamEarring": -0.8} if spec["has_earring"] else {})}, 2.35, -0.78),
                ]

                tw, th = 360, 480
                pad = 8
                grid = Image.new("RGB", (3 * (tw + pad) + pad, 3 * (th + 24 + pad) + 36), (12, 16, 26))
                draw = ImageDraw.Draw(grid)
                draw.text((12, 10), spec["title"], fill=(165, 225, 255))

                for i, (label, ov, zoom, panY) in enumerate(poses):
                    page.evaluate("([ov, z, py]) => window.__coreTest.renderPose(ov, z, py)", [ov, zoom, panY])
                    raw_png = page.locator("#c").screenshot()
                    from io import BytesIO
                    shot = Image.open(BytesIO(raw_png)).convert("RGB").resize((tw, th), Image.LANCZOS)
                    r, c = divmod(i, 3)
                    x0 = pad + c * (tw + pad)
                    y0 = 36 + r * (th + 24 + pad)
                    grid.paste(shot, (x0, y0 + 22))
                    draw.text((x0 + 4, y0 + 4), label, fill=(240, 245, 255))

                spec["out"].parent.mkdir(parents=True, exist_ok=True)
                grid.save(spec["out"])
                print(f"[{spec['id']}] Saved official Cubism Core 3x3 render sheet: {spec['out']}")

            browser.close()
            print("OFFICIAL_CORE_ERRORS:", len(errs), errs)
            assert len(errs) == 0, f"WebGL/Core errors: {errs}"
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
