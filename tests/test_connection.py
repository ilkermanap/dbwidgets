"""Tests for the connection dialog and the mysql/mariadb driver."""

import json
import os

import pytest
from PySide6.QtCore import Qt

import dbwidgets
from dbwidgets import DBMariaDB, DBMySQL

try:
    import pymysql                                   # noqa: F401
    HAVE_PYMYSQL = True
except ImportError:
    HAVE_PYMYSQL = False
from dbwidgets.connection import (
    ConnectionDialog,
    ConnectionPage,
    SourcesPage,
    connect,
)
from dbwidgets.project import Project

pytestmark = pytest.mark.usefixtures("qapp")


# --------------------------------------------------------- mysql/mariadb

def test_mariadb_is_mysql():
    assert DBMariaDB is DBMySQL


def test_mysql_dialect():
    db = DBMySQL()
    assert db.placeholder == "%s"
    assert db.returning is False          # no RETURNING, lastrowid instead
    assert db.port == 3306


def test_mysql_says_what_is_missing(monkeypatch):
    monkeypatch.setattr(dbwidgets, "pymysql", None)
    db = DBMySQL()
    with pytest.raises(ImportError, match="PyMySQL"):
        db.connect("root", "")


@pytest.mark.skipif(not HAVE_PYMYSQL, reason="PyMySQL is not installed")
def test_a_bad_login_is_reported_not_raised():
    """Connecting to a server that is not there must not blow up.

    A missing driver is a different thing and is raised, not reported, so
    this needs the driver actually installed.
    """
    db = DBMySQL(host="127.0.0.1", port=1, dbname="nope", username="nobody",
                 password="")
    assert db.connected is False


# ------------------------------------------------------------- connect()

def test_connect_opens_a_sqlite_file(dbfile):
    db = connect({"driver": "sqlite", "filename": dbfile})
    assert set(db.tables) >= {"city", "district"}


def test_connect_resolves_a_relative_file(dbfile):
    db = connect({"driver": "sqlite", "filename": os.path.basename(dbfile)},
                 directory=os.path.dirname(dbfile))
    assert "city" in db.tables


def test_connect_needs_a_file_name():
    with pytest.raises(Exception, match="file name"):
        connect({"driver": "sqlite"})


# ------------------------------------------------------- connection page

def test_the_page_shows_the_fields_the_driver_needs():
    page = ConnectionPage({"driver": "sqlite", "filename": "x.db"})
    assert page.file_widget.isVisibleTo(page) is True
    assert page.host.isVisibleTo(page) is False

    page.set_settings({"driver": "postgresql", "host": "pg", "dbname": "erp",
                       "username": "ilker"})
    assert page.file_widget.isVisibleTo(page) is False
    assert page.host.isVisibleTo(page) is True
    assert page.port.value() == 5432

    page.set_settings({"driver": "mariadb", "host": "db", "dbname": "shop",
                       "username": "root"})
    assert page.port.value() == 3306


def test_the_page_round_trips_its_settings():
    settings = {"driver": "postgresql", "host": "pg", "port": 5433,
                "dbname": "erp", "username": "ilker"}
    page = ConnectionPage(settings)
    assert page.settings() == settings


def test_the_password_is_only_saved_when_asked():
    page = ConnectionPage({"driver": "mysql", "host": "db", "dbname": "shop",
                           "username": "root"})
    page.password.setText("secret")
    page.remember.setChecked(False)
    assert "password" not in page.settings()
    # but it is still used to connect
    assert page.live_settings()["password"] == "secret"

    page.remember.setChecked(True)
    assert page.settings()["password"] == "secret"


def test_testing_a_connection_reports_both_ways(dbfile, tmp_path):
    page = ConnectionPage({"driver": "sqlite", "filename": dbfile})
    assert page.test() is not None
    assert page.status.text().startswith("Yes, ")

    page.filename.setText(str(tmp_path / "nothing" / "no.db"))
    assert page.test() is None
    assert page.status.text().startswith("No:")


# ---------------------------------------------------------- sources page

def test_the_sources_page_lists_the_tables(db):
    page = SourcesPage()
    page.load(db)
    tables = [page.table.item(row, 1).text()
              for row in range(page.table.rowCount())]
    assert set(tables) >= {"city", "district", "users"}


def test_the_master_is_read_from_the_foreign_key(db):
    page = SourcesPage()
    page.load(db)
    sources = page.sources()
    assert sources["district"]["master"] == "city"
    assert "master" not in sources["city"]


def test_unticked_tables_are_left_out(db):
    page = SourcesPage()
    page.load(db)
    for row in range(page.table.rowCount()):
        if page.table.item(row, 1).text() != "city":
            page.table.item(row, 0).setCheckState(Qt.Unchecked)
    assert list(page.sources()) == ["city"]


def test_a_master_that_is_not_published_is_dropped(db):
    """A detail cannot follow a table the form does not carry."""
    page = SourcesPage()
    page.load(db)
    for row in range(page.table.rowCount()):
        if page.table.item(row, 1).text() == "city":
            page.table.item(row, 0).setCheckState(Qt.Unchecked)
    sources = page.sources()
    assert "city" not in sources
    assert "master" not in sources["district"]


def test_an_existing_project_is_reflected(db, tmp_path):
    page = SourcesPage()
    page.load(db, {"iller": {"table": "city", "order_by": '"name"'}})
    sources = page.sources()
    assert "iller" in sources
    assert sources["iller"] == {"table": "city", "order_by": '"name"'}


# ---------------------------------------------------------------- dialog

def test_the_dialog_writes_a_project_the_loader_can_read(dbfile, tmp_path):
    path = tmp_path / "dbwidgets.json"
    dialog = ConnectionDialog(str(path))
    dialog.connection.filename.setText(dbfile)
    dialog.sources.load(dialog.connection.open_database())
    dialog.save()

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["database"]["driver"] == "sqlite"
    assert written["sources"]["district"]["master"] == "city"

    project = Project(str(path))
    assert project.datasets["city"].record_count == 81
    project.datasets["city"].locate("name", "İstanbul")
    assert project.datasets["district"].record_count == 40


def test_the_dialog_reads_the_project_it_is_given(project_file):
    dialog = ConnectionDialog(project_file)
    assert dialog.connection.driver.currentData() == "sqlite"
    assert dialog.connection.filename.text().endswith("test.db")


def test_a_missing_project_file_is_not_an_error(tmp_path):
    dialog = ConnectionDialog(str(tmp_path / "new.json"))
    assert dialog.connection.driver.currentData() == "sqlite"
    assert dialog.connection.filename.text() == ""


@pytest.fixture
def project_file(dbfile, tmp_path):
    path = tmp_path / "dbwidgets.json"
    path.write_text(json.dumps({
        "database": {"driver": "sqlite", "filename": dbfile},
        "sources": {"city": {"table": "city"}},
    }), encoding="utf-8")
    return str(path)
