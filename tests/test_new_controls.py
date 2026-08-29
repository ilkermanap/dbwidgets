"""Tests for the grid columns, the writable image, the query dataset and
the control grid."""

import pytest
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout

from dbwidgets.dataset import DataSet, DataSource, QueryDataSet
from dbwidgets.dbcontrols import (
    DBCtrlGrid,
    DBEdit,
    DBGrid,
    DBImage,
    DBNavigator,
    DBText,
    GridColumn,
    RecordSource,
)

pytestmark = pytest.mark.usefixtures("qapp")


def a_pixmap(size=4, color=Qt.red):
    pixmap = QPixmap(size, size)
    pixmap.fill(color)
    return pixmap


def png_bytes(pixmap):
    buffer = QBuffer()
    buffer.open(QBuffer.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())


# ------------------------------------------------------- grid columns

def test_column_titles_and_widths(district_source):
    grid = DBGrid(None, district_source, columns=[
        GridColumn("id", title="No", width=50),
        GridColumn("name", title="İlçe adı", width=200),
    ])
    model = grid.table_model
    assert model.columnCount() == 2
    assert model.headerData(0, Qt.Horizontal) == "No"
    assert model.headerData(1, Qt.Horizontal) == "İlçe adı"
    assert grid.columnWidth(0) == 50
    assert grid.columnWidth(1) == 200


def test_columns_accept_plain_names_and_dicts(district_source):
    grid = DBGrid(None, district_source,
                  columns=["id", {"field_name": "name", "title": "Ad"}])
    assert grid.table_model.visible_fields == ["id", "name"]
    assert grid.table_model.headerData(1, Qt.Horizontal) == "Ad"


def test_column_format_and_alignment(db):
    users = DataSet(db, "users").open()
    grid = DBGrid(None, DataSource(users), columns=[
        GridColumn("name"),
        GridColumn("salary", format="{:.2f}", alignment=Qt.AlignRight),
    ])
    model = grid.table_model
    index = model.index(0, 1)
    raw = users.value_at(0, "salary")
    assert model.data(index, Qt.DisplayRole) == f"{raw:.2f}"
    assert model.data(index, Qt.EditRole) == str(raw)
    assert model.data(index, Qt.TextAlignmentRole) == Qt.AlignRight


def test_column_can_be_marked_read_only(district_source):
    grid = DBGrid(None, district_source, columns=[
        GridColumn("id"),
        GridColumn("name", read_only=True),
    ])
    model = grid.table_model
    assert not model.flags(model.index(0, 1)) & Qt.ItemIsEditable


def test_header_click_sorts_and_toggles(district, district_source):
    grid = DBGrid(None, district_source)
    section = grid.table_model.visible_fields.index("name")

    grid.sort_by_column(section)
    ascending = district.value_at(0, "name")
    assert district.order_by == '"name" asc'

    grid.sort_by_column(section)
    assert district.order_by == '"name" desc'
    assert district.value_at(0, "name") != ascending


def test_sorting_keeps_the_cursor_on_its_record(district, district_source):
    grid = DBGrid(None, district_source)
    district.go_to_row(2)
    name = district["name"]
    grid.sort_by_column(grid.table_model.visible_fields.index("name"))
    assert district["name"] == name


def test_sorting_is_ignored_when_the_dataset_cannot_sort(db, city_source):
    query = QueryDataSet(db, "select id, name from city where id = :id")
    query.set_master_source(city_source)
    query.open()
    grid = DBGrid(None, DataSource(query))
    grid.sort_by_column(1)
    assert query.order_by is None


# -------------------------------------------------------------- DBImage

def test_image_writes_a_pixmap_into_the_field(db):
    pics = DataSet(db, "pics").open()
    pics.insert()
    pics["id"] = 1
    pics.post()

    image = DBImage(None, DataSource(pics), "photo")
    assert image.set_pixmap(a_pixmap(8)) is True
    assert pics.state.name == "EDIT"
    pics.post()

    stored = db.select("select photo from pics where id = 1")[0][0]
    reloaded = QPixmap()
    assert reloaded.loadFromData(bytes(stored))
    assert reloaded.width() == 8


def test_image_clear_sets_the_field_to_null(db):
    db.execute_dml("insert into pics (id, photo) values (?, ?)",
                   (1, png_bytes(a_pixmap())))
    pics = DataSet(db, "pics").open()
    image = DBImage(None, DataSource(pics), "photo")
    assert image.pixmap_value is not None
    assert image.clear_image() is True
    pics.post()
    assert db.select("select photo from pics where id = 1")[0][0] is None


def test_read_only_image_refuses_to_write(db):
    db.execute_dml("insert into pics (id, photo) values (?, ?)",
                   (1, png_bytes(a_pixmap())))
    pics = DataSet(db, "pics").open()
    image = DBImage(None, DataSource(pics), "photo", read_only=True)
    assert image.set_pixmap(a_pixmap(8)) is False
    assert pics.state.name == "BROWSE"


def test_image_paste_from_clipboard(db):
    pics = DataSet(db, "pics").open()
    pics.insert()
    pics["id"] = 1
    pics.post()
    QApplication.clipboard().setPixmap(a_pixmap(6))
    image = DBImage(None, DataSource(pics), "photo")
    assert image.paste() is True
    assert image.pixmap_value.width() == 6


# --------------------------------------------------------- QueryDataSet

def test_query_over_a_join(db):
    query = QueryDataSet(db, """
        select d.id, d.name as ilce, c.name as il
        from district d join city c on c.id = d.city_id
        where c.id = :id
        order by d.name
    """, params={"id": 34})
    query.open()
    assert query.field_names == ["id", "ilce", "il"]
    assert query.record_count == 40
    assert query["il"] == "İstanbul"


def test_query_columns_are_known_before_open(db):
    query = QueryDataSet(db, "select id, name as ad from city where id = :id")
    assert query.field_names == ["id", "ad"]
    assert query.record_count == 0


def test_query_follows_a_master(db, city, city_source):
    query = QueryDataSet(db, "select id, name from district "
                             "where city_id = :id order by name")
    query.set_master_source(city_source)
    query.open()
    assert query.record_count == 15                # Adana
    city.locate("name", "İstanbul")
    assert query.record_count == 40


def test_query_is_read_only(db):
    query = QueryDataSet(db, "select id, name from city").open()
    assert query.can_update is False
    assert query.can_insert is False
    assert query.can_sort is False
    with pytest.raises(Exception, match="no primary key"):
        query.edit()
    with pytest.raises(Exception, match="read only"):
        query.insert()


def test_controls_on_a_query_are_read_only(db):
    query = QueryDataSet(db, "select id, name from city").open()
    source = DataSource(query)
    edit = DBEdit(None, source, "name")
    nav = DBNavigator(None, source)
    assert edit.text() == "Adana"
    assert edit.isReadOnly() is True
    assert nav.buttons["edit"].isEnabled() is False
    assert nav.buttons["insert"].isEnabled() is False
    assert nav.buttons["next"].isEnabled() is True


def test_query_navigation_works(db):
    query = QueryDataSet(db, "select id, name from city order by name").open()
    query.last()
    assert query.rec_no == query.record_count
    query.first()
    assert query["name"] == "Adana"


def test_query_with_positional_parameters(db):
    query = QueryDataSet(db, "select id, name from district where city_id = ?",
                         params=(34,)).open()
    assert query.record_count == 40


# ----------------------------------------------------------- DBCtrlGrid

def build_panel(panel, source):
    layout = QHBoxLayout(panel)
    panel.name_label = DBText(panel, source, "name")
    panel.name_edit = DBEdit(panel, source, "name")
    layout.addWidget(panel.name_label)
    layout.addWidget(panel.name_edit)


def test_ctrlgrid_shows_one_record_per_panel(city, city_source):
    grid = DBCtrlGrid(None, city_source, build_panel, rows=3)
    assert len(grid.panels) == 3
    assert [p.name_label.text() for p in grid.panels] == \
        [city.value_at(row, "name") for row in range(3)]


def test_ctrlgrid_panels_are_live_controls(city, city_source):
    grid = DBCtrlGrid(None, city_source, build_panel, rows=3)
    # the second panel edits the second record, not the current one
    grid.panels[1].name_edit.textEdited.emit("değişti")
    assert city.rec_no == 2
    assert city["name"] == "değişti"


def test_ctrlgrid_clicking_a_panel_moves_the_cursor(city, city_source):
    grid = DBCtrlGrid(None, city_source, build_panel, rows=3)
    grid.panels[2].clicked.emit(2)
    assert city.rec_no == 3


def test_ctrlgrid_scrolls_to_follow_the_cursor(city, city_source):
    grid = DBCtrlGrid(None, city_source, build_panel, rows=3)
    city.go_to_row(10)
    assert grid.top_row == 8                       # 10 - 3 + 1
    assert grid.panels[2].name_label.text() == city.value_at(10, "name")


def test_ctrlgrid_scrollbar_moves_the_window(city, city_source):
    grid = DBCtrlGrid(None, city_source, build_panel, rows=3)
    grid.scrollbar.setValue(20)
    assert grid.top_row == 20
    assert grid.panels[0].name_label.text() == city.value_at(20, "name")


def test_ctrlgrid_hides_panels_past_the_last_record(db):
    dataset = DataSet(db, "users").open()
    grid = DBCtrlGrid(None, DataSource(dataset), build_panel, rows=3)
    assert dataset.record_count == 1
    assert grid.panels[0].isVisibleTo(grid) is True
    assert grid.panels[1].isVisibleTo(grid) is False


def test_ctrlgrid_falls_back_to_a_default_builder(city, city_source):
    """A widget promoted in Designer is built with a parent and nothing else."""
    grid = DBCtrlGrid(None, city_source)
    assert grid.builder is not None
    assert len(grid.panels) == 3
    labels = grid.panels[0].findChildren(DBText)
    assert [label.text() for label in labels] == \
        [str(city.value_at(0, name)) for name in city.field_names]


def test_ctrlgrid_builder_can_be_replaced(city_source):
    grid = DBCtrlGrid(None, city_source)
    grid.set_builder(build_panel)
    assert grid.panels[0].name_edit is not None


def test_record_source_pins_a_row(city, city_source):
    source = RecordSource(city, 5)
    text = DBText(None, source, "name")
    assert text.text() == city.value_at(5, "name")
    city.first()
    source.notify()
    assert text.text() == city.value_at(5, "name")


# ------------------------------------------------- pending record in a grid

def test_grid_shows_the_pending_new_record(district, district_source):
    """Delphi's grid grows a blank row while the dataset is inserting."""
    grid = DBGrid(None, district_source)
    model = grid.table_model
    before = model.rowCount()

    district.insert()
    assert model.rowCount() == before + 1
    assert model.insert_row == before
    assert model.is_inserting is True
    assert grid.currentIndex().row() == before

    district.cancel()
    assert model.rowCount() == before
    assert model.insert_row == -1


def test_the_pending_row_reads_from_the_edit_buffer(district,
                                                    district_source):
    grid = DBGrid(None, district_source)
    model = grid.table_model
    district.insert()
    district["name"] = "Yeni İlçe"
    column = model.visible_fields.index("name")
    assert model.data(model.index(model.insert_row, column)) == "Yeni İlçe"


def test_the_pending_row_is_editable_including_the_key(district,
                                                       district_source):
    grid = DBGrid(None, district_source)
    model = grid.table_model
    district.insert()
    row = model.insert_row
    assert model.flags(model.index(row, 0)) & Qt.ItemIsEditable
    name = model.visible_fields.index("name")
    assert model.flags(model.index(row, name)) & Qt.ItemIsEditable


def test_typing_in_the_pending_row_does_not_post(district, district_source):
    grid = DBGrid(None, district_source)
    model = grid.table_model
    before = district.record_count
    district.insert()
    column = model.visible_fields.index("name")
    model.setData(model.index(model.insert_row, column), "Yeni İlçe")
    assert district.state.name == "INSERT"
    assert district.record_count == before
    district.post()
    assert district.record_count == before + 1
    assert district["name"] == "Yeni İlçe"


def test_a_read_only_dataset_grows_no_pending_row(db):
    query = QueryDataSet(db, "select id, name from city").open()
    grid = DBGrid(None, DataSource(query))
    assert grid.table_model.is_inserting is False
    assert grid.table_model.insert_row == -1


# ---------------------------------------------------- the city photo blob

def test_every_city_carries_a_photo(db):
    """test.db has a picture on each city, for the DBImage example."""
    dataset = DataSet(db, "city").open()
    assert "photo" in dataset.field_names
    dataset.first()
    assert isinstance(dataset["photo"], (bytes, bytearray))


def test_dbimage_shows_the_city_photo(db):
    city = DataSet(db, "city", order_by='"name"').open()
    source = DataSource(city)
    image = DBImage(None, source, "photo")
    assert image.pixmap_value is not None
    first = image.pixmap_value.size()

    city.locate("name", "İstanbul")
    assert image.pixmap_value is not None
    assert image.pixmap_value.size() == first    # all reduced to one size


def test_a_blob_column_shows_its_size_in_a_grid(db):
    city = DataSet(db, "city", order_by='"name"').open()
    grid = DBGrid(None, DataSource(city))
    column = grid.table_model.visible_fields.index("photo")
    text = grid.table_model.data(grid.table_model.index(0, column))
    assert text.endswith("bytes>")
    assert not grid.table_model.flags(
        grid.table_model.index(0, column)) & Qt.ItemIsEditable


# ------------------------------------------------------ DBImage in full

def with_photos(db):
    dataset = DataSet(db, "city", order_by='"name"').open()
    return dataset, DataSource(dataset)


def test_image_reports_what_the_field_holds(db):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo")
    assert image.is_empty is False
    assert isinstance(image.data, bytes)
    assert image.pixmap_value is not None


def test_auto_display_off_waits_for_the_picture(db):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo", auto_display=False)
    assert image.pixmap_value is None
    assert image.data is not None
    assert image.text().endswith("double click to show)")

    assert image.load_picture() is True
    assert image.pixmap_value is not None
    assert image.text() == ""


def test_placeholder_when_the_field_is_null(db):
    dataset = DataSet(db, "pics").open()
    dataset.insert()
    dataset["id"] = 1
    dataset.post()
    image = DBImage(None, DataSource(dataset), "photo")
    assert image.is_empty is True
    assert image.text() == "(no picture)"


def test_cut_copies_then_clears(db):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo")
    original = image.data
    assert image.cut() is True
    assert image.is_empty is True
    assert QApplication.clipboard().pixmap().isNull() is False
    city.cancel()
    assert image.data == original


def test_save_to_file(db, tmp_path):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo")
    target = tmp_path / "photo.jpg"
    assert image.save_to_file(str(target)) is True
    assert target.read_bytes() == image.data


def test_clipboard_shortcuts(db):
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent

    city, source = with_photos(db)
    image = DBImage(None, source, "photo")
    QApplication.clipboard().setPixmap(a_pixmap(9))
    image.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_V,
                                  Qt.ControlModifier))
    assert image.pixmap_value.width() == 9
    assert city.state.name == "EDIT"


def test_the_image_format_can_be_chosen(db):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo", image_format="BMP")
    assert image.set_pixmap(a_pixmap(6)) is True
    assert image.data[:2] == b"BM"


def test_read_only_image_still_copies_and_saves(db, tmp_path):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo", read_only=True)
    assert image.copy() is True
    assert image.save_to_file(str(tmp_path / "s.png")) is True
    assert image.cut() is False
    assert image.clear_image() is False
    assert city.state.name == "BROWSE"


def test_centre_and_stretch_properties(db):
    city, source = with_photos(db)
    image = DBImage(None, source, "photo")
    image.centerPicture = False
    assert image.alignment() == (Qt.AlignLeft | Qt.AlignTop)
    natural = image.pixmap_value.width()
    image.resize(60, 60)
    QApplication.processEvents()
    image.stretchPicture = True
    assert image.pixmap().width() <= 60
    image.stretchPicture = False
    assert image.pixmap().width() == natural
