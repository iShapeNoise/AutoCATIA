import re
from pathlib import Path, PurePosixPath

from flask import request, render_template, send_file, abort

from application import app
from application.views.url_prefixes import htmx
from application.pycatia_scripts.settings import load_settings

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.bmp', '.gif'}
CAT_EXTS = {'.catpart': 'part', '.catproduct': 'product'}


def _catalog_cfg() -> dict:
    """Return the catalog section of settings with defaults applied."""
    defaults = {
        'root_path': '',
        'pattern': '',
        'thumbnail_x': 120,
        'thumbnail_y': 120,
        'name_as_label': True,
        'items_per_page': 24,
        'exclude_directories': '',
    }
    cfg = load_settings().get('catalog', {}) or {}
    return {**defaults, **cfg}


def _pattern_to_regex(pattern: str):
    """Convert a shape pattern like 'AA00_' into a regex.

    Letters in the pattern match any letter, digits match any digit,
    all other characters are matched literally.
    'AA00' -> ^[A-Za-z]{2}\\d{2}  (matches ZZ99, AB12, ...)
    """
    if not pattern:
        return None
    out = []
    for ch in pattern:
        if ch.isalpha():
            out.append('[A-Za-z]')
        elif ch.isdigit():
            out.append(r'\d')
        else:
            out.append(re.escape(ch))
    return re.compile('^' + ''.join(out))


def _excluded_dirs(cfg: dict) -> set:
    raw = cfg.get('exclude_directories', '') or ''
    return {d.strip().lower() for d in raw.split(',') if d.strip()}


def _find_image(scan_dir: Path, stem: str):
    """Return absolute path of an image sharing the item's stem, else None."""
    for ext in IMAGE_EXTS:
        candidate = scan_dir / f'{stem}{ext}'
        if candidate.is_file():
            return str(candidate)
    return None


def _scan_dir(root_path: Path, current_dir: str, query: str, page: int, cfg: dict):
    """Scan one directory level.

    Returns (subdirs, items, total, pages, warning).
    - subdirs: all child directories except names in exclude_directories
    - items:   files whose stem matches the pattern shape, grouped by stem
               prefix (before first '_'); product preferred over part
    """
    subdirs, items, warning = [], [], None
    per_page = int(cfg.get('items_per_page') or 24)
    rx = _pattern_to_regex(cfg.get('pattern', ''))
    excluded = _excluded_dirs(cfg)

    scan_dir = root_path / current_dir if current_dir else root_path
    if not scan_dir.is_dir():
        return [], [], 0, 1, f'Path not found: {scan_dir}'

    groups = {}
    for entry in sorted(scan_dir.iterdir(), key=lambda e: e.name.lower()):
        if entry.is_dir():
            if entry.name.lower() not in excluded:
                subdirs.append({
                    'name': entry.name,
                    'rel': entry.relative_to(root_path).as_posix(),
                })
            continue

        ext = entry.suffix.lower()
        if ext not in CAT_EXTS:
            continue

        stem = entry.stem
        if rx and not rx.match(stem):
            continue
        if query and query.lower() not in stem.lower():
            continue

        key = stem.split('_')[0]
        kind = CAT_EXTS[ext]
        # product wins over part for the same stem prefix
        if key not in groups or kind == 'product':
            groups[key] = {
                'name': stem,
                'path': str(entry),
                'rel': entry.relative_to(root_path).as_posix(),
                'kind': kind,
                'image': _find_image(scan_dir, stem),
            }

    all_items = list(groups.values())
    total = len(all_items)
    pages = max(1, -(-total // per_page))
    page = max(1, min(page, pages))
    items = all_items[(page - 1) * per_page: page * per_page]

    return subdirs, items, total, pages, warning


@app.route(f'{htmx}/catalog/find', methods=['POST'])
def htmx_catalog_find():
    cfg = _catalog_cfg()
    root_path = Path(cfg['root_path']) if cfg['root_path'] else None

    query = request.form.get('query', '').strip()
    current_dir = request.form.get('current_dir', '').strip().replace('\\', '/')
    selected = request.form.get('selected', '')
    try:
        page = int(request.form.get('page', 1))
    except ValueError:
        page = 1

    if not root_path or not root_path.is_dir():
        return render_template(
            'partials/catalog_grid.html',
            subdirs=[], items=[], total=0, page=1, pages=1,
            current_dir='', parent_dir='', scan_path=str(root_path or ''),
            cfg=cfg, selected=selected,
            warning='Catalog root path is not set or invalid — check Settings.',
        )

    subdirs, items, total, pages, warning = _scan_dir(
        root_path, current_dir, query, page, cfg)

    parent_dir = ''
    if current_dir:
        parent_dir = PurePosixPath(current_dir).parent.as_posix()
        if parent_dir == '.':
            parent_dir = ''

    return render_template(
        'partials/catalog_grid.html',
        subdirs=subdirs,
        items=items,
        total=total,
        page=page,
        pages=pages,
        current_dir=current_dir,
        parent_dir=parent_dir,
        scan_path=str(scan_dir := (root_path / current_dir if current_dir else root_path)),
        cfg=cfg,
        selected=selected,
        warning=warning,
    )


@app.route(f'{htmx}/catalog/thumbnail')
def htmx_catalog_thumbnail():
    path = request.args.get('path', '')
    if not path:
        abort(404)
    p = Path(path)
    if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
        abort(404)
    return send_file(p)
