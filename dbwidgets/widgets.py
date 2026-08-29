"""
The original dbwidgets API, kept for compatibility.

These three classes have the same constructors, signals and methods they had
before, so existing applications keep working. They are now thin shells over
:mod:`dbwidgets.dataset`, which is where the state machine, the parameter
binding and the master detail handling live.

New code should use :mod:`dbwidgets.dbcontrols` instead: it follows Delphi's
Data Controls palette and gives you editing, a navigator and a model backed
grid.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .dataset import DataSet, DataSource
from .dbcontrols import DBEdit, DBNavigator, display_value


def _check_master(db, tablename, mycolumn_name, otherwidget):
    """Validate a master detail request and return the master's column name.

    Raises
    ------
    Exception
        When there is no foreign key on ``mycolumn_name``, when it points at
        a different table than the master widget's, or when the referenced
        column is missing from the master table.

    """
    mycolumn = db.tables[tablename].columns[mycolumn_name]
    if mycolumn.foreign_key_table is None:
        raise Exception(
            f"Requested connection between {tablename} and "
            f"{otherwidget.table} cannot be made, no foreign key for "
            f"{mycolumn_name} defined.")
    if mycolumn.foreign_key_table != otherwidget.table:
        raise Exception(
            f"Requested connection between {tablename} and "
            f"{otherwidget.table} cannot be made, wrong table name")
    if mycolumn.foreign_key_column not in \
            otherwidget.db.tables[otherwidget.table].columns.keys():
        raise Exception(
            f"Foreign key column {mycolumn.foreign_key_column} not found in "
            f"{otherwidget.table}")
    return mycolumn.foreign_key_column


class DBComboBox(QComboBox):
    """
    A combo box filled from a table.

    Attributes
    ----------
    parent : QWidget
        Parent widget for the combobox

    db : DB object
        Database to connect to.

    table : str
        Name of the table

    textcolumn : str
        Name of the column to display

    idcolumn : str
        Name of the column to emit via signal as id.

    default_id : Variable, optional
        Value of idcolumn to set as selected record.

    Returns
    -------
    DBComboBox : dbwidgets.DBComboBox
        DBComboBox widget

    """

    signalMasterId = Signal(object)

    def __init__(self, parent, db, tablename, textcolumn, idcolumn,
                 default_id=None):
        super(DBComboBox, self).__init__(parent)
        self.db = db
        self.table = tablename
        self.textcolumn = textcolumn
        self.idcolumn = idcolumn
        self.mastercolumn = None
        self.dataquery = f"select {idcolumn}, {textcolumn} from {tablename}"
        self.selected_id = None

        self.dataset = DataSet(db, tablename)
        self.datasource = DataSource(self.dataset)
        self.dataset.layout_changed.connect(self.fill)
        self.dataset.open()

        self.currentIndexChanged.connect(self.idxChanged)
        if default_id is not None:
            self.setCurrentId(default_id)
        else:
            self.idxChanged()

    def setCurrentId(self, value):
        """
        Select the item whose idcolumn equals ``value``.

        Parameters
        ----------
        value : Variable
            Value of the idcolumn to look for.

        Returns
        -------
        bool
            True when a matching item was found.

        """
        for index in range(self.count()):
            if self.itemData(index) == value:
                self.setCurrentIndex(index)
                return True
        return False

    def refill(self, obj):
        """
        Reset the contents of the combobox filtering with obj, which send by another widget.

        :param obj: Emitted via another widget

        """
        if self.mastercolumn is None:
            return
        placeholder = getattr(self.db, "placeholder", "?")
        self.dataset.filter = f'"{self.mastercolumn}" = {placeholder}'
        self.dataset.filter_params = (obj,)
        self.dataset.refresh()

    def idxChanged(self):
        """
        If another item  is selected, the id of that column emitted via self.signalMasterId.

        """
        index = self.currentIndex()
        self.selected_id = self.itemData(index)
        if index >= 0:
            self.dataset.go_to_row(index)
        self.signalMasterId.emit(self.selected_id)

    def fill(self):
        """
        Fills the combobox from table rows.

        """
        blocked = self.blockSignals(True)
        try:
            self.clear()
            for row in range(self.dataset.record_count):
                self.addItem(
                    str(self.dataset.value_at(row, self.textcolumn)),
                    userData=self.dataset.value_at(row, self.idcolumn))
        finally:
            self.blockSignals(blocked)
        self.idxChanged()

    def setMaster(self, otherwidget, mycolumn_name):
        """
        Sets the master widget. The items in the combobox will be filtered with the value
        comes from the master widget.

        Raises exception if

        * There is no foreign key in the current table,
        * Foreign key table name is not the same as master table name
        * Foreign key column name is not present inside master table.

        :param otherwidget: Master widget that holds the master table.
        :param mycolumn_name: Column name in the detail table.

        """
        master_column = _check_master(self.db, self.table, mycolumn_name,
                                      otherwidget)
        self.mastercolumn = mycolumn_name
        self.dataset.set_master_source(otherwidget.datasource,
                                       [master_column], [mycolumn_name])


class DBTableWidget(QTableWidget):
    """
    DBTableWidget provides a QTableWidget with a table.

    Attributes
    ----------

    parent : QWidget
        The parent widget on user interface to put the DBTableWidget on.

    db : DB object
        Database to connect to

    table : str
        Name of the table to display on DBTableWidget

    dataquery : str
        Default SQL query to fill the DBTableWidget

    current_id : Variable
        The selected row's primary key value

    """

    signalCellChange = Signal(object)
    signalMasterId = Signal(object)
    signalRowChanged = Signal(object)

    def __init__(self, parent, db, tablename, default_id=None):
        super(DBTableWidget, self).__init__(parent)
        self.setSizePolicy(QSizePolicy(QSizePolicy.Expanding,
                                       QSizePolicy.Expanding))
        self.db = db
        self.table = tablename
        self.dataquery = f"select  * from {tablename}"
        self.mastercolumn = None
        self.current_row = None
        self.selected_id = None
        self.current_id = None

        if parent is not None and parent.layout() is None:
            layout = QVBoxLayout(parent)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self)

        self.dataset = DataSet(db, tablename)
        self.datasource = DataSource(self.dataset)
        self.dataset.layout_changed.connect(self.fill)
        self.dataset.open()

        self.cellClicked.connect(self.check_row)
        if default_id is not None:
            self.dataset.locate(self._key_column(), default_id)
            self._sync_selection()

    def _key_column(self):
        """Name of the column holding the row identifier."""
        if self.dataset.key_fields:
            return self.dataset.key_fields[0]
        return self.dataset.field_names[0]

    def fill(self):
        """
        Load the rows of the dataset into the widget.

        """
        blocked = self.blockSignals(True)
        try:
            self.clear()
            fields = self.dataset.field_names
            self.setColumnCount(len(fields))
            self.setRowCount(self.dataset.record_count)
            self.setHorizontalHeaderLabels(fields)
            for row in range(self.dataset.record_count):
                for column, name in enumerate(fields):
                    self.setItem(row, column, QTableWidgetItem(
                        display_value(self.dataset.value_at(row, name))))
        finally:
            self.blockSignals(blocked)
        self._sync_selection()

    def _sync_selection(self):
        """Point the widget and the legacy attributes at the current record."""
        if self.dataset.is_empty:
            self.current_row = None
            self.selected_id = None
            self.current_id = None
            return
        row = self.dataset.rec_no - 1
        self.selectRow(row)
        self.current_row = row
        self.selected_id = self.dataset.field_value(self._key_column())
        self.current_id = self.selected_id
        self.signalRowChanged.emit(self.selected_id)

    def check_row(self, x, y):
        """
        Check if the selected row is changed.
        Set selected_id attribute to that row's primary key value

        This method is invoked via cellClicked signal. It is not expected to call it from application.

        """
        if x == self.current_row:
            return
        self.dataset.go_to_row(x)
        self.current_row = x
        self.selected_id = self.dataset.field_value(self._key_column())
        self.current_id = self.selected_id
        self.signalRowChanged.emit(self.selected_id)
        self.signalMasterId.emit(self.selected_id)

    def refill(self, obj):
        """
        If a master widget is defined for this widget, change the contents of the DBTableWidget using
        the foreign key from master widget.

        Parameters
        ----------

        obj : Variable
            Foreign key value emitted from master widget.

        """
        if self.mastercolumn is None:
            return
        placeholder = getattr(self.db, "placeholder", "?")
        self.dataset.filter = f'"{self.mastercolumn}" = {placeholder}'
        self.dataset.filter_params = (obj,)
        self.dataset.refresh()

    def setMaster(self, otherwidget, mycolumn_name,
                  other_table_column_to_display=None):
        """
        Sets the master widget. The values in the table widget will be filtered with the value
        comes from the master widget.

        Raises exception if

        * There is no foreign key in the current table,
        * Foreign key table name is not the same as master table name
        * Foreign key column name is not present inside master table.

        Parameters
        ----------

        otherwidget: One of the DBWidgets
            Master widget that holds the master table.

        mycolumn_name:  str
            Column name in the detail table.

        """
        master_column = _check_master(self.db, self.table, mycolumn_name,
                                      otherwidget)
        self.mastercolumn = mycolumn_name
        self.dataset.set_master_source(otherwidget.datasource,
                                       [master_column], [mycolumn_name])


class DBNavigatorWidget(QWidget):
    """
    DBNavigatorWidget will provide a compound widget to display/edit/delete
    individual rows from tables.

    One editor is created for every column of the table, and the button row
    at the bottom walks and edits the records.

    Attributes
    ----------
    db : DB object
        Database to connect to.

    tablename : str
        Name of the table to walk.

    editors : dict
        The :class:`~dbwidgets.dbcontrols.DBEdit` controls, column name as key.

    """

    signalMasterId = Signal(object)
    signalRowChanged = Signal(object)

    def __init__(self, parent, db, tablename):
        super(DBNavigatorWidget, self).__init__(parent)
        self.db = db
        self.tablename = tablename
        self.table = tablename
        self.mastercolumn = None
        self.selected_id = None

        self.dataset = DataSet(db, tablename)
        self.datasource = DataSource(self.dataset)
        self.dataset.open()

        self.setupUi(self)

        if parent is not None and parent.layout() is None:
            layout = QVBoxLayout(parent)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self)

        self.dataset.after_scroll.connect(self._record_changed)
        self.dataset.layout_changed.connect(self._record_changed)
        self._record_changed()
        self.show()

    def setupUi(self, DBNavigatorWidget):
        DBNavigatorWidget.setObjectName(u"DBNavigatorWidget")
        self.verticalLayout = QVBoxLayout(DBNavigatorWidget)
        self.verticalLayout.setObjectName(u"verticalLayout")

        self.dbeditWidget = QWidget(DBNavigatorWidget)
        self.dbeditWidget.setObjectName(u"dbeditWidget")
        self.dbeditWidget.setSizePolicy(
            QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding))
        form = QFormLayout(self.dbeditWidget)
        self.editors = {}
        for name in self.dataset.field_names:
            editor = DBEdit(self.dbeditWidget, self.datasource, name)
            editor.read_only = name in self.dataset.key_fields
            form.addRow(QLabel(name, self.dbeditWidget), editor)
            self.editors[name] = editor
        self.verticalLayout.addWidget(self.dbeditWidget)

        self.navigator = DBNavigator(DBNavigatorWidget, self.datasource)
        self.verticalLayout.addWidget(self.navigator)
        self.btnDBNavFirst = self.navigator.buttons["first"]
        self.btnDBNavPrev = self.navigator.buttons["prior"]
        self.btnDBNavNext = self.navigator.buttons["next"]
        self.btnDBNavLast = self.navigator.buttons["last"]
        self.btnDBNavAdd = self.navigator.buttons["insert"]
        self.btnDBNavDelete = self.navigator.buttons["delete"]
        self.btnDBNavAccept = self.navigator.buttons["post"]
    # setupUi

    def _record_changed(self):
        key = self.dataset.current_key()
        self.selected_id = key[0] if key else None
        self.signalRowChanged.emit(self.selected_id)
        self.signalMasterId.emit(self.selected_id)

    def DBNavFirst(self):
        """Move to the first record."""
        self.dataset.first()

    def DBNavPrev(self):
        """Move to the previous record."""
        self.dataset.prior()

    def DBNavLast(self):
        """Move to the last record."""
        self.dataset.last()

    def DBNavNext(self):
        """Move to the next record."""
        self.dataset.next()

    def DBNavNew(self):
        """Start a new record."""
        self.dataset.insert()

    def DBNavDelete(self):
        """Delete the current record."""
        self.dataset.delete()

    def DBNavAccept(self):
        """Write the pending changes to the database."""
        self.dataset.post()

    def setMaster(self, otherwidget, mycolumn_name):
        """
        Sets the master widget, the records walked here are limited to the
        ones belonging to the master's current record.

        Parameters
        ----------
        otherwidget : One of the DBWidgets
            Master widget that holds the master table.

        mycolumn_name : str
            Column name in the detail table.

        """
        master_column = _check_master(self.db, self.tablename, mycolumn_name,
                                      otherwidget)
        self.mastercolumn = mycolumn_name
        self.dataset.set_master_source(otherwidget.datasource,
                                       [master_column], [mycolumn_name])
