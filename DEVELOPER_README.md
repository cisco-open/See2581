# See2581 Developer README

This document explains the functions designed into the app and how they fit together.

## Update Log (2026-12-03)

### Clicked-segment highlight within a highlighted net
- Clicking a trace now draws the whole net in the highlight color and the clicked
  segment(s) on top in a contrasting color (`#FF00FF`, or `#FFFF00` if the highlight
  color is already magenta) with a thicker line (4.5 vs 2.5 pt).
- `_highlight_features(hits, selected=None)` gained the optional `selected` argument;
  the drawing moved into the new `_draw_highlight_hits(hits, HL_COLOR, HL_LW)`.
- New state `_selected_hits` (initialized in `__init__`, cleared by `_clear_highlights`)
  lets re-highlights (e.g. after zoom/redraw) keep the clicked segment emphasized.
- Feature popup field **"Length"** renamed **"Segment Length"** (trace segment info in
  `_find_features_at` and the popup info path) to distinguish it from net length.

## Update Log (2026-11-25)

### Coupon Visibility Fix - Negative-as-Positive Rendering
- **Fixed**: Coupons and test structures on plane layers were invisible when rendering
  negative polarity layers "as positive" (inverted display mode) if they existed outside
  the board boundary.
- **Root Cause**: The base copper rectangle used for negative-as-positive rendering only
  covered board-edge layer features (Outline/Profile/Datum), missing coupons/test
  structures outside the board boundary.
- **Solution**: Modified `_render_layer()` (lines 4745-4780) to compute a merged bounding
  box that includes both board edges AND all current-layer features (polygons, contours,
  circles). The fill_bbox now covers the union of both, ensuring coupons have a copper
  base beneath them when rendering voids.
- **Validation**: Layer G19 on 28-15652-01_fab.xml with 12,031 circles now shows all
  test coupons (TP_L05_ACCU4, TP_L18_ACCU4, TP_L24_ACCU2) correctly when inverted.
- **Side Effects**: None—only affects negative-as-positive rendering; background color
  and native negative rendering preserved; no performance impact.

### Earlier Updates (2026-11-25)
- **Test pads on negative plane layers now correctly display as copper** (through-holes)
  when "Show Negative Layers as Positive" is enabled. Previously, test pads defaulted
  to void classification and remained invisible in inverted view. Now any pad marked
  with `Test Point="Yes"` is forced to `_copper=True` regardless of padUsage, ensuring
  coupons and test points remain visible on inverted negative layers.
- Plane-layer embedded title-block annotation now uses a forced high-contrast
  black/white stroke color when a layer renders in native negative style
  (`polarity="NEGATIVE"` and **Show Negative Layers as Positive** is off).
- Plane-layer title-block/logo polygons that sit near embedded TEXT are now
  routed through the same annotation color path, so the Cisco logo remains
  visible when **Show Negative Layers as Positive** is on.
- Plane-layer title-block/logo contours (including contour cutouts, such as the
  inner hole in the Cisco "o") are now routed through the same annotation color
  path as well.
- Inverted negative rendering now uses full drawing extents (`parser.bbox`)
  instead of board-edge-only extents when creating the base copper fill. This
  ensures coupons and test structures outside the board outline/profile boundaries
  are visible when **Show Negative Layers as Positive** is enabled.
- `_plane_text_color` now accepts a `native_negative` flag and returns
  `_contrasting_color(bg_color)` in that mode, rather than reusing potentially
  low-contrast plane/document swatch colors.
- Added `_partition_title_block_polygons` and updated `_render_layer` to split
  title-block polygons from normal plane copper polygons before negative-layer
  fill rendering.
- `_render_layer` passes the new flag only for native negative rendering, so
  positive rendering and inverted negative rendering preserve existing behavior.

## Update Log (2026-11-17)

- Component placement side is now resolved from the CadData `Layer` definition
  referenced by the component's `layerRef`, instead of requiring the literal
  values `TOP` or `BOTTOM`. A component on `B.Cu` (`side="BOTTOM"`) now lands on
  `__COMP_BOT__`, and one on `F.Cu` (`side="TOP"`) on `__COMP_TOP__`.
- Resolution order: the referenced layer's `side` when it is `TOP` or `BOTTOM`,
  then a literal `TOP`/`BOTTOM` `layerRef`, then `TOP` as the default.
- The component `Side` metadata is normalized to `TOP`/`BOTTOM`, so Board Info
  pad/component counts, Find Component, and the failure heatmap see the same
  value.
- New method `IPC2581Parser._resolve_component_side`, used by
  `_build_component_record`. Layer definitions are parsed before `Step`
  components in both the tree and streaming paths.
- Removed the unused `IPC2581Parser._parse_component_outlines`; component
  outlines are built by `_build_component_outline_layers`.
- Board Info now states that Solderable Pads are derived from component
  package pins rather than solder paste layers.
- Layers with `layerFunction="SOLDERPASTE"` now form their own `Solder Paste`
  group, separate from `PASTEMASK` layers (`Pastemask`). Each header appears only
  when the file has layers of that function. `SOLDERPASTE` also has its own
  entry in `_FUNC_PALETTES` (same colors as `PASTEMASK`) and counts as
  fabrication data in `_infer_data_type_from_layers`.
- In the classical stackup both paste groups share the top/bottom paste
  positions, and each layer keeps its own group for checkbox syncing.
  Previously `SOLDERPASTE` layers (for example KiCad `F.Paste`/`B.Paste`)
  fell into `Other`.
- The layer panel now has a header for every `layerFunction` in the IPC-2581
  B1, C and v4.0.0 schemas. `LAYER_FUNCTION_HEADERS` maps each function to its
  header, and `SYNTHETIC_LAYER_FUNCTION_HEADERS` covers the parser-built
  `PROFILE`, `DATUM` and `COMP_OUTLINE` layers. `PANEL_BASE_GROUPS` lists the
  headers with dedicated handling, in display order.
- `CONDUCTOR`, `SIGNAL`, `CONDFOIL`, `CONDUCTIVE_ADHESIVE` and `MIXED` still
  share `Conductors`, and `PLANE` keeps `Planes`. Every other function gets its
  own header (for example `Glue`, `Courtyard`, `Assembly`, `Rout`). A header is
  shown only when the file has a layer with that function, even if the layer
  has no features.
- `_build_layer_checkboxes` groups by `layerFunction` first. The name-based
  Document check (`asy`, `assy`, `fab` prefixes) now applies only to functions
  that are not in the schemas; Cisco `asy01`/`asy02` layers (`ASSEMBLY`) now
  appear under `Assembly` instead of `Document`.
- Function groups other than conductors, planes, board outline, components,
  drill, backdrill, Document and Other list TOP layers before BOTTOM.
- Dielectric layers (`DIELCORE`, `DIELPREG`) and `DRILL` layers are still not
  listed as layer rows.
- Classical stackup order is now: Courtyard is directly after Comp TOP and
  directly before Comp BOT; Glue is directly after the top paste layer and
  directly before the bottom paste layer; Rout layers follow the Board Outline
  rows. Other function groups follow Document, before Other.
- Verified on `A64-OlinuXino_Rev_G1.xml` (KiCad export): 220 components on
  `__COMP_TOP__` and 231 on `__COMP_BOT__`, with `C25` (`B.Cu`) on the bottom.

## Update Log (2026-10-29)

- Revision-C trace parsing now handles `Line` and `Arc` elements nested in
  `Features/UserSpecial`, matching the existing recursive handling for
  `Polyline`.
- Filled `Contour` and standalone `Polygon` geometry nested in `UserSpecial`
  is also parsed without double-counting polygons contained by contours.
- `SlotCavity` geometry is detected on revision-C `ROUT` layers as well as
  drill layers, including slots encoded as positioned and rotated `Oval`
  primitives.
- Oval slots are polygonized as two semicircular caps connected by straight
  sides, preserving the filled center of the routed slot.
- User-defined hollow circles now honor their XML `FillDesc` and render as
  copper rings; this applies to the slot and via pad definitions in this file.
- Primitive fill follows the placed primitive itself: an explicit
  `FillDesc fillProperty="HOLLOW"` renders hollow, while rectangles, squares,
  circles, ovals, and other primitives without a `FillDesc` render filled.
- Plated slot drill geometry remains solid-filled.
- This fixes missing routed traces and copper fills in
  `A64-OlinuXino_Rev_G1.xml`, along with its plated slots.

## Update Log (2026-10-02)

This section captures navigation/overview UX updates, persisted visibility state, DPI toolbar stability, and left-panel checkbox rendering updates.

### User-facing behavior changes

- Matplotlib toolbar visibility is stable on high-DPI displays (>100% Windows scaling) by reserving toolbar space at the bottom of the canvas panel and refreshing toolbar geometry after scaling changes.
- A board-context overview panel now renders in the left pane (under layer controls) instead of covering the main drawing canvas.
- The overview tracks board-fit extents (Outline/Profile/Datum board edge), with drawing extents used only as fallback when board-edge geometry is absent.
- The overview can be turned on/off from a dedicated **Overview On/Off** toolbar button with high-contrast state colors.
- Overview visibility is now explicit user state (no auto-hide when returning to Fit to Board or Fit to Drawing).
- The Overview On/Off state is persisted across runs.
- Visibility state for `Outline`, `Profile`, and `Datum` is persisted across runs and restored in both Separated and Classical panel modes.
- Profile picking behavior now matches rendering semantics: profile geometry is outline-only for click-hit testing (clicking inside profile interior no longer selects profile outlines).
- Left-panel static controls (Open/Find/Mode/Highlight label) follow panel font size.
- Left-panel checkboxes now use dark-themed scalable glyph rendering (`☐`/`☑`) so checkbox marks scale with font size and retain the original dark panel look.
- Component package outlines now prefer package-level `Package/Outline/Polygon` geometry; `AssemblyDrawing` outline geometry is used only as fallback when package-level outlines are absent.
- A new View-menu toggle allows negative-polarity layers to render with positive-polarity rules for inspection without changing source data.
- Plane-layer `Negative Copper Island` picks no longer attempt to infer or assign nets; users should identify net names by selecting connected plated drills directly.

### Main methods touched

- `See2581App._apply_dpi_scaling`
  - Refreshes toolbar geometry when DPI/scaling changes.
- `See2581App._build_layout`
  - Hosts overview panel in left pane, reserves toolbar row at canvas bottom, adds overview toggle button in toolbar row.
- `See2581App._rebuild_overview_inset` / `_update_overview_inset_visibility`
  - Reworked from in-canvas inset to left-panel overview rendering with board-home extents and explicit toggle state.
- `See2581App._set_overview_visible` / `_toggle_overview_visible`
  - Implements user-controlled overview visibility and toggle button state.
- `See2581App._load_settings` / `_save_settings`
  - Persists `overview_visible` and `special_layer_visibility`.
- `See2581App._visibility_key_for_layer` / `_initial_layer_visibility` / `_collect_special_layer_visibility`
  - Maps and restores persisted visibility for `BOARD_OUTLINE` / `PROFILE` / `DATUM`.
- `See2581App._find_features_at`
  - Uses boundary-only hit tests for profile-layer polygons/contours/circles.
- `See2581App._refresh_left_panel_button_fonts` / `_make_panel_checkbox`
  - Synchronizes left-panel typography and provides scalable dark checkbox rendering.
- `See2581App._build_layer_checkboxes` / `_build_classical_stackup`
  - Uses persisted special-layer visibility defaults and custom scalable checkboxes in both panel modes.
- `IPC2581Parser._extract_package_polys`
  - Prefer package-level outline polygons first and consult `AssemblyDrawing` only as fallback, improving IC body outline rendering in assembly viewers.
- `See2581App._build_menu` / `_toggle_show_negative_as_positive` / `_render_layer`
  - Adds a View checkbutton, persists its state, and conditionally treats `NEGATIVE` layers as positive during rendering.
- `See2581App._find_features_at`
  - Removes plane-island net inference heuristics and keeps island picks geometry-only to avoid ambiguous net attribution.

### Validation

- Editor diagnostics check for `See2581.py` reported no errors after these changes.

## Update Log (2026-09-24)

This section captures Step/Profile parsing and board-edge presentation updates.

### User-facing behavior changes

- A new `Profile` layer is built from `Ecad/CadData/Step/Profile` and shown in the left panel under the `Board Outline` group.
- In **Classic View**, `Profile` is ordered directly below `Outline`.
- `Profile` geometry is rendered as **outline-only** (no polygon fill).
- Profile holes are now parsed from both:
  - `Profile/Contour/Cutout`
  - direct `Profile/Cutout` children (used by some exports, including `28-15743-02_fab.xml`).
- `Fit to Board` and Board Info size bounds now use board-edge layers from both `BOARD_OUTLINE` and `PROFILE` functions.
- Board Info **Identification** now labels StepRef as **Step Name** (instead of Part Number).
- Board Info **Physical** now includes a Datum row directly under Board Size, formatted as `X: <value>, Y: <value>`.
- Datum is now shown as a dedicated, toggleable **Datum** layer under **Board Outline**.
- Board-outline ordering is now `Outline`, then `Profile`, then `Datum`.
- Datum renders with a distinct marker (crosshair + ring) to visually differentiate it from normal feature geometry.
- Component selection from **Find Component** now auto-pans only when the canvas is zoomed in; at full home view it does not pan or zoom.

### Main methods touched

- `IPC2581Parser._parse_step_profile`
  - Adds Profile geometry extraction for polygons, contours, lines, arcs, circles, and direct `Profile/Cutout` loops.
- `IPC2581Parser._ensure_profile_layer`
  - Creates/stitches the synthetic `Profile` layer and inserts it near board-outline layers in `layer_order`.
- `IPC2581Parser._parse_streaming` / `_parse_cad_data_single_pass`
  - Calls Profile parsing when `Step/Profile` is encountered.
- `IPC2581Parser._ensure_datum_layer`
  - Materializes a synthetic `Datum` layer from parsed Datum coordinates and inserts it into board-outline ordering.
- `See2581App._render_layer`
  - Renders `PROFILE` as stroke-only outlines (no face fill).
- `See2581App._render_layer`
  - Renders `DATUM` as a dedicated marker (crosshair + ring) with on/off layer visibility.
- `See2581App._build_layer_checkboxes` / `_build_classical_stackup`
  - Maps `PROFILE` and `DATUM` into `Board Outline` and orders Outline, Profile, Datum.
- `See2581App._fit_view` / `See2581App._show_board_info`
  - Includes both `BOARD_OUTLINE` and `PROFILE` as board-edge sources.
- `See2581App._get_board_edge_bbox` / `_get_board_home_limits`
  - Centralizes board-edge home extent computation for fit and interaction behavior.
- `See2581App._pan_to_point_if_zoomed_in` / `_highlight_component`
  - Re-centers on selected components only when current viewport is tighter than home view.

### Validation

- Verified on `28-15743-02_fab.xml` that the upper-right board hole encoded as direct `Profile/Cutout` is now included in Profile rendering.
- Editor diagnostics check for `See2581.py` reported no errors.

## Update Log (2026-08-18)

This section captures FunctionMode classification refinements, outer-layer testpoint rules, and streaming-load progress feedback.

### User-facing behavior changes

- `FunctionMode` classification is now strict-first: known mode values are mapped directly to app data type, then layer-based inference is used as fallback when the mode is absent/unknown or intentionally unclassified.
- `TEST` and `STENCIL` `FunctionMode` values are classified as `ASSEMBLY`.
- Testpoint counting in the left panel now includes only the outermost conductive `TOP` and `BOTTOM` layers; internal conductive layers are excluded.
- Testpoint overlay rendering now follows the same outer-layer rule as counting, preventing mismatches between totals and highlights.
- Streaming parse mode now shows periodic progress counters (`elements`, `layers`, `drills`) every 1000 end-events during large-file loads.
- Spinner-style status text was removed from streaming progress updates; numeric counters remain.

### Main methods touched

- `FUNCTION_MODE_DATA_TYPE_MAP`
  - Enforces strict mode mapping with `TEST`/`STENCIL` mapped to `ASSEMBLY`.
- `IPC2581Parser._infer_data_type`
  - Applies strict `FunctionMode` mapping first, then falls back to layer inference.
- `See2581App._count_testpoints_by_side`
  - Restricts counting to outermost conductive top/bottom layers.
- `See2581App._render_testpoint_highlights`
  - Restricts highlight rendering to the same outer-layer set.
- `IPC2581Parser._parse_streaming`
  - Emits periodic parse counters while iterating large files.

### Validation

- Post-change diagnostics check for `See2581.py` reported no errors.
- Backup snapshots created before documentation update:
  - `backups/See2581_2026-08-18_11-19-12.py`
  - `backups/DEVELOPER_README_2026-08-18_11-19-12.md`
  - `backups/USER_GUIDE_2026-08-18_11-19-12.md`

## Update Log (2026-08-17)

This section captures line-width normalization, stroke-font annotation rendering, embedded title-block handling on plane layers, and background-distinct default layer colors.

### User-facing behavior changes

- IPC line widths of **0.000"** (and other near-zero values below 0.001") are normalized to **0.005"** (5 mils) during dictionary parsing and shape line-width resolution. Feature Info and canvas rendering now agree on a visible minimum width.
- **Document** and **Silkscreen** layers (`DOCUMENT`, `SILKSCREEN` layer functions) render polyline text and legend strokes with a dedicated annotation path instead of negative-layer `bg_color` line painting.
- Stroke-font title blocks embedded on **negative plane layers** (for example `G02`, `G04`, `G05`, `G07`) are detected via Set metadata `Attributes/TEXT` and rendered with the same annotation stroke path as fab drawing layers.
- Non-`TEXT` title-block frame/grid lines inside the embedded title-block bounding box on plane layers are promoted to the annotation path so they remain visible when the plane layer color matches the canvas background.
- Closed letter loops (`0`, `O`, `D`, etc.) are rendered as **stroke outlines only** (no solid fill of small closed polylines).
- When a plane layer's swatch color equals the canvas background (common with white `#FFFFFF` ground layers), embedded title-block text and frame lines use the **document layer color** (for example `fab01` green) instead of painting invisibly in the background color.
- Document/silkscreen strokes that would match the background are auto-contrasted to black or white for readability.
- Annotation strokes render above copper/mask geometry (`ANNOTATION_ZORDER`) and rescale on zoom via `_stroke_quad_collections`.
- **Layer colors never equal the canvas background:** default palette assignment, saved settings, reset, and background-color changes all ensure each layer swatch color differs from `bg_color`. XML `EntryColor` values that match the background are replaced with the next distinct palette entry; the layer color picker rejects an exact background match by substituting a contrasting color.

### Main methods touched

- `_norm_line_width`
  - Maps `lineWidth < 0.001` to `_ZERO_LINE_WIDTH_FALLBACK` (0.005).
- `IPC2581Parser._parse_dictionaries` (`EntryLineDesc` ingestion)
  - Applies `_norm_line_width` when storing dictionary line widths.
- `IPC2581Parser._resolve_line_width` / `IPC2581Parser._resolve_shape_line_width` (tree and streaming paths)
  - Applies `_norm_line_width` to inline and referenced line descriptions.
- `_stroke_segment_quad`, `_stroke_polyline_quads`, `_build_stroke_quad_verts`
  - Expand IPC polyline segments into filled quads for annotation rendering.
- `_effective_stroke_width`
  - Zoom-aware minimum on-screen stroke width (`MIN_STROKE_PTS`) with a 4× boost cap at fit view.
- `_partition_annotation_lines`
  - Sends all annotation polylines to the stroke-quad path (no closed-path solid fill).
- `_is_text_annotation_meta`, `_partition_lines_by_text`
  - Detect `Attributes/TEXT` Set metadata and split embedded title-block lines from normal plane/copper lines.
- `_lines_data_bbox`, `_polyline_bbox_intersects`, `_partition_title_block_lines`
  - Identify title-block frame/grid lines near embedded `TEXT` geometry on plane layers.
- `_visible_stroke_color`
  - Prevents annotation strokes from using the canvas background color (delegates to `_contrasting_color`).
- `_contrasting_color`, `_pick_palette_color`, `_ensure_distinct_from_bg`
  - Shared helpers for default palette selection and background-distinct layer colors.
- `IPC2581Parser._add_layer_definition`
  - Uses `_pick_palette_color` / `_ensure_distinct_from_bg` when assigning default and XML colors at parse time (against module `BG_COLOR`).
- `See2581App._normalize_layer_colors_for_bg`
  - Reconciles all layer colors against the active canvas background after load, merge, and background-color changes.
- `See2581App._reset_colors`, `See2581App._pick_color`, `See2581App._pick_bg_color`
  - Reset and picker paths use background-aware palette selection; background changes trigger normalization and rerender.
- `See2581App._plane_text_color`
  - Uses document layer color when plane layer color matches background.
- `See2581App._render_layer`
  - Routes document/silkscreen and plane-layer title-block lines through annotation `PolyCollection` rendering; remaining plane lines still use negative-layer `LineCollection` rules.
- `See2581App._update_stroke_quads`, `See2581App._update_lc_widths`
  - Rebuild annotation stroke quads on zoom together with `LineCollection` width updates.

### Constants added

- `_ZERO_LINE_WIDTH_FALLBACK = 0.005`
- `ANNOTATION_ZORDER = 20`
- `MIN_STROKE_PTS = 1.5`
- `ANNOTATION_STROKE_FUNCS = frozenset({"DOCUMENT", "SILKSCREEN"})`

### Validation

- Verified on `28-103953-02_fab.xml`: embedded title block on `G02`/`G04`/`G05`/`G07` (574 `TEXT` lines + 11 frame lines) renders with document color; hollow letter loops; frame lines visible against white background.
- Verified stroke-only rendering removes filled `0`/`O`/`D` artifacts introduced by earlier closed-path fill heuristics.
- Verified white `#FFFFFF` XML/saved plane and silkscreen colors are reassigned to distinct palette colors when the canvas background is white.
- Backup snapshots: `backups/See2581_2026-08-17_22-02-31.py`, `backups/See2581_2026-08-17_22-21-33.py`.

## Update Log (2026-08-13)

This section captures `EntryUser` / `UserSpecial` dictionary parsing updates for fab drawing legend symbols.

### User-facing behavior changes

- Fab and document drawing layers (for example `fab01`) now render drill-table legend symbols referenced by `UserPrimitiveRef`.
- Previously blank symbols built from `EntryUser` entries that use **Polyline**, **Arc**, **Line**, or **Circle** inside `UserSpecial` (crosses, circles, diamonds, etc.) now draw correctly.
- Contour-only `EntryUser` parsing behavior is unchanged.

### Main methods touched

- `IPC2581Parser.__init__`
  - Adds `_user_lines` and `_user_circles` dictionaries alongside `_user_shapes`.
- `IPC2581Parser._resolve_shape_line_width`
  - Resolves line width from inline `LineDesc` or `LineDescRef` on user-shape primitives.
- `IPC2581Parser._collect_user_geometry`
  - Extracts relative polygons, lines, and circles from `UserSpecial`, including geometry nested under `Feature` wrappers per the IPC-2581 schema.
- `IPC2581Parser._parse_dictionary_entry`
  - Replaces contour-only `EntryUser` handling with full `UserSpecial` geometry collection into `_user_shapes`, `_user_lines`, and `_user_circles`.
- `IPC2581Parser._add_std_shape`
  - Falls back to user-shape dictionaries when a standard id is missing but user line/circle data exists.
- `IPC2581Parser._add_user_shape`
  - Renders all three primitive types (polygons, lines, circles) when placing a `UserPrimitiveRef`.

### Validation

- Verified on fab files including `28-13821-07_fab.xml` (`fab01` drill-table symbols) and `28-15743-02_fab.xml`.
- Backup snapshot: `backups/See2581_20260813_140732.py`.

## Update Log (2026-07-02)

This section captures Board Info via-counting updates and VIPPO removal.

## Update Log (2026-08-10)

This section captures IPC-2581 multi-revision and large-file parsing updates.

### User-facing behavior changes

- IPC-2581 revision is auto-detected from the root tag (`revision` or `version`) for B, B1, and C files.
- A schema hint is auto-detected from `xsi:schemaLocation` and shown in Board Info.
- Very large XML files now switch automatically to a streaming parse path to avoid tree-parser failures.
- Geometry naming compatibility improved by accepting either `geometry` or `geometryUsage` attributes.

### Main methods touched

- `IPC2581Parser.parse`
  - Adds root pre-scan and automatic selection between tree parse and streaming parse.
- `IPC2581Parser._prescan_root_metadata`
  - Captures revision and schema hints before full parse.
- `IPC2581Parser._parse_streaming`
  - Parses dictionaries, layers, padstacks, features, drills, and component placement with `iterparse`.
- `IPC2581Parser._parse_dictionary_entry`, `_add_layer_definition`, `_parse_padstack_def`
  - Shared helpers reused by both parse paths.
- `IPC2581Parser._parse_layer_feature` / `_parse_drills_in_layer_feature`
  - Adds attribute normalization for revision compatibility (`geometryUsage` fallback, broader testPoint normalization).
- `See2581App._show_board_info`
  - Displays schema hint alongside revision.

### Validation

- Editor diagnostics check for `See2581.py` reported no errors after updates.
- Parser baseline on `28-13821-07_fab.xml` (revision B) remained stable after the change.

### User-facing behavior changes

- Board Info now reports via sub-counts for:
  - Blind vias (plated)
  - Buried vias (plated)
  - VIP vias (VIP/TVIP)
- VIPPO is no longer counted or displayed.
- VIPPO/plated-over metadata keys are filtered out during parse so they do not appear in feature/drill metadata.

### Board Info counting logic (explicit)

- Candidate vias are first identified by `_is_via(dr)`:
  - `dr.pad_usage` contains `VIA`, or
  - `dr.attributes["Plating Status"]` contains `VIA`, or
  - fallback geometry naming (`Geometry` contains `VIA` or starts with `TPV`/`NPV`/`VIP`).
- Blind via count:
  - Count drills in `via_regular` where `dr.drill_type == "BLIND"` and `dr.plating == "PLATED"`.
- Buried via count:
  - Count drills in `via_regular` where `dr.drill_type == "BURIED"` and `dr.plating == "PLATED"`.
- VIP via count:
  - Count drills where `dr.plating == "PLATED"` and `_is_vip_via(dr)` is true.
  - `_is_vip_via(dr)` returns true when either:
    - parser propagated `dr.attributes["VIP Via"] == "Yes"` (matched from copper Set definitions), or
    - strict rule matches directly on drill metadata: `padUsage == "VIA"` and `Geometry` starts with `VIP` or `TVIP`.
- Backdrills are excluded from these via counts because they are not in `regular`/`via_regular`.

### Metadata filtering details

- `_is_vippo_metadata(name, value)` drops nonstandard attributes containing:
  - `VIPPO`
  - `PLATED OVER`
  - `OVER PLATED`
- Filtering is applied in both parser paths that ingest Set nonstandard attributes:
  - copper feature metadata (`_parse_layer_feature`)
  - drill metadata (`_parse_drills_in_layer_feature`)

### Main methods touched

- `See2581App._show_board_info`
  - Computes and displays blind/buried/VIP counts.
  - Removes VIPPO explicit/heuristic reporting.
- `IPC2581Parser._parse_layer_feature`
  - Filters VIPPO/plated-over nonstandard attributes from Set metadata.
- `IPC2581Parser._parse_drills_in_layer_feature`
  - Filters VIPPO/plated-over nonstandard attributes from drill metadata.
- `_is_vippo_metadata`
  - Shared helper for VIPPO/plated-over metadata filtering.

### Validation

- Editor diagnostics check for `See2581.py` reported no errors after updates.

## Update Log (2026-06-15)

This section captures recent-file history updates.

### User-facing behavior changes

- Added a File -> Recent Files submenu with up to 10 entries.
- Recent entries can be reopened directly from the menu.
- Missing recent-file entries are pruned automatically when selected.
- Added a Clear Recent Files command in the Recent Files submenu.
- Recent file history is persisted in `see2581_settings.json` and restored at startup.
- Negative-polarity layers are visually tagged with a trailing ` *` in the left-panel layer names.

### Main methods touched

- `See2581App._build_menu`
  - Adds the Recent Files submenu under File.
- `See2581App._rebuild_recent_menu`
  - Rebuilds menu items from current history state.
- `See2581App._remember_recent_file`
  - De-duplicates, prepends, and caps history at 10 entries.
- `See2581App._open_recent_file`
  - Reopens selected recent file with existing merge/replace/cancel behavior.
- `See2581App._clear_recent_files`
  - Clears history and persists settings.
- `See2581App._load_settings` / `See2581App._save_settings`
  - Loads/saves `recent_files` and maintains last-file/open-dialog defaults.
- `See2581App._on_load_complete` / `See2581App._on_merge_complete`
  - Pushes successfully loaded files into recent history.
- `See2581App._build_layer_checkboxes` / `See2581App._build_classical_stackup`
  - Appends ` *` to displayed layer labels when `LayerData.polarity == "NEGATIVE"`.

### Validation

- Editor diagnostics check for `See2581.py` reported no errors after the update.

## Update Log (2026-06-12)

This section captures parser/rendering updates implemented today.

### User-facing behavior changes

- Rounded/chamfered Allegro pad entries encoded as `EntryStandard/Contour` (for example `SHAPE_CDN_*`) now render correctly when referenced by `StandardPrimitiveRef`.
- Standard primitive fallback now supports polygonized dictionary shapes, preventing missing-pad visuals when a primitive is present in user-shape form only.

### Main methods touched

- `IPC2581Parser._parse_dictionaries`
  - Adds fallback parsing for `EntryStandard` contour geometry and registers it as `USER_POLY`-backed primitive data.
- `IPC2581Parser._add_std_shape`
  - Adds robust fallback to user-shape geometry when a standard shape id is not present in `_std_shapes`.
  - Adds explicit handling for `USER_POLY` primitives.

### Validation

- Verified by direct code delta against backup snapshot `backups/See2581_20260612_011359.py`.

## Update Log (2026-06-11)

This section captures negative-layer pad/void classification and rendering updates.

### User-facing behavior changes

- Negative-polarity plane rendering now better preserves pad connectivity while keeping antipads/voids open.
- Ambiguous negative-layer pad classification is resolved more safely using pad usage and padstack mappings, reducing incorrect copper fills.

### Main methods touched

- `IPC2581Parser.__init__` / `IPC2581Parser._parse_cad_data_single_pass`
  - Adds and populates `_pad_id_uses` index (`layer_ref -> (shape_id,is_user) -> padUse set`) for fallback pad-use inference.
- `IPC2581Parser._parse_layer_feature`
  - Extends negative-layer pad classification to use:
    - explicit `padUsage` semantics (`REGULAR`/`METAL` vs `ANTIPAD`/`THERMAL`/`CLEARANCE`/`VOID`),
    - padstack geometry mapping by `Set geometry`,
    - layer-wide primitive-id fallback via `_pad_id_uses`.
  - Annotates pad metadata with `_copper` using conservative defaults when mapping is unresolved.
- `See2581App._render_layer`
  - Splits negative-layer polygons/contours/circles into copper vs void groups.
  - Draw order updated to render base copper, then voids, then pad copper so connecting pads remain visible inside larger clearances.

### Validation

- Verified by direct code delta against backup snapshots `backups/See2581_20260611_232911.py` and `backups/See2581_20260612_011359.py`.

## Update Log (2026-06-09)

This section captures layer draw-order and document-grouping updates.

### User-facing behavior changes

- Drills, slots, and backdrills now render above all copper, soldermask, and silkscreen geometry.
- Layer names/functions related to assembly/fab/drawing are grouped under the Document section in both Separated and Classical panel modes.

### Main methods touched

- `See2581App._render_layer`
  - Applies a fixed base z-order for regular layer geometry.
- `See2581App._render_drills`
  - Applies a higher z-order for all drill artists (round holes, slots, and backdrills).
- `See2581App._build_layer_checkboxes`
  - Adds document-like layer classification helper and routes assembly/fab/drawing layers to the Document group.

### Validation

- `get_errors` check for `See2581.py` returned no errors after the patch.

## Update Log (2026-06-04)

This section captures the latest Find Net list behavior and net-layer summary logic updates.

### User-facing behavior changes

- Ground nets (names containing `GND` or `GROUND`) are excluded from the Find Net popup list.
- Net list `Layers` now reflects routed copper presence (traces and copper geometry), not pad/via-only presence.
- Layers that only contain pad-origin features for a net are excluded from the `Layers` summary.

### Main methods touched

- `IPC2581Parser._parse_layer_feature`
  - Marks pad-origin geometry metadata with `_is_pad = True` so downstream summaries can distinguish pad-only presence.
- `See2581App._collect_all_nets`
  - Excludes GND/GROUND nets from the clickable net list.
  - Uses pad-origin filtering when building the `Layers` column so pad/via-only layer appearances are not reported.

### Validation

- `py_compile` completed cleanly after implementing the net-layer and GND-list filtering updates.

## Update Log (2026-06-03)

This section captures significant parser and rendering performance changes.

### User-facing behavior changes

- Faster file load path by consolidating CadData parsing into a single integrated traversal.
- Faster first paint: hidden layers are no longer rendered up front; geometry is created on first toggle-on.
- Merge path now follows the same lazy strategy for newly added hidden layers.

### Main methods touched

- `IPC2581Parser.parse`
  - Parse orchestration now routes CadData work through one single-pass method.
- `IPC2581Parser._parse_cad_data_single_pass`
  - Integrates layer features, drills, package outlines, and component-placement collection in one pass.
- `IPC2581Parser._extract_package_polys`
  - Shared package-outline extraction helper used by the single-pass flow.
- `IPC2581Parser._build_component_record`
  - Normalizes component placement fields for deferred outline construction.
- `IPC2581Parser._build_component_outline_layers`
  - Builds synthetic component outline layers from collected placements.
- `IPC2581Parser._parse_drills_in_layer_feature`
  - Parses drill content while layer features are being traversed.
- `See2581App._render_all`
  - Renders only currently visible layers and defers hidden layers.
- `See2581App._ensure_layer_rendered`
  - On-demand layer artist creation used by visibility toggles.
- `See2581App._toggle_layer`, `See2581App._set_group`, `See2581App._set_all_layers`
  - Ensure deferred layers are created when user turns them on.

### Validation

- `py_compile` completed cleanly after the refactor.
- Runtime parser smoke test succeeded on `28-13821-07_assy.xml`.

## Update Log (2026-05-11)

This section captures the changes implemented today.

### User-facing behavior changes

- Feature info popup is forced topmost (`-topmost`) so it stays visible over the main window.
- Added net-search workflow: **Find Net** popup with live filtering and selection-to-highlight behavior.
- Net popup now supports horizontal scrolling for long net/layer values.
- Net layer summaries are routed-copper-driven:
  - Net list popup `Layers` column uses only layers with routed copper presence (trace/copper geometry) and excludes pad/via-only layer presence.
  - Feature popup `Net Layers` follows the same semantics.
- Feature popup value fields were changed to wrapping labels to prevent clipped text.
- Left-panel mode toggle wording updated to **Classic View** / **Separated View**.

### Main methods touched

- `See2581App._show_net_list`
  - Net-list popup construction, filter interactions, and horizontal scrollbar support.
- `See2581App._collect_all_nets`
  - Net discovery/count logic; layer list records routed-copper layers while excluding pad/via-only layer presence.
- `See2581App._collect_net_hits`
  - Net hit aggregation and post-processing; `Net Layers` computed with the same routed-copper layer semantics.
- `See2581App._highlight_net`, `See2581App._refresh_active_net_highlight`
  - Net selection highlight flow and redraw behavior across visibility changes.
- `See2581App._show_feature_popup`
  - Popup rendering updated to wrap long values and avoid truncation.

### Validation

- Post-change editor diagnostics were checked after each patch cycle and reported clean.
- Operational backups were created in `backups/` with timestamped filenames before/after UI label updates.

## 1. Architecture Overview

The app is implemented in a single file:
- `See2581.py`

Main layers:
1. Module constants and utility functions
2. Data structures (`DrillRecord`, `LayerData`)
3. Parser engine (`IPC2581Parser`)
4. GUI shell (`See2581App`)
5. App entry point (`if __name__ == "__main__": ...`)

## 2. Functional Flow

High-level runtime flow:
1. `See2581App.__init__` builds UI and loads settings (no startup file autoload).
2. `_load_file` starts background parse thread via `_do_load`.
3. `IPC2581Parser.parse` performs staged XML parsing.
4. `_on_load_complete` builds layer controls and renders canvas.
5. User interactions (visibility toggles, clicks, search, heatmap, board info) call dedicated handler functions.

## 3. Module-Level Functions

### Namespace / numeric / geometry helpers
- `ns(local)`
  - Namespaced XML tag helper. Cached with `lru_cache`.
- `_float(s, default=0.0)`
  - Safe float conversion with fallback.
- `_norm_line_width(lw)`
  - Normalizes zero/near-zero IPC `lineWidth` values to 0.005".
- `_stroke_segment_quad`, `_stroke_polyline_quads`, `_build_stroke_quad_verts`
  - Expand polyline segments into filled quads for annotation stroke rendering.
- `_effective_stroke_width(lw, pts_per_inch)`
  - Applies zoom-aware minimum stroke width for annotations.
- `_partition_annotation_lines(lines)`
  - Builds stroke-segment list for annotation layers (stroke-only, no closed-path fill).
- `_is_text_annotation_meta(meta)`, `_partition_lines_by_text(lines)`
  - Detect and split embedded title-block `TEXT` metadata lines.
- `_lines_data_bbox(lines, margin)`, `_polyline_bbox_intersects(xs, ys, bbox)`, `_partition_title_block_lines(text_lines, other_lines, margin)`
  - Locate and promote title-block frame lines on plane layers.
- `_visible_stroke_color(layer_color, bg_color)`
  - Ensures annotation strokes contrast with the canvas background.
- `_contrasting_color(bg_color)`
  - Returns black or white for maximum contrast against a background hex color.
- `_pick_palette_color(func, palette_counters, bg_color)`
  - Selects the next `_FUNC_PALETTES` entry that differs from `bg_color`.
- `_ensure_distinct_from_bg(color, bg_color, func, palette_counters)`
  - Returns `color` unchanged or substitutes the next palette/contrast color.
- `_signed_area_pts(pts)`
  - Signed polygon area via shoelace; used for contour winding.
- `_dist_to_segment(px, py, x0, y0, x1, y1)`
  - Point-to-segment distance for trace hit testing.
- `_rotate_shape(xs, ys, cx, cy, angle_deg, mirror=False)`
  - Applies optional mirror and rotation around center.
- `_parse_poly_coords(elem)`
  - Converts IPC PolyBegin/PolyStepSegment/PolyStepCurve into coordinate lists.

### Net and backdrill helpers
- `_is_gnd_net(meta)`
  - Detects GND/ground nets for reduced-alpha rendering.
- `_is_pwr_net(meta)`
  - Detects power nets (`PWR_`, `P<digit>`, or numeric net names).
- `_span_sort_key(k)`
  - Sort key for backdrill spans. Groups by start layer first, then numeric end-layer ordering.

### Dialog helper
- `_ask_merge_or_replace(parent, open_name, new_name)`
  - Modal UI helper returning `"merge"`, `"replace"`, or `"cancel"`.

## 4. Data Classes

### `DrillRecord`
Container for drill feature data:
- coordinates, diameter, plating, drill type
- start/end layer, backdrill depth
- slot outlines
- metadata (component/pin/pad usage/attributes)

### `LayerData`
Container for per-layer geometry and display properties:
- identity (`name`, `layer_function`, `side`, color)
- polarity (`POSITIVE`/`NEGATIVE`)
- primitive collections (`polygons`, `contours`, `lines`, `circles`)

## 5. Parser Class: `IPC2581Parser`

### Public API
- `parse(self)`
  - Orchestrates full parse pipeline with progress messages.

### Parse stages
- `_parse_header(self, root)`
  - Reads IPC revision, StepRef, and units.
- `_parse_dictionaries(self, root)`
  - Reads line widths, standard primitives, user primitives, and color map.
- `_parse_cad_header(self, root)`
  - Creates `LayerData` entries and display order.
- `_parse_cad_data(self, root)`
  - Backward-compatible wrapper that delegates to the single-pass CadData parser.
- `_parse_cad_data_single_pass(self, root)`
  - Single traversal for padstacks, layer features, drill extraction, package outlines, and component placement collection.
- `_extract_package_polys(self, pkg_el)`
  - Extracts package outline polygons from AssemblyDrawing or package-level fallbacks.
- `_build_component_record(self, comp_el)`
  - Normalizes component placement and metadata used by deferred component-outline synthesis.
- `_build_component_outline_layers(self, comp_records)`
  - Generates synthetic `__COMP_TOP__` and `__COMP_BOT__` layers from collected component records.
- `_parse_layer_feature(self, lf_el, ld)`
  - Core geometry extraction from Set/Features/Pad structures into layer primitives.
- `_parse_drills(self, root)`
  - Legacy full-tree drill parser retained as a compatibility entrypoint.
- `_parse_drills_in_layer_feature(self, lf, layer_ref)`
  - Drill extraction helper invoked inside the single-pass CadData traversal.
- `_norm_backdrill_layer(self, val, top_name, bot_name, conductor_count)`
  - Normalizes backdrill start/end layer names to stable TOP/BOTTOM/internal labels.

### Supporting parser methods
- `_compute_bbox(self)`
  - Computes drawing extents over all parsed geometry.
- `_add_std_shape(self, ld, shape_id, ox, oy, meta=None, rotation=0.0, mirror=False)`
  - Expands standard primitive definitions into concrete geometry.
- `_add_user_shape(self, ld, shape_id, ox, oy, meta=None, rotation=0.0, mirror=False)`
  - Expands user-defined primitive geometry.

## 6. UI Class: `See2581App`

### Lifecycle and persistence
- `__init__(self)`
  - App bootstrap: state, settings, menu, layout, startup file behavior.
- `_load_settings(self)`
  - Loads persisted settings from `see2581_settings.json`.
- `_save_settings(self)`
  - Saves geometry, colors (including testpoint top/bottom colors), fonts, panel mode, and `last_file`.
- `_on_close(self)`
  - Persists settings and closes matplotlib/Tk resources.

### Menu and layout
- `_build_menu(self)`
  - Defines File/View menu items and hotkeys.
- `_build_layout(self)`
  - Builds panel/canvas/toolbar/status bar and input bindings.

### File load and merge workflow
- `_open_file(self)`
  - File picker and merge/replace routing.
- `_load_file(self, path)`
  - Starts async normal load.
- `_do_load(self, path)`
  - Worker-thread parse for normal load.
- `_on_load_complete(self)`
  - Applies colors, rebuilds controls, renders scene, updates status.
- `_load_file_merge(self, path)`
  - Starts async merge load.
- `_do_merge(self, path)`
  - Worker-thread parse for merge source.
- `_on_merge_complete(self, new_parser)`
  - Merges layers/drills/outlines into current parser state.
- `_show_merge_result(self, filename, added, skipped, n_drills=0, n_outline=0)`
  - Displays merge summary popup.

### Layer panel construction
- `_build_layer_checkboxes(self)`
  - Builds separated-mode control tree and drill/backdrill groups.
- `_build_classical_stackup(self, groups, pfs, style_cb, style_grp_cb)`
  - Builds physical top-to-bottom classical stackup UI.
- `_toggle_panel_mode(self)`
  - Switches between separated/classical panel modes.

### Rendering pipeline
- `_render_all(self)`
  - Full redraw pass with lazy layer rendering (visible layers first), then drills, fitting, overlays, and toolbar state.
- `_ensure_layer_rendered(self, name)`
  - Creates matplotlib artists for a layer on demand when it is first enabled.
- `_render_layer(self, ld, visible=True, bg_color="#606060")`
  - Renders one layer with polarity and net-aware alpha behavior (plane-only net alpha split).
  - Document/silkscreen and plane-layer embedded title blocks use annotation stroke quads at `ANNOTATION_ZORDER`.
- `_plane_text_color(self, ld, bg_color)`
  - Chooses document-layer color for plane-layer title blocks when layer color matches background.
- `_normalize_layer_colors_for_bg(self)`
  - Ensures every layer swatch color differs from the active canvas background; updates swatches and `default_color`.
- `_render_drills(self)`
  - Renders drill groups and per-backdrill-span artists.
- `_pts_per_data_inch(self)`
  - Zoom conversion helper for line-width scaling.
- `_update_stroke_quads(self, scale=None)`
  - Rebuilds annotation stroke `PolyCollection` vertices after zoom changes.
- `_update_lc_widths(self, _event=None)`
  - Updates `LineCollection` widths and annotation stroke quads after zoom changes.

### Testpoint overlays
- `_pick_testpoint_color(self, side)`
  - Color picker for TOP/BOTTOM testpoint overlay colors.
- `_is_testpoint_meta(self, meta)`
  - Normalizes and evaluates metadata to determine testpoint features.
- `_count_testpoints_by_side(self)`
  - Counts detected testpoint features by TOP/BOTTOM side.
- `_clear_testpoint_highlights(self)`
  - Removes all currently rendered testpoint overlay artists.
- `_render_testpoint_highlights(self, draw_idle=True)`
  - Draws side-filtered overlay highlights for testpoint-marked geometry.
- `_toggle_testpoint_overlay(self)`
  - Refreshes testpoint overlay visibility from checkbox state.

### Visibility/group controls
- `_toggle_layer(self, name, grp_name="")`
  - Toggles one layer and synchronizes parent group state.
- `_update_drill_visibility(self)`
  - Applies drill/backdrill toggle states to artist visibility.
- `_set_all_layers(self, state)`
  - Global show/hide for all layer and drill categories.
- `_toggle_group(self, grp_name)`
  - Group header click handler.
- `_set_group(self, grp_name, state)`
  - Applies state to one group and associated artists.
- `_toggle_internal(self, grp_name, n_internal, label="Internal")`
  - Expands/collapses internal or span fold sections.

### Color and style controls
- `_pick_bg_color(self)`
  - Canvas background picker.
- `_pick_highlight_color(self)`
  - Selection highlight color picker.
- `_show_font_size_dialog(self)`
  - Dialog for panel/popup font sizes.
- `_pick_color(self, layer_name)`
  - Per-layer color picker.
- `_pick_drill_color(self, key)`
  - Drill/backdrill color picker (backdrill is shared color).
- `_reset_colors(self)`
  - Restores layer and drill colors to defaults.

### View framing and navigation
- `_fit_view(self)`
  - Fits to board-outline extents (fallback to full drawing).
- `_fit_drawing(self)`
  - Fits to full parsed geometry extents.
- `_on_scroll(self, event)`
  - Mouse-wheel zoom on canvas.

### Feature picking and popup
- `_on_click(self, event)`
  - Left-click pick entrypoint.
- `_find_features_at(self, xdata, ydata, tol)`
  - Hit-test visible drills and layer primitives; builds feature info dicts.
- `_highlight_features(self, hits, selected=None)`
  - Draws selection-highlight overlays; `selected` (clicked features within a highlighted net) is drawn on top in a contrasting, thicker outline via `_draw_highlight_hits`.
- `_draw_highlight_hits(self, hits, HL_COLOR, HL_LW)`
  - Adds outline artists for `hits` with the given color and line width; extracted from `_highlight_features` (which owns `draw_idle`).
- `_clear_highlights(self)`
  - Removes highlight artists.
- `_show_feature_popup(self, hits, screen_x, screen_y)`
  - Populates and shows persistent feature info popup.

### Component tools and failure data
- `_show_component_list(self)`
  - Searchable/sortable component browser and selection driver.
- `_highlight_component(self, ref_des)`
  - Highlights selected component geometry and shows component info popup.
- `_load_failure_data(self, path=None)`
  - Imports failure records, updates component list and heatmap.
- `_update_heatmap_panel(self)`
  - Builds left-panel heatmap controls and legend.
- `_render_failure_heatmap(self)`
  - Renders failure symbols over component positions.
- `_get_comp_positions(self)`
  - Maps component refdes to `(x, y, side)`.
- `_apply_heatmap_visibility(self)`
  - Applies top/bottom and level filters to existing heatmap artists.
- `_toggle_heatmap(self)`
  - Top/bottom visibility callback.
- `_toggle_heatmap_level(self)`
  - Per-level visibility callback.

### Board analytics popup
- `_show_board_info(self)`
  - Computes and displays board summary sections:
    - identification
    - physical size / copper layers / datum
    - drill stats and size distribution
    - backdrill span summary
    - component and pad estimates
    - test point counts

## 7. Important State Variables in `See2581App`

Core runtime state:
- `_parser`: active `IPC2581Parser`
- `_artists`: per-layer matplotlib artists
- `_drill_artists`: per-drill/per-span artists
- `_layer_vars`, `_grp_vars`, `_drill_vars`, `_backdrill_vars`: UI visibility variables
- `_line_collections`: line artists + raw widths for zoom-reactive scaling
- `_stroke_quad_collections`: annotation stroke artists + segment data for zoom-reactive quad rebuild
- `_last_file`, `_last_dir`: persisted startup/open behavior
- `_panel_mode`: `"separated"` or `"classical"`
- `_failure_data`, `_heatmap_artists`, `_heatmap_level_vars`: failure visualization state
- `_testpoint_artists`: rendered testpoint overlay artists
- `_testpoint_top_var`, `_testpoint_bot_var`: TOP/BOTTOM testpoint overlay visibility toggles
- `_testpoint_top_color`, `_testpoint_bot_color`: persisted testpoint overlay colors
- `_selected_hits`: clicked feature(s) drawn on top of the net highlight (contrasting color, thicker line); reset by `_clear_highlights` and re-applied when highlights are redrawn

## 8. Key Design Notes

- XML parsing is asynchronous from the GUI thread (`threading.Thread`) to keep UI responsive.
- Geometry is stored in lightweight primitive lists for fast redraw.
- Rendering uses matplotlib collections for batching efficiency.
- Net-based alpha splitting for GND/power is applied to PLANE layers only; CONDUCTOR layers render uniformly.
- Negative-layer rendering distinguishes copper vs clearances.
- Document/silkscreen and embedded plane-layer title blocks bypass negative-layer `bg_color` line painting and use stroke-quad annotation rendering with contrast-aware colors.
- IPC zero line widths are stored and displayed as 0.005" minimum.
- Default and persisted layer colors are kept distinct from the canvas background via palette cycling and `_normalize_layer_colors_for_bg`.
- Backdrill spans are normalized and sorted consistently in both left panel and board info popup.
- Startup does not auto-load the previous file; last path is still persisted for Open dialog defaults.
- Settings are persisted across sessions in `see2581_settings.json`.

## 9. Entry Point

At module end:
- Instantiates `See2581App`
- Runs `mainloop()`
- Handles `KeyboardInterrupt` gracefully

## 10. Appendix: Tabular Function Reference

### 10.1 Module-Level Functions

| Function | Purpose | Primary Inputs | Output / Return | Key Side Effects |
|---|---|---|---|---|
| `ns(local)` | Build namespaced XML tag string | `local: str` | namespaced tag `str` | Cached via `lru_cache` |
| `_float(s, default)` | Safe float parsing | value-like `s`, fallback `default` | `float` | None |
| `_norm_line_width(lw)` | Normalize zero/near-zero IPC line widths | width `float` | `float` | None |
| `_partition_annotation_lines(lines)` | Build annotation stroke segments | line records | `(filled_verts, stroke_segments)` | None |
| `_partition_lines_by_text(lines)` | Split TEXT metadata lines from copper/route lines | line records | `(text_lines, other_lines)` | None |
| `_partition_title_block_lines(text_lines, other_lines, margin)` | Promote title-block frame lines to annotations | text + other line records | `(tb_lines, route_lines)` | None |
| `_visible_stroke_color(layer_color, bg_color)` | Contrast annotation color against background | two color strings | color `str` | None |
| `_contrasting_color(bg_color)` | Black/white contrast color for a background | background hex | color `str` | None |
| `_pick_palette_color(func, palette_counters, bg_color)` | Next palette color distinct from background | function name, counter dict, bg hex | color `str` | Advances `palette_counters` |
| `_ensure_distinct_from_bg(color, bg_color, func, palette_counters)` | Keep layer color visible against background | color, bg, function, counters | color `str` | May advance `palette_counters` |
| `_is_gnd_net(meta)` | Detect GND/ground net | metadata `dict` | `bool` | None |
| `_is_pwr_net(meta)` | Detect power net naming patterns | metadata `dict` | `bool` | None |
| `_span_sort_key(k)` | Backdrill span ordering key | span string (`BACKDRILL:start→end`) | tuple sort key | None |
| `_signed_area_pts(pts)` | Polygon orientation area | point list | signed area `float` | None |
| `_dist_to_segment(...)` | Distance from point to segment | point + segment coords | distance `float` | None |
| `_rotate_shape(...)` | Mirror/rotate shape points | coordinate arrays, center, angle, mirror flag | transformed `xs, ys` | None |
| `_parse_poly_coords(elem)` | Decode IPC poly steps into points | XML polygon element | list of `(x, y)` | None |
| `_ask_merge_or_replace(...)` | Prompt merge/replace/cancel decision | parent widget + file names | `"merge" / "replace" / "cancel"` | Creates modal dialog |

### 10.2 Parser Class (`IPC2581Parser`) Methods

| Method | Purpose | Primary Inputs | Output / Return | Key Side Effects |
|---|---|---|---|---|
| `parse()` | Full parse orchestration | parser state / file path | `None` | Populates all parser structures |
| `_compute_bbox()` | Compute global drawing extents | parsed layers/primitives | `None` | Sets `self.bbox` |
| `_parse_header(root)` | Parse header/unit/revision metadata | XML root | `None` | Sets `units`, `step_ref_name`, `ipc_revision` |
| `_parse_dictionaries(root)` | Parse line/style/shape dictionaries | XML root | `None` | Populates line widths, std/user shapes, color map |
| `_parse_cad_header(root)` | Build layer records and display order | XML root | `None` | Creates `LayerData`, updates `layer_order` |
| `_parse_cad_data(root)` | Parse all CAD feature sets | XML root | `None` | Populates per-layer primitives and padstack defs |
| `_parse_layer_feature(lf_el, ld)` | Parse one LayerFeature block | layer-feature XML + `LayerData` | `None` | Appends polygons, contours, lines, circles |
| `_add_std_shape(...)` | Instantiate standard primitive geometry | layer, shape id, origin, xform/meta | `None` | Appends geometry primitives |
| `_add_user_shape(...)` | Instantiate user-defined geometry | layer, shape id, origin, xform/meta | `None` | Appends polygon primitives |
| `_parse_drills(root)` | Parse holes/slots/backdrills | XML root | `None` | Appends `DrillRecord` entries |
| `_build_component_outline_layers(comp_records)` | Build placed package outlines from collected component records | component record list | `None` | Creates synthetic `__COMP_TOP__/__COMP_BOT__` layers |

### 10.3 UI Class (`See2581App`) Methods

| Method | Purpose | Primary Inputs | Output / Return | Key Side Effects |
|---|---|---|---|---|
| `__init__()` | App bootstrap | none | `None` | Initializes state, UI, and startup behavior (no file autoload) |
| `_load_settings()` | Restore persisted config | settings file | `None` | Loads colors, fonts, mode, last file/dir |
| `_save_settings()` | Persist current config | current app state | `None` | Writes `see2581_settings.json` |
| `_on_close()` | Controlled shutdown | none | `None` | Saves settings, closes figures/window |
| `_build_menu()` | Build menu/hotkeys | none | `None` | Registers commands and key bindings |
| `_build_layout()` | Build panel/canvas/toolbar/status UI | none | `None` | Creates widgets and event routes |
| `_open_file()` | Prompt file open and route merge/replace | user file selection | `None` | Starts load/merge workflow |
| `_load_file(path)` | Start async normal load | file path | `None` | Starts thread, updates status |
| `_do_load(path)` | Worker parse for normal load | file path | `None` | Sets `_parser`, schedules completion callback |
| `_load_file_merge(path)` | Start async merge parse | file path | `None` | Starts merge thread |
| `_do_merge(path)` | Worker parse for merge source | file path | `None` | Schedules `_on_merge_complete` |
| `_on_merge_complete(new_parser)` | Merge parsed data into current board | parsed source parser | `None` | Mutates layers/drills/outline, rerenders |
| `_show_merge_result(...)` | Show merge summary popup | filename + counts/lists | `None` | Opens result dialog |
| `_on_load_complete()` | Finalize successful load | none | `None` | Sets title/last-file, rebuilds controls, renders |
| `_build_layer_checkboxes()` | Build separated-mode control tree | parser layer/drill state | `None` | Recreates layer/group/drill widgets |
| `_build_classical_stackup(...)` | Build classical top-bottom control tree | grouped layers + style | `None` | Recreates alternate panel structure |
| `_toggle_panel_mode()` | Switch panel mode | none | `None` | Saves mode and rebuilds layer panel |
| `_render_all()` | Full scene redraw | parser + UI visibility state | `None` | Rebuilds artists, fits view, draws canvas |
| `_render_layer(ld, visible, bg_color)` | Render one layer | `LayerData`, visible flag, bg color | list of artists | Adds matplotlib collections |
| `_render_drills()` | Render drill categories and spans | parser drill list + vars | `None` | Adds drill artist collections |
| `_pts_per_data_inch()` | Data-to-point scale conversion | current axes transform | `float` | None |
| `_update_stroke_quads(scale)` | Zoom-reactive annotation stroke rebuild | optional scale | scale `float` | Mutates annotation PolyCollection verts |
| `_update_lc_widths(_event)` | Zoom-reactive line width update | optional axis event | `None` | Mutates line collection widths and stroke quads |
| `_plane_text_color(ld, bg_color)` | Title-block color on plane layers | `LayerData`, bg color | color `str` | None |
| `_normalize_layer_colors_for_bg()` | Reconcile all layer colors with canvas bg | parser + `_bg_color` | `None` | Updates layer colors, swatches, `default_color` |
| `_toggle_layer(name, grp_name)` | Toggle one layer visibility | layer name + optional group | `None` | Updates artists and group checkbox state |
| `_update_drill_visibility()` | Apply drill/backdrill visibility vars | current checkbox vars | `None` | Updates drill artists and group states |
| `_set_all_layers(state)` | Global show/hide | `bool` | `None` | Toggles all layer/drill vars and artists |
| `_toggle_group(grp_name)` | Group checkbox handler | group name | `None` | Delegates to `_set_group` |
| `_set_group(grp_name, state)` | Set one group visibility | group name + state | `None` | Updates corresponding sublayers/artists |
| `_toggle_internal(grp_name, n_internal, label)` | Expand/collapse fold section | section id/count/label | `None` | Packs/unpacks internal frame |
| `_pick_bg_color()` | Change canvas background | color picker choice | `None` | Updates figure/axes colors |
| `_pick_highlight_color()` | Change selection highlight color | color picker choice | `None` | Updates swatch and active highlight redraw |
| `_pick_testpoint_color(side)` | Change TOP/BOTTOM testpoint overlay color | side + color picker choice | `None` | Updates testpoint color and rerenders overlay |
| `_show_font_size_dialog()` | Edit panel/popup font sizes | user dialog values | `None` | Updates sizes and rebuilds panel |
| `_pick_color(layer_name)` | Change one layer color | layer name + color choice | `None` | Updates layer artists/swatch |
| `_pick_drill_color(key)` | Change drill or backdrill color | key + color choice | `None` | Updates drill color map and artists |
| `_reset_colors()` | Restore default palette colors | none | `None` | Resets layer/drill colors and redraws |
| `_fit_view()` | Fit extents to board outline | current geometry | `None` | Sets axis limits |
| `_fit_drawing()` | Fit extents to all geometry | current geometry/bbox | `None` | Sets axis limits |
| `_on_scroll(event)` | Mouse wheel zoom | matplotlib event | `None` | Updates axis limits and redraws |
| `_is_testpoint_meta(meta)` | Determine whether metadata marks a testpoint | metadata dict | `bool` | None |
| `_count_testpoints_by_side()` | Count testpoint features per side | parsed layers + metadata | tuple | None |
| `_clear_testpoint_highlights()` | Remove testpoint overlay artists | none | `None` | Removes testpoint artists |
| `_render_testpoint_highlights(draw_idle=True)` | Render side-filtered testpoint overlays | checkbox state + parsed geometry | `None` | Adds/removes testpoint artists |
| `_toggle_testpoint_overlay()` | Testpoint visibility callback | none | `None` | Rerenders testpoint overlay |
| `_on_click(event)` | Canvas pick entrypoint | matplotlib click event | `None` | Performs hit-test and opens popup |
| `_find_features_at(x, y, tol)` | Collect clicked-feature metadata | coordinates + tolerance | list of feature dicts | Computes hit metadata and net summaries |
| `_highlight_features(hits, selected=None)` | Draw selected feature outlines (net in highlight color, clicked segment on top in contrasting color) | hit list, optional selected list | `None` | Adds highlight artists |
| `_draw_highlight_hits(hits, HL_COLOR, HL_LW)` | Add outline artists for a hit list in a given color/width | hit list, color, line width | `None` | Adds highlight artists (no redraw) |
| `_clear_highlights()` | Remove selection highlights | none | `None` | Removes highlight artists |
| `_show_feature_popup(hits, screen_x, screen_y)` | Show/update feature info window | hit list + screen position | `None` | Opens/updates popup widgets |
| `_show_component_list()` | Component browser/search popup | parser component layers | `None` | Builds searchable/sortable tree view |
| `_highlight_component(ref_des)` | Highlight one component in canvas | refdes string | `None` | Ensures layer visible and draws component highlight |
| `_load_failure_data(path=None)` | Import external failure records | optional file path | `None` | Updates failure store, list, heatmap |
| `_update_heatmap_panel()` | Build heatmap legend and toggles | failure state | `None` | Creates/refreshes heatmap UI controls |
| `_get_comp_positions()` | Map refdes to board coordinates | component outline metadata | dict | None |
| `_render_failure_heatmap()` | Draw count-level failure symbols | failure data + positions | `None` | Adds/removes heatmap patches |
| `_apply_heatmap_visibility()` | Apply side/level filters | current filter vars | `None` | Toggles heatmap artist visibility |
| `_toggle_heatmap()` | Top/bottom heatmap callback | none | `None` | Delegates to visibility application |
| `_toggle_heatmap_level()` | Level checkbox callback | none | `None` | Delegates to visibility application |
| `_show_board_info()` | Build board analytics popup | parser state | `None` | Computes stats and opens summary UI |

## 11. Appendix: Execution-Order Debug Map

Use this table when debugging by runtime sequence rather than by feature grouping.

| Phase | Order | Function / Method | What Happens | Typical Breakpoint Reason |
|---|---:|---|---|---|
| Startup | 1 | `See2581App.__init__` | Initializes app state and core widgets | Verify initial state defaults |
| Startup | 2 | `_load_settings` | Loads persisted UI/settings state | Check stale/invalid config values |
| Startup | 3 | `_build_menu` | Registers menu actions and hotkeys | Debug missing menu command wiring |
| Startup | 4 | `_build_layout` | Builds panel, canvas, toolbar, status bar | Debug widget layout / bindings |
| Startup | 5 | (no auto-load step) | Startup intentionally does not load previous file | Confirm startup stays idle until open |
| Open/Load | 6 | `_open_file` | User picks file; route merge/replace | Debug open dialog and route choice |
| Open/Load | 7 | `_load_file` | Starts threaded load path | Confirm load thread starts |
| Open/Load | 8 | `_do_load` | Parser is instantiated and executed | Catch parse exceptions |
| Parse | 9 | `IPC2581Parser.parse` | Orchestrates full parse pipeline | Validate stage sequencing |
| Parse | 10 | `_parse_header` | Reads revision, units, step reference | Debug metadata extraction |
| Parse | 11 | `_parse_dictionaries` | Reads line/style/primitive dictionaries | Debug primitive lookup failures |
| Parse | 12 | `_parse_cad_header` | Builds layer objects and order | Debug missing layer definitions |
| Parse | 13 | `_parse_cad_data` | Walks LayerFeature and Set structures | Debug geometry omissions |
| Parse | 14 | `_parse_layer_feature` | Extracts polygons/contours/lines/pads | Debug malformed feature conversion |
| Parse | 15 | `_add_std_shape` | Converts standard primitives to geometry | Debug pad/shape rendering mismatch |
| Parse | 16 | `_add_user_shape` | Converts user primitives to geometry | Debug custom shape conversion |
| Parse | 17 | `_parse_drills` | Parses holes/slots/backdrills | Debug drill classification |
| Parse | 18 | `_build_component_outline_layers` | Builds synthetic component outline layers | Debug missing components in assy files |
| Parse | 19 | `_compute_bbox` | Computes global extents | Debug fit-to-drawing issues |
| Post-Load | 20 | `_on_load_complete` | Applies colors, rebuilds controls, renders | Confirm load finalization state |
| Panel Build | 21 | `_build_layer_checkboxes` | Builds separated-mode layer/drill tree | Debug checkbox/group creation |
| Panel Build | 22 | `_build_classical_stackup` (mode-dependent) | Builds classical top-bottom layout | Debug classical ordering |
| Render | 23 | `_render_all` | Clears and redraws everything | First stop for rendering regressions |
| Render | 24 | `_render_layer` | Draws one layer of primitives | Debug polarity/net-alpha behavior |
| Render | 25 | `_render_drills` | Draws drill categories and backdrill spans | Debug drill visibility/color |
| Render | 26 | `_fit_view` / `_fit_drawing` | Sets initial axis limits | Debug wrong viewport framing |
| Render | 27 | `_update_lc_widths` | Rescales line widths on zoom | Debug trace-width scaling artifacts |
| Interaction | 28 | `_toggle_layer` | Toggles one layer visibility | Debug desynced layer checkbox state |
| Interaction | 29 | `_toggle_group` / `_set_group` | Toggles full group visibility | Debug group to child propagation |
| Interaction | 30 | `_update_drill_visibility` | Applies drill/backdrill visibility vars | Debug drill category checkboxes |
| Interaction | 31 | `_set_all_layers` | Global show/hide all | Debug mass visibility operations |
| Interaction | 32 | `_toggle_internal` | Expands/collapses fold sections | Debug internal/span fold UI |
| Interaction | 33 | `_on_scroll` | Zooms around cursor | Debug zoom behavior |
| Picking | 35 | `_on_click` | Starts feature-picking flow | Debug click not selecting features |
| Picking | 36 | `_find_features_at` | Hit-tests visible geometry and drills | Debug miss/hit precision |
| Picking | 37 | `_highlight_features` | Draws highlight overlays | Debug highlight geometry |
| Picking | 38 | `_show_feature_popup` | Shows feature detail popup | Debug popup content generation |
| Picking | 39 | `_clear_highlights` | Removes highlight artists | Debug stale-highlight cleanup |
| Components | 40 | `_show_component_list` | Opens searchable/sortable component window | Debug list population/sort/filter |
| Components | 41 | `_highlight_component` | Highlights selected component | Debug refdes-to-geometry mapping |
| Failure Data | 42 | `_load_failure_data` | Imports failure file and refreshes UI | Debug parsing/delimiter/header handling |
| Failure Data | 43 | `_update_heatmap_panel` | Builds heatmap controls in panel | Debug missing heatmap UI |
| Failure Data | 44 | `_render_failure_heatmap` | Draws per-component failure symbols | Debug symbol placement/shape level |
| Failure Data | 45 | `_get_comp_positions` | Maps components to `(x, y, side)` | Debug absent position mapping |
| Failure Data | 46 | `_toggle_heatmap` / `_toggle_heatmap_level` | Applies side/level visibility filters | Debug filter toggling |
| Failure Data | 47 | `_apply_heatmap_visibility` | Updates visibility of existing heatmap artists | Debug stale visibility state |
| Reporting | 48 | `_show_board_info` | Computes and displays board analytics popup | Debug counts/spans/statistics |
| Merge Path | M1 | `_load_file_merge` | Starts threaded merge path | Debug merge route entry |
| Merge Path | M2 | `_do_merge` | Parses second file for merge | Catch merge parse errors |
| Merge Path | M3 | `_on_merge_complete` | Merges layers/drills/outlines and rerenders | Debug duplicate layer handling |
| Merge Path | M4 | `_show_merge_result` | Displays merge summary details | Debug merge outcome reporting |
| Shutdown | S1 | `_on_close` | Saves settings and closes app resources | Debug persistence-on-exit |
| Shutdown | S2 | `_save_settings` | Writes settings JSON | Debug saved-file content |
