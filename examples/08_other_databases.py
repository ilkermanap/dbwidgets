"""
8. PostgreSQL, MySQL and MariaDB.

Nothing above this line changes when the database does. The dataset layer
asks the driver for its placeholder, so the same DataSet, the same controls
and the same .ui work against any of them.

    python examples/08_other_databases.py            # shows the dialog
    python examples/08_other_databases.py --describe # just prints the setup
"""

import sys

from PySide6.QtWidgets import QApplication

from dbwidgets import DBMariaDB, DBMySQL, DBPostgres, DBSQLite
from dbwidgets.dataset import DataSet, DataSource

from demo_database import demo_database


def open_postgresql():
    """pip install psycopg2-binary"""
    db = DBPostgres(host="localhost", port=5432, dbname="demo",
                    username="postgres", password="")
    if not db.connected:
        return None
    return db                       # extract() has already run


def open_mariadb():
    """pip install PyMySQL. DBMySQL and DBMariaDB are the same class."""
    db = DBMariaDB(host="localhost", port=3306, dbname="demo",
                   username="root", password="")
    if not db.connected:
        return None
    return db


def same_code_everywhere(db):
    """Whatever the driver, from here on the code is identical."""
    city = DataSet(db, "city", order_by='"name"')
    source = DataSource(city)
    city.open()
    return city, source


def describe():
    print("driver      placeholder  RETURNING")
    for name, db in [("sqlite", DBSQLite(demo_database())),
                     ("postgresql", DBPostgres()),
                     ("mysql", DBMySQL())]:
        print(f"{name:11} {db.placeholder!r:12} {db.returning}")
    print("\nDBMariaDB is DBMySQL:", DBMariaDB is DBMySQL)
    print("\nA connection is usually not written by hand. The dialog writes\n"
          "dbwidgets.json, and Qt Designer opens the same dialog from its\n"
          "dbwidgets menu.")


def main():
    if "--describe" in sys.argv:
        describe()
        return 0
    app = QApplication(sys.argv)
    from dbwidgets.connection import ConnectionDialog
    path = ConnectionDialog.edit_project("dbwidgets.json")
    print(f"saved to {path}" if path else "cancelled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
