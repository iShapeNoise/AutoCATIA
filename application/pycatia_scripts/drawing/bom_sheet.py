"""
B.O.M. sheet automation — script layer.

Creates or updates the 'Stueckliste'/'B.O.M.' sheet in a CATDrawing:
  - finds existing BOM sheet or creates it
  - applies paper format (a4_portrait default)
  - deletes existing tables on the sheet (all views)
  - creates one table: merged 'Stückliste' title row + header + data
  - lists only ACTIVATED components of the linked CATProduct

Called by htmx_drawing_bom_generate in
application/views/htmx/drawing_htmx/bom.py and later by Auto-Drawing.
"""

from pycatia import catia
from pycatia.drafting_interfaces.drawing_document import DrawingDocument

BOM_SHEET_NAMES = ('stueckliste', 'stückliste', 'b.o.m', 'b.o.m.',
                   'bom', 'bill of materials')

# Fixed small widths (mm) for short columns
_FIXED_WIDTHS = {
    'pos': 10.0,
    'quantity': 14.0,
}
# Column that absorbs remaining frame width
_FLEX_KEY = 'title'
_MIN_FLEX_MM = 30.0
_MAX_FLEX_MM = 80.0
# rough mm per character at ~2.5mm font
_CHAR_MM = 2.2
# Fixed row heights (mm) — never derive from frame height
_TITLE_ROW_MM = 8.0
_HEADER_ROW_MM = 7.0
_DATA_ROW_MM = 7.0

_DEFAULT_COLUMNS = ['pos', 'quantity', 'title', 'part_number_2', 'material']

_BOM_HEADERS = {
    'pos': 'Pos.',
    'quantity': 'Anzahl',
    'title': 'Benennung',
    'part_number': 'Teilenummer',
    'part_number_2': 'Norm-/Artikelnr.',
    'material': 'Werkstoff',
    'description': 'Beschreibung',
    'keywords': 'Schlüsselwörter',
    'category': 'Kategorie',
    'status': 'Status',
    'mass': 'Masse',
    'rev': 'Rev.',
    'comment': 'Kommentar',
    'custom': 'Benutzerdef.',
    'date': 'Datum',
    'created_by': 'Erstellt von',
    'subject': 'Betreff',
    'last_saved_by': 'Gespeichert von',
    'last_modified_time': 'Geändert am',
    'checked_by': 'Geprüft von',
    'project': 'Projekt',
    'manager': 'Manager',
    'company': 'Firma',
    'hyperlink_base': 'Hyperlink',
    'object_quantity': 'Objektmenge',
    'base_unit': 'Basiseinheit',
    'base_quantity': 'Basismenge',
    'bom_structure': 'Struktur',
}


def _col_header(key: str) -> str:
    return _BOM_HEADERS.get(key, key.replace('_', ' ').title())


def generate_or_update_bom(drawing_name: str,
                           bom_format: str = 'a4_portrait',
                           columns: list = None) -> dict:
    """
    Create or rebuild the B.O.M. table on the Stueckliste sheet.
    Returns {'success': bool, 'errors': [...], 'rows': int,
             'sheet': str, 'updated': bool}
    """
    from application.pycatia_scripts.com_objects import get_app_object
    from application.pycatia_scripts.settings import iso_5457, iso_standards
    import traceback

    result = {'success': False, 'errors': [], 'rows': 0,
              'sheet': '', 'updated': False}
    columns = columns or _DEFAULT_COLUMNS
    fmt = (bom_format or 'a4_portrait').lower().replace('-', '_')

    try:
        app = get_app_object()
        if not app:
            result['errors'].append('CATIA application is not running')
            return result

        # ---- find the drawing document ---------------------------------
        drawing_doc = None
        for i in range(app.documents.count):
            doc = app.documents.item(i + 1)
            if doc.name.lower() == drawing_name.lower() or \
               doc.name.lower().startswith(drawing_name.lower()):
                if doc.name.lower().endswith('.catdrawing'):
                    drawing_doc = doc
                    break
        if drawing_doc is None:
            result['errors'].append(f'Drawing not found: {drawing_name}')
            return result

        drawing = DrawingDocument(drawing_doc.com_object)
        sheets = drawing.sheets

        # ---- find or create the BOM sheet ------------------------------
        bom_sheet = _find_bom_sheet(sheets)
        created_new = False
        if bom_sheet is None:
            bom_sheet = sheets.add('Stueckliste')
            created_new = True
        result['sheet'] = bom_sheet.name

        # ---- format: paper size + orientation BEFORE force_update ------
        _apply_format(bom_sheet, fmt)
        bom_sheet.activate()
        bom_sheet.force_update()

        # ---- frame geometry from ISO_5457 ------------------------------
        iso_key = {'a4_portrait': 'A4-portrait',
                   'a4_landscape': 'A4-landscape',
                   'a3': 'A3'}.get(fmt, 'A4-portrait')
        spec = iso_5457.get(iso_key, {})
        space_w, space_h = spec.get('drawing_space_mm', [190, 267])
        borders = spec.get('borders_mm', {})
        other = borders.get('other_sides', 10)

        # ISO 5457 asymmetric borders:
        #   A4:        top=20, left/right/bottom=10
        #   A3 etc.:   left=20, top/right/bottom=10
        left_margin = borders.get('left', other)
        top_margin = borders.get('top', other)

        # Sheet dimensions (physical paper) — needed for top-Y coordinate
        sheet_dims = iso_standards['sheet_sizes'][iso_key][0]
        sheet_y = sheet_dims[1]

        # ---- delete ALL existing tables on this sheet (all views) ------
        removed = 0
        try:
            for v_i in range(1, bom_sheet.views.count + 1):
                view = bom_sheet.views.item(v_i)
                tables = view.tables
                if tables is None:
                    continue
                for t_i in range(tables.count, 0, -1):
                    try:
                        tables.item(t_i).delete()
                        removed += 1
                    except Exception:
                        try:
                            tables.delete(t_i)
                            removed += 1
                        except Exception:
                            pass
        except Exception as e:
            print(f'DEBUG: table cleanup issue: {e}')
        print(f'DEBUG: removed {removed} table(s)')
        bom_sheet.force_update()

        # ---- collect rows (activated components only) ------------------
        rows = _collect_bom_rows(app, columns)
        headers = [_col_header(k) for k in columns]
        n_cols = len(columns)
        n_rows = 1 + 1 + len(rows)          # title + header + data

        # ---- column widths: fixed small / content / flex-to-frame -----
        col_widths = _column_widths(columns, headers, rows, space_w)

        # ---- table origin: TOP-LEFT corner, inside inner frame --------
        # tables.add(x, y, ...) takes the top-left of the table.
        # Top inner frame edge = sheet_y - top_margin.
        table_h = (_TITLE_ROW_MM + _HEADER_ROW_MM
                   + len(rows) * _DATA_ROW_MM)
        x0 = left_margin
        y0 = sheet_y - top_margin           # top edge of inner frame

        view = bom_sheet.views.active_view
        tables = view.tables
        table = tables.add(x0, y0, n_rows, n_cols,
                           _DATA_ROW_MM, space_w / n_cols)
        try:
            table.name = 'BOM'
        except Exception:
            pass

        # ---- merged title row: 'Stückliste' centered -------------------
        try:
            table.merge_cells(1, 1, 1, n_cols)
        except Exception as e:
            print(f'DEBUG: merge_cells failed: {e}')
        table.set_cell_string(1, 1, 'Stückliste')
        for center_call in (
            lambda: table.set_cell_alignment(1, 1, 2, 2),
            lambda: table.set_cell_alignment(1, 1, 2),
            lambda: setattr(table.get_cell(1, 1), 'anchor_position', 2),
            lambda: setattr(table.get_cell(1, 1).com_object,
                            'anchor_position', 2),
        ):
            try:
                center_call()
                break
            except Exception:
                continue

        # ---- header row -------------------------------------------------
        for c, h in enumerate(headers, start=1):
            table.set_cell_string(2, c, h)

        # ---- data rows --------------------------------------------------
        for r, row in enumerate(rows, start=3):
            for c, val in enumerate(row, start=1):
                table.set_cell_string(r, c, str(val))

        # ---- apply row heights ------------------------------------------
        try:
            table.set_row_height(1, _TITLE_ROW_MM)
            table.set_row_height(2, _HEADER_ROW_MM)
            for r in range(3, n_rows + 1):
                table.set_row_height(r, _DATA_ROW_MM)
        except Exception as e:
            print(f'DEBUG: set_row_height failed: {e}')

        # ---- apply column widths ----------------------------------------
        for i, w in enumerate(col_widths, start=1):
            try:
                table.set_column_width(i, w)
            except Exception as e:
                print(f'DEBUG: set_column_width col {i}: {e}')
                break

        result['success'] = True
        result['rows'] = len(rows)
        result['updated'] = not created_new
        bom_sheet.force_update()
        return result

    except Exception as e:
        traceback.print_exc()
        result['errors'].append(f'generate_or_update_bom failed: {e}')
        return result


def _apply_format(sheet, fmt: str):
    """paper_size + orientation — orientation BEFORE force_update.
    A4-portrait -> orientation 0; A3/A4-landscape -> orientation 1."""
    paper_size_mapping = {
        'a4_portrait': 6, 'a4_landscape': 6, 'a3': 5,
        'a2': 4, 'a1': 3, 'a0': 2,
    }
    try:
        sheet.paper_size = paper_size_mapping.get(fmt, 6)
    except Exception as e:
        print(f'DEBUG: paper_size failed: {e}')
    try:
        sheet.orientation = 0 if fmt == 'a4_portrait' else 1
    except Exception as e:
        print(f'DEBUG: orientation failed: {e}')


def _find_bom_sheet(sheets):
    """Return the Stueckliste/B.O.M. sheet or None."""
    for i in range(1, sheets.count + 1):
        sh = sheets.item(i)
        if sh.name.lower() in BOM_SHEET_NAMES:
            return sh
    return None


def _find_linked_product(app, drawing_name: str):
    """Heuristic: CATProduct with same basename, else first open product."""
    prefix = drawing_name.lower().replace('.catdrawing', '')
    for i in range(app.documents.count):
        doc = app.documents.item(i + 1)
        n = doc.name.lower()
        if n.endswith('.catproduct') and \
                n.replace('.catproduct', '') == prefix:
            return doc.product
    for i in range(app.documents.count):
        doc = app.documents.item(i + 1)
        if doc.name.lower().endswith('.catproduct'):
            return doc.product
    return None


def _column_widths(columns, headers, rows, space_w: float) -> list:
    """Fixed widths for pos/quantity; content-based for the rest;
    'title' flexes to fill remaining frame width; everything
    scaled down if total exceeds space_w."""
    widths = []
    flex_idx = None
    for i, key in enumerate(columns):
        if key in _FIXED_WIDTHS:
            widths.append(float(_FIXED_WIDTHS[key]))
            continue
        longest = len(headers[i])
        for row in rows:
            longest = max(longest, len(str(row[i])))
        w = min(longest * _CHAR_MM + 4.0, _MAX_FLEX_MM)
        w = max(w, _MIN_FLEX_MM)
        widths.append(w)
        if key == _FLEX_KEY:
            flex_idx = i

    total = sum(widths)
    if flex_idx is not None:
        widths[flex_idx] = max(_MIN_FLEX_MM,
                               widths[flex_idx] + (space_w - total))
        total = sum(widths)

    if total > space_w:
        scale = space_w / total
        widths = [w * scale for w in widths]
    return widths


def _collect_bom_rows(app, columns) -> list:
    """Walk activated components of the linked product; collapse
    identical part numbers into a quantity count."""
    product = _find_linked_product(app, '')
    if product is None:
        print('DEBUG: no linked CATProduct found')
        return []

    counts = {}
    order = []
    try:
        products = product.products
        n = products.count
    except Exception:
        try:
            n = product.components.count
            products = product.components
        except Exception:
            n = 0
            products = None

    for i in range(1, n + 1):
        try:
            comp = products.item(i)
        except Exception:
            try:
                comp = products[i - 1]
            except Exception:
                continue
        try:
            if not _is_activated(comp):
                continue
            ref = comp.reference_product
            pname = getattr(ref, 'part_number', None) or comp.name
            cname = getattr(ref, 'name', None) or comp.name
            if pname not in counts:
                counts[pname] = {'count': 0, 'name': cname, 'ref': ref}
                order.append(pname)
            counts[pname]['count'] += 1
        except Exception as e:
            print(f'DEBUG: component {i} failed: {e}')

    rows = []
    for pos, pname in enumerate(order, start=1):
        info = counts[pname]
        rows.append([_col_value(k, pos, info['count'],
                                info['name'], info['ref'])
                     for k in columns])
    return rows


def _is_activated(comp) -> bool:
    """Best-effort activation check across pycatia/CATIA versions."""
    for attr in ('activate', 'activated', 'is_activated',
                 'shape_is_activated'):
        try:
            v = getattr(comp, attr)
            return bool(v() if callable(v) else v)
        except Exception:
            continue
    try:
        return comp.com_object.Activate
    except Exception:
        return True  # assume activated if we can't tell


def _col_value(key: str, pos: int, count: int, pname: str,
               reference) -> str:
    """Map a settings column key to a cell value."""
    if key == 'pos':
        return str(pos)
    if key in ('quantity', 'object_quantity'):
        return str(count)
    if key == 'title':
        return pname
    if key in ('part_number', 'part_number_2'):
        try:
            return str(reference.part_number)
        except Exception:
            return pname
    try:
        return str(getattr(reference, key))
    except Exception:
        return ''
