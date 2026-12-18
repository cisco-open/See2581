# This software is licensed under the Apache License, Version 2.0.

# Software: See2581
# License: Apache License, Version 2.0
# Licensor: Copyright (c) 2026 Cisco Systems, Inc.
# Author: Terry Hoffman at Cisco Systems
#
# See License.md for full license terms.

"""
See2581 – IPC-2581 Viewer
====================================
Usage:  python See2581.py [path_to.xml]

Features
--------
* Open any IPC-2581 .xml file (fab or assembly)
* Left panel: checkboxes for every layer, grouped by type
* Drill checkboxes: Plated / Non-Plated / Slotted / Blind/Buried / Backdrill
* Right canvas: Matplotlib figure embedded in Tkinter with pan/zoom
* Distinct colour per layer (automatic palette)
* Status bar shows the latest status message (cursor coordinates are on the Matplotlib toolbar)
* File → Open to load a different file
"""

import sys
import os
import re
import math
import ctypes
import warnings
import functools
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import collections
import json

import numpy as np
import matplotlib
matplotlib.use("TkAgg")
# Suppress benign cleanup warning from matplotlib on window close when using
# set_aspect("equal", adjustable="box") so explicit xlim/ylim are honored.
warnings.filterwarnings(
    "ignore",
    message="Ignoring fixed x limits to fulfill fixed data aspect",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    message="Ignoring fixed y limits to fulfill fixed data aspect",
    category=UserWarning,
)
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.collections as mc
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.patches import Circle, FancyArrow
from matplotlib.lines import Line2D

__version__ = "1.0.0"
__build__ = "20261203-001"
__release__ = "Stable"
__author__ = "Terry Hoffman at Cisco Systems (terhoffm@cisco.com)"

try:
    import lxml.etree as ET
except ImportError:
    try:
        from xml.etree import cElementTree as ET
    except ImportError:
        from xml.etree import ElementTree as ET

import xml.etree.ElementTree as StdET

# ─────────────────────────────────────────────────────────────────────────────
# Constants & Colour palette
# ─────────────────────────────────────────────────────────────────────────────

NS = "http://webstds.ipc.org/2581"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
REVISION_SCHEMA_MAP = {
    "B": "IPC-2581B1.xsd",
    "B1": "IPC-2581B1.xsd",
    "C": "IPC-2581C.xsd",
}
# Large C exports can exceed libxml2's practical file-size limits and consume
# excessive memory when materialized as a full DOM tree. Switch to streaming.
STREAM_PARSE_SIZE_THRESHOLD = 512 * 1024 * 1024

# Ordered palette: top copper, inner1..N, bottom copper, soldermask, silkscreen,
# pastemask, plane, board outline, document, drill …
LAYER_COLORS = [
    "#FF4040",   # TOP conductor  – red
    "#00BFFF",   # inner signal   – deep sky blue
    "#32CD32",   # inner plane    – lime green
    "#FF8C00",   # inner signal 2 – dark orange
    "#DA70D6",   # inner plane 2  – orchid
    "#00CED1",   # signal 3       – dark turquoise
    "#FFD700",   # signal 4       – gold
    "#FF69B4",   # signal 5       – hot pink
    "#ADFF2F",   # signal 6       – green-yellow
    "#1E90FF",   # BOTTOM         – dodger blue
    "#98FB98",   # soldermask top – pale green
    "#DDA0DD",   # soldermask bot – plum
    "#F0E68C",   # pastemask top  – khaki
    "#B0C4DE",   # pastemask bot  – steel blue
    "#FFA07A",   # silkscreen top – light salmon
    "#20B2AA",   # silkscreen bot – light sea green
    "#CD853F",   # board outline  – peru
    "#708090",   # document       – slate grey
    "#E0E0E0",   # dielectric     – light grey
]

DRILL_COLORS = {
    "PLATED":          "#FFFF00",   # yellow
    "NON_PLATED":      "#FF6600",   # orange
    "PLATED_SLOT":     "#00FF99",   # mint
    "NON_PLATED_SLOT": "#FF8844",   # orange-amber
    "BLIND":           "#CC88FF",   # lavender
    "BURIED":          "#FF88CC",   # pink
    "BACKDRILL":       "#FF2222",   # bright red
}

# Snapshot of factory-default drill colors for "Reset Colors to Default"
_DRILL_COLORS_DEFAULT = dict(DRILL_COLORS)

COMP_OUTLINE_COLORS = {
    "TOP":    "#FF8C00",   # dark orange – top component outlines
    "BOTTOM": "#FF88FF",   # violet      – bottom component outlines
}

# Per-function-group colour palettes: each group cycles independently so layer
# types always get their own distinct hues regardless of stackup size.
# DRILL layers do not consume any visual palette slot.
_FUNC_PALETTES = {
    "CONDUCTOR": [
        "#FF4040",  "#1E90FF",  "#FF8C00",  "#DA70D6",  "#00CED1",
        "#FFD700",  "#FF69B4",  "#ADFF2F",  "#00BFFF",  "#FF6347",
        "#7B68EE",  "#FFA500",  "#40E0D0",  "#EE82EE",  "#FA8072",
        "#87CEEB",  "#F08080",  "#87CEFA",  "#FFDAB9",
        "#E0B0FF",  "#AFEEEE",  "#FFDEAD",  "#FFB6C1",
        "#B0E0E6",  "#F4A460",  "#90EE90",  "#F5DEB3",  "#E6E6FA",
    ],
    "PLANE": [
        "#32CD32",  "#228B22",  "#00FA9A",  "#3CB371",
        "#2E8B57",  "#66CDAA",  "#7CFC00",  "#90EE90",
    ],
    "SOLDERMASK":    ["#98FB98",  "#DDA0DD"],
    "SILKSCREEN":    ["#FFA07A",  "#20B2AA"],
    "PASTEMASK":     ["#F0E68C",  "#B0C4DE"],
    "SOLDERPASTE":   ["#F0E68C",  "#B0C4DE"],
    "BOARD_OUTLINE": ["#CD853F"],
    "DATUM":         ["#00FFFF"],
    "DOCUMENT":      ["#FF7F50",  "#DEB887",  "#D2B48C",  "#F4A460",  "#C0C0C0",  "#FFD700"],
}
# Fallback palette for function types not in _FUNC_PALETTES (e.g. ASSEMBLY,
# custom user-defined function names such as asy01's parent type).
_FUNC_PALETTE_FALLBACK = [
    "#FF7F50",  "#40E0D0",  "#EE82EE",  "#DEB887",
    "#B0C4DE",  "#FA8072",  "#87CEEB",  "#F4A460",
]

BG_COLOR  = "#000000"   # default canvas background (black)
GND_ALPHA = 0.15        # alpha for GND/ground net features on copper & plane layers
PWR_ALPHA = 0.25        # alpha for PWR_ power net features on copper & plane layers
LAYER_ZORDER = 10       # z-order for copper/mask/silk/document layers
ANNOTATION_ZORDER = 20  # document/silkscreen strokes above copper/mask
DRILL_ZORDER = 50       # z-order for drills/slots/backdrills (always on top)
MIN_STROKE_PTS = 1.5    # minimum on-screen stroke width (points) for annotations
ANNOTATION_STROKE_FUNCS = frozenset({"DOCUMENT", "SILKSCREEN"})
CONDUCTIVE_LAYER_FUNCS = frozenset({
    "CONDFOIL",
    "CONDUCTIVE_ADHESIVE",
    "CONDUCTOR",
    "MIXED",
    "SIGNAL",
})
# Left-panel header for each layerFunction in the IPC-2581 B1, C and v4.00 schemas.
# Conductive functions share one header; every other function has its own.
LAYER_FUNCTION_HEADERS = {
    "AIR": "Air",
    "ASSEMBLY": "Assembly",
    "BOARDFAB": "Board Fab",
    "BOARD_OUTLINE": "Board Outline",
    "BUTTON_PLATING": "Button Plating",
    "CAPACITIVE": "Capacitive",
    "COATINGCOND": "Conductive Coating",
    "COATINGNONCOND": "Non-conductive Coating",
    "COMPONENT": "Component",
    "COMPONENT_BOTTOM": "Component Bottom",
    "COMPONENT_EMBEDDED": "Embedded Component",
    "COMPONENT_FORMED": "Formed Component",
    "COMPONENT_TOP": "Component Top",
    "CONDFILM": "Conductive Film",
    "CONDFOIL": "Conductors",
    "CONDUCTIVE_ADHESIVE": "Conductors",
    "CONDUCTOR": "Conductors",
    "COURTYARD": "Courtyard",
    "DIELADHV": "Dielectric Adhesive",
    "DIELBASE": "Dielectric Base",
    "DIELBONDFILM": "Dielectric Bond Film",
    "DIELBONDPLY": "Dielectric Bond Ply",
    "DIELCORE": "Dielectric Core",
    "DIELCOVERLAY": "Dielectric Coverlay",
    "DIELFLEXCORE": "Dielectric Flex Core",
    "DIELLCP": "Dielectric LCP",
    "DIELLOWFLOWPREG": "Dielectric Low-Flow Prepreg",
    "DIELPREG": "Dielectric Prepreg",
    "DOCUMENT": "Document",
    "DRILL": "Drill",
    "EDGE_CHAMFER": "Edge Chamfer",
    "EDGE_PLATING": "Edge Plating",
    "EMIFILM": "EMI Film",
    "FIXTURE": "Fixture",
    "GLUE": "Glue",
    "GRAPHIC": "Graphic",
    "HOLEFILL": "Hole Fill",
    "LANDPATTERN": "Land Pattern",
    "LEGEND": "Legend",
    "MIXED": "Conductors",
    "MIXED_MATERIAL": "Mixed Material",
    "OTHER": "Other",
    "PANEL_PLATING": "Panel Plating",
    "PASTEMASK": "Pastemask",
    "PIN": "Pin",
    "PLACEMENT_BOUNDARY": "Placement Boundary",
    "PLANE": "Planes",
    "PLANE_GROUND": "Ground Plane",
    "PLANE_POWER": "Power Plane",
    "POLYMIDEFILM": "Polyimide Film",
    "PROBE": "Probe",
    "PSADHV": "Pressure-Sensitive Adhesive",
    "RELEASE_LINER": "Release Liner",
    "RESISTIVE": "Resistive",
    "REWORK": "Rework",
    "ROUT": "Rout",
    "SIGNAL": "Conductors",
    "SILKSCREEN": "Silkscreen",
    "SOLDERBUMP": "Solder Bump",
    "SOLDERMASK": "Soldermask",
    "SOLDERPASTE": "Solder Paste",
    "STACKUP_COMPOSITE": "Stackup Composite",
    "STIFFENER": "Stiffener",
    "THERMADHV": "Thermal Adhesive",
    "THIEVING_KEEP_INOUT": "Thieving Keep In/Out",
    "V_CUT": "V-Cut",
}
# Layers the parser builds itself rather than reading from a Layer tag.
SYNTHETIC_LAYER_FUNCTION_HEADERS = {
    "PROFILE": "Board Outline",
    "DATUM": "Board Outline",
    "COMP_OUTLINE": "Components",
}
# Headers with dedicated handling in the panel, in display order.
PANEL_BASE_GROUPS = (
    "Conductors",
    "Planes",
    "Soldermask",
    "Silkscreen",
    "Pastemask",
    "Solder Paste",
    "Board Outline",
    "Components",
    "Drill",
    "Backdrill",
    "Document",
)
VALID_FUNCTION_MODES = frozenset({
    "USERDEF",
    "BOM",
    "STACKUP",
    "FABRICATION",
    "ASSEMBLY",
    "TEST",
    "STENCIL",
})
# Strict FunctionMode -> app data-type mapping.
# None means "no direct classification" and triggers layer-based fallback.
FUNCTION_MODE_DATA_TYPE_MAP = {
    "USERDEF": None,
    "BOM": "ASSEMBLY",
    "STACKUP": "FABRICATION",
    "FABRICATION": "FABRICATION",
    "ASSEMBLY": "ASSEMBLY",
    "TEST": "ASSEMBLY",
    "STENCIL": "ASSEMBLY",
}
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "see2581_settings.json")
LICENSE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "License.md")
_BASE_DPI = 96.0


def _enable_windows_dpi_awareness():
    """Request per-monitor DPI awareness so Tk can scale correctly on Windows."""
    if sys.platform != "win32":
        return
    try:
        # Windows 10+ preferred mode (Per Monitor v2).
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        # Windows 8.1 fallback (Per Monitor v1).
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        # Legacy system-DPI fallback.
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# ─────────────────────────────────────────────────────────────────────────────
# IPC-2581 parser helpers
# ─────────────────────────────────────────────────────────────────────────────

@functools.lru_cache(maxsize=None)
def ns(local):
    return f"{{{NS}}}{local}"

# Pre-computed poly-step tag strings used in the innermost parsing loop.
# Avoids repeated lru_cache dict lookups inside _parse_poly_coords.
_TAG_POLY_BEGIN      = f"{{{NS}}}PolyBegin"
_TAG_POLY_STEP_SEG   = f"{{{NS}}}PolyStepSegment"
_TAG_POLY_STEP_CURVE = f"{{{NS}}}PolyStepCurve"

# Pre-computed tag strings for all other hot-path parsing loops.
# These avoid repeated lru_cache lookups on every Set / Pad / Hole iteration.
_TAG_ENTRY_LINE_DESC      = f"{{{NS}}}EntryLineDesc"
_TAG_ENTRY_STANDARD       = f"{{{NS}}}EntryStandard"
_TAG_ENTRY_COLOR          = f"{{{NS}}}EntryColor"
_TAG_ENTRY_USER           = f"{{{NS}}}EntryUser"
_TAG_LINE_DESC            = f"{{{NS}}}LineDesc"
_TAG_COLOR                = f"{{{NS}}}Color"
_TAG_USER_SPECIAL         = f"{{{NS}}}UserSpecial"
_TAG_XFORM                = f"{{{NS}}}Xform"
_TAG_LOCATION             = f"{{{NS}}}Location"
_TAG_LAYER_FEATURE        = f"{{{NS}}}LayerFeature"
_TAG_SET                  = f"{{{NS}}}Set"
_TAG_FEATURES             = f"{{{NS}}}Features"
_TAG_PAD                  = f"{{{NS}}}Pad"
_TAG_PIN_REF              = f"{{{NS}}}PinRef"
_TAG_CONTOUR              = f"{{{NS}}}Contour"
_TAG_CUTOUT               = f"{{{NS}}}Cutout"
_TAG_POLYGON              = f"{{{NS}}}Polygon"
_TAG_POLYLINE             = f"{{{NS}}}Polyline"
_TAG_CIRCLE               = f"{{{NS}}}Circle"
_TAG_OVAL                = f"{{{NS}}}Oval"
_TAG_FILL_DESC           = f"{{{NS}}}FillDesc"
_TAG_LINE                 = f"{{{NS}}}Line"
_TAG_ARC                  = f"{{{NS}}}Arc"
_TAG_LINE_DESC_REF        = f"{{{NS}}}LineDescRef"
_TAG_STD_PRIM_REF         = f"{{{NS}}}StandardPrimitiveRef"
_TAG_USER_PRIM_REF        = f"{{{NS}}}UserPrimitiveRef"
_TAG_HOLE                 = f"{{{NS}}}Hole"
_TAG_SLOT                 = f"{{{NS}}}Slot"
_TAG_BACKDRILL            = f"{{{NS}}}Backdrill"
_TAG_SLOT_CAVITY          = f"{{{NS}}}SlotCavity"
_TAG_NONSTANDARD_ATTR     = f"{{{NS}}}NonstandardAttribute"
_TAG_STEP                 = f"{{{NS}}}Step"
_TAG_PAD_STACK_DEF        = f"{{{NS}}}PadStackDef"
_TAG_PADSTACK_PAD_DEF     = f"{{{NS}}}PadstackPadDef"
_TAG_OUTLINE              = f"{{{NS}}}Outline"
_TAG_PROFILE              = f"{{{NS}}}Profile"
_TAG_DATUM                = f"{{{NS}}}Datum"
_TAG_PACKAGE              = f"{{{NS}}}Package"
_TAG_ASSEMBLY_DRAWING     = f"{{{NS}}}AssemblyDrawing"
_TAG_COMPONENT            = f"{{{NS}}}Component"
_TAG_PKG_PIN              = f"{{{NS}}}Pin"


def _float(s, default=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


_ZERO_LINE_WIDTH_FALLBACK = 0.005
_MIN_LINE_WIDTH = 0.001


def _norm_line_width(lw):
    """Map zero/near-zero IPC lineWidth values to a visible minimum."""
    if lw < _MIN_LINE_WIDTH:
        return _ZERO_LINE_WIDTH_FALLBACK
    return lw


def _stroke_segment_quad(x0, y0, x1, y1, lw):
    """Expand a line segment into a filled quad in data-space inches."""
    hw = lw * 0.5
    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return None
    nx = -dy / length * hw
    ny = dx / length * hw
    return [
        (x0 + nx, y0 + ny),
        (x1 + nx, y1 + ny),
        (x1 - nx, y1 - ny),
        (x0 - nx, y0 - ny),
    ]


def _stroke_polyline_quads(xs, ys, lw):
    """Expand a polyline into filled quads for each segment."""
    quads = []
    for i in range(len(xs) - 1):
        quad = _stroke_segment_quad(xs[i], ys[i], xs[i + 1], ys[i + 1], lw)
        if quad is not None:
            quads.append(quad)
    return quads


def _oval_outline(cx, cy, width, height, segments=12):
    """Build a closed stadium-shaped oval outline."""
    radius = min(width, height) / 2
    if radius <= 0:
        return [], []
    if width >= height:
        c1 = cx - (width / 2 - radius)
        c2 = cx + (width / 2 - radius)
        right_cap = [-math.pi / 2 + math.pi * i / segments
                     for i in range(segments + 1)]
        left_cap = [math.pi / 2 + math.pi * i / segments
                    for i in range(segments + 1)]
        pts = [(c2 + radius * math.cos(angle),
                cy + radius * math.sin(angle))
               for angle in right_cap]
        pts += [(c1 + radius * math.cos(angle),
                 cy + radius * math.sin(angle))
                for angle in left_cap]
    else:
        c1 = cy - (height / 2 - radius)
        c2 = cy + (height / 2 - radius)
        top_cap = [math.pi * i / segments for i in range(segments + 1)]
        bottom_cap = [math.pi + math.pi * i / segments
                      for i in range(segments + 1)]
        pts = [(cx + radius * math.cos(angle),
                c2 + radius * math.sin(angle))
               for angle in top_cap]
        pts += [(cx + radius * math.cos(angle),
                 c1 + radius * math.sin(angle))
                for angle in bottom_cap]
    pts.append(pts[0])
    return [p[0] for p in pts], [p[1] for p in pts]


def _effective_stroke_width(lw, pts_per_inch):
    """Ensure thin IPC strokes stay visible at the current zoom level."""
    scale = max(1.0, pts_per_inch)
    min_lw = MIN_STROKE_PTS / scale
    if min_lw <= lw:
        return lw
    # Cap the zoom boost so annotation strokes do not balloon at fit view.
    return min(min_lw, lw * 4.0)


def _partition_annotation_lines(lines):
    """Stroke-font annotations: expand every polyline segment into stroked quads."""
    stroke_segments = [(xs, ys, lw) for xs, ys, lw, *_ in lines]
    return [], stroke_segments


def _lines_data_bbox(lines, margin=0.0):
    """Axis-aligned bbox for a list of line records, or None when empty."""
    xs_all, ys_all = [], []
    for xs, ys, *_ in lines:
        xs_all.extend(xs)
        ys_all.extend(ys)
    if not xs_all:
        return None
    return (min(xs_all) - margin, max(xs_all) + margin,
            min(ys_all) - margin, max(ys_all) + margin)


def _polyline_bbox_intersects(xs, ys, bbox):
    """True when a polyline's bbox overlaps bbox=(xmin, xmax, ymin, ymax)."""
    xmin, xmax, ymin, ymax = bbox
    return not (max(xs) < xmin or min(xs) > xmax or max(ys) < ymin or min(ys) > ymax)


def _partition_title_block_lines(text_lines, other_lines, margin=0.05):
    """Move non-TEXT title-block frame lines into the annotation stroke path."""
    bbox = _lines_data_bbox(text_lines, margin)
    if bbox is None:
        return [], other_lines
    tb_lines, route_lines = [], []
    for item in other_lines:
        xs, ys = item[0], item[1]
        if _polyline_bbox_intersects(xs, ys, bbox):
            tb_lines.append(item)
        else:
            route_lines.append(item)
    return tb_lines, route_lines


def _partition_title_block_polygons(text_lines, polygons, margin=0.05):
    """Move title-block/logo polygons near TEXT into the annotation fill path."""
    bbox = _lines_data_bbox(text_lines, margin)
    if bbox is None:
        return [], polygons
    tb_polys, copper_polys = [], []
    for item in polygons:
        xs, ys = item[0], item[1]
        ix0, ix1 = min(xs), max(xs)
        iy0, iy1 = min(ys), max(ys)
        if ix0 >= bbox[0] and ix1 <= bbox[1] and iy0 >= bbox[2] and iy1 <= bbox[3]:
            tb_polys.append(item)
        else:
            copper_polys.append(item)
    return tb_polys, copper_polys


def _partition_title_block_contours(text_lines, contours, margin=0.05):
    """Move title-block/logo contours near TEXT into the annotation fill path."""
    bbox = _lines_data_bbox(text_lines, margin)
    if bbox is None:
        return [], contours
    tb_contours, copper_contours = [], []
    for item in contours:
        xs, ys = item[0], item[1]
        ix0, ix1 = min(xs), max(xs)
        iy0, iy1 = min(ys), max(ys)
        if ix0 >= bbox[0] and ix1 <= bbox[1] and iy0 >= bbox[2] and iy1 <= bbox[3]:
            tb_contours.append(item)
        else:
            copper_contours.append(item)
    return tb_contours, copper_contours


def _is_text_annotation_meta(meta):
    """True for IPC Set metadata that marks stroke-font title-block/text geometry."""
    if not isinstance(meta, dict):
        return False
    attrs = meta.get("Attributes")
    return isinstance(attrs, dict) and bool(str(attrs.get("TEXT", "")).strip())


def _partition_lines_by_text(lines):
    """Separate embedded title-block/text lines from normal route/copper lines."""
    text_lines = []
    other_lines = []
    for item in lines:
        meta = item[-1] if isinstance(item[-1], dict) else {}
        if _is_text_annotation_meta(meta):
            text_lines.append(item)
        else:
            other_lines.append(item)
    return text_lines, other_lines


def _build_stroke_quad_verts(segments, pts_per_inch):
    """Build filled stroke quads for many (xs, ys, lw) segments."""
    eff_scale = max(1.0, pts_per_inch)
    quads = []
    for xs, ys, lw in segments:
        eff_lw = _effective_stroke_width(lw, eff_scale)
        quads.extend(_stroke_polyline_quads(xs, ys, eff_lw))
    return quads


def _contrasting_color(bg_color):
    """Return black or white, whichever contrasts with bg_color."""
    r = int(bg_color[1:3], 16)
    g = int(bg_color[3:5], 16)
    b = int(bg_color[5:7], 16)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#000000" if lum >= 0.5 else "#FFFFFF"


def _pick_palette_color(func, palette_counters, bg_color):
    """Return the next palette color for func that differs from bg_color."""
    palette = _FUNC_PALETTES.get(func, _FUNC_PALETTE_FALLBACK)
    idx = palette_counters.get(func, 0)
    n = len(palette)
    for offset in range(n):
        candidate = palette[(idx + offset) % n]
        if candidate.lower() != bg_color.lower():
            palette_counters[func] = idx + offset + 1
            return candidate
    return _contrasting_color(bg_color)


def _ensure_distinct_from_bg(color, bg_color, func, palette_counters):
    """Return color unchanged, or the next distinct palette/contrast color."""
    if color.lower() != bg_color.lower():
        return color
    if func == "COMP_OUTLINE":
        return _contrasting_color(bg_color)
    if func == "DRILL":
        return _contrasting_color(bg_color)
    return _pick_palette_color(func, palette_counters, bg_color)


def _visible_stroke_color(layer_color, bg_color):
    """Avoid painting annotation strokes in the canvas background color."""
    if layer_color.lower() == bg_color.lower():
        return _contrasting_color(bg_color)
    return layer_color


def _layer_func_norm(val):
    return str(val or "").strip().upper()


def _is_plane_layer_func(val):
    return _layer_func_norm(val) == "PLANE"


def _is_conductive_layer_func(val, include_plane=True):
    func = _layer_func_norm(val)
    if func == "PLANE":
        return include_plane
    return func in CONDUCTIVE_LAYER_FUNCS


def _is_board_outline_layer_func(val):
    return _layer_func_norm(val) in ("BOARD_OUTLINE", "PROFILE")


def _is_gnd_net(meta):
    """Return True when the feature's net is a GND or ground net (case-insensitive)."""
    if not meta:
        return False
    net = meta.get("Net", "").upper()
    return "GND" in net or "GROUND" in net


def _is_pwr_net(meta):
    """Return True when the feature's net is a power net (case-insensitive).

    Matches:
      • Nets starting with PWR_  (e.g. PWR_3V3, PWR_VCC)
      • Nets starting with P followed immediately by a digit (e.g. P12V, P5V, P3V3)
      • Nets starting with a digit (e.g. 12V, 3V3, 5V, 48V)
    """
    if not meta:
        return False
    net = meta.get("Net", "").upper()
    if net.startswith("PWR_"):
        return True
    if not net:
        return False
    # P<digit>… pattern: P5V, P12V, P3V3, P48V, etc.
    if len(net) >= 2 and net[0] == "P" and net[1].isdigit():
        return True
    # Nets starting with a digit: 12V, 3V3, 5V, 48V, etc.
    return net[0].isdigit()


def _is_vippo_metadata(name, value=""):
    """Return True for metadata entries that explicitly indicate VIPPO/plated-over."""
    blob = f"{name} {value}".upper()
    return (
        "VIPPO" in blob
        or "PLATED OVER" in blob
        or "OVER PLATED" in blob
    )


def _span_sort_key(k):
    """Sort key for backdrill span keys like 'BACKDRILL:BOTTOM\u2192L10'.

    Groups by start layer first, then sorts numerically by end layer within
    each group.  For each layer name: TOP=tier 0, L<n>=tier 1 (numeric),
    BOTTOM=tier 2, anything else=tier 1 with index 9999.
    """
    def _lkey(val):
        vu = val.upper()
        if vu == "TOP":
            return (0, 0, val)
        if vu == "BOTTOM":
            return (2, 0, val)
        if len(val) > 1 and val[0].upper() == "L" and val[1:].isdigit():
            return (1, int(val[1:]), val)
        return (1, 9999, val)

    # k is like "BACKDRILL:BOTTOM\u2192L10"; strip prefix then split on arrow
    body = k[len("BACKDRILL:"):] if k.startswith("BACKDRILL:") else k
    parts = body.split("\u2192", 1)
    start = parts[0] if len(parts) > 1 else ""
    end   = parts[-1]
    sk = _lkey(start)
    ek = _lkey(end)
    return (sk[0], sk[1], sk[2], ek[0], ek[1], ek[2])


def _signed_area_pts(pts):
    """Signed area of a polygon via shoelace; positive = CCW, negative = CW."""
    a = 0.0
    for i in range(len(pts) - 1):
        a += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return a / 2.0


def _dist_to_segment(px, py, x0, y0, x1, y1):
    """Shortest distance from point (px, py) to line segment (x0,y0)-(x1,y1)."""
    dx, dy = x1 - x0, y1 - y0
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def _rotate_shape(xs, ys, cx, cy, angle_deg, mirror=False):
    """Rotate (and optionally X-mirror) polygon points around (cx, cy).

    mirror reflects about the X-axis relative to (cx, cy) *before* rotation,
    matching the IPC-2581 Xform semantics where mirror is applied first.
    """
    if angle_deg == 0.0 and not mirror:
        return list(xs), list(ys)
    angle = math.radians(angle_deg)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)
    new_xs, new_ys = [], []
    for x, y in zip(xs, ys):
        dx, dy = x - cx, y - cy
        if mirror:
            dx = -dx
        new_xs.append(cx + dx * cos_a - dy * sin_a)
        new_ys.append(cy + dx * sin_a + dy * cos_a)
    return new_xs, new_ys


def _parse_poly_coords(elem):
    """Walk PolyBegin / PolyStepSegment / PolyStepCurve → list of (x,y)."""
    coords = []
    for child in elem:
        tag = child.tag   # full qualified tag — compared against module-level constants
        x = _float(child.get("x"))
        y = _float(child.get("y"))
        if tag == _TAG_POLY_BEGIN:
            coords = [(x, y)]
        elif tag == _TAG_POLY_STEP_SEG:
            coords.append((x, y))
        elif tag == _TAG_POLY_STEP_CURVE:
            if not coords:
                coords.append((x, y))
                continue
            cx = _float(child.get("centerX", x))
            cy = _float(child.get("centerY", y))
            x0, y0 = coords[-1]
            r = math.hypot(x0 - cx, y0 - cy)
            if r < 1e-9:
                coords.append((x, y))
                continue
            a0 = math.atan2(y0 - cy, x0 - cx)
            a1 = math.atan2(y - cy, x - cx)
            cw = child.get("clockwise", "false").lower() == "true"
            if cw:
                if a1 > a0:
                    a1 -= 2 * math.pi
            else:
                if a1 < a0:
                    a1 += 2 * math.pi
            span = abs(a1 - a0)
            n_seg = max(4, int(span / (math.pi / 24)))
            for i in range(1, n_seg + 1):
                a = a0 + (a1 - a0) * i / n_seg
                coords.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return coords


def _parse_arc_coords(arc_el):
    """Approximate an IPC-2581 Arc primitive into a polyline point list."""
    sx = _float(arc_el.get("startX"))
    sy = _float(arc_el.get("startY"))
    ex = _float(arc_el.get("endX"))
    ey = _float(arc_el.get("endY"))
    cx = _float(arc_el.get("centerX", sx))
    cy = _float(arc_el.get("centerY", sy))
    cw = arc_el.get("clockwise", "false").lower() == "true"

    r0 = math.hypot(sx - cx, sy - cy)
    r1 = math.hypot(ex - cx, ey - cy)
    if r0 < 1e-9 and r1 < 1e-9:
        return [(sx, sy), (ex, ey)]

    r = r0 if r0 >= 1e-9 else r1
    a0 = math.atan2(sy - cy, sx - cx)
    a1 = math.atan2(ey - cy, ex - cx)

    if abs(sx - ex) < 1e-12 and abs(sy - ey) < 1e-12:
        a1 = a0 - 2 * math.pi if cw else a0 + 2 * math.pi
    elif cw:
        if a1 > a0:
            a1 -= 2 * math.pi
    else:
        if a1 < a0:
            a1 += 2 * math.pi

    span = abs(a1 - a0)
    n_seg = max(4, int(span / (math.pi / 24)))
    coords = []
    for i in range(n_seg + 1):
        a = a0 + (a1 - a0) * i / n_seg
        coords.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    return coords


# ─────────────────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────────────────

class DrillRecord:
    __slots__ = ("x", "y", "diameter", "plating", "drill_type", "start_layer",
                 "end_layer", "backdrill_depth", "finished_size",
                 "outline_xs", "outline_ys",
                 "name", "component_ref", "pin_ref", "pad_usage", "attributes")
    def __init__(self):
        self.x = self.y = 0.0
        self.diameter = 0.0
        self.plating = "PLATED"          # PLATED / NON_PLATED
        self.drill_type = "THRU"         # THRU / BLIND / BURIED / PLATED_SLOT / NON_PLATED_SLOT / BACKDRILL
        self.start_layer = ""
        self.end_layer = ""
        self.backdrill_depth = 0.0
        self.finished_size = 0.0
        self.outline_xs = None           # slot polygon X coords (list or None)
        self.outline_ys = None           # slot polygon Y coords (list or None)
        self.name = ""                   # hole name from XML
        self.component_ref = ""          # parent Set componentRef
        self.pin_ref = ""                # parent Set or PinRef pin
        self.pad_usage = ""              # parent Set padUsage
        self.attributes = {}             # NonstandardAttribute key→value


class LayerData:
    """Holds all matplotlib drawing primitives for one PCB layer."""
    def __init__(self, name, layer_function, side, color):
        self.name = name
        self.layer_function = layer_function   # CONDUCTOR, PLANE, SOLDERMASK, …
        self.side = side                        # TOP, BOTTOM, INTERNAL, ALL, NONE
        self.color = color
        self.default_color = color   # factory default; used by Reset Colors
        self.polarity = "POSITIVE"   # POSITIVE or NEGATIVE (from XML polarity attr)
        # Drawing primitives (lists of coordinate arrays / params)
        self.polygons = []    # list of (x_arr, y_arr)
        self.contours = []    # list of (x_arr, y_arr, [(cx_arr, cy_arr), ...]) — polygon with cutout holes
        self.lines = []       # list of (x_arr, y_arr, linewidth)
        self.circles = []     # list of (cx, cy, r)


# ─────────────────────────────────────────────────────────────────────────────
# IPC-2581 file parser
# ─────────────────────────────────────────────────────────────────────────────

class IPC2581Parser:
    def __init__(self, filepath, progress_cb=None):
        self.filepath = filepath
        self.progress_cb = progress_cb or (lambda msg: None)
        self.layers = {}           # name -> LayerData
        self.layer_order = []      # ordered layer names as they appear
        self.drills = []           # list of DrillRecord
        self.units = "INCH"
        self.board_outline = []    # list of (x_arr, y_arr) polylines
        self._line_widths = {}     # id -> float
        self._std_shapes = {}      # id -> (type, attrib_dict)
        self._user_shapes = {}     # id -> list of (xs, ys) relative-coord polygons
        self._user_lines = {}      # id -> list of (xs, ys, linewidth) relative traces
        self._user_circles = {}    # id -> list of (cx, cy, r, hollow, linewidth)
        self._color_map = {}       # layer_name -> hex color (from EntryColor)
        self._padstack_defs = {}   # name -> {layer_ref -> {padUse -> (shape_id, is_user)}}
        # layer_ref -> {(shape_id, is_user) -> {padUse, ...}}
        # Used on negative layers when Set geometry is missing/ambiguous.
        self._pad_id_uses = {}
        self._pkg_outlines = {}    # package_name -> list of (xs, ys) in local coords
        self._pkg_pin_counts = {}  # package_name -> total solderable pin count (excludes pin "0" and MECHANICAL)
        self._vip_signatures = set()  # {(NET, GEOMETRY, testPoint|None)} from copper-layer Set definitions
        self.bbox = None           # (xmin, xmax, ymin, ymax) cached after parse()
        self.step_ref_name = ""   # <StepRef name="..."/> from file header
        self.datum_x = None        # <Datum x="..." y="..."/> from Step/Profile context
        self.datum_y = None
        self.ipc_revision = ""    # revision= attr on root <IPC-2581> element
        self.ipc_revision_norm = ""  # normalized revision token: B / B1 / C
        self.ipc_schema_hint = ""    # schema file hinted by header/schemaLocation
        self.function_mode = ""      # <FunctionMode mode="..."> in <Content>
        self.function_mode_level = ""
        self.function_mode_comment = ""
        self.data_type = "UNKNOWN"  # ASSEMBLY / FABRICATION / MIXED / UNKNOWN

    # ── public entry ─────────────────────────────────────────────────────────

    def parse(self):
        self.progress_cb("Reading file …")
        self._prescan_root_metadata()

        use_stream_parse = False
        try:
            fsize = os.path.getsize(self.filepath)
            use_stream_parse = fsize >= STREAM_PARSE_SIZE_THRESHOLD
        except OSError:
            use_stream_parse = False

        if use_stream_parse:
            self.progress_cb("Large file detected; using streaming parser …")
            self._parse_streaming()
        else:
            try:
                tree = ET.parse(self.filepath)
                root = tree.getroot()
                self.progress_cb("Parsing header …")
                self._parse_header(root)
                self.progress_cb("Parsing dictionaries …")
                self._parse_dictionaries(root)
                self.progress_cb("Parsing layer definitions …")
                self._parse_cad_header(root)
                self.progress_cb("Parsing CAD data (single pass) …")
                self._parse_cad_data_single_pass(root)
            except (ET.ParseError, OSError, RuntimeError):
                # Fallback for files that fail tree parsing (common on very large
                # revision-C exports or environments with strict XML limits).
                self.progress_cb("Tree parse failed; retrying with streaming parser …")
                self._parse_streaming()

        self.progress_cb("Computing bounding box …")
        self.data_type = self._infer_data_type()
        self._compute_bbox()
        self.progress_cb("Done.")

    def _normalize_revision(self, value):
        rev = (value or "").strip().upper()
        if rev in ("B", "B1", "C"):
            return rev
        if rev.startswith("B1"):
            return "B1"
        if rev.startswith("B"):
            return "B"
        if rev.startswith("C"):
            return "C"
        return rev

    def _parse_schema_hint(self, blob):
        if not blob:
            return ""
        m = re.search(r"IPC-2581(?:B1|C)?\.xsd", blob, flags=re.IGNORECASE)
        return m.group(0) if m else ""

    def _parse_function_mode_from_text(self, text):
        if not text or self.function_mode:
            return
        m = re.search(r"<FunctionMode\b([^>]*)/?>", text, flags=re.IGNORECASE)
        if not m:
            return
        attrs = m.group(1)
        mode_m = re.search(r"\bmode\s*=\s*\"([^\"]+)\"", attrs, flags=re.IGNORECASE)
        if mode_m:
            self.function_mode = mode_m.group(1).strip().upper()
        lvl_m = re.search(r"\blevel\s*=\s*\"([^\"]+)\"", attrs, flags=re.IGNORECASE)
        if lvl_m:
            self.function_mode_level = lvl_m.group(1).strip()
        cmt_m = re.search(r"\bcomment\s*=\s*\"([^\"]*)\"", attrs, flags=re.IGNORECASE)
        if cmt_m:
            self.function_mode_comment = cmt_m.group(1).strip()

    def _infer_data_type_from_layers(self):
        has_assy = False
        has_fab = False

        for name, ld in self.layers.items():
            func = _layer_func_norm(ld.layer_function)
            name_u = str(name or "").upper()

            if (func in ("COMP_OUTLINE", "ASSEMBLY")
                    or name_u.startswith(("ASY", "ASSY"))):
                has_assy = True
            if (_is_conductive_layer_func(func, include_plane=True)
                    or func in ("DRILL", "SOLDERMASK", "SILKSCREEN", "PASTEMASK", "SOLDERPASTE")
                    or _is_board_outline_layer_func(func)):
                has_fab = True

        if has_assy and has_fab:
            return "MIXED"
        if has_assy:
            return "ASSEMBLY"
        if has_fab:
            return "FABRICATION"
        return "UNKNOWN"

    def _infer_data_type(self):
        mode = (self.function_mode or "").strip().upper()
        if mode in VALID_FUNCTION_MODES:
            mapped = FUNCTION_MODE_DATA_TYPE_MAP.get(mode)
            if mapped:
                return mapped
        return self._infer_data_type_from_layers()

    def _prescan_root_metadata(self):
        """Read only the XML prolog/root start to capture revision/schema hints."""
        try:
            with open(self.filepath, "rb") as f:
                head = f.read(131072)
        except OSError:
            return

        # Decode lossily: the root line is ASCII-safe across IPC-2581 exports.
        text = head.decode("utf-8", errors="ignore")
        self._parse_function_mode_from_text(text)
        m = re.search(r"<IPC-2581\b([^>]*)>", text, flags=re.IGNORECASE)
        if not m:
            return
        attrs = m.group(1)

        rev_m = re.search(r"\brevision\s*=\s*\"([^\"]+)\"", attrs, flags=re.IGNORECASE)
        if not rev_m:
            rev_m = re.search(r"\bversion\s*=\s*\"([^\"]+)\"", attrs, flags=re.IGNORECASE)
        if rev_m:
            self.ipc_revision = rev_m.group(1).strip()
            self.ipc_revision_norm = self._normalize_revision(self.ipc_revision)

        schema_m = re.search(r"\bschemaLocation\s*=\s*\"([^\"]+)\"", attrs, flags=re.IGNORECASE)
        if schema_m:
            self.ipc_schema_hint = self._parse_schema_hint(schema_m.group(1))
        elif self.ipc_revision_norm in REVISION_SCHEMA_MAP:
            self.ipc_schema_hint = REVISION_SCHEMA_MAP[self.ipc_revision_norm]

    def _parse_streaming(self):
        """Memory-friendly parser for very large IPC-2581 exports."""
        self._pkg_outlines.clear()
        self._pkg_pin_counts.clear()
        self._pad_id_uses.clear()
        self._vip_signatures.clear()

        progress_every = 1000
        processed_end_events = 0

        comp_records = []
        palette_counters = {}

        # stdlib iterparse is used intentionally here; it handles huge files more
        # predictably than DOM-style parsing in low-memory scenarios.
        try:
            ctx = StdET.iterparse(self.filepath, events=("start", "end"))
        except StdET.ParseError as e:
            raise RuntimeError(f"XML parse error: {e}")

        for event, elem in ctx:
            tag = elem.tag

            if event == "end":
                processed_end_events += 1
                if processed_end_events % progress_every == 0:
                    self.progress_cb(
                        f"Streaming parse  elements: {processed_end_events:,}  "
                        f"layers: {len(self.layers)}  drills: {len(self.drills)}"
                    )

            if event == "start":
                if tag == ns("IPC-2581"):
                    if not self.ipc_revision:
                        self.ipc_revision = elem.get("revision", "") or elem.get("version", "")
                    self.ipc_revision_norm = self._normalize_revision(self.ipc_revision)
                    if not self.ipc_schema_hint:
                        schema_loc = elem.get(f"{{{XSI_NS}}}schemaLocation", "")
                        if schema_loc:
                            self.ipc_schema_hint = self._parse_schema_hint(schema_loc)
                        elif self.ipc_revision_norm in REVISION_SCHEMA_MAP:
                            self.ipc_schema_hint = REVISION_SCHEMA_MAP[self.ipc_revision_norm]
                continue

            # end-event handling
            if tag == ns("CadHeader"):
                self.units = elem.get("units", "INCH")
                elem.clear()
                continue

            if tag == ns("StepRef") and not self.step_ref_name:
                self.step_ref_name = elem.get("name", "")
                elem.clear()
                continue

            if tag == _TAG_DATUM and (self.datum_x is None or self.datum_y is None):
                self.datum_x = _float(elem.get("x", "0"))
                self.datum_y = _float(elem.get("y", "0"))
                self._ensure_datum_layer(palette_counters)
                elem.clear()
                continue

            if tag == ns("FunctionMode") and not self.function_mode:
                self.function_mode = (elem.get("mode", "") or "").strip().upper()
                self.function_mode_level = (elem.get("level", "") or "").strip()
                self.function_mode_comment = (elem.get("comment", "") or "").strip()
                elem.clear()
                continue

            if tag in (_TAG_ENTRY_LINE_DESC, _TAG_ENTRY_STANDARD, _TAG_ENTRY_COLOR, _TAG_ENTRY_USER):
                self._parse_dictionary_entry(elem)
                elem.clear()
                continue

            if tag == ns("Layer"):
                self._add_layer_definition(elem, palette_counters)
                elem.clear()
                continue

            if tag == _TAG_PAD_STACK_DEF:
                self._parse_padstack_def(elem)
                elem.clear()
                continue

            if tag == _TAG_PACKAGE:
                pname = elem.get("name", "")
                if pname:
                    polys = self._extract_package_polys(elem)
                    if polys:
                        self._pkg_outlines[pname] = polys
                    pin_count = 0
                    for pe in elem.findall(_TAG_PKG_PIN):
                        if pe.get("number", "") == "0":
                            continue
                        if "MECHANICAL" in pe.get("type", "").upper():
                            continue
                        pin_count += 1
                    self._pkg_pin_counts[pname] = pin_count
                elem.clear()
                continue

            if tag == _TAG_COMPONENT:
                comp_records.append(self._build_component_record(elem))
                elem.clear()
                continue

            if tag == _TAG_PROFILE:
                self._parse_step_profile(elem, palette_counters)
                elem.clear()
                continue

            if tag == _TAG_LAYER_FEATURE:
                layer_ref = elem.get("layerRef", "")
                if layer_ref not in self.layers:
                    color = _pick_palette_color("DOCUMENT", palette_counters, BG_COLOR)
                    self.layers[layer_ref] = LayerData(layer_ref, "DOCUMENT", "NONE", color)
                    self.layer_order.append(layer_ref)
                ld = self.layers[layer_ref]
                self._parse_layer_feature(elem, ld)
                self._parse_drills_in_layer_feature(elem, layer_ref)
                elem.clear()
                continue

        self._build_component_outline_layers(comp_records)
        self._ensure_datum_layer(palette_counters)
        self._mark_drill_vips_from_copper_sets()

    def _resolve_shape_line_width(self, shape_el):
        ldr = shape_el.find(_TAG_LINE_DESC_REF)
        if ldr is not None:
            return _norm_line_width(self._line_widths.get(ldr.get("id", ""), 0.001))
        ldesc = shape_el.find(_TAG_LINE_DESC)
        if ldesc is not None:
            return _norm_line_width(_float(ldesc.get("lineWidth", "0.001")))
        return 0.001

    def _ensure_profile_layer(self, palette_counters):
        ld = self.layers.get("Profile")
        if ld is not None:
            return ld

        color = _pick_palette_color("BOARD_OUTLINE", palette_counters, BG_COLOR)
        color = _ensure_distinct_from_bg(color, BG_COLOR, "BOARD_OUTLINE", palette_counters)
        ld = LayerData("Profile", "PROFILE", "NONE", color)
        self.layers[ld.name] = ld

        insert_at = None
        for i, layer_name in enumerate(self.layer_order):
            layer = self.layers.get(layer_name)
            if layer is not None and _is_board_outline_layer_func(layer.layer_function):
                insert_at = i + 1
        if insert_at is None:
            self.layer_order.append(ld.name)
        else:
            self.layer_order.insert(insert_at, ld.name)
        return ld

    def _ensure_datum_layer(self, palette_counters):
        if self.datum_x is None or self.datum_y is None:
            return None

        ld = self.layers.get("Datum")
        if ld is not None:
            return ld

        color = _pick_palette_color("DATUM", palette_counters, BG_COLOR)
        color = _ensure_distinct_from_bg(color, BG_COLOR, "DATUM", palette_counters)
        ld = LayerData("Datum", "DATUM", "NONE", color)
        self.layers[ld.name] = ld

        insert_at = None
        for i, layer_name in enumerate(self.layer_order):
            layer = self.layers.get(layer_name)
            if layer is None:
                continue
            func = _layer_func_norm(layer.layer_function)
            if func in ("BOARD_OUTLINE", "PROFILE", "DATUM"):
                insert_at = i + 1
        if insert_at is None:
            self.layer_order.append(ld.name)
        else:
            self.layer_order.insert(insert_at, ld.name)
        return ld

    def _parse_step_profile(self, profile_el, palette_counters):
        polygons = []
        contours = []
        lines = []
        circles = []

        for contour_el in profile_el.findall(_TAG_CONTOUR):
            outer_poly = contour_el.find(_TAG_POLYGON)
            if outer_poly is None:
                continue
            coords = _parse_poly_coords(outer_poly)
            if len(coords) < 3:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            if xs[0] != xs[-1] or ys[0] != ys[-1]:
                xs.append(xs[0]); ys.append(ys[0])

            cutouts = []
            for cut_el in contour_el.findall(_TAG_CUTOUT):
                ccoords = _parse_poly_coords(cut_el)
                if len(ccoords) < 3:
                    continue
                cxs = [c[0] for c in ccoords]
                cys = [c[1] for c in ccoords]
                if cxs[0] != cxs[-1] or cys[0] != cys[-1]:
                    cxs.append(cxs[0]); cys.append(cys[0])
                cutouts.append((cxs, cys))

            if cutouts:
                contours.append((xs, ys, cutouts, {}))
            else:
                polygons.append((xs, ys, {}))
            self.board_outline.append((xs, ys))

        for poly_el in profile_el.findall(_TAG_POLYGON):
            coords = _parse_poly_coords(poly_el)
            if len(coords) < 3:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            if xs[0] != xs[-1] or ys[0] != ys[-1]:
                xs.append(xs[0]); ys.append(ys[0])
            polygons.append((xs, ys, {}))
            self.board_outline.append((xs, ys))

        # Some exports encode profile holes as direct <Cutout> children of <Profile>
        # rather than nesting under <Contour>. Preserve them as closed outline loops.
        for cut_el in profile_el.findall(_TAG_CUTOUT):
            ccoords = _parse_poly_coords(cut_el)
            if len(ccoords) < 3:
                continue
            cxs = [c[0] for c in ccoords]
            cys = [c[1] for c in ccoords]
            if cxs[0] != cxs[-1] or cys[0] != cys[-1]:
                cxs.append(cxs[0]); cys.append(cys[0])
            lines.append((cxs, cys, _MIN_LINE_WIDTH, {}))
            self.board_outline.append((cxs, cys))

        for pl_el in profile_el.iter(_TAG_POLYLINE):
            coords = _parse_poly_coords(pl_el)
            if len(coords) < 2:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            lw = self._resolve_shape_line_width(pl_el)
            lines.append((xs, ys, lw, {}))
            self.board_outline.append((xs, ys))

        for ln_el in profile_el.findall(_TAG_LINE):
            x0 = _float(ln_el.get("startX"))
            y0 = _float(ln_el.get("startY"))
            x1 = _float(ln_el.get("endX"))
            y1 = _float(ln_el.get("endY"))
            if x0 == x1 and y0 == y1:
                continue
            lw = self._resolve_shape_line_width(ln_el)
            xs = [x0, x1]
            ys = [y0, y1]
            lines.append((xs, ys, lw, {}))
            self.board_outline.append((xs, ys))

        for arc_el in profile_el.findall(_TAG_ARC):
            coords = _parse_arc_coords(arc_el)
            if len(coords) < 2:
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            lw = self._resolve_shape_line_width(arc_el)
            lines.append((xs, ys, lw, {}))
            self.board_outline.append((xs, ys))

        for circ_el in profile_el.findall(_TAG_CIRCLE):
            d = _float(circ_el.get("diameter", "0"))
            if d <= 0:
                continue
            cx = _float(circ_el.get("x", "0"))
            cy = _float(circ_el.get("y", "0"))
            circles.append((cx, cy, d / 2, {}))

        if not (polygons or contours or lines or circles):
            return

        ld = self._ensure_profile_layer(palette_counters)
        ld.polygons.extend(polygons)
        ld.contours.extend(contours)
        ld.lines.extend(lines)
        ld.circles.extend(circles)

    def _collect_user_geometry(self, container_el, polys, lines, circles):
        """Extract relative geometry from UserSpecial (direct or Feature-wrapped)."""
        for child in container_el:
            tag = child.tag.split("}")[-1]
            if tag in ("Feature", "UserSpecial"):
                self._collect_user_geometry(child, polys, lines, circles)
                continue
            if tag == "Contour":
                outer = child.find(_TAG_POLYGON)
                if outer is None:
                    continue
                coords = _parse_poly_coords(outer)
                if len(coords) < 3:
                    continue
                xs = [c[0] for c in coords]
                ys = [c[1] for c in coords]
                if xs[0] != xs[-1] or ys[0] != ys[-1]:
                    xs.append(xs[0]); ys.append(ys[0])
                polys.append((xs, ys))
            elif tag == "Polygon":
                coords = _parse_poly_coords(child)
                if len(coords) < 3:
                    continue
                xs = [c[0] for c in coords]
                ys = [c[1] for c in coords]
                if xs[0] != xs[-1] or ys[0] != ys[-1]:
                    xs.append(xs[0]); ys.append(ys[0])
                polys.append((xs, ys))
            elif tag == "Polyline":
                coords = _parse_poly_coords(child)
                if len(coords) >= 2:
                    lw = self._resolve_shape_line_width(child)
                    lines.append(([c[0] for c in coords], [c[1] for c in coords], lw))
            elif tag == "Line":
                x0 = _float(child.get("startX"))
                y0 = _float(child.get("startY"))
                x1 = _float(child.get("endX"))
                y1 = _float(child.get("endY"))
                if x0 == x1 and y0 == y1:
                    continue
                lw = self._resolve_shape_line_width(child)
                lines.append(([x0, x1], [y0, y1], lw))
            elif tag == "Arc":
                coords = _parse_arc_coords(child)
                if len(coords) >= 2:
                    lw = self._resolve_shape_line_width(child)
                    lines.append(([c[0] for c in coords], [c[1] for c in coords], lw))
            elif tag == "Circle":
                d = _float(child.get("diameter", "0"))
                if d > 0:
                    fill_desc = child.find(_TAG_FILL_DESC)
                    line_desc = child.find(_TAG_LINE_DESC)
                    hollow = (
                        fill_desc is not None
                        and fill_desc.get("fillProperty", "").upper() == "HOLLOW"
                    )
                    linewidth = (
                        _norm_line_width(_float(line_desc.get("lineWidth", "0.001")))
                        if line_desc is not None
                        else _MIN_LINE_WIDTH
                    )
                    circles.append((0.0, 0.0, d / 2, hollow, linewidth))

    def _parse_dictionary_entry(self, entry):
        shape_tags = {
            "Circle", "Rect", "Square", "Diamond", "Oval",
            "RectCenter", "RectCham", "RectCorner", "RectRound",
            "Donut", "Oblong", "Ellipse", "Octagon",
            "Hexagon", "Moire", "Thermal", "Butterfly", "RoundedRect",
        }

        tag = entry.tag
        if tag == _TAG_ENTRY_LINE_DESC:
            eid = entry.get("id", "")
            ld = entry.find(_TAG_LINE_DESC)
            if ld is not None:
                lw = ld.get("lineWidth")
                if lw is not None:
                    self._line_widths[eid] = _norm_line_width(_float(lw))
            return

        if tag == _TAG_ENTRY_STANDARD:
            eid = entry.get("id", "")
            std_parsed = False
            for child in entry:
                local = child.tag.split("}")[-1]
                if local in shape_tags:
                    xf = child.find(_TAG_XFORM)
                    sh_rot = _float(xf.get("rotation", "0")) if xf is not None else 0.0
                    sh_mir = (xf.get("mirror", "false").lower() == "true") if xf is not None else False
                    self._std_shapes[eid] = (local, dict(child.attrib), sh_rot, sh_mir)
                    std_parsed = True
                    break
            if not std_parsed:
                contour_polys = []
                for contour_el in entry.findall(_TAG_CONTOUR):
                    outer = contour_el.find(_TAG_POLYGON)
                    if outer is None:
                        continue
                    coords = _parse_poly_coords(outer)
                    if len(coords) >= 3:
                        xs = [c[0] for c in coords]
                        ys = [c[1] for c in coords]
                        if xs[0] != xs[-1] or ys[0] != ys[-1]:
                            xs.append(xs[0]); ys.append(ys[0])
                        contour_polys.append((xs, ys))
                if contour_polys:
                    xf = entry.find(_TAG_XFORM)
                    sh_rot = _float(xf.get("rotation", "0")) if xf is not None else 0.0
                    sh_mir = (xf.get("mirror", "false").lower() == "true") if xf is not None else False
                    self._user_shapes[eid] = contour_polys
                    self._std_shapes[eid] = ("USER_POLY", {}, sh_rot, sh_mir)
            return

        if tag == _TAG_ENTRY_COLOR:
            eid = entry.get("id", "")
            col = entry.find(_TAG_COLOR)
            if col is not None:
                r = int(col.get("r", 128))
                g = int(col.get("g", 128))
                b = int(col.get("b", 128))
                self._color_map[eid] = f"#{r:02X}{g:02X}{b:02X}"
            return

        if tag == _TAG_ENTRY_USER:
            eid = entry.get("id", "")
            spec = entry.find(_TAG_USER_SPECIAL)
            if spec is None:
                for child in entry:
                    if child.tag.split("}")[-1] in ("UserSpecial", "Text", "Simple"):
                        spec = child
                        break
            if spec is None:
                return
            polys = []
            lines = []
            circles = []
            self._collect_user_geometry(spec, polys, lines, circles)
            if polys:
                self._user_shapes[eid] = polys
            if lines:
                self._user_lines[eid] = lines
            if circles:
                self._user_circles[eid] = circles
            return

    def _add_layer_definition(self, layer_el, palette_counters):
        name = layer_el.get("name", "")
        func = layer_el.get("layerFunction", "DOCUMENT")
        side = layer_el.get("side", "NONE")
        if func in ("DIELCORE", "DIELPREG"):
            return

        color_key = f"COLOR_{name}"
        if color_key in self._color_map:
            color = self._color_map[color_key]
        elif func == "DRILL":
            color = "#888888"
        else:
            color = _pick_palette_color(func, palette_counters, BG_COLOR)
        color = _ensure_distinct_from_bg(color, BG_COLOR, func, palette_counters)

        ld = LayerData(name, func, side, color)
        ld.polarity = layer_el.get("polarity", "POSITIVE").upper()
        self.layers[name] = ld
        if func in ("DIELCORE", "DIELPREG", "DRILL"):
            return
        self.layer_order.append(name)

    def _parse_padstack_def(self, psd):
        pname = psd.get("name", "")
        if not pname:
            return
        layer_map = {}
        for ppd in psd.findall(_TAG_PADSTACK_PAD_DEF):
            lr = ppd.get("layerRef", "")
            pu = ppd.get("padUse", "")
            pu_u = pu.upper()
            spr = ppd.find(_TAG_STD_PRIM_REF)
            upr = ppd.find(_TAG_USER_PRIM_REF)
            if spr is not None:
                sid = spr.get("id", "")
                if sid:
                    layer_map.setdefault(lr, {})[pu] = (sid, False)
                    self._pad_id_uses.setdefault(lr, {}).setdefault((sid, False), set()).add(pu_u)
            elif upr is not None:
                uid = upr.get("id", "")
                if uid:
                    layer_map.setdefault(lr, {})[pu] = (uid, True)
                    self._pad_id_uses.setdefault(lr, {}).setdefault((uid, True), set()).add(pu_u)
        self._padstack_defs[pname] = layer_map

    def _compute_bbox(self):
        """Compute board bounding box by scanning all layer features once."""
        xmin = ymin =  math.inf
        xmax = ymax = -math.inf
        for ld in self.layers.values():
            for lxs, lys, *_ in ld.polygons:
                if lxs:
                    xmin = min(xmin, min(lxs)); xmax = max(xmax, max(lxs))
                    ymin = min(ymin, min(lys)); ymax = max(ymax, max(lys))
            for lxs, lys, _c, *_ in ld.contours:
                if lxs:
                    xmin = min(xmin, min(lxs)); xmax = max(xmax, max(lxs))
                    ymin = min(ymin, min(lys)); ymax = max(ymax, max(lys))
            for lxs, lys, _lw, *_ in ld.lines:
                if lxs:
                    xmin = min(xmin, min(lxs)); xmax = max(xmax, max(lxs))
                    ymin = min(ymin, min(lys)); ymax = max(ymax, max(lys))
            for cx, cy, r, *_ in ld.circles:
                xmin = min(xmin, cx - r); xmax = max(xmax, cx + r)
                ymin = min(ymin, cy - r); ymax = max(ymax, cy + r)
        if xmin != math.inf:
            self.bbox = (xmin, xmax, ymin, ymax)
        else:
            self.bbox = None

    # ── header ───────────────────────────────────────────────────────────────

    def _parse_header(self, root):
        # IPC-2581 revision from root element attribute
        self.ipc_revision = root.get("revision", "") or root.get("version", "") or self.ipc_revision
        self.ipc_revision_norm = self._normalize_revision(self.ipc_revision)
        schema_loc = root.get(f"{{{XSI_NS}}}schemaLocation", "")
        if schema_loc:
            self.ipc_schema_hint = self._parse_schema_hint(schema_loc)
        elif not self.ipc_schema_hint and self.ipc_revision_norm in REVISION_SCHEMA_MAP:
            self.ipc_schema_hint = REVISION_SCHEMA_MAP[self.ipc_revision_norm]
        # StepRef name from Content element (child of root)
        step_ref_el = root.find(f".//{ns('StepRef')}")
        if step_ref_el is not None:
            self.step_ref_name = step_ref_el.get("name", "")
        datum_el = root.find(f".//{ns('Datum')}")
        if datum_el is not None:
            self.datum_x = _float(datum_el.get("x", "0"))
            self.datum_y = _float(datum_el.get("y", "0"))
        fm_el = root.find(f".//{ns('FunctionMode')}")
        if fm_el is not None:
            self.function_mode = (fm_el.get("mode", "") or "").strip().upper()
            self.function_mode_level = (fm_el.get("level", "") or "").strip()
            self.function_mode_comment = (fm_el.get("comment", "") or "").strip()
        ecad = root.find(f".//{ns('Ecad')}")
        if ecad is None:
            return
        cad_hdr = ecad.find(ns("CadHeader"))
        if cad_hdr is not None:
            self.units = cad_hdr.get("units", "INCH")

    # ── dictionaries ─────────────────────────────────────────────────────────

    def _parse_dictionaries(self, root):
        # Single pass over all Dictionary* entries: dispatch by tag.
        for entry in root.iter():
            self._parse_dictionary_entry(entry)

    # ── CadHeader → layer definitions ────────────────────────────────────────

    def _parse_cad_header(self, root):
        ecad = root.find(f".//{ns('Ecad')}")
        if ecad is None:
            return
        cad_data = ecad.find(ns("CadData"))
        if cad_data is None:
            return
        palette_counters = {}   # func -> next index; each function cycles independently
        for layer_el in cad_data.findall(ns("Layer")):
            self._add_layer_definition(layer_el, palette_counters)

    # ── CadData → copper features ─────────────────────────────────────────────

    def _parse_cad_data(self, root):
        # Backward-compatibility entrypoint.
        self._parse_cad_data_single_pass(root)

    def _parse_cad_data_single_pass(self, root):
        ecad = root.find(f".//{ns('Ecad')}")
        if ecad is None:
            return
        cad_data = ecad.find(ns("CadData"))
        if cad_data is None:
            return

        self._pkg_outlines.clear()
        self._pkg_pin_counts.clear()
        self._pad_id_uses.clear()
        self._vip_signatures.clear()
        comp_records = []
        palette_counters = {}

        self._ensure_datum_layer(palette_counters)

        for step in cad_data.findall(_TAG_STEP):
            for profile_el in step.findall(_TAG_PROFILE):
                self._parse_step_profile(profile_el, palette_counters)

            # Parse padstack definitions for antipad/thermal lookups
            for psd in step.findall(_TAG_PAD_STACK_DEF):
                pname = psd.get("name", "")
                if not pname:
                    continue
                layer_map = {}
                for ppd in psd.findall(_TAG_PADSTACK_PAD_DEF):
                    lr = ppd.get("layerRef", "")
                    pu = ppd.get("padUse", "")
                    pu_u = pu.upper()
                    spr = ppd.find(_TAG_STD_PRIM_REF)
                    upr = ppd.find(_TAG_USER_PRIM_REF)
                    if spr is not None:
                        sid = spr.get("id", "")
                        if sid:
                            layer_map.setdefault(lr, {})[pu] = (sid, False)
                            self._pad_id_uses.setdefault(lr, {}).setdefault((sid, False), set()).add(pu_u)
                    elif upr is not None:
                        uid = upr.get("id", "")
                        if uid:
                            layer_map.setdefault(lr, {})[pu] = (uid, True)
                            self._pad_id_uses.setdefault(lr, {}).setdefault((uid, True), set()).add(pu_u)
                self._padstack_defs[pname] = layer_map

            # Parse package outlines once per step.
            for pkg_el in step.findall(_TAG_PACKAGE):
                pname = pkg_el.get("name", "")
                if not pname:
                    continue
                polys = self._extract_package_polys(pkg_el)
                if polys:
                    self._pkg_outlines[pname] = polys

                pin_count = 0
                for pe in pkg_el.findall(_TAG_PKG_PIN):
                    if pe.get("number", "") == "0":
                        continue
                    if "MECHANICAL" in pe.get("type", "").upper():
                        continue
                    pin_count += 1
                self._pkg_pin_counts[pname] = pin_count

            # Gather component placements (outline geometry built after all packages are known).
            for comp_el in step.findall(_TAG_COMPONENT):
                comp_records.append(self._build_component_record(comp_el))

            for lf in step.findall(_TAG_LAYER_FEATURE):
                layer_ref = lf.get("layerRef", "")
                if layer_ref not in self.layers:
                    color = _pick_palette_color("DOCUMENT", palette_counters, BG_COLOR)
                    self.layers[layer_ref] = LayerData(layer_ref, "DOCUMENT", "NONE", color)
                    self.layer_order.append(layer_ref)
                ld = self.layers[layer_ref]
                self._parse_layer_feature(lf, ld)
                self._parse_drills_in_layer_feature(lf, layer_ref)

        self._build_component_outline_layers(comp_records)
        self._mark_drill_vips_from_copper_sets()

    def _mark_drill_vips_from_copper_sets(self):
        """Tag drill hits that correspond to VIP/TVIP via definitions from copper Sets."""
        if not self._vip_signatures or not self.drills:
            return

        for dr in self.drills:
            if dr.drill_type in ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT"):
                continue
            net_u = str(dr.attributes.get("Net", "")).strip().upper()
            geom_u = str(dr.attributes.get("Geometry", "")).strip().upper()
            if not geom_u:
                continue
            tp_raw = str(dr.attributes.get("Test Point", "")).strip().upper()
            tp_val = True if tp_raw == "YES" else (False if tp_raw == "NO" else None)
            if ((net_u, geom_u, tp_val) in self._vip_signatures
                    or (net_u, geom_u, None) in self._vip_signatures):
                dr.attributes["VIP Via"] = "Yes"

    def _extract_package_polys(self, pkg_el):
        polys = []
        # Prefer package-level Outline geometry; use AssemblyDrawing only as fallback.
        for container_tag in (None, _TAG_ASSEMBLY_DRAWING):
            if container_tag is not None:
                containers = pkg_el.findall(container_tag)
            else:
                containers = [pkg_el]
            for container in containers:
                for outline_el in container.findall(_TAG_OUTLINE):
                    poly_el = outline_el.find(_TAG_POLYGON)
                    if poly_el is None:
                        continue
                    coords = _parse_poly_coords(poly_el)
                    if len(coords) < 3:
                        continue
                    xs = [c[0] for c in coords]
                    ys = [c[1] for c in coords]
                    if xs[0] != xs[-1] or ys[0] != ys[-1]:
                        xs.append(xs[0]); ys.append(ys[0])
                    polys.append((xs, ys))
                for poly_el in container.findall(_TAG_POLYGON):
                    coords = _parse_poly_coords(poly_el)
                    if len(coords) < 3:
                        continue
                    xs = [c[0] for c in coords]
                    ys = [c[1] for c in coords]
                    if xs[0] != xs[-1] or ys[0] != ys[-1]:
                        xs.append(xs[0]); ys.append(ys[0])
                    polys.append((xs, ys))
            if polys:
                break
        return polys

    def _resolve_component_side(self, layer_ref):
        """Map a component layerRef (e.g. F.Cu, B.Cu) to TOP/BOTTOM via its Layer definition."""
        ld = self.layers.get(layer_ref)
        if ld is not None and str(ld.side).upper() in ("TOP", "BOTTOM"):
            return str(ld.side).upper()
        ref_u = str(layer_ref).strip().upper()
        if ref_u in ("TOP", "BOTTOM"):
            return ref_u
        return "TOP"

    def _build_component_record(self, comp_el):
        loc_el = comp_el.find(_TAG_LOCATION)
        cx = _float(loc_el.get("x", "0")) if loc_el is not None else 0.0
        cy = _float(loc_el.get("y", "0")) if loc_el is not None else 0.0

        xf_el = comp_el.find(_TAG_XFORM)
        rotation = 0.0
        mirror = False
        if xf_el is not None:
            rotation = _float(xf_el.get("rotation", "0.0"))
            mirror = xf_el.get("mirror", "false").lower() == "true"

        ns_attrs = {
            nsa.get("name", ""): nsa.get("value", "")
            for nsa in comp_el.findall(_TAG_NONSTANDARD_ATTR)
            if nsa.get("name", "")
        }

        return {
            "package_ref": comp_el.get("packageRef", ""),
            "side": self._resolve_component_side(comp_el.get("layerRef", "TOP")),
            "ref_des": comp_el.get("refDes", ""),
            "cx": cx,
            "cy": cy,
            "rotation": rotation,
            "mirror": mirror,
            "mount_type": comp_el.get("mountType", ""),
            "part": comp_el.get("part", ""),
            "ns_attrs": ns_attrs,
        }

    def _build_component_outline_layers(self, comp_records):
        if not self._pkg_outlines or not comp_records:
            return

        layer_defs = {
            "TOP": ("__COMP_TOP__", "COMP_OUTLINE", "TOP", COMP_OUTLINE_COLORS["TOP"]),
            "BOTTOM": ("__COMP_BOT__", "COMP_OUTLINE", "BOTTOM", COMP_OUTLINE_COLORS["BOTTOM"]),
        }
        comp_layers = {}
        for side, (lname, lfunc, lside, lcolor) in layer_defs.items():
            comp_layers[side] = LayerData(lname, lfunc, lside, lcolor)

        for rec in comp_records:
            polys = self._pkg_outlines.get(rec["package_ref"])
            if not polys:
                continue

            angle = math.radians(rec["rotation"])
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)
            meta = {
                "Component": rec["ref_des"],
                "Package": rec["package_ref"],
                "Side": rec["side"],
                "_cx": rec["cx"],
                "_cy": rec["cy"],
                "_rotation": rec["rotation"],
                "_mirror": rec["mirror"],
                "_mount_type": rec["mount_type"],
                "_part": rec["part"],
                "_ns_attrs": rec["ns_attrs"],
            }
            ld = comp_layers.get(rec["side"] if rec["side"] in comp_layers else "TOP")

            for xs_local, ys_local in polys:
                out_xs = []
                out_ys = []
                for lx, ly in zip(xs_local, ys_local):
                    rx = lx * cos_a - ly * sin_a
                    ry = lx * sin_a + ly * cos_a
                    if rec["mirror"]:
                        rx = -rx
                    out_xs.append(rx + rec["cx"])
                    out_ys.append(ry + rec["cy"])
                ld.lines.append((out_xs, out_ys, 0.003, meta))

        for side in ("TOP", "BOTTOM"):
            ld = comp_layers[side]
            if not ld.lines:
                continue
            self.layers[ld.name] = ld
            if ld.name not in self.layer_order:
                self.layer_order.append(ld.name)

    def _parse_layer_feature(self, lf_el, ld: LayerData):
        _tag_set        = _TAG_SET
        _tag_ns_attr    = _TAG_NONSTANDARD_ATTR
        _tag_features   = _TAG_FEATURES
        _tag_xform      = _TAG_XFORM
        _tag_location   = _TAG_LOCATION
        _tag_contour    = _TAG_CONTOUR
        _tag_polygon    = _TAG_POLYGON
        _tag_cutout     = _TAG_CUTOUT
        _tag_polyline   = _TAG_POLYLINE
        _tag_line       = _TAG_LINE
        _tag_arc        = _TAG_ARC
        _tag_ldr        = _TAG_LINE_DESC_REF
        _tag_line_desc  = _TAG_LINE_DESC
        _tag_spr        = _TAG_STD_PRIM_REF
        _tag_upr        = _TAG_USER_PRIM_REF
        _tag_pad        = _TAG_PAD
        _tag_pin_ref    = _TAG_PIN_REF

        def _resolve_line_width(shape_el):
            ldr = shape_el.find(_tag_ldr)
            if ldr is not None:
                return _norm_line_width(self._line_widths.get(ldr.get("id", ""), 0.001))
            ldesc = shape_el.find(_tag_line_desc)
            if ldesc is not None:
                return _norm_line_width(_float(ldesc.get("lineWidth", "0.001")))
            return 0.001

        for set_el in lf_el.findall(_tag_set):
            # ── Collect Set-level metadata ────────────────────────────────────
            set_meta = {}
            net = set_el.get("net", "")
            comp_ref = set_el.get("componentRef", "")
            pad_usage = set_el.get("padUsage", "") or set_el.get("padusage", "")
            geometry = set_el.get("geometry", "") or set_el.get("geometryUsage", "")
            test_pt = (set_el.get("testPoint")
                       or set_el.get("testpoint")
                       or set_el.get("testpoints")
                       or "")
            test_pt = test_pt.strip().lower()
            ns_attrs = {}
            for nsa in set_el.findall(_tag_ns_attr):
                aname = nsa.get("name", "")
                aval  = nsa.get("value", "")
                if aname and not _is_vippo_metadata(aname, aval):
                    ns_attrs[aname] = aval
            if net:       set_meta["Net"] = net
            if comp_ref:  set_meta["Component"] = comp_ref
            if pad_usage: set_meta["Pad Usage"] = pad_usage
            if geometry:  set_meta["Geometry"] = geometry
            if test_pt in ("true", "1", "yes", "y"):
                set_meta["Test Point"] = "Yes"
            elif test_pt in ("false", "0", "no", "n"):
                set_meta["Test Point"] = "No"
            if ns_attrs:  set_meta["Attributes"] = ns_attrs

            # Capture VIP-via definitions from copper layer Set metadata.
            if _is_conductive_layer_func(ld.layer_function, include_plane=True):
                pu_u = (pad_usage or "").strip().upper()
                geom_u = (geometry or "").strip().upper()
                if pu_u == "VIA" and (geom_u.startswith("VIP") or geom_u.startswith("TVIP")):
                    net_u = (net or "").strip().upper()
                    tp_sig = None
                    if test_pt in ("true", "1", "yes", "y"):
                        tp_sig = True
                    elif test_pt in ("false", "0", "no", "n"):
                        tp_sig = False
                    # Always add net+geometry wildcard so drill records without
                    # explicit Test Point metadata can still be recognized.
                    self._vip_signatures.add((net_u, geom_u, None))
                    self._vip_signatures.add((net_u, geom_u, tp_sig))

            for feat_el in set_el.findall(_tag_features):
                # Read optional Features-level Xform (rotation/mirror of all shapes within)
                feat_xf = feat_el.find(_tag_xform)
                feat_rot = _float(feat_xf.get("rotation", "0")) if feat_xf is not None else 0.0
                feat_mir = (feat_xf.get("mirror", "false").lower() == "true") if feat_xf is not None else False

                loc = feat_el.find(_tag_location)
                ox = _float(loc.get("x")) if loc is not None else 0.0
                oy = _float(loc.get("y")) if loc is not None else 0.0

                # Line width resolved per-polyline below (LineDescRef is a child of Polyline)

                # Contours: outer filled polygon with optional Cutout holes
                contour_polygons = set()
                for contour_el in feat_el.iter(_tag_contour):
                    contour_polygons.update(contour_el.iter(_tag_polygon))
                    outer_poly = contour_el.find(_tag_polygon)
                    if outer_poly is None:
                        continue
                    coords = _parse_poly_coords(outer_poly)
                    if len(coords) < 3:
                        continue
                    xs = [c[0] + ox for c in coords]
                    ys = [c[1] + oy for c in coords]
                    if xs[0] != xs[-1] or ys[0] != ys[-1]:
                        xs.append(xs[0]); ys.append(ys[0])
                    cutouts = []
                    for cut_el in contour_el.findall(_tag_cutout):
                        ccoords = _parse_poly_coords(cut_el)
                        if len(ccoords) >= 3:
                            cxs = [c[0] + ox for c in ccoords]
                            cys = [c[1] + oy for c in ccoords]
                            if cxs[0] != cxs[-1] or cys[0] != cys[-1]:
                                cxs.append(cxs[0]); cys.append(cys[0])
                            cutouts.append((cxs, cys))
                    if cutouts:
                        ld.contours.append((xs, ys, cutouts, set_meta))
                    else:
                        ld.polygons.append((xs, ys, set_meta))

                # Standalone polygons, including those inside UserSpecial wrappers
                for poly_el in feat_el.iter(_tag_polygon):
                    if poly_el in contour_polygons:
                        continue
                    coords = _parse_poly_coords(poly_el)
                    if len(coords) >= 3:
                        xs = [c[0] + ox for c in coords]
                        ys = [c[1] + oy for c in coords]
                        if xs[0] != xs[-1] or ys[0] != ys[-1]:
                            xs.append(xs[0]); ys.append(ys[0])
                        ld.polygons.append((xs, ys, set_meta))

                # Polylines (traces)
                for pl_el in feat_el.iter(_tag_polyline):
                    coords = _parse_poly_coords(pl_el)
                    if len(coords) >= 2:
                        xs = [c[0] + ox for c in coords]
                        ys = [c[1] + oy for c in coords]
                        lw = _resolve_line_width(pl_el)
                        ld.lines.append((xs, ys, lw, set_meta))

                # Explicit line segments (some files wrap Line in UserSpecial)
                for ln_el in feat_el.iter(_tag_line):
                    x0 = _float(ln_el.get("startX")) + ox
                    y0 = _float(ln_el.get("startY")) + oy
                    x1 = _float(ln_el.get("endX")) + ox
                    y1 = _float(ln_el.get("endY")) + oy
                    if x0 == x1 and y0 == y1:
                        continue
                    lw = _resolve_line_width(ln_el)
                    ld.lines.append(([x0, x1], [y0, y1], lw, set_meta))

                # Explicit arcs as traces (including UserSpecial wrappers)
                for arc_el in feat_el.iter(_tag_arc):
                    coords = _parse_arc_coords(arc_el)
                    if len(coords) < 2:
                        continue
                    xs = [c[0] + ox for c in coords]
                    ys = [c[1] + oy for c in coords]
                    lw = _resolve_line_width(arc_el)
                    ld.lines.append((xs, ys, lw, set_meta))

                # Standard primitive shapes (pads) — inside Features
                # (Note: Pad elements at the Set level are handled below)
                for spr in feat_el.findall(_tag_spr):
                    sid = spr.get("id", "")
                    self._add_std_shape(ld, sid, ox, oy, set_meta, feat_rot, feat_mir)
                for upr in feat_el.findall(_tag_upr):
                    self._add_user_shape(ld, upr.get("id", ""), ox, oy, set_meta, feat_rot, feat_mir)

                # Board outline (Cutout / board outline layer)
                if ld.layer_function in ("BOARD_OUTLINE",):
                    for pl_el in feat_el.iter(_tag_polyline):
                        coords = _parse_poly_coords(pl_el)
                        if len(coords) >= 2:
                            xs = [c[0] + ox for c in coords]
                            ys = [c[1] + oy for c in coords]
                            self.board_outline.append((xs, ys))

            # Pad elements: via/component pads placed directly in a Set
            for pad_el in set_el.findall(_tag_pad):
                # Read Pad-level Xform (rotation/mirror of the pad shape)
                pad_xf = pad_el.find(_tag_xform)
                pad_rot = _float(pad_xf.get("rotation", "0")) if pad_xf is not None else 0.0
                pad_mir = (pad_xf.get("mirror", "false").lower() == "true") if pad_xf is not None else False

                ploc = pad_el.find(_tag_location)
                px = _float(ploc.get("x")) if ploc is not None else 0.0
                py = _float(ploc.get("y")) if ploc is not None else 0.0

                # Build pad-level meta: only copy set_meta if PinRef data needs adding
                pin_ref_el = pad_el.find(_tag_pin_ref)
                if pin_ref_el is not None:
                    pad_meta = dict(set_meta)
                    pr_comp = pin_ref_el.get("componentRef", "")
                    pr_pin  = pin_ref_el.get("pin", "")
                    pr_title = pin_ref_el.get("title", "")
                    if pr_comp: pad_meta["Component"] = pr_comp
                    if pr_pin:  pad_meta["Pin"] = pr_pin
                    if pr_title: pad_meta["Pin Title"] = pr_title
                else:
                    pad_meta = set_meta   # no copy needed — read-only reference

                # Mark pad-origin geometry so net layer summaries can exclude
                # pad-only/via-only layer presence from routed-copper layer lists.
                if pad_meta is set_meta:
                    pad_meta = dict(set_meta)
                pad_meta["_is_pad"] = True

                # The Feature child can be StandardPrimitiveRef, UserPrimitiveRef,
                # or any inline Feature (Contour, Circle, Polygon, etc.)
                feat_child = None
                for child in pad_el:
                    ctag = child.tag.split("}")[-1]
                    if ctag in ("Location", "Xform", "PinRef"):
                        continue
                    feat_child = child
                    break
                if feat_child is None:
                    continue
                ctag = feat_child.tag.split("}")[-1]

                # On negative plane layers, determine if this pad is copper (REGULAR only)
                # or a non-copper feature (ANTIPAD, THERMAL) by looking up the padstack.
                # The Set's geometry attribute names the PadStackDef to consult.
                if ld.polarity == "NEGATIVE":
                    pad_use_u = (set_meta.get("Pad Usage", "") or "").upper()
                    if ctag in ("StandardPrimitiveRef", "UserPrimitiveRef"):
                        placed_id = feat_child.get("id", "")
                        placed_is_user = (ctag == "UserPrimitiveRef")
                        padstack_name = set_meta.get("Geometry", "")
                        void_uses = {"ANTIPAD", "THERMAL", "CLEARANCE", "VOID"}
                        inferred = None
                        # Prefer explicit padUsage semantics when present.
                        if pad_use_u in ("ANTIPAD", "THERMAL", "CLEARANCE", "VOID"):
                            inferred = False
                        elif pad_use_u in ("REGULAR", "METAL"):
                            inferred = True

                        if inferred is None and padstack_name:
                            psd_layer = self._padstack_defs.get(
                                padstack_name, {}).get(ld.name, {})
                            # psd_layer = {padUse: (shape_id, is_user), ...}
                            regular_entry = psd_layer.get("REGULAR")
                            if regular_entry is not None and regular_entry[0] == placed_id:
                                inferred = True
                            elif regular_entry is not None and regular_entry[1] == placed_is_user:
                                for use_name, ref in psd_layer.items():
                                    if ref[0] == placed_id and ref[1] == placed_is_user and use_name.upper() in void_uses:
                                        inferred = False
                                        break

                        # Fallback: infer from layer-wide padstack definitions by primitive ID.
                        # This handles files where Set geometry is blank but primitive IDs are stable.
                        if inferred is None:
                            uses = self._pad_id_uses.get(ld.name, {}).get((placed_id, placed_is_user), set())
                            has_regular = "REGULAR" in uses
                            has_void = any(u in void_uses for u in uses)
                            if has_regular and not has_void:
                                inferred = True
                            elif has_void and not has_regular:
                                inferred = False

                        # Without reliable mapping on a negative layer, prefer void.
                        # Exception: test pads are always copper (through-holes).
                        is_test_pad = set_meta.get("Test Point") == "Yes"
                        is_copper = bool(inferred) if inferred is not None else is_test_pad
                        if pad_meta is set_meta:
                            pad_meta = dict(set_meta)
                        pad_meta["_copper"] = is_copper
                    else:
                        # Inline shapes in a negative Pad use padUsage when present;
                        # unresolved cases default to void to preserve antipads.
                        # Exception: test pads are always copper (through-holes).
                        is_test_pad = set_meta.get("Test Point") == "Yes"
                        is_copper = pad_use_u in ("REGULAR", "METAL") or is_test_pad
                        if pad_meta is set_meta:
                            pad_meta = dict(set_meta)
                        pad_meta["_copper"] = is_copper

                if ctag == "StandardPrimitiveRef":
                    self._add_std_shape(ld, feat_child.get("id", ""), px, py, pad_meta, pad_rot, pad_mir)
                elif ctag == "UserPrimitiveRef":
                    self._add_user_shape(ld, feat_child.get("id", ""), px, py, pad_meta, pad_rot, pad_mir)
                elif ctag == "Contour":
                    outer = feat_child.find(_tag_polygon)
                    if outer is not None:
                        coords = _parse_poly_coords(outer)
                        if len(coords) >= 3:
                            xs = [c[0] + px for c in coords]
                            ys = [c[1] + py for c in coords]
                            if xs[0] != xs[-1] or ys[0] != ys[-1]:
                                xs.append(xs[0]); ys.append(ys[0])
                            if pad_rot != 0.0 or pad_mir:
                                xs, ys = _rotate_shape(xs, ys, px, py, pad_rot, pad_mir)
                            ld.polygons.append((xs, ys, pad_meta))
                elif ctag == "Polygon":
                    coords = _parse_poly_coords(feat_child)
                    if len(coords) >= 3:
                        xs = [c[0] + px for c in coords]
                        ys = [c[1] + py for c in coords]
                        if xs[0] != xs[-1] or ys[0] != ys[-1]:
                            xs.append(xs[0]); ys.append(ys[0])
                        if pad_rot != 0.0 or pad_mir:
                            xs, ys = _rotate_shape(xs, ys, px, py, pad_rot, pad_mir)
                        ld.polygons.append((xs, ys, pad_meta))
                elif ctag == "Circle":
                    d = _float(feat_child.get("diameter", "0"))
                    ld.circles.append((px, py, d / 2, pad_meta))

    def _add_std_shape(self, ld: LayerData, shape_id: str, ox: float, oy: float,
                       meta=None, rotation=0.0, mirror=False):
        if meta is None:
            meta = {}
        if shape_id not in self._std_shapes:
            # Fallback: some dictionary entries may only have polygonized data.
            if (shape_id in self._user_shapes
                    or shape_id in self._user_lines
                    or shape_id in self._user_circles):
                self._add_user_shape(ld, shape_id, ox, oy, meta, rotation, mirror)
            return
        stype, params, sh_rot, sh_mir = self._std_shapes[shape_id]

        def _xf(xs, ys):
            """Apply shape-dictionary Xform then placement Xform around (ox, oy)."""
            if sh_rot != 0.0 or sh_mir:
                xs, ys = _rotate_shape(xs, ys, ox, oy, sh_rot, sh_mir)
            if rotation != 0.0 or mirror:
                xs, ys = _rotate_shape(xs, ys, ox, oy, rotation, mirror)
            return xs, ys

        if stype == "Circle":
            r = _float(params.get("diameter", "0")) / 2
            ld.circles.append((ox, oy, r, meta))
        elif stype in ("Rect", "Square", "RectCenter"):
            w = _float(params.get("width", params.get("side", "0")))
            h = _float(params.get("height", w))
            xs = [ox - w/2, ox + w/2, ox + w/2, ox - w/2, ox - w/2]
            ys = [oy - h/2, oy - h/2, oy + h/2, oy + h/2, oy - h/2]
            xs, ys = _xf(xs, ys)
            ld.polygons.append((xs, ys, meta))
        elif stype == "RectCorner":
            # Defined by absolute corners (not centered)
            x0 = _float(params.get("lowerLeftX", "0"))
            y0 = _float(params.get("lowerLeftY", "0"))
            x1 = _float(params.get("upperRightX", "0"))
            y1 = _float(params.get("upperRightY", "0"))
            xs = [ox + x0, ox + x1, ox + x1, ox + x0, ox + x0]
            ys = [oy + y0, oy + y0, oy + y1, oy + y1, oy + y0]
            xs, ys = _xf(xs, ys)
            ld.polygons.append((xs, ys, meta))
        elif stype == "RectCham":
            w = _float(params.get("width", "0"))
            h = _float(params.get("height", "0"))
            c = _float(params.get("chamfer", "0"))
            # Which corners get chamfered (default all True)
            ur = params.get("upperRight", "true").lower() != "false"
            ul = params.get("upperLeft",  "true").lower() != "false"
            ll = params.get("lowerLeft",  "true").lower() != "false"
            lr = params.get("lowerRight", "true").lower() != "false"
            x0, x1 = ox - w/2, ox + w/2
            y0, y1 = oy - h/2, oy + h/2
            pts = []
            # Bottom-left
            if ll: pts += [(x0 + c, y0), (x0, y0 + c)]
            else:  pts += [(x0, y0)]
            # Top-left
            if ul: pts += [(x0, y1 - c), (x0 + c, y1)]
            else:  pts += [(x0, y1)]
            # Top-right
            if ur: pts += [(x1 - c, y1), (x1, y1 - c)]
            else:  pts += [(x1, y1)]
            # Bottom-right
            if lr: pts += [(x1, y0 + c), (x1 - c, y0)]
            else:  pts += [(x1, y0)]
            pts.append(pts[0])  # close
            xs, ys = _xf([p[0] for p in pts], [p[1] for p in pts])
            ld.polygons.append((xs, ys, meta))
        elif stype == "RectRound":
            w = _float(params.get("width", "0"))
            h = _float(params.get("height", "0"))
            r = _float(params.get("radius", "0"))
            ur = params.get("upperRight", "true").lower() != "false"
            ul = params.get("upperLeft",  "true").lower() != "false"
            ll = params.get("lowerLeft",  "true").lower() != "false"
            lr = params.get("lowerRight", "true").lower() != "false"
            x0, x1 = ox - w/2, ox + w/2
            y0, y1 = oy - h/2, oy + h/2
            n = 8  # arc segments per corner
            pts = []
            def arc(cx, cy, r, a_start, a_end):
                return [(cx + r*math.cos(a_start + (a_end-a_start)*i/n),
                         cy + r*math.sin(a_start + (a_end-a_start)*i/n))
                        for i in range(n + 1)]
            # Bottom-left corner
            if ll: pts += arc(x0 + r, y0 + r, r, math.pi, 3*math.pi/2)
            else:  pts.append((x0, y0))
            # Bottom-right corner
            if lr: pts += arc(x1 - r, y0 + r, r, 3*math.pi/2, 2*math.pi)
            else:  pts.append((x1, y0))
            # Top-right corner
            if ur: pts += arc(x1 - r, y1 - r, r, 0, math.pi/2)
            else:  pts.append((x1, y1))
            # Top-left corner
            if ul: pts += arc(x0 + r, y1 - r, r, math.pi/2, math.pi)
            else:  pts.append((x0, y1))
            pts.append(pts[0])  # close
            xs, ys = _xf([p[0] for p in pts], [p[1] for p in pts])
            ld.polygons.append((xs, ys, meta))
        elif stype == "Diamond":
            w = _float(params.get("width", "0")) / 2
            h = _float(params.get("height", "0")) / 2
            xs = [ox, ox + w, ox, ox - w, ox]
            ys = [oy + h, oy, oy - h, oy, oy + h]
            xs, ys = _xf(xs, ys)
            ld.polygons.append((xs, ys, meta))
        elif stype in ("Oval", "Oblong"):
            w = _float(params.get("width", "0"))
            h = _float(params.get("height", "0"))
            xs, ys = _oval_outline(ox, oy, w, h)
            xs, ys = _xf(xs, ys)
            ld.polygons.append((xs, ys, meta))
        elif stype == "Ellipse":
            w = _float(params.get("width", "0")) / 2
            h = _float(params.get("height", "0")) / 2
            n = 24
            xs = [ox + w*math.cos(2*math.pi*i/n) for i in range(n+1)]
            ys = [oy + h*math.sin(2*math.pi*i/n) for i in range(n+1)]
            xs, ys = _xf(xs, ys)
            ld.polygons.append((xs, ys, meta))
        elif stype == "Hexagon":
            side = _float(params.get("length", "0"))
            pts = [(ox + side*math.cos(math.pi/2 + math.pi*i/3),
                    oy + side*math.sin(math.pi/2 + math.pi*i/3)) for i in range(6)]
            pts.append(pts[0])
            xs, ys = _xf([p[0] for p in pts], [p[1] for p in pts])
            ld.polygons.append((xs, ys, meta))
        elif stype == "Octagon":
            side = _float(params.get("length", "0"))
            r = side / (2 * math.sin(math.pi/8))
            pts = [(ox + r*math.cos(math.pi/8 + math.pi*i/4),
                    oy + r*math.sin(math.pi/8 + math.pi*i/4)) for i in range(8)]
            pts.append(pts[0])
            xs, ys = _xf([p[0] for p in pts], [p[1] for p in pts])
            ld.polygons.append((xs, ys, meta))
        elif stype == "Donut":
            # Render as an annular ring: outer circle only (inner hole not subtracted in simple mode)
            od = _float(params.get("outerDiameter", "0"))
            ld.circles.append((ox, oy, od / 2, meta))
        elif stype == "USER_POLY":
            for xs, ys in self._user_shapes.get(shape_id, []):
                txs = [x + ox for x in xs]
                tys = [y + oy for y in ys]
                txs, tys = _xf(txs, tys)
                ld.polygons.append((txs, tys, meta))
        else:
            # fallback: small dot
            ld.circles.append((ox, oy, 0.005, meta))

    def _add_user_shape(self, ld: LayerData, shape_id: str, ox: float, oy: float,
                        meta=None, rotation=0.0, mirror=False):
        """Render a user-defined shape (EntryUser) at (ox, oy)."""
        if meta is None:
            meta = {}
        if (shape_id not in self._user_shapes
                and shape_id not in self._user_lines
                and shape_id not in self._user_circles):
            return
        for xs, ys in self._user_shapes.get(shape_id, []):
            txs = [x + ox for x in xs]
            tys = [y + oy for y in ys]
            if rotation != 0.0 or mirror:
                txs, tys = _rotate_shape(txs, tys, ox, oy, rotation, mirror)
            ld.polygons.append((txs, tys, meta))
        for xs, ys, lw in self._user_lines.get(shape_id, []):
            txs = [x + ox for x in xs]
            tys = [y + oy for y in ys]
            if rotation != 0.0 or mirror:
                txs, tys = _rotate_shape(txs, tys, ox, oy, rotation, mirror)
            ld.lines.append((txs, tys, lw, meta))
        for circle in self._user_circles.get(shape_id, []):
            cx, cy, r = circle[:3]
            hollow = bool(circle[3]) if len(circle) > 3 else False
            linewidth = circle[4] if len(circle) > 4 else _MIN_LINE_WIDTH
            ccx, ccy = ox + cx, oy + cy
            if rotation != 0.0 or mirror:
                txs, tys = _rotate_shape([ccx], [ccy], ox, oy, rotation, mirror)
                ccx, ccy = txs[0], tys[0]
            circle_meta = dict(meta)
            if hollow:
                circle_meta["_hollow"] = True
                circle_meta["_stroke_width"] = linewidth
            ld.circles.append((ccx, ccy, r, circle_meta))

    # ── Drills ───────────────────────────────────────────────────────────────

    def _norm_backdrill_layer(self, val, top_name, bot_name, conductor_count):
        if not val:
            return val
        if val == top_name or val.upper() == "TOP":
            return "TOP"
        if val == bot_name or val.upper() == "BOTTOM":
            return "BOTTOM"
        if len(val) > 1 and val[0].upper() == "L" and val[1:].isdigit():
            idx = int(val[1:])
            if idx == 1:
                return "TOP"
            if conductor_count and idx == conductor_count:
                return "BOTTOM"
        return val

    def _parse_drills_in_layer_feature(self, lf, layer_ref):
        is_drill_layer = (
            "DRILL" in layer_ref.upper() or
            (layer_ref in self.layers and self.layers[layer_ref].layer_function == "DRILL")
        )
        set_elements = lf.findall(_TAG_SET)
        has_slot_cavities = any(
            set_el.find(_TAG_SLOT_CAVITY) is not None
            for set_el in set_elements
        )
        if not is_drill_layer and not has_slot_cavities:
            return

        conductor = [
            n for n in self.layer_order
            if n in self.layers and _is_conductive_layer_func(self.layers[n].layer_function, include_plane=True)
        ]
        top_name = conductor[0] if conductor else "TOP"
        bot_name = conductor[-1] if conductor else "BOTTOM"
        conductor_count = len(conductor)

        drill_span_start = ""
        drill_span_end = ""
        if layer_ref.upper().startswith("DRILL_"):
            suffix = layer_ref[len("DRILL_"):]
            parts = suffix.rsplit("-", 1)
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                drill_span_start = f"L{parts[0]}"
                drill_span_end = f"L{parts[1]}"

        for set_el in set_elements:
            set_net = set_el.get("net", "")
            set_comp_ref = set_el.get("componentRef", "")
            set_pad_use = set_el.get("padUsage", "") or set_el.get("padusage", "")
            set_plate = set_el.get("plate", "")
            set_geom = set_el.get("geometry", "") or set_el.get("geometryUsage", "")
            set_test_pt = (
                set_el.get("testPoint")
                or set_el.get("testpoint")
                or set_el.get("testpoints")
                or ""
            ).strip().lower()
            set_ns_attrs = {}
            for nsa in set_el.findall(_TAG_NONSTANDARD_ATTR):
                aname = nsa.get("name", "")
                aval = nsa.get("value", "")
                if aname and not _is_vippo_metadata(aname, aval):
                    set_ns_attrs[aname] = aval

            for hole_el in set_el.findall(_TAG_HOLE):
                dr = DrillRecord()
                dr.x = _float(hole_el.get("x", "0"))
                dr.y = _float(hole_el.get("y", "0"))
                dr.diameter = _float(hole_el.get("diameter", "0"))
                dr.finished_size = dr.diameter
                dr.name = hole_el.get("name", "")
                dr.component_ref = set_comp_ref
                dr.pad_usage = set_pad_use
                if set_net:
                    dr.attributes["Net"] = set_net
                if set_plate:
                    dr.attributes["Plate"] = set_plate
                if set_geom:
                    dr.attributes["Geometry"] = set_geom
                if set_test_pt in ("true", "1", "yes", "y"):
                    dr.attributes["Test Point"] = "Yes"
                elif set_test_pt in ("false", "0", "no", "n"):
                    dr.attributes["Test Point"] = "No"
                dr.attributes.update(set_ns_attrs)

                plating_raw = hole_el.get("platingStatus", "PLATED").upper()
                dr.attributes["Plating Status"] = plating_raw
                dr.plating = "NON_PLATED" if ("NON" in plating_raw or "UNPLATED" in plating_raw) else "PLATED"
                dr.start_layer = hole_el.get("startLayer", "")
                dr.end_layer = hole_el.get("endLayer", "")
                if not dr.start_layer and drill_span_start:
                    dr.start_layer = drill_span_start
                if not dr.end_layer and drill_span_end:
                    dr.end_layer = drill_span_end

                backdrill_el = hole_el.find(_TAG_BACKDRILL)
                if backdrill_el is not None:
                    dr.drill_type = "BACKDRILL"
                    sl = backdrill_el.get("startLayer") or dr.start_layer or backdrill_el.get("fromSide", "")
                    el = backdrill_el.get("endLayer") or dr.end_layer or backdrill_el.get("toSide", "")
                    if sl:
                        dr.start_layer = sl
                    if el:
                        dr.end_layer = el
                    dr.backdrill_depth = _float(backdrill_el.get("depth", backdrill_el.get("drillDepth", "0")))
                elif layer_ref.upper().startswith("BACKDRILL_"):
                    dr.drill_type = "BACKDRILL"
                    suffix = layer_ref[len("BACKDRILL_"):]
                    parts = suffix.rsplit("-", 1)
                    to_part = parts[-1]
                    from_part = parts[0] if len(parts) > 1 else ""
                    if not dr.start_layer:
                        dr.start_layer = f"L{from_part}" if from_part else (self.layers[layer_ref].side if layer_ref in self.layers else "?")
                    if not dr.end_layer:
                        dr.end_layer = f"L{to_part}"
                elif hole_el.find(_TAG_SLOT) is not None:
                    dr.drill_type = "PLATED_SLOT" if dr.plating == "PLATED" else "NON_PLATED_SLOT"
                else:
                    start_l = self._norm_backdrill_layer(dr.start_layer, top_name, bot_name, conductor_count)
                    end_l = self._norm_backdrill_layer(dr.end_layer, top_name, bot_name, conductor_count)
                    if start_l and end_l:
                        if (start_l == top_name and end_l == bot_name) or (start_l == bot_name and end_l == top_name):
                            dr.drill_type = "THRU"
                        elif (start_l not in (top_name, bot_name)) and (end_l not in (top_name, bot_name)):
                            dr.drill_type = "BURIED"
                        else:
                            dr.drill_type = "BLIND"
                    else:
                        dr.drill_type = "THRU"

                if dr.drill_type == "BACKDRILL":
                    dr.start_layer = self._norm_backdrill_layer(dr.start_layer, top_name, bot_name, conductor_count)
                    dr.end_layer = self._norm_backdrill_layer(dr.end_layer, top_name, bot_name, conductor_count)

                self.drills.append(dr)

            for slot_el in set_el.findall(_TAG_SLOT_CAVITY):
                plating_raw = slot_el.get("platingStatus", "PLATED").upper()
                outline_el = slot_el.find(f".//{_TAG_POLYGON}")
                if outline_el is not None:
                    coords = _parse_poly_coords(outline_el)
                    xs = [c[0] for c in coords]
                    ys = [c[1] for c in coords]
                else:
                    oval_el = slot_el.find(_TAG_OVAL)
                    loc_el = slot_el.find(_TAG_LOCATION)
                    if oval_el is None or loc_el is None:
                        continue
                    cx = _float(loc_el.get("x", "0"))
                    cy = _float(loc_el.get("y", "0"))
                    width = _float(oval_el.get("width", "0"))
                    height = _float(oval_el.get("height", "0"))
                    xs, ys = _oval_outline(cx, cy, width, height)
                    xform_el = slot_el.find(_TAG_XFORM)
                    if xform_el is not None:
                        rotation = _float(xform_el.get("rotation", "0"))
                        mirror = xform_el.get("mirror", "false").lower() == "true"
                        xs, ys = _rotate_shape(xs, ys, cx, cy, rotation, mirror)
                if len(xs) < 3:
                    continue
                dr = DrillRecord()
                if "NON" in plating_raw or "UNPLATED" in plating_raw:
                    dr.plating = "NON_PLATED"
                    dr.drill_type = "NON_PLATED_SLOT"
                else:
                    dr.plating = "PLATED"
                    dr.drill_type = "PLATED_SLOT"
                dr.name = slot_el.get("name", "")
                dr.component_ref = set_comp_ref
                dr.pad_usage = set_pad_use
                if set_net:
                    dr.attributes["Net"] = set_net
                if set_plate:
                    dr.attributes["Plate"] = set_plate
                if set_geom:
                    dr.attributes["Geometry"] = set_geom
                if set_test_pt in ("true", "1", "yes", "y"):
                    dr.attributes["Test Point"] = "Yes"
                elif set_test_pt in ("false", "0", "no", "n"):
                    dr.attributes["Test Point"] = "No"
                dr.attributes.update(set_ns_attrs)
                dr.x = (min(xs) + max(xs)) / 2
                dr.y = (min(ys) + max(ys)) / 2
                dr.diameter = max(max(xs) - min(xs), max(ys) - min(ys))
                dr.finished_size = dr.diameter
                dr.outline_xs = xs
                dr.outline_ys = ys
                self._attach_slot_cutout_to_copper_pads(dr)
                self.drills.append(dr)

    def _attach_slot_cutout_to_copper_pads(self, slot):
        """Associate routed slot geometry with coincident copper pad outlines."""
        if slot.outline_xs is None or slot.outline_ys is None:
            return
        tolerance = 1e-6
        for ld in self.layers.values():
            if not _is_conductive_layer_func(ld.layer_function, include_plane=True):
                continue
            for xs, ys, meta in ld.polygons:
                if not (meta.get("_is_pad") and meta.get("_hollow")):
                    continue
                cx = (min(xs) + max(xs)) / 2
                cy = (min(ys) + max(ys)) / 2
                if abs(cx - slot.x) <= tolerance and abs(cy - slot.y) <= tolerance:
                    meta["_hollow_cutout"] = (
                        list(slot.outline_xs),
                        list(slot.outline_ys),
                    )

    def _parse_drills(self, root):
        """
        In this IPC-2581 export (Allegro), drill holes are stored as
        <Hole> elements directly inside <Set> within the DRILL layer's
        <LayerFeature>.  Each Hole carries x, y, diameter, platingStatus.
        """
        ecad = root.find(f".//{ns('Ecad')}")
        if ecad is None:
            return
        cad_data = ecad.find(ns("CadData"))
        if cad_data is None:
            return

        for step in cad_data.findall(_TAG_STEP):
            for lf in step.findall(_TAG_LAYER_FEATURE):
                layer_ref = lf.get("layerRef", "")
                self._parse_drills_in_layer_feature(lf, layer_ref)


# ─────────────────────────────────────────────────────────────────────────────
# Viewer Application
# ─────────────────────────────────────────────────────────────────────────────

def _ask_merge_or_replace(parent, open_name, new_name):
    """
    Show a modal dialog asking whether to merge or replace.
    Returns: "merge" | "replace" | "cancel"
    """
    result = {"value": "cancel"}
    dlg = tk.Toplevel(parent)
    dlg.title("Open File")
    dlg.configure(bg="#2B2B2B")
    dlg.resizable(False, False)
    dlg.transient(parent)
    dlg.grab_set()

    msg = (f"A file is already open:\n  {open_name}\n\n"
           f"What do you want to do with:\n  {new_name}?")
    tk.Label(dlg, text=msg, fg="#CCCCCC", bg="#2B2B2B",
             font=("Arial", 9), justify=tk.LEFT, wraplength=340).pack(
        padx=20, pady=(16, 12))

    btn_frame = tk.Frame(dlg, bg="#2B2B2B")
    btn_frame.pack(padx=20, pady=(0, 16))

    def _pick(val):
        result["value"] = val
        dlg.destroy()

    tk.Button(btn_frame, text="Merge",
              command=lambda: _pick("merge"),
              bg="#446644", fg="#FFFFFF", relief=tk.FLAT,
              font=("Arial", 9, "bold"), width=10,
              activebackground="#66AA66").pack(side=tk.LEFT, padx=6)
    tk.Button(btn_frame, text="Replace",
              command=lambda: _pick("replace"),
              bg="#664444", fg="#FFFFFF", relief=tk.FLAT,
              font=("Arial", 9, "bold"), width=10,
              activebackground="#AA6666").pack(side=tk.LEFT, padx=6)
    tk.Button(btn_frame, text="Cancel",
              command=lambda: _pick("cancel"),
              bg="#444466", fg="#FFFFFF", relief=tk.FLAT,
              font=("Arial", 9), width=8,
              activebackground="#6666AA").pack(side=tk.LEFT, padx=6)

    dlg.update_idletasks()
    pw = dlg.winfo_reqwidth()
    ph = dlg.winfo_reqheight()
    px = parent.winfo_rootx() + (parent.winfo_width()  - pw) // 2
    py = parent.winfo_rooty() + (parent.winfo_height() - ph) // 2
    dlg.geometry(f"{pw}x{ph}+{px}+{py}")
    parent.wait_window(dlg)
    return result["value"]


class See2581App(tk.Tk):
    def __init__(self):
        super().__init__()
        self._dpi_check_job = None
        self._dpi_scale = 1.0
        self._last_dpi = 0.0
        self._apply_dpi_scaling(force=True)

        self.title("See2581 – IPC-2581 Viewer")
        self.geometry("1400x900")
        self.configure(bg="#2B2B2B")
        self.resizable(True, True)

        self._parser = None
        self._bg_color = BG_COLOR       # canvas background (user-changeable)
        self._layer_vars = {}      # layer_name -> BooleanVar
        self._grp_vars = {}        # group_name -> BooleanVar
        self._drill_vars = {}      # drill_type -> BooleanVar
        self._layer_color_btns = {}
        self._artists = {}         # layer_name -> list of matplotlib artists
        self._rendered_layers = set()  # layer names with artists created in current scene
        self._drill_artists = {}   # drill_type/span -> list of matplotlib artists
        self._line_collections = []  # (LineCollection, [raw_widths_in_inches]) for zoom-reactive scaling
        self._ellipse_line_collections = []  # (EllipseCollection, [raw_widths_in_inches])
        self._stroke_quad_collections = []  # (PolyCollection, [static_verts], [(xs, ys, lw), ...])
        self._backdrill_vars = {}  # span_key -> BooleanVar
        self._drill_color_btns = {} # drill_key -> Label swatch widget
        self._loading = False
        self._xlim_cid = None           # callback id for zoom-reactive line widths
        self._ylim_cid = None           # callback id for zoom-reactive line widths
        self._overview_fig = None       # separate overview figure (left panel)
        self._overview_canvas = None    # tk canvas for overview figure
        self._overview_ax = None        # axes inside overview figure
        self._overview_view_rect = None # rectangle showing current viewport in overview
        self._overview_container = None # left-panel container for overview section
        self._overview_visible = True   # user toggle state for overview section
        self._overview_toggle_btn = None # toolbar button controlling overview visibility
        self._saved_special_visibility = {}  # persisted vis map for outline/profile/datum
        self._show_negative_as_positive = False  # render NEGATIVE layers using positive polarity rules
        self._last_file = None          # most recently opened file path
        self._last_dir = None           # directory for open dialog
        self._recent_files = []         # most recent opened files (max 10)
        self._recent_menu = None        # File -> Recent Files submenu
        self._layer_colors_saved = {}   # layer name -> color, restored from settings
        self._panel_font_size = 8       # font size for left panel checkboxes
        self._popup_font_size = 8       # font size for feature info popup
        self._comp_list_popup = None    # component list/search window
        self._net_list_popup = None     # net list/search window
        self._failure_data = {}         # ref_des -> {"count": int, "types": set}
        self._heatmap_artists = []      # matplotlib patches: (artist, side, level_key)
        self._heatmap_level_vars = {}   # level_key -> BooleanVar (True = visible)
        self._testpoint_artists = []    # matplotlib artists: (artist, side)
        self._testpoint_top_var = None  # BooleanVar for TOP testpoint overlay
        self._testpoint_bot_var = None  # BooleanVar for BOTTOM testpoint overlay
        self._testpoint_top_color = "#00FF66"
        self._testpoint_bot_color = "#66CCFF"
        self._testpoint_top_swatch = None
        self._testpoint_bot_swatch = None
        self._panel_mode = "separated"  # "separated" or "classical"
        self._grp_fold_vars = {}        # grp_name -> BooleanVar (True = expanded)
        self._grp_fold_btns = {}        # grp_name -> Button widget (fold toggle)
        self._grp_internal_frames = {}  # grp_name -> Frame containing internal layers

        self._load_settings()
        self._build_menu()
        self._build_layout()
        self.bind("<Configure>", self._on_window_configure, add="+")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Do not auto-load the previous file on startup. We only remember the
        # path so Open… can start in the same folder with the previous filename.

    # ── Settings persistence ─────────────────────────────────────────────────

    def _current_window_dpi(self):
        try:
            return float(self.winfo_fpixels("1i"))
        except Exception:
            return _BASE_DPI

    def _apply_dpi_scaling(self, force=False):
        """Update Tk point scaling from the monitor DPI hosting this window."""
        dpi = self._current_window_dpi()
        if not force and abs(dpi - self._last_dpi) < 0.5:
            return
        self._last_dpi = dpi
        self._dpi_scale = max(1.0, dpi / _BASE_DPI)

        try:
            self.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            return

        fig = getattr(self, "_fig", None)
        canvas = getattr(self, "_canvas", None)
        if fig is not None and canvas is not None:
            base_fig_dpi = float(matplotlib.rcParams.get("figure.dpi", 100.0))
            target_dpi = base_fig_dpi * self._dpi_scale
            if abs(fig.dpi - target_dpi) > 0.5:
                fig.set_dpi(target_dpi)
                canvas.draw_idle()

        # Matplotlib toolbar widgets can collapse/vanish after Tk scaling changes
        # unless geometry is refreshed explicitly.
        toolbar = getattr(self, "_toolbar", None)
        if toolbar is not None:
            try:
                toolbar.update()
                self.update_idletasks()
            except Exception:
                pass

    def _on_window_configure(self, _event=None):
        # Moving between monitors can change effective DPI; debounce updates.
        if self._dpi_check_job is not None:
            self.after_cancel(self._dpi_check_job)
        self._dpi_check_job = self.after(120, self._deferred_dpi_check)

    def _deferred_dpi_check(self):
        self._dpi_check_job = None
        self._apply_dpi_scaling(force=False)

    def _load_settings(self):
        if not os.path.isfile(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r") as f:
                cfg = json.load(f)
        except Exception:
            return
        if "window_geometry" in cfg:
            self.geometry(cfg["window_geometry"])
        if "bg_color" in cfg:
            self._bg_color = cfg["bg_color"]
        if "drill_colors" in cfg:
            DRILL_COLORS.update(cfg["drill_colors"])
        self._layer_colors_saved = cfg.get("layer_colors", {})
        self._panel_font_size = int(cfg.get("panel_font_size", 8))
        self._popup_font_size = int(cfg.get("popup_font_size", 8))
        self._highlight_color = cfg.get("highlight_color", "#00FFFF")
        self._testpoint_top_color = cfg.get("testpoint_top_color", "#00FF66")
        self._testpoint_bot_color = cfg.get("testpoint_bot_color", "#66CCFF")
        self._panel_mode = cfg.get("panel_mode", "separated")
        self._overview_visible = bool(cfg.get("overview_visible", True))
        self._show_negative_as_positive = bool(cfg.get("show_negative_as_positive", False))

        raw_vis = cfg.get("special_layer_visibility", {})
        self._saved_special_visibility = {}
        if isinstance(raw_vis, dict):
            for k, v in raw_vis.items():
                key = str(k).strip().upper()
                if not key:
                    continue
                if isinstance(v, bool):
                    val = v
                else:
                    sval = str(v).strip().lower()
                    val = sval in ("1", "true", "yes", "y", "on")
                self._saved_special_visibility[key] = val

        # Keep only unique, existing paths and cap at 10 entries.
        recent_raw = cfg.get("recent_files", [])
        recent = []
        seen = set()
        if isinstance(recent_raw, list):
            for p in recent_raw:
                if not isinstance(p, str) or not p.strip():
                    continue
                norm = os.path.normpath(p)
                key = norm.lower()
                if key in seen or not os.path.isfile(norm):
                    continue
                seen.add(key)
                recent.append(norm)
                if len(recent) >= 10:
                    break
        self._recent_files = recent

        last = cfg.get("last_file")
        if last:
            if os.path.isfile(last):
                self._last_file = os.path.normpath(last)
            dir_candidate = os.path.dirname(last)
            if dir_candidate and os.path.isdir(dir_candidate):
                self._last_dir = dir_candidate
        if self._last_file:
            self._remember_recent_file(self._last_file, save=False, update_menu=False)

    def _save_settings(self):
        self._collect_special_layer_visibility()
        layer_colors = {}
        if self._parser:
            for name, ld in self._parser.layers.items():
                layer_colors[name] = ld.color
        cfg = {
            "window_geometry": self.geometry(),
            "bg_color": self._bg_color,
            "layer_colors": layer_colors,
            "drill_colors": dict(DRILL_COLORS),
            "last_file": self._last_file,
            "recent_files": list(self._recent_files),
            "panel_font_size": self._panel_font_size,
            "popup_font_size": self._popup_font_size,
            "highlight_color": self._highlight_color,
            "testpoint_top_color": self._testpoint_top_color,
            "testpoint_bot_color": self._testpoint_bot_color,
            "panel_mode": self._panel_mode,
            "overview_visible": bool(self._overview_visible),
            "show_negative_as_positive": bool(self._show_negative_as_positive),
            "special_layer_visibility": dict(self._saved_special_visibility),
        }
        try:
            with open(CONFIG_PATH, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception:
            pass

    def _visibility_key_for_layer(self, layer_name: str, ld: LayerData):
        func = str(getattr(ld, "layer_function", "") or "").upper()
        if func in ("BOARD_OUTLINE", "PROFILE", "DATUM"):
            return func
        lname = str(layer_name or "").strip().upper()
        if lname in ("OUTLINE", "PROFILE", "DATUM"):
            return lname
        return None

    def _initial_layer_visibility(self, layer_name: str, ld: LayerData, default_visible: bool):
        key = self._visibility_key_for_layer(layer_name, ld)
        if key and key in self._saved_special_visibility:
            return bool(self._saved_special_visibility[key])
        return bool(default_visible)

    def _collect_special_layer_visibility(self):
        if self._parser is None or not self._layer_vars:
            return
        for name, var in self._layer_vars.items():
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            key = self._visibility_key_for_layer(name, ld)
            if key:
                self._saved_special_visibility[key] = bool(var.get())

    def _on_close(self):
        self._save_settings()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            plt.close("all")
            self.destroy()

    # ── Menu ─────────────────────────────────────────────────────────────────

    def _build_menu(self):
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Open…  Ctrl+O", command=self._open_file)
        self._recent_menu = tk.Menu(file_menu, tearoff=0)
        file_menu.add_cascade(label="Recent Files", menu=self._recent_menu)
        self._rebuild_recent_menu()
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Fit to Board",    command=self._fit_view)
        view_menu.add_command(label="Fit to Drawing",  command=self._fit_drawing)
        view_menu.add_command(label="Show All Layers", command=lambda: self._set_all_layers(True))
        view_menu.add_command(label="Hide All Layers", command=lambda: self._set_all_layers(False))
        view_menu.add_separator()
        view_menu.add_command(label="Find Component…  Ctrl+F", command=self._show_component_list)
        view_menu.add_command(label="Find Net…  Ctrl+N", command=self._show_net_list)
        view_menu.add_separator()
        view_menu.add_command(label="Board Info…", command=self._show_board_info)
        view_menu.add_separator()
        self._show_negative_as_positive_var = tk.BooleanVar(value=self._show_negative_as_positive)
        view_menu.add_checkbutton(
            label="Show Negative Layers as Positive",
            variable=self._show_negative_as_positive_var,
            command=self._toggle_show_negative_as_positive,
        )
        view_menu.add_command(label="Background Color…", command=self._pick_bg_color)
        view_menu.add_command(label="Font Sizes…", command=self._show_font_size_dialog)
        view_menu.add_separator()
        view_menu.add_command(label="Reset Colors to Default", command=self._reset_colors)
        menubar.add_cascade(label="View", menu=view_menu)

        about_menu = tk.Menu(menubar, tearoff=0)
        about_menu.add_command(label="About See2581", command=self._show_about_dialog)
        menubar.add_cascade(label="About", menu=about_menu)

        self.config(menu=menubar)
        self.bind("<Control-o>", lambda e: self._open_file())
        self.bind("<Control-f>", lambda e: self._show_component_list())
        self.bind("<Control-n>", lambda e: self._show_net_list())

    def _show_about_dialog(self):
        try:
            with open(LICENSE_PATH, "r", encoding="utf-8") as fh:
                license_text = fh.read().strip()
        except OSError:
            license_text = (
                'See "License.md" for the full See2581 license terms.\n\n'
                'This software is licensed under the Apache License, Version 2.0.\n\n'
                'Software: See2581\n'
                                'License:  Apache License, Version 2.0\n'
                'Licensor: Copyright (c) 2026 Cisco Systems, Inc.\n'
                'Author:   Terry Hoffman at Cisco Systems'
            )

        info = (
            "See2581 - IPC-2581 Viewer\n\n"
            f"Version: {__version__}\n"
            f"Build: {__build__}\n"
            f"Release: {__release__}\n"
            f"Author: {__author__}\n\n"
            + license_text
        )
        dlg = tk.Toplevel(self)
        dlg.title("About See2581")
        dlg.configure(bg="#2B2B2B")
        dlg.resizable(True, True)
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(
            dlg,
            text="About See2581",
            fg="#FFFFFF",
            bg="#2B2B2B",
            font=("Arial", 16, "bold"),
        ).pack(anchor="w", padx=12, pady=(12, 6))

        body = tk.Frame(dlg, bg="#2B2B2B")
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

        vbar = ttk.Scrollbar(body, orient="vertical")
        vbar.pack(side=tk.RIGHT, fill=tk.Y)

        text = tk.Text(
            body,
            wrap="word",
            font=("Consolas", 12),
            fg="#DDDDDD",
            bg="#1F1F1F",
            insertbackground="#DDDDDD",
            relief=tk.FLAT,
            yscrollcommand=vbar.set,
            padx=10,
            pady=10,
        )
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vbar.config(command=text.yview)

        text.insert("1.0", info)
        text.configure(state="disabled")

        btn_row = tk.Frame(dlg, bg="#2B2B2B")
        btn_row.pack(fill=tk.X, padx=12, pady=(0, 12))
        tk.Button(
            btn_row,
            text="Close",
            command=dlg.destroy,
            bg="#444466",
            fg="#FFFFFF",
            relief=tk.FLAT,
            font=("Arial", 10, "bold"),
            activebackground="#6666AA",
            padx=14,
            pady=4,
        ).pack(side=tk.RIGHT)

        dlg.geometry("860x620")
        dlg.update_idletasks()
        dw = dlg.winfo_width()
        dh = dlg.winfo_height()
        px = self.winfo_rootx() + (self.winfo_width() - dw) // 2
        py = self.winfo_rooty() + (self.winfo_height() - dh) // 2
        dlg.geometry(f"{dw}x{dh}+{px}+{py}")
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

    def _rebuild_recent_menu(self):
        if self._recent_menu is None:
            return
        self._recent_menu.delete(0, tk.END)
        if not self._recent_files:
            self._recent_menu.add_command(label="(No recent files)", state=tk.DISABLED)
            return
        for idx, path in enumerate(self._recent_files, 1):
            label = f"{idx}. {os.path.basename(path)}"
            folder = os.path.dirname(path)
            if folder:
                label += f"    ({folder})"
            self._recent_menu.add_command(
                label=label,
                command=lambda p=path: self._open_recent_file(p),
            )
        self._recent_menu.add_separator()
        self._recent_menu.add_command(label="Clear Recent Files", command=self._clear_recent_files)

    def _remember_recent_file(self, path, save=True, update_menu=True):
        if not path:
            return
        norm = os.path.normpath(path)
        if not os.path.isfile(norm):
            return
        self._recent_files = [p for p in self._recent_files if p.lower() != norm.lower()]
        self._recent_files.insert(0, norm)
        self._recent_files = self._recent_files[:10]
        self._last_file = norm
        dir_candidate = os.path.dirname(norm)
        if dir_candidate and os.path.isdir(dir_candidate):
            self._last_dir = dir_candidate
        if update_menu:
            self._rebuild_recent_menu()
        if save:
            self._save_settings()

    def _clear_recent_files(self):
        self._recent_files = []
        self._rebuild_recent_menu()
        self._save_settings()

    def _open_recent_file(self, path):
        norm = os.path.normpath(path)
        if not os.path.isfile(norm):
            self._recent_files = [p for p in self._recent_files if p.lower() != norm.lower()]
            self._rebuild_recent_menu()
            self._save_settings()
            messagebox.showwarning("File Missing", f"Recent file not found:\n{norm}")
            return
        if self._parser is not None:
            answer = _ask_merge_or_replace(
                self,
                os.path.basename(self._parser.filepath),
                os.path.basename(norm),
            )
            if answer == "merge":
                self._load_file_merge(norm)
                return
            if answer == "cancel":
                return
        self._load_file(norm)

    # ── Layout ───────────────────────────────────────────────────────────────

    def _build_layout(self):
        # Main horizontal paned window
        pane = tk.PanedWindow(self, orient=tk.HORIZONTAL, bg="#2B2B2B",
                              sashwidth=5, sashrelief=tk.FLAT)
        pane.pack(fill=tk.BOTH, expand=True)

        # ── Left panel (layer controls) ──────────────────────────────────────
        self._ctrl_frame = tk.Frame(pane, bg="#2B2B2B", width=230)
        pane.add(self._ctrl_frame, minsize=180)

        left_scroll_host = tk.Frame(self._ctrl_frame, bg="#2B2B2B")
        left_scroll_host.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self._ctrl_canvas = tk.Canvas(left_scroll_host, bg="#2B2B2B",
                                     highlightthickness=0)
        scrollbar = ttk.Scrollbar(left_scroll_host, orient="vertical",
                                  command=self._ctrl_canvas.yview)
        self._scroll_inner = tk.Frame(self._ctrl_canvas, bg="#2B2B2B")
        self._scroll_inner.bind("<Configure>",
            lambda e: self._ctrl_canvas.configure(
                scrollregion=self._ctrl_canvas.bbox("all")))
        self._ctrl_canvas.create_window((0, 0), window=self._scroll_inner, anchor="nw")
        self._ctrl_canvas.configure(yscrollcommand=scrollbar.set)
        self._ctrl_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Title
        tk.Label(self._scroll_inner, text="See2581", fg="#FFFFFF", bg="#2B2B2B",
                 font=("Arial", 14, "bold")).pack(pady=(8, 2))
        tk.Label(self._scroll_inner, text="IPC-2581 Viewer", fg="#AAAAAA",
                 bg="#2B2B2B", font=("Arial", 8)).pack(pady=(0, 6))

        pfs = self._panel_font_size
        # Open button
        self._open_btn = tk.Button(
            self._scroll_inner,
            text="📂  Open File",
            command=self._open_file,
            bg="#444466",
            fg="#FFFFFF",
            relief=tk.FLAT,
            font=("Arial", pfs, "bold"),
            activebackground="#6666AA",
        )
        self._open_btn.pack(fill=tk.X, padx=8, pady=4)

        self._find_comp_btn = tk.Button(
            self._scroll_inner,
            text="🔍  Find Component",
            command=self._show_component_list,
            bg="#445544",
            fg="#FFFFFF",
            relief=tk.FLAT,
            font=("Arial", pfs, "bold"),
            activebackground="#66AA66",
        )
        self._find_comp_btn.pack(fill=tk.X, padx=8, pady=(0, 4))

        self._find_net_btn = tk.Button(
            self._scroll_inner,
            text="🧭  Find Net",
            command=self._show_net_list,
            bg="#444466",
            fg="#FFFFFF",
            relief=tk.FLAT,
            font=("Arial", pfs, "bold"),
            activebackground="#6666AA",
        )
        self._find_net_btn.pack(fill=tk.X, padx=8, pady=(0, 4))

        ttk.Separator(self._scroll_inner, orient="horizontal").pack(
            fill=tk.X, padx=4, pady=4)

        # ── Highlight color picker ───────────────────────────────────────────
        hl_row = tk.Frame(self._scroll_inner, bg="#2B2B2B")
        hl_row.pack(fill=tk.X, padx=8, pady=(2, 4))
        self._hl_label = tk.Label(
            hl_row,
            text="Highlight:",
            fg="#CCCCCC",
            bg="#2B2B2B",
            font=("Arial", pfs),
        )
        self._hl_label.pack(side=tk.LEFT)
        self._hl_swatch = tk.Button(
            hl_row, width=3, relief=tk.FLAT,
            bg=self._highlight_color, activebackground=self._highlight_color,
            command=self._pick_highlight_color)
        self._hl_swatch.pack(side=tk.LEFT, padx=(6, 0))

        ttk.Separator(self._scroll_inner, orient="horizontal").pack(
            fill=tk.X, padx=4, pady=4)

        # ── Panel mode toggle button ─────────────────────────────────────────
        self._mode_btn = tk.Button(
            self._scroll_inner,
            text="Classic View" if self._panel_mode == "separated" else "Separated View",
            command=self._toggle_panel_mode,
            bg="#334433", fg="#AADDAA", relief=tk.FLAT,
            font=("Arial", pfs),
            activebackground="#446644", activeforeground="#CCFFCC",
        )
        self._mode_btn.pack(fill=tk.X, padx=8, pady=(0, 4))

        # Layer list (built dynamically after load)
        self._layer_section = tk.Frame(self._scroll_inner, bg="#2B2B2B")
        self._layer_section.pack(fill=tk.X, padx=4)

        # ── Failure heatmap legend (shown when failure data is loaded) ──────
        self._heatmap_var = tk.BooleanVar(value=True)      # legacy (unused by toggle)
        self._heatmap_top_var = tk.BooleanVar(value=True)  # show TOP failures
        self._heatmap_bot_var = tk.BooleanVar(value=True)  # show BOTTOM failures
        self._testpoint_top_var = tk.BooleanVar(value=False)
        self._testpoint_bot_var = tk.BooleanVar(value=False)
        self._heatmap_sep = ttk.Separator(self._scroll_inner, orient="horizontal")
        self._heatmap_panel = tk.Frame(self._scroll_inner, bg="#2B2B2B")
        # Not packed here — revealed by _update_heatmap_panel() after data loads

        # ── Overview panel (left side, below layer menu) ────────────────────
        self._overview_container = tk.Frame(self._ctrl_frame, bg="#2B2B2B")
        self._overview_container.pack(side=tk.BOTTOM, fill=tk.X, padx=4, pady=(0, 4))
        ttk.Separator(self._overview_container, orient="horizontal").pack(fill=tk.X, padx=0, pady=(2, 2))
        ov_wrap = tk.Frame(self._overview_container, bg="#202020")
        ov_wrap.pack(fill=tk.X)
        tk.Label(ov_wrap, text="Overview", fg="#BBBBBB", bg="#202020",
             font=("Arial", max(7, pfs - 1), "bold"), anchor="w").pack(fill=tk.X, padx=6, pady=(4, 2))

        self._overview_fig = plt.Figure(figsize=(2.1, 2.1), facecolor="#202020")
        self._overview_ax = self._overview_fig.add_subplot(111)
        self._overview_canvas = FigureCanvasTkAgg(self._overview_fig, master=ov_wrap)
        self._overview_canvas.get_tk_widget().pack(fill=tk.X, padx=6, pady=(0, 6))

        # ── Right panel (canvas) ─────────────────────────────────────────────
        right_frame = tk.Frame(pane, bg=self._bg_color)
        pane.add(right_frame, minsize=600)

        self._fig, self._ax = plt.subplots(facecolor=self._bg_color)
        self._ax.set_facecolor(self._bg_color)
        self._ax.set_aspect("equal", adjustable="box")
        self._ax.tick_params(colors="#888888")
        for spine in self._ax.spines.values():
            spine.set_edgecolor("#444444")
        self._ax.set_xlabel("X (inches)", color="#888888", fontsize=8)
        self._ax.set_ylabel("Y (inches)", color="#888888", fontsize=8)
        self._fig.tight_layout()

        self._canvas = FigureCanvasTkAgg(self._fig, master=right_frame)

        # Reserve toolbar space at the bottom so it remains visible,
        # even when UI scaling is above 100%.
        toolbar_frame = tk.Frame(right_frame, bg="#2B2B2B")
        toolbar_frame.pack(fill=tk.X, side=tk.BOTTOM)
        self._toolbar_frame = toolbar_frame
        # Explicitly pack the toolbar so visibility does not depend on
        # NavigationToolbar2Tk's version-specific default packing behavior.
        self._toolbar = NavigationToolbar2Tk(self._canvas, toolbar_frame, pack_toolbar=False)
        self._toolbar.config(background="#2B2B2B")
        self._toolbar.update()
        self._toolbar.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._overview_toggle_btn = tk.Button(
            toolbar_frame,
            text="Overview On",
            command=self._toggle_overview_visible,
            bg="#1F6F3A",
            fg="#FFFFFF",
            relief=tk.FLAT,
            font=("Arial", 8, "bold"),
            activebackground="#2A8F4D",
            activeforeground="#FFFFFF",
            padx=10,
            pady=1,
            highlightthickness=1,
            highlightbackground="#111111",
            highlightcolor="#111111",
        )
        self._overview_toggle_btn.pack(side=tk.RIGHT, padx=(0, 6), pady=2)
        self._set_overview_visible(self._overview_visible)

        self._canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, side=tk.TOP)

        # Status bar
        self._status = tk.StringVar(value="No file loaded.  File → Open to begin.")
        status_bar = tk.Label(self, textvariable=self._status,
                              fg="#AAAAAA", bg="#1A1A1A", anchor="w",
                              font=("Consolas", 11))
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        # Scroll-wheel zoom and click picking (cursor x,y is shown by the Matplotlib toolbar)
        self._canvas.mpl_connect("scroll_event", self._on_scroll)
        self._canvas.mpl_connect("button_press_event", self._on_click)
        self._feature_popup = None
        self._highlight_artists: list = []
        self._highlight_color = "#00FFFF"
        self._last_hits: list = []
        self._selected_hits: list = []
        self._active_net_name = ""      # selected net for cross-layer highlight
        self._active_net_visible_only = True

        # Route mouse-wheel events: zoom layout when over the mpl canvas,
        # scroll the left panel otherwise.
        mpl_widget = self._canvas.get_tk_widget()

        def _route_mousewheel(e):
            w = e.widget
            while w is not None:
                if w is mpl_widget:
                    return  # matplotlib scroll_event handles zoom
                # If the event is inside the feature popup, scroll the popup canvas
                if (self._feature_popup is not None
                        and self._feature_popup.winfo_exists()
                        and w is self._feature_popup):
                    cc = getattr(self._feature_popup, "_cc", None)
                    if cc is not None:
                        cc.yview_scroll(int(-1 * (e.delta / 120)), "units")
                    return
                # If the event is inside any other Toplevel (component list, merge
                # result, etc.), let that window's own widget bindings handle it.
                if (isinstance(w, tk.Toplevel) and w is not self):
                    return
                try:
                    w = w.master
                except AttributeError:
                    break
            self._ctrl_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        self.bind_all("<MouseWheel>", _route_mousewheel)

        # Arrow keys pan the right-view by 25% of the current viewport.
        # These bindings are attached to the matplotlib widget and only apply
        # when that widget has focus.
        mpl_widget.configure(takefocus=1)
        mpl_widget.bind("<Enter>", lambda e: mpl_widget.focus_set())
        mpl_widget.bind("<Button-1>", lambda e: mpl_widget.focus_set(), add="+")
        mpl_widget.bind("<Left>",  lambda e: self._on_arrow_pan(e, "left"))
        mpl_widget.bind("<Right>", lambda e: self._on_arrow_pan(e, "right"))
        mpl_widget.bind("<Up>",    lambda e: self._on_arrow_pan(e, "up"))
        mpl_widget.bind("<Down>",  lambda e: self._on_arrow_pan(e, "down"))

        # Right-click on the canvas cancels pan/zoom mode.
        # Binding at the Tkinter <Button-3> level (more specific than matplotlib's
        # generic <ButtonPress> binding) means our handler fires FIRST and returning
        # "break" prevents the event from reaching matplotlib's press_zoom/press_pan
        # entirely — so no rubberband is ever drawn.
        def _tk_right_click(e):
            mode_str = str(self._toolbar.mode).lower()
            if "pan" in mode_str:
                self._toolbar.pan()
            elif "zoom" in mode_str:
                self._toolbar.zoom()
            try:
                self._toolbar.remove_rubberband()
            except Exception:
                pass
            self._canvas.draw_idle()
            return "break"

        def _tk_right_release(e):
            # Cursor reset is deferred to the button-release event so it fires
            # after any matplotlib cursor updates triggered by the press.
            # Using after(0) ensures it runs after all pending Tk events clear.
            if not str(self._toolbar.mode):
                self.after(0, lambda: mpl_widget.config(cursor="arrow"))

        mpl_widget.bind("<Button-3>", _tk_right_click)
        mpl_widget.bind("<ButtonRelease-3>", _tk_right_release)

    def _refresh_left_panel_button_fonts(self):
        """Keep static left-panel action buttons aligned with panel font size."""
        pfs = self._panel_font_size
        for btn_name in ("_open_btn", "_find_comp_btn", "_find_net_btn"):
            btn = getattr(self, btn_name, None)
            if btn is not None:
                btn.config(font=("Arial", pfs, "bold"))
        hl_label = getattr(self, "_hl_label", None)
        if hl_label is not None:
            hl_label.config(font=("Arial", pfs))
        if getattr(self, "_mode_btn", None) is not None:
            self._mode_btn.config(font=("Arial", pfs))

    def _make_panel_checkbox(self, parent, text, variable, command, style_opts):
        """Create a dark-themed scalable checkbox using unicode glyphs (☐/☑)."""
        fg = style_opts.get("fg", "#CCCCCC")
        bg = style_opts.get("bg", "#2B2B2B")
        active_bg = style_opts.get("activebackground", bg)
        font = style_opts.get("font", ("Arial", self._panel_font_size))
        padx = style_opts.get("padx", 1)
        pady = style_opts.get("pady", 0)

        cb = tk.Checkbutton(
            parent,
            variable=variable,
            command=command,
            indicatoron=False,
            relief=tk.FLAT,
            offrelief=tk.FLAT,
            overrelief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            anchor="w",
            fg=fg,
            bg=bg,
            activeforeground=fg,
            activebackground=active_bg,
            selectcolor=bg,
            font=font,
            padx=padx,
            pady=pady,
        )

        def _sync_label(*_args):
            mark = "☑" if variable.get() else "☐"
            cb.config(text=f"{mark} {text}")

        variable.trace_add("write", _sync_label)
        _sync_label()
        return cb

    # ── File open ────────────────────────────────────────────────────────────

    def _open_file(self):
        init_dir = (self._last_dir or
                    (os.path.dirname(self._parser.filepath) if self._parser else "."))
        init_file = ""
        if self._last_file:
            init_file = os.path.basename(self._last_file)
        elif self._parser is not None:
            init_file = os.path.basename(self._parser.filepath)

        title = "Open IPC-2581 XML File"
        if init_file:
            title = f"Open IPC-2581 XML File  (default: {init_file})"

        path = filedialog.askopenfilename(
            title=title,
            filetypes=[("IPC-2581 XML", "*.xml"), ("All files", "*.*")],
            initialdir=init_dir,
            initialfile=init_file,
            parent=self,
        )
        if not path:
            return
        if self._parser is not None:
            answer = _ask_merge_or_replace(self,
                                           os.path.basename(self._parser.filepath),
                                           os.path.basename(path))
            if answer == "merge":
                self._load_file_merge(path)
                return
            elif answer == "cancel":
                return
            # answer == "replace" → fall through to normal load
        self._load_file(path)

    def _load_file(self, path):
        if self._loading:
            return
        self._loading = True
        self._status.set(f"Loading {os.path.basename(path)} …")
        threading.Thread(target=self._do_load, args=(path,), daemon=True).start()

    def _do_load(self, path):
        try:
            parser = IPC2581Parser(path, progress_cb=lambda m: self._status.set(m))
            parser.parse()
            self._parser = parser
            self.after(0, self._on_load_complete)
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Load Error", str(e)))
            self.after(0, lambda: self._status.set(f"Error: {e}"))
        finally:
            self._loading = False

    # ── Merge ────────────────────────────────────────────────────────────────

    def _load_file_merge(self, path):
        if self._loading:
            return
        self._loading = True
        self._status.set(f"Parsing {os.path.basename(path)} for merge …")
        threading.Thread(target=self._do_merge, args=(path,), daemon=True).start()

    def _do_merge(self, path):
        try:
            new_parser = IPC2581Parser(path,
                                       progress_cb=lambda m: self._status.set(m))
            new_parser.parse()
            self.after(0, lambda: self._on_merge_complete(new_parser))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Merge Error", str(e)))
            self.after(0, lambda: self._status.set(f"Error: {e}"))
        finally:
            self._loading = False

    def _on_merge_complete(self, new_parser):
        def _drill_key(dr):
            """Stable merge key for drill de-duplication.

            Uses location, size, and layer span only.
            This applies uniformly to regular drills and backdrills.
            """
            def _q(v):
                return round(_float(v), 6)

            return (
                _q(dr.x),
                _q(dr.y),
                _q(dr.diameter),
                (dr.start_layer or "").upper(),
                (dr.end_layer or "").upper(),
            )

        # Preserve the current visibility state so rebuilding the left panel
        # does not reset already-rendered layer/drill visibility.
        prev_layer_vis = {
            name: var.get()
            for name, var in self._layer_vars.items()
        }
        prev_group_vis = {
            name: var.get()
            for name, var in self._grp_vars.items()
        }
        prev_drill_vis = {
            name: var.get()
            for name, var in self._drill_vars.items()
        }
        prev_backdrill_vis = {
            name: var.get()
            for name, var in self._backdrill_vars.items()
        }

        added   = []   # layer names imported from the new file
        skipped = []   # layer names that already existed (not overwritten)

        for name in new_parser.layer_order:
            if name in self._parser.layers:
                skipped.append(name)
            else:
                self._parser.layers[name] = new_parser.layers[name]
                self._parser.layer_order.append(name)
                added.append(name)

        # Append only drills that are not already present in the current model.
        existing_drill_keys = {_drill_key(dr) for dr in self._parser.drills}
        unique_new_drills = []
        for dr in new_parser.drills:
            k = _drill_key(dr)
            if k in existing_drill_keys:
                continue
            existing_drill_keys.add(k)
            unique_new_drills.append(dr)

        n_drills_added = len(unique_new_drills)
        self._parser.drills.extend(unique_new_drills)

        # Merge board outline
        n_outline_added = len(new_parser.board_outline)
        self._parser.board_outline.extend(new_parser.board_outline)

        self._status.set("Building layer panel …")
        self.update_idletasks()
        self._normalize_layer_colors_for_bg()
        self._build_layer_checkboxes()

        # Restore prior visibility choices for already existing controls.
        for name, state in prev_layer_vis.items():
            if name in self._layer_vars:
                self._layer_vars[name].set(state)
        for name, state in prev_group_vis.items():
            if name in self._grp_vars:
                self._grp_vars[name].set(state)
        for name, state in prev_drill_vis.items():
            if name in self._drill_vars:
                self._drill_vars[name].set(state)
        for name, state in prev_backdrill_vis.items():
            if name in self._backdrill_vars:
                self._backdrill_vars[name].set(state)

        # Render only newly added layers; existing layer artists are reused.
        total_new = len(added)
        for i, name in enumerate(added, 1):
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            vis = self._layer_vars.get(name, tk.BooleanVar(value=True)).get()
            self._status.set(f"Rendering merged layer {i}/{total_new}: {name} …")
            if i == 1 or i % 5 == 0:
                self.update_idletasks()
            if vis:
                self._artists[name] = self._render_layer(ld, visible=True, bg_color=self._bg_color)
                self._rendered_layers.add(name)
            else:
                self._artists[name] = []

        # Drills are always additive on merge; rebuild only the drill artists.
        if self._drill_artists:
            for artists in self._drill_artists.values():
                for art in artists:
                    try:
                        art.remove()
                    except Exception:
                        pass
        self._drill_artists.clear()
        self._status.set("Rendering merged drills …")
        self.update_idletasks()
        self._render_drills()

        # Keep line widths consistent with current zoom after appending new lines.
        self._update_lc_widths()
        self._canvas.draw_idle()

        n_new = len(added)
        n_skip = len(skipped)
        self._status.set(
            f"Merge complete: {n_new} layer(s) added, {n_skip} skipped.")

        # Recompute cached bounding box to include merged data
        self._parser._compute_bbox()

        # Show result popup
        self._show_merge_result(
            os.path.basename(new_parser.filepath), added, skipped,
            n_drills_added, n_outline_added)
        self._remember_recent_file(new_parser.filepath)

    def _show_merge_result(self, filename, added, skipped, n_drills=0, n_outline=0):
        """Show a scrollable summary of the merge operation."""
        popup = tk.Toplevel(self)
        popup.title("Merge Result")
        popup.configure(bg="#1E1E1E")
        popup.resizable(True, True)
        popup.transient(self)

        tk.Label(popup, text=f"Merged: {filename}",
                 fg="#FFFFFF", bg="#1E1E1E",
                 font=("Arial", 10, "bold")).pack(padx=12, pady=(10, 2))

        summary = (f"{len(added)} layer(s) added,  "
                   f"{len(skipped)} layer(s) skipped (already existed).")
        tk.Label(popup, text=summary, fg="#AAAAAA", bg="#1E1E1E",
                 font=("Arial", 8)).pack(padx=12, pady=(0, 2))

        drill_txt = (f"{n_drills} drill hit(s) appended" if n_drills
                     else "No drills in new file")
        outline_txt = (f"{n_outline} board-outline segment(s) appended" if n_outline
                       else "No board outline in new file")
        tk.Label(popup, text=f"{drill_txt}  |  {outline_txt}",
                 fg="#AAAAAA", bg="#1E1E1E",
                 font=("Arial", 8)).pack(padx=12, pady=(0, 8))

        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=8)

        # Scrollable body
        outer = tk.Frame(popup, bg="#1E1E1E")
        outer.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)
        vsb = ttk.Scrollbar(outer, orient="vertical")
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        cc = tk.Canvas(outer, bg="#1E1E1E", highlightthickness=0,
                       yscrollcommand=vsb.set, width=360, height=260)
        cc.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.configure(command=cc.yview)
        inner = tk.Frame(cc, bg="#1E1E1E")
        cc.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cc.configure(scrollregion=cc.bbox("all")))
        cc.bind("<MouseWheel>",
                lambda e: cc.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        if skipped:
            tk.Label(inner, text="Skipped (not overwritten):",
                     fg="#FF8888", bg="#1E1E1E",
                     font=("Arial", 9, "bold")).pack(anchor="w", padx=8, pady=(4, 0))
            for name in skipped:
                tk.Label(inner, text=f"  • {name}",
                         fg="#FF8888", bg="#1E1E1E",
                         font=("Arial", 8)).pack(anchor="w", padx=8)

        if added:
            tk.Label(inner, text="Added:",
                     fg="#88FF88", bg="#1E1E1E",
                     font=("Arial", 9, "bold")).pack(
                anchor="w", padx=8, pady=(8 if skipped else 4, 0))
            for name in added:
                tk.Label(inner, text=f"  • {name}",
                         fg="#88FF88", bg="#1E1E1E",
                         font=("Arial", 8)).pack(anchor="w", padx=8)

        # Always show drill / outline merge info
        tk.Label(inner, text="Appended (always merged):",
                 fg="#FFCC55", bg="#1E1E1E",
                 font=("Arial", 9, "bold")).pack(anchor="w", padx=8, pady=(8, 0))
        tk.Label(inner,
                 text=f"  • Drills: {n_drills} hit(s)",
                 fg="#FFCC55", bg="#1E1E1E",
                 font=("Arial", 8)).pack(anchor="w", padx=8)
        tk.Label(inner,
                 text=f"  • Board outline: {n_outline} segment(s)",
                 fg="#FFCC55", bg="#1E1E1E",
                 font=("Arial", 8)).pack(anchor="w", padx=8)

        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=8)
        tk.Button(popup, text="Close", command=popup.destroy,
                  bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#6666AA").pack(pady=6)

        popup.update_idletasks()
        pw = min(popup.winfo_reqwidth(), 500)
        ph = min(popup.winfo_reqheight(), 420)
        px = self.winfo_rootx() + (self.winfo_width()  - pw) // 2
        py = self.winfo_rooty() + (self.winfo_height() - ph) // 2
        popup.geometry(f"{pw}x{ph}+{px}+{py}")

    def _on_load_complete(self):
        self.title(f"See2581 – {os.path.basename(self._parser.filepath)}")
        self._remember_recent_file(self._parser.filepath)
        # Close the component list window — it will be stale after a new load
        if self._comp_list_popup is not None:
            try:
                if self._comp_list_popup.winfo_exists():
                    self._comp_list_popup.destroy()
            except Exception:
                pass
            self._comp_list_popup = None
        if self._net_list_popup is not None:
            try:
                if self._net_list_popup.winfo_exists():
                    self._net_list_popup.destroy()
            except Exception:
                pass
            self._net_list_popup = None
        # Apply any saved layer colors before building the checkbox panel
        for name, color in self._layer_colors_saved.items():
            if name in self._parser.layers:
                self._parser.layers[name].color = color
        self._normalize_layer_colors_for_bg()
        self._status.set("Building layer panel …")
        self.update_idletasks()
        self._build_layer_checkboxes()
        self._render_all()
        self._status.set(
            f"Loaded {len(self._parser.layer_order)} layers, "
            f"{sum(len(v.polygons)+len(v.lines)+len(v.circles) for v in self._parser.layers.values())} features, "
            f"{len(self._parser.drills)} drill hits  |  Type: {self._parser.data_type}")

    # ── Layer checkboxes ──────────────────────────────────────────────────────

    def _build_layer_checkboxes(self):
        # Clear existing
        for w in self._layer_section.winfo_children():
            w.destroy()
        self._testpoint_top_swatch = None
        self._testpoint_bot_swatch = None
        self._layer_vars.clear()
        self._grp_vars.clear()
        self._layer_color_btns.clear()
        self._drill_vars.clear()
        self._backdrill_vars.clear()
        self._drill_color_btns.clear()
        self._grp_fold_vars.clear()
        self._grp_fold_btns.clear()
        self._grp_internal_frames.clear()

        # Group layers by function, preserving stackup (top-to-bottom) order
        func_to_group = {**LAYER_FUNCTION_HEADERS, **SYNTHETIC_LAYER_FUNCTION_HEADERS}
        extra_groups = []
        for hdr in func_to_group.values():
            if hdr not in PANEL_BASE_GROUPS and hdr != "Other" and hdr not in extra_groups:
                extra_groups.append(hdr)
        group_order = [*PANEL_BASE_GROUPS, *extra_groups, "Other"]
        groups = collections.OrderedDict((g, []) for g in group_order)

        def _layer_group(layer_name: str, ld: LayerData) -> str:
            """Header for a layer: its schema layerFunction, else a name-based Document check."""
            func_u = _layer_func_norm(ld.layer_function)
            grp = func_to_group.get(func_u)
            if grp is not None:
                return grp
            name_u = (layer_name or "").upper()
            if (any(tok in func_u for tok in ("DOCUMENT", "ASSEMBLY", "FAB", "DRAWING"))
                    or name_u.startswith(("ASY", "ASSY", "FAB"))):
                return "Document"
            return "Other"

        # layer_order already reflects top-to-bottom stackup sequence
        for name in self._parser.layer_order:
            groups[_layer_group(name, self._parser.layers[name])].append(name)

        pfs = self._panel_font_size
        cb_padx = max(1, (pfs - 6) // 2)
        cb_pady = max(0, (pfs - 8) // 2)
        style_grp_cb = {"fg": "#FFFF88", "bg": "#2B2B2B",
                        "activebackground": "#2B2B2B",
                        "font": ("Arial", pfs + 1, "bold"),
                        "padx": cb_padx, "pady": cb_pady}
        style_cb = {"fg": "#CCCCCC", "bg": "#2B2B2B",
                    "activebackground": "#2B2B2B",
                    "font": ("Arial", pfs),
                    "padx": cb_padx, "pady": cb_pady}

        def _add_testpoint_controls():
            tp_top_count, tp_bot_count = self._count_testpoints_by_side()
            if not (tp_top_count or tp_bot_count):
                return

            ttk.Separator(self._layer_section, orient="horizontal").pack(
                fill=tk.X, padx=4, pady=(6, 4))
            tp_hdr = tk.Frame(self._layer_section, bg="#2B2B2B")
            tp_hdr.pack(fill=tk.X, pady=(0, 1))
            tk.Label(tp_hdr, text="Test Points", fg="#FFFF88", bg="#2B2B2B",
                     font=("Arial", pfs + 1, "bold")).pack(side=tk.LEFT, padx=2)

            tp_row = tk.Frame(self._layer_section, bg="#2B2B2B")
            tp_row.pack(fill=tk.X, padx=2, pady=(0, 4))
            tk.Label(tp_row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)
            self._testpoint_top_swatch = tk.Label(
                tp_row,
                bg=self._testpoint_top_color,
                width=2,
                relief=tk.FLAT,
                cursor="hand2",
            )
            self._testpoint_top_swatch.pack(side=tk.LEFT, padx=(0, 2))
            self._testpoint_top_swatch.bind(
                "<Button-1>",
                lambda e: self._pick_testpoint_color("TOP"),
            )
            self._make_panel_checkbox(
                tp_row,
                f"Top ({tp_top_count})",
                self._testpoint_top_var,
                self._toggle_testpoint_overlay,
                style_cb,
            ).pack(side=tk.LEFT, padx=(0, 6))
            self._testpoint_bot_swatch = tk.Label(
                tp_row,
                bg=self._testpoint_bot_color,
                width=2,
                relief=tk.FLAT,
                cursor="hand2",
            )
            self._testpoint_bot_swatch.pack(side=tk.LEFT, padx=(0, 2))
            self._testpoint_bot_swatch.bind(
                "<Button-1>",
                lambda e: self._pick_testpoint_color("BOTTOM"),
            )
            self._make_panel_checkbox(
                tp_row,
                f"Bottom ({tp_bot_count})",
                self._testpoint_bot_var,
                self._toggle_testpoint_overlay,
                style_cb,
            ).pack(side=tk.LEFT)

        if self._panel_mode == "classical":
            self._build_classical_stackup(groups, pfs, style_cb, style_grp_cb)
            _add_testpoint_controls()
            return

        for grp_name, names in groups.items():
            is_drill_grp = (grp_name == "Drill")
            is_bd_grp    = (grp_name == "Backdrill")
            has_drill_entries = is_drill_grp and bool(self._parser.drills)
            # Backdrill group: only show if there are any backdrill drills
            has_bd_entries = is_bd_grp and any(
                d.drill_type == "BACKDRILL" for d in self._parser.drills)
            if not names and not has_drill_entries and not has_bd_entries:
                continue

            # List TOP layers before BOTTOM in every function group except those with their own ordering.
            if grp_name not in ("Conductors", "Planes", "Board Outline", "Components",
                                "Drill", "Backdrill", "Document", "Other"):
                side_priority = {"TOP": 0, "INTERNAL": 1, "BOTTOM": 2,
                                 "ALL": 3, "NONE": 4}
                names = sorted(names, key=lambda n: side_priority.get(
                    self._parser.layers[n].side, 3))

            # Sort Document and Other layers alphabetically (fab01 before fab02, etc.)
            if grp_name in ("Document", "Other"):
                names = sorted(names)

            # Keep outline first, then profile directly below it.
            if grp_name == "Board Outline":
                names = self._sort_board_outline_names(names)

            # ── Group header: single checkbox that controls all sublayers ──
            grp_var = tk.BooleanVar(value=(grp_name == "Board Outline"))
            self._grp_vars[grp_name] = grp_var

            hdr = tk.Frame(self._layer_section, bg="#2B2B2B")
            hdr.pack(fill=tk.X, pady=(6, 1))
            grp_cb = self._make_panel_checkbox(
                hdr,
                grp_name,
                grp_var,
                lambda g=grp_name: self._toggle_group(g),
                style_grp_cb,
            )
            grp_cb.pack(side=tk.LEFT, padx=2)

            # ── Helper: build one layer row in the given parent frame ──────
            def _add_layer_row(name, parent=None):
                if parent is None:
                    parent = self._layer_section
                ld = self._parser.layers[name]
                default_vis = (grp_name == "Board Outline")
                var = tk.BooleanVar(value=self._initial_layer_visibility(name, ld, default_vis))
                self._layer_vars[name] = var

                row = tk.Frame(parent, bg="#2B2B2B")
                row.pack(fill=tk.X, pady=1)

                # Indent to show hierarchy
                tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)

                # Color swatch (clickable to change color)
                color_btn = tk.Label(row, bg=ld.color, width=2, relief=tk.FLAT,
                                     cursor="hand2")
                color_btn.pack(side=tk.LEFT, padx=(0, 2))
                color_btn.bind("<Button-1>",
                               lambda e, n=name: self._pick_color(n))
                self._layer_color_btns[name] = color_btn

                # Side indicator
                side_text = {"TOP": "▲", "BOTTOM": "▼",
                             "INTERNAL": "●", "ALL": "◆",
                             "NONE": "○"}.get(ld.side, " ")
                tk.Label(row, text=side_text, fg=ld.color, bg="#2B2B2B",
                         font=("Arial", pfs), width=2).pack(side=tk.LEFT)

                # Use a friendlier display name for internal component layers
                disp_name = {"__COMP_TOP__": "Comp TOP", "__COMP_BOT__": "Comp BOT"}.get(name, name)
                if ld.polarity == "NEGATIVE":
                    disp_name += " *"
                cb = self._make_panel_checkbox(
                    row,
                    disp_name,
                    var,
                    lambda n=name, g=grp_name: self._toggle_layer(n, g),
                    style_cb,
                )
                cb.pack(side=tk.LEFT)

            # ── Sublayers in top-to-bottom stackup order ──────────────────
            if grp_name in ("Conductors", "Planes"):
                # Top and bottom layers always visible; internal layers collapsible
                top_names      = [n for n in names if self._parser.layers[n].side == "TOP"]
                internal_names = [n for n in names if self._parser.layers[n].side not in ("TOP", "BOTTOM")]
                bot_names      = [n for n in names if self._parser.layers[n].side == "BOTTOM"]
                for n in top_names:
                    _add_layer_row(n)
                if internal_names:
                    n_int = len(internal_names)
                    fold_var = tk.BooleanVar(value=False)
                    self._grp_fold_vars[grp_name] = fold_var
                    fold_btn = tk.Button(
                        self._layer_section,
                        text=f"  ▶ Internal ({n_int})",
                        fg="#888888", bg="#2B2B2B",
                        relief=tk.FLAT, anchor="w",
                        font=("Arial", pfs),
                        activebackground="#333333",
                        bd=0,
                        command=lambda g=grp_name, ni=n_int: self._toggle_internal(g, ni))
                    fold_btn.pack(fill=tk.X, padx=(12, 2), pady=1)
                    self._grp_fold_btns[grp_name] = fold_btn
                    int_frame = tk.Frame(self._layer_section, bg="#2B2B2B")
                    self._grp_internal_frames[grp_name] = int_frame
                    for n in internal_names:
                        _add_layer_row(n, parent=int_frame)
                    # int_frame NOT packed yet — starts collapsed
                for n in bot_names:
                    _add_layer_row(n)
            else:
                for name in names:
                    _add_layer_row(name)

            if grp_name == "Board Outline" and names:
                grp_var.set(any(self._layer_vars[n].get()
                                for n in names if n in self._layer_vars))

            # ── Drill group: non-backdrill drill types ────────────────────────
            if has_drill_entries:
                present_types = {d.drill_type for d in self._parser.drills}
                plated_present = any(
                    d.plating == "PLATED" and d.drill_type not in
                    ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")
                    for d in self._parser.drills)
                non_plated_present = any(
                    d.plating == "NON_PLATED" and d.drill_type not in
                    ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")
                    for d in self._parser.drills)
                plated_slot_present     = "PLATED_SLOT"     in present_types
                non_plated_slot_present = "NON_PLATED_SLOT" in present_types
                blind_present = "BLIND" in present_types or "BURIED" in present_types

                drill_type_defs = [
                    ("PLATED",          "Plated Through",  DRILL_COLORS["PLATED"],
                     plated_present),
                    ("NON_PLATED",      "Non-Plated",      DRILL_COLORS["NON_PLATED"],
                     non_plated_present),
                    ("PLATED_SLOT",     "Plated Slot",     DRILL_COLORS["PLATED_SLOT"],
                     plated_slot_present),
                    ("NON_PLATED_SLOT", "Non-Plated Slot", DRILL_COLORS["NON_PLATED_SLOT"],
                     non_plated_slot_present),
                    ("BLIND",           "Blind/Buried",    DRILL_COLORS["BLIND"],
                     blind_present),
                ]
                for key, label, color, present in drill_type_defs:
                    if not present:
                        continue
                    var = tk.BooleanVar(value=False)
                    self._drill_vars[key] = var
                    row = tk.Frame(self._layer_section, bg="#2B2B2B")
                    row.pack(fill=tk.X, pady=1)
                    tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)
                    swatch = tk.Label(row, bg=color, width=2, relief=tk.FLAT,
                                      cursor="hand2")
                    swatch.pack(side=tk.LEFT, padx=(0, 2))
                    swatch.bind("<Button-1>",
                                lambda e, k=key: self._pick_drill_color(k))
                    self._drill_color_btns[key] = swatch
                    tk.Label(row, text=" ", bg="#2B2B2B",
                             font=("Arial", pfs), width=2).pack(side=tk.LEFT)
                    cb = self._make_panel_checkbox(
                        row,
                        label,
                        var,
                        self._update_drill_visibility,
                        style_cb,
                    )
                    cb.pack(side=tk.LEFT)

            # ── Backdrill group: one sublayer per start→end span ─────────────
            if has_bd_entries:
                backdrill_spans = {}
                for dr in self._parser.drills:
                    if dr.drill_type == "BACKDRILL":
                        start = dr.start_layer or "?"
                        end   = dr.end_layer   or "?"
                        span_key = f"BACKDRILL:{start}\u2192{end}"
                        backdrill_spans[span_key] = backdrill_spans.get(span_key, 0) + 1
                n_spans = len(backdrill_spans)
                fold_var = tk.BooleanVar(value=False)
                self._grp_fold_vars["__BACKDRILL__"] = fold_var
                fold_btn = tk.Button(
                    self._layer_section,
                    text=f"  \u25b6 Spans ({n_spans})",
                    fg="#888888", bg="#2B2B2B",
                    relief=tk.FLAT, anchor="w",
                    font=("Arial", pfs),
                    activebackground="#333333",
                    bd=0,
                    command=lambda ns=n_spans: self._toggle_internal(
                        "__BACKDRILL__", ns, "Spans"))
                fold_btn.pack(fill=tk.X, padx=(12, 2), pady=1)
                self._grp_fold_btns["__BACKDRILL__"] = fold_btn
                bd_frame = tk.Frame(self._layer_section, bg="#2B2B2B")
                self._grp_internal_frames["__BACKDRILL__"] = bd_frame
                for span_key in sorted(backdrill_spans, key=_span_sort_key):
                    lbl = span_key.replace("BACKDRILL:", "")
                    var = tk.BooleanVar(value=True)
                    self._backdrill_vars[span_key] = var
                    row = tk.Frame(bd_frame, bg="#2B2B2B")
                    row.pack(fill=tk.X, pady=1)
                    tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)
                    swatch = tk.Label(row, bg=DRILL_COLORS["BACKDRILL"], width=2,
                                      relief=tk.FLAT, cursor="hand2")
                    swatch.pack(side=tk.LEFT, padx=(0, 2))
                    swatch.bind("<Button-1>",
                                lambda e, k=span_key: self._pick_drill_color(k))
                    self._drill_color_btns[span_key] = swatch
                    tk.Label(row, text=" ", bg="#2B2B2B",
                             font=("Arial", pfs), width=2).pack(side=tk.LEFT)
                    cb = self._make_panel_checkbox(
                        row,
                        lbl,
                        var,
                        self._update_drill_visibility,
                        style_cb,
                    )
                    cb.pack(side=tk.LEFT)
                # bd_frame NOT packed yet — starts collapsed

        # Store group membership for group toggle
        self._grp_layers = groups
        _add_testpoint_controls()

    # ── Panel mode toggle ──────────────────────────────────────────────────────

    def _toggle_panel_mode(self):
        """Switch between 'separated' and 'classical' stackup views."""
        if self._panel_mode == "separated":
            self._panel_mode = "classical"
            self._mode_btn.config(text="Separated View")
        else:
            self._panel_mode = "separated"
            self._mode_btn.config(text="Classic View")
        self._save_settings()
        self._build_layer_checkboxes()

    # ── Classical stackup view ─────────────────────────────────────────────────

    def _build_classical_stackup(self, groups: dict, pfs: int,
                                  style_cb: dict, style_grp_cb: dict):
        """Build left-panel layer list in traditional physical top-to-bottom order."""

        # Populate _grp_vars and _grp_layers so toggle helpers still work
        for grp_name in groups:
            self._grp_vars[grp_name] = tk.BooleanVar(
                value=(grp_name == "Board Outline"))
        self._grp_layers = groups

        # ── Organise layers by group/side ─────────────────────────────────────
        conductors  = groups.get("Conductors",    [])
        planes      = groups.get("Planes",        [])
        solderpaste = groups.get("Solder Paste", [])
        pastemask   = groups.get("Pastemask",     []) + solderpaste
        silkscreen  = groups.get("Silkscreen",    [])
        soldermask  = groups.get("Soldermask",    [])
        components  = groups.get("Components",    [])
        board_outline = self._sort_board_outline_names(groups.get("Board Outline", []))
        document    = sorted(groups.get("Document", []))
        other       = sorted(groups.get("Other",   []))

        # All copper in parser stackup order (already top→bottom)
        all_copper = [n for n in self._parser.layer_order
                      if n in conductors or n in planes]
        top_copper = [n for n in all_copper
                      if self._parser.layers[n].side == "TOP"]
        int_copper = [n for n in all_copper
                      if self._parser.layers[n].side not in ("TOP", "BOTTOM")]
        bot_copper = [n for n in all_copper
                      if self._parser.layers[n].side == "BOTTOM"]

        def _by_side(lst, side):
            return [n for n in lst if self._parser.layers[n].side == side]

        pastemask_top  = _by_side(pastemask,  "TOP")
        pastemask_bot  = _by_side(pastemask,  "BOTTOM")
        silkscreen_top = _by_side(silkscreen, "TOP")
        silkscreen_bot = _by_side(silkscreen, "BOTTOM")
        soldermask_top = _by_side(soldermask, "TOP")
        soldermask_bot = _by_side(soldermask, "BOTTOM")
        glue = groups.get("Glue", [])
        glue_top = _by_side(glue, "TOP")
        glue_bot = _by_side(glue, "BOTTOM")
        courtyard = groups.get("Courtyard", [])
        courtyard_top = _by_side(courtyard, "TOP")
        courtyard_bot = _by_side(courtyard, "BOTTOM")
        rout = groups.get("Rout", [])
        comp_top = [n for n in components
                    if self._parser.layers[n].side in ("TOP", "ALL")
                    or n == "__COMP_TOP__"]
        comp_bot = [n for n in components
                    if self._parser.layers[n].side == "BOTTOM"
                    or n == "__COMP_BOT__"]

        # ── Section header helper ──────────────────────────────────────────────
        def _section_hdr(text):
            tk.Label(self._layer_section, text=f"── {text} ──",
                     fg="#667788", bg="#2B2B2B",
                     font=("Arial", pfs - 1)).pack(fill=tk.X, padx=4, pady=(6, 0))

        # ── Individual layer row helper ────────────────────────────────────────
        def _add_row(name, grp_name, parent=None):
            if parent is None:
                parent = self._layer_section
            ld  = self._parser.layers[name]
            default_vis = (grp_name == "Board Outline")
            var = tk.BooleanVar(value=self._initial_layer_visibility(name, ld, default_vis))
            self._layer_vars[name] = var

            row = tk.Frame(parent, bg="#2B2B2B")
            row.pack(fill=tk.X, pady=1)
            tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)

            color_btn = tk.Label(row, bg=ld.color, width=2,
                                 relief=tk.FLAT, cursor="hand2")
            color_btn.pack(side=tk.LEFT, padx=(0, 2))
            color_btn.bind("<Button-1>", lambda e, n=name: self._pick_color(n))
            self._layer_color_btns[name] = color_btn

            side_text = {"TOP": "▲", "BOTTOM": "▼", "INTERNAL": "●",
                         "ALL": "◆", "NONE": "○"}.get(ld.side, " ")
            tk.Label(row, text=side_text, fg=ld.color, bg="#2B2B2B",
                     font=("Arial", pfs), width=2).pack(side=tk.LEFT)

            disp = {"__COMP_TOP__": "Comp TOP",
                    "__COMP_BOT__": "Comp BOT"}.get(name, name)
            if ld.polarity == "NEGATIVE":
                disp += " *"
            self._make_panel_checkbox(
                row,
                disp,
                var,
                lambda n=name, g=grp_name: self._toggle_layer(n, g),
                style_cb,
            ).pack(side=tk.LEFT)

        # ── Classical top-to-bottom section order ──────────────────────────────

        ttk.Separator(self._layer_section, orient="horizontal").pack(
            fill=tk.X, padx=4, pady=4)

        for n in comp_top:
            _add_row(n, "Components")

        for n in courtyard_top:
            _add_row(n, "Courtyard")

        for n in pastemask_top:
            _add_row(n, "Solder Paste" if n in solderpaste else "Pastemask")

        for n in glue_top:
            _add_row(n, "Glue")

        for n in silkscreen_top:
            _add_row(n, "Silkscreen")

        for n in soldermask_top:
            _add_row(n, "Soldermask")

        for n in top_copper:
            _add_row(n, "Conductors")

        if int_copper:
            n_int = len(int_copper)
            fold_var = tk.BooleanVar(value=False)
            self._grp_fold_vars["__CLASSICAL_INTERNAL__"] = fold_var
            fold_btn = tk.Button(
                self._layer_section,
                text=f"  ▶ Internal ({n_int})",
                fg="#888888", bg="#2B2B2B",
                relief=tk.FLAT, anchor="w",
                font=("Arial", pfs),
                activebackground="#333333",
                bd=0,
                command=lambda ni=n_int: self._toggle_internal(
                    "__CLASSICAL_INTERNAL__", ni))
            fold_btn.pack(fill=tk.X, padx=(12, 2), pady=1)
            self._grp_fold_btns["__CLASSICAL_INTERNAL__"] = fold_btn
            int_frame = tk.Frame(self._layer_section, bg="#2B2B2B")
            self._grp_internal_frames["__CLASSICAL_INTERNAL__"] = int_frame
            for n in int_copper:
                _add_row(n, "Conductors", parent=int_frame)
            # int_frame NOT packed yet — starts collapsed

        for n in bot_copper:
            _add_row(n, "Conductors")

        for n in soldermask_bot:
            _add_row(n, "Soldermask")

        for n in silkscreen_bot:
            _add_row(n, "Silkscreen")

        for n in glue_bot:
            _add_row(n, "Glue")

        for n in pastemask_bot:
            _add_row(n, "Solder Paste" if n in solderpaste else "Pastemask")

        for n in courtyard_bot:
            _add_row(n, "Courtyard")

        for n in comp_bot:
            _add_row(n, "Components")

        if board_outline:
            ttk.Separator(self._layer_section, orient="horizontal").pack(
                fill=tk.X, padx=4, pady=4)

        for n in board_outline:
            _add_row(n, "Board Outline")
        if board_outline and "Board Outline" in self._grp_vars:
            self._grp_vars["Board Outline"].set(
                any(self._layer_vars[n].get()
                    for n in board_outline if n in self._layer_vars)
            )

        for n in rout:
            _add_row(n, "Rout")

        # ── Drill section (identical structure to separated mode) ──────────────
        has_drill_entries = bool(self._parser.drills)
        has_bd_entries    = any(d.drill_type == "BACKDRILL"
                                for d in self._parser.drills)

        if has_drill_entries:
            grp_var = self._grp_vars["Drill"]
            hdr = tk.Frame(self._layer_section, bg="#2B2B2B")
            hdr.pack(fill=tk.X, pady=(6, 1))
            self._make_panel_checkbox(
                hdr,
                "Drill",
                grp_var,
                lambda: self._toggle_group("Drill"),
                style_grp_cb,
            ).pack(side=tk.LEFT, padx=2)

            present_types = {d.drill_type for d in self._parser.drills}
            plated_present = any(
                d.plating == "PLATED" and d.drill_type not in
                ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")
                for d in self._parser.drills)
            non_plated_present = any(
                d.plating == "NON_PLATED" and d.drill_type not in
                ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")
                for d in self._parser.drills)
            plated_slot_present     = "PLATED_SLOT"     in present_types
            non_plated_slot_present = "NON_PLATED_SLOT" in present_types
            blind_present = "BLIND" in present_types or "BURIED" in present_types

            drill_type_defs = [
                ("PLATED",          "Plated Through",  DRILL_COLORS["PLATED"],
                 plated_present),
                ("NON_PLATED",      "Non-Plated",      DRILL_COLORS["NON_PLATED"],
                 non_plated_present),
                ("PLATED_SLOT",     "Plated Slot",     DRILL_COLORS["PLATED_SLOT"],
                 plated_slot_present),
                ("NON_PLATED_SLOT", "Non-Plated Slot", DRILL_COLORS["NON_PLATED_SLOT"],
                 non_plated_slot_present),
                ("BLIND",           "Blind/Buried",    DRILL_COLORS["BLIND"],
                 blind_present),
            ]
            for key, label, color, present in drill_type_defs:
                if not present:
                    continue
                var = tk.BooleanVar(value=False)
                self._drill_vars[key] = var
                row = tk.Frame(self._layer_section, bg="#2B2B2B")
                row.pack(fill=tk.X, pady=1)
                tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)
                swatch = tk.Label(row, bg=color, width=2, relief=tk.FLAT,
                                  cursor="hand2")
                swatch.pack(side=tk.LEFT, padx=(0, 2))
                swatch.bind("<Button-1>",
                            lambda e, k=key: self._pick_drill_color(k))
                self._drill_color_btns[key] = swatch
                tk.Label(row, text=" ", bg="#2B2B2B",
                         font=("Arial", pfs), width=2).pack(side=tk.LEFT)
                self._make_panel_checkbox(
                    row,
                    label,
                    var,
                    self._update_drill_visibility,
                    style_cb,
                ).pack(side=tk.LEFT)

        if has_bd_entries:
            grp_var = self._grp_vars["Backdrill"]
            hdr = tk.Frame(self._layer_section, bg="#2B2B2B")
            hdr.pack(fill=tk.X, pady=(6, 1))
            self._make_panel_checkbox(
                hdr,
                "Backdrill",
                grp_var,
                lambda: self._toggle_group("Backdrill"),
                style_grp_cb,
            ).pack(side=tk.LEFT, padx=2)

            backdrill_spans: dict = {}
            for dr in self._parser.drills:
                if dr.drill_type == "BACKDRILL":
                    start = dr.start_layer or "?"
                    end   = dr.end_layer   or "?"
                    span_key = f"BACKDRILL:{start}\u2192{end}"
                    backdrill_spans[span_key] = backdrill_spans.get(span_key, 0) + 1
            n_spans = len(backdrill_spans)
            fold_var = tk.BooleanVar(value=False)
            self._grp_fold_vars["__CLASSICAL_BACKDRILL__"] = fold_var
            fold_btn = tk.Button(
                self._layer_section,
                text=f"  \u25b6 Spans ({n_spans})",
                fg="#888888", bg="#2B2B2B",
                relief=tk.FLAT, anchor="w",
                font=("Arial", pfs),
                activebackground="#333333",
                bd=0,
                command=lambda ns=n_spans: self._toggle_internal(
                    "__CLASSICAL_BACKDRILL__", ns, "Spans"))
            fold_btn.pack(fill=tk.X, padx=(12, 2), pady=1)
            self._grp_fold_btns["__CLASSICAL_BACKDRILL__"] = fold_btn
            bd_frame = tk.Frame(self._layer_section, bg="#2B2B2B")
            self._grp_internal_frames["__CLASSICAL_BACKDRILL__"] = bd_frame
            for span_key in sorted(backdrill_spans, key=_span_sort_key):
                lbl = span_key.replace("BACKDRILL:", "")
                var = tk.BooleanVar(value=True)
                self._backdrill_vars[span_key] = var
                row = tk.Frame(bd_frame, bg="#2B2B2B")
                row.pack(fill=tk.X, pady=1)
                tk.Label(row, text="", bg="#2B2B2B", width=2).pack(side=tk.LEFT)
                swatch = tk.Label(row, bg=DRILL_COLORS["BACKDRILL"], width=2,
                                  relief=tk.FLAT, cursor="hand2")
                swatch.pack(side=tk.LEFT, padx=(0, 2))
                swatch.bind("<Button-1>",
                            lambda e, k=span_key: self._pick_drill_color(k))
                self._drill_color_btns[span_key] = swatch
                tk.Label(row, text=" ", bg="#2B2B2B",
                         font=("Arial", pfs), width=2).pack(side=tk.LEFT)
                self._make_panel_checkbox(
                    row,
                    lbl,
                    var,
                    self._update_drill_visibility,
                    style_cb,
                ).pack(side=tk.LEFT)
            # bd_frame NOT packed yet — starts collapsed

        if document:
            _section_hdr("Document")
            for n in document:
                _add_row(n, "Document")

        side_rank = {"TOP": 0, "INTERNAL": 1, "BOTTOM": 2, "ALL": 3, "NONE": 4}
        placed = set(courtyard_top + courtyard_bot + glue_top + glue_bot + rout)
        for grp, grp_names in groups.items():
            grp_names = [n for n in grp_names if n not in placed]
            if grp in PANEL_BASE_GROUPS or grp == "Other" or not grp_names:
                continue
            _section_hdr(grp)
            for n in sorted(grp_names, key=lambda x: side_rank.get(self._parser.layers[x].side, 3)):
                _add_row(n, grp)

        if other:
            _section_hdr("Other")
            for n in other:
                _add_row(n, "Other")

    def _sort_board_outline_names(self, names):
        ordered = list(names)
        index_map = {n: i for i, n in enumerate(ordered)}

        def _rank(name):
            n = (name or "").strip().lower()
            if n == "outline":
                return 0
            if n == "profile":
                return 1
            if n == "datum":
                return 2
            return 3

        return sorted(ordered, key=lambda n: (_rank(n), index_map.get(n, 0)))

    # ── Rendering ─────────────────────────────────────────────────────────────

    def _render_all(self):
        self._ax.cla()
        self._ax.set_facecolor(self._bg_color)
        self._fig.set_facecolor(self._bg_color)
        self._ax.set_aspect("equal", adjustable="box")
        self._ax.tick_params(colors="#888888")
        for spine in self._ax.spines.values():
            spine.set_edgecolor("#444444")
        self._ax.set_xlabel("X (inches)", color="#888888", fontsize=8)
        self._ax.set_ylabel("Y (inches)", color="#888888", fontsize=8)
        # Disconnect any previous xlim callback to prevent accumulation across loads
        if self._xlim_cid is not None:
            try:
                self._ax.callbacks.disconnect(self._xlim_cid)
            except Exception:
                pass
            self._xlim_cid = None
        if self._ylim_cid is not None:
            try:
                self._ax.callbacks.disconnect(self._ylim_cid)
            except Exception:
                pass
            self._ylim_cid = None
        self._artists.clear()
        self._rendered_layers.clear()
        self._drill_artists.clear()
        self._line_collections.clear()
        self._ellipse_line_collections.clear()
        self._stroke_quad_collections.clear()

        total = len(self._parser.layer_order)
        for i, name in enumerate(self._parser.layer_order, 1):
            ld = self._parser.layers[name]
            vis = self._layer_vars.get(name, tk.BooleanVar(value=True)).get()
            if vis:
                self._status.set(f"Rendering layer {i}/{total}: {name} …")
            else:
                self._status.set(f"Preparing layer {i}/{total}: {name} …")
            # Flush GUI every 5 layers instead of every layer
            if i == 1 or i % 5 == 0:
                self.update_idletasks()
            if vis:
                self._artists[name] = self._render_layer(ld, visible=True, bg_color=self._bg_color)
                self._rendered_layers.add(name)
            else:
                self._artists[name] = []

        self._status.set("Rendering drills …")
        self.update_idletasks()
        self._render_drills()
        self._fig.tight_layout()
        # Connect callback, set view limits, then do ONE synchronous draw
        self._xlim_cid = self._ax.callbacks.connect("xlim_changed", self._update_lc_widths)
        self._ylim_cid = self._ax.callbacks.connect("ylim_changed", self._update_lc_widths)
        self._fit_view()        # sets xlim/ylim; triggers _update_lc_widths via callback
        self._update_lc_widths()  # ensure widths are correct before the draw
        self._rebuild_overview_inset()
        self._render_failure_heatmap()   # overlay failure heatmap (no-op if no data)
        self._render_testpoint_highlights(draw_idle=False)
        self._canvas.draw()     # single synchronous render with correct view bounds
        self._toolbar.update()       # clear navigation stack
        self._toolbar.push_current() # save fit view as the Home entry

    def _pts_per_data_inch(self) -> float:
        """Convert 1 data-space inch to matplotlib display points at current zoom."""
        trans = self._ax.transData
        p0 = trans.transform((0.0, 0.0))
        p1 = trans.transform((1.0, 0.0))
        px_per_inch = abs(p1[0] - p0[0])
        return max(1.0, px_per_inch * 72.0 / self._fig.dpi)

    def _update_stroke_quads(self, scale=None):
        """Recompute filled annotation stroke quads for the current zoom level."""
        if scale is None:
            scale = self._pts_per_data_inch()
        for coll, static_verts, segments in self._stroke_quad_collections:
            quads = _build_stroke_quad_verts(segments, scale)
            coll.set_verts(static_verts + quads if (static_verts or quads) else [])
        return scale

    def _update_lc_widths(self, _event=None):
        """Recompute line/stroke widths to match current axes zoom level."""
        scale = self._update_stroke_quads()
        for lc, raw_widths in self._line_collections:
            lc.set_linewidths([max(0.5, w * scale) for w in raw_widths])
        for ec, raw_widths in self._ellipse_line_collections:
            ec.set_linewidths([max(0.5, w * scale) for w in raw_widths])
        self._update_overview_inset_visibility()
        self._canvas.draw_idle()

    def _get_drawing_home_limits(self):
        """Return drawing-home view limits (xmin, xmax, ymin, ymax), or None."""
        if self._parser is None:
            return None
        bbox = self._parser.bbox
        if bbox is None:
            x_all, y_all = [], []
            for ld in self._parser.layers.values():
                for xs, ys, *_ in ld.polygons:
                    x_all += xs; y_all += ys
                for xs, ys, _cuts, *_ in ld.contours:
                    x_all += xs; y_all += ys
                for xs, ys, _lw, *_ in ld.lines:
                    x_all += xs; y_all += ys
                for cx, cy, r, *_ in ld.circles:
                    x_all += [cx - r, cx + r]
                    y_all += [cy - r, cy + r]
            if not x_all:
                return None
            xmin, xmax = min(x_all), max(x_all)
            ymin, ymax = min(y_all), max(y_all)
        else:
            xmin, xmax, ymin, ymax = bbox
        margin_x = max((xmax - xmin) * 0.02, 0.02)
        margin_y = max((ymax - ymin) * 0.02, 0.02)
        return (xmin - margin_x, xmax + margin_x, ymin - margin_y, ymax + margin_y)

    def _limits_match(self, a, b):
        """Return True when two (xmin, xmax, ymin, ymax) limit tuples are equivalent."""
        if a is None or b is None:
            return False
        ax0, ax1, ay0, ay1 = a
        bx0, bx1, by0, by1 = b
        span_x = max(abs(bx1 - bx0), 1.0)
        span_y = max(abs(by1 - by0), 1.0)
        tol_x = max(1e-6, span_x * 1e-3)
        tol_y = max(1e-6, span_y * 1e-3)
        return (abs(ax0 - bx0) <= tol_x and abs(ax1 - bx1) <= tol_x and
                abs(ay0 - by0) <= tol_y and abs(ay1 - by1) <= tol_y)

    def _destroy_overview_inset(self):
        if self._overview_ax is not None:
            self._overview_ax.cla()
        if self._overview_canvas is not None:
            self._overview_canvas.draw_idle()
        self._overview_view_rect = None

    def _set_overview_visible(self, visible: bool):
        """Show/hide overview section via explicit user toggle."""
        self._overview_visible = bool(visible)
        if self._overview_container is not None:
            if self._overview_visible:
                if not self._overview_container.winfo_manager():
                    self._overview_container.pack(side=tk.BOTTOM, fill=tk.X, padx=4, pady=(0, 4))
            else:
                if self._overview_container.winfo_manager():
                    self._overview_container.pack_forget()
        if self._overview_toggle_btn is not None:
            if self._overview_visible:
                self._overview_toggle_btn.config(
                    text="Overview On",
                    bg="#1F6F3A",
                    fg="#FFFFFF",
                    activebackground="#2A8F4D",
                    activeforeground="#FFFFFF",
                )
            else:
                self._overview_toggle_btn.config(
                    text="Overview Off",
                    bg="#1F3F73",
                    fg="#FFFFFF",
                    activebackground="#2C5799",
                    activeforeground="#FFFFFF",
                )

    def _toggle_overview_visible(self):
        self._set_overview_visible(not self._overview_visible)

    def _toggle_show_negative_as_positive(self):
        self._show_negative_as_positive = bool(self._show_negative_as_positive_var.get())
        self._save_settings()
        if self._parser is None:
            return
        self._status.set(
            "Rendering with negative layers shown as positive …"
            if self._show_negative_as_positive
            else "Rendering with native negative-layer polarity …"
        )
        self.update_idletasks()
        self._render_all()

    def _rebuild_overview_inset(self):
        """Build/rebuild the left-panel overview using board-fit extents."""
        if self._parser is None:
            self._destroy_overview_inset()
            return
        limits = self._get_board_home_limits() or self._get_drawing_home_limits()
        if limits is None:
            self._destroy_overview_inset()
            return

        if self._overview_ax is None:
            return

        ov = self._overview_ax
        ov.cla()
        ov.set_facecolor("#111111")
        ov.set_xticks([])
        ov.set_yticks([])
        for spine in ov.spines.values():
            spine.set_edgecolor("#6A6A6A")
            spine.set_linewidth(0.8)

        xmin, xmax, ymin, ymax = limits
        ov.set_xlim(xmin, xmax)
        ov.set_ylim(ymin, ymax)
        ov.set_aspect("equal", adjustable="box")

        line_color = "#8D8D8D"
        drew_geom = False
        for ld in self._parser.layers.values():
            if not _is_board_outline_layer_func(ld.layer_function):
                continue
            for xs, ys, *_ in ld.polygons:
                if len(xs) >= 2:
                    px = list(xs) + [xs[0]]
                    py = list(ys) + [ys[0]]
                    ov.plot(px, py, color=line_color, linewidth=0.6, alpha=0.9)
                    drew_geom = True
            for xs, ys, cutouts, *_ in ld.contours:
                if len(xs) >= 2:
                    px = list(xs) + [xs[0]]
                    py = list(ys) + [ys[0]]
                    ov.plot(px, py, color=line_color, linewidth=0.6, alpha=0.9)
                    drew_geom = True
                for cxs, cys in cutouts:
                    if len(cxs) >= 2:
                        cx = list(cxs) + [cxs[0]]
                        cy = list(cys) + [cys[0]]
                        ov.plot(cx, cy, color=line_color, linewidth=0.5, alpha=0.8)
                        drew_geom = True
            for xs, ys, _lw, *_ in ld.lines:
                if len(xs) >= 2:
                    ov.plot(xs, ys, color=line_color, linewidth=0.5, alpha=0.85)
                    drew_geom = True
            for cx, cy, r, *_ in ld.circles:
                if r > 0:
                    ov.add_patch(mpatches.Circle((cx, cy), r, fill=False,
                                                 edgecolor=line_color, linewidth=0.5,
                                                 alpha=0.85))
                    drew_geom = True

        if not drew_geom:
            ov.add_patch(mpatches.Rectangle((xmin, ymin), xmax - xmin, ymax - ymin,
                                            fill=False, edgecolor=line_color,
                                            linewidth=0.6, linestyle="--", alpha=0.9))

        self._overview_view_rect = mpatches.Rectangle(
            (xmin, ymin),
            max(1e-9, xmax - xmin),
            max(1e-9, ymax - ymin),
            fill=False,
            edgecolor="#00D0FF",
            linewidth=1.1,
            alpha=0.95,
        )
        ov.add_patch(self._overview_view_rect)
        self._update_overview_inset_visibility()
        if self._overview_canvas is not None:
            self._overview_canvas.draw_idle()

    def _update_overview_inset_visibility(self):
        """Update overview viewport rectangle and apply explicit show/hide state."""
        if self._overview_ax is None or self._overview_view_rect is None:
            return
        cur_xlim = self._ax.get_xlim()
        cur_ylim = self._ax.get_ylim()

        x0, x1 = cur_xlim
        y0, y1 = cur_ylim
        vx0, vx1 = (x0, x1) if x0 <= x1 else (x1, x0)
        vy0, vy1 = (y0, y1) if y0 <= y1 else (y1, y0)
        self._overview_view_rect.set_xy((vx0, vy0))
        self._overview_view_rect.set_width(max(1e-9, vx1 - vx0))
        self._overview_view_rect.set_height(max(1e-9, vy1 - vy0))
        self._overview_ax.set_visible(True)
        self._set_overview_visible(self._overview_visible)
        if self._overview_canvas is not None:
            self._overview_canvas.draw_idle()

    def _plane_text_color(self, ld, bg_color, native_negative=False):
        """Embedded title-block TEXT on plane layers: match document color when plane is bg-colored."""
        if native_negative:
            return _contrasting_color(bg_color)
        if ld.color.lower() != bg_color.lower():
            return ld.color
        if self._parser:
            for other in self._parser.layers.values():
                if other.layer_function == "DOCUMENT":
                    return other.color
        return _visible_stroke_color(ld.color, bg_color)

    def _render_layer(self, ld: LayerData, visible=True, bg_color="#606060") -> list:
        artists = []
        color = ld.color
        alpha = 0.75
        is_negative_layer = (ld.polarity == "NEGATIVE")
        render_negative_style = is_negative_layer
        invert_negative_colors = is_negative_layer and self._show_negative_as_positive
        is_profile_outline = (ld.layer_function == "PROFILE")
        is_datum_layer = (ld.layer_function == "DATUM")
        # Only plane layers use net-based alpha separation for readability.
        # Conductors should render uniformly regardless of net.
        apply_gnd = ld.layer_function == "PLANE" and not render_negative_style
        is_doc_silk = (ld.layer_function in ANNOTATION_STROKE_FUNCS and not render_negative_style)
        render_polygons = ld.polygons
        render_contours = ld.contours
        title_block_polygons = []
        title_block_contours = []
        if is_doc_silk:
            anno_lines = ld.lines
            copper_lines = []
        elif ld.lines:
            text_lines, copper_lines = _partition_lines_by_text(ld.lines)
            if text_lines and ld.layer_function == "PLANE":
                tb_frame, copper_lines = _partition_title_block_lines(text_lines, copper_lines)
                text_lines = text_lines + tb_frame
                title_block_polygons, render_polygons = _partition_title_block_polygons(
                    text_lines, render_polygons
                )
                title_block_contours, render_contours = _partition_title_block_contours(
                    text_lines, render_contours
                )
            anno_lines = text_lines
        else:
            anno_lines = []
            copper_lines = []
        annotation_fill_verts = []
        stroke_anno = []
        if anno_lines:
            annotation_fill_verts, stroke_anno = _partition_annotation_lines(anno_lines)
        fill_color = _visible_stroke_color(color, bg_color) if is_doc_silk else color

        def _split_nets(items):
            """Split items into (normal, gnd, pwr) lists by net metadata."""
            if not apply_gnd:
                return items, [], []
            norm, gnd, pwr = [], [], []
            for item in items:
                meta = item[-1] if isinstance(item[-1], dict) else {}
                if _is_gnd_net(meta):
                    gnd.append(item)
                elif _is_pwr_net(meta):
                    pwr.append(item)
                else:
                    norm.append(item)
            return norm, gnd, pwr

        if render_negative_style:
            if invert_negative_colors:
                # Display negative layers as positive by inverting native fg/bg usage.
                copper_fill_color = color
                void_color = bg_color
                negative_line_color = color
            else:
                # Native negative rendering: copper is implied by background.
                copper_fill_color = bg_color
                void_color = color
                negative_line_color = bg_color
        else:
            copper_fill_color = color
            void_color = bg_color  # unused for positive layers
            negative_line_color = color

        if invert_negative_colors:
            # Negative layers encode copper as implicit background. To display them
            # as positive, first paint an explicit foreground base over all features
            # (board extents + coupons/test structures outside board boundaries).
            fill_bbox = self._get_board_edge_bbox()  # Outline/Profile/Datum boundaries
            
            # Expand bbox to include all features on this layer (coupons/test structures).
            if render_polygons or render_contours or ld.circles:
                x_all, y_all = [], []
                for xs, ys, *_ in render_polygons:
                    x_all += xs; y_all += ys
                for xs, ys, cutouts, *_ in render_contours:
                    x_all += xs; y_all += ys
                    for cxs, cys in cutouts:
                        x_all += cxs; y_all += cys
                for cx, cy, r, *_ in ld.circles:
                    x_all += [cx - r, cx + r]; y_all += [cy - r, cy + r]
                if x_all and y_all:
                    layer_bbox = (min(x_all), max(x_all), min(y_all), max(y_all))
                    if fill_bbox is None:
                        fill_bbox = layer_bbox
                    else:
                        # Merge board edge bbox with layer feature bbox
                        bx0, bx1, by0, by1 = fill_bbox
                        lx0, lx1, ly0, ly1 = layer_bbox
                        fill_bbox = (min(bx0, lx0), max(bx1, lx1), min(by0, ly0), max(by1, ly1))
            
            if fill_bbox is None and self._parser is not None:
                fill_bbox = self._parser.bbox         # Fall back to full drawing extents
            if fill_bbox is not None:
                xmin, xmax, ymin, ymax = fill_bbox
                w = max(1e-9, xmax - xmin)
                h = max(1e-9, ymax - ymin)
                base_patch = mpatches.Rectangle(
                    (xmin, ymin),
                    w,
                    h,
                    facecolor=copper_fill_color,
                    edgecolor="none",
                    alpha=1.0,
                )
                base_patch.set_visible(visible)
                base_patch.set_zorder(LAYER_ZORDER)
                self._ax.add_patch(base_patch)
                artists.append(base_patch)

        if is_datum_layer and self._parser is not None:
            dx = self._parser.datum_x
            dy = self._parser.datum_y
            if dx is not None and dy is not None:
                bbox = self._parser.bbox
                if bbox is not None:
                    span = max(abs(bbox[1] - bbox[0]), abs(bbox[3] - bbox[2]))
                else:
                    span = 1.0
                arm = min(max(span * 0.012, 0.03), 0.35)
                ring = arm * 0.45

                hline = Line2D([dx - arm, dx + arm], [dy, dy], color=color, linewidth=1.6, alpha=1.0)
                hline.set_visible(visible)
                hline.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_line(hline)
                artists.append(hline)

                vline = Line2D([dx, dx], [dy - arm, dy + arm], color=color, linewidth=1.6, alpha=1.0)
                vline.set_visible(visible)
                vline.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_line(vline)
                artists.append(vline)

                ring_patch = Circle((dx, dy), radius=ring, facecolor="none", edgecolor=color, linewidth=1.4, alpha=1.0)
                ring_patch.set_visible(visible)
                ring_patch.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_patch(ring_patch)
                artists.append(ring_patch)

            return artists

        if is_profile_outline:
            outline_segments = []
            for xs, ys, *_ in ld.polygons:
                if len(xs) >= 2:
                    outline_segments.append(list(zip(xs, ys)))
            for xs, ys, cutouts, *_ in ld.contours:
                if len(xs) >= 2:
                    outline_segments.append(list(zip(xs, ys)))
                for cxs, cys in cutouts:
                    if len(cxs) >= 2:
                        outline_segments.append(list(zip(cxs, cys)))
            if outline_segments:
                lc = mc.LineCollection(
                    outline_segments,
                    colors=color,
                    linewidths=1.0,
                    capstyle="round",
                    joinstyle="round",
                    alpha=alpha,
                )
                lc.set_visible(visible)
                lc.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(lc)
                artists.append(lc)

            if ld.circles:
                cx_arr = np.array([c[0] for c in ld.circles])
                cy_arr = np.array([c[1] for c in ld.circles])
                diams = np.array([c[2] * 2 for c in ld.circles])
                ec = mc.EllipseCollection(
                    widths=diams,
                    heights=diams,
                    angles=0,
                    units="xy",
                    offsets=np.column_stack([cx_arr, cy_arr]),
                    offset_transform=self._ax.transData,
                    facecolors="none",
                    edgecolors=color,
                    linewidths=1.0,
                    alpha=alpha,
                )
                ec.set_visible(visible)
                ec.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(ec)
                artists.append(ec)

        # Polygons → filled patches via PolyCollection
        if render_polygons and not is_profile_outline:
            hollow_polys = [p for p in render_polygons if p[-1].get("_hollow", False)]
            filled_polys = [p for p in render_polygons if not p[-1].get("_hollow", False)]
            cutout_polys = [p for p in hollow_polys if p[-1].get("_hollow_cutout")]
            outline_polys = [p for p in hollow_polys if not p[-1].get("_hollow_cutout")]
            if cutout_polys:
                from matplotlib.path import Path
                ring_paths = []
                for xs, ys, meta in cutout_polys:
                    verts = list(zip(xs, ys))
                    codes = ([Path.MOVETO] +
                             [Path.LINETO] * (len(verts) - 2) +
                             [Path.CLOSEPOLY])
                    cxs, cys = meta["_hollow_cutout"]
                    cutout = list(zip(cxs, cys))
                    if _signed_area_pts(cutout) * _signed_area_pts(verts) > 0:
                        cutout.reverse()
                    verts += cutout
                    codes += ([Path.MOVETO] +
                              [Path.LINETO] * (len(cutout) - 2) +
                              [Path.CLOSEPOLY])
                    ring_paths.append(Path(verts, codes))
                ring_color = copper_fill_color if render_negative_style else fill_color
                ring_collection = mc.PathCollection(
                    ring_paths,
                    facecolors=ring_color,
                    edgecolors="none",
                    alpha=1.0 if render_negative_style else alpha,
                    linewidths=0,
                )
                ring_collection.set_visible(visible)
                ring_collection.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(ring_collection)
                artists.append(ring_collection)
            if outline_polys:
                outline_segments = [list(zip(p[0], p[1])) for p in outline_polys]
                raw_widths = [p[-1].get("_stroke_width", _MIN_LINE_WIDTH)
                              for p in outline_polys]
                outline = mc.LineCollection(
                    outline_segments,
                    colors=color,
                    linewidths=0.5,
                    capstyle="round",
                    joinstyle="round",
                    alpha=alpha,
                )
                outline.set_visible(visible)
                outline.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(outline)
                artists.append(outline)
                self._line_collections.append((outline, raw_widths))
            if not filled_polys:
                filled_polys = []
            if render_negative_style:
                # Split by padstack-derived _copper flag: True → bg_color, False → void_color
                copper_polys = [p for p in filled_polys if p[-1].get("_copper", False)]
                void_polys   = [p for p in filled_polys if not p[-1].get("_copper", False)]
                # Draw pad copper last so pads remain visible inside larger antipad voids.
                pad_copper_polys = [p for p in copper_polys if p[-1].get("_is_pad", False)]
                base_copper_polys = [p for p in copper_polys if not p[-1].get("_is_pad", False)]
                if invert_negative_colors:
                    neg_poly_groups = [
                        (void_polys, void_color, 1.0),
                        (base_copper_polys, copper_fill_color, 1.0),
                        (pad_copper_polys, copper_fill_color, 1.0),
                    ]
                else:
                    neg_poly_groups = [
                        (base_copper_polys, copper_fill_color, 1.0),
                        (void_polys, void_color, alpha),
                        (pad_copper_polys, copper_fill_color, 1.0),
                    ]
                for poly_list, fill_c, a in neg_poly_groups:
                    if not poly_list:
                        continue
                    verts = [list(zip(xs, ys)) for xs, ys, *_ in poly_list]
                    coll = mc.PolyCollection(verts, facecolors=fill_c,
                                             edgecolors="none", alpha=a, linewidths=0)
                    coll.set_visible(visible)
                    coll.set_zorder(LAYER_ZORDER)
                    self._ax.add_collection(coll)
                    artists.append(coll)
            else:
                norm_polys, gnd_polys, pwr_polys = _split_nets(filled_polys)
                for poly_list, a in [(norm_polys, alpha), (gnd_polys, GND_ALPHA), (pwr_polys, PWR_ALPHA)]:
                    if not poly_list:
                        continue
                    verts = [list(zip(xs, ys)) for xs, ys, *_ in poly_list]
                    coll = mc.PolyCollection(verts, facecolors=fill_color,
                                             edgecolors="none", alpha=a, linewidths=0)
                    coll.set_visible(visible)
                    coll.set_zorder(LAYER_ZORDER)
                    self._ax.add_collection(coll)
                    artists.append(coll)

        # Contours with cutout holes → batch all into one PathCollection
        if render_contours and not is_profile_outline:
            from matplotlib.path import Path
            if render_negative_style:
                # Same copper/void split as polygons/circles for negative layers.
                copper_contours = [c for c in render_contours
                                   if isinstance(c[-1], dict) and c[-1].get("_copper", False)]
                void_contours = [c for c in render_contours
                                 if not (isinstance(c[-1], dict) and c[-1].get("_copper", False))]
                pad_copper_contours = [c for c in copper_contours
                                       if isinstance(c[-1], dict) and c[-1].get("_is_pad", False)]
                base_copper_contours = [c for c in copper_contours
                                        if not (isinstance(c[-1], dict) and c[-1].get("_is_pad", False))]
                if invert_negative_colors:
                    contour_groups = [
                        (void_contours, void_color, 1.0),
                        (base_copper_contours, copper_fill_color, 1.0),
                        (pad_copper_contours, copper_fill_color, 1.0),
                    ]
                else:
                    contour_groups = [
                        (base_copper_contours, copper_fill_color, 1.0),
                        (void_contours, void_color, alpha),
                        (pad_copper_contours, copper_fill_color, 1.0),
                    ]
            else:
                norm_contours, gnd_contours, pwr_contours = _split_nets(render_contours)
                contour_groups = [
                    (norm_contours, fill_color, alpha),
                    (gnd_contours, fill_color, GND_ALPHA),
                    (pwr_contours, fill_color, PWR_ALPHA),
                ]
            for cont_list, fill_color, a in contour_groups:
                if not cont_list:
                    continue
                paths = []
                for (xs, ys, cutouts, *_) in cont_list:
                    verts = list(zip(xs, ys))
                    outer_sign = _signed_area_pts(verts)
                    codes = ([Path.MOVETO] +
                             [Path.LINETO] * (len(verts) - 2) +
                             [Path.CLOSEPOLY])
                    for cxs, cys in cutouts:
                        cv = list(zip(cxs, cys))
                        # Cutout must wind opposite to outer for non-zero fill rule
                        if outer_sign != 0.0 and _signed_area_pts(cv) * outer_sign > 0:
                            cv = cv[::-1]
                        codes += ([Path.MOVETO] +
                                  [Path.LINETO] * (len(cv) - 2) +
                                  [Path.CLOSEPOLY])
                        verts += cv
                    paths.append(Path(verts, codes))
                pc = mc.PathCollection(paths, facecolors=fill_color, edgecolors="none",
                                       alpha=a, linewidths=0)
                pc.set_visible(visible)
                pc.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(pc)
                artists.append(pc)

        # Lines → document/silkscreen + embedded TEXT title blocks: solid-fill
        # small closed paths + stroked segments; copper/route lines use LineCollection.
        if anno_lines:
            text_color = (_visible_stroke_color(color, bg_color) if is_doc_silk
                          else self._plane_text_color(
                              ld,
                              bg_color,
                              native_negative=(render_negative_style and not invert_negative_colors),
                          ))
            segments = list(stroke_anno)
            scale = self._pts_per_data_inch()
            quad_verts = _build_stroke_quad_verts(segments, scale)
            all_verts = annotation_fill_verts + quad_verts
            if all_verts:
                coll = mc.PolyCollection(
                    all_verts, facecolors=text_color,
                    edgecolors="none", alpha=alpha, linewidths=0)
                coll.set_visible(visible)
                coll.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_collection(coll)
                artists.append(coll)
                self._stroke_quad_collections.append(
                    (coll, list(annotation_fill_verts), segments))
            if title_block_polygons:
                verts = [list(zip(xs, ys)) for xs, ys, *_ in title_block_polygons]
                logo_coll = mc.PolyCollection(
                    verts,
                    facecolors=text_color,
                    edgecolors="none",
                    alpha=alpha,
                    linewidths=0,
                )
                logo_coll.set_visible(visible)
                logo_coll.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_collection(logo_coll)
                artists.append(logo_coll)
            if title_block_contours:
                from matplotlib.path import Path
                logo_paths = []
                for xs, ys, cutouts, *_ in title_block_contours:
                    verts = list(zip(xs, ys))
                    outer_sign = _signed_area_pts(verts)
                    codes = ([Path.MOVETO] +
                             [Path.LINETO] * (len(verts) - 2) +
                             [Path.CLOSEPOLY])
                    for cxs, cys in cutouts:
                        cv = list(zip(cxs, cys))
                        if outer_sign != 0.0 and _signed_area_pts(cv) * outer_sign > 0:
                            cv = cv[::-1]
                        codes += ([Path.MOVETO] +
                                  [Path.LINETO] * (len(cv) - 2) +
                                  [Path.CLOSEPOLY])
                        verts += cv
                    logo_paths.append(Path(verts, codes))
                logo_path_coll = mc.PathCollection(
                    logo_paths,
                    facecolors=text_color,
                    edgecolors="none",
                    alpha=alpha,
                    linewidths=0,
                )
                logo_path_coll.set_visible(visible)
                logo_path_coll.set_zorder(ANNOTATION_ZORDER)
                self._ax.add_collection(logo_path_coll)
                artists.append(logo_path_coll)
        if copper_lines:
            line_color = negative_line_color if render_negative_style else color
            norm_lines, gnd_lines, pwr_lines = _split_nets(copper_lines)
            for line_list, a in [(norm_lines, alpha), (gnd_lines, GND_ALPHA), (pwr_lines, PWR_ALPHA)]:
                if not line_list:
                    continue
                line_alpha = 1.0 if render_negative_style else a
                segs = []
                raw_widths = []
                for xs, ys, lw, *_ in line_list:
                    segs.append(list(zip(xs, ys)))
                    raw_widths.append(lw)
                lc = mc.LineCollection(segs, colors=line_color, linewidths=0.5,
                                       capstyle="round", joinstyle="round", alpha=line_alpha)
                lc.set_visible(visible)
                lc.set_zorder(LAYER_ZORDER)
                self._ax.add_collection(lc)
                artists.append(lc)
                self._line_collections.append((lc, raw_widths))

        # Circles → EllipseCollection
        if ld.circles and not is_profile_outline:
            if render_negative_style:
                # Split by padstack-derived _copper flag: True → bg_color, False → void_color
                copper_circs = [c for c in ld.circles if c[-1].get("_copper", False)]
                void_circs   = [c for c in ld.circles if not c[-1].get("_copper", False)]
                # Draw pad copper last so pads remain visible inside larger antipad voids.
                pad_copper_circs = [c for c in copper_circs if c[-1].get("_is_pad", False)]
                base_copper_circs = [c for c in copper_circs if not c[-1].get("_is_pad", False)]
                if invert_negative_colors:
                    circ_groups = [
                        (void_circs, void_color, 1.0),
                        (base_copper_circs, copper_fill_color, 1.0),
                        (pad_copper_circs, copper_fill_color, 1.0),
                    ]
                else:
                    circ_groups = [
                        (base_copper_circs, copper_fill_color, 1.0),
                        (void_circs, void_color, alpha),
                        (pad_copper_circs, copper_fill_color, 1.0),
                    ]
            else:
                norm_circles, gnd_circles, pwr_circles = _split_nets(ld.circles)
                circ_groups = [
                    (norm_circles, color, alpha),
                    (gnd_circles,  color, GND_ALPHA),
                    (pwr_circles,  color, PWR_ALPHA),
                ]
            for circ_list, circ_color, a in circ_groups:
                if not circ_list:
                    continue
                filled = [c for c in circ_list if not c[-1].get("_hollow", False)]
                hollow = [c for c in circ_list if c[-1].get("_hollow", False)]
                for circle_list, face_color, edge_color, linewidths in (
                    (filled, circ_color, "none", 0.0),
                    (hollow, "none", circ_color,
                     np.array([c[-1].get("_stroke_width", _MIN_LINE_WIDTH)
                               for c in hollow])),
                ):
                    if not circle_list:
                        continue
                    cx_arr = np.array([c[0] for c in circle_list])
                    cy_arr = np.array([c[1] for c in circle_list])
                    diams = np.array([c[2] * 2 for c in circle_list])
                    ec = mc.EllipseCollection(
                        widths=diams, heights=diams, angles=0,
                        units="xy", offsets=np.column_stack([cx_arr, cy_arr]),
                        offset_transform=self._ax.transData,
                        facecolors=face_color, edgecolors=edge_color,
                        linewidths=linewidths, alpha=a)
                    ec.set_visible(visible)
                    ec.set_zorder(LAYER_ZORDER)
                    self._ax.add_collection(ec)
                    artists.append(ec)
                    if face_color == "none":
                        self._ellipse_line_collections.append((
                            ec,
                            [c[-1].get("_stroke_width", _MIN_LINE_WIDTH)
                             for c in circle_list],
                        ))

        return artists

    def _render_drills(self):
        if not self._parser.drills:
            return
        by_type = collections.defaultdict(list)
        for dr in self._parser.drills:
            by_type[dr.drill_type].append(dr)

        # Round holes: PLATED, NON_PLATED, BLIND (slots treated separately)
        plated_drills = [dr for dr in self._parser.drills
                         if dr.plating == "PLATED" and dr.drill_type not in
                         ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")]
        non_plated = [dr for dr in self._parser.drills
                      if dr.plating == "NON_PLATED" and dr.drill_type not in
                      ("BACKDRILL", "PLATED_SLOT", "NON_PLATED_SLOT")]

        buckets = {
            "PLATED":     plated_drills,
            "NON_PLATED": non_plated,
            "BLIND":      by_type.get("BLIND", []) + by_type.get("BURIED", []),
        }

        for dtype, drills in buckets.items():
            if not drills:
                continue
            color = DRILL_COLORS[dtype]
            vis = self._drill_vars.get(dtype, tk.BooleanVar(value=True)).get()
            cx = np.array([d.x for d in drills])
            cy = np.array([d.y for d in drills])
            diams = np.array([max(d.diameter, 0.004) for d in drills])
            ec = mc.EllipseCollection(
                widths=diams, heights=diams, angles=0,
                units="xy", offsets=np.column_stack([cx, cy]),
                offset_transform=self._ax.transData,
                facecolors=color, edgecolors="none",
                linewidths=0.5, alpha=0.75)
            ec.set_visible(vis)
            ec.set_zorder(DRILL_ZORDER)
            self._ax.add_collection(ec)
            self._drill_artists[dtype] = [ec]

        # Slots: render as filled polygon outlines
        for slot_type in ("PLATED_SLOT", "NON_PLATED_SLOT"):
            slot_drills = by_type.get(slot_type, [])
            if not slot_drills:
                continue
            color = DRILL_COLORS[slot_type]
            vis = self._drill_vars.get(slot_type, tk.BooleanVar(value=True)).get()
            slot_artists = []
            poly_drills = [dr for dr in slot_drills if dr.outline_xs is not None]
            circ_drills  = [dr for dr in slot_drills if dr.outline_xs is None]
            if poly_drills:
                verts = [list(zip(dr.outline_xs, dr.outline_ys))
                         for dr in poly_drills]
                pc = mc.PolyCollection(verts, facecolors=color, edgecolors=color,
                                       linewidths=0.5, alpha=0.75)
                pc.set_visible(vis)
                pc.set_zorder(DRILL_ZORDER)
                self._ax.add_collection(pc)
                slot_artists.append(pc)
            if circ_drills:
                scx = np.array([d.x for d in circ_drills])
                scy = np.array([d.y for d in circ_drills])
                sdiams = np.array([max(d.diameter, 0.004) for d in circ_drills])
                sec = mc.EllipseCollection(
                    widths=sdiams, heights=sdiams, angles=0,
                    units="xy", offsets=np.column_stack([scx, scy]),
                    offset_transform=self._ax.transData,
                    facecolors=color, edgecolors="none",
                    linewidths=0.5, alpha=0.75)
                sec.set_visible(vis)
                sec.set_zorder(DRILL_ZORDER)
                self._ax.add_collection(sec)
                slot_artists.append(sec)
            if slot_artists:
                self._drill_artists[slot_type] = slot_artists

        # Backdrill: separate artist per unique start→end layer span
        backdrill_by_span = {}
        for dr in by_type.get("BACKDRILL", []):
            start = dr.start_layer or "?"
            end   = dr.end_layer   or "?"
            span_key = f"BACKDRILL:{start}\u2192{end}"
            backdrill_by_span.setdefault(span_key, []).append(dr)
        for span_key, drills in sorted(backdrill_by_span.items(), key=lambda kv: _span_sort_key(kv[0])):
            color = DRILL_COLORS["BACKDRILL"]
            vis = self._backdrill_vars.get(span_key, tk.BooleanVar(value=True)).get()
            cx = np.array([d.x for d in drills])
            cy = np.array([d.y for d in drills])
            diams = np.array([max(d.diameter, 0.004) for d in drills])
            ec = mc.EllipseCollection(
                widths=diams, heights=diams, angles=0,
                units="xy", offsets=np.column_stack([cx, cy]),
                offset_transform=self._ax.transData,
                facecolors=color, edgecolors="none",
                linewidths=0.5, alpha=0.75)
            ec.set_visible(vis)
            ec.set_zorder(DRILL_ZORDER)
            self._ax.add_collection(ec)
            self._drill_artists[span_key] = [ec]

    # ── Visibility toggles ───────────────────────────────────────────────────

    def _ensure_layer_rendered(self, name: str):
        if name in self._rendered_layers:
            return
        ld = self._parser.layers.get(name)
        if ld is None:
            return
        self._artists[name] = self._render_layer(ld, visible=True, bg_color=self._bg_color)
        self._rendered_layers.add(name)
        self._update_stroke_quads()

    def _toggle_layer(self, name: str, grp_name: str = ""):
        vis = self._layer_vars[name].get()
        if vis:
            self._ensure_layer_rendered(name)
        for art in self._artists.get(name, []):
            art.set_visible(vis)
        # Parent group checkbox: checked if ANY sublayer is on
        if grp_name and grp_name in self._grp_vars:
            sublayer_states = [
                self._layer_vars[n].get()
                for n in self._grp_layers.get(grp_name, [])
                if n in self._layer_vars
            ]
            self._grp_vars[grp_name].set(any(sublayer_states))
        if self._active_net_name:
            self._refresh_active_net_highlight()
        else:
            self._canvas.draw_idle()

    def _update_drill_visibility(self):
        for key, artists in self._drill_artists.items():
            if key.startswith("BACKDRILL:"):
                vis = self._backdrill_vars.get(
                    key, tk.BooleanVar(value=True)).get()
            else:
                vis = self._drill_vars.get(key, tk.BooleanVar(value=True)).get()
            for art in artists:
                art.set_visible(vis)
        # Sync Drill group checkbox: checked if any drill type is on
        if "Drill" in self._grp_vars and self._drill_vars:
            self._grp_vars["Drill"].set(
                any(v.get() for v in self._drill_vars.values()))
        # Sync Backdrill group checkbox: checked if any span is on
        if "Backdrill" in self._grp_vars and self._backdrill_vars:
            self._grp_vars["Backdrill"].set(
                any(v.get() for v in self._backdrill_vars.values()))
        if self._active_net_name:
            self._refresh_active_net_highlight()
        else:
            self._canvas.draw_idle()

    def _set_all_layers(self, state: bool):
        for grp_name in self._grp_vars:
            self._grp_vars[grp_name].set(state)
        for name, var in self._layer_vars.items():
            var.set(state)
            if state:
                self._ensure_layer_rendered(name)
            for art in self._artists.get(name, []):
                art.set_visible(state)
        for key, var in self._drill_vars.items():
            var.set(state)
            for art in self._drill_artists.get(key, []):
                art.set_visible(state)
        for span_key, var in self._backdrill_vars.items():
            var.set(state)
            for art in self._drill_artists.get(span_key, []):
                art.set_visible(state)
        if self._active_net_name:
            self._refresh_active_net_highlight()
        else:
            self._canvas.draw_idle()

    def _toggle_group(self, grp_name: str):
        """Called when the group-level checkbox is clicked."""
        state = self._grp_vars[grp_name].get()
        self._set_group(grp_name, state)

    def _toggle_internal(self, grp_name: str, n_internal: int, label: str = "Internal"):
        """Toggle visibility of a collapsible fold section."""
        var = self._grp_fold_vars.get(grp_name)
        frame = self._grp_internal_frames.get(grp_name)
        btn = self._grp_fold_btns.get(grp_name)
        if var is None or frame is None:
            return
        expanded = not var.get()
        var.set(expanded)
        if expanded:
            frame.pack(fill=tk.X, after=btn)
            btn.config(text=f"  \u25bc {label} ({n_internal})")
        else:
            frame.pack_forget()
            btn.config(text=f"  \u25b6 {label} ({n_internal})")

    def _set_group(self, grp_name: str, state: bool):
        """Set all sublayers in a group to state and sync the group checkbox."""
        self._grp_vars.get(grp_name, tk.BooleanVar()).set(state)
        names = self._grp_layers.get(grp_name, [])
        for n in names:
            if n in self._layer_vars:
                self._layer_vars[n].set(state)
                if state:
                    self._ensure_layer_rendered(n)
                for art in self._artists.get(n, []):
                    art.set_visible(state)
        if grp_name == "Drill":
            for key, var in self._drill_vars.items():
                var.set(state)
                for art in self._drill_artists.get(key, []):
                    art.set_visible(state)
        elif grp_name == "Backdrill":
            for span_key, var in self._backdrill_vars.items():
                var.set(state)
                for art in self._drill_artists.get(span_key, []):
                    art.set_visible(state)
        if self._active_net_name:
            self._refresh_active_net_highlight()
        else:
            self._canvas.draw_idle()

    # ── Background colour picker ───────────────────────────────────────

    def _normalize_layer_colors_for_bg(self):
        """Ensure no layer swatch color equals the canvas background."""
        if self._parser is None:
            return
        palette_counters = {}
        for name in self._parser.layer_order:
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            func = ld.layer_function
            if func in ("DIELCORE", "DIELPREG"):
                continue
            if func == "COMP_OUTLINE":
                base = COMP_OUTLINE_COLORS.get(ld.side, COMP_OUTLINE_COLORS["TOP"])
            else:
                base = ld.color
            new_color = _ensure_distinct_from_bg(base, self._bg_color, func, palette_counters)
            if new_color == ld.color:
                continue
            ld.color = new_color
            ld.default_color = new_color
            if name in self._layer_color_btns:
                self._layer_color_btns[name].config(bg=new_color)

    def _pick_bg_color(self):
        from tkinter.colorchooser import askcolor
        result = askcolor(color=self._bg_color, title="Canvas Background Color")
        if result and result[1]:
            self._bg_color = result[1]
            self._ax.set_facecolor(self._bg_color)
            self._fig.set_facecolor(self._bg_color)
            # Negative-layer copper is rendered using the background color, so
            # existing artists must be rebuilt to pick up the new value.
            if self._parser is not None:
                self._normalize_layer_colors_for_bg()
                self._render_all()
            else:
                self._canvas.draw_idle()

    def _pick_highlight_color(self):
        from tkinter.colorchooser import askcolor
        result = askcolor(color=self._highlight_color, title="Selection Highlight Color")
        if result and result[1]:
            self._highlight_color = result[1]
            self._hl_swatch.configure(bg=self._highlight_color,
                                      activebackground=self._highlight_color)
            # Refresh any existing highlights with the new color
            if self._highlight_artists:
                hits = getattr(self, "_last_hits", [])
                self._highlight_features(
                    hits, selected=getattr(self, "_selected_hits", None))

    def _pick_testpoint_color(self, side: str):
        from tkinter.colorchooser import askcolor
        is_top = (side == "TOP")
        current = self._testpoint_top_color if is_top else self._testpoint_bot_color
        result = askcolor(color=current, title=f"Testpoint Color ({side})")
        if not result or not result[1]:
            return

        new_color = result[1]
        if is_top:
            self._testpoint_top_color = new_color
            if self._testpoint_top_swatch is not None:
                self._testpoint_top_swatch.config(bg=new_color)
        else:
            self._testpoint_bot_color = new_color
            if self._testpoint_bot_swatch is not None:
                self._testpoint_bot_swatch.config(bg=new_color)

        # Repaint active overlay immediately with new color.
        self._render_testpoint_highlights(draw_idle=True)

    # ── Font size dialog ──────────────────────────────────────────────

    def _show_font_size_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Font Sizes")
        dlg.configure(bg="#2B2B2B")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        lbl_opts = {"fg": "#CCCCCC", "bg": "#2B2B2B", "font": ("Arial", 9)}
        spin_opts = {"from_": 6, "to": 20, "width": 5, "justify": "center",
                     "bg": "#3A3A3A", "fg": "#FFFFFF", "insertbackground": "#FFFFFF",
                     "buttonbackground": "#555555", "relief": tk.FLAT}

        tk.Label(dlg, text="Left Panel Font Size:", **lbl_opts).grid(
            row=0, column=0, padx=12, pady=(12, 4), sticky="w")
        panel_var = tk.IntVar(value=self._panel_font_size)
        tk.Spinbox(dlg, textvariable=panel_var, **spin_opts).grid(
            row=0, column=1, padx=12, pady=(12, 4))

        tk.Label(dlg, text="Feature Popup Font Size:", **lbl_opts).grid(
            row=1, column=0, padx=12, pady=(4, 4), sticky="w")
        popup_var = tk.IntVar(value=self._popup_font_size)
        tk.Spinbox(dlg, textvariable=popup_var, **spin_opts).grid(
            row=1, column=1, padx=12, pady=(4, 4))

        def _apply():
            pfs = max(6, min(20, panel_var.get()))
            ppfs = max(6, min(20, popup_var.get()))
            changed = (pfs != self._panel_font_size or ppfs != self._popup_font_size)
            self._panel_font_size = pfs
            self._popup_font_size = ppfs
            self._refresh_left_panel_button_fonts()
            if changed and self._parser:
                self._build_layer_checkboxes()
            dlg.destroy()

        btn_frame = tk.Frame(dlg, bg="#2B2B2B")
        btn_frame.grid(row=2, column=0, columnspan=2, pady=(4, 10))
        tk.Button(btn_frame, text="Apply", command=_apply,
                  bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#6666AA", width=8).pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Cancel", command=dlg.destroy,
                  bg="#444444", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#666666", width=8).pack(side=tk.LEFT, padx=6)

        dlg.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - dlg.winfo_width()) // 2
        y = self.winfo_y() + (self.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f"+{x}+{y}")

    # ── Colour picker ────────────────────────────────────────────────────────

    def _pick_drill_color(self, key: str):
        """Change color for a drill type or backdrill span key."""
        from tkinter.colorchooser import askcolor
        is_span = key.startswith("BACKDRILL:")
        current = DRILL_COLORS["BACKDRILL"] if is_span else DRILL_COLORS.get(key, "#FFFFFF")
        result = askcolor(color=current,
                          title=f"Color for {key.replace('BACKDRILL:', 'Backdrill ')}")
        if not result or not result[1]:
            return
        new_color = result[1]
        # Update the color table
        if is_span:
            DRILL_COLORS["BACKDRILL"] = new_color
            # Update all backdrill span swatches (they share one color)
            for k, btn in self._drill_color_btns.items():
                if k.startswith("BACKDRILL:"):
                    btn.config(bg=new_color)
        else:
            DRILL_COLORS[key] = new_color
            if key in self._drill_color_btns:
                self._drill_color_btns[key].config(bg=new_color)
        # Re-colour existing artists
        # Backdrill spans all share one color — update every span's artists.
        artist_keys = (
            [k for k in self._drill_artists if k.startswith("BACKDRILL:")]
            if is_span else [key]
        )
        for akey in artist_keys:
            for art in self._drill_artists.get(akey, []):
                if hasattr(art, "set_facecolors"):
                    art.set_facecolors(new_color)
        self._canvas.draw_idle()

    def _reset_colors(self):
        """Restore all layer colors to their palette defaults.

        Re-derives every layer color from _FUNC_PALETTES using the same
        algorithm as _parse_cad_header so the result is always the clean
        palette, regardless of XML EntryColor assignments, saved JSON values,
        or whatever default_color happens to hold from a previous session.
        """
        if self._parser is None:
            return

        # Re-derive palette color for each visual layer in stackup order
        # (same counter logic as _parse_cad_header).
        palette_counters = {}
        for name in self._parser.layer_order:
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            func = ld.layer_function
            if func in ("DIELCORE", "DIELPREG", "DRILL"):
                continue
            if func == "COMP_OUTLINE":
                new_color = COMP_OUTLINE_COLORS.get(ld.side, COMP_OUTLINE_COLORS["TOP"])
            else:
                new_color = _pick_palette_color(func, palette_counters, self._bg_color)
            new_color = _ensure_distinct_from_bg(new_color, self._bg_color, func, palette_counters)

            ld.color = new_color
            ld.default_color = new_color   # keep in sync for future resets

            # Update the colour swatch in the left panel
            if name in self._layer_color_btns:
                self._layer_color_btns[name].config(bg=new_color)

            # Update the matplotlib artists for this layer
            for art in self._artists.get(name, []):
                if isinstance(art, mc.LineCollection):
                    art.set_colors(new_color)
                elif hasattr(art, "set_facecolors"):
                    art.set_facecolors(new_color)
                elif hasattr(art, "set_facecolor"):
                    art.set_facecolor(new_color)

        # Reset drill colours
        for key, default_color in _DRILL_COLORS_DEFAULT.items():
            DRILL_COLORS[key] = default_color
            if key in self._drill_color_btns:
                self._drill_color_btns[key].config(bg=default_color)
            for art in self._drill_artists.get(key, []):
                if hasattr(art, "set_facecolors"):
                    art.set_facecolors(default_color)
        # Backdrill span swatches share the BACKDRILL color
        bd_color = DRILL_COLORS["BACKDRILL"]
        for k, btn in self._drill_color_btns.items():
            if k.startswith("BACKDRILL:"):
                btn.config(bg=bd_color)

        # Wipe stale saved-color cache so reloading won't re-apply old colors
        self._layer_colors_saved.clear()
        self.update_idletasks()   # flush tkinter widget updates first
        self._canvas.draw()       # then synchronously repaint the figure

    def _pick_color(self, layer_name: str):
        from tkinter.colorchooser import askcolor
        ld = self._parser.layers[layer_name]
        result = askcolor(color=ld.color,
                          title=f"Color for layer: {layer_name}")
        if result and result[1]:
            new_color = result[1]
            if new_color.lower() == self._bg_color.lower():
                new_color = _contrasting_color(self._bg_color)
            ld.color = new_color
            self._layer_color_btns[layer_name].config(bg=new_color)
            # Re-colour existing artists
            for art in self._artists.get(layer_name, []):
                if isinstance(art, mc.LineCollection):
                    # LineCollection: set_colors controls the line (edge) colour;
                    # set_facecolors would incorrectly fill the segments.
                    art.set_colors(new_color)
                elif hasattr(art, "set_facecolors"):
                    art.set_facecolors(new_color)
                elif hasattr(art, "set_facecolor"):
                    art.set_facecolor(new_color)
                elif hasattr(art, "set_edgecolors"):
                    art.set_edgecolors(new_color)
            self._canvas.draw_idle()

    # ── Fit view ─────────────────────────────────────────────────────────────

    def _get_board_edge_bbox(self):
        """Return (xmin, xmax, ymin, ymax) for board-edge layers, or None."""
        if self._parser is None:
            return None
        x_all, y_all = [], []
        for ld in self._parser.layers.values():
            if not _is_board_outline_layer_func(ld.layer_function):
                continue
            for xs, ys, *_ in ld.polygons:
                x_all += xs; y_all += ys
            for xs, ys, cutouts, *_ in ld.contours:
                x_all += xs; y_all += ys
                for cxs, cys in cutouts:
                    x_all += cxs; y_all += cys
            for xs, ys, _lw, *_ in ld.lines:
                x_all += xs; y_all += ys
            for cx, cy, r, *_ in ld.circles:
                x_all += [cx - r, cx + r]; y_all += [cy - r, cy + r]
        if not x_all:
            return None
        return (min(x_all), max(x_all), min(y_all), max(y_all))

    def _get_board_home_limits(self):
        """Return board-home view limits (xmin, xmax, ymin, ymax), or None."""
        bbox = self._get_board_edge_bbox()
        if bbox is None:
            return None
        xmin, xmax, ymin, ymax = bbox
        margin_x = max((xmax - xmin) * 0.02, 0.02)
        margin_y = max((ymax - ymin) * 0.02, 0.02)
        return (xmin - margin_x, xmax + margin_x, ymin - margin_y, ymax + margin_y)

    def _pan_to_point_if_zoomed_in(self, x, y):
        """Pan to (x, y) only when current viewport is smaller than home view."""
        limits = self._get_board_home_limits()
        if limits is None:
            return

        hx0, hx1, hy0, hy1 = limits
        home_w = hx1 - hx0
        home_h = hy1 - hy0

        cx0, cx1 = self._ax.get_xlim()
        cy0, cy1 = self._ax.get_ylim()
        cur_w = abs(cx1 - cx0)
        cur_h = abs(cy1 - cy0)

        # Only auto-pan when user is zoomed in beyond the home extents.
        tol = 1e-6
        is_zoomed_in = (cur_w < (home_w - tol)) or (cur_h < (home_h - tol))
        if not is_zoomed_in:
            return

        half_w = cur_w * 0.5
        half_h = cur_h * 0.5
        self._ax.set_xlim(x - half_w, x + half_w)
        self._ax.set_ylim(y - half_h, y + half_h)
        self._canvas.draw_idle()

    def _fit_view(self):
        """Fit to the board outline layer extents only. Falls back to _fit_drawing."""
        if self._parser is None:
            return
        limits = self._get_board_home_limits()
        if limits is None:
            # No board outline present — fall back to full drawing extents
            self._fit_drawing()
            return
        xmin, xmax, ymin, ymax = limits
        self._ax.set_xlim(xmin, xmax)
        self._ax.set_ylim(ymin, ymax)
        self._canvas.draw_idle()

    def _fit_drawing(self):
        """Fit to all features in the drawing (fab + assembly extents)."""
        if self._parser is None:
            return
        limits = self._get_drawing_home_limits()
        if limits is None:
            return
        xmin, xmax, ymin, ymax = limits
        self._ax.set_xlim(xmin, xmax)
        self._ax.set_ylim(ymin, ymax)
        self._canvas.draw_idle()

    def _is_testpoint_meta(self, meta) -> bool:
        if not isinstance(meta, dict):
            return False

        def _as_bool(value):
            if isinstance(value, bool):
                return value
            s = str(value).strip().lower()
            if s in ("1", "true", "yes", "y"):
                return True
            if s in ("0", "false", "no", "n"):
                return False
            return None

        direct = _as_bool(meta.get("Test Point", ""))
        if direct is not None:
            return direct

        for key in ("testPoint", "testpoint", "testpoints", "TestPoint"):
            if key in meta:
                v = _as_bool(meta.get(key))
                if v is not None:
                    return v

        attrs = meta.get("Attributes")
        if isinstance(attrs, dict):
            for k, v in attrs.items():
                key_norm = str(k).strip().lower().replace("_", "").replace(" ", "")
                if key_norm in ("testpoint", "testpoints"):
                    vb = _as_bool(v)
                    if vb is not None:
                        return vb

        return False

    def _count_testpoints_by_side(self):
        counts = {"TOP": 0, "BOTTOM": 0}
        if self._parser is None:
            return 0, 0

        conductive_layers = [
            n for n in self._parser.layer_order
            if (n in self._parser.layers
                and _is_conductive_layer_func(self._parser.layers[n].layer_function, include_plane=True))
        ]
        outer_layers = set()
        if conductive_layers:
            outer_layers.add(conductive_layers[0])
            outer_layers.add(conductive_layers[-1])

        for name in self._parser.layer_order:
            ld = self._parser.layers.get(name)
            if (ld is None
                    or ld.side not in counts
                    or not _is_conductive_layer_func(ld.layer_function, include_plane=True)):
                continue
            if outer_layers and name not in outer_layers:
                continue

            side = ld.side
            counts[side] += sum(1 for _cx, _cy, _r, meta in ld.circles
                                if self._is_testpoint_meta(meta))
            counts[side] += sum(1 for _xs, _ys, meta in ld.polygons
                                if self._is_testpoint_meta(meta))
            counts[side] += sum(1 for _xs, _ys, _cuts, meta in ld.contours
                                if self._is_testpoint_meta(meta))
            counts[side] += sum(1 for _xs, _ys, _lw, meta in ld.lines
                                if self._is_testpoint_meta(meta))

        return counts["TOP"], counts["BOTTOM"]

    def _clear_testpoint_highlights(self):
        for art, _side in self._testpoint_artists:
            try:
                art.remove()
            except Exception:
                pass
        self._testpoint_artists.clear()

    def _render_testpoint_highlights(self, draw_idle=True):
        self._clear_testpoint_highlights()
        if self._parser is None:
            if draw_idle:
                self._canvas.draw_idle()
            return

        conductive_layers = [
            n for n in self._parser.layer_order
            if (n in self._parser.layers
                and _is_conductive_layer_func(self._parser.layers[n].layer_function, include_plane=True))
        ]
        outer_layers = set()
        if conductive_layers:
            outer_layers.add(conductive_layers[0])
            outer_layers.add(conductive_layers[-1])

        show_top = bool(self._testpoint_top_var and self._testpoint_top_var.get())
        show_bot = bool(self._testpoint_bot_var and self._testpoint_bot_var.get())
        if not show_top and not show_bot:
            if draw_idle:
                self._canvas.draw_idle()
            return

        TP_LW = 1.8
        from matplotlib.path import Path as MplPath

        for name in self._parser.layer_order:
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            if outer_layers and name not in outer_layers:
                continue
            if ld.side == "TOP" and not show_top:
                continue
            if ld.side == "BOTTOM" and not show_bot:
                continue
            if ld.side not in ("TOP", "BOTTOM"):
                continue

            side = ld.side
            tp_color = self._testpoint_top_color if side == "TOP" else self._testpoint_bot_color

            for cx, cy, r, meta in ld.circles:
                if not self._is_testpoint_meta(meta):
                    continue
                ec = mc.EllipseCollection(
                    widths=[r * 2], heights=[r * 2], angles=0,
                    units="xy", offsets=[[cx, cy]],
                    offset_transform=self._ax.transData,
                    facecolors="none", edgecolors=tp_color,
                    linewidths=TP_LW, zorder=9)
                self._ax.add_collection(ec)
                self._testpoint_artists.append((ec, side))

            for xs, ys, meta in ld.polygons:
                if not self._is_testpoint_meta(meta):
                    continue
                pc = mc.PolyCollection([list(zip(xs, ys))],
                                       facecolors="none", edgecolors=tp_color,
                                       linewidths=TP_LW, zorder=9)
                self._ax.add_collection(pc)
                self._testpoint_artists.append((pc, side))

            for xs, ys, cuts, meta in ld.contours:
                if not self._is_testpoint_meta(meta):
                    continue
                verts = list(zip(xs, ys))
                codes = ([MplPath.MOVETO] +
                         [MplPath.LINETO] * (len(verts) - 2) +
                         [MplPath.CLOSEPOLY])
                for cxs, cys in cuts:
                    cv = list(zip(cxs, cys))
                    codes += ([MplPath.MOVETO] +
                              [MplPath.LINETO] * (len(cv) - 2) +
                              [MplPath.CLOSEPOLY])
                    verts += cv
                path = MplPath(verts, codes)
                patch = mpatches.PathPatch(path, facecolor="none",
                                           edgecolor=tp_color, linewidth=TP_LW,
                                           zorder=9)
                self._ax.add_patch(patch)
                self._testpoint_artists.append((patch, side))

            for xs, ys, _lw, meta in ld.lines:
                if not self._is_testpoint_meta(meta):
                    continue
                lc = mc.LineCollection([list(zip(xs, ys))], colors=tp_color,
                                       linewidths=TP_LW, capstyle="round",
                                       joinstyle="round", zorder=9)
                self._ax.add_collection(lc)
                self._testpoint_artists.append((lc, side))

        if draw_idle:
            self._canvas.draw_idle()

    def _toggle_testpoint_overlay(self):
        self._render_testpoint_highlights(draw_idle=True)

    def _collect_net_hits(self, net_name: str, visible_only: bool):
        """Collect highlightable geometries for one net.

        When visible_only is True, only currently visible layers/drill classes are
        considered. Otherwise all matching features are returned.
        """
        if self._parser is None or not net_name:
            return []

        net_key = net_name.strip().upper()
        if not net_key:
            return []

        unit = "in" if self._parser.units == "INCH" else "mm"
        hits = []
        trace_layers = set()

        def _net_match(meta):
            if not isinstance(meta, dict):
                return False
            return str(meta.get("Net", "")).strip().upper() == net_key

        # Layer features
        for name in self._parser.layer_order:
            if visible_only:
                var = self._layer_vars.get(name)
                if var is None or not var.get():
                    continue

            ld = self._parser.layers.get(name)
            if ld is None:
                continue

            for cx, cy, r, meta in ld.circles:
                if _net_match(meta):
                    hits.append({
                        "type": "Circle Pad",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                        "Net": net_name,
                        "Diameter": f"{(r * 2):.4f} {unit}",
                        "_geom_type": "circle",
                        "_geom": (cx, cy, r),
                    })

            for xs, ys, meta in ld.polygons:
                if _net_match(meta):
                    hits.append({
                        "type": "Polygon",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                        "Net": net_name,
                        "_geom_type": "polygon",
                        "_geom": (xs, ys),
                    })

            for xs, ys, cuts, meta in ld.contours:
                if _net_match(meta):
                    hits.append({
                        "type": "Contour",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                        "Net": net_name,
                        "_geom_type": "contour",
                        "_geom": (xs, ys, cuts),
                    })

            for xs, ys, lw, meta in ld.lines:
                if _net_match(meta):
                    trace_layers.add(name)
                    length = sum(
                        math.hypot(xs[j + 1] - xs[j], ys[j + 1] - ys[j])
                        for j in range(len(xs) - 1)
                    )
                    hits.append({
                        "type": "Trace",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                        "Net": net_name,
                        "Width": f"{lw:.4f} {unit}",
                        "Segment Length": f"{length:.4f} {unit}",
                        "_geom_type": "line",
                        "_geom": (xs, ys, lw),
                    })

        # Drill features carrying the same net
        for dr in self._parser.drills:
            dnet = str(dr.attributes.get("Net", "")).strip().upper()
            if dnet != net_key:
                continue

            if visible_only:
                # Respect current drill/backdrill visibility toggles.
                if dr.drill_type == "BACKDRILL":
                    span_key = f"BACKDRILL:{dr.start_layer}\u2192{dr.end_layer}"
                    var = self._backdrill_vars.get(span_key)
                    if var is not None and not var.get():
                        continue
                elif dr.drill_type in ("BLIND", "BURIED"):
                    var = self._drill_vars.get("BLIND")
                    if var is not None and not var.get():
                        continue
                elif dr.drill_type == "PLATED_SLOT":
                    var = self._drill_vars.get("PLATED_SLOT")
                    if var is not None and not var.get():
                        continue
                elif dr.drill_type == "NON_PLATED_SLOT":
                    var = self._drill_vars.get("NON_PLATED_SLOT")
                    if var is not None and not var.get():
                        continue
                else:
                    var_key = "PLATED" if dr.plating == "PLATED" else "NON_PLATED"
                    var = self._drill_vars.get(var_key)
                    if var is not None and not var.get():
                        continue

            span_text = ""
            if dr.start_layer or dr.end_layer:
                span_text = f"{dr.start_layer or '?'}\u2192{dr.end_layer or '?'}"

            if dr.outline_xs is not None:
                hits.append({
                    "type": "Drill",
                    "Net": net_name,
                    "Drill Type": dr.drill_type,
                    "Plating": dr.plating,
                    "Layer Span": span_text,
                    "_geom_type": "drill_slot",
                    "_geom": (dr.outline_xs, dr.outline_ys),
                })
            else:
                hits.append({
                    "type": "Drill",
                    "Net": net_name,
                    "Drill Type": dr.drill_type,
                    "Plating": dr.plating,
                    "Layer Span": span_text,
                    "Diameter": f"{dr.diameter:.4f} {unit}",
                    "_geom_type": "drill_circle",
                    "_geom": (dr.x, dr.y, dr.diameter / 2),
                })

        # Net Layers should reflect routing layers (trace-bearing layers) only.
        net_layers = sorted(trace_layers)
        net_layers_txt = ", ".join(net_layers) if net_layers else "—"
        for info in hits:
            info["Net Layers"] = net_layers_txt

        return hits

    def _collect_visible_net_hits(self, net_name: str):
        """Collect highlightable geometries for one net on currently visible layers."""
        return self._collect_net_hits(net_name, visible_only=True)

    def _collect_all_nets(self):
        """Return sorted net records as (net_name, feature_count, layer_csv)."""
        if self._parser is None:
            return []

        nets = {}

        def _touch(net_val, layer_name=""):
            net_name = str(net_val or "").strip()
            if not net_name:
                return
            # Exclude ground nets from the interactive list to avoid very large
            # highlight sets that can stall the UI.
            if _is_gnd_net({"Net": net_name}):
                return
            key = net_name.upper()
            rec = nets.setdefault(key, {
                "name": net_name,
                "count": 0,
                "layers": set(),
            })
            rec["count"] += 1
            if layer_name:
                rec["layers"].add(layer_name)

        def _layer_for_summary(meta, layer_name):
            # Layers in the Find Net table should represent routed copper only.
            # Pad-origin appearances (vias/pads) are counted as features but do
            # not make a layer eligible for the Layers CSV.
            if isinstance(meta, dict) and meta.get("_is_pad"):
                return ""
            return layer_name

        for name in self._parser.layer_order:
            ld = self._parser.layers.get(name)
            if ld is None:
                continue
            for _cx, _cy, _r, meta in ld.circles:
                _touch(meta.get("Net", ""), _layer_for_summary(meta, name))
            for _xs, _ys, meta in ld.polygons:
                _touch(meta.get("Net", ""), _layer_for_summary(meta, name))
            for _xs, _ys, _cuts, meta in ld.contours:
                _touch(meta.get("Net", ""), _layer_for_summary(meta, name))
            for _xs, _ys, _lw, meta in ld.lines:
                _touch(meta.get("Net", ""), _layer_for_summary(meta, name))

        for dr in self._parser.drills:
            # Drills are not tied to one layer row in the UI list.
            _touch(dr.attributes.get("Net", ""), "")

        out = []
        for rec in nets.values():
            layers = ", ".join(sorted(rec["layers"])) if rec["layers"] else ""
            out.append((rec["name"], rec["count"], layers))
        out.sort(key=lambda t: t[0].upper())
        return out

    def _highlight_net(self, net_name: str):
        """Highlight net features on currently visible layers/drill classes."""
        if self._parser is None:
            return
        net_name = (net_name or "").strip()
        if not net_name:
            return

        self._active_net_name = net_name
        self._active_net_visible_only = True
        hits = self._collect_visible_net_hits(net_name)
        self._highlight_features(hits)

        if hits:
            widget = self._canvas.get_tk_widget()
            sx = widget.winfo_rootx() + widget.winfo_width() // 2
            sy = widget.winfo_rooty() + 60
            self._show_feature_popup(hits, sx, sy)

    def _refresh_active_net_highlight(self):
        """Recompute and redraw active net highlight after visibility changes."""
        if not self._active_net_name:
            return
        if self._active_net_visible_only:
            net_hits = self._collect_visible_net_hits(self._active_net_name)
        else:
            net_hits = self._collect_net_hits(self._active_net_name, visible_only=False)
        self._highlight_features(net_hits, selected=getattr(self, "_selected_hits", None))

    def _clear_highlights(self, keep_active_net=False):
        """Remove all selection highlight artists from the axes."""
        for art in self._highlight_artists:
            try:
                art.remove()
            except Exception:
                pass
        self._highlight_artists.clear()
        if not keep_active_net:
            self._selected_hits = []
            self._active_net_name = ""
            self._active_net_visible_only = True
        self._canvas.draw_idle()

    def _highlight_features(self, hits, selected=None):
        """Draw outlines over each hit feature using the current highlight color.

        ``selected`` (optional) are the features directly under the click; they are
        drawn on top of ``hits`` in a contrasting color and thicker line so the
        clicked segment stands out within a highlighted net.
        """
        self._last_hits = hits
        self._selected_hits = selected or []
        self._clear_highlights(keep_active_net=True)
        if not hits and not self._selected_hits:
            return
        self._draw_highlight_hits(hits, self._highlight_color, 2.5)
        if self._selected_hits:
            sel_color = "#FF00FF" if self._highlight_color.upper() != "#FF00FF" else "#FFFF00"
            self._draw_highlight_hits(self._selected_hits, sel_color, 4.5)
        self._canvas.draw_idle()

    def _draw_highlight_hits(self, hits, HL_COLOR, HL_LW):
        """Add outline artists for ``hits`` (color / line width in display points)."""
        from matplotlib.path import Path as MplPath

        for info in hits:
            gt = info.get("_geom_type")
            g  = info.get("_geom")
            if gt is None or g is None:
                continue

            if gt == "circle":
                cx, cy, r = g
                ec = mc.EllipseCollection(
                    widths=[r * 2], heights=[r * 2], angles=0,
                    units="xy", offsets=[[cx, cy]],
                    offset_transform=self._ax.transData,
                    facecolors="none", edgecolors=HL_COLOR,
                    linewidths=HL_LW, zorder=10)
                self._ax.add_collection(ec)
                self._highlight_artists.append(ec)

            elif gt == "polygon":
                xs, ys = g
                pc = mc.PolyCollection([list(zip(xs, ys))],
                                       facecolors="none", edgecolors=HL_COLOR,
                                       linewidths=HL_LW, zorder=10)
                self._ax.add_collection(pc)
                self._highlight_artists.append(pc)

            elif gt == "contour":
                xs, ys, cuts = g
                verts = list(zip(xs, ys))
                codes = ([MplPath.MOVETO] +
                         [MplPath.LINETO] * (len(verts) - 2) +
                         [MplPath.CLOSEPOLY])
                for cxs, cys in cuts:
                    cv = list(zip(cxs, cys))
                    codes += ([MplPath.MOVETO] +
                              [MplPath.LINETO] * (len(cv) - 2) +
                              [MplPath.CLOSEPOLY])
                    verts += cv
                path = MplPath(verts, codes)
                patch = mpatches.PathPatch(path, facecolor="none",
                                           edgecolor=HL_COLOR, linewidth=HL_LW,
                                           zorder=10)
                self._ax.add_patch(patch)
                self._highlight_artists.append(patch)

            elif gt == "line":
                xs, ys, _lw = g
                lc = mc.LineCollection([list(zip(xs, ys))], colors=HL_COLOR,
                                       linewidths=HL_LW, capstyle="round",
                                       joinstyle="round", zorder=10)
                self._ax.add_collection(lc)
                self._highlight_artists.append(lc)

            elif gt == "drill_circle":
                x, y, r = g
                ec = mc.EllipseCollection(
                    widths=[r * 2], heights=[r * 2], angles=0,
                    units="xy", offsets=[[x, y]],
                    offset_transform=self._ax.transData,
                    facecolors="none", edgecolors=HL_COLOR,
                    linewidths=HL_LW, zorder=10)
                self._ax.add_collection(ec)
                self._highlight_artists.append(ec)

            elif gt == "drill_slot":
                xs, ys = g
                pc = mc.PolyCollection([list(zip(xs, ys))],
                                       facecolors="none", edgecolors=HL_COLOR,
                                       linewidths=HL_LW, zorder=10)
                self._ax.add_collection(pc)
                self._highlight_artists.append(pc)

            elif gt == "comp_outline":
                # g is a list of (xs, ys) tuples — one per outline segment
                for seg_xs, seg_ys in g:
                    lc = mc.LineCollection([list(zip(seg_xs, seg_ys))],
                                           colors=HL_COLOR, linewidths=HL_LW,
                                           capstyle="round", joinstyle="round",
                                           zorder=10)
                    self._ax.add_collection(lc)
                    self._highlight_artists.append(lc)

    def _on_click(self, event):
        """Left-click on the canvas: find and display all features under the cursor."""
        if self._parser is None:
            return
        if event.button != 1 or event.inaxes is None:
            return
        if str(self._toolbar.mode):   # pan or zoom tool is active — don't pick
            return
        # Convert 6-pixel radius to data-space tolerance for point/line hit test
        inv = self._ax.transData.inverted()
        p0 = inv.transform((0, 0))
        p1 = inv.transform((6, 0))
        tol = abs(p1[0] - p0[0])

        hits = self._find_features_at(event.xdata, event.ydata, tol)

        # Net-wide highlight: selecting any non-ground net feature highlights the
        # whole currently-visible net across layers.
        selected_net = ""
        for info in hits:
            net_val = str(info.get("Net", "")).strip()
            if net_val:
                selected_net = net_val
                break

        if selected_net and not _is_gnd_net({"Net": selected_net}):
            self._active_net_name = selected_net
            self._active_net_visible_only = True
            net_hits = self._collect_visible_net_hits(selected_net)
            # Whole net in the highlight color; clicked feature(s) in a contrasting color.
            selected = [h for h in hits
                        if str(h.get("Net", "")).strip() == selected_net]
            self._highlight_features(net_hits if net_hits else hits,
                                     selected=selected if net_hits else None)
        else:
            self._active_net_name = ""
            self._active_net_visible_only = True
            self._highlight_features(hits)

        if hits:
            widget = self._canvas.get_tk_widget()
            sx = widget.winfo_rootx() + int(event.x) + 14
            sy = widget.winfo_rooty() + int(widget.winfo_height() - event.y) + 14
            self._show_feature_popup(hits, sx, sy)

    def _find_features_at(self, xdata, ydata, tol):
        """Return a list of attribute-dicts for all visible features near (xdata, ydata)."""
        from matplotlib.path import Path
        hits = []
        unit = "in" if self._parser.units == "INCH" else "mm"

        # ── Drills ────────────────────────────────────────────────────────────
        for dr in self._parser.drills:
            # Determine visibility
            if dr.drill_type == "BACKDRILL":
                span_key = f"BACKDRILL:{dr.start_layer}\u2192{dr.end_layer}"
                var = self._backdrill_vars.get(span_key)
                if var is not None and not var.get():
                    continue
            elif dr.drill_type in ("BLIND", "BURIED"):
                var = self._drill_vars.get("BLIND")
                if var is not None and not var.get():
                    continue
            elif dr.drill_type == "PLATED_SLOT":
                var = self._drill_vars.get("PLATED_SLOT")
                if var is not None and not var.get():
                    continue
            elif dr.drill_type == "NON_PLATED_SLOT":
                var = self._drill_vars.get("NON_PLATED_SLOT")
                if var is not None and not var.get():
                    continue
            else:
                var_key = "PLATED" if dr.plating == "PLATED" else "NON_PLATED"
                var = self._drill_vars.get(var_key)
                if var is not None and not var.get():
                    continue

            # Hit test
            if dr.outline_xs is not None:
                hit = Path(list(zip(dr.outline_xs, dr.outline_ys))).contains_point(
                    (xdata, ydata))
            else:
                hit = math.hypot(xdata - dr.x, ydata - dr.y) <= max(dr.diameter / 2, tol)

            if hit:
                info = {
                    "type": "Drill",
                    "Plating": dr.plating,
                    "Drill Type": dr.drill_type,
                    "X": f"{dr.x:.4f} {unit}",
                    "Y": f"{dr.y:.4f} {unit}",
                    "Diameter": f"{dr.diameter:.4f} {unit}",
                }
                if dr.name:        info["Name"] = dr.name
                if dr.component_ref: info["Component"] = dr.component_ref
                if dr.pin_ref:     info["Pin"] = dr.pin_ref
                if dr.pad_usage:   info["Pad Usage"] = dr.pad_usage
                if dr.start_layer: info["Start Layer"] = dr.start_layer
                if dr.end_layer:   info["End Layer"] = dr.end_layer
                if dr.drill_type == "BACKDRILL" and dr.backdrill_depth:
                    info["Backdrill Depth"] = f"{dr.backdrill_depth:.4f} {unit}"
                for k, v in dr.attributes.items():
                    info[k] = v
                if dr.outline_xs is not None:
                    info["_geom_type"] = "drill_slot"
                    info["_geom"] = (dr.outline_xs, dr.outline_ys)
                else:
                    info["_geom_type"] = "drill_circle"
                    info["_geom"] = (dr.x, dr.y, dr.diameter / 2)
                hits.append(info)

        # ── Visible layers ────────────────────────────────────────────────────
        comp_hits_seen = set()   # prevent duplicate component entries per click
        for name in self._parser.layer_order:
            var = self._layer_vars.get(name)
            if var is None or not var.get():
                continue
            ld = self._parser.layers[name]
            is_profile_layer = (ld.layer_function == "PROFILE")
            show_neg_as_pos = (ld.polarity == "NEGATIVE" and self._show_negative_as_positive)

            def _hits_closed_outline(xs, ys):
                """Return True when click is near any edge of a closed polyline."""
                n = min(len(xs), len(ys))
                if n < 2:
                    return False
                for i in range(n):
                    j = (i + 1) % n
                    if _dist_to_segment(xdata, ydata, xs[i], ys[i], xs[j], ys[j]) <= tol:
                        return True
                return False

            def _meta_fields(meta):
                """Flatten meta dict into ordered display fields."""
                fields = {}
                if meta.get("Net"):       fields["Net"] = meta["Net"]
                if meta.get("Component"): fields["Component"] = meta["Component"]
                if meta.get("Pin"):       fields["Pin"] = meta["Pin"]
                if meta.get("Pin Title"): fields["Pin Title"] = meta["Pin Title"]
                if meta.get("Pad Usage"): fields["Pad Usage"] = meta["Pad Usage"]
                if meta.get("Geometry"):  fields["Geometry"] = meta["Geometry"]
                if meta.get("Test Point"): fields["Test Point"] = meta["Test Point"]
                if meta.get("Attributes"):
                    for k, v in meta["Attributes"].items():
                        fields[k] = v
                return fields

            # Circles
            for cx, cy, r, meta in ld.circles:
                if show_neg_as_pos and not bool(meta.get("_copper", False)):
                    continue
                if is_profile_layer:
                    hit_circle = abs(math.hypot(xdata - cx, ydata - cy) - r) <= tol
                else:
                    hit_circle = math.hypot(xdata - cx, ydata - cy) <= max(r, tol)
                if hit_circle:
                    info = {
                        "type": "Circle Pad",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                    }
                    info.update(_meta_fields(meta))
                    info["Center X"] = f"{cx:.4f} {unit}"
                    info["Center Y"] = f"{cy:.4f} {unit}"
                    info["Diameter"] = f"{2 * r:.4f} {unit}"
                    info["_geom_type"] = "circle"
                    info["_geom"] = (cx, cy, r)
                    hits.append(info)

            # Polygons
            for xs, ys, meta in ld.polygons:
                if show_neg_as_pos and not bool(meta.get("_copper", False)):
                    continue
                if is_profile_layer:
                    hit_poly = _hits_closed_outline(xs, ys)
                else:
                    hit_poly = Path(list(zip(xs, ys))).contains_point((xdata, ydata))
                if hit_poly:
                    xmin, xmax = min(xs), max(xs)
                    ymin, ymax = min(ys), max(ys)
                    info = {
                        "type": "Polygon",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                    }
                    info.update(_meta_fields(meta))
                    info["Width"]    = f"{xmax - xmin:.4f} {unit}"
                    info["Height"]   = f"{ymax - ymin:.4f} {unit}"
                    info["Center X"] = f"{(xmin + xmax) / 2:.4f} {unit}"
                    info["Center Y"] = f"{(ymin + ymax) / 2:.4f} {unit}"
                    info["_geom_type"] = "polygon"
                    info["_geom"] = (xs, ys)
                    hits.append(info)

            # Contours (outer polygon may have cutout holes)
            for xs, ys, _cuts, meta in ld.contours:
                if show_neg_as_pos and not is_profile_layer:
                    # Inverted negative display: pick only rendered copper regions.
                    # For non-copper negative contours, copper islands are encoded as cutouts.
                    if bool(meta.get("_copper", False)):
                        hit_contour = (Path(list(zip(xs, ys))).contains_point((xdata, ydata)) and
                                       not any(Path(list(zip(cxs, cys))).contains_point((xdata, ydata))
                                               for cxs, cys in _cuts))
                        island_geom = None
                    else:
                        island_geom = None
                        for cxs, cys in _cuts:
                            if Path(list(zip(cxs, cys))).contains_point((xdata, ydata)):
                                island_geom = (cxs, cys)
                                break
                        hit_contour = island_geom is not None
                else:
                    if is_profile_layer:
                        hit_contour = _hits_closed_outline(xs, ys)
                        if (not hit_contour) and _cuts:
                            hit_contour = any(_hits_closed_outline(cxs, cys)
                                              for cxs, cys in _cuts)
                    else:
                        # Hit only if inside outer polygon AND outside all cutouts
                        hit_contour = (Path(list(zip(xs, ys))).contains_point((xdata, ydata)) and
                                       not any(Path(list(zip(cxs, cys))).contains_point((xdata, ydata))
                                               for cxs, cys in _cuts))
                    island_geom = None

                if hit_contour:
                    xmin, xmax = min(xs), max(xs)
                    ymin, ymax = min(ys), max(ys)
                    info = {
                        "type": "Contour",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                    }
                    info.update(_meta_fields(meta))
                    info["Width"]    = f"{xmax - xmin:.4f} {unit}"
                    info["Height"]   = f"{ymax - ymin:.4f} {unit}"
                    info["Center X"] = f"{(xmin + xmax) / 2:.4f} {unit}"
                    info["Center Y"] = f"{(ymin + ymax) / 2:.4f} {unit}"
                    if island_geom is not None:
                        cxs, cys = island_geom
                        info["type"] = "Negative Copper Island"
                        info["Width"] = f"{max(cxs) - min(cxs):.4f} {unit}"
                        info["Height"] = f"{max(cys) - min(cys):.4f} {unit}"
                        info["Center X"] = f"{(min(cxs) + max(cxs)) * 0.5:.4f} {unit}"
                        info["Center Y"] = f"{(min(cys) + max(cys)) * 0.5:.4f} {unit}"
                        info.pop("Net", None)
                        info["_geom_type"] = "polygon"
                        info["_geom"] = (cxs, cys)
                    else:
                        info["_geom_type"] = "contour"
                        info["_geom"] = (xs, ys, _cuts)
                    hits.append(info)

            # Traces / polylines
            for xs, ys, lw, meta in ld.lines:
                if show_neg_as_pos and not bool(meta.get("_copper", False)):
                    continue
                hit_seg = False
                for i in range(len(xs) - 1):
                    if _dist_to_segment(xdata, ydata,
                                        xs[i], ys[i], xs[i + 1], ys[i + 1]) \
                            <= max(lw / 2, tol):
                        hit_seg = True
                        break
                if hit_seg:
                    # ── Component outline → rich Component entry ──────────────
                    if ld.layer_function == "COMP_OUTLINE":
                        ref_des = meta.get("Component", "")
                        if ref_des in comp_hits_seen:
                            continue
                        comp_hits_seen.add(ref_des)
                        cx_c     = meta.get("_cx", 0.0)
                        cy_c     = meta.get("_cy", 0.0)
                        rot      = meta.get("_rotation", 0.0)
                        mir      = meta.get("_mirror", False)
                        mt_raw   = meta.get("_mount_type", "").upper()
                        mt_disp  = {"THMT": "Through-Hole",
                                    "SMT":  "Surface Mount"}.get(mt_raw, mt_raw or "Unknown")
                        part     = meta.get("_part", "")
                        ns_attrs = meta.get("_ns_attrs", {})
                        info = {
                            "type":       "Component",
                            "Component":  ref_des,
                            "Package":    meta.get("Package", ""),
                            "Side":       meta.get("Side", ld.side),
                            "Mount Type": mt_disp,
                            "X":          f"{cx_c:.4f} {unit}",
                            "Y":          f"{cy_c:.4f} {unit}",
                            "Rotation":   f"{rot:.1f}\u00b0",
                        }
                        if mir:
                            info["Mirrored"] = "Yes"
                        if part:
                            info["Part"] = part
                        for k, v in ns_attrs.items():
                            if k and v:
                                info[k] = v
                        # Collect all outline segments for full-outline highlight
                        all_segs = [(oxs, oys) for oxs, oys, _, ometa in ld.lines
                                    if ometa.get("Component") == ref_des]
                        info["_geom_type"] = "comp_outline"
                        info["_geom"] = all_segs
                        hits.append(info)
                        continue

                    # ── Regular trace ─────────────────────────────────────────
                    length = sum(math.hypot(xs[j + 1] - xs[j], ys[j + 1] - ys[j])
                                 for j in range(len(xs) - 1))
                    info = {
                        "type": "Trace",
                        "Layer": name,
                        "Function": ld.layer_function,
                        "Side": ld.side,
                    }
                    info.update(_meta_fields(meta))
                    info["Width"]   = f"{lw:.4f} {unit}"
                    info["Segment Length"] = f"{length:.4f} {unit}"
                    info["Start X"] = f"{xs[0]:.4f} {unit}"
                    info["Start Y"] = f"{ys[0]:.4f} {unit}"
                    info["End X"]   = f"{xs[-1]:.4f} {unit}"
                    info["End Y"]   = f"{ys[-1]:.4f} {unit}"
                    info["_geom_type"] = "line"
                    info["_geom"] = (xs, ys, lw)
                    hits.append(info)

        # ── Post-process: collapse overlapping negative-island candidates ─────
        # Keep one representative island hit per layer for a single click.
        island_by_layer = collections.defaultdict(list)
        for idx, info in enumerate(hits):
            if info.get("type") != "Negative Copper Island":
                continue
            island_by_layer[str(info.get("Layer", ""))].append((idx, info))

        drop_idxs = set()
        for _layer, entries in island_by_layer.items():
            if len(entries) <= 1:
                continue

            def _rank(entry):
                _idx, inf = entry
                try:
                    area = float(inf.get("Width", "0").split()[0]) * float(inf.get("Height", "0").split()[0])
                except Exception:
                    area = float("inf")
                try:
                    icx = float(inf.get("Center X", "0").split()[0])
                    icy = float(inf.get("Center Y", "0").split()[0])
                except Exception:
                    icx, icy = xdata, ydata
                dclick = math.hypot(icx - xdata, icy - ydata)
                return (area, dclick)

            best_idx, _ = min(entries, key=_rank)
            for idx, _inf in entries:
                if idx != best_idx:
                    drop_idxs.add(idx)

        if drop_idxs:
            hits = [h for i, h in enumerate(hits) if i not in drop_idxs]

        # ── Post-process: compute total net length for trace hits ─────────────
        # For each trace hit that has a Net, sum all trace segments on all layers
        # that share that net name, and collect which layers contribute.
        nets_computed = {}  # net_name -> (total_length, [layer_names_with_contribution])
        for info in hits:
            if info.get("type") != "Trace":
                continue
            net_name = info.get("Net", "")
            if not net_name:
                continue
            if net_name not in nets_computed:
                total = 0.0
                net_layers = []
                for lname in self._parser.layer_order:
                    ld2 = self._parser.layers[lname]
                    layer_len = 0.0
                    for seg_xs, seg_ys, _lw, seg_meta in ld2.lines:
                        if seg_meta.get("Net") == net_name:
                            layer_len += sum(
                                math.hypot(seg_xs[j+1] - seg_xs[j],
                                           seg_ys[j+1] - seg_ys[j])
                                for j in range(len(seg_xs) - 1))
                    if layer_len > 0.0:
                        total += layer_len
                        net_layers.append(lname)
                nets_computed[net_name] = (total, net_layers)
            total, net_layers = nets_computed[net_name]
            info["Net Length"] = f"{total:.4f} {unit}"
            info["Net Layers"] = ", ".join(net_layers) if net_layers else "—"

        return hits

    def _show_feature_popup(self, hits, screen_x, screen_y):
        """Display (or update) the persistent feature info window."""
        type_colors = {
            "Drill":      "#FFFF00",
            "Circle Pad": "#00BFFF",
            "Polygon":    "#32CD32",
            "Contour":    "#32CD32",
            "Trace":      "#FF8C00",
            "Component":  "#00E5FF",
        }
        count = len(hits)

        # ── Create the window once ────────────────────────────────────────────
        if self._feature_popup is None or not self._feature_popup.winfo_exists():
            popup = tk.Toplevel(self)
            popup.configure(bg="#1E1E1E")
            popup.resizable(True, True)
            popup.transient(self)
            popup.attributes("-topmost", True)
            self._feature_popup = popup

            outer = tk.Frame(popup, bg="#1E1E1E")
            outer.pack(fill=tk.BOTH, expand=True)
            vsb = ttk.Scrollbar(outer, orient="vertical")
            vsb.pack(side=tk.RIGHT, fill=tk.Y)
            cc = tk.Canvas(outer, bg="#1E1E1E", highlightthickness=0,
                           yscrollcommand=vsb.set, width=330)
            cc.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            vsb.configure(command=cc.yview)
            inner = tk.Frame(cc, bg="#1E1E1E")
            cc.create_window((0, 0), window=inner, anchor="nw")
            inner.bind("<Configure>",
                       lambda e: cc.configure(scrollregion=cc.bbox("all")))
            cc.bind("<MouseWheel>",
                    lambda e: cc.yview_scroll(int(-1 * (e.delta / 120)), "units"))
            ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=4)

            btn_frame = tk.Frame(popup, bg="#1E1E1E")
            btn_frame.pack(pady=5)

            def _do_copy_all():
                hits_ref = getattr(popup, "_hits", [])
                lines = []
                for feat in hits_ref:
                    feat_type = feat.get("type", "Unknown")
                    lines.append(f"[{feat_type}]")
                    for key, val in feat.items():
                        if key == "type" or key.startswith("_"):
                            continue
                        lines.append(f"  {key}: {val}")
                    lines.append("")
                popup.clipboard_clear()
                popup.clipboard_append("\n".join(lines).strip())

            tk.Button(btn_frame, text="Copy All",
                      command=_do_copy_all,
                      bg="#446644", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                      activebackground="#66AA66").pack(side=tk.LEFT, padx=6)
            tk.Button(btn_frame, text="Close",
                      command=lambda: (self._clear_highlights(), popup.withdraw()),
                      bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                      activebackground="#6666AA").pack(side=tk.LEFT, padx=6)

            # Store references for content updates
            popup._cc = cc
            popup._inner = inner

            # First-time position
            popup.geometry(f"340x400+{screen_x}+{screen_y}")
        else:
            popup = self._feature_popup
            # Clear existing content
            for w in popup._inner.winfo_children():
                w.destroy()
            popup.deiconify()
            popup.lift()

        # ── Populate content ──────────────────────────────────────────────────
        popup.title(f"Feature Info  ({count} hit{'s' if count != 1 else ''})")
        popup._hits = hits   # kept for Copy All
        inner = popup._inner
        cc = popup._cc

        for i, feat in enumerate(hits):
            feat_type = feat.get("type", "Unknown")
            hdr_color = type_colors.get(feat_type, "#FFFFFF")
            if i > 0:
                tk.Frame(inner, bg="#3A3A3A", height=1).pack(fill=tk.X, padx=4, pady=(4, 0))
            hdr = tk.Frame(inner, bg="#2B2B2B")
            hdr.pack(fill=tk.X, padx=4, pady=(4, 1))
            ppfs = self._popup_font_size
            tk.Label(hdr, text=f"  {feat_type}", fg=hdr_color, bg="#2B2B2B",
                     font=("Arial", ppfs + 1, "bold"), anchor="w").pack(fill=tk.X, ipady=3)
            for key, val in feat.items():
                if key == "type" or key.startswith("_"):
                    continue
                row = tk.Frame(inner, bg="#1E1E1E")
                row.pack(fill=tk.X, padx=12)
                tk.Label(row, text=f"{key}:", fg="#888888", bg="#1E1E1E",
                         font=("Consolas", ppfs), width=16, anchor="w").pack(side=tk.LEFT)
                tk.Label(
                    row,
                    text=str(val),
                    fg="#DDDDDD",
                    bg="#1E1E1E",
                    font=("Consolas", ppfs),
                    anchor="w",
                    justify=tk.LEFT,
                    wraplength=520,
                ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Frame(inner, bg="#1E1E1E", height=4).pack()
        cc.yview_moveto(0)  # scroll back to top on each update

    # ── Component list / search ───────────────────────────────────────────────

    def _load_failure_data(self, path=None):
        """Load a tab- or comma-separated failure data file and store per ref-des counts."""
        if path is None:
            init_dir = self._last_dir or "."
            path = filedialog.askopenfilename(
                title="Load Failure Data",
                filetypes=[("Text/CSV files", "*.txt *.csv *.tsv"),
                           ("All files", "*.*")],
                initialdir=init_dir,
            )
        if not path:
            return

        try:
            with open(path, "r", newline="", encoding="utf-8-sig") as f:
                lines = f.readlines()
        except Exception as e:
            messagebox.showerror("Load Error", f"Could not read failure data file:\n{e}")
            return

        if not lines:
            return

        # Detect delimiter (tab preferred, else comma)
        first_line = lines[0].rstrip("\n\r")
        delimiter = "\t" if "\t" in first_line else ","

        # Skip header row when the second cell looks like a column name (ALL_CAPS+underscore)
        start = 0
        first_parts = first_line.split(delimiter)
        if len(first_parts) >= 2:
            col2 = first_parts[1].strip()
            if re.match(r'^[A-Z_]+$', col2):
                start = 1

        failure_data = {}   # ref_des -> {"count": int, "types": set}
        for raw_line in lines[start:]:
            line = raw_line.rstrip("\n\r")
            if not line:
                continue
            parts = line.split(delimiter)
            if len(parts) < 2:
                continue
            defect_type = parts[0].strip()
            ref_des     = parts[1].strip()
            if not ref_des or not defect_type:
                continue
            entry = failure_data.setdefault(ref_des, {"count": 0, "types": set()})
            entry["count"] += 1
            entry["types"].add(defect_type)

        self._failure_data = failure_data

        # Refresh the component list popup if it is already open
        if (self._comp_list_popup is not None and
                self._comp_list_popup.winfo_exists()):
            self._comp_list_popup.destroy()
            self._comp_list_popup = None
            self._show_component_list()

        # Update heatmap panel legend and re-render overlay
        self._update_heatmap_panel()
        self._render_failure_heatmap()

        n_refs    = len(failure_data)
        n_records = sum(v["count"] for v in failure_data.values())
        self._status.set(
            f"Failure data loaded: {n_records} record(s) across {n_refs} unique ref-des")

    def _update_heatmap_panel(self):
        """Reveal and populate the failure heatmap section in the left panel."""
        # Clear previous legend contents
        for w in self._heatmap_panel.winfo_children():
            w.destroy()

        # Pack the separator and panel the first time data arrives
        try:
            self._heatmap_sep.pack_info()
        except tk.TclError:
            self._heatmap_sep.pack(fill=tk.X, padx=4, pady=(8, 4))
            self._heatmap_panel.pack(fill=tk.X, padx=4, pady=(0, 8))

        pfs = self._panel_font_size

        # Header: title
        tk.Label(self._heatmap_panel, text="Failure Heatmap", fg="#FFFF88",
                 bg="#2B2B2B",
                 font=("Arial", pfs + 1, "bold")).pack(anchor="w", padx=(2, 0))

        # Top / Bottom toggle checkboxes
        cb_row = tk.Frame(self._heatmap_panel, bg="#2B2B2B")
        cb_row.pack(fill=tk.X, padx=2, pady=(1, 3))
        tk.Checkbutton(cb_row, text="Top", variable=self._heatmap_top_var,
                       command=self._toggle_heatmap,
                       fg="#CCCCCC", bg="#2B2B2B",
                       selectcolor="#444444", activebackground="#2B2B2B",
                       font=("Arial", pfs)).pack(side=tk.LEFT, padx=(0, 4))
        tk.Checkbutton(cb_row, text="Bottom", variable=self._heatmap_bot_var,
                       command=self._toggle_heatmap,
                       fg="#CCCCCC", bg="#2B2B2B",
                       selectcolor="#444444", activebackground="#2B2B2B",
                       font=("Arial", pfs)).pack(side=tk.LEFT)

        # Legend rows: checkbox + color swatch + shape name + count range
        # Each level gets its own BooleanVar for independent filtering.
        legend = [
            ("#44CC44",  "Circle",   "1 failure",  "1"),
            ("#9933CC",  "Triangle", "2 \u2013 5",      "2-5"),
            ("#CCBB00",  "Square",   "6 \u2013 10",     "6-10"),
            ("#FF77AA",  "Pentagon", "11 \u2013 20",    "11-20"),
            ("#00BBCC",  "Hexagon",  "21 \u2013 30",    "21-30"),
            ("#FF3333",  "Star",     "31+",         "31+"),
        ]
        self._heatmap_level_vars.clear()
        for color, shape, rng, lvl_key in legend:
            var = tk.BooleanVar(value=True)
            self._heatmap_level_vars[lvl_key] = var
            row = tk.Frame(self._heatmap_panel, bg="#2B2B2B")
            row.pack(fill=tk.X, pady=1)
            tk.Checkbutton(
                row, variable=var,
                command=self._toggle_heatmap_level,
                fg="#CCCCCC", bg="#2B2B2B",
                selectcolor="#444444", activebackground="#2B2B2B",
                font=("Arial", pfs),
            ).pack(side=tk.LEFT)
            tk.Label(row, text="  ", bg=color, width=2,
                     relief=tk.FLAT).pack(side=tk.LEFT, padx=(0, 4))
            tk.Label(row, text=f"{shape}: {rng}", fg="#AAAAAA", bg="#2B2B2B",
                     font=("Arial", pfs)).pack(side=tk.LEFT)

    def _apply_heatmap_visibility(self):
        """Recompute visibility for every heatmap artist based on top/bot + level vars."""
        show_top = self._heatmap_top_var.get()
        show_bot = self._heatmap_bot_var.get()
        for entry in self._heatmap_artists:
            artist, side, level_key = entry
            level_on = self._heatmap_level_vars.get(level_key, None)
            level_visible = level_on.get() if level_on is not None else True
            side_visible = show_top if side == "TOP" else show_bot
            artist.set_visible(side_visible and level_visible)
        self._canvas.draw_idle()

    def _toggle_heatmap(self):
        """Show or hide top/bottom heatmap artists without a full re-render."""
        self._apply_heatmap_visibility()

    def _toggle_heatmap_level(self):
        """Show or hide heatmap artists for one failure-count level."""
        self._apply_heatmap_visibility()

    def _get_comp_positions(self):
        """Return {ref_des: (cx, cy, side)} from component outline layer metadata."""
        positions = {}
        if self._parser is None:
            return positions
        for layer_name, side in (("__COMP_TOP__", "TOP"), ("__COMP_BOT__", "BOTTOM")):
            ld = self._parser.layers.get(layer_name)
            if ld is None:
                continue
            for line_data in ld.lines:
                if len(line_data) < 4:
                    continue
                meta = line_data[3]
                ref_des = meta.get("Component", "")
                cx = meta.get("_cx")
                cy = meta.get("_cy")
                if ref_des and cx is not None and cy is not None \
                        and ref_des not in positions:
                    positions[ref_des] = (cx, cy, side)
        return positions

    def _render_failure_heatmap(self):
        """Draw failure-count indicator shapes over the component positions."""
        # Remove any previous heatmap artists
        for artist, _side in self._heatmap_artists:
            try:
                artist.remove()
            except Exception:
                pass
        self._heatmap_artists.clear()

        if not self._failure_data or self._parser is None:
            return

        show_top = getattr(self, "_heatmap_top_var", None)
        show_bot = getattr(self, "_heatmap_bot_var", None)

        positions = self._get_comp_positions()
        if not positions:
            return

        R = 0.10      # circumradius in data units (inches) — all shapes equal
        ALPHA = 0.75  # 25% transparent

        def _star_pts(cx, cy, outer_r, inner_r, n_pts=5):
            """Vertices of an n-pointed star, first point at top."""
            pts = []
            for i in range(n_pts * 2):
                angle = math.pi / 2 + i * math.pi / n_pts
                r = outer_r if (i % 2 == 0) else inner_r
                pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
            return pts

        # Helper: map a failure count to its level key
        def _count_level(n):
            if n == 1:    return "1"
            if n <= 5:    return "2-5"
            if n <= 10:   return "6-10"
            if n <= 20:   return "11-20"
            if n <= 30:   return "21-30"
            return "31+"

        for ref_des, fail_info in self._failure_data.items():
            count = fail_info["count"]
            pos = positions.get(ref_des)
            if pos is None:
                continue
            cx, cy, side = pos
            level_key = _count_level(count)

            # Determine initial visibility from the Top/Bottom AND level checkboxes
            side_vis  = (show_top.get() if show_top else True) if side == "TOP" \
                        else (show_bot.get() if show_bot else True)
            lv        = self._heatmap_level_vars.get(level_key)
            level_vis = lv.get() if lv is not None else True
            visible   = side_vis and level_vis

            if count == 1:
                artist = Circle((cx, cy), R,
                                color="#44CC44", alpha=ALPHA, zorder=10,
                                visible=visible,
                                transform=self._ax.transData)
            elif count <= 5:
                artist = mpatches.RegularPolygon(
                    (cx, cy), numVertices=3, radius=R,
                    orientation=math.pi / 6,
                    color="#9933CC", alpha=ALPHA, zorder=10,
                    visible=visible,
                    transform=self._ax.transData)
            elif count <= 10:
                artist = mpatches.RegularPolygon(
                    (cx, cy), numVertices=4, radius=R,
                    orientation=math.pi / 4,
                    color="#CCBB00", alpha=ALPHA, zorder=10,
                    visible=visible,
                    transform=self._ax.transData)
            elif count <= 20:
                artist = mpatches.RegularPolygon(
                    (cx, cy), numVertices=5, radius=R,
                    orientation=math.pi / 2,
                    color="#FF77AA", alpha=ALPHA, zorder=10,
                    visible=visible,
                    transform=self._ax.transData)
            elif count <= 30:
                artist = mpatches.RegularPolygon(
                    (cx, cy), numVertices=6, radius=R,
                    orientation=0.0,
                    color="#00BBCC", alpha=ALPHA, zorder=10,
                    visible=visible,
                    transform=self._ax.transData)
            else:
                pts = _star_pts(cx, cy, R, R * 0.42)
                artist = mpatches.Polygon(
                    pts, closed=True,
                    color="#FF3333", alpha=ALPHA, zorder=10,
                    visible=visible,
                    transform=self._ax.transData)

            self._ax.add_patch(artist)
            self._heatmap_artists.append((artist, side, level_key))

        if self._heatmap_artists:
            self._canvas.draw_idle()

    def _show_net_list(self):
        """Open (or raise) a searchable net list window."""
        if self._parser is None:
            return

        net_data = self._collect_all_nets()
        if not net_data:
            messagebox.showinfo("Find Net", "No nets found in the loaded data.")
            return

        # Raise existing window if still open
        if self._net_list_popup is not None:
            try:
                if self._net_list_popup.winfo_exists():
                    self._net_list_popup.deiconify()
                    self._net_list_popup.lift()
                    return
            except Exception:
                pass

        popup = tk.Toplevel(self)
        popup.title("Find Net")
        popup.configure(bg="#1E1E1E")
        popup.resizable(True, True)
        popup.transient(self)
        self._net_list_popup = popup

        toolbar_frame = tk.Frame(popup, bg="#1E1E1E")
        toolbar_frame.pack(fill=tk.X, padx=8, pady=(8, 4))
        tk.Label(toolbar_frame, text="Filter:", fg="#AAAAAA", bg="#1E1E1E",
                 font=("Arial", 9)).pack(side=tk.LEFT)
        search_var = tk.StringVar()
        search_entry = tk.Entry(toolbar_frame, textvariable=search_var,
                                bg="#2B2B2B", fg="#FFFFFF",
                                insertbackground="#FFFFFF",
                                font=("Consolas", 9), relief=tk.FLAT,
                                highlightthickness=1, highlightcolor="#555577",
                                highlightbackground="#444444")
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        search_entry.focus_set()

        tree_frame = tk.Frame(popup, bg="#1E1E1E")
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        style = ttk.Style(popup)
        style.theme_use("default")
        style.configure("NetList.Treeview",
                        background="#2B2B2B", foreground="#CCCCCC",
                        fieldbackground="#2B2B2B", rowheight=22,
                        font=("Consolas", 9))
        style.configure("NetList.Treeview.Heading",
                        background="#3A3A3A", foreground="#88DDFF",
                        font=("Arial", 9, "bold"), relief="flat")
        style.map("NetList.Treeview",
                  background=[("selected", "#444466")],
                  foreground=[("selected", "#FFFFFF")])

        tree = ttk.Treeview(
            tree_frame,
            columns=("net", "features", "layers"),
            show="headings",
            style="NetList.Treeview",
            selectmode="browse",
        )
        tree.heading("net", text="Net")
        tree.heading("features", text="Features")
        tree.heading("layers", text="Layers")
        tree.column("net", width=220, anchor="w", stretch=True)
        tree.column("features", width=80, anchor="center", stretch=False)
        tree.column("layers", width=360, anchor="w", stretch=True)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tree.bind("<MouseWheel>",
                  lambda e: tree.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        count_var = tk.StringVar()
        tk.Label(popup, textvariable=count_var, fg="#CCCCCC", bg="#1E1E1E",
                 font=("Arial", 8)).pack(pady=(0, 2))

        def _populate(items):
            tree.delete(*tree.get_children())
            for net_name, feat_count, layer_txt in items:
                tree.insert("", tk.END, iid=net_name,
                            values=(net_name, feat_count, layer_txt))
            count_var.set(f"{len(items)} of {len(net_data)} net(s)")

        def _apply_filter(*_):
            q = search_var.get().strip().upper()
            if q:
                filtered = [row for row in net_data
                            if q in row[0].upper() or q in row[2].upper()]
            else:
                filtered = net_data
            _populate(filtered)

        def _on_select(_event=None):
            sel = tree.selection()
            if not sel:
                return
            self._highlight_net(sel[0])

        search_var.trace_add("write", _apply_filter)
        tree.bind("<<TreeviewSelect>>", _on_select)
        tree.bind("<Double-1>", _on_select)

        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=4)
        btn_frame = tk.Frame(popup, bg="#1E1E1E")
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="Clear Highlight",
                  command=self._clear_highlights,
                  bg="#444444", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#666666").pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Close",
                  command=lambda: (self._clear_highlights(), popup.withdraw()),
                  bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#6666AA").pack(side=tk.LEFT, padx=6)

        _populate(net_data)

        popup.update_idletasks()
        pw = max(popup.winfo_reqwidth(), 760)
        ph = min(max(popup.winfo_reqheight(), 360), 620)
        px = self.winfo_rootx() + self.winfo_width() - pw - 20
        py = self.winfo_rooty() + 60
        popup.geometry(f"{pw}x{ph}+{px}+{py}")

    def _show_component_list(self):
        """Open (or raise) a searchable component list window."""
        if self._parser is None:
            return

        # Collect unique components from __COMP_TOP__ and __COMP_BOT__
        # Tuple: (ref_des, side, fail_count, fail_types_str, meta)
        comp_data = []
        seen = set()
        for layer_name in ("__COMP_TOP__", "__COMP_BOT__"):
            ld = self._parser.layers.get(layer_name)
            if ld is None:
                continue
            for _xs, _ys, _lw, meta in ld.lines:
                ref_des = meta.get("Component", "")
                if ref_des and ref_des not in seen:
                    seen.add(ref_des)
                    fd = self._failure_data.get(ref_des)
                    fail_count = fd["count"] if fd else 0
                    fail_types = ", ".join(sorted(fd["types"])) if fd else ""
                    _mt = meta.get("_mount_type", "").upper()
                    if "THMT" in _mt and "SMT" not in _mt:
                        mtype = "TH"
                    elif "SMT" in _mt or "SMD" in _mt or "SURFACE" in _mt:
                        mtype = "SMD"
                    elif "THRU" in _mt or "THROUGH" in _mt:
                        mtype = "TH"
                    else:
                        mtype = ""
                    comp_data.append((ref_des, meta.get("Side", "?"),
                                      mtype, fail_count, fail_types, meta))

        if not comp_data:
            dtype = (self._parser.data_type or "UNKNOWN").upper()
            if dtype == "FABRICATION":
                msg = "No component data found.\nThis file is classified as FABRICATION."
            else:
                msg = "No component data found.\nLoad an assembly file to see components."
            messagebox.showinfo(
                "Find Component",
                msg)
            return

        comp_data.sort(key=lambda c: c[0].upper())

        # Raise existing window if still open
        if self._comp_list_popup is not None:
            try:
                if self._comp_list_popup.winfo_exists():
                    self._comp_list_popup.deiconify()
                    self._comp_list_popup.lift()
                    return
            except Exception:
                pass

        popup = tk.Toplevel(self)
        popup.title("Find Component")
        popup.configure(bg="#1E1E1E")
        popup.resizable(True, True)
        popup.transient(self)
        self._comp_list_popup = popup

        # ── Top toolbar: filter + Load Failures button ────────────────────────
        toolbar_frame = tk.Frame(popup, bg="#1E1E1E")
        toolbar_frame.pack(fill=tk.X, padx=8, pady=(8, 4))
        tk.Label(toolbar_frame, text="Filter:", fg="#AAAAAA", bg="#1E1E1E",
                 font=("Arial", 9)).pack(side=tk.LEFT)
        search_var = tk.StringVar()
        search_entry = tk.Entry(toolbar_frame, textvariable=search_var,
                                bg="#2B2B2B", fg="#FFFFFF",
                                insertbackground="#FFFFFF",
                                font=("Consolas", 9), relief=tk.FLAT,
                                highlightthickness=1, highlightcolor="#555577",
                                highlightbackground="#444444")
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 8))
        search_entry.focus_set()

        def _load_failures_and_refresh():
            self._load_failure_data()
            # Rebuild comp_data with updated failure counts and re-populate
            for i, (ref, side, mtype, _fc, _ft, meta) in enumerate(comp_data):
                fd = self._failure_data.get(ref)
                comp_data[i] = (
                    ref, side, mtype,
                    fd["count"] if fd else 0,
                    ", ".join(sorted(fd["types"])) if fd else "",
                    meta,
                )
            # Re-sort according to current sort state then re-filter
            _sort_by(sort_state["col"], toggle=False)

        tk.Button(toolbar_frame, text="Load Failures…",
                  command=_load_failures_and_refresh,
                  bg="#445544", fg="#FFFFFF", relief=tk.FLAT,
                  font=("Arial", 8, "bold"),
                  activebackground="#66AA66").pack(side=tk.LEFT)

        # ── Treeview ──────────────────────────────────────────────────────────
        tree_frame = tk.Frame(popup, bg="#1E1E1E")
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        style = ttk.Style(popup)
        style.theme_use("default")
        style.configure("CompList.Treeview",
                        background="#2B2B2B", foreground="#CCCCCC",
                        fieldbackground="#2B2B2B", rowheight=22,
                        font=("Consolas", 9))
        style.configure("CompList.Treeview.Heading",
                        background="#3A3A3A", foreground="#FFFF88",
                        font=("Arial", 9, "bold"), relief="flat")
        style.map("CompList.Treeview",
                  background=[("selected", "#444466")],
                  foreground=[("selected", "#FFFFFF")])

        tree = ttk.Treeview(tree_frame,
                            columns=("refdes", "side", "mtype", "failures", "types"),
                            show="headings", style="CompList.Treeview",
                            selectmode="browse")
        tree.tag_configure("failed", foreground="#FF8888")

        # Mutable sort state
        sort_state = {"col": "refdes", "rev": False}
        master_list = list(comp_data)

        def _sort_by(col, toggle=True):
            if not tree.winfo_exists():
                return
            if toggle:
                rev = sort_state["rev"] if sort_state["col"] == col else False
                sort_state["rev"] = not rev
            sort_state["col"] = col
            # Update heading indicators
            for c in ("refdes", "side", "mtype", "failures", "types"):
                base = {"refdes": "Ref Des", "side": "Side", "mtype": "Type",
                        "failures": "Failures", "types": "Failure Types"}[c]
                if c == sort_state["col"]:
                    arrow = " ▼" if sort_state["rev"] else " ▲"
                    tree.heading(c, text=base + arrow)
                else:
                    tree.heading(c, text=base)
            if col == "failures":
                master_list.sort(key=lambda c: c[3], reverse=sort_state["rev"])
            elif col == "types":
                master_list.sort(key=lambda c: c[4].upper(), reverse=sort_state["rev"])
            elif col == "mtype":
                master_list.sort(key=lambda c: c[2].upper(), reverse=sort_state["rev"])
            elif col == "side":
                master_list.sort(key=lambda c: c[1].upper(), reverse=sort_state["rev"])
            else:
                master_list.sort(key=lambda c: c[0].upper(), reverse=sort_state["rev"])
            _apply_filter()

        tree.heading("refdes",   text="Ref Des ▲",
                     command=lambda: _sort_by("refdes"))
        tree.heading("side",     text="Side",
                     command=lambda: _sort_by("side"))
        tree.heading("mtype",    text="Type",
                     command=lambda: _sort_by("mtype"))
        tree.heading("failures", text="Failures",
                     command=lambda: _sort_by("failures"))
        tree.heading("types",    text="Failure Types",
                     command=lambda: _sort_by("types"))
        tree.column("refdes",   width=120, anchor="w",      stretch=True)
        tree.column("side",     width=60,  anchor="center", stretch=False)
        tree.column("mtype",    width=50,  anchor="center", stretch=False)
        tree.column("failures", width=65,  anchor="center", stretch=False)
        tree.column("types",    width=240, anchor="w",      stretch=True)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tree.bind("<MouseWheel>",
                  lambda e: tree.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        # ── Count label ───────────────────────────────────────────────────────
        count_var = tk.StringVar()
        tk.Label(popup, textvariable=count_var, fg="#CCCCCC", bg="#1E1E1E",
                 font=("Arial", 8)).pack(pady=(0, 2))

        # ── Populate / filter helpers ─────────────────────────────────────────
        def _populate(items):
            tree.delete(*tree.get_children())
            for ref, side, mtype, fail_count, fail_types, _meta in items:
                fc_disp = str(fail_count) if fail_count else ""
                tag = ("failed",) if fail_count else ()
                tree.insert("", tk.END, iid=ref,
                            values=(ref, side, mtype, fc_disp, fail_types),
                            tags=tag)
            total_fail = sum(1 for c in items if c[3] > 0)
            shown = len(items)
            total = len(comp_data)
            extra = f", {total_fail} with failure(s)" if self._failure_data else ""
            count_var.set(f"{shown} of {total} component(s){extra}")

        def _apply_filter(*_):
            q = search_var.get().upper()
            if q:
                filtered = [c for c in master_list
                            if q in c[0].upper()       # ref_des
                            or q in c[1].upper()       # side
                            or q in c[2].upper()       # type (SMD/TH)
                            or q in c[4].upper()]      # failure types
            else:
                filtered = master_list
            _populate(filtered)

        search_var.trace_add("write", _apply_filter)

        # ── Selection → highlight ─────────────────────────────────────────────
        def _on_select(event):
            sel = tree.selection()
            if not sel:
                return
            self._highlight_component(sel[0])   # iid == ref_des

        tree.bind("<<TreeviewSelect>>", _on_select)

        # ── Buttons ───────────────────────────────────────────────────────────
        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=4)
        btn_frame = tk.Frame(popup, bg="#1E1E1E")
        btn_frame.pack(pady=5)
        tk.Button(btn_frame, text="Clear Highlight",
                  command=self._clear_highlights,
                  bg="#444444", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#666666").pack(side=tk.LEFT, padx=6)
        tk.Button(btn_frame, text="Close",
                  command=lambda: (self._clear_highlights(), popup.withdraw()),
                  bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 8),
                  activebackground="#6666AA").pack(side=tk.LEFT, padx=6)

        # ── Initial populate and position ─────────────────────────────────────
        _populate(master_list)

        popup.update_idletasks()
        pw = max(popup.winfo_reqwidth(), 540)
        ph = min(popup.winfo_reqheight(), 540)
        popup.geometry(f"{pw}x{ph}")
        # Position near the right edge of the main window
        px = self.winfo_rootx() + self.winfo_width() - pw - 20
        py = self.winfo_rooty() + 60
        popup.geometry(f"{pw}x{ph}+{px}+{py}")

    def _highlight_component(self, ref_des: str):
        """Make the component's layer visible and draw a highlight over its outline."""
        if self._parser is None:
            return
        self._active_net_name = ""
        self._active_net_visible_only = True
        unit = "in" if self._parser.units == "INCH" else "mm"
        for layer_name in ("__COMP_TOP__", "__COMP_BOT__"):
            ld = self._parser.layers.get(layer_name)
            if ld is None:
                continue

            # Collect all outline segments for this component
            segs = [(xs, ys) for xs, ys, _lw, meta in ld.lines
                    if meta.get("Component") == ref_des]
            if not segs:
                continue

            # Get metadata from first matching entry
            meta = next((m for _xs, _ys, _lw, m in ld.lines
                         if m.get("Component") == ref_des), {})

            # Make the layer visible if it is currently hidden
            if layer_name in self._layer_vars:
                if not self._layer_vars[layer_name].get():
                    self._layer_vars[layer_name].set(True)
                    for art in self._artists.get(layer_name, []):
                        art.set_visible(True)
                    # Sync Components group checkbox
                    if "Components" in self._grp_vars:
                        self._grp_vars["Components"].set(True)
                    self._canvas.draw_idle()

            # Build a hit-info dict matching the format used by _highlight_features
            cx_c     = meta.get("_cx", 0.0)
            cy_c     = meta.get("_cy", 0.0)
            rot      = meta.get("_rotation", 0.0)
            mir      = meta.get("_mirror", False)
            mt_raw   = meta.get("_mount_type", "").upper()
            mt_disp  = {"THMT": "Through-Hole",
                        "SMT":  "Surface Mount"}.get(mt_raw, mt_raw or "Unknown")
            part     = meta.get("_part", "")
            ns_attrs = meta.get("_ns_attrs", {})

            info = {
                "type":       "Component",
                "Component":  ref_des,
                "Package":    meta.get("Package", ""),
                "Side":       meta.get("Side", ld.side),
                "Mount Type": mt_disp,
                "X":          f"{cx_c:.4f} {unit}",
                "Y":          f"{cy_c:.4f} {unit}",
                "Rotation":   f"{rot:.1f}\u00b0",
            }
            if mir:
                info["Mirrored"] = "Yes"
            if part:
                info["Part"] = part
            for k, v in ns_attrs.items():
                if k and v:
                    info[k] = v
            info["_geom_type"] = "comp_outline"
            info["_geom"]      = segs

            self._highlight_features([info])
            self._pan_to_point_if_zoomed_in(cx_c, cy_c)

            # Show the feature info popup offset from the canvas centre
            widget = self._canvas.get_tk_widget()
            sx = widget.winfo_rootx() + widget.winfo_width() // 2
            sy = widget.winfo_rooty() + 60
            self._show_feature_popup([info], sx, sy)
            break   # found in this layer; stop

    def _show_board_info(self):
        """Display a popup window with a summary of PCB properties."""
        if self._parser is None:
            messagebox.showinfo("Board Info", "No file loaded.")
            return
        p = self._parser
        unit = "in" if p.units == "INCH" else "mm"

        # ── Identification fields ─────────────────────────────────────────────
        filename    = os.path.basename(p.filepath)
        ipc_rev     = p.ipc_revision or "Unknown"
        ipc_schema  = p.ipc_schema_hint or "Unknown"
        func_mode   = p.function_mode or "Unknown"
        data_type   = p.data_type or "Unknown"
        step_name   = p.step_ref_name or os.path.splitext(filename)[0]

        # ── Copper layers ─────────────────────────────────────────────────────
        copper_names = [n for n in p.layer_order
                if n in p.layers and
                _is_conductive_layer_func(p.layers[n].layer_function, include_plane=True)]
        n_copper = len(copper_names)

        # ── Board size (board-edge layer bounding box, fall back to bbox) ──
        ox_min = ox_max = oy_min = oy_max = None
        for name in p.layer_order:
            ld = p.layers.get(name)
            if ld is None or not _is_board_outline_layer_func(ld.layer_function):
                continue
            for item in ld.lines:
                xs, ys = item[0], item[1]
                if not xs:
                    continue
                mn, mx, mny, mxy = min(xs), max(xs), min(ys), max(ys)
                if ox_min is None:
                    ox_min, ox_max, oy_min, oy_max = mn, mx, mny, mxy
                else:
                    ox_min = min(ox_min, mn); ox_max = max(ox_max, mx)
                    oy_min = min(oy_min, mny); oy_max = max(oy_max, mxy)
            for item in ld.polygons:
                xs, ys = item[0], item[1]
                if not xs:
                    continue
                mn, mx, mny, mxy = min(xs), max(xs), min(ys), max(ys)
                if ox_min is None:
                    ox_min, ox_max, oy_min, oy_max = mn, mx, mny, mxy
                else:
                    ox_min = min(ox_min, mn); ox_max = max(ox_max, mx)
                    oy_min = min(oy_min, mny); oy_max = max(oy_max, mxy)
        if ox_min is None and p.bbox:
            ox_min, ox_max, oy_min, oy_max = p.bbox
        if ox_min is not None:
            w_board = ox_max - ox_min
            h_board = oy_max - oy_min
            size_str = f"{w_board:.4f} {unit}  ×  {h_board:.4f} {unit}"
        else:
            size_str = "Unknown"
        if p.datum_x is None or p.datum_y is None:
            datum_str = "Unknown"
        else:
            datum_str = f"X: {p.datum_x:.1f}, Y: {p.datum_y:.1f}"

        # ── Drills ────────────────────────────────────────────────────────────
        regular   = [d for d in p.drills if d.drill_type != "BACKDRILL"]
        backdrills = [d for d in p.drills if d.drill_type == "BACKDRILL"]

        n_thru_plated    = sum(1 for d in regular
                               if d.plating == "PLATED" and
                               d.drill_type not in ("PLATED_SLOT", "NON_PLATED_SLOT"))
        n_thru_nonplated = sum(1 for d in regular
                               if d.plating == "NON_PLATED" and
                               d.drill_type not in ("PLATED_SLOT", "NON_PLATED_SLOT"))
        n_plated_slot    = sum(1 for d in regular if d.drill_type == "PLATED_SLOT")
        n_noplated_slot  = sum(1 for d in regular if d.drill_type == "NON_PLATED_SLOT")

        def _is_via(dr):
            pu = (dr.pad_usage or "").strip().upper()
            if "VIA" in pu:
                return True
            plating_status = str(dr.attributes.get("Plating Status", "")).upper()
            if "VIA" in plating_status:
                return True
            # Fallback: infer via intent from common geometry naming conventions.
            geom = str(dr.attributes.get("Geometry", "")).upper()
            return "VIA" in geom or geom.startswith(("TPV", "NPV", "VIP"))

        def _is_vip_via(dr):
            # VIP via definition from IPC export conventions:
            # Set padUsage="VIA" and geometry name starts with VIP or TVIP.
            if str(dr.attributes.get("VIP Via", "")).strip().upper() == "YES":
                return True
            pu = (dr.pad_usage or "").strip().upper()
            if pu != "VIA":
                return False
            geom = str(dr.attributes.get("Geometry", "")).strip().upper()
            return geom.startswith("VIP") or geom.startswith("TVIP")

        via_regular = [d for d in regular if _is_via(d)]
        n_blind_via = sum(1 for d in via_regular if d.drill_type == "BLIND" and d.plating == "PLATED")
        n_buried_via = sum(1 for d in via_regular if d.drill_type == "BURIED" and d.plating == "PLATED")
        n_vip_via = sum(1 for d in regular if d.plating == "PLATED" and _is_vip_via(d))

        drill_by_size = collections.Counter(round(d.diameter, 4) for d in regular)
        drill_by_size_sorted = sorted(drill_by_size.items())

        bd_by_span = collections.Counter()
        for d in backdrills:
            span = (f"{d.start_layer} \u2192 {d.end_layer}"
                    if (d.start_layer or d.end_layer) else "Unknown span")
            bd_by_span[span] += 1
        bd_span_sorted = sorted(
            bd_by_span.items(),
            key=lambda kv: _span_sort_key(
                "BACKDRILL:" + kv[0].replace(" \u2192 ", "\u2192")))

        # ── Components ────────────────────────────────────────────────────────
        comp_top_smd = set()
        comp_top_th  = set()
        comp_top_oth = set()
        comp_bot_smd = set()
        comp_bot_th  = set()
        comp_bot_oth = set()
        ref_side     = {}   # ref_des -> "TOP" or "BOTTOM" (for TH pad attribution)
        comp_top_ld = p.layers.get("__COMP_TOP__")
        comp_bot_ld = p.layers.get("__COMP_BOT__")

        def _mount_class(mt):
            u = (mt or "").upper()
            # IPC-2581 mountType values: "SMT" = surface mount, "THMT" = through-hole mount.
            # "SMTHMT" (mixed) is treated as SMD — same rule used in the solderable-pads block.
            if "THMT" in u and "SMT" not in u:
                return "TH"
            if "SMT" in u or "SMD" in u or "SURFACE" in u:
                return "SMD"
            if "THRU" in u or "THROUGH" in u or u == "TH":
                return "TH"
            return "OTHER"

        if comp_top_ld:
            for item in comp_top_ld.lines:
                meta = item[3] if len(item) > 3 else {}
                ref = meta.get("Component", "") if isinstance(meta, dict) else ""
                if not ref:
                    continue
                ref_side[ref] = "TOP"
                mc = _mount_class(meta.get("_mount_type", ""))
                if mc == "SMD":   comp_top_smd.add(ref)
                elif mc == "TH":  comp_top_th.add(ref)
                else:             comp_top_oth.add(ref)
        if comp_bot_ld:
            for item in comp_bot_ld.lines:
                meta = item[3] if len(item) > 3 else {}
                ref = meta.get("Component", "") if isinstance(meta, dict) else ""
                if not ref:
                    continue
                ref_side[ref] = "BOTTOM"
                mc = _mount_class(meta.get("_mount_type", ""))
                if mc == "SMD":   comp_bot_smd.add(ref)
                elif mc == "TH":  comp_bot_th.add(ref)
                else:             comp_bot_oth.add(ref)

        n_comp_top_smd = len(comp_top_smd)
        n_comp_top_th  = len(comp_top_th)
        n_comp_top_oth = len(comp_top_oth)
        n_comp_bot_smd = len(comp_bot_smd)
        n_comp_bot_th  = len(comp_bot_th)
        n_comp_bot_oth = len(comp_bot_oth)
        n_comp_top     = n_comp_top_smd + n_comp_top_th + n_comp_top_oth
        n_comp_bot     = n_comp_bot_smd + n_comp_bot_th + n_comp_bot_oth
        n_comp_total   = n_comp_top + n_comp_bot

        # ── Solderable pads ────────────────────────────────────────────────────
        # Count solderable pads using package pin counts from component placements.
        # Exclusion rules (packageRef checked case-insensitively):
        #   Prefix MTG, FID, TH, TPV, TPT, RVC  → mounting / fiducial / test hardware
        #   Prefix PFSHLD                         → press-fit shield (not soldered)
        #   Contains "label"                       → label / silkscreen artwork
        #   NonstandardAttribute dfa_class=no-pop  → do-not-populate
        _EXCL_PKG_PREFIXES = ("MTG", "FID", "TH", "TPV", "TPT", "RVC", "PFSHLD")
        paste_top  = 0   # SMD pads on top side
        paste_bot  = 0   # SMD pads on bottom side
        th_pad_top = 0   # TH pads on top-mounted components
        th_pad_bot = 0   # TH pads on bottom-mounted components
        th_pad_unk = 0   # TH pads with unknown placement side
        _seen_comps: set = set()

        for ld_name, default_side in (("__COMP_TOP__", "TOP"), ("__COMP_BOT__", "BOTTOM")):
            ld = p.layers.get(ld_name)
            if ld is None:
                continue
            for item in ld.lines:
                meta = item[3] if len(item) > 3 else {}
                if not isinstance(meta, dict):
                    continue
                ref_des = meta.get("Component", "")
                if not ref_des or ref_des in _seen_comps:
                    continue
                _seen_comps.add(ref_des)

                pkg_ref = meta.get("Package", "")
                pkg_up  = pkg_ref.upper()
                # Filter: excluded package prefixes
                if any(pkg_up.startswith(pref) for pref in _EXCL_PKG_PREFIXES):
                    continue
                # Filter: "label" anywhere in package name
                if "label" in pkg_ref.lower():
                    continue
                # Filter: dfa_class == "no-pop" (case-insensitive key lookup)
                ns_attrs = meta.get("_ns_attrs", {})
                dfa = ns_attrs.get("dfa_class", ns_attrs.get("DFA_CLASS", "")).lower()
                if dfa == "no-pop":
                    continue

                n_pins = p._pkg_pin_counts.get(pkg_ref, 0)
                if n_pins == 0:
                    continue

                mount     = meta.get("_mount_type", "").upper()
                comp_side = meta.get("Side", default_side)
                # THMT (through-hole only) → TH buckets; SMT and SMTHMT → SMD buckets
                if "THMT" in mount and "SMT" not in mount:
                    if comp_side == "TOP":
                        th_pad_top += n_pins
                    elif comp_side == "BOTTOM":
                        th_pad_bot += n_pins
                    else:
                        th_pad_unk += n_pins
                else:
                    if comp_side == "BOTTOM":
                        paste_bot += n_pins
                    else:
                        paste_top += n_pins

        total_pads = paste_top + paste_bot + th_pad_top + th_pad_bot + th_pad_unk

        # ── Test points ───────────────────────────────────────────────────────
        # Count only top/bottom conductor/plane layer features tagged as test points.
        # Through-hole vias are therefore counted only on the side pad(s) marked as test point.
        tp_top, tp_bot = self._count_testpoints_by_side()
        n_tp = tp_top + tp_bot

        # ── Build popup window ────────────────────────────────────────────────
        popup = tk.Toplevel(self)
        popup.title("Board Info")
        popup.configure(bg="#1E1E1E")
        popup.resizable(True, True)
        popup.transient(self)

        tk.Label(popup, text=f"Board Info  —  {step_name}",
                 fg="#FFFFFF", bg="#1E1E1E",
                 font=("Arial", 10, "bold")).pack(padx=12, pady=(10, 4))
        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=8, pady=2)

        outer = tk.Frame(popup, bg="#1E1E1E")
        outer.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        vsb = ttk.Scrollbar(outer, orient="vertical")
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        cc = tk.Canvas(outer, bg="#1E1E1E", highlightthickness=0,
                       yscrollcommand=vsb.set, width=430, height=480)
        cc.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.configure(command=cc.yview)
        inner = tk.Frame(cc, bg="#1E1E1E")
        cc.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cc.configure(scrollregion=cc.bbox("all")))
        cc.bind("<MouseWheel>",
                lambda e: cc.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        C_HDR  = "#FFFF88"
        C_KEY  = "#AAAAAA"
        C_VAL  = "#FFFFFF"
        C_SUB  = "#88BBFF"
        BG     = "#1E1E1E"
        F_HDR  = ("Arial", 9, "bold")
        F_NORM = ("Arial", 9)
        F_SUB  = ("Arial", 8)

        # Accumulated plain-text for clipboard copy
        info_lines: list = []

        def _section(text):
            info_lines.append(f"\n{text}")
            info_lines.append("-" * len(text))
            f = tk.Frame(inner, bg=BG)
            f.pack(fill=tk.X, padx=4, pady=(8, 1))
            tk.Label(f, text=text, fg=C_HDR, bg=BG, font=F_HDR).pack(anchor="w")
            tk.Frame(inner, bg="#333333", height=1).pack(fill=tk.X, padx=4)

        def _row(key, val, indent=0):
            info_lines.append(f"  {key:<32} {val}")
            f = tk.Frame(inner, bg=BG)
            f.pack(fill=tk.X, padx=(4 + indent, 4), pady=0)
            tk.Label(f, text=key, fg=C_KEY, bg=BG, font=F_NORM,
                     width=30, anchor="w").pack(side=tk.LEFT)
            tk.Label(f, text=str(val), fg=C_VAL, bg=BG, font=F_NORM,
                     anchor="w").pack(side=tk.LEFT)

        def _sub(label, val=""):
            if val != "":
                info_lines.append(f"    {label:<30} {val}")
            else:
                info_lines.append(f"    {label}")
            f = tk.Frame(inner, bg=BG)
            f.pack(fill=tk.X, padx=(20, 4), pady=0)
            tk.Label(f, text=label, fg=C_SUB, bg=BG, font=F_SUB,
                     width=32, anchor="w").pack(side=tk.LEFT)
            if val != "":
                tk.Label(f, text=str(val), fg=C_VAL, bg=BG, font=F_SUB,
                         anchor="w").pack(side=tk.LEFT)

        # ── Identification ────────────────────────────────────────────────────
        _section("Identification")
        _row("Filename:", filename)
        _row("IPC-2581 Revision:", ipc_rev)
        _row("Schema Hint:", ipc_schema)
        _row("FunctionMode:", func_mode)
        _row("Data Type:", data_type)
        _row("Step Name:", step_name)

        # ── Physical ──────────────────────────────────────────────────────────
        _section("Physical")
        _row("Copper Layers:", n_copper)
        _row("Board Size:", size_str)
        _row("Datum:", datum_str)

        # ── Drill Holes ───────────────────────────────────────────────────────
        _section(f"Drill Holes  ({len(regular)} total)")
        _row("Plated Through-Hole:", n_thru_plated)
        _row("Non-Plated Through-Hole:", n_thru_nonplated)
        _row("Plated Slots:", n_plated_slot)
        _row("Non-Plated Slots:", n_noplated_slot)
        _row("Blind Vias (plated):", n_blind_via)
        _row("Buried Vias (plated):", n_buried_via)
        _row("VIP Vias (VIP/TVIP):", n_vip_via)
        if drill_by_size_sorted:
            _row("By Size:", "")
            for diam, cnt in drill_by_size_sorted:
                _sub(f"{diam:.4f} {unit}:", cnt)

        # ── Backdrills ────────────────────────────────────────────────────────
        _section(f"Backdrills  ({len(backdrills)} total)")
        if bd_span_sorted:
            for span, cnt in bd_span_sorted:
                _sub(f"{span}:", cnt)
        else:
            _sub("None")

        # ── Components ────────────────────────────────────────────────────────
        if n_comp_total > 0:
            _section(f"Components  ({n_comp_total} total)")
            _row("Top Side:", n_comp_top)
            if n_comp_top_smd: _sub("SMD:", n_comp_top_smd)
            if n_comp_top_th:  _sub("Through-Hole:", n_comp_top_th)
            if n_comp_top_oth: _sub("Other/Unknown:", n_comp_top_oth)
            _row("Bottom Side:", n_comp_bot)
            if n_comp_bot_smd: _sub("SMD:", n_comp_bot_smd)
            if n_comp_bot_th:  _sub("Through-Hole:", n_comp_bot_th)
            if n_comp_bot_oth: _sub("Other/Unknown:", n_comp_bot_oth)
        else:
            _section("Components")
            _sub("None detected  (load an assembly file to see components)")

        # ── Solderable Pads ───────────────────────────────────────────────────
        _section(f"Solderable Pads  ({total_pads} total)")
        _sub("Based on component package pins, not solder paste layers")
        if total_pads > 0:
            _row("Top Side:", paste_top + th_pad_top)
            if paste_top:  _sub("SMD:", paste_top)
            if th_pad_top: _sub("Through-Hole:", th_pad_top)
            _row("Bottom Side:", paste_bot + th_pad_bot)
            if paste_bot:  _sub("SMD:", paste_bot)
            if th_pad_bot: _sub("Through-Hole:", th_pad_bot)
            if th_pad_unk: _row("TH (unassigned side):", th_pad_unk)
        else:
            _sub("None  (no component data in this file)")

        # ── Test Points ───────────────────────────────────────────────────────
        _section(f"Test Points  ({n_tp} total)")
        if n_tp > 0:
            if tp_top: _row("Top Side:", tp_top)
            if tp_bot: _row("Bottom Side:", tp_bot)
        else:
            _sub("None detected")

        ttk.Separator(popup, orient="horizontal").pack(fill=tk.X, padx=8, pady=(4, 0))

        btn_row = tk.Frame(popup, bg="#1E1E1E")
        btn_row.pack(pady=6)

        def _copy_to_clipboard():
            text = f"Board Info — {step_name}\n" + "\n".join(info_lines)
            popup.clipboard_clear()
            popup.clipboard_append(text)

        tk.Button(btn_row, text="Copy to Clipboard", command=_copy_to_clipboard,
                  bg="#445544", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 9),
                  activebackground="#66AA66").pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(btn_row, text="Close", command=popup.destroy,
                  bg="#444466", fg="#FFFFFF", relief=tk.FLAT, font=("Arial", 9),
                  activebackground="#6666AA").pack(side=tk.LEFT)

        # Bind mouse wheel to every widget inside the scrollable area so scrolling
        # works regardless of which child label the cursor is hovering over.
        def _bind_scroll(w):
            w.bind("<MouseWheel>",
                   lambda e: cc.yview_scroll(int(-1 * (e.delta / 120)), "units"))
            for child in w.winfo_children():
                _bind_scroll(child)
        _bind_scroll(inner)

        popup.update_idletasks()
        pw = min(max(popup.winfo_reqwidth(), 460), 580)
        ph = min(popup.winfo_reqheight() + 10, 620)
        px = self.winfo_rootx() + (self.winfo_width()  - pw) // 2
        py = self.winfo_rooty() + (self.winfo_height() - ph) // 2
        popup.geometry(f"{pw}x{ph}+{px}+{py}")

    def _on_scroll(self, event):
        if event.inaxes is None:
            return
        factor = 0.8 if event.button == "up" else 1.25
        ax = self._ax
        cx, cy = event.xdata, event.ydata
        xlim = ax.get_xlim()
        ylim = ax.get_ylim()
        new_xlim = [cx + (x - cx) * factor for x in xlim]
        new_ylim = [cy + (y - cy) * factor for y in ylim]
        ax.set_xlim(new_xlim)
        ax.set_ylim(new_ylim)
        self._canvas.draw_idle()

    def _on_arrow_pan(self, event, direction):
        """Pan view by 25% of the current viewport using arrow keys."""
        # Requirement: arrow-key panning is disabled while toolbar pan mode is active.
        if "pan" in str(self._toolbar.mode).lower():
            return
        if self._parser is None:
            return "break"

        x0, x1 = self._ax.get_xlim()
        y0, y1 = self._ax.get_ylim()
        dx = (x1 - x0) * 0.25
        dy = (y1 - y0) * 0.25

        if direction == "left":
            x0 -= dx; x1 -= dx
        elif direction == "right":
            x0 += dx; x1 += dx
        elif direction == "up":
            y0 += dy; y1 += dy
        elif direction == "down":
            y0 -= dy; y1 -= dy
        else:
            return

        self._ax.set_xlim(x0, x1)
        self._ax.set_ylim(y0, y1)
        self._canvas.draw_idle()
        return "break"


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    _enable_windows_dpi_awareness()
    app = See2581App()
    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    sys.exit(0)
