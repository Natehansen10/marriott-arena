# Marriott Center in 3D

Pick any seat in the arena and look around: https://natehansen10.github.io/marriott-arena/

![The arena on game night](preview.jpg)

**Unofficial fan project.** Not affiliated with, sponsored by or endorsed by Brigham Young University or the Big 12 Conference. Their names are used only to say which building this is. Official logos are left out, and plain lettering stands in for them.

## How it works
- The building is a parametric Blender model, tuned by eye against public photos. Shapes and row counts are estimates.
- Lighting is baked in Blender for two moods: empty arena and game night.
- The page is plain HTML and [three.js](https://threejs.org). About 17,900 seats are drawn as instances.
- Links like `#9/3` open section 9, spot 3.

## Controls
Drag to look, scroll or pinch to zoom, arrow keys to change spot and section, `G` for lighting, `C` for the crowd, `H` for the panel.

## Run it locally
```
python -m http.server 8000
```
Then open http://localhost:8000.

`tools/make_web_copy.py` builds this folder from the working project, which is not public.
