"""Build the public web copy of the arena from the private working project.

    python tools/make_web_copy.py <path to the working project's web folder>

Run from this repo's root. Reads the source folder, never writes to it.
 - school and conference logos are left out; plain lettering takes their place
 - textures are re-encoded (WebP / JPEG) and the arena model is gzipped
"""
import gzip, io, json, re, struct, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = Path(sys.argv[1]), Path(__file__).resolve().parent.parent
NAVY, ROYAL, WHITE, CREAM = (35, 56, 110), (31, 79, 209), (244, 244, 242), (214, 214, 208)


def font(px):
    for f in ("georgiab.ttf", "DejaVuSerif-Bold.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    raise SystemExit("no bold serif font found")


def lettering(size, text, ink, oval=None, bg=(0, 0, 0, 0), box=None, frac=0.5):
    """Text on an optional oval, drawn at 2x and scaled down."""
    w, h = size[0] * 2, size[1] * 2
    im = Image.new("RGBA", (w, h), bg)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = [v * 2 for v in box] if box else (0, 0, w - 1, h - 1)
    if oval:
        d.ellipse((x0, y0, x1, y1), fill=oval)
    f = font(int((y1 - y0) * frac))
    d.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=f, fill=ink, anchor="mm")
    return im.resize(size, Image.LANCZOS)


def save(im, rel, **kw):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, **kw)


def signs():
    save(lettering((460, 285), "MC", WHITE, ROYAL), "signs/oval.webp", lossless=True)
    save(lettering((1840, 1140), "MC", WHITE, NAVY), "signs/court_oval.webp", lossless=True)
    save(lettering((458, 272), "PROVO", WHITE, frac=0.42), "signs/plate.webp", lossless=True)
    save(lettering((1832, 1088), "PROVO", WHITE, frac=0.42), "signs/court_plate.webp", lossless=True)


def floor():
    im = Image.open(SRC / "floors/marriott-floor-4k.png").convert("RGB")
    d = ImageDraw.Draw(im)
    cx, cy, h = 2047, 1073, 470                       # same spots as the decals in the viewer
    w = round(460 * h / 285)
    d.ellipse((cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + 2), fill=NAVY)
    for x0, x1 in ((620, 952), (3145, 3475)):
        d.rectangle((x0 - 8, 980, x1 + 8, 1166), fill=NAVY)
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
    """Shrink the images inside a GLB and swap the aisle logo plate."""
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
            im = lettering((1024, 1024), "MC", (28, 41, 71), CREAM, (28, 41, 71, 255), (80, 243, 944, 780))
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
<link rel="icon" href="signs/oval.webp">""")
    sub("Pick a seat and look around. Fan project, not affiliated with BYU.", f"Pick a seat and look around. {note}")
    sub("  input[type=file] { display: none; }", """  #fan { position: fixed; right: 10px; bottom: 8px; font-size: 11px; color: #c3cde4; text-shadow: 0 1px 2px #000; pointer-events: none; z-index: 1; }
  input[type=file] { display: none; }""")
    sub('<div id="where">', '<div id="fan">Unofficial fan project</div>\n<div id="where">')
    # signs in place of logos
    s = s.replace("brand/byu_y.png", "signs/oval.webp").replace("brand/big12.png", "signs/plate.webp")
    s = s.replace("brand/court_y.png", "signs/court_oval.webp").replace("brand/court_big12.png", "signs/court_plate.webp")
    s = s.replace("floors/marriott-floor-4k.png", "floors/marriott-floor-4k.webp")
    sub("// Logos are the official BYU and Big 12 files in web/brand/ (not redrawn).", "// Plain lettering stands in for the school and conference logos (signs/).")
    sub("// Official BYU oval Y, centered", "// Oval sign, centered")
    sub("// Official Big 12 mark, height h", "// Lettered plate, height h")
    sub("// The center-court Y and the two Big 12 lane marks are separate image planes\n// (official files, web/brand/court_*.png at 4x resolution)",
        "// The center-court oval and the two lane marks are separate image planes\n// (signs/court_*.webp)")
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
    left = re.findall(r"brand/\w+|floors/court-studio\S*", s)
    assert left == ["brand/court_"] or not left, left
    (OUT / "index.html").write_text(s, encoding="utf-8", newline="\n")


signs(); floor(); lightmaps(); viewer()
for f in sorted((SRC / "chairs").glob("*.glb")):
    chair(f)
(OUT / "marriott.glb.gz").write_bytes(gzip.compress((SRC / "marriott.glb").read_bytes(), 9, mtime=0))
for f in ("seat_instances.bin", "seats.json", "lights.json", "portal_signs.json", "build.json"):
    (OUT / f).write_bytes((SRC / f).read_bytes())
(OUT / "floors/floors.json").write_text(json.dumps(
    [{"id": "marriott", "name": "Marriott Center", "file": "floors/marriott-floor-4k.webp"}]))
(OUT / ".nojekyll").touch()
print(f"{sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file() and '.git' not in p.parts) / 1e6:.1f} MB")
