# -*- coding: utf-8 -*-
"""
Universal Search Bar — QGIS Plugin  v2.2
Qt5 (QGIS 3.x) + Qt6 (QGIS 4.x) compatible.
Fast fuzzy + synonym search across all menus, tools and processing algorithms.
"""

import os, re
from qgis.PyQt.QtWidgets import (
    QAction, QWidget, QHBoxLayout, QVBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QFrame,
    QApplication, QAbstractItemView, QSizePolicy, QToolBar
)
from qgis.PyQt.QtCore import Qt, QSize, QTimer, QEvent, QPoint, pyqtSignal, QT_VERSION_STR
from qgis.PyQt.QtGui import QFont, QColor, QIcon, QPalette
from qgis.core import QgsApplication, QgsMessageLog, Qgis


# ═══════════════════════════════════════════════════════════════════════════════
#  Qt5 / Qt6 ENUM COMPATIBILITY
#  Qt6 (PyQt6) uses scoped enums everywhere.  Qt5 (PyQt5) uses flat enums.
#  QGIS 3.x ships Qt5; QGIS 4.x will ship Qt6.
#  We resolve all enum values once here so the rest of the code is version-agnostic.
# ═══════════════════════════════════════════════════════════════════════════════
_QT6 = int(QT_VERSION_STR.split('.')[0]) >= 6

try:
    # ── Qt6 scoped enums ────────────────────────────────────────────────────
    _AlignCenter   = Qt.AlignmentFlag.AlignCenter
    _WinTool       = Qt.WindowType.Tool
    _WinFrameless  = Qt.WindowType.FramelessWindowHint
    _WinOnTop      = Qt.WindowType.WindowStaysOnTopHint
    _WA_NoActivate = Qt.WidgetAttribute.WA_ShowWithoutActivating
    _ToolBarTop    = Qt.ToolBarArea.TopToolBarArea
    _UserRole      = Qt.ItemDataRole.UserRole
    _KeyDown       = Qt.Key.Key_Down
    _KeyUp         = Qt.Key.Key_Up
    _KeyEsc        = Qt.Key.Key_Escape
    _KeyReturn     = Qt.Key.Key_Return
    _KeyEnter      = Qt.Key.Key_Enter
    _ScrollOff     = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    _SelectSingle  = QAbstractItemView.SelectionMode.SingleSelection
    _EvKeyPress    = QEvent.Type.KeyPress
    _EvMousePress  = QEvent.Type.MouseButtonPress
    _EvPalette     = QEvent.Type.PaletteChange
    _PalWindow     = QPalette.ColorRole.Window
    _SPExpanding   = QSizePolicy.Policy.Expanding
    _SPPreferred   = QSizePolicy.Policy.Preferred
except AttributeError:
    # ── Qt5 flat enums ──────────────────────────────────────────────────────
    _AlignCenter   = Qt.AlignCenter
    _WinTool       = Qt.Tool
    _WinFrameless  = Qt.FramelessWindowHint
    _WinOnTop      = Qt.WindowStaysOnTopHint
    _WA_NoActivate = Qt.WA_ShowWithoutActivating
    _ToolBarTop    = Qt.TopToolBarArea
    _UserRole      = Qt.UserRole
    _KeyDown       = Qt.Key_Down
    _KeyUp         = Qt.Key_Up
    _KeyEsc        = Qt.Key_Escape
    _KeyReturn     = Qt.Key_Return
    _KeyEnter      = Qt.Key_Enter
    _ScrollOff     = Qt.ScrollBarAlwaysOff
    _SelectSingle  = QAbstractItemView.SingleSelection
    _EvKeyPress    = QEvent.KeyPress
    _EvMousePress  = QEvent.MouseButtonPress
    _EvPalette     = QEvent.PaletteChange
    _PalWindow     = QPalette.Window
    _SPExpanding   = QSizePolicy.Expanding
    _SPPreferred   = QSizePolicy.Preferred

# globalPos() removed in Qt6 — helper that works on both
def _global_pos(event):
    try:
        return event.globalPosition().toPoint()   # Qt6
    except AttributeError:
        return event.globalPos()                  # Qt5


# ═══════════════════════════════════════════════════════════════════════════════
#  DARK / LIGHT THEME DETECTION
# ═══════════════════════════════════════════════════════════════════════════════
def _is_dark() -> bool:
    return QApplication.palette().color(_PalWindow).lightness() < 128


def _theme_colors() -> dict:
    if _is_dark():
        return dict(
            bg          = "#2b2b2b",
            bg_alt      = "#323232",
            border      = "#555555",
            border_focus= "#6ea6ff",
            text        = "#e8e8e8",
            text_dim    = "#888888",
            text_input  = "#e8e8e8",
            selected_bg = "#2d4a72",
            hover_bg    = "#383838",
            status_bg   = "#2b2b2b",
            status_bdr  = "#444444",
            badge_menu  = "#7aafff",
            badge_proc  = "#ff9966",
            badge_tool  = "#66cc88",
        )
    return dict(
        bg          = "#ffffff",
        bg_alt      = "#f9fafb",
        border      = "#d1d5db",
        border_focus= "#3b82f6",
        text        = "#111827",
        text_dim    = "#9ca3af",
        text_input  = "#374151",
        selected_bg = "#eff6ff",
        hover_bg    = "#f9fafb",
        status_bg   = "#f9fafb",
        status_bdr  = "#e5e7eb",
        badge_menu  = "#1a56db",
        badge_proc  = "#c2410c",
        badge_tool  = "#166534",
    )


def _bar_style(c: dict) -> str:
    return f"""
QWidget#barWidget {{ background: transparent; }}
QLineEdit#searchLine {{
    background-color: {c['bg']};
    color: {c['text_input']};
    border: 1.5px solid {c['border']};
    border-radius: 7px;
    padding: 3px 8px 3px 8px;
    font-size: 12px;
    font-family: 'Segoe UI', 'Inter', Arial, sans-serif;
    selection-background-color: {c['selected_bg']};
    selection-color: {c['text']};
}}
QLineEdit#searchLine:focus {{ border-color: {c['border_focus']}; }}
QLineEdit#searchLine:hover {{ border-color: {c['text_dim']}; }}
"""


def _drop_style(c: dict) -> str:
    return f"""
QFrame#dropFrame {{
    background-color: {c['bg']};
    border: 1.5px solid {c['border']};
    border-top: none;
    border-radius: 0 0 8px 8px;
}}
QListWidget#dropList {{
    background-color: {c['bg']};
    color: {c['text']};
    border: none;
    outline: none;
    font-size: 13px;
    font-family: 'Segoe UI', 'Inter', Arial, sans-serif;
}}
QListWidget#dropList::item {{
    padding: 0;
    margin: 1px 4px;
    border-radius: 6px;
}}
QListWidget#dropList::item:selected {{ background-color: {c['selected_bg']}; }}
QListWidget#dropList::item:hover    {{ background-color: {c['hover_bg']}; }}
QLabel#statusBar {{
    font-size: 10px;
    color: {c['text_dim']};
    padding: 3px 10px 4px;
    background: {c['status_bg']};
    border-top: 1px solid {c['status_bdr']};
    border-radius: 0 0 8px 8px;
    font-family: 'Segoe UI', Arial, sans-serif;
}}
"""


# ═══════════════════════════════════════════════════════════════════════════════
#  ALIAS / SYNONYM TABLE
# ═══════════════════════════════════════════════════════════════════════════════
ALIASES: dict = {
    # Measurement
    "ruler":              ["measure line", "measure"],
    "tape":               ["measure line"],
    "tape measure":       ["measure line"],
    "distance":           ["measure line", "measure"],
    "length":             ["measure line", "geometry attributes"],
    "how long":           ["measure line"],
    "how far":            ["measure line"],
    "measure":            ["measure line", "measure area"],
    "area":               ["measure area", "geometry attributes", "field calculator"],
    "how big":            ["measure area"],
    "surface":            ["measure area"],
    "size":               ["measure area"],
    "perimeter":          ["geometry attributes", "measure"],
    "circumference":      ["measure line", "geometry attributes"],
    # Navigation
    "pan":                ["pan map", "pan"],
    "move map":           ["pan map"],
    "scroll map":         ["pan map"],
    "drag map":           ["pan map"],
    "hand tool":          ["pan map"],
    "zoom in":            ["zoom in"],
    "magnify":            ["zoom in"],
    "enlarge":            ["zoom in"],
    "zoom out":           ["zoom out"],
    "shrink":             ["zoom out"],
    "full extent":        ["zoom full", "full extent"],
    "zoom all":           ["zoom full"],
    "fit all":            ["zoom full", "zoom to layer"],
    "zoom layer":         ["zoom to layer"],
    "fit layer":          ["zoom to layer"],
    "zoom selection":     ["zoom to selection", "zoom selected"],
    "zoom previous":      ["zoom last"],
    "zoom back":          ["zoom last"],
    # Selection
    "select":             ["select features", "select by"],
    "pick":               ["select features"],
    "choose":             ["select features"],
    "highlight":          ["select features"],
    "query":              ["select by expression", "filter"],
    "filter":             ["select by expression", "filter"],
    "where clause":       ["select by expression"],
    "sql":                ["select by expression", "database"],
    "select expression":  ["select by expression"],
    "select by attribute":["select by expression"],
    "select location":    ["select by location"],
    "deselect":           ["deselect all", "clear selection"],
    "unselect":           ["deselect all"],
    "clear selection":    ["deselect all"],
    "invert selection":   ["invert selection"],
    # Info
    "identify":           ["identify features", "identify"],
    "info":               ["identify features"],
    "what is here":       ["identify features"],
    "click info":         ["identify features"],
    "inspect":            ["identify features"],
    # Attributes
    "attributes":         ["attribute table", "open table", "field calculator"],
    "table":              ["attribute table", "open table"],
    "open table":         ["attribute table"],
    "data table":         ["attribute table"],
    "fields":             ["field calculator", "attribute table"],
    "columns":            ["field calculator", "attribute table"],
    "rows":               ["attribute table"],
    "records":            ["attribute table"],
    # Editing
    "edit":               ["toggle editing", "edit features"],
    "editing":            ["toggle editing"],
    "start editing":      ["toggle editing"],
    "pencil":             ["toggle editing"],
    "digitize":           ["add feature", "toggle editing", "digitizing"],
    "digitise":           ["add feature", "toggle editing"],
    "draw":               ["add feature", "draw"],
    "create feature":     ["add feature"],
    "new feature":        ["add feature"],
    "add point":          ["add feature"],
    "add polygon":        ["add feature"],
    "add line":           ["add feature"],
    "trace":              ["add feature", "trace"],
    "split":              ["split features", "split with lines"],
    "merge features":     ["merge selected features"],
    "combine features":   ["merge selected features"],
    "reshape":            ["reshape features"],
    "rotate":             ["rotate features"],
    "move feature":       ["move feature"],
    "delete feature":     ["delete selected features"],
    "node":               ["node tool", "vertex editor"],
    "vertex":             ["node tool", "vertex editor"],
    "snapping":           ["snapping options", "enable snapping"],
    "snap":               ["snapping"],
    "magnetic":           ["snapping"],
    "topology":           ["topology checker", "topological editing"],
    "save edits":         ["save layer edits"],
    "undo":               ["undo"],
    "redo":               ["redo"],
    # Style
    "properties":         ["layer properties"],
    "style":              ["layer styling", "symbology", "layer properties"],
    "symbology":          ["layer styling", "symbology"],
    "color":              ["layer styling", "symbology"],
    "fill":               ["layer styling", "symbology"],
    "renderer":           ["layer styling"],
    "appearance":         ["layer styling", "symbology"],
    "thematic":           ["layer styling", "graduated", "categorized"],
    "choropleth":         ["layer styling", "graduated"],
    "graduated":          ["graduated"],
    "categorized":        ["categorized"],
    "opacity":            ["layer styling", "layer properties"],
    "transparency":       ["layer styling", "layer properties"],
    "label":              ["labeling", "labels"],
    "labels":             ["labeling", "labels"],
    "annotation":         ["annotations", "labels"],
    "text on map":        ["labeling"],
    "legend":             ["layer properties", "legend"],
    "layer order":        ["layer order panel"],
    # Project
    "new project":        ["new project"],
    "save project":       ["save project"],
    "save":               ["save project", "save layer edits"],
    "open project":       ["open project", "recent projects"],
    "recent":             ["recent projects"],
    "project settings":   ["project properties"],
    # Print / Layout
    "print":              ["print layout", "new print layout", "layout manager"],
    "layout":             ["print layout", "layout manager", "new print layout"],
    "map composer":       ["print layout", "new print layout"],
    "composer":           ["print layout", "new print layout"],
    "export map":         ["print layout", "new print layout"],
    "atlas":              ["atlas", "print layout"],
    "pdf":                ["print layout", "save as pdf"],
    "png":                ["print layout", "save as image"],
    "export layer":       ["save layer as", "save features as"],
    "save as":            ["save layer as", "save features as"],
    "convert layer":      ["save layer as", "reproject layer"],
    # Python
    "python":             ["python console"],
    "console":            ["python console"],
    "script":             ["python console", "run script"],
    "code":               ["python console"],
    "pyqgis":             ["python console"],
    "macro":              ["python console", "macros"],
    "automate":           ["python console", "model designer"],
    "model":              ["model designer", "graphical modeler"],
    "workflow":           ["model designer"],
    "modeler":            ["model designer"],
    "builder":            ["model designer"],
    # Processing
    "toolbox":            ["processing toolbox"],
    "processing":         ["processing toolbox"],
    "geoprocessing":      ["processing toolbox"],
    "history":            ["processing history"],
    "batch":              ["batch processing", "run as batch"],
    # Geoprocessing
    "buffer":             ["buffer", "fixed distance buffer"],
    "expand":             ["buffer"],
    "grow":               ["buffer"],
    "zone around":        ["buffer"],
    "corridor":           ["buffer"],
    "dissolve":           ["dissolve"],
    "merge polygons":     ["dissolve"],
    "aggregate polygons": ["dissolve"],
    "clip":               ["clip"],
    "cookie cutter":      ["clip"],
    "mask":               ["clip raster by mask", "clip"],
    "intersect":          ["intersection"],
    "overlap":            ["intersection"],
    "common area":        ["intersection"],
    "union":              ["union"],
    "combine layers":     ["union", "merge vector layers"],
    "difference":         ["difference"],
    "erase":              ["difference"],
    "subtract layer":     ["difference"],
    "symmetrical":        ["symmetrical difference"],
    "merge layers":       ["merge vector layers"],
    "append":             ["merge vector layers"],
    # Projection
    "reproject":          ["reproject layer"],
    "warp":               ["reproject layer", "warp"],
    "transform":          ["reproject layer", "affine transform"],
    "change crs":         ["reproject layer", "set crs"],
    "change projection":  ["reproject layer"],
    "crs":                ["reproject layer", "project properties", "set crs"],
    "projection":         ["reproject layer", "project properties"],
    "coordinate system":  ["reproject layer", "project properties"],
    "epsg":               ["reproject layer", "project properties"],
    "wgs84":              ["reproject layer", "project properties"],
    "utm":                ["reproject layer", "project properties"],
    # Geometry
    "centroid":           ["centroids"],
    "center point":       ["centroids", "point on surface"],
    "midpoint":           ["centroids"],
    "convex hull":        ["convex hull"],
    "bounding box":       ["minimum bounding geometry", "bounding boxes"],
    "extent":             ["minimum bounding geometry", "bounding boxes"],
    "envelope":           ["minimum bounding geometry", "bounding boxes"],
    "boundary":           ["boundary", "polygon to lines"],
    "simplify":           ["simplify", "simplify by distance"],
    "generalize":         ["simplify"],
    "smooth":             ["smooth"],
    "densify":            ["densify"],
    "fix":                ["fix geometries"],
    "repair":             ["fix geometries"],
    "fix geometry":       ["fix geometries"],
    "clean":              ["fix geometries"],
    "check validity":     ["check validity"],
    "validate":           ["check validity", "topology checker"],
    "voronoi":            ["voronoi polygons"],
    "thiessen":           ["voronoi polygons"],
    "delaunay":           ["delaunay triangulation"],
    "triangulate":        ["delaunay triangulation", "tin"],
    "affine":             ["affine transform"],
    "flip":               ["flip vertical", "flip horizontal"],
    "extend":             ["extend lines"],
    # Spatial Analysis
    "nearest":            ["nearest neighbour", "join by nearest"],
    "closest":            ["nearest neighbour", "join by nearest"],
    "proximity":          ["nearest neighbour", "distance to nearest hub"],
    "distance matrix":    ["distance matrix"],
    "spatial join":       ["join attributes by location"],
    "join location":      ["join attributes by location"],
    "join":               ["join attributes", "spatial join"],
    "relate":             ["join attributes"],
    "link tables":        ["join attributes by field value"],
    "cluster":            ["dbscan clustering", "k-means clustering"],
    "dbscan":             ["dbscan clustering"],
    "heatmap":            ["heatmap", "kernel density"],
    "kernel density":     ["kernel density", "heatmap"],
    "density":            ["kernel density", "heatmap"],
    "hotspot":            ["heatmap", "kernel density"],
    "contour":            ["contour", "contour lines"],
    "isoline":            ["contour", "contour lines"],
    "elevation lines":    ["contour"],
    "hillshade":          ["hillshade"],
    "shaded relief":      ["hillshade"],
    "relief":             ["hillshade"],
    "slope":              ["slope"],
    "steepness":          ["slope"],
    "aspect":             ["aspect"],
    "dem":                ["fill sinks", "hillshade", "slope", "aspect"],
    "terrain":            ["dem", "hillshade", "slope", "aspect", "contour"],
    "elevation":          ["dem", "contour", "hillshade"],
    "route":              ["shortest path", "network analysis"],
    "shortest path":      ["shortest path"],
    "network":            ["network analysis", "shortest path"],
    "watershed":          ["watershed", "fill sinks"],
    "drainage":           ["watershed", "fill sinks"],
    # Field Calculator
    "calculator":         ["field calculator", "raster calculator"],
    "expression":         ["field calculator", "select by expression"],
    "formula":            ["field calculator"],
    "compute":            ["field calculator"],
    "calculate":          ["field calculator", "calculate geometry"],
    "calculate area":     ["field calculator", "add geometry attributes"],
    "add column":         ["field calculator", "add field"],
    "new column":         ["field calculator"],
    "statistics":         ["statistics", "zonal statistics", "basic statistics"],
    "aggregate":          ["aggregate", "dissolve", "statistics"],
    "count":              ["count features", "statistics", "count points"],
    "count points":       ["count points in polygon"],
    "sum":                ["statistics", "field calculator"],
    "mean":               ["statistics", "zonal statistics"],
    "average":            ["statistics", "zonal statistics"],
    "zonal":              ["zonal statistics"],
    # Raster
    "raster calculator":  ["raster calculator"],
    "band math":          ["raster calculator"],
    "raster math":        ["raster calculator"],
    "resample":           ["resample raster", "warp"],
    "change resolution":  ["resample raster", "warp"],
    "mosaic":             ["merge raster layers", "build virtual raster"],
    "merge raster":       ["merge raster layers"],
    "stitch":             ["merge raster layers"],
    "clip raster":        ["clip raster by extent", "clip raster by mask"],
    "crop raster":        ["clip raster by extent"],
    "reclassify":         ["reclassify by layer", "reclassify by table"],
    "reclass":            ["reclassify"],
    "remap":              ["reclassify"],
    "rasterize":          ["rasterize"],
    "vector to raster":   ["rasterize"],
    "polygonize":         ["polygonize"],
    "raster to vector":   ["polygonize"],
    "sample raster":      ["sample raster values"],
    "extract values":     ["sample raster values", "zonal statistics"],
    "interpolation":      ["idw interpolation", "tin interpolation"],
    "idw":                ["idw interpolation"],
    "surface from points":["idw interpolation", "tin interpolation"],
    "virtual raster":     ["build virtual raster"],
    "nodata":             ["fill nodata", "nodata"],
    # Data Sources
    "add vector":         ["add vector layer"],
    "shapefile":          ["new shapefile layer", "add vector layer"],
    "geopackage":         ["new geopackage layer", "add geopackage layer"],
    "new layer":          ["new shapefile layer", "new temporary scratch layer", "new geopackage layer"],
    "scratch layer":      ["new temporary scratch layer"],
    "memory layer":       ["new temporary scratch layer"],
    "csv":                ["add delimited text layer", "delimited text"],
    "delimited":          ["add delimited text layer"],
    "wms":                ["add wms", "add wmts"],
    "wmts":               ["add wmts", "add wms"],
    "wfs":                ["add wfs"],
    "xyz":                ["add xyz tile layer"],
    "osm":                ["add xyz", "openstreetmap"],
    "basemap":            ["add xyz", "add wms"],
    "tile":               ["add xyz tile layer"],
    "postgis":            ["add postgresql"],
    "postgres":           ["add postgresql"],
    "database":           ["add postgresql", "add spatialite", "database manager"],
    "spatialite":         ["add spatialite"],
    "gps":                ["gps tools", "live gps tracking"],
    "coordinates":        ["coordinate capture"],
    "get coordinates":    ["coordinate capture"],
    "data source":        ["data source manager"],
    "add data":           ["data source manager"],
    "import":             ["data source manager", "add vector layer"],
    # Panels / UI
    "layers panel":       ["layers panel", "layer tree"],
    "layer list":         ["layers panel"],
    "browser":            ["browser panel"],
    "bookmarks":          ["spatial bookmarks"],
    "overview":           ["overview panel"],
    "minimap":            ["overview panel"],
    "log":                ["log messages"],
    "task manager":       ["task manager"],
    "time":               ["temporal controller"],
    "animation":          ["temporal controller"],
    "3d":                 ["3d map view", "new 3d map view"],
    # Plugins
    "plugins":            ["manage and install plugins", "plugin manager"],
    "install plugin":     ["manage and install plugins"],
    "extensions":         ["manage and install plugins"],
    # Grid / Random
    "grid":               ["create grid"],
    "fishnet":            ["create grid"],
    "random points":      ["random points in extent", "random points in polygon"],
    "random":             ["random points", "random selection"],
    # Georeferencing
    "georeferencer":      ["georeferencer"],
    "georeference":       ["georeferencer"],
    "register image":     ["georeferencer"],
    "rubber sheet":       ["georeferencer"],
    "control points":     ["georeferencer"],
    # Settings
    "options":            ["options", "settings"],
    "preferences":        ["options", "settings"],
    "settings":           ["options", "settings"],
    "keyboard":           ["keyboard shortcuts"],
    "shortcuts":          ["keyboard shortcuts"],
    "customize":          ["interface customization", "keyboard shortcuts"],
    "scale bar":          ["scale bar"],
    "north arrow":        ["north arrow"],
    # Help
    "help":               ["help contents", "documentation"],
    "documentation":      ["help contents"],
    "manual":             ["help contents"],
    "about":              ["about"],
}


# ═══════════════════════════════════════════════════════════════════════════════
#  DATA MODEL
# ═══════════════════════════════════════════════════════════════════════════════
class SearchItem:
    __slots__ = ('name', 'category', 'kind', 'execute', 'icon', 'description', 'score')
    KIND_LABEL = {'menu': '☰', 'processing': '⚙', 'tool': '🔧'}

    def __init__(self, name, category, kind, execute, icon=None, description=''):
        self.name = name; self.category = category; self.kind = kind
        self.execute = execute; self.icon = icon
        self.description = description; self.score = 0


# ═══════════════════════════════════════════════════════════════════════════════
#  SEARCH ENGINE
# ═══════════════════════════════════════════════════════════════════════════════
class SearchEngine:

    def __init__(self, iface):
        self.iface = iface
        self.items = []
        self._loaded = False

    def ensure_loaded(self):
        if not self._loaded:
            self._load_all()
            self._loaded = True

    def reload(self):
        self._loaded = False
        self.ensure_loaded()

    def _load_all(self):
        self.items.clear()
        self._load_menus()
        self._load_processing()
        self._load_explicit_tools()

    def _load_menus(self):
        try:
            for top in self.iface.mainWindow().menuBar().actions():
                menu = top.menu()
                if menu:
                    self._walk(menu, top.text().replace('&', '').strip())
        except Exception as e:
            QgsMessageLog.logMessage(f"[Universal Search Bar] menus: {e}",
                                     "Universal Search Bar", Qgis.Warning)

    def _walk(self, menu, path):
        for action in menu.actions():
            if action.isSeparator(): continue
            text = action.text().replace('&', '').strip()
            if not text: continue
            sub = action.menu()
            if sub:
                self._walk(sub, f"{path}  ›  {text}")
            elif action.isEnabled():
                a = action
                self.items.append(SearchItem(
                    name=text, category=path, kind='menu',
                    execute=a.trigger,
                    icon=a.icon() if not a.icon().isNull() else None,
                    description=a.toolTip() or a.statusTip() or ''))

    def _load_processing(self):
        try:
            for provider in QgsApplication.processingRegistry().providers():
                pname = provider.name()
                for alg in provider.algorithms():
                    aid = alg.id()
                    grp = alg.group() or pname
                    desc = ''
                    try: desc = alg.shortDescription()
                    except Exception: pass

                    def make_run(alg_id):
                        def run():
                            try:
                                import processing as p
                                p.execAlgorithmDialog(alg_id, {})
                            except Exception as ex:
                                QgsMessageLog.logMessage(
                                    f"[Universal Search Bar] run {alg_id}: {ex}",
                                    "Universal Search Bar", Qgis.Warning)
                        return run

                    self.items.append(SearchItem(
                        name=alg.displayName(),
                        category=f"Processing  ›  {grp}",
                        kind='processing', execute=make_run(aid), description=desc))
        except Exception as e:
            QgsMessageLog.logMessage(f"[Universal Search Bar] processing: {e}",
                                     "Universal Search Bar", Qgis.Warning)

    def _load_explicit_tools(self):
        iface = self.iface
        defs = [
            ("Measure Line  ·  Ruler / Distance Tool",        "Map Tools",  lambda: iface.actionMeasure()),
            ("Measure Area  ·  Polygon / Surface Area",        "Map Tools",  lambda: iface.actionMeasureArea()),
            ("Zoom In  ·  Magnify / Enlarge",                  "Map Tools",  lambda: iface.actionZoomIn()),
            ("Zoom Out  ·  Shrink View",                       "Map Tools",  lambda: iface.actionZoomOut()),
            ("Zoom to Layer Extent  ·  Fit Layer",             "Map Tools",  lambda: iface.actionZoomToLayer()),
            ("Zoom to Selection  ·  Zoom Selected Features",   "Map Tools",  lambda: iface.actionZoomToSelected()),
            ("Zoom Full Extent  ·  Fit All Layers",            "Map Tools",  lambda: iface.actionZoomFullExtent()),
            ("Pan Map  ·  Move / Drag / Hand Tool",            "Map Tools",  lambda: iface.actionPan()),
            ("Select Features by Rectangle  ·  Pick Features", "Map Tools",  lambda: iface.actionSelectFeatures()),
            ("Identify Features  ·  Click Info / Inspect",     "Map Tools",  lambda: iface.actionIdentify()),
            ("Open Attribute Table  ·  Feature Data Table",    "Layer",      lambda: iface.actionOpenTable()),
            ("Toggle Editing  ·  Start / Stop Edit Mode",      "Layer",      lambda: iface.actionToggleEditing()),
            ("Save Layer Edits  ·  Commit Edits",              "Layer",      lambda: iface.actionSaveActiveLayerEdits()),
            ("Open Field Calculator  ·  Compute / Add Column", "Layer",      lambda: iface.actionOpenFieldCalculator()),
            ("New Print Layout  ·  Map Composer / Export PDF", "Project",    lambda: iface.actionNewPrintLayout()),
            ("Layout Manager  ·  Manage Print Layouts",        "Project",    lambda: iface.actionShowLayoutManager()),
            ("Open Python Console  ·  PyQGIS Scripting",       "Plugins",    lambda: iface.actionShowPythonDialog()),
        ]
        for name, cat, getter in defs:
            try:
                action = getter()
                if action is None: continue
                icon = action.icon() if not action.icon().isNull() else None
                self.items.append(SearchItem(name=name, category=cat, kind='tool',
                                             execute=action.trigger, icon=icon))
            except Exception:
                pass

    def search(self, query: str, limit: int = 18) -> list:
        if not query.strip(): return []
        q = query.lower().strip()
        words = q.split()
        expanded: set = set([q] + words)
        for key, vals in ALIASES.items():
            if key == q or key in q or q in key or any(w in key for w in words):
                expanded.update(vals)

        scored, seen = [], set()
        for item in self.items:
            s = self._score(q, words, expanded,
                            item.name.lower(), item.category.lower(), item.kind)
            if s > 0:
                k = f"{item.name}||{item.category}"
                if k not in seen:
                    seen.add(k)
                    item.score = s
                    scored.append(item)
        scored.sort(key=lambda x: -x.score)
        return scored[:limit]

    def _score(self, q, words, expanded, name, category, kind):
        s = 0.0
        if   name == q:                              s = 120
        elif name.startswith(q):                     s = 100
        elif q in name:                              s = 80
        elif all(w in name for w in words):          s = 65
        elif any(w in name for w in words):
            h = sum(1 for w in words if w in name)
            s = 40 + 15 * (h / len(words))
        elif any(f in name for f in expanded):       s = 35
        elif any(w in category for w in words):      s = 18
        elif self._bigram(q, name):                  s = 25
        elif self._subseq(q, name):                  s = 20
        else: return 0
        if any(w in category for w in words): s += 6
        if kind == 'tool':       s += 12
        if kind == 'processing': s += 2
        return s

    @staticmethod
    def _subseq(q, name):
        if len(q) < 3: return False
        qi = 0
        for c in name:
            if qi < len(q) and c == q[qi]: qi += 1
        return (qi / len(q)) >= 0.80

    @staticmethod
    def _bigram(q, name):
        if len(q) < 4: return False
        def bg(s): return {s[i:i+2] for i in range(len(s)-1)}
        qb, nb = bg(q), bg(name)
        return bool(qb) and len(qb & nb) / len(qb) >= 0.5


# ═══════════════════════════════════════════════════════════════════════════════
#  RESULT ROW WIDGET
# ═══════════════════════════════════════════════════════════════════════════════
class RowWidget(QWidget):
    def __init__(self, item: SearchItem, colors: dict):
        super().__init__()
        c = colors
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(7)

        badge_colors = {
            'menu': c['badge_menu'], 'processing': c['badge_proc'], 'tool': c['badge_tool']}
        badge = QLabel(SearchItem.KIND_LABEL.get(item.kind, '●'))
        badge.setFixedWidth(16)
        badge.setAlignment(_AlignCenter)
        badge.setStyleSheet(
            f"color:{badge_colors.get(item.kind, c['text'])}; font-size:13px;")
        lay.addWidget(badge)

        if item.icon and not item.icon.isNull():
            ico = QLabel()
            ico.setPixmap(item.icon.pixmap(15, 15))
            ico.setFixedWidth(18)
            lay.addWidget(ico)

        tb = QVBoxLayout()
        tb.setSpacing(0)
        tb.setContentsMargins(0, 0, 0, 0)

        nl = QLabel(item.name)
        nf = QFont(); nf.setPointSize(10)
        nl.setFont(nf)
        nl.setStyleSheet(f"color:{c['text']};")
        nl.setSizePolicy(_SPExpanding, _SPPreferred)
        tb.addWidget(nl)

        cl = QLabel(item.category)
        cf = QFont(); cf.setPointSize(8)
        cl.setFont(cf)
        cl.setStyleSheet(f"color:{c['text_dim']};")
        cl.setSizePolicy(_SPExpanding, _SPPreferred)
        tb.addWidget(cl)

        lay.addLayout(tb, 1)
        self.setAutoFillBackground(True)
        p = self.palette()
        p.setColor(_PalWindow, QColor(c['bg']))
        self.setPalette(p)


# ═══════════════════════════════════════════════════════════════════════════════
#  DROPDOWN POPUP
# ═══════════════════════════════════════════════════════════════════════════════
class SearchDropdown(QFrame):
    item_chosen = pyqtSignal(object)

    def __init__(self):
        super().__init__(None, _WinTool | _WinFrameless | _WinOnTop)
        self.setAttribute(_WA_NoActivate)
        self.setObjectName('dropFrame')

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 0)
        lay.setSpacing(0)

        self.lw = QListWidget()
        self.lw.setObjectName('dropList')
        self.lw.setHorizontalScrollBarPolicy(_ScrollOff)
        self.lw.setSelectionMode(_SelectSingle)
        self.lw.itemActivated.connect(self._fire)
        self.lw.itemClicked.connect(self._fire)
        lay.addWidget(self.lw)

        self.status = QLabel("")
        self.status.setObjectName('statusBar')
        lay.addWidget(self.status)

    def populate(self, items: list):
        c = _theme_colors()
        self.setStyleSheet(_drop_style(c))
        self.lw.clear()

        for item in items:
            lw_item = QListWidgetItem()
            lw_item.setData(_UserRole, item)
            lw_item.setSizeHint(QSize(100, 46))
            self.lw.addItem(lw_item)
            self.lw.setItemWidget(lw_item, RowWidget(item, c))

        n = len(items)
        self.lw.setFixedHeight(min(n, 8) * 48 if n else 34)
        self.status.setText(
            f"{n} result{'s' if n != 1 else ''}   ·   "
            "↑↓ navigate   ↵ open   Esc close   ☰ menu  ⚙ algorithm  🔧 tool"
            if n else "No results — try different keywords")
        self.adjustSize()

    def show_below(self, anchor: QWidget):
        DROP_WIDTH = 480
        anchor_bl  = anchor.mapToGlobal(QPoint(0, anchor.height()))
        center_x   = anchor_bl.x() + anchor.width() // 2
        self.setFixedWidth(DROP_WIDTH)
        self.move(center_x - DROP_WIDTH // 2, anchor_bl.y())
        if not self.isVisible(): self.show()
        self.raise_()

    def select_first(self):
        if self.lw.count(): self.lw.setCurrentRow(0)

    def execute_selected(self):
        item = self.lw.currentItem() or (self.lw.item(0) if self.lw.count() else None)
        if item: self._fire(item)

    def _fire(self, lw_item):
        si = lw_item.data(_UserRole)
        if si: self.item_chosen.emit(si)


# ═══════════════════════════════════════════════════════════════════════════════
#  TOOLBAR SEARCH BAR WIDGET
# ═══════════════════════════════════════════════════════════════════════════════
class SearchBarWidget(QWidget):

    def __init__(self, iface):
        super().__init__()
        self.iface     = iface
        self.engine    = SearchEngine(iface)
        self._dropdown = None

        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._do_search)

        self.setObjectName('barWidget')
        self._build_ui()
        self._apply_theme()

        # Re-theme when QGIS palette changes (dark ↔ light)
        # paletteChanged is a QApplication signal that exists in both Qt5 and Qt6
        QApplication.instance().paletteChanged.connect(self._apply_theme)

        QTimer.singleShot(300, self.engine.ensure_loaded)

    def _build_ui(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(0)

        wrap = QWidget()
        wrap.setFixedHeight(28)
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)

        self.line_edit = QLineEdit()
        self.line_edit.setObjectName('searchLine')
        self.line_edit.setPlaceholderText("🔍  Search here")
        self.line_edit.setFixedHeight(28)
        self.line_edit.setFixedWidth(280)
        self.line_edit.textChanged.connect(self._on_text_changed)
        self.line_edit.returnPressed.connect(self._on_enter)
        self.line_edit.installEventFilter(self)
        wl.addWidget(self.line_edit)
        lay.addWidget(wrap)

    def _apply_theme(self, *_):
        c = _theme_colors()
        self.setStyleSheet(_bar_style(c))
        if self._dropdown:
            self._dropdown.setStyleSheet(_drop_style(c))

    def _get_drop(self) -> SearchDropdown:
        if self._dropdown is None:
            self._dropdown = SearchDropdown()
            self._dropdown.item_chosen.connect(self._execute)
            self._dropdown.lw.installEventFilter(self)
            QApplication.instance().installEventFilter(self)
        return self._dropdown

    def _hide(self):
        if self._dropdown: self._dropdown.hide()

    # ── Event filter (Qt5 + Qt6 safe) ─────────────────────────────────────
    def eventFilter(self, obj, event):
        t = event.type()

        if obj is self.line_edit and t == _EvKeyPress:
            k = event.key()
            if k == _KeyDown:
                d = self._get_drop()
                if d.isVisible():
                    d.lw.setFocus(); d.select_first()
                return True
            if k == _KeyEsc:
                self._hide(); self.line_edit.clear(); return True
            if k in (_KeyReturn, _KeyEnter):
                self._on_enter(); return True

        if self._dropdown and obj is self._dropdown.lw and t == _EvKeyPress:
            k = event.key()
            if k == _KeyUp and self._dropdown.lw.currentRow() == 0:
                self.line_edit.setFocus(); return True
            if k == _KeyEsc:
                self._hide(); self.line_edit.setFocus(); return True
            if k in (_KeyReturn, _KeyEnter):
                self._dropdown.execute_selected(); return True

        if t == _EvMousePress:
            pos     = _global_pos(event)
            in_bar  = self.rect().contains(self.mapFromGlobal(pos))
            in_drop = (self._dropdown and self._dropdown.isVisible() and
                       self._dropdown.rect().contains(self._dropdown.mapFromGlobal(pos)))
            if not in_bar and not in_drop:
                self._hide()
                self.line_edit.clear()

        return super().eventFilter(obj, event)

    def _on_text_changed(self, text):
        self._timer.stop()
        if not text.strip():
            self._hide(); return
        self._timer.start(110)

    def _do_search(self):
        q = self.line_edit.text().strip()
        if not q: return
        self.engine.ensure_loaded()
        d = self._get_drop()
        d.populate(self.engine.search(q))
        d.show_below(self.line_edit)
        if self.engine.search(q): d.select_first()

    def _on_enter(self):
        if self._dropdown and self._dropdown.isVisible():
            self._dropdown.execute_selected()

    def _execute(self, item: SearchItem):
        self._hide()
        self.line_edit.clear()
        try:
            item.execute()
        except Exception as e:
            QgsMessageLog.logMessage(
                f"[Universal Search Bar] exec '{item.name}': {e}",
                "Universal Search Bar", Qgis.Warning)

    def reload_index(self):
        self.engine.reload()


# ═══════════════════════════════════════════════════════════════════════════════
#  PLUGIN ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════
class UniversalSearchPlugin:

    def __init__(self, iface):
        self.iface = iface
        self._toolbar = None
        self._bar = None
        self._actions = []

    def initGui(self):
        self._toolbar = QToolBar("Universal Search Bar")
        self._toolbar.setObjectName("UniversalSearchBarToolbar")
        self._toolbar.setMovable(True)

        self._bar = SearchBarWidget(self.iface)
        self._toolbar.addWidget(self._bar)
        self.iface.mainWindow().addToolBar(_ToolBarTop, self._toolbar)

        r = QAction("↺  Reload Search Index", self.iface.mainWindow())
        r.triggered.connect(self._reload)
        self.iface.addPluginToMenu("&Universal Search Bar", r)
        self._actions.append(r)

    def unload(self):
        for a in self._actions:
            self.iface.removePluginMenu("&Universal Search Bar", a)
        if self._toolbar:
            self.iface.mainWindow().removeToolBar(self._toolbar)
            self._toolbar.deleteLater()

    def _reload(self):
        if self._bar:
            self._bar.reload_index()
            QgsMessageLog.logMessage("[Universal Search Bar] index reloaded.",
                                     "Universal Search Bar", Qgis.Info)
