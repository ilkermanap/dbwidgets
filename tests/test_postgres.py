"""The postgresql path, run against a real server.

These skip unless ``pgserver`` and ``psycopg2`` are installed, so the rest of
the suite runs without a database server::

    pip install pgserver psycopg2-binary

pgserver brings its own postgresql binaries and runs them over a unix
socket, so nothing has to be installed system wide.
"""

import os
import re
import sqlite3

import pytest

pgserver = pytest.importorskip("pgserver")
pytest.importorskip("psycopg2")

from dbwidgets import DBPostgres
from dbwidgets.dataset import DataSet, DataSource, QueryDataSet
from dbwidgets.dbcontrols import DBEdit, DBGrid, DBLookupComboBox, DBNavigator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(scope="session")
def pg_socket(tmp_path_factory):
    """Start an embedded postgresql and return its socket directory."""
    pgdata = tmp_path_factory.mktemp("pgdata")
    try:
        server = pgserver.get_server(str(pgdata))
        uri = server.get_uri()
    except Exception as error:                       # pragma: no cover
        pytest.skip(f"could not start postgresql: {error}")
    return re.search(r"host=(.*)$", uri).group(1)


@pytest.fixture
def pgdb(pg_socket):
    """A DBPostgres holding the same schema and rows as test.db."""
    import psycopg2

    connection = psycopg2.connect(
        f"dbname='postgres' user='postgres' host='{pg_socket}'")
    cursor = connection.cursor()
    cursor.execute("drop table if exists district")
    cursor.execute("drop table if exists city")
    cursor.execute("drop table if exists users")
    cursor.execute("create table city (id serial primary key, name varchar)")
    cursor.execute("create table district (id serial primary key, "
                   "name varchar, city_id integer references city(id))")
    cursor.execute("create table users (id serial primary key, "
                   "name varchar, salary float)")

    lite = sqlite3.connect(os.path.join(ROOT, "test.db"))
    for row in lite.execute("select id, name from city"):
        cursor.execute("insert into city (id, name) values (%s, %s)", row)
    for row in lite.execute("select id, name, city_id from district"):
        cursor.execute("insert into district (id, name, city_id) "
                       "values (%s, %s, %s)", row)
    lite.close()
    cursor.execute("select setval('city_id_seq', (select max(id) from city))")
    cursor.execute("select setval('district_id_seq', "
                   "(select max(id) from district))")
    connection.commit()
    connection.close()

    return DBPostgres(host=pg_socket, dbname="postgres",
                      username="postgres", password="")


@pytest.fixture
def pgcity(pgdb):
    return DataSet(pgdb, "city", order_by='"name"').open()


@pytest.fixture
def pgdistrict(pgdb, pgcity):
    detail = DataSet(pgdb, "district", order_by='"name"')
    detail.set_master_source(DataSource(pgcity))
    detail.open()
    return detail


# ------------------------------------------------------------------ schema

def test_connects_and_uses_the_right_placeholder(pgdb):
    assert pgdb.connected is True
    assert pgdb.placeholder == "%s"
    assert pgdb.returning is True


def test_extract_only_sees_the_public_schema(pgdb):
    """The primary key query used to pick up the system catalogs too."""
    assert sorted(pgdb.tables) == ["city", "district", "users"]


def test_extract_finds_keys_and_foreign_keys(pgdb):
    assert pgdb.tables["city"].columns["id"].primary_key is True
    fk = pgdb.tables["district"].columns["city_id"]
    assert (fk.foreign_key_table, fk.foreign_key_column) == ("city", "id")


# -------------------------------------------------------------- datasets

def test_master_detail(pgcity, pgdistrict):
    assert pgcity.record_count == 81
    assert pgdistrict.record_count == 15          # Adana
    pgcity.locate("name", "İstanbul")
    assert pgdistrict.record_count == 40


def test_update(pgdb, pgcity):
    pgcity.locate("name", "İstanbul")
    pgcity.edit()
    pgcity["name"] = "Istanbul"
    pgcity.post()
    assert pgdb.select("select name from city where id = 34")[0][0] == \
        "Istanbul"


def test_insert_returns_the_generated_key(pgdistrict):
    """psycopg2 has no lastrowid, so the key comes back through RETURNING."""
    before = pgdistrict.record_count
    pgdistrict.insert()
    pgdistrict["name"] = "Yeni İlçe"
    pgdistrict.post()
    assert pgdistrict.record_count == before + 1
    assert pgdistrict["name"] == "Yeni İlçe"
    assert pgdistrict["id"] is not None


def test_insert_does_not_send_the_serial_default(pgdistrict):
    """The default reads nextval(...), an expression, and must not be sent."""
    pgdistrict.insert()
    assert pgdistrict["id"] is None
    pgdistrict["name"] = "Yeni"
    pgdistrict.post()
    assert isinstance(pgdistrict["id"], int)


def test_delete(pgdistrict):
    before = pgdistrict.record_count
    pgdistrict.insert()
    pgdistrict["name"] = "Silinecek"
    pgdistrict.post()
    pgdistrict.delete()
    assert pgdistrict.record_count == before


def test_query_dataset_over_a_join(pgdb, pgcity):
    query = QueryDataSet(pgdb, """
        select d.id, d.name as ilce, c.name as il
        from district d join city c on c.id = d.city_id
        where c.id = :id
        order by d.name
    """)
    query.set_master_source(DataSource(pgcity))
    query.open()
    assert query.field_names == ["id", "ilce", "il"]
    assert query.record_count == 15
    pgcity.locate("name", "İstanbul")
    assert query.record_count == 40
    assert query["il"] == "İstanbul"


def test_lookup_field(pgcity, pgdistrict):
    pgdistrict.add_lookup_field("il_adi", "city_id", DataSource(pgcity),
                                "id", "name")
    assert pgdistrict["il_adi"] == "Adana"


# -------------------------------------------------------------- controls

def test_controls_work_against_postgresql(pgcity, pgdistrict):
    city_source = DataSource(pgcity)
    district_source = DataSource(pgdistrict)
    grid = DBGrid(None, district_source)
    nav = DBNavigator(None, district_source)
    edit = DBEdit(None, district_source, "name")
    combo = DBLookupComboBox(None, list_source=city_source,
                             key_field="id", list_field="name")

    assert grid.table_model.rowCount() == pgdistrict.record_count
    assert combo.count() == 81
    assert edit.text() == pgdistrict["name"]
    nav.buttons["next"].click()
    assert pgdistrict.rec_no == 2


def test_grid_sorting_against_postgresql(pgdistrict):
    grid = DBGrid(None, DataSource(pgdistrict))
    section = grid.table_model.visible_fields.index("name")
    grid.sort_by_column(section)
    assert pgdistrict.order_by == '"name" asc'
    ascending = pgdistrict.value_at(0, "name")
    grid.sort_by_column(section)
    assert pgdistrict.value_at(0, "name") != ascending
