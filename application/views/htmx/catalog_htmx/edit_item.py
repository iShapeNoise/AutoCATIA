from flask import request, render_template

from application import app
from application.views.url_prefixes import htmx


@app.route(f'{htmx}/catalog/edit_item', methods=['POST'])
def htmx_catalog_edit_item():
    """Inert stub — Edit item behaviour not yet defined."""
    return ''
