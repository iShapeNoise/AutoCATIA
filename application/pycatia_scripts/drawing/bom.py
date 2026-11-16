"""
B.O.M. (Stückliste) automation — script layer.

Detection + creation helpers for drawing BOMs. Flask routes live in
application/views/htmx/drawing_htmx/bom.py — nothing here may import
flask, app, or this module itself.
"""

from pycatia import catia
from pycatia.drafting_interfaces.drawing_document import DrawingDocument

from application.pycatia_scripts.common import get_output
from application.pycatia_scripts.com_objects import get_app_object


BOM_SHEET_NAMES = ('stueckliste', 'stückliste', 'b.o.m', 'bom', 'bill of materials')


def _iter_documents():
    """Yield all open documents, or empty if CATIA isn't running."""
    application = get_app_object()
    if not application:
        return
    documents = application.documents
    for i in range(documents.count):
        yield documents.item(i + 1)


def _find_drawing(drawing_name):
    """Find an open drawing by display name (name without .CATDrawing)."""
    for doc in _iter_documents():
        display_name = doc.name.replace('.CATDrawing', '').replace('.catdrawing', '')
        if display_name == drawing_name:
            return doc
    return None


def _sheet_has_tables(sheet) -> bool:
    """Check whether any view of the sheet contains a drawing table."""
    try:
        views = sheet.views
        for j in range(views.count):
            view = views.item(j + 1)
            tables = getattr(view, 'tables', None)
            if tables is not None and tables.count > 0:
                return True
    except Exception:
        pass
    return False


def find_bom_sheet(drawing_doc) -> bool:
    """Return True if the drawing has a Stueckliste/B.O.M. sheet with a table."""
    try:
        sheets = drawing_doc.sheets
        for i in range(sheets.count):
            sheet = sheets.item(i + 1)
            if sheet.name.lower() in BOM_SHEET_NAMES:
                if _sheet_has_tables(sheet):
                    return True
    except Exception as e:
        print(f'DEBUG: find_bom_sheet error: {e}')
    return False


def check_drawing_bom(drawing_name: str) -> bool:
    """
    Check if the named drawing already has a B.O.M./Stückliste.
    Returns True only if a matching sheet exists AND contains a table —
    otherwise the UI must show the Add button, not Edit.
    """
    try:
        doc = _find_drawing(drawing_name)
        if doc is None:
            print(f"DEBUG: drawing '{drawing_name}' not found among open documents")
            return False
        drawing_doc = DrawingDocument(doc.com_object)
        return find_bom_sheet(drawing_doc)
    except Exception as e:
        print(f'DEBUG: check_drawing_bom error: {e}')
        import traceback
        traceback.print_exc()
        return False


def get_drawing_bom_data(drawing_name: str) -> dict:
    """Read the BOM table contents for display in #bomTable."""
    output = get_output()
    try:
        doc = _find_drawing(drawing_name)
        if doc is None:
            output['errors'].append(f"Drawing '{drawing_name}' not found")
            return output

        drawing_doc = DrawingDocument(doc.com_object)
        sheets = drawing_doc.sheets

        for i in range(sheets.count):
            sheet = sheets.item(i + 1)
            if sheet.name.lower() not in BOM_SHEET_NAMES:
                continue
            views = sheet.views
            for j in range(views.count):
                view = views.item(j + 1)
                tables = getattr(view, 'tables', None)
                if tables is None or tables.count == 0:
                    continue
                rows = []
                for k in range(tables.count):
                    table = tables.item(k + 1)
                    for r in range(1, table.number_of_rows + 1):
                        row = []
                        for c in range(1, table.number_of_columns + 1):
                            row.append(table.get_cell_string(r, c))
                        rows.append(row)
                output['data']['sheet'] = sheet.name
                output['data']['rows'] = rows
                return output

        output['errors'].append('No BOM table found')
    except Exception as e:
        output['errors'].append(str(e))
    return output


def create_drawing_bom(drawing_name: str, selected_columns: list) -> dict:
    """
    Create the BOM — delegates to bom_sheet.generate_or_update_bom,
    which finds/creates the Stueckliste sheet, clears it and rebuilds
    the table (Pos / Count / Name / Norm-ArtNr / Material) from the
    linked product. selected_columns is accepted for backward compat
    but ignored — the table layout is fixed.
    """
    try:
        from application.pycatia_scripts.drawing.bom_sheet import generate_or_update_bom
        return generate_or_update_bom(drawing_name)
    except ImportError:
        output = get_output()
        output['errors'].append('bom_sheet.py not found — cannot generate B.O.M.')
        return output
    except Exception as e:
        output = get_output()
        output['errors'].append(str(e))
        return output


def edit_drawing_bom(drawing_name: str, selected_columns: list) -> dict:
    """
    'Update' = clear + regenerate — identical to create.
    """
    return create_drawing_bom(drawing_name, selected_columns)


def get_related_product_bom_data(drawing_name: str):
    """Get B.O.M. data from the product linked to the drawing.

    Used by the edit route to pre-fill the BOM table. Returns
    output['data'] = list of row dicts."""
    output = get_output()
    try:
        application = get_app_object()
        if not application:
            output['errors'].append('CATIA application is not running')
            return output

        drawing_doc = None
        for doc in application.documents:
            if doc.name == drawing_name:
                drawing_doc = doc
                break

        if not drawing_doc:
            output['errors'].append(f'Drawing {drawing_name} not found')
            return output

        # Find linked product via views
        from pycatia.drafting_interfaces.drawing_document import DrawingDocument
        drawing = DrawingDocument(drawing_doc.com_object)
        root_product = None
        for sheet in drawing.sheets:
            for view in sheet.views:
                try:
                    gen_view = getattr(view, 'generative_links', None)
                    if gen_view:
                        ref = gen_view.first_link
                        root_product = ref.product
                        break
                except Exception:
                    continue
            if root_product:
                break

        if not root_product:
            output['errors'].append('No linked product found in drawing')
            return output

        rows = []
        pos = 1
        for i in range(1, root_product.products.count + 1):
            comp = root_product.products.item(i)
            if not getattr(comp, 'activated', True):
                continue
            rows.append({
                'pos': pos,
                'part_number': getattr(comp, 'part_number', ''),
                'name': comp.name,
                'quantity': 1,
            })
            pos += 1

        output['data'] = rows
        return output

    except Exception as e:
        output['errors'].append(f'Failed to read product B.O.M.: {str(e)}')
        return output


def save_drawing_bom_changes(drawing_name: str, bom_data: list):
    """Write edited B.O.M. rows back into the drawing table."""
    output = get_output()

    try:
        application = get_app_object()
        if not application:
            output['errors'].append('CATIA application is not running')
            return output

        drawing_doc = None
        for doc in application.documents:
            if doc.name == drawing_name:
                drawing_doc = doc
                break

        if not drawing_doc:
            output['errors'].append(f'Drawing {drawing_name} not found')
            return output

        from pycatia.drafting_interfaces.drawing_document import DrawingDocument
        drawing = DrawingDocument(drawing_doc.com_object)

        # Find B.O.M. table on Stueckliste/B.O.M. sheet (or any sheet)
        bom_table = None
        for sheet in drawing.sheets:
            tables = getattr(sheet, 'tables', None)
            if tables is None:
                continue
            for table in tables:
                if 'BOM' in table.name or 'Stueckliste' in sheet.name \
                        or 'B.O.M.' in sheet.name:
                    bom_table = table
                    break
            if bom_table:
                break

        if not bom_table:
            output['errors'].append('B.O.M. table not found in drawing')
            return output

        for row_idx, row_data in enumerate(bom_data):
            for col_idx, value in enumerate(row_data.values()):
                cell = bom_table.get_cell(col_idx + 1, row_idx + 2)
                cell.text = str(value)

        drawing_doc.save()
        output['data'] = 'B.O.M. changes saved to drawing'
        return output

    except Exception as e:
        output['errors'].append(f'Failed to save B.O.M.: {str(e)}')
        return output
