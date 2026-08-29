"""Tests for the data aware controls."""

import pytest
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QPixmap

from dbwidgets.dataset import DataSet, DataSource, DataSetState
from dbwidgets.dbcontrols import (
    DBCheckBox,
    DBComboBox,
    DBEdit,
    DBGrid,
    DBImage,
    DBListBox,
    DBLookupComboBox,
    DBLookupListBox,
    DBMemo,
    DBNavigator,
    DBRadioGroup,
    DBRichEdit,
    DBText,
    coerce,
)

pytestmark = pytest.mark.usefixtures("qapp")


# ------------------------------------------------------------ single field

def test_dbtext_follows_the_current_record(city, city_source):
    text = DBText(None, city_source, "name")
    assert text.text() == "Adana"
    city.locate("name", "İstanbul")
    assert text.text() == "İstanbul"


def test_dbedit_follows_the_current_record(city, city_source):
    edit = DBEdit(None, city_source, "name")
    city.locate("name", "İstanbul")
    assert edit.text() == "İstanbul"


def test_typing_enters_edit_state(city, city_source):
    edit = DBEdit(None, city_source, "name")
    edit.textEdited.emit("Adana 2")
    assert city.state is DataSetState.EDIT
    assert city["name"] == "Adana 2"


def test_cancel_restores_the_control(city, city_source):
    edit = DBEdit(None, city_source, "name")
    edit.textEdited.emit("değişti")
    city.cancel()
    assert edit.text() == "Adana"


def test_read_only_control_does_not_write_back(city, city_source):
    edit = DBEdit(None, city_source, "name", read_only=True)
    assert edit.isReadOnly() is True
    edit.textEdited.emit("değişti")
    assert city.state is DataSetState.BROWSE


def test_unknown_column_is_refused(city_source):
    with pytest.raises(Exception, match="not found"):
        DBEdit(None, city_source, "yok_boyle_bir_kolon")


def test_memo_and_richedit(city_source):
    assert DBMemo(None, city_source, "name").toPlainText() == "Adana"
    assert "Adana" in DBRichEdit(None, city_source, "name").toPlainText()


def test_checkbox_maps_values(city, city_source):
    check = DBCheckBox(None, city_source, "id", text="Adana mı",
                       value_checked=1, value_unchecked=0)
    assert check.isChecked() is True
    city.locate("name", "İstanbul")
    assert check.isChecked() is False


def test_radiogroup_maps_values(city, city_source):
    radio = DBRadioGroup(None, city_source, "name", title="İl",
                         items=["Adana", "Ankara"])
    assert radio._buttons[0].isChecked() is True
    city.locate("name", "Ankara")
    assert radio._buttons[1].isChecked() is True


def test_dbimage_shows_a_blob(db):
    pixmap = QPixmap(4, 4)
    pixmap.fill(Qt.red)
    buffer = QBuffer()
    buffer.open(QBuffer.WriteOnly)
    pixmap.save(buffer, "PNG")
    db.execute_dml("insert into pics (id, photo) values (?, ?)",
                   (1, buffer.data().data()))

    pics = DataSet(db, "pics").open()
    image = DBImage(None, DataSource(pics), "photo")
    assert image._pixmap is not None
    assert image._pixmap.size().width() == 4


def test_dbimage_on_a_non_blob_column_stays_blank(city_source):
    assert DBImage(None, city_source, "name")._pixmap is None


# ------------------------------------------------------------- fixed lists

def test_fixed_combobox(city, city_source):
    combo = DBComboBox(None, city_source, "name",
                       items=["Adana", "Ankara", "İzmir"])
    assert combo.currentText() == "Adana"
    city.locate("name", "İzmir")
    assert combo.currentText() == "İzmir"


def test_fixed_listbox(city_source):
    listbox = DBListBox(None, city_source, "name", items=["Adana", "Ankara"])
    assert listbox.currentRow() == 0


# ----------------------------------------------------------------- lookups

def test_lookup_combo_is_filled_from_the_list_source(city_source):
    combo = DBLookupComboBox(None, list_source=city_source,
                             key_field="id", list_field="name")
    assert combo.count() == 81
    assert combo.currentText() == "Adana"


def test_lookup_combo_drives_the_master(city, city_source, district):
    combo = DBLookupComboBox(None, list_source=city_source,
                             key_field="id", list_field="name")
    index = combo.keys.index(34)
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    assert city["name"] == "İstanbul"
    assert district.record_count == 40


def test_lookup_combo_edits_a_foreign_key(city, district, city_source,
                                          district_source):
    combo = DBLookupComboBox(None, list_source=city_source, key_field="id",
                             list_field="name", datasource=district_source,
                             datafield="city_id", navigates=False)
    assert combo.currentText() == "Adana"
    assert district.state is DataSetState.BROWSE


def test_lookup_listbox(city_source):
    listbox = DBLookupListBox(None, list_source=city_source,
                              key_field="id", list_field="name")
    assert listbox.count() == 81
    assert listbox.currentItem().text() == "Adana"


# -------------------------------------------------------------------- grid

def test_grid_shape(district, district_source):
    grid = DBGrid(None, district_source)
    assert grid.table_model.rowCount() == district.record_count
    assert grid.table_model.columnCount() == 3


def test_grid_shows_only_the_named_columns(district_source):
    grid = DBGrid(None, district_source, columns=["id", "name"])
    assert grid.table_model.visible_fields == ["id", "name"]


def test_grid_selection_moves_the_cursor(district, district_source):
    grid = DBGrid(None, district_source)
    grid.selectRow(3)
    assert district.rec_no == 4


def test_cursor_moves_the_grid_selection(district, district_source):
    grid = DBGrid(None, district_source)
    district.last()
    assert grid.currentIndex().row() == district.record_count - 1


def test_grid_writes_through(district, district_source):
    grid = DBGrid(None, district_source)
    column = grid.table_model.visible_fields.index("name")
    index = grid.table_model.index(0, column)
    grid.table_model.setData(index, "Yeni Ad")
    # the dataset is ordered by name, so the edited record moves, but the
    # cursor has to stay on it
    assert district["name"] == "Yeni Ad"


def test_grid_key_column_is_not_editable(district_source):
    grid = DBGrid(None, district_source)
    editable = Qt.ItemIsEditable
    assert not grid.table_model.flags(grid.table_model.index(0, 0)) & editable
    name = grid.table_model.visible_fields.index("name")
    assert grid.table_model.flags(grid.table_model.index(0, name)) & editable


def test_grid_follows_the_master(city, district_source):
    grid = DBGrid(None, district_source)
    city.locate("name", "İstanbul")
    assert grid.table_model.rowCount() == 40


# --------------------------------------------------------------- navigator

def test_navigator_button_states_while_browsing(district, district_source):
    nav = DBNavigator(None, district_source)
    district.first()
    assert nav.buttons["prior"].isEnabled() is False
    assert nav.buttons["next"].isEnabled() is True
    assert nav.buttons["post"].isEnabled() is False
    assert nav.buttons["edit"].isEnabled() is True


def test_navigator_button_states_while_editing(district, district_source):
    nav = DBNavigator(None, district_source)
    nav.buttons["edit"].click()
    assert district.state is DataSetState.EDIT
    assert nav.buttons["post"].isEnabled() is True
    assert nav.buttons["cancel"].isEnabled() is True
    assert nav.buttons["next"].isEnabled() is False


def test_navigator_walks_the_records(district, district_source):
    nav = DBNavigator(None, district_source)
    nav.buttons["last"].click()
    assert district.rec_no == district.record_count
    nav.buttons["first"].click()
    assert district.rec_no == 1


def test_navigator_inserts_and_deletes(district, district_source):
    nav = DBNavigator(None, district_source)
    nav.confirm_delete = False
    before = district.record_count
    nav.buttons["insert"].click()
    district["name"] = "Yeni İlçe"
    nav.buttons["post"].click()
    assert district.record_count == before + 1
    nav.buttons["delete"].click()
    assert district.record_count == before


# --------------------------------------------------------------- edge cases

def test_controls_on_an_empty_dataset(db, qapp):
    dataset = DataSet(db, "blank").open()
    source = DataSource(dataset)
    edit = DBEdit(None, source, "name")
    nav = DBNavigator(None, source)
    grid = DBGrid(None, source)
    assert grid.table_model.rowCount() == 0
    assert edit.text() == ""
    assert edit.isReadOnly() is True
    assert nav.buttons["edit"].isEnabled() is False
    assert nav.buttons["insert"].isEnabled() is True


def test_a_record_can_be_entered_into_an_empty_table(db, qapp):
    """Regression: insert used to leave every control read only."""
    dataset = DataSet(db, "blank").open()
    source = DataSource(dataset)
    edit = DBEdit(None, source, "name")
    nav = DBNavigator(None, source)

    nav.buttons["insert"].click()
    assert edit.isReadOnly() is False
    edit.textEdited.emit("ilk kayıt")
    nav.buttons["post"].click()
    assert dataset.record_count == 1
    assert dataset["name"] == "ilk kayıt"


def test_controls_on_a_table_without_a_primary_key(db, qapp):
    """Regression: posting used to build an update with an empty where."""
    dataset = DataSet(db, "nopk").open()
    source = DataSource(dataset)
    edit = DBEdit(None, source, "b")
    nav = DBNavigator(None, source)
    grid = DBGrid(None, source)

    assert edit.isReadOnly() is True
    assert nav.buttons["edit"].isEnabled() is False
    assert nav.buttons["delete"].isEnabled() is False
    assert not grid.table_model.flags(
        grid.table_model.index(0, 1)) & Qt.ItemIsEditable
    edit.textEdited.emit("99")
    assert dataset.state is DataSetState.BROWSE


# -------------------------------------------------------------------- misc

def test_coerce_uses_the_column_type(db):
    columns = db.tables["district"].columns
    assert coerce(columns["city_id"], "34") == 34
    assert coerce(columns["name"], "Adana") == "Adana"
    assert coerce(columns["name"], "") is None
    assert coerce(columns["city_id"], "abc") == "abc"


# -------------------------------------------------- layout and formatting

def test_radiogroup_lays_buttons_out_in_columns(city_source):
    radio = DBRadioGroup(None, city_source, "name", title="İl",
                         items=["a", "b", "c", "d"], columns=2)
    positions = [radio.layout().getItemPosition(i) for i in range(4)]
    # column major, the way Delphi fills a TRadioGroup
    assert [(row, column) for row, column, _, _ in positions] == \
        [(0, 0), (1, 0), (0, 1), (1, 1)]


def test_lookup_combo_can_show_several_columns(city_source, district_source):
    combo = DBLookupComboBox(None, list_source=district_source, key_field="id",
                             list_field="name;city_id", separator=" - ")
    assert combo.list_fields == ["name", "city_id"]
    first = combo.itemText(0)
    assert " - " in first
    assert first.endswith("1")            # Adana


def test_lookup_combo_accepts_a_list_of_columns(district_source):
    combo = DBLookupComboBox(None, list_source=district_source, key_field="id",
                             list_field=["name", "city_id"])
    assert combo.list_fields == ["name", "city_id"]


def test_lookup_combo_drop_down_rows(city_source):
    combo = DBLookupComboBox(None, list_source=city_source, key_field="id",
                             list_field="name", drop_down_rows=5)
    assert combo.maxVisibleItems() == 5


def test_lookup_combo_checks_every_named_column(city_source):
    with pytest.raises(Exception, match="not found"):
        DBLookupComboBox(None, list_source=city_source, key_field="id",
                         list_field="name;yok_boyle")


# -------------------------------------------------------- derived fields

def test_derived_columns_are_read_only_in_a_grid(city_source, district,
                                                 district_source):
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    grid = DBGrid(None, district_source)
    model = grid.table_model
    column = model.visible_fields.index("il_adi")
    assert not model.flags(model.index(0, column)) & Qt.ItemIsEditable


def test_controls_on_a_derived_field_are_read_only(city_source, district,
                                                   district_source):
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    edit = DBEdit(None, district_source, "il_adi")
    assert edit.text() == "Adana"
    assert edit.isReadOnly() is True
