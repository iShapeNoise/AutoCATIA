from pathlib import Path

from flask import request, render_template
from application import app
from application.views.url_prefixes import htmx
from application.pycatia_scripts.projects import get_active_project_path


def _find_product_document(documents, selected_product):
    """Locate the selected product among open CATIA documents."""
    for i in range(documents.count):
        test_doc = documents.item(i + 1)
        doc_name = test_doc.name
        print(f"=== DEBUG: Checking document: {doc_name} ===")
        if (doc_name == selected_product or
                doc_name == selected_product.replace('.CATProduct', '') or
                doc_name == selected_product + '.CATProduct'):
            print(f"=== DEBUG: Found matching document: {doc_name} ===")
            return test_doc
    return None


def _collect_rows(product, documents):
    """Build the document rows for the partial.

    child.reference_product.parent is an AnyObject without full_name/path,
    so resolve each child against the open documents collection by name.
    """
    rows = []
    for i in range(1, product.products.count + 1):
        child = product.products.item(i)
        try:
            ref_doc = child.reference_product.parent
            ref_name = ref_doc.name
            print(f"=== DEBUG: Child {i}: {ref_name} ===")

            # Find the real Document object in open documents by name
            doc = None
            for j in range(documents.count):
                test_doc = documents.item(j + 1)
                if test_doc.name == ref_name:
                    doc = test_doc
                    break

            path = ''
            saved = None
            if doc is not None:
                try:
                    path = str(doc.full_name)      # raises if never saved
                except Exception as e1:
                    print(f"=== DEBUG: full_name failed for {ref_name}: {e1} ===")
                try:
                    saved = doc.saved
                except Exception as e2:
                    print(f"=== DEBUG: saved failed for {ref_name}: {e2} ===")
            else:
                print(f"=== DEBUG: {ref_name} not found in open documents ===")

            print(f"=== DEBUG: {ref_name} -> '{path}' ===")
            rows.append({'filename': ref_name, 'path': path, 'saved': saved})
        except Exception as ce:
            print(f"=== DEBUG: Child {i} failed: {ce} ===")
            rows.append({'filename': child.part_number, 'path': '', 'saved': None})
    return rows


@app.route(f'{htmx}/product/load_documents', methods=['POST'])
def htmx_load_product_documents():
    selected_product = request.form.get('selected_product')
    print(f"=== DEBUG: load_documents for: {selected_product} ===")

    if not selected_product:
        return render_template('partials/product_documents.html',
                               documents=[], selected_product=selected_product,
                               errors=['No product selected'])

    try:
        from application.pycatia_scripts.com_objects import get_app_object
        application = get_app_object()
        documents = application.documents
        print(f"=== DEBUG: {documents.count} open documents ===")

        doc = _find_product_document(documents, selected_product)
        if not doc:
            return render_template('partials/product_documents.html',
                                   documents=[], selected_product=selected_product,
                                   errors=[f'Product "{selected_product}" not found'])

        doc.activate()
        product = doc.product
        print(f"=== DEBUG: Child count: {product.products.count} ===")

        rows = _collect_rows(product, documents)
        print(f"=== DEBUG: Returning {len(rows)} document rows ===")

        return render_template('partials/product_documents.html',
                               documents=rows, selected_product=selected_product,
                               errors=[])
    except Exception as e:
        import traceback
        print(f"=== DEBUG: load_documents error: {e} ===")
        print(f"=== DEBUG: {traceback.format_exc()} ===")
        return render_template('partials/product_documents.html',
                               documents=[], selected_product=selected_product,
                               errors=[f'Error loading documents: {e}'])


@app.route(f'{htmx}/product/save_documents', methods=['POST'])
def htmx_product_save_documents():
    selected_product = request.form.get('selected_product')
    save_all = request.form.get('save_all')
    selected = set(request.form.getlist('save_doc'))
    print(f"=== DEBUG: save_documents product={selected_product} "
          f"save_all={save_all} selected={selected} ===")

    try:
        from application.pycatia_scripts.com_objects import get_app_object
        application = get_app_object()
        documents = application.documents

        doc = _find_product_document(documents, selected_product)
        if not doc:
            return render_template('partials/product_documents.html',
                                   documents=[], selected_product=selected_product,
                                   errors=[f'Product "{selected_product}" not found'])

        doc.activate()
        product = doc.product
        project_dir = get_active_project_path()
        for i in range(documents.count):
            d = documents.item(i + 1)
            if d.name in selected:
                new_dir = request.form.get(f'path_{d.name}', '').strip() or project_dir
                if new_dir:
                    d.save_as(str(Path(new_dir) / d.name))
                else:
                    d.save()

        rows = _collect_rows(product, documents)
        return render_template('partials/product_documents.html',
                               documents=rows, selected_product=selected_product,
                               errors=[])
    except Exception as e:
        import traceback
        print(f"=== DEBUG: save_documents error: {e} ===")
        print(f"=== DEBUG: {traceback.format_exc()} ===")
        return render_template('partials/product_documents.html',
                               documents=[], selected_product=selected_product,
                               errors=[f'Error saving documents: {e}'])
