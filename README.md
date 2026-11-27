# City 2063

A walled cyberpunk slum city in the desert, built entirely from Python in Blender.

**[Explore it in 3D in your browser](https://codemogger12.github.io/cyberpunk-city-2063/).** Drag to orbit, scroll to zoom, switch between day and night, and jump between 21 camera views.

![The walled city by day](images/day_wide.jpg)

| Day | Night |
|---|---|
| ![City gate by day](images/day_gate.jpg) | ![City gate at night](images/night_gate.jpg) |
| ![Desert dunes](images/day_dunes.jpg) | ![Street at night](images/night_street.jpg) |

## What's in the city

- **The slums:** about 1,500 rundown buildings, tin-shack districts, neon signs, cables and burning barrels, all under a thick lid of smog.
- **The towers:** sky-blue glass skyscrapers rise out of the smog in the centre, with gated sky platforms.
- **The wall:** a 46 m concrete wall rings the whole city, with watchtowers and a fortified gate on every desert highway. Squatter camps huddle against the outside.
- **The desert:** dunes, boulders, wrecks and bare mountains run out to the horizon.

The layout is random but repeatable: change `SEED` and you get a different city.

## Files

| File | What it does |
|---|---|
| `generate_city.py` | Builds the whole city. All settings are at the top: slum size, smog, wall, sun, and more. |
| `make_final.py` | Saves the final day (or `-- night`) city and renders all 21 camera views. |
| `make_progress.py` | Saves the build stages, from a gray clay blockout to the full night city. |
| `make_building_samples.py` | Renders one of each building type. |
| `export_web.py` | Exports the city for the web viewer: `docs/city.glb` plus `docs/city.json`. |
| `models/` | The finished day and night `.blend` files. |
| `docs/` | The 3D website, a three.js viewer served by GitHub Pages. |

## Run it yourself

You need Blender 4.2 or newer; it was made with 5.2.

```bash
blender --python generate_city.py
blender -b --python make_final.py
blender -b --python make_final.py -- night
blender -b --python export_web.py
```

The first command opens the city in Blender. The others run in the background: the day final, the night final, and the web export.

To view the website locally, serve the `docs` folder with any static server and open it in a browser:

```bash
python3 -m http.server 8765 --directory docs
```
