"""
3. Master and detail, taken from the foreign key.

``set_master_source`` is called without naming a single column: the schema
already says that district.city_id points at city.id, so that is the link
that gets made. Move the master and every widget on the detail follows.

    python examples/03_master_detail.py
"""

import sys

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource
from dbwidgets.dbcontrols import DBGrid, DBNavigator, DBText

from demo_database import demo_database


def build(dbfile):
    db = DBSQLite(dbfile)
    db.extract()

    city = DataSet(db, "city", order_by='"name"')
    city_source = DataSource(city)
    city.open()

    district = DataSet(db, "district", order_by='"name"')
    district.set_master_source(city_source)      # no column names needed
    district_source = DataSource(district)
    district.open()

    window = QWidget()
    window.setWindowTitle("dbwidgets - master and detail")
    window.resize(760, 460)
    columns = QHBoxLayout(window)

    left = QVBoxLayout()
    left.addWidget(QLabel("Cities", window))
    left.addWidget(DBGrid(window, city_source, columns=["id", "name"]))
    left.addWidget(DBNavigator(window, city_source))
    columns.addLayout(left)

    right = QVBoxLayout()
    heading = QHBoxLayout()
    heading.addWidget(QLabel("Districts of", window))
    heading.addWidget(DBText(window, city_source, "name"))
    heading.addStretch(1)
    right.addLayout(heading)
    right.addWidget(DBGrid(window, district_source, columns=["id", "name"]))
    right.addWidget(DBNavigator(window, district_source))
    columns.addLayout(right)

    window.city, window.district = city, district
    window.sources = (city_source, district_source)
    return window


def main():
    app = QApplication(sys.argv)
    window = build(demo_database())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
