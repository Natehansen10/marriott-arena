"""Build the public web copy of the arena from the private working project.

    python tools/make_web_copy.py <path to the working project's web folder>

Run from this repo's root. Reads the source folder, never writes to it.
 - textures are re-encoded (WebP / JPEG) and the arena model is gzipped
"""
import gzip, io, json, struct, sys, time
from pathlib import Path
from PIL import Image

SRC, OUT = Path(sys.argv[1]), Path(__file__).resolve().parent.parent


def save(im, rel, **kw):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, **kw)


def brand():
    (OUT / "brand").mkdir(exist_ok=True)
    for f in ("byu_y.png", "big12.png", "court_y.png", "court_big12.png"):
        (OUT / "brand" / f).write_bytes((SRC / "brand" / f).read_bytes())


def floor():
    im = Image.open(SRC / "floors/marriott-floor-4k.png").convert("RGB")
    save(im, "floors/marriott-floor-4k.webp", quality=88, method=6)


def lightmaps():
    man = json.loads((SRC / "lightmaps/manifest.json").read_text())
    for mode in ("empty", "game"):
        for name in man["meshes"]:
            im = Image.open(SRC / f"lightmaps/{mode}/{name}.{man['ext']}").convert("RGB")
            save(im, f"lightmaps/{mode}/{name}.webp", quality=93, method=6)
    slim = {"ext": "webp", "scale": man["scale"], "meshes": man["meshes"]}
    (OUT / "lightmaps/manifest.json").write_text(json.dumps(slim))


def chair(path):
    """Shrink the images inside a GLB."""
    b = path.read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + n])
    data = b[28 + n:]
    views = [data[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]] for v in g["bufferViews"]]
    far = path.stem.endswith("lod2")
    for img in g.get("images", []):
        i = img["bufferView"]
        im = Image.open(io.BytesIO(views[i]))
        if img["name"] == "aisle_logo_plate":
            side = 512
        elif img["name"].startswith("number_atlas"):
            side = 256                                # the viewer draws plain plates here
        else:
            side = 512 if far else 1024
        im = im.convert("RGB")
        im.thumbnail((side, side), Image.LANCZOS)
        o = io.BytesIO()
        im.save(o, "JPEG", quality=88, subsampling=0, optimize=True)
        views[i], img["mimeType"] = o.getvalue(), "image/jpeg"
    out = bytearray()
    for v, raw in zip(g["bufferViews"], views):
        out += b"\0" * (-len(out) % 4)
        v["byteOffset"], v["byteLength"] = len(out), len(raw)
        out += raw
    out += b"\0" * (-len(out) % 4)
    g["buffers"] = [{"byteLength": len(out)}]
    j = json.dumps(g, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    p = OUT / "chairs" / path.name
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 28 + len(j) + len(out), len(j), 0x4E4F534A) + j
                  + struct.pack("<II", len(out), 0x004E4942) + bytes(out))


def viewer():
    s = (SRC / "Arena_Viewer.html").read_text(encoding="utf-8")

    def sub(old, new, count=1):
        nonlocal s
        assert s.count(old) == count, f"viewer changed: {s.count(old)}x {old!r}"
        s = s.replace(old, new)

    note = "Unofficial fan project. Not affiliated with or endorsed by BYU or the Big 12."
    sub("<title>Marriott Center Viewer</title>", f"""<title>Marriott Center in 3D</title>
<meta name="description" content="Pick any seat in a 3D fan model of the Marriott Center and look around. {note}">
<meta property="og:title" content="Marriott Center in 3D">
<meta property="og:description" content="Pick any seat and look around. {note}">
<meta property="og:type" content="website">
<meta property="og:url" content="https://natehansen10.github.io/marriott-arena/">
<meta property="og:image" content="https://natehansen10.github.io/marriott-arena/preview.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="brand/byu_y.png">""")
    sub("Pick a seat and look around. Fan project, not affiliated with BYU.", f"Pick a seat and look around. {note}")
    sub("  input[type=file] { display: none; }", """  #fan { position: fixed; right: 10px; bottom: 8px; font-size: 11px; color: #c3cde4; text-shadow: 0 1px 2px #000; pointer-events: none; z-index: 1; }
  input[type=file] { display: none; }""")
    sub('<div id="where">', '<div id="fan">Unofficial fan project</div>\n<div id="where">')
    s = s.replace("floors/marriott-floor-4k.png", "floors/marriott-floor-4k.webp")
    # gzipped model
    sub("new GLTFLoader().loadAsync('marriott.glb' + BUST),", "loadGz('marriott.glb.gz' + BUST).then((b) => new GLTFLoader().parseAsync(b, '')),")
    sub("let PORTAL_LETTERS = [];", """let PORTAL_LETTERS = [];
async function loadGz(url) {
  const r = await fetch(url); if (!r.ok) throw new Error(`${url}: ${r.status}`);
  const b = await r.arrayBuffer(), h = new Uint8Array(b, 0, 2);
  if (h[0] !== 0x1f || h[1] !== 0x8b) return b;       // the server already unpacked it
  return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}""")
    sub("Math.min(devicePixelRatio, 2)", "Math.min(devicePixelRatio, matchMedia('(pointer: coarse)').matches ? 1.5 : 2)")
    # speed: share chair vertices, and only draw when something changed
    sub("import { mergeGeometries } from", "import { mergeGeometries, mergeVertices } from")
    sub("[mergeGeometries(geos), mat]", "[mergeVertices(mergeGeometries(geos)), mat]")
    sub("const clock = new THREE.Clock();", """// Draw only while something moves, loads or was just clicked.
let awake = performance.now() + 3000;
const wake = (ms = 800) => { awake = Math.max(awake, performance.now() + ms); };
for (const ev of ['pointerdown', 'pointermove', 'pointerup', 'wheel', 'keydown', 'click', 'change', 'resize', 'focus', 'hashchange']) addEventListener(ev, () => wake(), { passive: true });
document.addEventListener('visibilitychange', () => wake());
THREE.DefaultLoadingManager.onProgress = () => wake();
THREE.DefaultLoadingManager.onLoad = () => wake();
const clock = new THREE.Clock();""")
    sub("  const dt = Math.min(clock.getDelta(), 0.05);", "  const dt = Math.min(clock.getDelta(), 0.05);\n  if (!fly && !(walk && keys.size) && performance.now() > awake) return;")
    # speed: skip seats and fans outside the view, lighter chairs far away
    sub("const NEAR_LOD = 14;", """const NEAR_LOD = 14, FAR_LOD = 32;
const view = { id: 0, all: false, q: new THREE.Quaternion(9, 9, 9, 9), p: new THREE.Vector3(1e9, 0, 0), k: '', cam: new THREE.PerspectiveCamera(), f: new THREE.Frustum(), v: new THREE.Vector3(),
  update() {
    const k = `${camera.fov.toFixed(1)}/${camera.aspect.toFixed(3)}/${this.all}`;
    if (k === this.k && camera.quaternion.angleTo(this.q) < 0.08 && camera.position.distanceToSquared(this.p) < 0.25) return;
    this.k = k; this.q.copy(camera.quaternion); this.p.copy(camera.position); this.id++;
    const v = THREE.MathUtils.degToRad(camera.fov / 2), h = Math.atan(Math.tan(v) * camera.aspect), pad = (a) => Math.tan(Math.min(1.5, a + 0.14));
    const c = this.cam; c.fov = THREE.MathUtils.radToDeg(Math.atan(pad(v))) * 2; c.aspect = pad(h) / pad(v); c.near = 0.01; c.far = 600; c.updateProjectionMatrix();
    c.quaternion.copy(camera.quaternion); c.position.copy(camera.position).add(this.v.set(0, 0, 2).applyQuaternion(c.quaternion)); c.updateMatrixWorld(true);
    this.f.setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse));
  },
  has(x, y, z) { return this.all || this.f.containsPoint(this.v.set(x, y + 0.6, z)); } };
function farParts(parts) {      // about a third of the detail, for chairs a few pixels tall
  return parts.map(([geo, mat]) => { const n = geo.attributes.position.count; return [n < 60 ? geo : new SimplifyModifier().modify(geo, Math.floor(n * 0.65)), mat]; });
}""")
    sub("import { mergeGeometries, mergeVertices } from", "import { SimplifyModifier } from 'three/addons/modifiers/SimplifyModifier.js';\nimport { mergeGeometries, mergeVertices } from")
    sub("(l) => kitParts(`centurion_${part}_${l}`)));", "(l) => kitParts(`centurion_${part}_${l}`))).then(([a, b]) => [a, b, farParts(b)]);")
    sub("  const last = new THREE.Vector3(1e9, 0, 0);\n", "  let seen = -1;\n")
    sub("    if (!force && cam.distanceToSquared(last) < 1) return;\n    last.copy(cam);\n", "    view.update();\n    if (!force && seen === view.id) return;\n    seen = view.id;\n")
    sub("      const cnt = [0, 0];\n", "      const cnt = [0, 0, 0];\n")
    sub("        const l = dx * dx + dy * dy + dz * dz < r2 ? 0 : 1;", "        if (!view.has(x, y, z)) continue;\n        const d2 = dx * dx + dy * dy + dz * dz, l = d2 < r2 ? 0 : d2 < FAR_LOD * FAR_LOD ? 1 : 2;")
    sub("const CROWD_NEAR = 15, _lastC = new THREE.Vector3(1e9, 0, 0);", "const CROWD_NEAR = 15, _lastC = new THREE.Vector3(1e9, 0, 0);\nlet crowdSeen = -1;")
    sub("  if (!crowd || !crowd.group.visible || camera.position.distanceToSquared(_lastC) < 0.25) return;", "  view.update();\n  if (!crowd || !crowd.group.visible || crowdSeen === view.id) return;\n  crowdSeen = view.id;")
    sub("    s.list.forEach(([, x, y, z], j) => {\n", "    s.list.forEach(([, x, y, z], j) => {\n      if (!view.has(x, y, z)) return;\n")
    # the video boards film the arena from another spot, so draw everyone for that frame
    sub("  if (m !== 'game' || !floorMesh || !seatLOD) return;\n  crowdLOD();", "  if (m !== 'game' || !floorMesh || !seatLOD) return;\n  view.all = true; seatLOD(camera.position); crowdLOD();")
    sub("  renderer.setRenderTarget(rt); renderer.render(scene, cam);\n", "  renderer.setRenderTarget(rt); renderer.render(scene, cam); view.all = false;\n")
    (OUT / "index.html").write_text(s, encoding="utf-8", newline="\n")


brand(); floor(); lightmaps(); viewer()
for f in sorted((SRC / "chairs").glob("*.glb")):
    chair(f)
(OUT / "marriott.glb.gz").write_bytes(gzip.compress((SRC / "marriott.glb").read_bytes(), 9, mtime=0))
for f in ("seat_instances.bin", "seats.json", "lights.json", "portal_signs.json"):
    (OUT / f).write_bytes((SRC / f).read_bytes())
(OUT / "floors/floors.json").write_text(json.dumps(
    [{"id": "marriott", "name": "Marriott Center", "file": "floors/marriott-floor-4k.webp"}]))
(OUT / "build.json").write_text(json.dumps({"stamp": int(time.time())}))
(OUT / ".nojekyll").touch()
print(f"{sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file() and '.git' not in p.parts) / 1e6:.1f} MB")
