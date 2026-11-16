"""
HTMX endpoints for the Auto Drawings page.

IMPORTANT: keep CATIA / pycatia_scripts imports INSIDE the route functions
to avoid circular imports at module load time.
"""

import json
from pathlib import Path

from flask import request, render_template, Response
from werkzeug.utils import secure_filename

from application import app
from application.views.url_prefixes import htmx


# ─────────────────────────────────────────────────────────────
# Product path (auto-fill Ausgabeverzeichnis)
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/product_path', methods=['GET'])
def htmx_product_path():
    """Return an <input> with the directory of the selected product."""
    product_name = request.args.get('product_name')

    if not product_name:
        return '<input name="target_directory" type="text" class="form-control rounded-0" id="formTargetDirectory" value="">'

    from application.pycatia_scripts.product.edit_product import (
        get_product_path
    )
    product_path = get_product_path(product_name)
    directory = str(Path(product_path).parent) if product_path else ""

    return (
        f'<input name="target_directory" type="text" '
        f'class="form-control rounded-0" id="formTargetDirectory" '
        f'value="{directory}">'
    )


# ─────────────────────────────────────────────────────────────
# Layout files dropdown (Update button + load trigger)
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/layout_files', methods=['GET'])
def htmx_layout_files():
    """List all *-layout*.json files in the output folder."""
    target_directory = (request.args.get('target_directory') or '').strip()  # GET → request.args!
    selected_product = (request.args.get('selected_product') or '').strip()

    print(f"DEBUG layout_files: dir='{target_directory}' product='{selected_product}'")

    layout_files = []
    if target_directory:
        output_dir = Path(target_directory)
        if output_dir.exists():
            layout_files = sorted(p.name for p in output_dir.glob('*-layout*.json'))
            print(f"DEBUG layout_files: found {layout_files}")
        else:
            print(f"DEBUG layout_files: dir does not exist: {output_dir}")
    else:
        print("DEBUG layout_files: target_directory EMPTY")

    return render_template(
        'partials/layout_files.html',
        layout_files=layout_files,
        selected_product=selected_product
    )


# ─────────────────────────────────────────────────────────────
# Save layout (Overwrite / Copy / Cancel + auto-refresh)
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/save_layout', methods=['POST'])
def htmx_save_layout():
    """Save the editor's layout JSON into the output folder.

    Writes <selected_product>-layout.json. If the file already exists and
    no 'action' was chosen, renders a conflict partial offering
    Overwrite / Copy (name_1.json, ...) / Cancel. Successful saves return
    HX-Trigger: layoutSaved so the file dropdown can refresh.
    """
    layout_json = request.form.get('layout_json', '')
    target_directory = request.form.get('target_directory', '')
    selected_product = request.form.get('selected_product', '')
    action = request.form.get('action', '')  # '', 'overwrite', 'copy', 'cancel'

    if not selected_product:
        return render_template('partials/errors.html',
                               errors=['No product selected'])
    if not target_directory:
        return render_template('partials/errors.html',
                               errors=['No output folder specified'])
    if not layout_json.strip():
        return render_template('partials/errors.html',
                               errors=['Layout JSON is empty'])

    try:
        layout = json.loads(layout_json)
    except json.JSONDecodeError as e:
        return render_template('partials/errors.html',
                               errors=[f'Invalid JSON: {e}'])

    out_dir = Path(target_directory)
    if not out_dir.exists():
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            return render_template('partials/errors.html',
                                   errors=[f'Cannot create output folder: {e}'])

    base_name = secure_filename(selected_product)
    target_file = out_dir / f"{base_name}-layout.json"

    # Already exists -> ask Overwrite / Copy / Cancel
    if target_file.exists() and action not in ('overwrite', 'copy', 'cancel'):
        return render_template(
            'partials/layout_conflict.html',
            filename=target_file.name,
            layout_json=layout_json,
            target_directory=target_directory,
            selected_product=selected_product,
        )

    if action == 'cancel':
        return render_template('partials/success.html',
                               data='Save cancelled')

    if action == 'copy':
        counter = 1
        while True:
            candidate = out_dir / f"{base_name}-layout_{counter}.json"
            if not candidate.exists():
                target_file = candidate
                break
            counter += 1

    try:
        with open(target_file, 'w', encoding='utf-8') as f:
            json.dump(layout, f, indent=4, ensure_ascii=False)
        resp = Response(render_template(
            'partials/success.html',
            data=f'Layout saved: {target_file.name}'))
        resp.headers['HX-Trigger'] = 'layoutSaved'
        return resp
    except Exception as e:
        return render_template('partials/errors.html',
                               errors=[f'Could not save layout: {e}'])


# ─────────────────────────────────────────────────────────────
# Load layout into the editor (full textarea for outerHTML swap)
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/load_layout', methods=['POST'])
def htmx_load_layout():
    """Load a *-layout.json file into the layout editor.

    Returns a full <textarea id="layout_json"> element — the button must
    use hx-swap="outerHTML" targeting #layout_json. Swapping innerHTML on a
    textarea only changes defaultValue, which the browser ignores once the
    field was edited.
    """
    from html import escape

    layout_file_name = request.form.get('layout_file') or ""
    target_directory = request.form.get('target_directory') or ""

    if not layout_file_name:
        resp = Response(render_template(
            'partials/error.html',
            error='No layout file selected'), status=400)
        resp.headers['HX-Retarget'] = '#auto_drawings_message'
        resp.headers['HX-Reswap'] = 'innerHTML'
        return resp

    if not target_directory:
        resp = Response(render_template(
            'partials/error.html',
            error='No output folder specified'), status=400)
        resp.headers['HX-Retarget'] = '#auto_drawings_message'
        resp.headers['HX-Reswap'] = 'innerHTML'
        return resp

    layout_file = Path(target_directory) / layout_file_name
    if not layout_file.exists():
        resp = Response(render_template(
            'partials/error.html',
            error=f'File not found: {layout_file_name}'), status=404)
        resp.headers['HX-Retarget'] = '#auto_drawings_message'
        resp.headers['HX-Reswap'] = 'innerHTML'
        return resp

    try:
        with open(layout_file, 'r', encoding='utf-8') as f:
            layout = json.load(f)
        content = json.dumps(layout, indent=4, ensure_ascii=False)
    except Exception as e:
        resp = Response(render_template(
            'partials/error.html',
            error=f'Could not read layout file: {e}'), status=500)
        resp.headers['HX-Retarget'] = '#auto_drawings_message'
        resp.headers['HX-Reswap'] = 'innerHTML'
        return resp

    escaped = escape(content)
    return Response(
        f'<textarea id="layout_json" name="layout_json" '
        f'class="form-control" rows="15" style="display:none">'
        f'{escaped}</textarea>',
        mimetype='text/html'
    )

# ─────────────────────────────────────────────────────────────
# Browse template (native file dialog -> full <input> element)
# ────────────────────────────────────────────────────────────


@app.route(f'{htmx}/drawing/browse_template', methods=['GET'])
def htmx_browse_template():
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    root.update()
    path = filedialog.askopenfilename(
        parent=root,
        title='Select CATDrawing Template',
        filetypes=[('CATDrawing', '*.CATDrawing'), ('All files', '*.*')]
    )
    root.destroy()
    print(f"DEBUG: browse_template returned -> {path!r}")

    if not path:
        return '', 204  # cancelled — swap nothing

    # Escape for JS string context
    js_path = path.replace('\\', '\\\\').replace("'", "\\'")
    return (
        f"<script>document.getElementById('template_path').value = '{js_path}';</script>"
    )


# ─────────────────────────────────────────────────────────────
# Analyze drawing template -> layout JSON (outerHTML swap)
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/analyze_layout', methods=['POST'])
def htmx_analyze_layout():
    import json
    import traceback
    from html import escape

    from application.pycatia_scripts.drawing.drawing_analysis import (
        analyze_drawing_to_layout
    )

    template_path = (request.form.get('template_path') or '').strip()
    print(f"DEBUG: analyze form = {dict(request.form)}")

    if not template_path:
        return render_template('partials/errors.html',
                               errors=['No template file selected']), 400
    if not Path(template_path).exists():
        return render_template('partials/errors.html',
                               errors=[f'Template file not found: {template_path}']), 400

    try:
        layout = analyze_drawing_to_layout(template_path)
    except Exception as e:
        traceback.print_exc()   # ← full traceback in Flask console
        return render_template(
            'partials/errors.html',
            errors=[f'Analysis failed: {type(e).__name__}: {e}']
        ), 500

    json_str = json.dumps(layout, indent=2, ensure_ascii=False)
    return (
        f'<textarea name="layout_json" id="layout_json" hidden>{escape(json_str)}</textarea>'
    )


# ─────────────────────────────────────────────────────────────
# Generate drawing
# ─────────────────────────────────────────────────────────────

@app.route(f'{htmx}/drawing/generate', methods=['POST'])
def htmx_generate_drawing():
    """Generate a drawing from the selected product + layout JSON."""
    from application.pycatia_scripts.drawing.auto_drawings import (
        DrawingGenerator
    )

    selected_product = request.form.get('selected_product')
    target_directory = request.form.get('target_directory')
    active_param = request.form.get('active_param_name', 'Aktiv')
    layout_json = request.form.get('layout_json', '')

    if not selected_product:
        return render_template('partials/errors.html',
                               errors=['No product selected'])
    if not target_directory:
        return render_template('partials/errors.html',
                               errors=['No output folder specified'])

    try:
        layout = json.loads(layout_json) if layout_json.strip() else None
    except json.JSONDecodeError as e:
        return render_template('partials/errors.html',
                               errors=[f'Invalid layout JSON: {e}'])

    try:
        gen = DrawingGenerator(
            product_name=selected_product,
            active_param_name=active_param,
            layout=layout
        )
        active = gen.load_product()
        gen.create_drawing()
        out = Path(target_directory) / f"{selected_product}.CATDrawing"
        gen.save(str(out))
        return render_template(
            'partials/success.html',
            data=f'Drawing generated: {out.name} '
                 f'({len(active)} active parts)')
    except Exception as e:
        return render_template('partials/errors.html',
                               errors=[f'Generation failed: {e}'])
