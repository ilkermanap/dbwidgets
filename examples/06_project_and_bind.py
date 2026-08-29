"""
6. One project file instead of setup code.

Everything the earlier examples built by hand can be described in
dbwidgets.json instead: the connection, the named sources, the master links
and the lookup fields. Project reads it, and the form asks for sources by
name.

    python examples/06_project_and_bind.py
"""

import json
import os
import sys
import tempfile

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from dbwidgets.dbcontrols import DBGrid, DBLookupComboBox, DBNavigator, DBText
from dbwidgets.project import Project

from demo_database import demo_database


def write_project(dbfile):
    """Write a project file describing the connection and the sources."""
    folder = tempfile.mkdtemp(prefix="dbwidgets-project-")
    path = os.path.join(folder, "dbwidgets.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({
            "database": {"driver": "sqlite", "filename": dbfile},
            "sources": {
                "city": {"table": "city", "order_by": '"name"'},
                "district": {
                    "table": "district",
                    "master": "city",
                    "order_by": '"name"',
                    "lookups": [{
                        "name": "city_name",
                        "key_field": "city_id",
                        "source": "city",
                        "lookup_key_field": "id",
                        "result_field": "name",
                    }],
                },
            },
        }, handle, indent=2, ensure_ascii=False)
    return path


def build(dbfile):
    project = Project(write_project(dbfile))

    window = QWidget()
    window.setWindowTitle("dbwidgets - from a project file")
    window.resize(720, 460)
    layout = QVBoxLayout(window)

    heading = QHBoxLayout()
    heading.addWidget(QLabel("City", window))
    heading.addWidget(DBLookupComboBox(
        window, list_source=project.sources["city"],
        key_field="id", list_field="name"), 1)
    heading.addWidget(DBText(window, project.sources["city"], "name"))
    layout.addLayout(heading)

    layout.addWidget(DBGrid(window, project.sources["district"],
                            columns=["id", "name", "city_name"]))
    layout.addWidget(DBNavigator(window, project.sources["district"]))

    window.project = project
    return window


def main():
    app = QApplication(sys.argv)
    window = build(demo_database())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
