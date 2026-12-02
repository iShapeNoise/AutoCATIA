from pathlib import Path

from flask import render_template, request, jsonify
from pycatia.in_interfaces.document import Document
from pycatia.mec_mod_interfaces.part_document import PartDocument
from pycatia.drafting_interfaces.drawing_document import DrawingDocument
from pycatia.product_structure_interfaces.product_document import ProductDocument
from pycatia.exception_handling.exceptions import CATIAApplicationException

from application import app
from application.pycatia_scripts.the_document import PTActiveDocument
from application.pycatia_scripts.projects import get_active_project_path
from application.views.url_prefixes import htmx


@app.route(f'{htmx}/document/path', methods=['GET'])
def htmx_document_path():
    """
    returns the directory path of current active document as a form input.
    Falls back to the active project path, then empty.
    """

    try:
        pt_active_document = PTActiveDocument()
        pt_document = pt_active_document.active_document
        target_path = Path(pt_document.full_name).parent
        if str(target_path) == ".":
            target_path = ""
    except CATIAApplicationException:
        target_path = ""

    if not target_path:
        target_path = get_active_project_path()

    return render_template(
        'partials/form_input_path.html',
        target_path=target_path
    )


@app.route(f'{htmx}/browse_directory', methods=['GET'])
def htmx_browse_directory():
    """Open a native folder picker starting at the active project path."""
    initial = request.args.get('initial', '') or get_active_project_path()
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        path = filedialog.askdirectory(initialdir=initial or None)
        root.destroy()
    except Exception as e:
        print(f"=== DEBUG: browse_directory failed: {e} ===")
        path = ''
    return jsonify({'path': path or ''})
