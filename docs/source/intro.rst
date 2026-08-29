############
Introduction
############

Dbwidgets module has three group of classes.

* Database Classes -- the schema of the database, extracted automatically.
* Data Access Classes -- a cursor over a table, with an edit state and
  master detail support. These are modelled on Delphi's ``TDataSet`` and
  ``TDataSource``.
* Data Aware Controls -- widgets bound to a data source, modelled on
  Delphi's *Data Controls* palette.


################
Database Classes
################

First group is for database abstraction. We are generating a database model
which includes tables and columns, and also primary key and foreign key
information from database's internal tables.  These information is held in a
DB class, which later used by ui components.

By providing same object representation of different databases, ui part becomes
database vendor agnostic.

Currently SQLite, Postgresql, MySQL and MariaDB are implemented.

DB
==

.. autoclass:: dbwidgets.DB
   :members:

Example
-------

.. code-block:: python

    from dbwidgets import DBSQLite

    db = DBSQLite("test.db")
    db.extract()

    customer = db.record("customers", "id", 123)


Table
=====

.. autoclass:: dbwidgets.Table
   :members:


Column
======

.. autoclass:: dbwidgets.Column
   :members:


####################
Data Access Classes
####################

These classes live in :mod:`dbwidgets.dataset`. They sit between the schema
and the widgets, and they are where the master detail relationship belongs.
Keeping the relationship on the dataset instead of on a widget is what lets
several widgets show the same table and stay in sync.

DataSet
=======

.. autoclass:: dbwidgets.dataset.DataSet
   :members:

QueryDataSet
============

.. autoclass:: dbwidgets.dataset.QueryDataSet
   :members:

DataSource
==========

.. autoclass:: dbwidgets.dataset.DataSource
   :members:

Field
=====

.. autoclass:: dbwidgets.dataset.Field
   :members:

DataSetState
============

.. autoclass:: dbwidgets.dataset.DataSetState
   :members:

Example
-------

.. code-block:: python

    from dbwidgets import DBSQLite
    from dbwidgets.dataset import DataSet, DataSource

    db = DBSQLite("test.db")
    db.extract()

    city = DataSet(db, "city", order_by='"name"').open()
    city_source = DataSource(city)

    district = DataSet(db, "district")
    district.set_master_source(city_source)   # read from the foreign key
    district.open()

    city.locate("name", "Ankara")
    print(district.record_count)              # districts of Ankara

    district.insert()
    district["name"] = "Yeni ilce"            # city_id is filled in already
    district.post()


####################
Data Aware Controls
####################

These controls live in :mod:`dbwidgets.dbcontrols`. Each one is the
counterpart of a component from Delphi's *Data Controls* palette. Attach a
:class:`~dbwidgets.dataset.DataSource`, name a field, and the control keeps
itself in sync with the current record.

======================  ==========================================
Delphi                  dbwidgets
======================  ==========================================
``TDBText``             :class:`dbwidgets.dbcontrols.DBText`
``TDBEdit``             :class:`dbwidgets.dbcontrols.DBEdit`
``TDBMemo``             :class:`dbwidgets.dbcontrols.DBMemo`
``TDBRichEdit``         :class:`dbwidgets.dbcontrols.DBRichEdit`
``TDBImage``            :class:`dbwidgets.dbcontrols.DBImage`
``TDBCheckBox``         :class:`dbwidgets.dbcontrols.DBCheckBox`
``TDBRadioGroup``       :class:`dbwidgets.dbcontrols.DBRadioGroup`
``TDBComboBox``         :class:`dbwidgets.dbcontrols.DBComboBox`
``TDBListBox``          :class:`dbwidgets.dbcontrols.DBListBox`
``TDBLookupComboBox``   :class:`dbwidgets.dbcontrols.DBLookupComboBox`
``TDBLookupListBox``    :class:`dbwidgets.dbcontrols.DBLookupListBox`
``TDBNavigator``        :class:`dbwidgets.dbcontrols.DBNavigator`
``TDBGrid``             :class:`dbwidgets.dbcontrols.DBGrid`
``TColumn``             :class:`dbwidgets.dbcontrols.GridColumn`
``TDBCtrlGrid``         :class:`dbwidgets.dbcontrols.DBCtrlGrid`
======================  ==========================================

The whole palette is covered except ``TDBChart``, which would pull in a
plotting library.

DataLink
========

.. autoclass:: dbwidgets.dbcontrols.DataLink
   :members:

DBText
======

.. autoclass:: dbwidgets.dbcontrols.DBText
   :members:

DBEdit
======

.. autoclass:: dbwidgets.dbcontrols.DBEdit
   :members:

DBMemo
======

.. autoclass:: dbwidgets.dbcontrols.DBMemo
   :members:

DBRichEdit
==========

.. autoclass:: dbwidgets.dbcontrols.DBRichEdit
   :members:

DBImage
=======

.. autoclass:: dbwidgets.dbcontrols.DBImage
   :members:

DBCheckBox
==========

.. autoclass:: dbwidgets.dbcontrols.DBCheckBox
   :members:

DBRadioGroup
============

.. autoclass:: dbwidgets.dbcontrols.DBRadioGroup
   :members:

DBComboBox
==========

.. autoclass:: dbwidgets.dbcontrols.DBComboBox
   :members:

DBListBox
=========

.. autoclass:: dbwidgets.dbcontrols.DBListBox
   :members:

LookupControl
=============

.. autoclass:: dbwidgets.dbcontrols.LookupControl
   :members:

DBLookupComboBox
================

.. autoclass:: dbwidgets.dbcontrols.DBLookupComboBox
   :members:

DBLookupListBox
===============

.. autoclass:: dbwidgets.dbcontrols.DBLookupListBox
   :members:

DBNavigator
===========

.. autoclass:: dbwidgets.dbcontrols.DBNavigator
   :members:

DBGrid
======

.. autoclass:: dbwidgets.dbcontrols.DBGrid
   :members:

GridColumn
==========

.. autoclass:: dbwidgets.dbcontrols.GridColumn
   :members:

DataSetTableModel
=================

.. autoclass:: dbwidgets.dbcontrols.DataSetTableModel
   :members:

DBCtrlGrid
==========

.. autoclass:: dbwidgets.dbcontrols.DBCtrlGrid
   :members:

RecordSource
============

.. autoclass:: dbwidgets.dbcontrols.RecordSource
   :members:

RecordProxy
===========

.. autoclass:: dbwidgets.dbcontrols.RecordProxy
   :members:

Example
-------

``demo_dbcontrols.py`` in the repository builds a master detail window out
of these controls. The short version:

.. code-block:: python

    from dbwidgets.dbcontrols import DBGrid, DBNavigator, DBEdit, DBText

    DBGrid(parent, city_source)              # master grid
    DBNavigator(parent, city_source)         # its button row

    DBText(parent, city_source, "name")      # follows the selected city
    DBGrid(parent, district_source)          # follows it as well
    DBEdit(parent, district_source, "name")  # edits the current district


DBMySQL
=======

.. autoclass:: dbwidgets.DBMySQL
   :members:

Also available as ``DBMariaDB``: MariaDB speaks the same dialect for
everything used here.


###########
Qt Designer
###########

Every control can be laid out in Qt Designer, and with a project file the
form shows real data while it is being designed::

    PYSIDE_DESIGNER_PLUGINS=/path/to/dbwidgets/designer_plugins pyside6-designer

Designer executes every Python file in the directory it is given, so it must
be pointed at ``designer_plugins`` and never at the repository. See the *Qt
Designer* section of the README for the rest of the workflow, including the
macOS framework caveat.

Project
=======

.. autoclass:: dbwidgets.project.Project
   :members:

.. autofunction:: dbwidgets.project.find_project

Setting up the connection
=========================

.. autoclass:: dbwidgets.connection.ConnectionDialog
   :members:

.. autoclass:: dbwidgets.connection.ConnectionPage
   :members:

.. autoclass:: dbwidgets.connection.SourcesPage
   :members:

.. autofunction:: dbwidgets.connection.connect

Binding
=======

.. autofunction:: dbwidgets.binding.bind

.. autofunction:: dbwidgets.binding.ui_loader

.. autofunction:: dbwidgets.binding.set_design_sources

.. autofunction:: dbwidgets.binding.design_source


####################################
GUI Classes (original API)
####################################

The three classes below are the original dbwidgets API, kept so that
existing applications keep working. New code should use the data aware
controls above.

DBCombobox
==========

.. autoclass:: dbwidgets.widgets.DBComboBox
   :members:

DBNavigatorWidget
=================

.. autoclass:: dbwidgets.widgets.DBNavigatorWidget
   :members:

DBTableWidget
=============

.. autoclass:: dbwidgets.widgets.DBTableWidget
   :members:


Example
=======

In the example below, the database has two tables: city and district:

.. code-block:: sql

    CREATE TABLE city (
       id INTEGER NOT NULL,
       name VARCHAR,
       photo BLOB,
       PRIMARY KEY (id)
    );

    CREATE TABLE district (
       id INTEGER NOT NULL,
       name VARCHAR,
       city_id INTEGER,
       PRIMARY KEY (id),
       FOREIGN KEY(city_id) REFERENCES city (id)
    );

City and district tables are connected with one to many relationship. One city has many districts.

.. code-block:: python
    :linenos:

    import  sys
    from dbwidgets import DBSQLite
    from dbwidgets.widgets import DBComboBox, DBTableWidget, DBNavigatorWidget
    from PySide6.QtWidgets import QApplication, QDialog
    from ui_test import Ui_Dialog

    class MainWindow(QDialog, Ui_Dialog):
        def __init__(self, app=None):
            super(MainWindow, self).__init__()
            self.app = app
            self.db = DBSQLite("test.db")
            self.db.extract()
            self.setupUi(self)
            self.city = DBComboBox(self.widget1, self.db, "city", "name", "id", 34)
            self.district = DBComboBox(self.widget2, self.db, "district", "name", "id")
            self.district.setMaster(self.city, "city_id")
            self.districtlist = DBTableWidget(self.widget3, self.db, "district")
            self.districtlist.setMaster(self.city, "city_id")
            self.citylist = DBTableWidget(self.widget4, self.db, "city")
            self.districtlist.setMaster(self.citylist, "city_id")
            self.show()

    if __name__ == "__main__":
        app = QApplication(sys.argv)
        mainWin = MainWindow(app)
        ret = app.exec()
        app.exit()
        sys.exit(ret)


* Line 11, we  create the database object by giving connection parameters. For sqlite, file name is sufficient.
* Line 12, call extract() to create the table objects inside database object.
* Line 14, place combobox widget for city table. Here, self.widget1 is the placeholder on ui definition. self.db is the database, "city" is the name of the table, "name" is the column for displaying inside combobox. 34 is the optional default value of the primary key for the combobox to display first.
* Line 15, place the combobox for "district" table. Similar parameters as above.
* Line 16, now we will create a master detail connection between these two comboboxes. We will call detail table's setMaster method. self.city is the widget to use as master, "city_id" is the column name on the detail table, in our example, "district" table's "city_id" column.


With three lines, we have two comboboxes connected with master-detail relationship.


* Line 17 for creating a DBTableWidget for "district" table.
* Line 18 to connect "district" dbtablewidget to city combobox
* Line 19 to create a dbtablewidget for "city" table.
* Line 20 to connect "district" dbtablewidget to "city" dbtablewidget


##########
Trademarks
##########

Delphi and VCL are trademarks of Embarcadero Technologies, Inc. Borland is a
trademark of its respective owner. This project is not affiliated with,
endorsed by, or sponsored by any of them. Those names are used here only to
describe which well known components the classes in this library are modelled
on. dbwidgets is an independent implementation written from scratch; no
Delphi, VCL or Lazarus source code was used.
