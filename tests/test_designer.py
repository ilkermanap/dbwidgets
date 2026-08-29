"""Tests for the Qt Designer integration: properties, project files, binding."""

import json
import os

import pytest
from PySide6.QtWidgets import QWidget

from dbwidgets import dbcontrols
from dbwidgets.binding import (
    bind,
    design_source,
    set_design_sources,
    ui_loader,
)
from dbwidgets.project import Project, find_project

pytestmark = pytest.mark.usefixtures("qapp")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def no_design_sources():
    """Design time binding is global, so make sure it never leaks."""
    set_design_sources({})
    yield
    set_design_sources({})


@pytest.fixture
def project_file(dbfile, tmp_path):
    """A dbwidgets.json next to a private copy of the database."""
    path = tmp_path / "dbwidgets.json"
    path.write_text(json.dumps({
        "database": {"driver": "sqlite", "filename": os.path.basename(dbfile)},
        "sources": {
            "city": {"table": "city", "order_by": '"name"'},
            "district": {
                "table": "district", "master": "city", "order_by": '"name"',
                "lookups": [{"name": "il_adi", "key_field": "city_id",
                             "source": "city", "lookup_key_field": "id",
                             "result_field": "name"}],
            },
            "report": {
                "sql": "select id, name from district where city_id = :id",
                "master": "city",
            },
        },
    }), encoding="utf-8")
    return str(path)


# ------------------------------------------------------------- promotion

def test_every_control_can_be_built_with_only_a_parent():
    """Qt Designer promotes a widget by calling Class(parent)."""
    parent = QWidget()
    for name in dbcontrols.DESIGNER_WIDGETS:
        getattr(dbcontrols, name)(parent)


def test_the_controls_publish_their_properties_to_qt():
    def properties(cls):
        meta = cls.staticMetaObject
        return [meta.property(i).name()
                for i in range(meta.propertyOffset(), meta.propertyCount())]

    assert set(properties(dbcontrols.DBEdit)) >= \
        {"dataSourceName", "dataField", "dataReadOnly"}
    assert set(properties(dbcontrols.DBLookupComboBox)) >= \
        {"listSourceName", "keyField", "listField"}
    assert set(properties(dbcontrols.DBGrid)) >= \
        {"dataSourceName", "columnNames", "sortable"}
    assert "dataSourceName" in properties(dbcontrols.DBNavigator)
    assert "panelRows" in properties(dbcontrols.DBCtrlGrid)


def test_column_names_round_trip_before_a_dataset_is_attached():
    grid = dbcontrols.DBGrid(None)
    grid.columnNames = "id;name"
    assert grid.columnNames == "id;name"


def test_fixed_list_properties_rebuild_the_items():
    combo = dbcontrols.DBComboBox(None)
    combo.itemList = "a;b;c"
    assert combo.count() == 3
    assert combo.valueList == "a;b;c"

    radio = dbcontrols.DBRadioGroup(None)
    radio.itemList = "a;b;c;d"
    radio.columnCount = 2
    assert len(radio._buttons) == 4


def test_navigator_visible_buttons_property():
    nav = dbcontrols.DBNavigator(None)
    nav.visibleButtons = "prior;next"
    assert sorted(nav.buttons) == ["next", "prior"]


# --------------------------------------------------------- project files

def test_project_builds_every_source(project_file):
    project = Project(project_file)
    assert sorted(project.sources) == ["city", "district", "report"]
    assert project.datasets["city"].record_count == 81
    assert project.datasets["district"].record_count == 15      # Adana
    assert project.datasets["report"].record_count == 15


def test_project_wires_master_detail(project_file):
    project = Project(project_file)
    project.datasets["city"].locate("name", "İstanbul")
    assert project.datasets["district"].record_count == 40
    assert project.datasets["report"].record_count == 40


def test_project_adds_lookup_fields(project_file):
    project = Project(project_file)
    assert project.datasets["district"]["il_adi"] == "Adana"


def test_project_resolves_paths_against_its_own_directory(project_file):
    project = Project(project_file)
    assert os.path.isabs(project.db.filename)


def test_read_only_project_refuses_edits(project_file):
    project = Project(project_file, read_only=True)
    dataset = project.datasets["city"]
    assert dataset.can_update is False
    assert dataset.can_insert is False
    with pytest.raises(Exception):
        dataset.edit()


def test_a_master_that_does_not_exist_is_reported(tmp_path, dbfile):
    path = tmp_path / "dbwidgets.json"
    path.write_text(json.dumps({
        "database": {"driver": "sqlite", "filename": dbfile},
        "sources": {"district": {"table": "district", "master": "yok"}},
    }), encoding="utf-8")
    with pytest.raises(Exception, match="cycle, or name"):
        Project(str(path))


def test_find_project_walks_up(tmp_path, project_file):
    nested = tmp_path / "forms" / "deep"
    nested.mkdir(parents=True)
    assert find_project(str(nested)) == project_file


def test_the_environment_variable_wins(project_file, tmp_path, monkeypatch):
    monkeypatch.setenv("DBWIDGETS_PROJECT", project_file)
    assert find_project(str(tmp_path / "elsewhere")) == project_file


# --------------------------------------------------------- design time

def test_setting_a_source_name_binds_at_design_time(project_file):
    project = Project(project_file, read_only=True)
    set_design_sources(project.sources)
    assert design_source("city") is project.sources["city"]

    edit = dbcontrols.DBEdit(None)
    assert edit.text() == ""
    edit.dataSourceName = "city"
    edit.dataField = "name"
    assert edit.text() == "Adana"                # live data in Designer

    grid = dbcontrols.DBGrid(None)
    grid.dataSourceName = "district"
    assert grid.table_model.rowCount() == 15

    combo = dbcontrols.DBLookupComboBox(None)
    combo.listSourceName = "city"
    combo.keyField = "id"
    combo.listField = "name"
    assert combo.count() == 81


def test_design_time_stays_read_only(project_file):
    project = Project(project_file, read_only=True)
    set_design_sources(project.sources)
    edit = dbcontrols.DBEdit(None)
    edit.dataSourceName = "city"
    edit.dataField = "name"
    assert edit.isReadOnly() is True

    nav = dbcontrols.DBNavigator(None)
    nav.dataSourceName = "city"
    assert nav.buttons["edit"].isEnabled() is False
    assert nav.buttons["insert"].isEnabled() is False


def test_a_bad_field_name_does_not_raise_at_design_time(project_file):
    """A name being typed in Designer is wrong until the last keystroke."""
    project = Project(project_file, read_only=True)
    set_design_sources(project.sources)
    edit = dbcontrols.DBEdit(None)
    edit.dataSourceName = "city"
    edit.dataField = "nam"                       # half typed
    assert edit.text() == ""


def test_nothing_binds_at_run_time_until_bind_is_called(project_file):
    edit = dbcontrols.DBEdit(None)
    edit.dataSourceName = "city"
    edit.dataField = "name"
    assert edit.datasource is None
    assert edit.text() == ""


# --------------------------------------------------------------- binding

def test_ui_loader_keeps_the_designer_properties(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    assert form is not None
    grid = form.findChild(dbcontrols.DBGrid, "districtGrid")
    edit = form.findChild(dbcontrols.DBEdit, "nameEdit")
    combo = form.findChild(dbcontrols.DBLookupComboBox, "cityPicker")
    assert grid.dataSourceName == "district"
    assert grid.columnNames == "id;name;il_adi"
    assert edit.dataField == "name"
    assert combo.listSourceName == "city"
    assert combo.keyField == "id"


def test_bind_wires_a_loaded_form(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    project = Project(project_file)
    bound = bind(form, project.sources)
    assert len(bound) == 6

    grid = form.findChild(dbcontrols.DBGrid, "districtGrid")
    assert grid.table_model.rowCount() == 15
    assert grid.table_model.visible_fields == ["id", "name", "il_adi"]
    assert form.findChild(dbcontrols.DBText, "cityText").text() == "Adana"
    assert form.findChild(dbcontrols.DBEdit, "nameEdit").isReadOnly() is False


def test_bound_form_is_live(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    project = Project(project_file)
    bind(form, project.sources)

    combo = form.findChild(dbcontrols.DBLookupComboBox, "cityPicker")
    grid = form.findChild(dbcontrols.DBGrid, "districtGrid")
    index = combo.keys.index(34)
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    assert grid.table_model.rowCount() == 40
    assert form.findChild(dbcontrols.DBText, "cityText").text() == "İstanbul"


def test_bind_reports_a_missing_source(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    with pytest.raises(KeyError, match="not supplied"):
        bind(form, {})


def test_bind_can_be_lenient(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    assert bind(form, {}, strict=False) == []


def test_project_can_bind_itself(project_file):
    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    project = Project(project_file)
    assert len(project.bind(form)) == 6
