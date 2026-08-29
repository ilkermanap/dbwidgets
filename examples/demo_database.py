"""A private copy of test.db, so the examples can edit freely.

Every example calls :func:`demo_database`. It copies the database that ships
with the repository to a temporary file, so running an example, inserting a
record and deleting it again never touches the file under version control.
"""

import atexit
import os
import shutil
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def demo_database():
    """Return the path of a throwaway copy of ``test.db``."""
    handle, path = tempfile.mkstemp(prefix="dbwidgets-example-", suffix=".db")
    os.close(handle)
    shutil.copy(os.path.join(ROOT, "test.db"), path)
    atexit.register(lambda: os.path.exists(path) and os.remove(path))
    return path
