from flask import request, render_template
from application import app
from application.views.url_prefixes import htmx
from application.pycatia_scripts.projects import (
    load_projects, save_projects, set_active_project, ACTIVE_KEY,
)


def _render(message='', message_type='success'):
    projects = load_projects()
    active = projects.get(ACTIVE_KEY, '')
    return render_template(
        'partials/projects.html',
        projects=projects,
        active_project=active,
        message=message,
        message_type=message_type,
    )


@app.route(f'{htmx}/projects/add', methods=['POST'])
def htmx_projects_add():
    name = request.form.get('project_name', '').strip()
    path = request.form.get('project_path', '').strip()
    print(f"=== DEBUG: projects/add name={name!r} path={path!r} ===")

    if not name:
        return _render('Please enter a project name', 'danger')

    projects = load_projects()
    projects[name] = {'path': path}
    if not save_projects(projects):
        return _render('Error: could not write userdata/projects', 'danger')
    return _render(f'Project "{name}" added')


@app.route(f'{htmx}/projects/rename', methods=['POST'])
def htmx_projects_rename():
    old = request.form.get('project_select', '').strip()
    new = request.form.get('new_name', '').strip()
    path = request.form.get('new_path', '').strip()
    print(f"=== DEBUG: projects/rename {old!r} -> {new!r} path={path!r} ===")

    projects = load_projects()
    if not old or old not in projects:
        return _render('Please choose a project', 'danger')
    if not new:
        return _render('Please enter a new name', 'danger')

    data = projects.pop(old)
    old_path = data.get('path', '') if isinstance(data, dict) else str(data)
    projects[new] = {'path': path or old_path}
    if projects.get(ACTIVE_KEY) == old:
        projects[ACTIVE_KEY] = new
    if not save_projects(projects):
        return _render('Error: could not write userdata/projects', 'danger')
    return _render(f'Project renamed to "{new}"')


@app.route(f'{htmx}/projects/delete', methods=['POST'])
def htmx_projects_delete():
    name = request.form.get('delete_name', '').strip() or \
           request.form.get('project_select', '').strip()
    print(f"=== DEBUG: projects/delete name={name!r} ===")

    projects = load_projects()
    if not name or name not in projects:
        return _render('Please choose a project', 'danger')

    projects.pop(name)
    if projects.get(ACTIVE_KEY) == name:
        projects.pop(ACTIVE_KEY, None)
    if not save_projects(projects):
        return _render('Error: could not write userdata/projects', 'danger')
    return _render(f'Project "{name}" deleted')


@app.route(f'{htmx}/projects/select', methods=['POST'])
def htmx_projects_select():
    name = request.form.get('project_select', '').strip()
    projects = load_projects()
    if name in projects:
        set_active_project(name)
        return _render(f'Active project: "{name}"')
    return _render('Please choose a project', 'danger')
