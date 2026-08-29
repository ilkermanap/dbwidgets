"""
5. A join, and fields that are not columns.

DataSet covers one table. QueryDataSet runs any select, joins included, and
is read only because a join has no single table to write back to. Under it,
the same district dataset carries two fields that are not columns at all: a
lookup that reads from the city dataset, and one worked out per record.

    python examples/05_query_and_fields.py
"""

import sys

from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource, QueryDataSet
from dbwidgets.dbcontrols import DBGrid, DBLookupComboBox, GridColumn

from demo_database import demo_database


def build(dbfile):
    db = DBSQLite(dbfile)
    db.extract()

    city = DataSet(db, "city", order_by='"name"')
    city_source = DataSource(city)
    city.open()

    # a select with a named parameter, filled from the master's record
    report = QueryDataSet(db, """
        select d.id, d.name as district, c.name as city
        from district d
        join city c on c.id = d.city_id
        where c.id = :id
        order by d.name
    """)
    report.set_master_source(city_source)
    report_source = DataSource(report)
    report.open()

    # the same rows again, but as a writable table dataset with two extra
    # fields bolted on
    district = DataSet(db, "district", order_by='"name"')
    district.set_master_source(city_source)
    district.open()
    district.add_lookup_field("city_name", "city_id", city_source, "id",
                              "name")
    district.add_calculated_field(
        "label", lambda record: f"{record['city_name']} / {record['name']}")
    district_source = DataSource(district)

    window = QWidget()
    window.setWindowTitle("dbwidgets - a join, and derived fields")
    window.resize(720, 520)
    layout = QVBoxLayout(window)

    layout.addWidget(QLabel("City", window))
    layout.addWidget(DBLookupComboBox(window, list_source=city_source,
                                      key_field="id", list_field="name"))

    layout.addWidget(QLabel("QueryDataSet over the join, read only", window))
    layout.addWidget(DBGrid(window, report_source, columns=[
        GridColumn("id", title="No", width=70, alignment=Qt.AlignRight),
        GridColumn("district", title="District"),
        GridColumn("city", title="City", width=140),
    ]))

    layout.addWidget(QLabel("The table, with a lookup field and a "
                            "calculated one", window))
    layout.addWidget(DBGrid(window, district_source,
                            columns=["name", "city_name", "label"]))

    window.city, window.report, window.district = city, report, district
    window.sources = (city_source, report_source, district_source)
    return window


def main():
    app = QApplication(sys.argv)
    window = build(demo_database())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
