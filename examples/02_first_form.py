"""
2. A first form: a grid, a navigator and two editors.

Three widgets, one data source, no signals wired by hand. Selecting a row in
the grid moves the editors, the navigator drives the same record, and typing
in an editor puts the dataset into edit mode.

    python examples/02_first_form.py
"""

import sys

from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QVBoxLayout,
    QWidget,
)

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource
from dbwidgets.dbcontrols import DBEdit, DBGrid, DBNavigator

from demo_database import demo_database


def build(dbfile):
    db = DBSQLite(dbfile)
    db.extract()

    # the dataset holds the records, the source is what widgets attach to
    dataset = DataSet(db, "city", order_by='"name"')
    source = DataSource(dataset)
    dataset.open()

    window = QWidget()
    window.setWindowTitle("dbwidgets - a first form")
    window.resize(520, 420)
    layout = QVBoxLayout(window)

    layout.addWidget(DBGrid(window, source, columns=["id", "name"]))
    layout.addWidget(DBNavigator(window, source))

    form = QFormLayout()
    form.addRow("id", DBEdit(window, source, "id", read_only=True))
    form.addRow("name", DBEdit(window, source, "name"))
    layout.addLayout(form)

    # keep a reference: a dataset that is garbage collected stops updating
    window.dataset = dataset
    window.source = source
    return window


def main():
    app = QApplication(sys.argv)
    window = build(demo_database())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
