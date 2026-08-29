###########
Walkthrough
###########

This is the guide from an empty directory to a form drawn in Qt Designer
that shows live data. Every code block below is a file in ``examples/``,
included here as it is on disk, and each one is run by the test suite, so
what is printed here is what actually works.

Run any of them from the repository::

    python examples/01_dataset_basics.py

They all work on a throwaway copy of ``test.db``, so inserting and deleting
records while trying things out never touches the file under version
control.

.. literalinclude:: ../../examples/demo_database.py
   :language: python
   :caption: examples/demo_database.py


************
Installation
************

The library needs PySide6 and nothing else. The database drivers are
optional, one per database::

    pip install PySide6

    pip install psycopg2-binary     # postgresql
    pip install PyMySQL             # mysql and mariadb

    pip install .                   # dbwidgets itself

To run the test suite, and to have the postgresql tests bring up their own
server::

    pip install pytest pgserver psycopg2-binary PyMySQL
    pytest

SQLite needs no driver: it is part of Python.


*******************
What the pieces are
*******************

There are three layers, and it helps to know which one a problem belongs to.

===========================  ==================================================
Layer                        What it holds
===========================  ==================================================
:mod:`dbwidgets`             ``DB``, ``Table``, ``Column``. The schema, read
                             out of the database itself.
:mod:`dbwidgets.dataset`     ``DataSet``, ``QueryDataSet``, ``DataSource``,
                             ``Field``. A cursor over records, an edit state
                             and master detail. No widgets here.
:mod:`dbwidgets.dbcontrols`  The controls. Each one attaches to a
                             ``DataSource`` and follows the current record.
===========================  ==================================================

Two more modules exist for forms built in Designer:
:mod:`dbwidgets.project` reads ``dbwidgets.json``,
:mod:`dbwidgets.binding` attaches the sources it describes to the widgets on
a form, and :mod:`dbwidgets.connection` is the dialog that writes that file.


**********************
What the schema needs
**********************

Two things, and both are ordinary database design:

* **a primary key on every table you mean to edit.** Without one a row
  cannot be addressed, so the dataset reports ``can_update == False``, the
  controls go read only and the navigator greys out edit and delete. New
  records can still be inserted.
* **foreign keys where a detail follows a master.** They are what lets
  ``set_master_source`` work without being told any column names.

Everything else, including which columns exist and what type they are, is
read with ``db.extract()``.


************************
1. Datasets, no widgets
************************

Start without a window at all. A ``DataSet`` is a cursor: it has a current
record, it can be walked, and edits go through a buffer that can be thrown
away.

.. literalinclude:: ../../examples/01_dataset_basics.py
   :language: python
   :caption: examples/01_dataset_basics.py

The states are the four Delphi has: ``INACTIVE``, ``BROWSE``, ``EDIT`` and
``INSERT``. ``edit()`` copies the record into a buffer, ``post()`` writes it
and ``cancel()`` drops it. Scrolling away from a pending edit posts it, as
the VCL does.


*******************
2. A first form
*******************

Three widgets on one source. Nothing is connected by hand: selecting a row
in the grid moves the editors, the navigator drives the same record, and
typing in the editor puts the dataset into ``EDIT``.

.. literalinclude:: ../../examples/02_first_form.py
   :language: python
   :caption: examples/02_first_form.py

Keep a reference to the dataset and the source. They are ordinary Python
objects, and a form that only holds the widgets will find them collected.


**********************
3. Master and detail
**********************

``set_master_source`` is called with the master's source and nothing else.
The foreign key already says that ``district.city_id`` points at ``city.id``,
so that is the link that gets made.

.. literalinclude:: ../../examples/03_master_detail.py
   :language: python
   :caption: examples/03_master_detail.py

Name the columns yourself when the schema does not say, or when there is
more than one foreign key between the tables::

    district.set_master_source(city_source, ["id"], ["city_id"])

Because the link is on the dataset rather than on a widget, every control on
the detail follows at once, and a detail can be a master in turn.


*************************
4. Lookups and pictures
*************************

``DBLookupComboBox`` does two different jobs, and which one depends on
whether it is given a data field.

.. literalinclude:: ../../examples/04_lookup_and_picture.py
   :language: python
   :caption: examples/04_lookup_and_picture.py

``DBImage`` reads a blob and draws it. Unless it is read only it writes one
back too: Ctrl+C, Ctrl+V, Ctrl+X and Delete work, an image file can be
dropped on it, and the context menu adds load and save. From code::

    picture.load_from_file("view.jpg")
    picture.save_to_file("view.jpg")
    picture.paste()
    picture.clear_image()

With ``auto_display`` off it shows the size of the blob and waits for
``load_picture()`` or a double click, which is what a table of large
pictures wants.


*******************************
5. Joins and derived fields
*******************************

``DataSet`` covers one table. For anything else there is ``QueryDataSet``,
which runs any select and is read only, because the rows of a join have no
single table to be written back to. Parameters are written ``:name`` and are
filled from the master's current record.

A dataset can also carry fields that are not columns: a **lookup** field
reads its value from another dataset, and a **calculated** field works one
out per record. Both are read only, and neither reaches the SQL.

.. literalinclude:: ../../examples/05_query_and_fields.py
   :language: python
   :caption: examples/05_query_and_fields.py


********************************
6. Describing it in a file
********************************

Everything above can be written down instead of coded. ``dbwidgets.json``
holds the connection, the named sources, the master links and the lookup
fields, and :class:`~dbwidgets.project.Project` opens the lot.

.. literalinclude:: ../../examples/06_project_and_bind.py
   :language: python
   :caption: examples/06_project_and_bind.py

This is what makes a form drawn in Designer possible: the form names a
source, the file says what the name means.


*********************************
7. Developing with Qt Designer
*********************************

The controls are Qt Designer widgets, and the form below was drawn in it
rather than written. What is in the window is not a preview: those are real
records, read from the database while the form is being laid out, the way
the Delphi IDE has always done it.

.. image:: images/01_widget_box.png
   :width: 15cm
   :alt: examples/city_form.ui open in Qt Designer, showing live data

Starting Designer
=================

Qt Designer runs **every** Python file in the directory it is pointed at, so
it must be given ``designer_plugins`` and never the repository, or it will
run the demo applications and hang::

    PYSIDE_DESIGNER_PLUGINS=/path/to/dbwidgets/designer_plugins pyside6-designer

On macOS ``pyside6-designer`` may stop with a ``dyld`` error about a missing
``Python3.framework`` under ``/Applications/Xcode.app``. That happens when
only the command line tools are installed; point it at the framework that is
actually there::

    FRAMEWORKS=/Library/Developer/CommandLineTools/Library/Frameworks
    export DYLD_INSERT_LIBRARIES=$FRAMEWORKS/Python3.framework/Versions/3.9/Python3
    export PYSIDE_DESIGNER_PLUGINS=$PWD/designer_plugins
    .venv/lib/python3.9/site-packages/PySide6/Designer.app/Contents/MacOS/Designer

Step 1: the connection
======================

Do this first. Until Designer knows which database to talk to, the controls
have nothing to show and the form is laid out blind.

The plugin puts a **dbwidgets** menu on the menu bar. *Data sources...*
opens a dialog with two tabs. The first picks the driver and the file or the
server, and says straight away whether it works:

.. image:: images/04_connection_dialog.png
   :width: 11cm
   :alt: the connection tab of the data sources dialog

A password is only written to the project file if you tick the box.
Otherwise it is used for the design time connection and forgotten, which is
what you want for a file that goes into version control.

The second tab lists the tables. Tick the ones the form needs, give each a
name, and set an order. The master of each table is filled in from its
foreign keys, so most of the time there is nothing to change:

.. image:: images/05_sources_dialog.png
   :width: 11cm
   :alt: the sources tab, with the master detected from the foreign key

Saving writes ``dbwidgets.json`` next to the form and reopens the sources.
Every widget already on the form refills at once.

Step 2: a form to put them on
=============================

*File -> New...* and pick **Widget**. A dbwidgets control is an ordinary
widget, so it goes on a plain form, a dialog or a main window equally well.

Step 3: dropping a control
==========================

The controls are in the widget box under **dbwidgets**, below Qt's own
groups. Drag one onto the form as usual:

.. image:: images/06_widget_box_only.png
   :width: 5.5cm
   :alt: the dbwidgets group in the widget box

Step 4: naming the source
=========================

A widget on the form does not hold a data source, it names one. Select the
control and fill in its own properties, which sit at the bottom of the
property editor under the class name:

.. image:: images/07_property_editor_only.png
   :width: 8cm
   :alt: the DBGrid section of the property editor

The moment ``dataSourceName`` is set, the control fills with records. If it
stays empty, the name does not match anything in ``dbwidgets.json``.

Step 5: the rest of the form
============================

Which properties a control needs depends on what it does.

=============================  ===============================================
Control                        Properties
=============================  ===============================================
``DBText``, ``DBEdit``,        ``dataSourceName``, ``dataField``.
``DBMemo``, ``DBRichEdit``     ``dataReadOnly`` stops it writing back.
``DBCheckBox``                 the same, plus ``valueChecked`` and
                               ``valueUnchecked``.
``DBRadioGroup``               the same, plus ``itemList``, ``valueList`` and
                               ``columnCount``. The lists are separated by
                               semicolons.
``DBComboBox``, ``DBListBox``  the same, plus ``itemList`` and ``valueList``.
                               These hold a fixed list, not a table.
``DBImage``                    the same, plus ``stretchPicture``,
                               ``centerPicture`` and ``autoDisplay``.
``DBLookupComboBox``,          ``listSourceName``, ``keyField`` and
``DBLookupListBox``            ``listField`` say where the entries come from.
                               Add ``dataSourceName`` and ``dataField`` to
                               edit a foreign key; leave them empty and the
                               control selects the record of the list itself,
                               which makes it a master picker.
``DBGrid``                     ``dataSourceName``, ``columnNames`` (semicolon
                               separated, empty means every column),
                               ``gridReadOnly``, ``sortable``.
``DBNavigator``                ``dataSourceName``, ``visibleButtons``,
                               ``confirmDelete``.
``DBCtrlGrid``                 ``dataSourceName``, ``panelRows``,
                               ``panelHeight``.
=============================  ===============================================

A lookup control carries both sets, and the property editor shows them
together:

.. image:: images/03_picker_properties.png
   :width: 15cm
   :alt: the property editor showing listSourceName, keyField and listField

Nothing else is connected. Two controls naming the same source are on the
same record, and a detail follows its master because the project file says
so, not because the form does.

Step 6: layouts
===============

Lay the form out with Designer's own layout buttons, as with any Qt form.
``DBGrid`` and ``DBCtrlGrid`` want to grow, the editors do not, so a vertical
layout with the grid given the stretch usually reads well.

Step 7: saving and running
==========================

Designer writes the properties into the ``.ui``:

.. literalinclude:: ../../examples/city_form.ui
   :language: xml
   :caption: examples/city_form.ui, the grid
   :lines: 38-43

And the application loads it:

.. literalinclude:: ../../examples/07_designer_form.py
   :language: python
   :caption: examples/07_designer_form.py

.. warning::

   Load the ``.ui``, do not compile it. ``pyside6-uic`` silently drops
   properties it does not recognise, so ``dataSourceName`` and ``dataField``
   never reach the generated Python.
   :func:`~dbwidgets.binding.ui_loader` keeps them, because it instantiates
   the real classes and Qt applies the properties through the meta object
   system.

   If you would rather compile, promotion still works; you then attach the
   sources yourself after ``setupUi``::

       self.setupUi(self)
       self.nameEdit.set_data_source(self.district_source, "name")

Changing the database while the form is open
============================================

*Data sources...* again, or *Reload project* if the file was edited by hand.
Both reconnect and hand the sources back to the controls, so the open form
refills without Designer being restarted. That is the quickest way to see a
form against real data from another server.

Without the plugin
==================

Promotion needs no plugin at all. Drop the base widget, right click,
*Promote to...*, class ``DBEdit``, header ``dbwidgets.dbcontrols``. Designer
then shows a plain ``QLineEdit`` and knows nothing about data, so there is no
live data and no ``dataField`` to fill in; the wiring is done in code after
``setupUi``. Every one of the fourteen controls can be built from a bare
parent, which is what promotion needs.

When something does not show up
===============================

============================================  ===============================
What you see                                  What it usually is
============================================  ===============================
Designer hangs on startup                     ``PYSIDE_DESIGNER_PLUGINS``
                                              points at the repository rather
                                              than at ``designer_plugins``,
                                              so the demo applications were
                                              run.
No **dbwidgets** group in the widget box      the plugin did not load. Start
                                              Designer from a terminal and
                                              read what it prints.
The group is there but nothing has data       no ``dbwidgets.json`` was
                                              found. Open *Data sources...*
                                              and save one.
One control is empty, the others are full     ``dataSourceName`` does not
                                              match a name in the project, or
                                              ``dataField`` is not a column
                                              of that table.
Everything works in Designer, nothing does    the ``.ui`` was compiled with
at run time                                   ``pyside6-uic``. Load it with
                                              :func:`~dbwidgets.binding.ui_loader`
                                              instead.
============================================  ===============================


***************************************
8. PostgreSQL, MySQL and MariaDB
***************************************

Only the connection changes. The dataset layer asks the driver for its
placeholder, so the same datasets, the same controls and the same ``.ui``
work against any of them.

.. literalinclude:: ../../examples/08_other_databases.py
   :language: python
   :caption: examples/08_other_databases.py

===============  =============  ===========================================
Driver           Placeholder    New keys come back through
===============  =============  ===========================================
SQLite           ``?``          ``lastrowid``
PostgreSQL       ``%s``         ``RETURNING``
MySQL, MariaDB   ``%s``         ``lastrowid``
===============  =============  ===========================================

Two things worth knowing, both found by running against real servers:

* the postgresql connection is opened with autocommit. Without it psycopg2
  opens a transaction on the first query and never closes it, and the
  connection sits *idle in transaction* holding locks.
* ``insert()`` does not send the database's own defaults. PostgreSQL reports
  them as SQL expressions such as ``nextval('city_id_seq'::regclass)``,
  which is a description, not a value. To prefill a new record yourself, the
  counterpart of Delphi's ``DefaultExpression``::

      district.defaults["name"] = "unnamed"


*******************************
Testing an application
*******************************

The controls are ordinary widgets, so they can be driven without a display.
Set the platform before PySide6 is imported and the whole suite runs
headless::

    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

A test then reads like the application does::

    city.locate("name", "Ankara")
    assert grid.table_model.rowCount() == 25
    assert edit.text() == "Ankara"

    navigator.buttons["insert"].click()
    assert dataset.state is DataSetState.INSERT

Work on a copy of the database, the way ``examples/demo_database.py`` does,
so a test that inserts a record leaves nothing behind.
