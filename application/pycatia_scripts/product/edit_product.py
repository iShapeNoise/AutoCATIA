from application.pycatia_scripts.com_objects import get_app_object


def check_open_products():
    """Return names of open CATProduct documents only.

    A doc counts as product when it can be wrapped as ProductDocument
    AND cannot be wrapped as PartDocument (parts also expose .product,
    so the PartDocument check must come first).
    """
    from pycatia.product_structure_interfaces.product_document import ProductDocument
    from pycatia.mec_mod_interfaces.part_document import PartDocument

    try:
        application = get_app_object()
        if not application:
            return []

        product_names = []

        for i in range(application.documents.count):
            doc = application.documents.item(i + 1)

            # Parts also wrap as ProductDocument -> exclude them first
            try:
                PartDocument(doc.com_object).part
                continue
            except Exception:
                pass

            try:
                ProductDocument(doc.com_object).product
                product_names.append(doc.name.replace('.CATProduct', ''))
            except Exception:
                continue  # drawing or other document type

        return product_names
    except Exception:
        return []
