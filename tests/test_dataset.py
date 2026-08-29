"""Tests for the data access layer."""

import pytest

from dbwidgets.dataset import DataSet, DataSource, DataSetState


# ---------------------------------------------------------------- schema

def test_schema_is_extracted(db):
    assert set(db.tables) >= {"city", "district", "users"}
    assert db.tables["city"].columns["id"].primary_key is True
    fk = db.tables["district"].columns["city_id"]
    assert (fk.foreign_key_table, fk.foreign_key_column) == ("city", "id")


def test_placeholder_matches_the_driver(db):
    assert db.placeholder == "?"


# ------------------------------------------------------------ navigation

def test_open_loads_every_row(city):
    assert city.record_count == 81
    assert city.state is DataSetState.BROWSE
    assert city["name"] == "Adana"


def test_order_by_is_applied(db):
    unordered = DataSet(db, "city").open()
    ordered = DataSet(db, "city", order_by='"name" desc').open()
    assert unordered["name"] != ordered["name"]
    assert ordered["name"] == "Şırnak"


def test_first_last_next_prior(city):
    city.last()
    assert city.rec_no == 81
    city.first()
    assert city.rec_no == 1
    city.next()
    assert city.rec_no == 2
    city.prior()
    assert city.rec_no == 1


def test_traversal_visits_every_record(city):
    """The Delphi idiom: First, then walk until Eof."""
    seen = 0
    city.first()
    while not city.eof:
        seen += 1
        city.next()
    assert seen == city.record_count


def test_bof_and_eof_at_the_edges(city):
    city.first()
    city.prior()
    assert city.bof is True
    city.last()
    city.next()
    assert city.eof is True


def test_locate(city):
    assert city.locate("name", "İstanbul") is True
    assert city["id"] == 34
    assert city.locate("name", "Atlantis") is False


def test_current_key(city):
    city.locate("name", "İstanbul")
    assert city.current_key() == [34]


# --------------------------------------------------------- master detail

def test_master_detail_is_read_from_the_foreign_key(city, district):
    assert district.master_fields == ["id"]
    assert district.detail_fields == ["city_id"]


def test_master_detail_with_explicit_columns(db, city_source):
    detail = DataSet(db, "district")
    detail.set_master_source(city_source, ["id"], ["city_id"])
    detail.open()
    assert detail.record_count == 15          # Adana


def test_moving_the_master_reloads_the_detail(city, district):
    city.locate("name", "İstanbul")
    assert district.record_count == 40
    city.locate("name", "İzmir")
    assert district.record_count == 30


def test_detail_is_empty_when_master_has_no_record(db):
    master = DataSet(db, "city", filter='"id" < 0').open()
    detail = DataSet(db, "district")
    detail.set_master_source(DataSource(master))
    detail.open()
    assert detail.record_count == 0


def test_master_without_a_foreign_key_is_refused(db, city_source):
    users = DataSet(db, "users")
    with pytest.raises(Exception, match="No foreign key"):
        users.set_master_source(city_source)


# ---------------------------------------------------------------- filter

def test_filter_is_parameter_bound(db):
    dataset = DataSet(db, "district", filter='"city_id" = ?',
                      filter_params=(34,)).open()
    assert dataset.record_count == 40


# --------------------------------------------------------------- editing

def test_state_transitions(city):
    assert city.state is DataSetState.BROWSE
    city.edit()
    assert city.state is DataSetState.EDIT
    city.cancel()
    assert city.state is DataSetState.BROWSE
    city.insert()
    assert city.state is DataSetState.INSERT
    city.cancel()
    assert city.state is DataSetState.BROWSE
    city.close()
    assert city.state is DataSetState.INACTIVE


def test_edit_and_post(db, city):
    city.locate("name", "İstanbul")
    city.edit()
    city["name"] = "Istanbul"
    assert city["name"] == "Istanbul"                 # buffer
    assert city.value_at(city.rec_no - 1, "name") == "İstanbul"   # record
    city.post()
    assert city.state is DataSetState.BROWSE
    assert db.select('select name from city where id = 34')[0][0] == "Istanbul"


def test_cancel_discards_the_buffer(city):
    city.edit()
    original = city.value_at(0, "name")
    city["name"] = "değişti"
    city.cancel()
    assert city["name"] == original


def test_scrolling_posts_a_pending_edit(db, city):
    city.first()
    city.edit()
    city["name"] = "Adana 2"
    city.next()
    assert city.state is DataSetState.BROWSE
    assert db.select('select name from city where name = ?', ("Adana 2",))


def test_insert_prefills_the_master_key(city, district):
    city.locate("name", "İstanbul")
    district.insert()
    assert district["city_id"] == 34


def test_insert_and_delete(district):
    before = district.record_count
    district.insert()
    district["name"] = "Yeni İlçe"
    district.post()
    assert district.record_count == before + 1
    assert district["name"] == "Yeni İlçe"
    district.delete()
    assert district.record_count == before


def test_values_are_parameter_bound(db):
    """A value that would break a string built query must round trip."""
    nasty = "O'Brien'); drop table district;--"
    city = DataSet(db, "city").open()
    city.insert()
    city["id"] = 9999
    city["name"] = nasty
    city.post()
    assert city["name"] == nasty
    assert db.select("select count(*) from district")[0][0] > 0


# --------------------------------------------- tables without a key column

def test_table_without_primary_key_cannot_be_updated(db):
    dataset = DataSet(db, "nopk").open()
    assert dataset.can_update is False
    with pytest.raises(Exception, match="no primary key"):
        dataset.edit()
    with pytest.raises(Exception, match="no primary key"):
        dataset.delete()


def test_table_without_primary_key_still_accepts_inserts(db):
    dataset = DataSet(db, "nopk").open()
    before = dataset.record_count
    dataset.insert()
    dataset["a"] = "yeni"
    dataset["b"] = 9
    dataset.post()
    assert dataset.record_count == before + 1


def test_insert_into_an_empty_table(db):
    dataset = DataSet(db, "blank").open()
    assert dataset.is_empty is True
    dataset.insert()
    dataset["name"] = "ilk kayıt"
    dataset.post()
    assert dataset.record_count == 1
    assert dataset["name"] == "ilk kayıt"


# ------------------------------------------- calculated and lookup fields

def test_calculated_field(db):
    users = DataSet(db, "users").open()
    users.add_calculated_field("yearly", lambda record: record["salary"] * 12)
    assert "yearly" in users.field_names
    assert "yearly" not in users.data_field_names
    assert users["yearly"] == users["salary"] * 12


def test_lookup_field(city, city_source, district):
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    assert district["il_adi"] == "Adana"
    city.locate("name", "İstanbul")
    assert district["il_adi"] == "İstanbul"


def test_calculated_field_can_read_a_lookup_field(city_source, district):
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    district.add_calculated_field(
        "etiket", lambda record: f"{record['il_adi']} / {record['name']}")
    assert district["etiket"] == f"Adana / {district['name']}"


def test_derived_fields_cannot_be_written(db):
    users = DataSet(db, "users").open()
    users.add_calculated_field("yearly", lambda record: record["salary"] * 12)
    with pytest.raises(Exception, match="calculated or looked up"):
        users["yearly"] = 1


def test_derived_fields_stay_out_of_the_sql(city_source, district):
    """A derived field must not end up in the insert or update statement."""
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    district.edit()
    district["name"] = "Denemeler"
    district.post()
    assert district["name"] == "Denemeler"

    before = district.record_count
    district.insert()
    district["name"] = "Yeni"
    district.post()
    assert district.record_count == before + 1


def test_a_field_cannot_be_added_twice(db):
    users = DataSet(db, "users").open()
    users.add_calculated_field("yearly", lambda record: 0)
    with pytest.raises(Exception, match="already exists"):
        users.add_calculated_field("yearly", lambda record: 0)


def test_locate_works_on_a_derived_field(city_source, district):
    district.add_lookup_field("il_adi", "city_id", city_source, "id", "name")
    assert district.locate("il_adi", "Adana") is True


# ---------------------------------------------------------- new records

def test_insert_leaves_database_defaults_alone(db):
    """The database default is an expression on some drivers, never a value."""
    dataset = DataSet(db, "blank").open()
    dataset.insert()
    assert dataset["id"] is None
    assert dataset["name"] is None


def test_defaults_prefill_a_new_record(db):
    dataset = DataSet(db, "blank").open()
    dataset.defaults["name"] = "isimsiz"
    dataset.insert()
    assert dataset["name"] == "isimsiz"
    dataset.post()
    assert dataset["name"] == "isimsiz"
