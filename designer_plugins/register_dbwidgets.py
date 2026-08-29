"""
The file Qt Designer runs to load the dbwidgets controls.

Three things about the way Qt Designer loads a Python plugin shape this
file, and all three are easy to trip over:

* it executes **every** Python file in the directory named by
  ``PYSIDE_DESIGNER_PLUGINS``, so that directory must contain nothing else.
  Point it at this folder, never at the repository, or Designer will run the
  demo applications and hang::

      PYSIDE_DESIGNER_PLUGINS=/path/to/dbwidgets/designer_plugins pyside6-designer

* it runs the file without setting ``__file__``, so the repository has to be
  found through the environment instead.

* it runs the file with separate globals and locals, so a function defined
  here cannot see the imports above it. Everything below is therefore
  straight line code.

The work itself is in :mod:`dbwidgets.designer_plugin`.
"""

import os
import sys

try:
    import dbwidgets                                  # noqa: F401
except ImportError:
    _root = ""
    for _entry in os.environ.get("PYSIDE_DESIGNER_PLUGINS", "").split(os.pathsep):
        if _entry.strip():
            _root = os.path.dirname(os.path.abspath(_entry.strip()))
            break
    if _root and _root not in sys.path:
        sys.path.insert(0, _root)

from dbwidgets import designer_plugin                 # noqa: E402,F401
