# FreeShape Online

**This is the online version of FreeShape: the whole program running in your web browser, with nothing to
install.** It's the same FreeShape as the desktop program — the same windows, tools and files — built from the same
code.

**▶ [Open FreeShape Online](https://freeshape.github.io/)** — Chrome, Edge or Firefox on Windows, Mac, Linux or a
Chromebook.

Want it on your computer? The desktop program, and its source, is at
**[richiewillmott/FreeShape](https://github.com/richiewillmott/FreeShape)** —
**[⬇ download the latest release](https://github.com/richiewillmott/FreeShape/releases/latest)** for Windows, Mac or
Linux. It starts faster, works fully offline and has simulation.

![FreeShape demo: change a number and the part rebuilds, sketch lines that become surfaces and then a solid, a gear train that turns and explodes, stress and heat simulation, and a 2D drawing](docs/images/freeshape_demo.gif)

## Online and desktop: the differences

- **Starting:** the first visit downloads Python, numpy and the OpenCascade geometry kernel (a few tens of MB) and reloads
  the page once; later visits use the copies your browser kept and take about 20–30 seconds to start.
- **Your files:** **Open** and **Save** use your computer's files, as the desktop does. Settings, recent files and
  plugins are kept by the browser, for this site.
- **Simulation** isn't in the online version yet (its mesher, gmsh, has no browser build); the button says so and
  links to the download.
- **Browsers:** Chrome, Edge or Firefox. Not Safari, and not in a private window.
- **Install it:** in Chrome or Edge, *Install FreeShape* (in the address bar or the ⋮ menu) gives it its own window
  and icon.
- **Visits** are counted with [GoatCounter](https://www.goatcounter.com): no cookies and no personal data.

## What you can do

- **Part Studios** — constrained sketches (splines, conics, DXF and image import …); extrude, revolve, sweep and loft
  as solids, surfaces or thin walls; fillets, chamfers, shell, draft, ribs, holes and real ISO threads; surface tools;
  patterns, mirror, booleans; frames from standard sections with trims, gussets, end caps and a cut list;
  variables with units, including ones *measured from the model*.
- **Assemblies** — Onshape-style mates, sub-assemblies, gear / rack / screw relations, a standard parts library
  (ISO screws, nuts, bearings), exploded views, interference check and bill of materials.
- **Drawings** — projected, section and detail views, dimensions that follow the model, parts lists and balloons;
  export **PDF** or **DXF with real AutoCAD dimensions**.
- **Sheet metal** — flanges, hems, jogs and tabs, exact flat patterns with bend lines, and nesting for laser cutting.
- **Simulation** — stress, deflection and safety factor; heat (in the desktop program only, see above).
- **Configurations, derived parts and version history** — many sizes from one table, and a readable *what changed*
  between any two versions, shown in 3D.
- **Import and export** — STEP (with colours), STL both ways (meshes come in as solids you can model on), BREP, and
  PNG pictures with a transparent background.
- **Plugins and scripts** — Gridfinity bins, timing pulleys, gears, laser-cut boxes and more, or write your own in
  Python ([PLUGINS.md](PLUGINS.md)).
- **In your language** — English, German, Spanish, French, Italian, Japanese, Russian or Simplified Chinese
  (View ▸ Language).

| Part Studio | Assemblies | Drawings |
|:---:|:---:|:---:|
| ![A part in the Part Studio](docs/screenshot.png) | ![A gear assembly](docs/images/assembly.png) | ![A 2D drawing with dimensions](docs/images/drawing.png) |
|    **Sheet metal** | **Stress simulation** | **Heat simulation** |
| ![A sheet metal part and its flat pattern](docs/images/sheet_metal.png) | ![Stress simulation: an aluminium bracket held by its bolt hole, 400 N on its base, coloured by von Mises stress with a safety factor of 2.1](docs/images/simulation_stress.png) | ![Heat simulation: a finned aluminium heatsink with 15 W into its pad, in still air, coloured by temperature, 3.71 °C/W](docs/images/simulation_heat.png) |

## How this repository works

It is FreeShape's own code (`freeshape/`, as the desktop runs it) plus `web/`, which lets it run in a browser: Python
from [Pyodide](https://pyodide.org), OpenCascade from [OCP.wasm](https://pypi.org/project/cadquery-ocp-novtk-OCP.wasm/),
and a stand-in for Qt that draws FreeShape's windows as a web page. Every push to `main` builds it and publishes it on
GitHub Pages (`.github/workflows/pages.yml`). How to try it on your own computer, and how it works inside:
[web/README.md](web/README.md).

## Licence

Free software under the **GNU GPL v3** — use it for anything, share it, change it; if you share a changed version,
share its source too. See [LICENSE](LICENSE). Built on OpenCascade, Pyodide and Qt / PySide6
([THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt)).

Copyright © 2026 Richard Willmott. Made with a lot of help from Claude.
