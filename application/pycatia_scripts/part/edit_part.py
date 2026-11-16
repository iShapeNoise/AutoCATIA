from application.pycatia_scripts.com_objects import get_app_object


def check_open_parts():
    """Return names of open CATPart documents only."""
    from pycatia.mec_mod_interfaces.part_document import PartDocument

    try:
        application = get_app_object()
        if not application:
            return []

        part_names = []

        for i in range(application.documents.count):
            doc = application.documents.item(i + 1)

            try:
                PartDocument(doc.com_object).part   # succeeds only for CATPart
                part_names.append(doc.name.replace('.CATPart', ''))
            except Exception:
                continue

        return part_names
    except Exception:
        return []
