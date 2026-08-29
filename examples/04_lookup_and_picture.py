"""
4. Lookups and pictures.

DBLookupComboBox has two jobs. Without a data field it selects the record of
the list it is filled from, which makes it a master picker. With one it edits
a foreign key of some other record. Both are here, and so is DBImage reading
a blob column.

    python examples/04_lookup_and_picture.py
"""

import sys

from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource
from dbwidgets.dbcontrols import (
    DBEdit,
    DBGrid,
    DBImage,
    DBLookupComboBox,
    DBNavigator,
)

from demo_database import demo_database


def build(dbfile):
    db = DBSQLite(dbfile)
    db.extract()

    city = DataSet(db, "city", order_by='"name"')
    city_source = DataSource(city)
    city.open()

    district = DataSet(db, "district", order_by='"name"')
    district.set_master_source(city_source)
    district_source = DataSource(district)
    district.open()

    window = QWidget()
    window.setWindowTitle("dbwidgets - lookups and pictures")
    window.resize(720, 480)
    layout = QVBoxLayout(window)

    top = QHBoxLayout()
    top.addWidget(QLabel("City", window))
    # no datafield: picking moves the city cursor, so the detail follows
    top.addWidget(DBLookupComboBox(window, list_source=city_source,
                                   key_field="id", list_field="name"), 1)
    # the blob column of the city that is current
    picture = DBImage(window, city_source, "photo", stretch=True)
    picture.setFixedSize(160, 120)
    top.addWidget(picture)
    layout.addLayout(top)

    layout.addWidget(DBGrid(window, district_source, columns=["id", "name"]))
    layout.addWidget(DBNavigator(window, district_source))

    form = QFormLayout()
    form.addRow("district", DBEdit(window, district_source, "name"))
    # with a datafield: this one writes district.city_id
    form.addRow("belongs to", DBLookupComboBox(
        window, list_source=city_source, key_field="id", list_field="name",
        datasource=district_source, datafield="city_id", navigates=False))
    layout.addLayout(form)

    window.city, window.district = city, district
    window.sources = (city_source, district_source)
    window.picture = picture
    return window


def main():
    app = QApplication(sys.argv)
    window = build(demo_database())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
