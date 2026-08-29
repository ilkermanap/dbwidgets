"""
1. The database and the dataset, without any widgets.

Everything else in dbwidgets rests on these two steps: read the schema, then
open a dataset over a table. Run it and you get a report of the schema and a
walk through the records.

    python examples/01_dataset_basics.py
"""

import sys

from dbwidgets import DBSQLite
from dbwidgets.dataset import DataSet

from demo_database import demo_database


def run(dbfile):
    # 1. connect, and let the database describe itself
    db = DBSQLite(dbfile)
    db.extract()

    city_table = db.tables["city"]
    print("columns of city:")
    for column in city_table.columns.values():
        print("   ", column)

    # the foreign key is what master detail is built on later
    fk = db.tables["district"].columns["city_id"]
    print(f"\ndistrict.city_id points at {fk.foreign_key_table}."
          f"{fk.foreign_key_column}\n")

    # 2. a dataset is a cursor over one table
    city = DataSet(db, "city", order_by='"name"')
    city.open()
    print(f"{city.record_count} cities, the cursor starts on {city['name']}")

    # walking the records reads like it does in Delphi
    city.first()
    names = []
    while not city.eof:
        names.append(city["name"])
        city.next()
    print("first five:", ", ".join(names[:5]))

    # jump straight to a record
    city.locate("name", "Ankara")
    print(f"located Ankara, id {city['id']}, record {city.rec_no}")

    # editing goes through a buffer, so it can be thrown away
    city.edit()
    city["name"] = "Ankara (edited)"
    print("in the buffer:", city["name"], "| in the record:",
          city.value_at(city.rec_no - 1, "name"))
    city.cancel()
    print("after cancel:", city["name"])

    # or written
    city.edit()
    city["name"] = "Ankara "
    city.post()
    print("after post:", repr(city["name"]))
    return city


def main():
    run(demo_database())
    return 0


if __name__ == "__main__":
    sys.exit(main())
