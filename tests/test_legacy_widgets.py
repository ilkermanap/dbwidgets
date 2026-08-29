"""Tests for the original API in dbwidgets.widgets.

These reproduce the wiring used by testapp.py, so that the compatibility
layer keeps behaving the way applications written against it expect.
"""

import pytest

from dbwidgets.widgets import DBComboBox, DBNavigatorWidget, DBTableWidget

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture
def app(db):
    """The four widgets testapp.py builds, wired the same way."""

    class Wiring:
        pass

    wiring = Wiring()
    wiring.db = db
    wiring.city = DBComboBox(None, db, "city", "name", "id", 34)
    wiring.district = DBComboBox(None, db, "district", "name", "id")
    wiring.district.setMaster(wiring.city, "city_id")
    wiring.districtlist = DBTableWidget(None, db, "district")
    wiring.citylist = DBTableWidget(None, db, "city")
    wiring.districtlist.setMaster(wiring.citylist, "city_id")
    return wiring


# --------------------------------------------------------------- combo box

def test_combobox_is_filled(app):
    assert app.city.count() == 81


def test_combobox_honours_the_default_id(app):
    assert app.city.selected_id == 34
    assert app.city.currentText() == "İstanbul"


def test_combobox_master_detail(app):
    assert app.district.count() == 40           # İstanbul
    index = next(i for i in range(app.city.count())
                 if app.city.itemText(i) == "İzmir")
    app.city.setCurrentIndex(index)
    assert app.city.selected_id == 35
    assert app.district.count() == 30


def test_combobox_emits_the_selected_id(app):
    seen = []
    app.city.signalMasterId.connect(seen.append)
    index = next(i for i in range(app.city.count())
                 if app.city.itemText(i) == "Ankara")
    app.city.setCurrentIndex(index)
    assert seen[-1] == 6


def test_set_current_id(app):
    assert app.city.setCurrentId(6) is True
    assert app.city.currentText() == "Ankara"
    assert app.city.setCurrentId(-1) is False


# ------------------------------------------------------------ table widget

def test_tablewidget_shape_and_headers(app):
    assert app.citylist.rowCount() == 81
    assert app.citylist.columnCount() == 3
    assert [app.citylist.horizontalHeaderItem(i).text()
            for i in range(3)] == ["id", "name", "photo"]
    # the photo is a blob: the cell shows its size, not its bytes
    assert app.citylist.item(0, 2).text().endswith("bytes>")
    assert app.districtlist.columnCount() == 3
    assert [app.districtlist.horizontalHeaderItem(i).text()
            for i in range(3)] == ["id", "name", "city_id"]


def test_tablewidget_master_detail(app):
    # districtlist follows citylist, which starts on the first city
    assert app.districtlist.rowCount() == 15
    row = next(r for r in range(app.citylist.rowCount())
               if app.citylist.item(r, 1).text() == "Ankara")
    app.citylist.check_row(row, 0)
    assert app.citylist.selected_id == 6
    assert app.districtlist.rowCount() == 25
    assert app.districtlist.item(0, 2).text() == "6"


def test_tablewidget_emits_row_changed(app):
    seen = []
    app.districtlist.signalRowChanged.connect(seen.append)
    app.districtlist.check_row(2, 0)
    assert seen[-1] == app.districtlist.selected_id


def test_tablewidget_survives_an_empty_result(db):
    """The old code crashed here, on itemAt(0, 0) of an empty table."""
    widget = DBTableWidget(None, db, "blank")
    assert widget.rowCount() == 0
    assert widget.selected_id is None


# ------------------------------------------------------- setMaster checking

def test_setmaster_needs_a_foreign_key(app, db):
    detail = DBTableWidget(None, db, "district")
    with pytest.raises(Exception, match="no foreign key"):
        detail.setMaster(app.citylist, "name")


def test_setmaster_checks_the_table_name(db):
    users = DBTableWidget(None, db, "users")
    detail = DBTableWidget(None, db, "district")
    with pytest.raises(Exception, match="wrong table name"):
        detail.setMaster(users, "city_id")


# --------------------------------------------------------- navigator widget

def test_navigatorwidget_builds_an_editor_per_column(db):
    nav = DBNavigatorWidget(None, db, "city")
    assert set(nav.editors) == {"id", "name", "photo"}
    assert nav.editors["id"].isReadOnly() is True
    assert nav.editors["name"].text() == "Adana"


def test_navigatorwidget_navigates(db):
    nav = DBNavigatorWidget(None, db, "city")
    nav.DBNavLast()
    assert nav.dataset.rec_no == nav.dataset.record_count
    nav.DBNavFirst()
    assert nav.dataset.rec_no == 1
    nav.DBNavNext()
    assert nav.dataset.rec_no == 2
    nav.DBNavPrev()
    assert nav.dataset.rec_no == 1


def test_navigatorwidget_edits(db):
    nav = DBNavigatorWidget(None, db, "city")
    nav.editors["name"].textEdited.emit("Adana 2")
    nav.DBNavAccept()
    assert db.select("select name from city where id = 1")[0][0] == "Adana 2"


def test_navigatorwidget_inserts_and_deletes(db):
    nav = DBNavigatorWidget(None, db, "city")
    before = nav.dataset.record_count
    nav.DBNavNew()
    nav.editors["name"].textEdited.emit("Yeni İl")
    nav.DBNavAccept()
    assert nav.dataset.record_count == before + 1
    nav.DBNavDelete()
    assert nav.dataset.record_count == before


def test_navigatorwidget_buttons_are_wired(db):
    nav = DBNavigatorWidget(None, db, "city")
    nav.btnDBNavLast.click()
    assert nav.dataset.rec_no == nav.dataset.record_count
    nav.btnDBNavFirst.click()
    assert nav.dataset.rec_no == 1
