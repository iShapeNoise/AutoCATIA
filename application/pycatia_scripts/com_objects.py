import subprocess
import time

from pycatia.in_interfaces.application import Application


def is_catia_running() -> bool:
    processes = subprocess.Popen(
        'tasklist', stdin=subprocess.PIPE,
        stderr=subprocess.PIPE, stdout=subprocess.PIPE).communicate()[0]
    return "CNEXT.exe" in str(processes)


def get_app_object(retries: int = 30, delay: float = 2.0) -> Application | None:
    """Attach to the RUNNING CATIA via the ROT. Never spawn a new session."""
    import win32com.client

    if not is_catia_running():
        return None

    for attempt in range(retries):
        try:
            raw_app = win32com.client.GetActiveObject("CATIA.Application")
            _ = raw_app.Documents.Count
            return Application(raw_app)
        except Exception as e:
            print(f"=== get_app_object attempt {attempt + 1}/{retries}: {e} ===")
            time.sleep(delay)

    return None
