from flask import render_template
from application import app
from application.pycatia_scripts.projects import load_projects, get_active_project


@app.route('/projects')
def projects():
    name, _ = get_active_project()
    return render_template(
        'projects.html',
        projects=load_projects(),
        active_project=name
    )
