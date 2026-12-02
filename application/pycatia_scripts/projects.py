from pathlib import Path
import json

ACTIVE_KEY = '_active'


def projects_file() -> Path:
    app_root = Path(__file__).parent.parent.parent
    userdata_path = Path(app_root, 'userdata')
    userdata_path.mkdir(exist_ok=True)
    return Path(userdata_path, 'projects')


def load_projects() -> dict:
    f = projects_file()
    if not f.exists():
        return {}
    try:
        with open(f, 'r', encoding='utf-8') as fh:
            return json.load(fh) or {}
    except Exception as e:
        print(f"=== DEBUG: load_projects error: {e} ===")
        return {}


def save_projects(projects: dict) -> bool:
    """Write projects dict to userdata/projects, creating the file if needed."""
    try:
        f = projects_file()          # also mkdirs userdata
        with open(f, 'w', encoding='utf-8') as fh:
            json.dump(projects, fh, indent=2, ensure_ascii=False)
        print(f"=== DEBUG: projects saved to {f} ===")
        return True
    except Exception as e:
        print(f"=== DEBUG: save_projects error: {e} ===")
        return False


def get_active_project() -> tuple:
    """Return (name, path) of the active project, or ('', '')."""
    projects = load_projects()
    name = projects.get(ACTIVE_KEY, '')
    if name and name in projects:
        data = projects[name]
        return name, data.get('path', '') if isinstance(data, dict) else str(data)
    for k, v in projects.items():
        if k == ACTIVE_KEY:
            continue
        return k, v.get('path', '') if isinstance(v, dict) else str(v)
    return '', ''


def get_active_project_path() -> str:
    return get_active_project()[1]


def set_active_project(name: str):
    projects = load_projects()
    projects[ACTIVE_KEY] = name
    save_projects(projects)
