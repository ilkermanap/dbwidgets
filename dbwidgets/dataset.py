"""
Delphi / VCL style data access layer.

This module provides the two classes that sit between the database schema
(:class:`dbwidgets.DB`) and the data aware widgets in
:mod:`dbwidgets.dbcontrols`:

* :class:`DataSet`     -- the equivalent of Delphi's ``TDataSet``. A cursor
  over one table, with a current record, an edit state and master/detail
  support.
* :class:`DataSource`  -- the equivalent of Delphi's ``TDataSource``. The
  single point every data aware control subscribes to.

Keeping the relationship on the dataset instead of on the widget is what
allows several widgets to show the same table and stay in sync, exactly the
way it works in VCL.
"""

import re
from enum import Enum

from PySide6.QtCore import QObject, Signal

from . import Column, Table


class DataSetState(Enum):
    """State of a :class:`DataSet`.

    The four states and the transitions between them follow the model used
    by the VCL data access components.

    """

    INACTIVE = "inactive"
    BROWSE = "browse"
    EDIT = "edit"
    INSERT = "insert"


class Field:
    """Accessor for one column of the current record.

    Equivalent of Delphi's ``TField``. Reading :attr:`value` returns the
    value of the current record, writing it puts the dataset into edit mode
    and stores the value in the edit buffer until ``post()`` is called.

    Attributes
    ----------
    dataset : DataSet
        Dataset this field belongs to.

    column : dbwidgets.Column
        Schema information for the column.

    index : int
        Position of the column in the dataset.

    """

    def __init__(self, dataset, column, index):
        self.dataset = dataset
        self.column = column
        self.index = index

    @property
    def name(self):
        """Name of the column."""
        return self.column.name

    @property
    def datatype(self):
        """Data type of the column as reported by the database."""
        return self.column.datatype

    @property
    def is_primary(self):
        """True if the column is part of the primary key."""
        return self.column.primary_key

    @property
    def value(self):
        """Value of this field in the current record."""
        return self.dataset.field_value(self.name)

    @value.setter
    def value(self, newvalue):
        self.dataset.set_field_value(self.name, newvalue)

    def as_string(self):
        """Value as a string, ``""`` when the value is NULL."""
        value = self.value
        return "" if value is None else str(value)

    def __str__(self):
        return f"{self.name} = {self.as_string()}"


class _RecordValues:
    """Reads one row of a dataset by column name.

    Handed to the function of a calculated field, so that it can be written
    as ``lambda record: record["salary"] * 12``.

    """

    def __init__(self, dataset, row):
        self._dataset = dataset
        self._row = row

    def __getitem__(self, name):
        return self._dataset.value_at(self._row, name)

    def get(self, name, default=None):
        value = self._dataset.value_at(self._row, name)
        return default if value is None else value


class DataSet(QObject):
    """A navigable, editable cursor over a single table.

    Equivalent of Delphi's ``TDataSet``. The dataset holds the rows of the
    table, a current record pointer, and an edit buffer. Widgets never talk
    to a dataset directly, they go through a :class:`DataSource`.

    Attributes
    ----------
    db : dbwidgets.DB
        Database the table lives in.

    tablename : str
        Name of the table.

    filter : str or None
        Extra SQL condition appended to the where clause. Use placeholders
        and supply the values through :attr:`filter_params`.

    filter_params : tuple
        Values bound to the placeholders in :attr:`filter`.

    order_by : str or None
        Column list for the order by clause.

    field_names : list
        Column names, in table order.

    fields : dict
        :class:`Field` objects, column name as key.

    key_fields : list
        Names of the primary key columns.

    defaults : dict
        Values used to prefill a new record, column name as key. The
        counterpart of Delphi's ``DefaultExpression``. Empty by default, so
        the database applies its own defaults.

    read_only : bool
        When True the dataset refuses every edit, insert and delete.

    """

    before_open = Signal()
    after_open = Signal()
    after_close = Signal()
    before_scroll = Signal()
    after_scroll = Signal()
    after_post = Signal()
    after_delete = Signal()
    after_cancel = Signal()
    state_changed = Signal(object)
    data_changed = Signal()
    layout_changed = Signal()

    def __init__(self, db, tablename, filter=None, filter_params=(),
                 order_by=None, parent=None):
        """
        Parameters
        ----------
        db : dbwidgets.DB
            An extracted database object.

        tablename : str
            Name of the table to open.

        filter : str, optional
            Extra SQL condition, placeholders allowed.

        filter_params : tuple, optional
            Values for the placeholders in ``filter``.

        order_by : str, optional
            Column list for the order by clause.

        """
        super().__init__(parent)
        if tablename not in db.tables:
            raise KeyError(f"Table {tablename} not found in database")

        self.db = db
        self.tablename = tablename
        self.table = db.tables[tablename]
        self.filter = filter
        self.filter_params = tuple(filter_params)
        self.order_by = order_by

        self._init_fields(self.table)
        self._init_cursor()

    def _init_fields(self, table):
        """Build the :class:`Field` objects from ``table``."""
        self.table = table
        self.data_field_names = list(table.columns.keys())
        self.field_names = list(self.data_field_names)
        self.fields = {}
        for index, name in enumerate(self.data_field_names):
            self.fields[name] = Field(self, table.columns[name], index)
        self.key_fields = [name for name in self.data_field_names
                           if table.columns[name].primary_key]
        self.calculated = {}
        self.lookups = {}
        self.defaults = {}

    # ------------------------------------------------------------------
    # derived fields
    # ------------------------------------------------------------------

    def is_data_field(self, name):
        """True when ``name`` is a real column, not a derived field."""
        return name in self.data_field_names

    def add_calculated_field(self, name, function, datatype="CALCULATED"):
        """Add a field whose value is worked out per record.

        The counterpart of a field with ``FieldKind`` ``fkCalculated`` and an
        ``OnCalcFields`` handler in Delphi.

        Parameters
        ----------
        name : str
            Name of the new field.

        function : callable
            Called as ``function(record)`` where ``record`` reads the other
            fields of that row by name, and returns the value.

        datatype : str, optional
            Reported as the field's data type.

        Returns
        -------
        Field
            The field that was added.

        """
        if name in self.fields:
            raise Exception(f"Field {name} already exists in {self.tablename}")
        column = Column(name, datatype)
        self.table.addColumn(column)
        self.calculated[name] = function
        self.field_names.append(name)
        self.fields[name] = Field(self, column, len(self.field_names) - 1)
        self.layout_changed.emit()
        self.data_changed.emit()
        return self.fields[name]

    def add_lookup_field(self, name, key_field, lookup_source,
                         lookup_key_field, result_field,
                         datatype="LOOKUP"):
        """Add a field whose value is read from another dataset.

        The counterpart of a field with ``FieldKind`` ``fkLookup`` in Delphi.

        Parameters
        ----------
        name : str
            Name of the new field.

        key_field : str
            Column of this dataset holding the value to look up.

        lookup_source : DataSource
            Source holding the dataset to look in.

        lookup_key_field : str
            Column of the lookup dataset matched against ``key_field``.

        result_field : str
            Column of the lookup dataset whose value becomes the value of
            this field.

        Returns
        -------
        Field
            The field that was added.

        """
        if name in self.fields:
            raise Exception(f"Field {name} already exists in {self.tablename}")
        lookup = lookup_source.dataset
        if lookup is None:
            raise Exception("Lookup source has no dataset")
        for column_name in (lookup_key_field, result_field):
            if column_name not in lookup.fields:
                raise Exception(f"Column {column_name} not found in "
                                f"{lookup.tablename}")
        if key_field not in self.fields:
            raise Exception(f"Column {key_field} not found in "
                            f"{self.tablename}")

        column = Column(name, datatype)
        self.table.addColumn(column)
        self.lookups[name] = {
            "key_field": key_field,
            "source": lookup_source,
            "lookup_key_field": lookup_key_field,
            "result_field": result_field,
            "cache": None,
        }
        self.field_names.append(name)
        self.fields[name] = Field(self, column, len(self.field_names) - 1)
        lookup.layout_changed.connect(self._drop_lookup_caches)
        self.layout_changed.emit()
        self.data_changed.emit()
        return self.fields[name]

    def _drop_lookup_caches(self):
        for spec in self.lookups.values():
            spec["cache"] = None
        self.layout_changed.emit()
        self.data_changed.emit()

    def _lookup_value(self, name, key):
        spec = self.lookups[name]
        if spec["cache"] is None:
            lookup = spec["source"].dataset
            cache = {}
            if lookup is not None:
                for row in range(lookup.record_count):
                    cache[lookup.value_at(row, spec["lookup_key_field"])] = \
                        lookup.value_at(row, spec["result_field"])
            spec["cache"] = cache
        return spec["cache"].get(key)

    def _derived_value(self, name, row):
        if name in self.lookups:
            key = self.value_at(row, self.lookups[name]["key_field"])
            return self._lookup_value(name, key)
        return self.calculated[name](_RecordValues(self, row))

    def _init_cursor(self):
        """Reset the cursor, the buffer and the master detail link."""
        self._records = []
        self._index = -1
        self._buffer = None
        self._eof = True
        self._bof = True
        self._state = DataSetState.INACTIVE

        self.master_source = None
        self.master_fields = []
        self.detail_fields = []
        self.read_only = False

    # ------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------

    @property
    def state(self):
        """Current :class:`DataSetState`."""
        return self._state

    @property
    def active(self):
        """True when the dataset is open."""
        return self._state is not DataSetState.INACTIVE

    @property
    def editing(self):
        """True when the dataset is in edit or insert mode."""
        return self._state in (DataSetState.EDIT, DataSetState.INSERT)

    @property
    def can_sort(self):
        """True when the rows can be reordered by naming a column."""
        return True

    @property
    def can_insert(self):
        """True when new records can be added."""
        return not self.read_only

    @property
    def can_update(self):
        """True when existing records can be changed or deleted.

        A table without a primary key has no way of addressing a single row,
        so its existing records are read only. New records can still be
        inserted into it. Setting :attr:`read_only` closes both doors, which
        is what Qt Designer does so that laying out a form cannot change
        data.

        """
        return bool(self.key_fields) and not self.read_only

    def _set_state(self, state):
        if self._state is not state:
            self._state = state
            self.state_changed.emit(state)

    # ------------------------------------------------------------------
    # open / close / refresh
    # ------------------------------------------------------------------

    def open(self):
        """Load the rows and go to the first record."""
        self.before_open.emit()
        self._load()
        self._set_state(DataSetState.BROWSE)
        self.after_open.emit()
        self.layout_changed.emit()
        self.data_changed.emit()
        return self

    def close(self):
        """Drop the rows and go back to the inactive state."""
        self._records = []
        self._index = -1
        self._buffer = None
        self._eof = True
        self._bof = True
        self._set_state(DataSetState.INACTIVE)
        self.after_close.emit()
        self.layout_changed.emit()
        self.data_changed.emit()

    def refresh(self):
        """Re-run the query, trying to stay on the current record."""
        if not self.active:
            return
        keys = self.current_key()
        self._load()
        if keys is not None and not self._locate_key(keys):
            self._index = min(self._index, len(self._records) - 1)
        self.layout_changed.emit()
        self.data_changed.emit()

    def _build_where(self):
        """Return ``(fragment, params, has_rows)`` for the where clause."""
        clauses = []
        params = []
        placeholder = getattr(self.db, "placeholder", "?")

        if self.master_source is not None:
            master = self.master_source.dataset
            if master is None or not master.active or master.is_empty:
                return "", [], False
            for master_field, detail_field in zip(self.master_fields,
                                                  self.detail_fields):
                clauses.append(f'"{detail_field}" = {placeholder}')
                params.append(master.field_value(master_field))

        if self.filter:
            clauses.append(f"({self.filter})")
            params.extend(self.filter_params)

        if not clauses:
            return "", [], True
        return " where " + " and ".join(clauses), params, True

    def _load(self):
        columns = ", ".join(f'"{name}"' for name in self.data_field_names)
        where, params, has_rows = self._build_where()
        if not has_rows:
            self._records = []
        else:
            sql = f'select {columns} from "{self.tablename}"{where}'
            if self.order_by:
                sql += f" order by {self.order_by}"
            self._records = [list(row) for row in self.db.select(sql, params)]
        self._buffer = None
        self._index = 0 if self._records else -1
        self._eof = not self._records
        self._bof = not self._records

    # ------------------------------------------------------------------
    # navigation
    # ------------------------------------------------------------------

    @property
    def records(self):
        """The loaded rows, as a list of lists. Read only, do not mutate."""
        return self._records

    @property
    def record_count(self):
        """Number of loaded rows."""
        return len(self._records)

    @property
    def is_empty(self):
        """True when the dataset holds no rows."""
        return not self._records

    @property
    def rec_no(self):
        """One based index of the current record, 0 when empty."""
        return self._index + 1 if self._index >= 0 else 0

    @property
    def eof(self):
        """True when the cursor has moved past the last record."""
        return self._eof

    @property
    def bof(self):
        """True when the cursor has moved before the first record."""
        return self._bof

    def _scroll_to(self, index):
        if self.editing:
            self.post()
        if index == self._index:
            return
        self.before_scroll.emit()
        self._index = index
        self._buffer = None
        self.after_scroll.emit()
        self.data_changed.emit()

    def first(self):
        """Move to the first record."""
        if self.is_empty:
            return
        self._bof = True
        self._eof = False
        self._scroll_to(0)

    def last(self):
        """Move to the last record."""
        if self.is_empty:
            return
        self._eof = True
        self._bof = False
        self._scroll_to(len(self._records) - 1)

    def next(self):
        """Move to the next record, sets :attr:`eof` when already at the end."""
        if self.is_empty:
            return
        if self._index < len(self._records) - 1:
            self._bof = False
            self._eof = False
            self._scroll_to(self._index + 1)
        else:
            self._eof = True

    def prior(self):
        """Move to the previous record, sets :attr:`bof` at the beginning."""
        if self.is_empty:
            return
        if self._index > 0:
            self._bof = False
            self._eof = False
            self._scroll_to(self._index - 1)
        else:
            self._bof = True

    def move_by(self, distance):
        """Move ``distance`` records forward, negative values move back."""
        if self.is_empty:
            return
        target = max(0, min(len(self._records) - 1, self._index + distance))
        self.go_to_row(target)

    def go_to_row(self, index):
        """Move to the record at position ``index``, zero based."""
        if 0 <= index < len(self._records):
            self._bof = index == 0
            self._eof = index == len(self._records) - 1
            self._scroll_to(index)

    def locate(self, fieldnames, values):
        """Move to the first record matching ``values``.

        Parameters
        ----------
        fieldnames : str or list
            One column name, or a list of column names.

        values : object or list
            Value, or list of values matching ``fieldnames``.

        Returns
        -------
        bool
            True when a matching record was found.

        """
        if isinstance(fieldnames, str):
            fieldnames = [fieldnames]
            values = [values]
        for row in range(len(self._records)):
            if all(self.value_at(row, name) == value
                   for name, value in zip(fieldnames, values)):
                self.go_to_row(row)
                return True
        return False

    def current_key(self):
        """Primary key values of the current record, ``None`` when unknown."""
        if not self.key_fields or self._index < 0 or self.is_empty:
            return None
        record = self._records[self._index]
        return [record[self.data_field_names.index(name)]
                for name in self.key_fields]

    def _locate_key(self, keys):
        indexes = [self.data_field_names.index(name)
                   for name in self.key_fields]
        for row, record in enumerate(self._records):
            if all(record[i] == v for i, v in zip(indexes, keys)):
                self._index = row
                return True
        return False

    # ------------------------------------------------------------------
    # field values
    # ------------------------------------------------------------------

    def field_value(self, name):
        """Value of column ``name`` in the current record or edit buffer."""
        if self._buffer is not None:
            return self._buffer.get(name)
        if 0 <= self._index < len(self._records):
            return self.value_at(self._index, name)
        return None

    def set_field_value(self, name, value):
        """Store ``value`` for column ``name``, entering edit mode if needed."""
        if name not in self.fields:
            raise KeyError(f"No column {name} in table {self.tablename}")
        if not self.is_data_field(name):
            raise Exception(
                f"Field {name} is calculated or looked up, it cannot be set")
        if not self.editing:
            self.edit()
        if self._buffer is None:
            return
        if self._buffer.get(name) == value:
            return
        self._buffer[name] = value
        self.data_changed.emit()

    def value_at(self, row, column):
        """Value at ``row`` / ``column``, column given by name or index."""
        if not 0 <= row < len(self._records):
            return None
        if isinstance(column, str):
            if column in self.calculated or column in self.lookups:
                return self._derived_value(column, row)
            column = self.data_field_names.index(column)
        return self._records[row][column]

    def __getitem__(self, name):
        return self.field_value(name)

    def __setitem__(self, name, value):
        self.set_field_value(name, value)

    # ------------------------------------------------------------------
    # editing
    # ------------------------------------------------------------------

    def edit(self):
        """Put the dataset into edit mode, copying the current record.

        Raises
        ------
        Exception
            When the table has no primary key, so the record cannot be
            written back.

        """
        if self.editing:
            return
        if not self.active or self.is_empty:
            return
        if not self.can_update:
            raise Exception(
                f"Table {self.tablename} has no primary key, "
                f"cannot edit existing records")
        record = self._records[self._index]
        self._buffer = dict(zip(self.data_field_names, record))
        self._set_state(DataSetState.EDIT)

    def insert(self):
        """Start a new, empty record."""
        if not self.active:
            return
        if self.editing:
            self.post()
        self._buffer = {}
        for name in self.data_field_names:
            # the database default is left to the database: postgresql
            # reports it as an SQL expression, not as a value
            self._buffer[name] = self.defaults.get(name)
        if self.master_source is not None:
            master = self.master_source.dataset
            if master is not None and not master.is_empty:
                for master_field, detail_field in zip(self.master_fields,
                                                      self.detail_fields):
                    self._buffer[detail_field] = master.field_value(master_field)
        self._set_state(DataSetState.INSERT)
        self.data_changed.emit()

    append = insert

    def cancel(self):
        """Throw the edit buffer away and go back to browse mode."""
        if not self.editing:
            return
        self._buffer = None
        self._set_state(DataSetState.BROWSE)
        self.after_cancel.emit()
        self.data_changed.emit()

    def post(self):
        """Write the edit buffer to the database and go back to browse mode."""
        if not self.editing:
            return
        placeholder = getattr(self.db, "placeholder", "?")
        buffer = self._buffer
        state = self._state

        if state is DataSetState.INSERT:
            names = [name for name in self.data_field_names
                     if buffer.get(name) is not None]
            if not names:
                self.cancel()
                return
            columns = ", ".join(f'"{name}"' for name in names)
            marks = ", ".join([placeholder] * len(names))
            sql = f'insert into "{self.tablename}" ({columns}) values ({marks})'
            returning = getattr(self.db, "returning", False)
            if returning and self.key_fields:
                sql += " returning " + ", ".join(
                    f'"{name}"' for name in self.key_fields)
            cursor = self.db.execute_dml(sql, [buffer[name] for name in names])
            keys = [buffer.get(name) for name in self.key_fields]
            if returning and self.key_fields:
                row = cursor.fetchone()
                if row is not None:
                    keys = list(row)
            elif len(self.key_fields) == 1 and keys[0] is None:
                keys = [getattr(cursor, "lastrowid", None)]
        else:
            if not self.can_update:
                raise Exception(
                    f"Table {self.tablename} has no primary key, "
                    f"cannot post changes to an existing record")
            keys = [self._records[self._index][
                        self.data_field_names.index(name)]
                    for name in self.key_fields]
            changed = [name for name in self.data_field_names
                       if buffer[name] != self.value_at(self._index, name)]
            if changed:
                assignments = ", ".join(f'"{n}" = {placeholder}' for n in changed)
                where = " and ".join(f'"{n}" = {placeholder}'
                                     for n in self.key_fields)
                sql = f'update "{self.tablename}" set {assignments} where {where}'
                params = [buffer[name] for name in changed] + keys
                self.db.execute_dml(sql, params)
            keys = [buffer.get(name) for name in self.key_fields]

        self._buffer = None
        self._set_state(DataSetState.BROWSE)
        self._load()
        if keys and keys[0] is not None:
            self._locate_key(keys)
        self.after_post.emit()
        self.layout_changed.emit()
        self.data_changed.emit()

    def delete(self):
        """Delete the current record."""
        if not self.active or self.is_empty:
            return
        if not self.can_update:
            raise Exception(
                f"Table {self.tablename} has no primary key, cannot delete")
        if self.editing:
            self.cancel()
        placeholder = getattr(self.db, "placeholder", "?")
        keys = self.current_key()
        where = " and ".join(f'"{n}" = {placeholder}' for n in self.key_fields)
        self.db.execute_dml(f'delete from "{self.tablename}" where {where}', keys)
        row = self._index
        self._load()
        self.go_to_row(min(row, len(self._records) - 1))
        self.after_delete.emit()
        self.layout_changed.emit()
        self.data_changed.emit()

    # ------------------------------------------------------------------
    # master / detail
    # ------------------------------------------------------------------

    def set_master_source(self, source, master_fields=None, detail_fields=None):
        """Link this dataset to a master, the way ``MasterSource`` does in VCL.

        When ``master_fields`` is omitted the link is derived from the
        foreign key of this table pointing at the master's table.

        Parameters
        ----------
        source : DataSource
            Data source holding the master dataset.

        master_fields : str or list, optional
            Column names in the master table.

        detail_fields : str or list, optional
            Column names in this table, defaults to ``master_fields``.

        """
        if self.master_source is not None:
            self.master_source.data_changed.disconnect(self._master_changed)

        master = source.dataset
        if master is None:
            raise Exception("Data source has no dataset, cannot set master")

        if master_fields is None:
            master_fields, detail_fields = self._detect_link(master)
        if isinstance(master_fields, str):
            master_fields = [master_fields]
        if detail_fields is None:
            detail_fields = list(master_fields)
        if isinstance(detail_fields, str):
            detail_fields = [detail_fields]

        for name in detail_fields:
            if name not in self.fields:
                raise Exception(
                    f"Column {name} not found in {self.tablename}")
        for name in master_fields:
            if name not in master.fields:
                raise Exception(
                    f"Column {name} not found in {master.tablename}")

        self.master_source = source
        self.master_fields = list(master_fields)
        self.detail_fields = list(detail_fields)
        source.data_changed.connect(self._master_changed)
        if self.active:
            self.refresh()
        return self

    def _detect_link(self, master):
        """Find the foreign key of this table pointing at ``master``."""
        for name in self.field_names:
            column = self.table.columns[name]
            if column.foreign_key_table == master.tablename:
                if column.foreign_key_column not in master.fields:
                    raise Exception(
                        f"Foreign key column {column.foreign_key_column} "
                        f"not found in {master.tablename}")
                return [column.foreign_key_column], [name]
        raise Exception(
            f"No foreign key from {self.tablename} to {master.tablename}, "
            f"cannot create master detail link")

    def _master_changed(self, sender=None):
        if not self.active:
            return
        self._load()
        self.layout_changed.emit()
        self.data_changed.emit()


_NAMED_PARAM = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")


class QueryDataSet(DataSet):
    """A dataset over any SELECT, joins included. Delphi's ``TQuery``.

    The rows of a join cannot be written back to a single table, so a query
    dataset is read only: :meth:`edit`, :meth:`insert`, :meth:`post` and
    :meth:`delete` are refused, and every data aware control bound to it
    stays read only. Navigation, master detail and the controls themselves
    work exactly as they do for a :class:`DataSet`.

    Parameters can be written as ``:name``. They are filled from the
    ``params`` dictionary, and any name not found there is looked up in the
    current record of the master source, which is how a detail query follows
    its master.

    Attributes
    ----------
    sql : str
        The statement, with ``:name`` parameters.

    params : dict
        Values for the named parameters.

    """

    def __init__(self, db, sql, params=None, parent=None):
        """
        Parameters
        ----------
        db : dbwidgets.DB
            An extracted database object.

        sql : str
            The select to run. Named parameters are written ``:name``.

        params : dict or sequence, optional
            A dictionary fills the named parameters. A sequence is passed
            straight to the driver, for a statement that already uses the
            driver's own placeholders.

        """
        QObject.__init__(self, parent)
        self.db = db
        self.sql = sql
        self.tablename = "(query)"
        self.filter = None
        self.filter_params = ()
        self.order_by = None

        if isinstance(params, dict):
            self.params = dict(params)
            self.positional_params = ()
        else:
            self.params = {}
            self.positional_params = tuple(params or ())

        placeholder = getattr(db, "placeholder", "?")
        names = []

        def replace(match):
            names.append(match.group(1))
            return placeholder

        self._prepared = _NAMED_PARAM.sub(replace, sql)
        self.param_names = names

        self._init_cursor()
        self._init_fields(self._describe())

    # ------------------------------------------------------------------
    # a query cannot be written back to
    # ------------------------------------------------------------------

    @property
    def can_update(self):
        """Always False: a query result has no single table to write to."""
        return False

    @property
    def can_sort(self):
        """Always False: the order is whatever the statement asks for."""
        return False

    @property
    def can_insert(self):
        """Always False: a query result has no single table to write to."""
        return False

    def insert(self):
        """Not available on a query dataset."""
        raise Exception("A query dataset is read only, cannot insert")

    append = insert

    # ------------------------------------------------------------------
    # loading
    # ------------------------------------------------------------------

    def _bind(self):
        """Values for the parameters, in the order they appear in the sql."""
        if not self.param_names:
            return self.positional_params
        values = []
        master = None
        if self.master_source is not None:
            master = self.master_source.dataset
        for name in self.param_names:
            if name in self.params:
                values.append(self.params[name])
            elif (master is not None and not master.is_empty
                    and name in master.fields):
                values.append(master.field_value(name))
            else:
                values.append(None)
        return values

    def _describe(self):
        """Ask the database for the column list without fetching any rows."""
        sql = f"select * from ({self._prepared}) as dbwidgets_q limit 0"
        columns, _ = self.db.select_with_columns(sql, self._bind())
        return self._make_table(columns)

    def _make_table(self, columns):
        table = Table(self.tablename)
        for name in columns:
            table.addColumn(Column(name, None))
        return table

    def _load(self):
        columns, rows = self.db.select_with_columns(self._prepared,
                                                    self._bind())
        if columns and columns != self.data_field_names:
            self._init_fields(self._make_table(columns))
        self._records = [list(row) for row in rows]
        self._buffer = None
        self._index = 0 if self._records else -1
        self._eof = not self._records
        self._bof = not self._records

    # ------------------------------------------------------------------
    # master detail
    # ------------------------------------------------------------------

    def set_master_source(self, source, master_fields=None,
                          detail_fields=None):
        """Follow ``source``, filling the named parameters from its record.

        Parameters
        ----------
        source : DataSource
            Data source holding the master dataset.

        master_fields : list, optional
            Which parameters come from the master. Defaults to every named
            parameter that has no value in :attr:`params`.

        """
        if self.master_source is not None:
            self.master_source.data_changed.disconnect(self._master_changed)
        if source.dataset is None:
            raise Exception("Data source has no dataset, cannot set master")
        if not self.param_names:
            raise Exception(
                "The statement has no :named parameters, "
                "cannot follow a master")
        self.master_source = source
        self.master_fields = list(
            master_fields or [name for name in self.param_names
                              if name not in self.params])
        self.detail_fields = []
        source.data_changed.connect(self._master_changed)
        if self.active:
            self.refresh()
        return self


class DataSource(QObject):
    """The single point data aware widgets subscribe to.

    Equivalent of Delphi's ``TDataSource``. It forwards everything that
    happens in the dataset to the widgets attached to it.

    The dataset it publishes is :attr:`dataset`, and :attr:`enabled` is the
    VCL trick for stopping a grid from repainting during a long loop.

    """

    data_changed = Signal(object)
    state_changed = Signal()
    dataset_changed = Signal()
    update_data = Signal()

    def __init__(self, dataset=None, parent=None):
        """
        Parameters
        ----------
        dataset : DataSet, optional
            Dataset to publish.

        """
        super().__init__(parent)
        self._dataset = None
        self._enabled = True
        if dataset is not None:
            self.set_dataset(dataset)

    @property
    def dataset(self):
        """The published :class:`DataSet`."""
        return self._dataset

    def set_dataset(self, dataset):
        """Attach ``dataset`` to this source."""
        if self._dataset is dataset:
            return
        if self._dataset is not None:
            self._dataset.data_changed.disconnect(self._on_data_changed)
            self._dataset.layout_changed.disconnect(self._on_layout_changed)
            self._dataset.state_changed.disconnect(self._on_state_changed)
        self._dataset = dataset
        if dataset is not None:
            dataset.data_changed.connect(self._on_data_changed)
            dataset.layout_changed.connect(self._on_layout_changed)
            dataset.state_changed.connect(self._on_state_changed)
        self.dataset_changed.emit()
        self._on_data_changed()
        self._on_state_changed()

    @property
    def enabled(self):
        """Whether notifications reach the attached widgets."""
        return self._enabled

    @enabled.setter
    def enabled(self, value):
        value = bool(value)
        if self._enabled == value:
            return
        self._enabled = value
        if value:
            self._on_layout_changed()
            self._on_data_changed()
            self._on_state_changed()

    def _on_data_changed(self):
        if self._enabled:
            self.data_changed.emit(None)

    def _on_layout_changed(self):
        if self._enabled:
            self.dataset_changed.emit()

    def _on_state_changed(self, state=None):
        if self._enabled:
            self.state_changed.emit()
