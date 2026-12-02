from flask import request, render_template
from application import app
from application.views.url_prefixes import htmx
from application.support.documents import get_part_document
from pycatia import catia


def _activate(selected_part):
    caa = catia()
    for i in range(caa.documents.count):
        doc = caa.documents.item(i + 1)
        if doc.name in (selected_part,
                        selected_part.replace('.CATPart', ''),
                        selected_part + '.CATPart'):
            doc.activate()
            return True
    return False


@app.route(f'{htmx}/part/catalog_sections', methods=['POST'])
def htmx_catalog_sections():
    selected_part = request.form.get('selected_part')
    if not selected_part or not _activate(selected_part):
        return render_template('partials/errors.html',
                               errors=['Part not found in open documents'])
    pt_doc, errors = get_part_document()
    if errors:
        return render_template('partials/errors.html', errors=errors)

    steps = [
        {'title_key': 'pages.part.cat_create_parameters',
         'title': 'Create Parameters',
         'endpoint': '/htmx/part/cat/parameters'},
        {'title_key': 'pages.part.cat_add_geoset',
         'title': 'Add Geometric Set',
         'endpoint': '/htmx/part/cat/geoset'},
        {'title_key': 'pages.part.cat_add_point',
         'title': 'Add Point',
         'endpoint': '/htmx/part/cat/point'},
        {'title_key': 'pages.part.cat_point_params',
         'title': 'Add Parameters to Point',
         'endpoint': '/htmx/part/cat/point_params'},
        {'title_key': 'pages.part.cat_add_axis',
         'title': 'Add Axis system',
         'endpoint': '/htmx/part/cat/axis'},
        {'title_key': 'pages.part.cat_add_turns',
         'title': 'Add xyz Turns to selected bodies',
         'endpoint': '/htmx/part/cat/turns',
         'hint_before': True},
        {'title_key': 'pages.part.cat_add_translation',
         'title': 'Add Translation to selected Bodies',
         'endpoint': '/htmx/part/cat/translate'},
    ]
    return render_template('partials/catalog_sections.html',
                           selected_part=selected_part,
                           part_number=pt_doc.product.part_number,
                           steps=steps)


def _run(fn):
    if not _activate(request.form.get('selected_part')):
        return render_template('partials/errors.html',
                               errors=['Part not found in open documents'])
    try:
        output = fn(request.form.get('name'))
    except Exception as e:
        import traceback
        print(f'=== DEBUG: {traceback.format_exc()} ===')
        return render_template('partials/errors.html',
                               errors=[f'{fn.__name__} failed: {e}'])

    if output['errors']:
        return render_template('partials/errors.html', errors=output['errors'])
    if output['data']:
        return render_template('partials/success.html', data=output['data'])
    return render_template('partials/success.html', data='Done')


@app.route(f'{htmx}/part/cat/parameters', methods=['POST'])
def cat_parameters():
    from application.pycatia_scripts.part.catalog_preparation import create_parameters
    return _run(create_parameters)


@app.route(f'{htmx}/part/cat/geoset', methods=['POST'])
def cat_geoset():
    from application.pycatia_scripts.part.catalog_preparation import add_geometric_set
    return _run(add_geometric_set)


@app.route(f'{htmx}/part/cat/point', methods=['POST'])
def cat_point():
    from application.pycatia_scripts.part.catalog_preparation import add_point
    return _run(add_point)


@app.route(f'{htmx}/part/cat/point_params', methods=['POST'])
def cat_point_params():
    from application.pycatia_scripts.part.catalog_preparation import add_point_formulas
    return _run(add_point_formulas)


@app.route(f'{htmx}/part/cat/axis', methods=['POST'])
def cat_axis():
    from application.pycatia_scripts.part.catalog_preparation import add_axis_system
    return _run(add_axis_system)


@app.route(f'{htmx}/part/cat/turns', methods=['POST'])
def cat_turns():
    from application.pycatia_scripts.part.catalog_preparation import add_turns
    return _run(add_turns)


@app.route(f'{htmx}/part/cat/translate', methods=['POST'])
def cat_translate():
    from application.pycatia_scripts.part.catalog_preparation import add_axis_to_axis
    return _run(add_axis_to_axis)
