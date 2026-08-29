"""
Demo for the Delphi style data aware controls.

Master detail between two tables, wired the way it is done in Delphi: the
relationship lives on the detail dataset, and every control on a source
follows the current record without knowing about the other controls.

The right hand side shows the three things that are not a plain grid: the
repeating panel of a control grid, and a read only dataset over a join.

The demo copies test.db to demo.db on startup, so inserting and deleting
records here does not touch the file in the repository.
"""

import os
import shutil
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource, QueryDataSet
from dbwidgets.dbcontrols import (
    DBCtrlGrid,
    DBEdit,
    DBGrid,
    DBImage,
    DBLookupComboBox,
    DBNavigator,
    DBText,
    GridColumn,
)


class Demo(QWidget):
    """Master detail window built entirely from data aware controls."""

    def __init__(self, dbfile):
        super().__init__()
        self.setWindowTitle("dbwidgets - data aware controls")
        self.resize(1040, 620)

        self.db = DBSQLite(dbfile)
        self.db.extract()

        # -- data access, the TDataSet / TDataSource part ---------------
        self.city = DataSet(self.db, "city", order_by='"name"')
        self.city_source = DataSource(self.city)
        self.city.open()

        self.district = DataSet(self.db, "district", order_by='"name"')
        # no column names needed, the link is read from the foreign key
        self.district.set_master_source(self.city_source)
        self.district_source = DataSource(self.district)
        self.district.open()

        # a read only dataset over a join, following the same master
        self.report = QueryDataSet(self.db, """
            select c.name as il, d.name as ilce, d.id as ilce_no
            from district d
            join city c on c.id = d.city_id
            where c.id = :id
            order by d.name
        """)
        self.report.set_master_source(self.city_source)
        self.report_source = DataSource(self.report)
        self.report.open()

        # -- data controls ---------------------------------------------
        splitter = QSplitter(Qt.Horizontal, self)
        splitter.addWidget(self._master_panel())
        splitter.addWidget(self._detail_tabs())
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)

        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    # ------------------------------------------------------------------

    def _master_panel(self):
        box = QGroupBox("İller  (master)", self)
        layout = QVBoxLayout(box)

        picker = QHBoxLayout()
        picker.addWidget(QLabel("Seç:", box))
        # no datafield, so the combo drives the cursor of the city dataset
        picker.addWidget(DBLookupComboBox(box, list_source=self.city_source,
                                          key_field="id", list_field="name"))
        layout.addLayout(picker)

        middle = QHBoxLayout()
        # named columns: title, width and alignment, like TDBGrid's Columns
        middle.addWidget(DBGrid(box, self.city_source, columns=[
            GridColumn("id", title="No", width=60, alignment=Qt.AlignRight),
            GridColumn("name", title="İl adı"),
        ]), 3)

        middle.addLayout(self._photo_panel(box), 2)
        layout.addLayout(middle)

        layout.addWidget(DBNavigator(box, self.city_source))

        form = QFormLayout()
        form.addRow("id", DBEdit(box, self.city_source, "id", read_only=True))
        form.addRow("name", DBEdit(box, self.city_source, "name"))
        layout.addLayout(form)
        return box

    def _photo_panel(self, box):
        """The photograph of the selected city, and the ways to change it.

        DBImage reads the blob column and writes one back. The buttons call
        the same methods the context menu and the Ctrl+C / Ctrl+V / Ctrl+X /
        Delete shortcuts do, and an image file can be dropped on it.
        """
        layout = QVBoxLayout()
        layout.addWidget(QLabel("Fotoğraf  (city.photo)", box))

        self.photo = DBImage(box, self.city_source, "photo", stretch=True)
        self.photo.setMinimumSize(170, 130)
        self.photo.setToolTip("Bir resim dosyası sürükleyip bırakabilirsiniz.\n"
                              "Ctrl+C / Ctrl+V / Ctrl+X / Delete çalışır.")
        layout.addWidget(self.photo)

        buttons = QHBoxLayout()
        buttons.setSpacing(2)
        for label, slot in [("Kopyala", self.photo.copy),
                            ("Yapıştır", self.photo.paste),
                            ("Kes", self.photo.cut),
                            ("Sil", self.photo.clear_image)]:
            button = QPushButton(label, box)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        layout.addLayout(buttons)

        note = QLabel("Değişiklik düzenleme tamponuna yazılır; "
                      "kaydetmek için ✓", box)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return layout

    def _detail_tabs(self):
        tabs = QTabWidget(self)
        tabs.addTab(self._detail_panel(), "İlçeler")
        tabs.addTab(self._cards_panel(), "Kartlar")
        tabs.addTab(self._report_panel(), "Sorgu")
        return tabs

    def _detail_panel(self):
        box = QWidget(self)
        layout = QVBoxLayout(box)

        header = QHBoxLayout()
        header.addWidget(QLabel("Seçili il:", box))
        header.addWidget(DBText(box, self.city_source, "name"))
        header.addStretch(1)
        layout.addLayout(header)

        layout.addWidget(DBGrid(box, self.district_source, columns=[
            GridColumn("id", title="No", width=70, alignment=Qt.AlignRight),
            GridColumn("name", title="İlçe adı"),
        ]))
        layout.addWidget(DBNavigator(box, self.district_source))

        form = QFormLayout()
        form.addRow("id", DBEdit(box, self.district_source, "id",
                                 read_only=True))
        form.addRow("name", DBEdit(box, self.district_source, "name"))
        # this one edits the foreign key of the current district
        form.addRow("city_id", DBLookupComboBox(
            box, list_source=self.city_source, key_field="id",
            list_field="name", datasource=self.district_source,
            datafield="city_id", navigates=False))
        layout.addLayout(form)
        return box

    def _cards_panel(self):
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel("Her panel bir kayıt, kontroller canlı:", box))
        layout.addWidget(DBCtrlGrid(box, self.district_source,
                                    self._build_card, rows=5, panel_height=56))
        layout.addWidget(DBNavigator(box, self.district_source))
        return box

    def _build_card(self, panel, source):
        """Fill one panel of the control grid. Called once per panel."""
        layout = QFormLayout(panel)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.addRow("No", DBText(panel, source, "id"))
        layout.addRow("Ad", DBEdit(panel, source, "name"))

    def _report_panel(self):
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel(
            "İki tablonun join'i, salt okunur (TQuery karşılığı):", box))
        layout.addWidget(DBGrid(box, self.report_source, columns=[
            GridColumn("il", title="İl", width=120),
            GridColumn("ilce", title="İlçe"),
            GridColumn("ilce_no", title="No", width=70,
                       alignment=Qt.AlignRight),
        ]))
        layout.addWidget(DBNavigator(box, self.report_source))
        return box


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, "test.db")
    dbfile = os.path.join(here, "demo.db")
    shutil.copy(source, dbfile)

    app = QApplication(sys.argv)
    window = Demo(dbfile)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
