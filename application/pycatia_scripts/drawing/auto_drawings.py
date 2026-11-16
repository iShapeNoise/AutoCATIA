"""
Auto Drawings — generate CATIA drawings from a product + JSON layout.

Drawing analysis (drawing → layout JSON) lives in
application/pycatia_scripts/drawing/drawing_analysis.py
"""

import json
import ctypes
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from pycatia.drafting_interfaces.drawing_document import DrawingDocument
from pycatia.product_structure_interfaces.product_document import ProductDocument

from application.pycatia_scripts.com_objects import get_app_object


# ═══════════════════════════════════════════════════════════════
# DEFAULT LAYOUT
# ═══════════════════════════════════════════════════════════════

DEFAULT_LAYOUT = {
    "parameters": {
        "project": "",
        "part_number": "",
        "revision": "",
        "title": "",
        "document_type": "",
        "material": "",
        "scale": "1:1",
        "format": "",
        "page": "1/1",
        "created_by": "",
        "approved_by": "",
        "date": ""
    },
    "layout": {
        "sheet": {
            "format": "A3",
            "orientation": "landscape",
            "name": "Sheet.1"
        },
        "views": [
            {
                "name": "Front",
                "type": "front",
                "x_mm": 120,
                "y_mm": 120,
                "scale": 1.0,
                "projection": "first_angle"
            }
        ]
    }
}


# ═══════════════════════════════════════════════════════════════
# LAYOUT FILE HANDLING (userdata/layout.json)
# ═══════════════════════════════════════════════════════════════

def _userdata_layout_path() -> Path:
    """Return Path to userdata/layout.json (repo root resolution like new_drawing.py)."""
    app_root = Path(__file__).parent.parent.parent.parent
    return Path(app_root, 'userdata', 'layout.json')


def load_layout_or_default() -> dict:
    """Return userdata/layout.json if it exists, otherwise create it
    from DEFAULT_LAYOUT and return the default.

    Mirrors load_settings() which creates userdata/settings on first run.
    """
    layout_file = _userdata_layout_path()

    if layout_file.exists():
        try:
            with open(layout_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(f"Error reading {layout_file}: {e} — using DEFAULT_LAYOUT")
            return DEFAULT_LAYOUT.copy()

    # Auto-create the default file so users have a template to edit
    try:
        layout_file.parent.mkdir(exist_ok=True)
        with open(layout_file, 'w', encoding='utf-8') as f:
            json.dump(DEFAULT_LAYOUT, f, indent=4, ensure_ascii=False)
        print(f"Created default layout at {layout_file}")
    except OSError as e:
        print(f"Could not create {layout_file}: {e}")

    return DEFAULT_LAYOUT.copy()


def save_layout(layout: dict, directory: str, base_name: str) -> Path:
    """Persist `layout` as <base_name>-layout.json inside `directory`.
    Returns the written Path."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    layout_file = target_dir / f"{base_name}-layout.json"
    with open(layout_file, 'w', encoding='utf-8') as f:
        json.dump(layout, f, indent=4, ensure_ascii=False)
    return layout_file


def load_layout(product_path: str = None) -> dict:
    """Load <product>-layout.json next to the product, else userdata default."""
    if product_path:
        candidate = Path(product_path).with_name(
            f"{Path(product_path).stem}-layout.json")
        if candidate.exists():
            with open(candidate, 'r', encoding='utf-8') as f:
                return json.load(f)
    return load_layout_or_default()


# ═══════════════════════════════════════════════════════════════
# DRAWING GENERATOR
# ═══════════════════════════════════════════════════════════════

class DrawingGenerator:
    """Generate a CATDrawing from a CATProduct/CATPart plus a layout dict."""

    # Same enum mapping used in new_drawing.py / add_page.py
    PAPER_SIZE_MAPPING = {
        'A0': 2, 'A1': 3, 'A2': 4, 'A3': 5,
        'A4': 6, 'A4-portrait': 6, 'A4-landscape': 6
    }

    def __init__(self, product_path: str,
                 active_param_name: str = "Aktiv",
                 layout: dict = None):
        self.product_path = product_path
        self.active_param_name = active_param_name
        self.layout = layout or DEFAULT_LAYOUT
        self._app = None
        self._product_doc: Optional[ProductDocument] = None
        self._drawing_doc: Optional[DrawingDocument] = None

    # ── product side ────────────────────────────────────────────

    def load_product(self) -> List:
        """Open the product document and return active parts."""
        self._app = get_app_object()
        if not self._app:
            raise RuntimeError("CATIA application is not running")

        documents = self._app.documents
        doc = documents.open(self.product_path)
        self._product_doc = ProductDocument(doc.com_object)

        active = []
        product = self._product_doc.product
        for i in range(1, product.products.count + 1):
            child = product.products.item(i)
            if self._is_active(child):
                active.append(child)
        if not active:
            active.append(product)
        return active

    def _is_active(self, product) -> bool:
        """Check the 'Aktiv' user parameter on a product (falls back to True)."""
        try:
            params = product.parameters
            if params.exists(self.active_param_name):
                return params.item(self.active_param_name).value
        except Exception:
            pass
        return True

    # ── drawing side ────────────────────────────────────────────

    def create_drawing(self):
        """Create the drawing document + sheet + views per self.layout."""
        if not self._app:
            self._app = get_app_object()

        documents = self._app.documents
        doc = documents.add('Drawing')
        self._drawing_doc = DrawingDocument(doc.com_object)
        drawing = self._drawing_doc.drawing_root

        sheet_cfg = self.layout.get('layout', {}).get('sheet', {})
        fmt = sheet_cfg.get('format', 'A3')
        orientation = sheet_cfg.get('orientation', 'landscape')
        sheet_name = sheet_cfg.get('name', 'Sheet.1')

        sheet = drawing.sheets.active_sheet
        sheet.paper_size = self.PAPER_SIZE_MAPPING.get(fmt, 5)
        sheet.orientation = 0 if orientation == 'portrait' else 1
        sheet.name = sheet_name
        sheet.force_update()

        self._create_views(sheet)
        return self._drawing_doc

    def _create_views(self, sheet):
        """Create the drawing views described in the layout."""
        views_cfg = self.layout.get('layout', {}).get('views', [])
        product = self._product_doc.product if self._product_doc else None
        if product is None:
            return

        for cfg in views_cfg:
            view_type = cfg.get('type', 'front')
            x_mm = float(cfg.get('x_mm', 100))
            y_mm = float(cfg.get('y_mm', 100))
            scale = float(cfg.get('scale', 1.0))
            self._create_view(sheet, product, view_type, x_mm, y_mm, scale)

    def _create_view(self, sheet, product, view_type: str,
                     x_mm: float, y_mm: float, scale: float):
        """Create a single generative view. Type mapping per CATIA API."""
        views = sheet.views

        # CATIA generative view type constants (approximate naming)
        # Front view is the anchor; others project from it.
        gen_view_type = {
            'front': 'catFrontView',
            'top': 'catTopView',
            'bottom': 'catBottomView',
            'left': 'catLeftView',
            'right': 'catRightView',
            'rear': 'catRearView',
            'isometric': 'catIsometricView',
        }.get(view_type.lower(), 'catFrontView')

        view = views.add(gen_view_type, product)
        view.x = x_mm
        view.y = y_mm
        try:
            view.scale_2 = scale
        except Exception:
            pass
        view.name = view_type
        return view

    # ── finish ──────────────────────────────────────────────────

    def update_all(self):
        """Force update of all sheets."""
        if not self._drawing_doc:
            return
        sheets = self._drawing_doc.drawing_root.sheets
        for i in range(1, sheets.count + 1):
            sheets.item(i).force_update()

    def save(self, path: str = None):
        """Save the generated drawing (save_as if path given)."""
        if not self._drawing_doc:
            raise RuntimeError("No drawing created yet — call create_drawing() first")
        if path:
            self._drawing_doc.save_as(path)
        else:
            self._drawing_doc.save()


# ═══════════════════════════════════════════════════════════════
# STANDALONE USE
# ═══════════════════════════════════════════════════════════════

def main():
    product_file = r"C:\Projekte\MeineBaugruppe.CATProduct"
    output_dir = r"C:\Zeichnungen"

    layout = load_layout(product_path=product_file)

    gen = DrawingGenerator(product_file, active_param_name="Aktiv", layout=layout)
    active = gen.load_product()
    print(f"Aktive Teile: {len(active)}")

    gen.create_drawing()

    drawing_name = Path(product_file).stem + ".CATDrawing"
    save_path = str(Path(output_dir, drawing_name))
    gen.update_all()
    gen.save(save_path)

    ctypes.windll.user32.MessageBoxW(0,
        f"Zeichnung erstellt:\n{save_path}",
        "Auto Drawings", 0x40)


if __name__ == '__main__':
    main()
