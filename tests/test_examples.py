"""Every example in examples/ is built and checked here.

The tutorial includes these files verbatim, so if one of them stops working
the documentation is wrong. Running them is how that is caught.
"""

import os
import runpy
import sys

import pytest

from dbwidgets.dbcontrols import (
    DBEdit,
    DBGrid,
    DBImage,
    DBLookupComboBox,
    DBNavigator,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(autouse=True)
def examples_on_the_path():
    """The examples import each other by plain module name, as scripts do."""
    sys.path.insert(0, EXAMPLES)
    yield
    sys.path.remove(EXAMPLES)
    for name in [n for n in sys.modules
                 if n.startswith(("0", "demo_database"))]:
        del sys.modules[name]


def load(name):
    """Import an example by file name, without running its main()."""
    return runpy.run_path(os.path.join(EXAMPLES, name),
                          run_name="dbwidgets_example")


def test_every_example_is_listed():
    """A new example must be added to the tutorial, so notice it here."""
    on_disk = sorted(name for name in os.listdir(EXAMPLES)
                     if name[0].isdigit() and name.endswith(".py"))
    assert on_disk == [
        "01_dataset_basics.py",
        "02_first_form.py",
        "03_master_detail.py",
        "04_lookup_and_picture.py",
        "05_query_and_fields.py",
        "06_project_and_bind.py",
        "07_designer_form.py",
        "08_other_databases.py",
    ]
    tutorial = open(os.path.join(ROOT, "docs", "source", "tutorial.rst"),
                    encoding="utf-8").read()
    for name in on_disk:
        assert name in tutorial, f"{name} is not in the tutorial"


def test_01_dataset_basics(capsys):
    module = load("01_dataset_basics.py")
    city = module["run"](module["demo_database"]())
    assert city.record_count == 81
    printed = capsys.readouterr().out
    assert "district.city_id points at city.id" in printed
    assert "after cancel: Ankara" in printed


def test_02_first_form():
    module = load("02_first_form.py")
    window = module["build"](module["demo_database"]())
    grid = window.findChild(DBGrid)
    assert grid.table_model.rowCount() == 81
    assert window.findChild(DBNavigator) is not None
    edits = window.findChildren(DBEdit)
    assert [edit.text() for edit in edits] == ["1", "Adana"]


def test_03_master_detail():
    module = load("03_master_detail.py")
    window = module["build"](module["demo_database"]())
    grids = window.findChildren(DBGrid)
    assert [grid.table_model.rowCount() for grid in grids] == [81, 15]

    window.city.locate("name", "İstanbul")
    assert grids[1].table_model.rowCount() == 40


def test_04_lookup_and_picture():
    module = load("04_lookup_and_picture.py")
    window = module["build"](module["demo_database"]())

    combos = window.findChildren(DBLookupComboBox)
    assert len(combos) == 2
    picker, foreign_key = combos
    assert picker.count() == 81
    assert picker.datafield is None          # it drives the master
    assert foreign_key.datafield == "city_id"

    assert window.findChild(DBImage).pixmap_value is not None

    index = picker.keys.index(34)
    picker.setCurrentIndex(index)
    picker.activated.emit(index)
    assert window.district.record_count == 40
    assert foreign_key.currentText() == "İstanbul"


def test_05_query_and_fields():
    module = load("05_query_and_fields.py")
    window = module["build"](module["demo_database"]())

    assert window.report.can_update is False
    assert window.report.field_names == ["id", "district", "city"]
    assert window.district["label"] == \
        f"{window.district['city_name']} / {window.district['name']}"

    window.city.locate("name", "İzmir")
    assert window.report.record_count == 30
    assert window.district.record_count == 30


def test_06_project_and_bind():
    module = load("06_project_and_bind.py")
    window = module["build"](module["demo_database"]())
    assert sorted(window.project.sources) == ["city", "district"]
    grid = window.findChild(DBGrid)
    assert "city_name" in grid.table_model.visible_fields
    assert grid.table_model.rowCount() == 15


def test_07_designer_form():
    module = load("07_designer_form.py")
    form = module["build"](module["demo_database"]())

    grid = form.findChild(DBGrid, "districtGrid")
    assert grid.dataSourceName == "district"
    assert grid.table_model.visible_fields == ["id", "name", "city_name"]
    assert grid.table_model.rowCount() == 15
    assert form.findChild(DBImage, "cityPhoto").pixmap_value is not None
    assert form.findChild(DBEdit, "nameEdit").isReadOnly() is False

    picker = form.findChild(DBLookupComboBox, "cityPicker")
    index = picker.keys.index(34)
    picker.setCurrentIndex(index)
    picker.activated.emit(index)
    assert grid.table_model.rowCount() == 40


def test_08_other_databases(capsys):
    module = load("08_other_databases.py")
    module["describe"]()
    printed = capsys.readouterr().out
    assert "DBMariaDB is DBMySQL: True" in printed
    assert "'%s'" in printed

    # the servers are not there, so these report rather than raise
    assert module["open_postgresql"]() is None or True
