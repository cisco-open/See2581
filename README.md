# See2581 IPC-2581 PCB Viewer

[![Release](https://img.shields.io/github/v/release/cisco-ospo/oss-template?display_name=tag)](CHANGELOG.md)
[![Lint](https://github.com/cisco-ospo/oss-template/actions/workflows/lint.yml/badge.svg?branch=main)](https://github.com/marketplace/actions/super-linter)
[![Contributor-Covenant](https://img.shields.io/badge/Contributor%20Covenant-2.1-fbab2c.svg)](CODE_OF_CONDUCT.md)
[![Maintainer](https://img.shields.io/badge/Maintainer-Cisco-00bceb.svg)](https://opensource.cisco.com)


## About The Project

The See2581 python project is a viewer for IPC-2581 formatted PCB data.  

### Features

- ✅ IPC-2581 viewer: Opens revisions B, B1 and C, with the revision and schema detected automatically.
- ✅ Large-file support: Multi-GB files load through a streaming parser, with progress counters while loading.
- ✅ Layer viewing: Shows conductor, plane, mask, silkscreen, paste, document and board-outline layers. Each layer has its own visibility toggle and color, and the panel offers Separated and Classic stackup views.
- ✅ Negative layers: An option in the View menu shows negative-polarity layers as positive.
- ✅ Drills and backdrills: Plated, non-plated, slot, blind/buried and backdrill holes, with a separate toggle for each type and for each backdrill span.
- ✅ Component outlines: Placed package outlines are drawn for assembly files, with Find Component search and highlighting.
- ✅ Net tools: Find Net, plus click-to-highlight of a whole net across the visible layers.
- ✅ Feature inspection: Click any feature to see its attributes, such as net, component, pin, geometry and dimensions.
- ✅ Board Info: Shows board size, layer count, drill statistics, via counts and the file's identification data.
- ✅ Navigation: Zoom, pan, Fit to Board, Fit to Drawing and an overview panel.
- ✅ Test points and failure heatmap: Test-point overlays on the outer layers, and a failure heatmap by component.
- ✅ Customization: Background and layer colors, font sizes and recent files. Settings persist between sessions.
- ✅ Merge files: Combines fab and assembly files into one board view.



## Table of Contents

- [See2581 IPC-2581 PCB Viewer](#see2581-ipc-2581-pcb-viewer)
  * [About The Project](#about-the-project)
    + [Features](#features)
  * [Table of Contents](#table-of-contents)
  * [1. Getting Started](#1-getting-started)
    + [Prerequisites](#prerequisites)
    + [Installation](#installation)
    + [Setup option 1: Using pip (Recommended)](#setup-option-1--using-pip--recommended-)
    + [Setup option 2: Using requirements.txt](#setup-option-2--using-requirementstxt)
  * [2. Running the Application](#2-running-the-application)
  * [3. Usage](#3-usage)
    + [3.1 Interface Overview](#31-interface-overview)
    + [3.2 Opening Files](#32-opening-files)
      - [Opening the First File](#opening-the-first-file)
      - [Opening a Second File (with One Already Loaded)](#opening-a-second-file--with-one-already-loaded-)
      - [Recent Files History](#recent-files-history)
      - [Supported File Types](#supported-file-types)
    + [3.3 Switching Panel Modes](#33-switching-panel-modes)
    + [3.4 Layer Panel – Separated Mode](#34-layer-panel---separated-mode)
      - [Group Headers](#group-headers)
      - [Collapsible Internal Layer Sections](#collapsible-internal-layer-sections)
    + [3.5 Layer Panel – Classical Mode](#35-layer-panel---classical-mode)
    + [3.6 Layer Visibility & Color Controls](#36-layer-visibility---color-controls)
      - [Per-Layer Row](#per-layer-row)
      - [Resetting Colors](#resetting-colors)
      - [Layer Colors vs. Background](#layer-colors-vs-background)
      - [Test Point Highlights](#test-point-highlights)
      - [Plane Net Transparency](#plane-net-transparency)
      - [Negative-Polarity Plane Rendering](#negative-polarity-plane-rendering)
      - [Document, Silkscreen, and Title Block Rendering](#document--silkscreen--and-title-block-rendering)
    + [3.7 Drill Visualization](#37-drill-visualization)
      - [Changing Drill Colors](#changing-drill-colors)
    + [3.8 Backdrill Spans](#38-backdrill-spans)
    + [3.9 Canvas Navigation](#39-canvas-navigation)
      - [Mouse](#mouse)
      - [Keyboard](#keyboard)
      - [Matplotlib Toolbar](#matplotlib-toolbar)
      - [Fit Commands (View Menu)](#fit-commands--view-menu-)
    + [3.10 Feature Inspection (Click to Query)](#310-feature-inspection--click-to-query-)
      - [Highlighting](#highlighting)
      - [Feature Info Popup Controls](#feature-info-popup-controls)
    + [3.11 Component Tools](#311-component-tools)
      - [Finding Components](#finding-components)
      - [Filtering](#filtering)
      - [Sorting](#sorting)
      - [Selecting a Component](#selecting-a-component)
      - [Closing](#closing)
    + [3.12 Net Tools (Find Net)](#312-net-tools--find-net-)
      - [Opening the Net List](#opening-the-net-list)
      - [Filtering and Selection](#filtering-and-selection)
      - [Layer Semantics (Important)](#layer-semantics--important-)
      - [Scrolling](#scrolling)
    + [3.13 Failure Heatmap](#313-failure-heatmap)
      - [Loading Failure Data](#loading-failure-data)
      - [Heatmap Symbols](#heatmap-symbols)
      - [Heatmap Controls (Left Panel)](#heatmap-controls--left-panel-)
    + [3.14 Board Info](#314-board-info)
      - [Via Counting Rules in Board Info](#via-counting-rules-in-board-info)
    + [3.15 View Menu Reference](#315-view-menu-reference)
    + [3.16 Appearance Customization](#316-appearance-customization)
      - [Background Color](#background-color)
      - [Highlight Color](#highlight-color)
      - [Layer Colors](#layer-colors)
      - [Drill Colors](#drill-colors)
      - [Font Sizes](#font-sizes)
    + [3.17 Settings Persistence](#317-settings-persistence)
  * [4. Roadmap](#4-roadmap)
  * [5. Contributing](#5-contributing)
  * [6. License](#6-license)
  * [7. Contact](#7-contact)

<small><i><a href='http://github.com/3kh0/readme-toc/'>Table of contents generated with readme-toc</a></i></small>




## 1. Getting Started

To get a local copy up and running follow these simple steps.

### Prerequisites

- Python 3.8 or higher
- tkinter 8.6 (patch level 8.6.15 or higher) Bundled with most Python distributions |
- matplotlib  3.10.9 or higher
- numpy  2.4.6 or higher
- lxml 6.1.1 or higher (optional) — faster XML parsing; falls back to stdlib if absent


### Installation

1. Download/clone this repository to a project folder

### Setup option 1: Using pip (Recommended)

2. Install Python 3.8+ from https://www.python.org/downloads/ or from Microsoft Store if using Windows

3. Open Command Prompt or Terminal and run:
```bash
pip install tkinter matplotlib numpy lxml
```

### Setup option 2: Using requirements.txt

2. Open Command Prompt in the application folder and run:
```bash
pip install -r requirements.txt
```

No other installation is required.  The application is a single self-contained script (`See2581.py`).

## 2. Running the Application

**From a terminal:**
```
python See2581.py
python See2581.py path\to\board.xml
```

- If a file path is passed on the command line it is loaded automatically on startup.  
- If no path is given, the app starts without loading a board; use **File -> Open...** (or **Ctrl+O**) to choose a file.  
- Settings are read from `see2581_settings.json` in the same directory as the script.

## 3. Usage

---

### 3.1 Interface Overview

![InterfaceOverview.png](./images/InterfaceOverview.png)

| Region | Purpose |
|---|---|
| **Menu Bar** | File, View, and About |
| **Left Panel** | Layer checkboxes, color swatches, drill controls, find/open buttons, and overview panel |
| **Drawing Canvas** | Matplotlib view of all enabled layers and drills |
| **Matplotlib Toolbar** | Standard Home / Back /Forward / Pan / Zoom / Save controls plus (x,y) Cursor Coordinates and Overview On/Off toggle |
| **Status Bar** | Latest status message (load/render progress, results) |

---

### 3.2 Opening Files

#### Opening the First File

- **Menu:** File → Open…  
- **Keyboard:** Ctrl+O  
- **Button:** 📂 Open File in the left panel  

A standard file-open dialog appears.  Only IPC-2581 `.xml` files are shown by default (all files are also selectable).

Open dialog notes:
- The dialog starts in the last-used folder when available.
- The filename field is preloaded with the previously opened filename when available.
- On some Windows/Tkinter versions, that preloaded filename may not be fully visible in the native filename field.

#### Opening a Second File (with One Already Loaded)

When a file is already open, opening another file shows a three-button dialog:

| Button | Effect |
|---|---|
| **Merge** | Adds layers, drills, and board outline from the new file into the current board.  Duplicate layer names are skipped (not overwritten). |
| **Replace** | Discards the current board and loads the new file fresh. |
| **Cancel** | Closes the dialog; the current file is unchanged. |

**Merge rules:**
- Layers that already exist by name are skipped (existing data is preserved).
- All drills from the new file are always appended.
- All board-outline segments from the new file are always appended.
- The bounding box is recomputed to cover merged data.
- A summary popup lists added layers, skipped layers, and drill / outline counts.

#### Recent Files History

The File menu includes **Recent Files**, which keeps up to 10 files.

| Item | Behavior |
|---|---|
| **File -> Recent Files -> N. filename** | Reopens that file directly |
| **Merge/Replace/Cancel prompt** | Still appears if another board is already open |
| **Missing file entry** | Removed from the list when selected, and a warning is shown |
| **Clear Recent Files** | Empties the recent-file list |

Notes:
- The list is de-duplicated (reopening a file moves it to the top).
- Only existing files are retained when settings are loaded.
- The list is capped to the 10 most recent files.

#### Supported File Types

| File Type | Notes |
|---|---|
| Fabrication (`_fab.xml`) | Contains copper layers, drill data, board outline |
| Assembly (`_assy.xml`) | Contains component placements and package outlines |
| Combined | Files may contain both |

---

### 3.3 Switching Panel Modes

Click the **Classic View / Separated View** toggle button near the top of the left panel.

- The button label shows the *other* mode you would switch to.  
- The panel rebuilds immediately.  
- The preference is saved in `see2581_settings.json` and restored on next launch.

---

### 3.4 Layer Panel – Separated Mode

In **Separated** mode (the default) layers are organized into functional groups:

| Group | Contents |
|---|---|
| **Conductors** | Copper signal layers (TOP, inner signals, BOTTOM) |
| **Planes** | Copper plane layers (power/ground pours). Some fab files embed a stroke-font title block on plane layers (for example `G02`, `G04`); see [Document, Silkscreen, and Title Block Rendering](#document-silkscreen-and-title-block-rendering). |
| **Soldermask** | Top and bottom solder mask layers |
| **Silkscreen** | Top and bottom silkscreen / legend layers |
| **Pastemask** | Top and bottom solder paste layers |
| **Board Outline** | Board edge / routing layers, including `Outline`, `Profile`, and `Datum` |
| **Components** | Component body outlines (assembly files only) |
| **Drill** | Non-backdrill drill holes (Plated, Non-Plated, Slots, Blind/Buried) |
| **Backdrill** | Backdrill holes grouped by span (start → end layer) |
| **Document** | Documentation and drawing layers, including assembly/fab-style layers (for example names/functions containing assy/assembly/fab/drawing). Fab layers such as `fab01` render stroke-font title blocks, drill-table legend symbols, and other annotation geometry. See [Document, Silkscreen, and Title Block Rendering](#document-silkscreen-and-title-block-rendering) for details. |
| **Other** | Any remaining layer function types |

#### Group Headers

Each group has a **group checkbox** (yellow text).  Checking or unchecking it turns all layers in that group on or off at once.  The group checkbox reflects "any layer in the group is visible."

#### Collapsible Internal Layer Sections

For **Conductors** and **Planes**, inner layers (not TOP or BOTTOM) are hidden by default under a **▶ Internal (N)** toggle button.  Click it to expand / collapse.

---

### 3.5 Layer Panel – Classical Mode

In **Classical** mode the panel shows layers in physical top-to-bottom stackup order, mirroring the physical board cross-section:

1. Component outlines – TOP  
2. Pastemask – TOP  
3. Silkscreen – TOP  
4. Soldermask – TOP  
5. Copper – TOP  
6. ▶ Internal copper (collapsible)  
7. Copper – BOTTOM  
8. Soldermask – BOTTOM  
9. Silkscreen – BOTTOM  
10. Pastemask – BOTTOM  
11. Component outlines – BOTTOM  
12. Board Outline (`Outline`, then `Profile`, then `Datum`)  
13. Drill / Backdrill sections  
14. Document / Other sections  

The drill and backdrill sections work identically to Separated mode.

---

### 3.6 Layer Visibility & Color Controls

#### Per-Layer Row

Each layer row contains:

| Element | Purpose |
|---|---|
| **Color swatch** (colored square) | Click to open a color picker for that layer |
| **Side indicator** | ▲ = TOP, ▼ = BOTTOM, ● = INTERNAL, ◆ = ALL, ○ = NONE |
| **Negative marker** | Layer names ending with ` *` are negative-polarity layers |
| **Checkbox** | Toggles that layer's visibility on the canvas |

Layers inside a collapsed **▶ Internal** section can still be toggled individually once the section is expanded.

Performance note:
- Hidden layers are prepared but not fully rendered during initial load.
- The first time you enable a previously hidden layer, the app builds its draw objects on demand, which may add a brief one-time delay for that specific layer.

#### Resetting Colors

**View → Reset Colors to Default** restores all layer and drill colors to the palette defaults that were assigned during file load.  Palette defaults are chosen so each layer color differs from the current canvas background.  This also clears any colors stored in `see2581_settings.json`.

#### Layer Colors vs. Background

See2581 keeps layer feature colors visible by ensuring **no layer swatch equals the canvas background color**.

| When | What happens |
|---|---|
| **File load** | Saved layer colors from `see2581_settings.json` are applied, then any color that matches the background is replaced with the next distinct palette color for that layer type. |
| **Background change** | **View → Background Color…** updates the canvas and automatically adjusts any layer colors that would now match the new background, then redraws. |
| **Reset Colors** | Re-derives palette defaults using the same background-aware rules. |
| **Layer color picker** | If you pick the exact background color, the app substitutes a contrasting black or white instead. |

This prevents invisible layers on common setups such as white ground planes (`G02`, `G04`, …) or white silkscreen on a white canvas. Reloading a board after upgrading applies the fix to previously saved white-on-white settings.

#### Test Point Highlights

If the loaded IPC-2581 data contains features marked as test points (`testPoint="true"`, plus common variants such as `testpoint`/`testpoints`), a **Test Points** control section appears at the **bottom of the left layer panel**.

The section includes:

| Control | Purpose |
|---|---|
| **Top (N)** checkbox | Shows/hides highlights for TOP-side testpoint features |
| **Bottom (N)** checkbox | Shows/hides highlights for BOTTOM-side testpoint features |
| **Top color swatch** | Click to pick the TOP testpoint highlight color |
| **Bottom color swatch** | Click to pick the BOTTOM testpoint highlight color |

Behavior notes:
- Highlights are outline overlays drawn on top of normal layer rendering.
- Top and Bottom can be enabled independently.
- Counts and overlays include only testpoints from outer conductive TOP/BOTTOM layers; internal conductive-layer testpoints are intentionally excluded.
- Colors are persisted in `see2581_settings.json` as `testpoint_top_color` and `testpoint_bot_color`.
- If no testpoints are detected in the file, this section is not shown.

#### Plane Net Transparency

For readability, only **Plane** layers use net-based transparency splitting:

- Non-power plane features: alpha 0.75
- GND / GROUND plane features: alpha 0.15
- Power plane features (for example `PWR_*`, `P5V`, `12V`): alpha 0.25

**Conductor** layers render with uniform transparency and do not use this net-based alpha split.

#### Negative-Polarity Plane Rendering

On negative plane layers, copper is treated as implicit background and pad/void features are classified by pad usage and padstack mapping where available.

- Regular/metal pad content is rendered as copper.
- Antipad/thermal/clearance/void content is rendered as non-copper openings.
- When overlapping occurs, connecting pad copper is drawn last to keep pads legible.

#### Document, Silkscreen, and Title Block Rendering

Several layer types carry stroke-font text (title blocks, legends, tables) as polylines rather than filled polygons:

| Layer type | Typical examples | Rendering behavior |
|---|---|---|
| **Document** | `fab01`, drawing layers | Always uses annotation stroke rendering in the layer's swatch color (or auto-contrast if it matches the background). |
| **Silkscreen** | `sst`, `ssb` | Same annotation stroke path as document layers. If the silkscreen color matches the canvas background, strokes auto-contrast to black or white. |
| **Plane (embedded title block)** | `G02`, `G04`, `G05`, `G07` | Lines tagged with `TEXT` metadata plus nearby frame/grid lines use annotation strokes. If the plane color matches the background, the title block adopts the document layer color. Enable these layers under **Planes** in the left panel (see [Section 5](#5-layer-panel--separated-mode)). |

Notes:
- Annotation strokes are drawn above copper and mask geometry so they remain readable when multiple layers are enabled.
- Stroke width scales with zoom so 5 mil (0.005") lines stay visible at fit view without becoming oversized blobs.
- Normal plane copper and routing lines on these layers still follow negative-layer rules; only title-block annotation geometry uses the special path.

---

### 3.7 Drill Visualization

Drills are shown as filled circles (or polygons for slots) overlaid on the copper layers.

Draw-order note:
- Drills, slots, and backdrills are always rendered above copper, soldermask, and silkscreen layers so they remain visible when other layers are enabled.

| Drill Type | Default Color | Description |
|---|---|---|
| **Plated Through** | Yellow | Plated round through-holes |
| **Non-Plated** | Orange | Non-plated / undrilled round holes |
| **Plated Slot** | Mint green | Plated milled slots |
| **Non-Plated Slot** | Orange-amber | Non-plated milled slots |
| **Blind/Buried** | Lavender | Blind or buried vias |
| **Backdrill** | Bright red | Backdrill holes (see Section 10) |

Each drill type that is present in the loaded file gets its own checkbox row in the **Drill** group.  Only drill types that actually exist in the file are shown.

#### Changing Drill Colors

Click the colored swatch to the left of any drill checkbox to open a color picker for that drill type.

---

### 3.8 Backdrill Spans

Backdrills are grouped by their **start → end layer span** (e.g., `BOTTOM→L10`).  Each unique span gets its own checkbox row inside the collapsible **▶ Spans (N)** section under the **Backdrill** group.

- Spans are sorted **by start-layer first**, then **numerically by end-layer**.  
  - TOP-start spans appear first, then L\<n\>-start spans in numeric order, then BOTTOM-start spans. This preserves sequential lamination drill orders.  
  - Within each start-layer group, end layers are also in numeric order.
- All spans share a single backdrill color (clicking any span swatch changes the color for all backdrills).
- Individual spans can be toggled on/off independently.

The **Backdrill group checkbox** controls all spans at once.

---

### 3.9 Canvas Navigation

#### Mouse

| Action | Effect |
|---|---|
| **Scroll wheel** over canvas | Zoom in/out centered on the cursor position |
| **Scroll wheel** over left panel | Scrolls the layer list |
| **Left-click** on canvas | Queries features at the clicked point (see Section 12) |
| **Right-click** during Pan/Zoom | Cancels the pan or zoom tool |

#### Keyboard

| Action | Effect |
|---|---|
| **Left / Right / Up / Down** | Pans the canvas by 25% of the current viewport in the arrow-key direction when Pan mode is not active |

#### Matplotlib Toolbar

| Button | Shortcut | Action |
|---|---|---|
| 🏠 Home | — | Return to the initial fitted view |
| ◀ Back / ▶ Forward | — | Navigate through the view history |
| ✛ Pan | p | Click-drag to pan; right-click to zoom |
| 🔲 Zoom | o | Click-drag a rectangle to zoom into it |
| 💾 Save | — | Save the current canvas as an image file |

#### Fit Commands (View Menu)

| Command | Effect |
|---|---|
| **Fit to Board** | Zooms to the bounding box of board-edge layers (`Outline`/`Profile`). Falls back to **Fit to Drawing** if no board-edge geometry is present. |
| **Fit to Drawing** | Zooms to encompass all features in all layers. |

---

### 3.10 Feature Inspection (Click to Query)

Left-click anywhere on the canvas (when Pan and Zoom are not active) to query all visible features within ~6 display pixels of the click point.

A floating **Feature Info** popup appears listing every hit.  Each hit shows:

| Feature Type | Information Shown |
|---|---|
| **Drill** | Plating, drill type, X/Y, diameter, name, component, pin, start/end layer, backdrill depth, attributes |
| **Circle Pad** | Layer, function, side, net, component, pin, center X/Y, diameter |
| **Polygon** | Layer, function, side, net, component, width, height, center X/Y |
| **Contour** | Layer, function, side, net, component, width, height, center X/Y |
| **Trace** | Layer, function, side, net, width, length, start/end X/Y, total net length across all layers |
| **Component** | Ref des, package, side, mount type, X/Y, rotation, mirrored, part number, custom attributes |

Trace width note: Feature Info shows **0.0050"** when the IPC source reports a zero or near-zero line width; this matches the visible minimum used on the canvas.

#### Highlighting

The clicked feature is drawn with a colored outline (default: cyan) on top of all layers.  The highlight color is choosable via the **Highlight** swatch in the left panel.

#### Feature Info Popup Controls

| Button | Action |
|---|---|
| **Copy All** | Copies all displayed feature information to the clipboard as plain text |
| **Close** | Closes the popup and clears highlights |

The popup is persistent — clicking elsewhere on the canvas updates its content in place.

---

### 3.11 Component Tools

#### Finding Components

- **View → Find Component…** or **Ctrl+F** or **🔍 Find Component** button.

The **Find Component** window shows all placed components from the loaded assembly file.

| Column | Content |
|---|---|
| **Ref Des** | Component reference designator (e.g., U1, R3) |
| **Side** | TOP or BOTTOM |
| **Type** | SMD or TH (Through-Hole) |
| **Failures** | Count of failures loaded from failure data (see Section Loading Failure Data) |
| **Failure Types** | Comma-separated list of failure type names |

#### Filtering

Type in the filter box to instantly narrow the list.  The filter matches against Ref Des, Side, Type, and Failure Types columns simultaneously.

#### Sorting

Click any column header to sort by that column; click again to reverse the sort order.

#### Selecting a Component

Click any row to:
1. Make the component's outline layer visible if it was hidden.
2. Draw a highlight outline over the component body on the canvas.
3. Open (or update) the Feature Info popup with the component's details.

#### Closing

Click **Close** or dismiss the window.  **Clear Highlight** removes the selection highlight without closing.

---

### 3.12 Net Tools (Find Net)

#### Opening the Net List

- **View -> Find Net...**
- **Keyboard:** Ctrl+N

The **Find Net** popup lists every detected net with:

| Column | Content |
|---|---|
| **Net** | Net name |
| **Features** | Number of matching features across layers/drills |
| **Layers** | Comma-separated list of routed-copper layers for that net |

Notes:
- Ground nets (names containing **GND** or **GROUND**) are intentionally excluded from the Find Net popup list to prevent very large highlight operations from freezing the UI.

#### Filtering and Selection

- Type in the filter box to narrow the net list in real time.
- Click a net row to select it.

When a net is selected:
1. All matching features for that net are highlighted.
2. The Feature Info popup opens (or refreshes) with the selected net details.

#### Layer Semantics (Important)

- The net list **Layers** column intentionally lists **routed-copper layers only**.
- Layers are included when the net has routed copper geometry on that layer (for example traces or copper shapes).
- Layers that only show pad/via connectivity are intentionally excluded from this list.
- Feature popup **Net Layers** follows the same routed-copper rule.

#### Scrolling

- The net list supports both vertical and horizontal scrolling.
- Horizontal scrolling is useful for long net names and long layer lists.

---

### 3.13 Failure Heatmap

The failure heatmap overlays colored symbols on component positions to indicate failure counts from an external data file.

#### Loading Failure Data

1. Open the **Find Component** window.
2. Click **Load Failures…**.
3. Select a tab-separated or comma-separated file.

**File format (required):**
- The file must be tab-separated (`.tsv`/`.txt`) or comma-separated (`.csv`).
- Only the first two columns are required and used:
  1. `defect_type`
  2. `ref_des`
- Extra columns are allowed and ignored.

**How header auto-detection works:**
- The app checks the **first row only**.
- If the **second field** in that first row matches `^[A-Z_]+$` (uppercase letters and underscores only), that row is treated as a header and skipped. A typical reference designator will have an alpha prefix and numeric suffix, i.e., U1.
- Typical detected header example: `DEFECT_TYPE,REF_DES`
- Typical data row example: `SOLDER_BRIDGE,U14`

If your header is not uppercase-with-underscores (for example `RefDes`), it will be treated as data. In that case, rename the header to `REF_DES` (or remove the header row).

#### Heatmap Symbols

| Color | Shape | Failure Count |
|---|---|---|
| Green | Circle | 1 |
| Purple | Triangle | 2 – 5 |
| Yellow | Square | 6 – 10 |
| Pink | Pentagon | 11 – 20 |
| Cyan | Hexagon | 21 – 30 |
| Red | Star | 31+ |

#### Heatmap Controls (Left Panel)

After failure data is loaded a **Failure Heatmap** section appears at the bottom of the left panel:

- **Top / Bottom checkboxes** — show or hide TOP-side / BOTTOM-side symbols independently.  
- **Per-level checkboxes** — each count range (1, 2–5, 6–10, …) can be shown or hidden individually.  
- Components with failure records are highlighted in red in the Find Component list.

---

### 3.14 Board Info

**View → Board Info…** opens a scrollable summary window.

| Section | Information |
|---|---|
| **Identification** | Filename, IPC-2581 revision, Step Name (from StepRef) |
| **Physical** | Number of copper layers, board dimensions (W × H), Datum (`X`, `Y`) |
| **Drill Holes** | Counts by type (plated, non-plated, slots), via sub-counts (blind, buried, VIP/TVIP), and by drill diameter |
| **Backdrills** | Count per span (start → end layer), sorted in the same order as the left panel |
| **Components** | Total count, split by side and mount type (SMD / Through-Hole) |
| **Solderable Pads** | Total pad count estimated from package pin counts, split by side and type |
| **Test Points** | Count by side and type (SMD / through-hole) |

#### Via Counting Rules in Board Info

- **Blind Vias (plated)**
  - Counted when a drill is classified as `BLIND`, is plated, and qualifies as a via.
- **Buried Vias (plated)**
  - Counted when a drill is classified as `BURIED`, is plated, and qualifies as a via.
- **VIP Vias (VIP/TVIP)**
  - Counted when a plated drill matches VIP intent:
    - strict metadata rule: `padUsage="VIA"` and geometry starts with `VIP` or `TVIP`, or
    - parser-propagated VIP flag from copper-layer Set definitions.
- **VIPPO / plated-over**
  - Not reported in Board Info.

**Copy to Clipboard** copies the entire Board Info as plain text.

---

### 3.15 View Menu Reference

| Menu Item | Shortcut | Description |
|---|---|---|
| File -> Recent Files | — | Reopen one of up to 10 recently opened files |
| Fit to Board | — | Zoom to board outline extents |
| Fit to Drawing | — | Zoom to all feature extents |
| Show All Layers | — | Enable every layer and drill checkbox |
| Hide All Layers | — | Disable every layer and drill checkbox |
| Find Component… | Ctrl+F | Open the component search window |
| Find Net… | Ctrl+N | Open the net search/list window |
| Board Info… | — | Open the board summary popup |
| Background Color… | — | Choose the canvas background color |
| Font Sizes… | — | Set font size for the left panel and feature popup |
| Reset Colors to Default | — | Restore all layer and drill colors to palette defaults |

---

### 3.16 Appearance Customization

#### Background Color

**View → Background Color…** opens a color picker.  The chosen color is applied immediately and saved between sessions.

Default at first launch is **black** unless an existing saved setting overrides it.

When the background color changes, any layer whose swatch matched the old or new background is automatically reassigned to a visible palette color before the canvas is redrawn.

#### Highlight Color

The **Highlight:** swatch in the left panel controls the color used to outline clicked features.  Click it to pick a new color.

#### Layer Colors

Click the small colored square next to any layer name in the left panel to open a color picker for that layer.  The new color is applied immediately to all visible features on that layer and saved between sessions.

You cannot set a layer to the exact same color as the canvas background; the app substitutes a contrasting color instead. See [Layer Colors vs. Background](#layer-colors-vs-background) in section Layer Visibility & Color Controls.

#### Drill Colors

Click the colored swatch next to any drill type or backdrill span to change its color.  All backdrill spans share a single color.

#### Font Sizes

**View → Font Sizes…** opens a dialog with two spinboxes:

| Setting | Range | Effect |
|---|---|---|
| Left Panel Font Size | 6 – 20 pt | Scales all checkbox text in the left panel |
| Feature Popup Font Size | 6 – 20 pt | Scales text inside the Feature Info popup |

Click **Apply** to rebuild the panel immediately.

---

### 3.17 Settings Persistence

The file `see2581_settings.json` (created next to `See2581.py`) stores the following between sessions:

| Setting | Saved |
|---|---|
| Window size and position | Yes |
| Canvas background color | Yes |
| Per-layer colors | Yes |
| Drill type colors | Yes |
| Last opened file path | Yes |
| Recent files list (`recent_files`) | Yes (up to 10 existing paths) |
| Auto-load previous file at startup | No |
| Last open-dialog directory | Derived from the last file path |
| Left panel font size | Yes |
| Feature popup font size | Yes |
| Highlight color | Yes |
| Test point highlight colors (Top / Bottom) | Yes |
| Panel mode (Separated / Classical) | Yes |
| Overview visibility (On / Off) | Yes |
| Board-edge visibility (`Outline`, `Profile`, `Datum`) | Yes |

Settings are written whenever the window is closed.  If the settings file is absent or unreadable, all defaults are used.

---


## 4. Roadmap

See the [open issues](https://github.com/github.com/cisco-open/2581check/issues) for a list
of proposed features (and known issues).

## 5. Contributing

Contributions are what make the open source community such an amazing place to
learn, inspire, and create. Any contributions you make are **greatly
appreciated**. For detailed contributing guidelines, please see
[CONTRIBUTING.md](CONTRIBUTING.md)

## 6. License

Distributed under the `Apache 2.0` License. See [LICENSE](LICENSE) for more
information.

## 7. Contact

Terry Hoffman - terhoffm@ciso.com - email

Project Link:
[https://github.com/cisco-open/2581check](https://github.com/cisco-open/See2581)

