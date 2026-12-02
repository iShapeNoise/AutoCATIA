from pathlib import Path

from flask import render_template

from application import app
from application.pycatia_scripts.language import lang_manager
from application.views.htmx.catalog_htmx.find import _scan_dir, _catalog_cfg


def _open_documents(exclude_root: Path | None = None):
    """Names of open CATProduct documents, excluding files under exclude_root."""
    try:
        from application.pycatia_scripts.com_objects import get_app_object
        from pycatia.product_structure_interfaces.product_document import ProductDocument
        from pycatia.mec_mod_interfaces.part_document import PartDocument

        application = get_app_object()
        if not application:
            return []

        names = []
        for i in range(application.documents.count):
            doc = application.documents.item(i + 1)

            # Skip documents that live inside the catalog root
            if exclude_root is not None:
                try:
                    doc_path = Path(doc.full_name).resolve()
                    if doc_path.is_relative_to(exclude_root):
                        continue
                except Exception:
                    pass  # unsaved doc (no full_name) — keep it

            try:
                PartDocument(doc.com_object).part
                continue  # it's a CATPart
            except Exception:
                pass

            try:
                ProductDocument(doc.com_object).product
                names.append(doc.name.replace('.CATProduct', ''))
            except Exception:
                continue

        return names
    except Exception:
        return []


@app.route('/catalog')
def catalog():
    cfg = _catalog_cfg()
    root_path = Path(cfg['root_path']) if cfg['root_path'] else None

    warning = None
    subdirs, items, total, pages = [], [], 0, 1

    if not root_path:
        warning = lang_manager.t('pages.catalog.no_root', 'No catalog root path set — configure it in Settings.')
    elif not root_path.is_dir():
        warning = lang_manager.t('pages.catalog.path_invalid', 'Catalog path is not a directory.')
    else:
        subdirs, items, total, pages, warning = _scan_dir(root_path, '', '', 1, cfg)

    return render_template(
        'catalog.html',
        subdirs=subdirs,
        items=items,
        total=total,
        page=1,
        pages=pages,
        current_dir='',
        parent_dir='',
        scan_path=str(root_path) if root_path else '',
        cfg=cfg,
        warning=warning,
        open_docs=_open_documents(exclude_root=root_path),
    )
