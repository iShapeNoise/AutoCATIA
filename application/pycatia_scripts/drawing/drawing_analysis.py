"""
Drawing analysis — open a CATDrawing template by file path and walk its
sheets, views, texts and the document's own 'Parameters' parameter set
(e.g. Projekt/Serie, Teilenummer/Bennennung, Werkstoff, ...) — emitting a
layout-compatible JSON dict plus a <textarea> HTML wrapper for the editor.
"""

import json
from html import escape
from pathlib import Path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def analyze_drawing_to_layout(template_path: str) -> dict:
    """
    Analyze a .CATDrawing template file and return the layout dict.

    `template_path` is a filesystem path (Katalog). The document is opened
    in CATIA if it isn't already open.
    """
    from pycatia import catia
    from pycatia.drafting_interfaces.drawing_document import DrawingDocument

    caa = catia()
    application = caa
    documents = application.documents

    path = Path(template_path)

    # 1) Already open? match by full_name (normalized)
    target_doc = None
    try:
        for i in range(documents.count):
            doc = documents.item(i + 1)
            try:
                if Path(doc.full_name) == path:
                    target_doc = doc
                    break
            except Exception:
                continue
    except Exception:
        pass

    # 2) Otherwise open the file
    if target_doc is None:
        target_doc = documents.open(str(path))

    drawing_document = DrawingDocument(target_doc.com_object)
    drawing_root = drawing_document.drawing_root

    sheets = []
    sheet_names = []
    try:
        for i in range(drawing_root.sheets.count):
            sheet = drawing_root.sheets.item(i + 1)
            sheet_names.append(sheet.name)
            sheets.append(_analyze_sheet(sheet))
    except Exception as e:
        print(f"DEBUG: sheet walk failed: {e}")

    layout = {
        'parameters': _analyze_document_parameters(
            getattr(drawing_root, 'parameters', None), drawing_root
        ),
        'sheet_names': sheet_names,
        'sheets': sheets,
        'bom': _analyze_bom(drawing_root),
    }
    return layout


def analyze_drawing_to_textarea_html(template_path: str) -> str:
    """Analyze and wrap the JSON in a full <textarea id="layout_json"> —
    the caller must swap it with hx-swap="outerHTML"."""
    layout = analyze_drawing_to_layout(template_path)
    json_str = json.dumps(layout, indent=2, ensure_ascii=False)
    return (
        '<textarea class="form-control font-monospace d-none" '
        'id="layout_json" name="layout_json" rows="12">'
        f'{escape(json_str)}'
        '</textarea>'
    )


# ---------------------------------------------------------------------------
# Parameters — the 'Parameters' set inside the drawing template
# ---------------------------------------------------------------------------

def _analyze_document_parameters(parameters, drawing) -> dict:
    """
    Walk the drawing's parameter sets and collect everything under the
    set named 'Parameters' (the user-parameter set like in Part/Product,
    where formulas can be attached). Falls back to collecting ALL
    parameters if no such set exists.
    """
    params = {}
    try:
        target_set = None
        # Find the parameter-set named 'Parameters'
        try:
            root_sets = getattr(parameters, 'parameter_sets', None)
            if root_sets is not None:
                try:
                    target_set = root_sets.get_item('Parameters')
                except Exception:
                    for i in range(1, root_sets.count + 1):
                        ps = root_sets.item(i)
                        print(f"DEBUG: parameter set = {ps.name}")
                        if ps.name == 'Parameters':
                            target_set = ps
                            break
        except Exception as e:
            print(f"DEBUG: parameter_sets walk failed: {e}")

        if target_set is not None:
            _collect_parameters(target_set, params)
        else:
            # Fallback: collect parameters directly on the document root
            _collect_parameters(parameters, params)

    except Exception as e:
        print(f"DEBUG: _analyze_document_parameters failed: {e}")
    return params


def _collect_parameters(container, out: dict):
    """Collect every parameter in a container (params + nested sets)."""
    # Direct parameters on this container
    try:
        plist = getattr(container, 'parameters', container)
        for i in range(1, plist.count + 1):
            param = plist.item(i)
            try:
                vas = getattr(param, 'value_as_string', None)
                if callable(vas):
                    value = vas()                       # ← call it
                else:
                    value = getattr(param, 'value', '')
                    if callable(value):
                        value = value()
                out[param.name] = value
            except Exception as e:
                print(f"DEBUG: param {getattr(param, 'name', '?')} failed: {e}")
                out[getattr(param, 'name', '?')] = ''
    except Exception as e:
        print(f"DEBUG: _collect_parameters list failed: {e}")

    # Nested parameter sets
    try:
        sub_sets = getattr(container, 'parameter_sets', None)
        if sub_sets is not None:
            for i in range(1, sub_sets.count + 1):
                _collect_parameters(sub_sets.item(i), out)
    except Exception:
        pass


def _find_parameter_set(parameters, wanted_name: str):
    """Return the direct child parameter-set whose name matches
    `wanted_name` (case-insensitive, tolerant of 'Parameters' prefix)."""
    wanted = wanted_name.lower()
    for accessor in ('parameter_sets', 'sub_list'):
        sets = getattr(parameters, accessor, None)
        if sets is None:
            continue
        try:
            count = sets.count
        except Exception:
            continue
        for i in range(1, count + 1):
            try:
                s = sets.item(i)
                name = getattr(s, 'name', '') or ''
            except Exception:
                continue
            short = name.split('\\')[-1].lower()
            if short == wanted or wanted in short:
                print(f"DEBUG: found parameter set '{name}'")
                return s
    return None


def _is_system_parameter_name(name: str) -> bool:
    n = str(name).lower()
    return n.startswith(('sys_', 'cat', 'a4', 'a3', 'a2', 'a1', 'a0'))


def _read_parameter_value(item):
    for attr in ('value_as_string', 'value'):
        try:
            v = getattr(item, attr)
            if v is not None:
                return str(v)
        except Exception:
            continue
    return ''


# ---------------------------------------------------------------------------
# Sheets / views / texts
# ---------------------------------------------------------------------------

def _analyze_sheet(sheet) -> dict:
    return {
        'name': getattr(sheet, 'name', ''),
        'format': _paper_size_to_format(sheet),
        'views': _analyze_views(sheet),
        'texts': _analyze_texts(sheet),
    }


def _analyze_views(sheet) -> list:
    views = []
    try:
        for i in range(sheet.views.count):
            view = sheet.views.item(i + 1)
            views.append(_analyze_view(view))
    except Exception as e:
        print(f"DEBUG: view walk failed: {e}")
    return views


def _analyze_view(view) -> dict:
    name = getattr(view, 'name', '')
    entry = {
        'name': name,
        'type': _safe_str(getattr(view, 'type', '')),
        'x': _safe_float(_view_xy(view, 0)),
        'y': _safe_float(_view_xy(view, 1)),
        'scale': _safe_float(_view_scale(view)),
        'linked_document': _linked_document_name(view),
    }
    return entry


def _view_xy(view, index: int):
    for attr in ('x', 'y') if index == 0 else ('x', 'y'):
        pass
    try:
        coords = view.get_view_frame_position()  # some pycatia versions
        return coords[index]
    except Exception:
        pass
    try:
        return getattr(view, 'x' if index == 0 else 'y')
    except Exception:
        return None


def _view_scale(view):
    for attr in ('scale2', 'scale'):
        try:
            return getattr(view, attr)
        except Exception:
            continue
    return None


def _linked_document_name(view) -> str:
    try:
        gen = getattr(view, 'generative_behavior', None)
        if gen is not None:
            doc = getattr(gen, 'document', None)
            if doc is not None:
                return getattr(doc, 'name', '') or ''
    except Exception:
        pass
    return ''


def _analyze_texts(sheet) -> list:
    texts = []
    try:
        from application.pycatia_scripts.drawing.new_drawing_support.background_view import (
            get_background_view_and_factory
        )
        background_view, factory_2d, _main_view = get_background_view_and_factory(sheet)
        coll = background_view.texts
        for i in range(1, coll.count + 1):
            t = coll.item(i)
            texts.append({
                'name': getattr(t, 'name', '') or f'text_{i}',
                'content': getattr(t, 'text', '') or '',
                'x': _safe_float(getattr(t, 'x', None)),
                'y': _safe_float(getattr(t, 'y', None)),
            })
    except Exception as e:
        print(f"DEBUG: text walk failed for sheet '{getattr(sheet, 'name', '?')}': {e}")
    return texts


# ---------------------------------------------------------------------------
# BOM — walk linked CATProduct tree
# ---------------------------------------------------------------------------

def _analyze_bom(drawing_root) -> list:
    bom = []
    try:
        sheets = drawing_root.sheets
        linked = None
        for i in range(sheets.count):
            sheet = sheets.item(i + 1)
            for j in range(sheet.views.count):
                view = sheet.views.item(j + 1)
                try:
                    doc = view.generative_behavior.document
                    if doc is not None:
                        linked = doc
                        break
                except Exception:
                    continue
            if linked is not None:
                break
        if linked is None:
            return bom
        product = getattr(linked, 'product', None)
        if product is None:
            return bom
        _walk_product(product, bom, pos=1, level=0)
    except Exception as e:
        print(f"DEBUG: BOM walk failed: {e}")
    return bom


def _walk_product(product, bom: list, pos: int, level: int):
    try:
        ref = getattr(product, 'reference_product', product)
        part_number = _safe_str(getattr(ref, 'part_number', getattr(product, 'name', '')))
        nomenclature = _safe_str(getattr(ref, 'nomenclature', ''))
        bom.append({
            'pos': pos,
            'part_number': part_number,
            'nomenclature': nomenclature,
            'level': level,
        })
    except Exception:
        return
    try:
        children = product.products
        for i in range(children.count):
            _walk_product(children.item(i + 1), bom, pos=i + 1, level=level + 1)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _paper_size_to_format(sheet) -> str:
    try:
        paper_size = sheet.paper_size
        orientation = getattr(sheet, 'orientation', 1)
        size_mapping = {2: 'A0', 3: 'A1', 4: 'A2', 5: 'A3', 6: 'A4'}
        base = size_mapping.get(paper_size, 'A3')
        if base == 'A4':
            return 'A4-portrait' if orientation == 0 else 'A4-landscape'
        return base
    except Exception:
        return 'A3'


def _safe_str(v) -> str:
    try:
        return '' if v is None else str(v)
    except Exception:
        return ''


def _safe_float(v):
    try:
        return None if v is None else float(v)
    except Exception:
        return None
