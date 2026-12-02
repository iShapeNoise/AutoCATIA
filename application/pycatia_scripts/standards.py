from pathlib import Path
from application.pycatia_scripts.settings import read_json

_STANDARDS_DIR = Path(__file__).parent.parent / 'static' / 'standards'


def load_standard(name: str) -> dict:
    """Load a standard JSON file from application/static/standards/."""
    return read_json(Path(_STANDARDS_DIR, name)) or {}


# Module-level constants, loaded once at startup
iso_216 = load_standard('ISO_216')
iso_5457 = load_standard('ISO_5457')
iso_7200 = load_standard('ISO_7200')

# Convenience accessor matching the old settings shape
sheet_sizes = iso_216.get('sheet_sizes', {})
