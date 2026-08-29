"""Shared fixtures for the dbwidgets test suite."""

import os
import shutil
import sqlite3
import sys

# Qt has to run without a display before anything imports PySide6.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet, DataSource


@pytest.fixture(scope="session")
def qapp():
    """One QApplication for the whole session."""
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def dbfile(tmp_path):
    """A private copy of test.db, plus a few tables for the edge cases."""
    target = tmp_path / "test.db"
    shutil.copy(os.path.join(ROOT, "test.db"), target)
    connection = sqlite3.connect(target)
    # a table whose rows cannot be addressed
    connection.execute("CREATE TABLE nopk (a VARCHAR, b INTEGER)")
    connection.execute("INSERT INTO nopk VALUES ('x', 1)")
    # a table with a primary key but no rows
    connection.execute("CREATE TABLE blank (id INTEGER NOT NULL, "
                       "name VARCHAR, PRIMARY KEY (id))")
    # somewhere to put a picture
    connection.execute("CREATE TABLE pics (id INTEGER NOT NULL, "
                       "photo BLOB, PRIMARY KEY (id))")
    connection.commit()
    connection.close()
    return str(target)


@pytest.fixture
def db(dbfile):
    """An extracted database object over the private copy."""
    database = DBSQLite(dbfile)
    database.extract()
    return database


@pytest.fixture
def city(db):
    """The city dataset, ordered by name, already open."""
    return DataSet(db, "city", order_by='"name"').open()


@pytest.fixture
def city_source(city):
    return DataSource(city)


@pytest.fixture
def district(db, city_source):
    """The district dataset, linked to the city dataset as its detail."""
    dataset = DataSet(db, "district", order_by='"name"')
    dataset.set_master_source(city_source)
    dataset.open()
    return dataset


@pytest.fixture
def district_source(district):
    return DataSource(district)
