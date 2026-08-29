"""
7. A form drawn in Qt Designer.

city_form.ui was laid out in Designer. No table name and no column name
appear below: the form says which source each widget wants, the project file
says what those sources are, and bind puts the two together.

Note that the .ui is loaded, not compiled. pyside6-uic drops properties it
does not recognise, so dataSourceName and dataField would never reach the
generated Python; ui_loader keeps them because it builds the real classes.

    python examples/07_designer_form.py
"""

import os
import sys

from PySide6.QtWidgets import QApplication

from dbwidgets.binding import bind, ui_loader
from dbwidgets.project import Project

from demo_database import demo_database
from importlib import import_module

write_project = import_module("06_project_and_bind").write_project

HERE = os.path.dirname(os.path.abspath(__file__))


def build(dbfile):
    project = Project(write_project(dbfile))

    form = ui_loader().load(os.path.join(HERE, "city_form.ui"))
    bound = bind(form, project.sources)
    print(f"{len(bound)} widgets bound to {sorted(project.sources)}")

    form.project = project
    return form


def main():
    app = QApplication(sys.argv)
    form = build(demo_database())
    form.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
