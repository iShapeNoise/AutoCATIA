from pathlib import Path

from flask import request, render_template

from application import app
from application.views.url_prefixes import htmx


@app.route(f'{htmx}/catalog/add_item', methods=['POST'])
def htmx_catalog_add_item():
    """Insert the selected catalog file into the selected open CATProduct."""
    file_path = request.form.get('path', '').strip()
    open_doc = request.form.get('open_doc', '').strip()

    if not file_path:
        return render_template('partials/errors.html',
                               errors=['No catalog item selected'])
    if not open_doc:
        return render_template('partials/errors.html',
                               errors=['No target product selected'])

    path = Path(file_path)
    if not path.is_file():
        return render_template('partials/errors.html',
                               errors=[f'File not found: {file_path}'])

    try:
        from application.pycatia_scripts.com_objects import get_app_object
        from pycatia.product_structure_interfaces.product_document import ProductDocument

        application = get_app_object()
        if not application:
            return render_template('partials/errors.html',
                                   errors=['Could not access CATIA. Is it running?'])

        documents = application.documents

        # Find the target product among open documents — iterate Document
        # objects, never the name strings (same pattern as
        # htmx_load_product_properties)
        target_doc = None
        for i in range(documents.count):
            doc = documents.item(i + 1)
            doc_name = doc.name
            if (doc_name == open_doc or
                    doc_name == open_doc.replace('.CATProduct', '') or
                    doc_name == open_doc + '.CATProduct'):
                target_doc = doc
                break

        if not target_doc:
            return render_template(
                'partials/errors.html',
                errors=[f'Product "{open_doc}" not found in open documents'])

        product_document = ProductDocument(target_doc.com_object)
        product = product_document.product

        # Check whether the file is already open — if so, reuse it and
        # do NOT close it afterwards (it belongs to the user's session)
        new_doc = None
        already_open = False
        for i in range(documents.count):
            doc = documents.item(i + 1)
            try:
                if Path(doc.full_name).resolve() == path.resolve():
                    new_doc = doc
                    already_open = True
                    break
            except Exception:
                continue

        # Open only if not already in the session
        if new_doc is None:
            new_doc = documents.open(str(path))

        try:
            product.products.add_external_component(new_doc)
            product.update()
        finally:
            # Close the document we opened — the component keeps a
            # reference to the file on disk, not the open document
            if new_doc is not None and not already_open:
                try:
                    new_doc.close()
                except Exception as e:
                    print(f'=== DEBUG: Could not close {path.name}: {e} ===')

        return render_template(
            'partials/success.html',
            data=f'Added "{path.name}" to "{open_doc}"')

    except Exception as e:
        import traceback
        print(f'=== DEBUG: add_item traceback: {traceback.format_exc()} ===')
        return render_template('partials/errors.html',
                               errors=[f'Error adding item: {str(e)}'])
