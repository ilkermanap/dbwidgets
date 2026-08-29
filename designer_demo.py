"""
Running a form that was laid out in Qt Designer.

``designer_demo.ui`` holds dbwidgets controls whose ``dataSourceName`` and
``dataField`` were set in Designer. Nothing in this file names a table or a
column: the form says which source it wants, ``dbwidgets.json`` says what
those sources are, and :func:`dbwidgets.binding.bind` puts the two together.

To lay the form out with live data in it::

    PYSIDE_DESIGNER_PLUGINS=. pyside6-designer designer_demo.ui
"""

import os
import shutil
import sys

from PySide6.QtWidgets import QApplication

from dbwidgets.binding import bind, ui_loader
from dbwidgets.project import Project


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    # work on a copy, so the demo can edit records without touching test.db
    shutil.copy(os.path.join(here, "test.db"), os.path.join(here, "demo.db"))

    app = QApplication(sys.argv)

    # the .ui is loaded rather than compiled, because pyside6-uic drops the
    # properties Designer wrote for the custom widgets
    form = ui_loader().load(os.path.join(here, "designer_demo.ui"))

    project = Project(os.path.join(here, "dbwidgets.json"))
    project.db.filename = None                    # already connected
    bound = bind(form, project.sources)
    print(f"{len(bound)} widget bound to {sorted(project.sources)}")

    form.show()
    result = app.exec()
    os.remove(os.path.join(here, "demo.db"))
    return result


if __name__ == "__main__":
    sys.exit(main())
