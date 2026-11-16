"""
View layer — B.O.M. (Stückliste) HTMX endpoints for the Drawing » B.O.M. page.

IMPORTANT: all pycatia_scripts imports stay INSIDE the route functions —
module-level imports of automation scripts have repeatedly broken app
startup (ImportError / circular imports). Script layer:
application/pycatia_scripts/drawing/bom.py and bom_sheet.py
"""

from flask import request, render_template
from application import app
from application.views.url_prefixes import htmx


def extract_bom_data_from_form(form_data):
    """Extract B.O.M. row data from form submission (bom_data_<row>_<col>)."""
    bom_data = []

    row_keys = {}
    for key in form_data.keys():
        if key.startswith('bom_data_'):
            parts = key.split('_')
            if len(parts) >= 4:
                row_index = int(parts[2])
                column = '_'.join(parts[3:])

                if row_index not in row_keys:
                    row_keys[row_index] = {}
                row_keys[row_index][column] = form_data[key]

    for row_index in sorted(row_keys.keys()):
        bom_data.append(row_keys[row_index])

    return bom_data


# ── Dropdown: open drawings ─────────────────────────────────────────
@app.route(f'{htmx}/drawing/bom/drawings', methods=['GET'])
def htmx_drawing_bom_drawings():
    """Get list of open CATIA drawings → <option> list for #drawingSelect"""
    from application.pycatia_scripts.com_objects import get_app_object

    application = get_app_object()
    if not application:
        return ('<option value="">No Drawing found. '
                'Please open a Drawing in Catia to proceed!</option>')

    drawings = []
    documents = application.documents

    for i in range(documents.count):
        doc = documents.item(i + 1)
        if doc.name.endswith('.CATDrawing'):
            drawings.append({
                'name': doc.name,
                'part_number': doc.name.replace('.CATDrawing', '')
            })

    if not drawings:
        return ('<option value="">No Drawing found. '
                'Please open a Drawing in Catia to proceed!</option>')

    options = []
    if len(drawings) == 1:
        options.append(
            f'<option value="{drawings[0]["part_number"]}" selected>'
            f'{drawings[0]["name"]}</option>')
    else:
        options.append('<option value="" selected>Select Drawing</option>')
        for drawing in drawings:
            options.append(
                f'<option value="{drawing["part_number"]}">'
                f'{drawing["name"]}</option>')

    return '\n'.join(options)


# ── Check: does a Stueckliste/B.O.M. sheet with a table exist? ──────
def _drawing_has_bom_sheet(drawing_name: str) -> bool:
    """True if the drawing contains a 'Stueckliste'/'B.O.M.' sheet
    that holds at least one table."""
    from application.pycatia_scripts.com_objects import get_app_object
    from pycatia.drafting_interfaces.drawing_document import DrawingDocument

    application = get_app_object()
    if not application:
        return False

    documents = application.documents
    target_doc = None
    for i in range(documents.count):
        doc = documents.item(i + 1)
        display_name = doc.name.replace('.CATDrawing', '').replace('.catdrawing', '')
        if display_name == drawing_name or doc.name == drawing_name:
            target_doc = doc
            break

    if target_doc is None:
        return False

    drawing_document = DrawingDocument(target_doc.com_object)
    sheets = drawing_document.sheets

    for i in range(1, sheets.count + 1):
        sheet = sheets.item(i)
        if sheet.name.lower() not in ('stueckliste', 'stückliste', 'b.o.m.', 'bom'):
            continue
        # Sheet found — does it contain a table?
        for j in range(1, sheet.views.count + 1):
            view = sheet.views.item(j)
            try:
                if view.tables.count > 0:
                    return True
            except Exception:
                continue
    return False


@app.route(f'{htmx}/drawing/bom/check', methods=['GET'])
def htmx_drawing_bom_check():
    """Check if B.O.M. exists → render Add/Edit action partial"""
    drawing_name = (request.args.get('drawing')
                    or request.args.get('selected_drawing')
                    or '').strip()

    if not drawing_name:
        return ''

    try:
        has_bom = _drawing_has_bom_sheet(drawing_name)
    except Exception as e:
        print(f'DEBUG: bom check failed: {e}')
        has_bom = False

    # partial needs settings for the bom-column checkboxes
    from application.pycatia_scripts.settings import settings_data

    return render_template('partials/bom_actions.html',
                           drawing_name=drawing_name,
                           has_bom=has_bom,
                           settings=settings_data)


# ── Unified generate/update — calls bom_sheet.py ────────────────────
@app.route(f'{htmx}/drawing/bom/generate', methods=['POST'])
def htmx_drawing_bom_generate():
    """Create or rebuild the Stueckliste sheet from the linked product."""
    import traceback
    from application.pycatia_scripts.drawing.bom_sheet import generate_or_update_bom

    drawing_name = (request.form.get('drawing_name')
                    or request.form.get('drawing')
                    or '').strip()
    mode = request.form.get('mode', '')

    print(f'DEBUG: bom generate form = {dict(request.form)}')

    if not drawing_name:
        return '<div class="alert alert-danger">No drawing selected</div>'

    try:
        result = generate_or_update_bom(drawing_name)
    except Exception:
        traceback.print_exc()
        return ('<div class="alert alert-danger">B.O.M. generation failed '
                '— see console.</div>')

    if result['errors']:
        error_html = '<div class="alert alert-danger">'
        for error in result['errors']:
            error_html += f'{error}<br>'
        error_html += '</div>'
        return error_html

    verb = 'updated' if (mode == 'edit' or result.get('updated')) else 'created'
    return (f'<div class="alert alert-success">Stückliste {verb} — '
            f'{result.get("rows", "?")} positions on sheet '
            f'"{result.get("sheet", "Stueckliste")}".</div>')


# ── Legacy routes (kept for the old product-BOM workflow) ───────────
@app.route(f'{htmx}/drawing/bom/create', methods=['POST'])
def htmx_drawing_bom_create():
    """Create new B.O.M. for drawing (legacy column-based flow)"""
    from application.pycatia_scripts.drawing.bom import (
        create_drawing_bom,
        get_related_product_bom_data,
    )

    drawing_name = (request.form.get('drawing_name')
                     or request.form.get('drawing', '')).strip()
    columns = request.form.getlist('columns')
    sheet_format = request.form.get('bom_sheet_format', 'a4_portrait')  

    from application.pycatia_scripts.drawing.bom_sheet import generate_or_update_bom
    result = generate_or_update_bom(drawing_name, columns, sheet_format)

    if result['errors']:
        error_html = '<div class="alert alert-danger">'
        for error in result['errors']:
            error_html += f'{error}<br>'
        error_html += '</div>'
        return error_html

    return render_template('partials/bom_actions.html',
                           drawing_name=drawing_name,
                           has_bom=has_bom,
                           settings=settings_data)


@app.route(f'{htmx}/drawing/bom/edit', methods=['POST'])
def htmx_drawing_bom_edit():
    """'Edit' = rebuild the Stueckliste from the linked product."""
    return htmx_drawing_bom_generate()


@app.route(f'{htmx}/drawing/bom/save', methods=['POST'])
def htmx_drawing_bom_save():
    """Save B.O.M. changes to CATIA drawing"""
    from application.pycatia_scripts.drawing.bom import save_drawing_bom_changes

    drawing_name = request.form.get('drawing')
    bom_data = extract_bom_data_from_form(request.form)

    if not drawing_name:
        return '<div class="alert alert-danger">No drawing selected</div>'

    result = save_drawing_bom_changes(drawing_name, bom_data)

    if result['errors']:
        error_html = '<div class="alert alert-danger">'
        for error in result['errors']:
            error_html += f'{error}<br>'
        error_html += '</div>'
        return error_html

    return '<div class="alert alert-success">B.O.M. saved successfully to CATIA</div>'
