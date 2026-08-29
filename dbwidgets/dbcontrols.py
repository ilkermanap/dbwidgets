"""
Delphi / VCL style data aware controls for PySide6.

Every control in this module is the counterpart of one component from
Delphi's *Data Controls* palette. They all follow the same contract: attach a
:class:`dbwidgets.dataset.DataSource`, name a field, and the control keeps
itself in sync with the current record of the dataset behind that source.

======================  ==========================================
Delphi                  dbwidgets
======================  ==========================================
``TDBText``             :class:`DBText`
``TDBEdit``             :class:`DBEdit`
``TDBMemo``             :class:`DBMemo`
``TDBRichEdit``         :class:`DBRichEdit`
``TDBImage``            :class:`DBImage`
``TDBCheckBox``         :class:`DBCheckBox`
``TDBRadioGroup``       :class:`DBRadioGroup`
``TDBComboBox``         :class:`DBComboBox`
``TDBListBox``          :class:`DBListBox`
``TDBLookupComboBox``   :class:`DBLookupComboBox`
``TDBLookupListBox``    :class:`DBLookupListBox`
``TDBNavigator``        :class:`DBNavigator`
``TDBGrid``             :class:`DBGrid`
======================  ==========================================
"""

from PySide6.QtCore import (
    Property,
    Qt,
    QAbstractTableModel,
    QBuffer,
    QModelIndex,
    QObject,
    Signal,
)
from PySide6.QtGui import QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollBar,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .binding import design_source
from .dataset import DataSetState


#: The controls Qt Designer offers, and that :func:`dbwidgets.binding.ui_loader`
#: registers with a ``QUiLoader``.
DESIGNER_WIDGETS = [
    "DBText", "DBEdit", "DBMemo", "DBRichEdit", "DBImage", "DBCheckBox",
    "DBRadioGroup", "DBComboBox", "DBListBox", "DBLookupComboBox",
    "DBLookupListBox", "DBNavigator", "DBGrid", "DBCtrlGrid",
]


def display_value(value):
    """Render a value for a read only cell.

    A blob is shown as its size rather than as its bytes, so that a picture
    column does not spill thousands of characters into a grid.

    """
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(value)} bytes>"
    return str(value)


def coerce(column, value):
    """Convert a string coming from a widget to the column's data type.

    Parameters
    ----------
    column : dbwidgets.Column
        Column the value belongs to.

    value : str
        Text entered by the user.

    Returns
    -------
    object
        The converted value, or None for an empty string.

    """
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    if value == "":
        return None
    datatype = (column.datatype or "").upper()
    try:
        if "INT" in datatype:
            return int(value)
        if any(token in datatype for token in
               ("REAL", "FLOA", "DOUB", "NUMERIC", "DECIMAL")):
            return float(value)
    except ValueError:
        return value
    return value


class DataLink:
    """Mixin implementing Delphi's ``TFieldDataLink``.

    This is not a widget and not a QObject. Data aware controls inherit from
    a Qt widget class *and* from this mixin, and call :meth:`_init_data_link`
    from their constructor.

    Subclasses must implement :meth:`update_from_field` and should call
    :meth:`modified` when the user changes the value.

    The source it listens to is :attr:`datasource`, the column it shows is
    :attr:`datafield`, and :attr:`read_only` stops it writing back.

    """

    def _init_data_link(self, datasource=None, datafield=None, read_only=False):
        self._datasource = None
        self._datafield = datafield
        self._datasource_name = ""
        self._read_only = read_only
        self._updating = False
        if datasource is not None:
            self.set_data_source(datasource, datafield)
        else:
            self._refresh_state()

    # -- properties ----------------------------------------------------

    @property
    def datasource(self):
        """The attached :class:`~dbwidgets.dataset.DataSource`."""
        return self._datasource

    @property
    def datafield(self):
        """Name of the displayed column."""
        return self._datafield

    @datafield.setter
    def datafield(self, name):
        self._datafield = name
        self._data_changed()
        self._refresh_state()

    # -- properties Qt Designer can edit --------------------------------

    def _get_data_source_name(self):
        return self._datasource_name

    def _set_data_source_name(self, name):
        self._datasource_name = name or ""
        self._design_rebind()

    def _get_data_field(self):
        return self._datafield or ""

    def _set_data_field(self, name):
        self._datafield = name or None
        if not self._design_rebind():
            self._data_changed()
            self._refresh_state()

    def _get_data_read_only(self):
        return self._read_only

    def _set_data_read_only(self, value):
        self._read_only = bool(value)
        self._refresh_state()

    def _design_rebind(self):
        """Bind to the design time source, if the plugin installed one."""
        source = design_source(self._datasource_name)
        if source is None:
            return False
        try:
            self.set_data_source(source, self._datafield)
        except Exception:
            # a field name being typed in Designer is briefly wrong
            return False
        return True

    dataSourceName = Property(str, _get_data_source_name,
                              _set_data_source_name)
    dataField = Property(str, _get_data_field, _set_data_field)
    dataReadOnly = Property(bool, _get_data_read_only, _set_data_read_only)

    @property
    def read_only(self):
        """Whether the control writes back to the dataset."""
        return self._read_only

    @read_only.setter
    def read_only(self, value):
        self._read_only = bool(value)
        self._refresh_state()

    @property
    def dataset(self):
        """The dataset behind the attached data source."""
        return None if self._datasource is None else self._datasource.dataset

    @property
    def field(self):
        """The :class:`~dbwidgets.dataset.Field` this control displays."""
        dataset = self.dataset
        if dataset is None or self._datafield is None:
            return None
        return dataset.fields.get(self._datafield)

    # -- wiring --------------------------------------------------------

    def set_data_source(self, datasource, datafield=None):
        """Attach ``datasource`` and start following ``datafield``.

        Parameters
        ----------
        datasource : dbwidgets.dataset.DataSource
            Source to follow.

        datafield : str, optional
            Column name, keeps the current one when omitted.

        """
        if self._datasource is not None:
            try:
                self._datasource.data_changed.disconnect(self._data_changed)
                self._datasource.state_changed.disconnect(self._refresh_state)
                self._datasource.dataset_changed.disconnect(self._data_changed)
            except (RuntimeError, TypeError):
                pass
        self._datasource = datasource
        if datafield is not None:
            self._datafield = datafield
        if datasource is not None:
            if self._datafield is not None:
                dataset = datasource.dataset
                if dataset is not None and self._datafield not in dataset.fields:
                    raise Exception(
                        f"Column {self._datafield} not found in "
                        f"{dataset.tablename}")
            datasource.data_changed.connect(self._data_changed)
            datasource.state_changed.connect(self._refresh_state)
            datasource.dataset_changed.connect(self._data_changed)
        self._data_changed()
        self._refresh_state()
        return self

    def field_value(self):
        """Current value of the linked field.

        Read straight from the dataset rather than through the
        :class:`~dbwidgets.dataset.Field` object, because a
        :class:`RecordProxy` has to be able to redirect it to its own row.

        """
        dataset = self.dataset
        if dataset is None or self._datafield is None:
            return None
        if self._datafield not in dataset.fields:
            # half typed in Designer, or a field that has gone away
            return None
        return dataset.field_value(self._datafield)

    def can_modify(self):
        """True when the user is allowed to change the value."""
        dataset = self.dataset
        if dataset is None or not dataset.active:
            return False
        if self._read_only or self._datafield is None:
            return False
        if not dataset.is_data_field(self._datafield):
            return False
        if dataset.state is DataSetState.INSERT:
            return True
        return not dataset.is_empty and dataset.can_update

    def modified(self, value):
        """Write ``value`` back to the dataset, entering edit mode if needed.

        Controls call this from their user-input signal handlers.

        """
        if self._updating or not self.can_modify():
            return
        self._updating = True
        try:
            self.dataset.set_field_value(self._datafield, value)
        finally:
            self._updating = False

    def _data_changed(self, sender=None):
        if self._updating:
            return
        self._updating = True
        try:
            self.update_from_field()
        finally:
            self._updating = False

    def _refresh_state(self):
        dataset = self.dataset
        active = dataset is not None and dataset.active
        self.setEnabled(active)
        self.apply_read_only(not self.can_modify())

    # -- to be provided by the control ---------------------------------

    def update_from_field(self):
        """Redraw the control from the current field value."""
        raise NotImplementedError

    def apply_read_only(self, flag):
        """Make the control read only or writable. Optional override."""


class DBText(QLabel, DataLink):
    """Read only label bound to a field. Delphi's ``TDBText``."""

    def __init__(self, parent=None, datasource=None, datafield=None):
        QLabel.__init__(self, parent)
        self._init_data_link(datasource, datafield, read_only=True)

    def update_from_field(self):
        value = self.field_value()
        self.setText("" if value is None else str(value))


class DBEdit(QLineEdit, DataLink):
    """Single line editor bound to a field. Delphi's ``TDBEdit``."""

    def __init__(self, parent=None, datasource=None, datafield=None,
                 read_only=False):
        QLineEdit.__init__(self, parent)
        self._init_data_link(datasource, datafield, read_only)
        self.textEdited.connect(self._text_edited)

    def _text_edited(self, text):
        field = self.field
        if field is None:
            return
        self.modified(coerce(field.column, text))

    def update_from_field(self):
        value = self.field_value()
        text = "" if value is None else str(value)
        if self.text() != text:
            self.setText(text)

    def apply_read_only(self, flag):
        self.setReadOnly(flag)


class DBMemo(QPlainTextEdit, DataLink):
    """Multi line editor bound to a field. Delphi's ``TDBMemo``."""

    def __init__(self, parent=None, datasource=None, datafield=None,
                 read_only=False):
        QPlainTextEdit.__init__(self, parent)
        self._init_data_link(datasource, datafield, read_only)
        self.textChanged.connect(self._text_changed)

    def _text_changed(self):
        self.modified(self.toPlainText())

    def update_from_field(self):
        value = self.field_value()
        text = "" if value is None else str(value)
        if self.toPlainText() != text:
            self.setPlainText(text)

    def apply_read_only(self, flag):
        self.setReadOnly(flag)


class DBRichEdit(QTextEdit, DataLink):
    """Formatted text editor bound to a field. Delphi's ``TDBRichEdit``.

    The field is stored as HTML rather than RTF.
    """

    def __init__(self, parent=None, datasource=None, datafield=None,
                 read_only=False):
        QTextEdit.__init__(self, parent)
        self._init_data_link(datasource, datafield, read_only)
        self.textChanged.connect(self._text_changed)

    def _text_changed(self):
        self.modified(self.toHtml())

    def update_from_field(self):
        value = self.field_value()
        text = "" if value is None else str(value)
        if self.toHtml() != text:
            self.setHtml(text)

    def apply_read_only(self, flag):
        self.setReadOnly(flag)


class DBImage(QLabel, DataLink):
    """Picture bound to a blob field. Delphi's ``TDBImage``.

    Reads a blob and draws it, and unless the control is read only it writes
    one back. The clipboard shortcuts of the VCL control work here too:
    Ctrl+C, Ctrl+V, Ctrl+X and Delete. So does dropping an image file on it,
    and the context menu carries the same commands plus load and save.

    Attributes
    ----------
    stretch : bool
        Scale the picture to the size of the control. False, which is the
        Delphi default, draws it at its natural size.

    center : bool
        Centre the picture when it is not stretched.

    auto_display : bool
        Decode the blob as soon as the record changes. Turn it off for a
        table of large pictures: the control then shows how big the blob is
        and waits for :meth:`load_picture`, or for a double click.

    image_format : str
        Format the picture is encoded in when it is written back.

    """

    #: Filter for the load and save dialogs.
    FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp)"

    def __init__(self, parent=None, datasource=None, datafield=None,
                 stretch=False, center=True, auto_display=True,
                 image_format="PNG", read_only=False):
        QLabel.__init__(self, parent)
        self.stretch = stretch
        self.center = center
        self.auto_display = auto_display
        self.image_format = image_format
        self._pixmap = None
        self._data = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(True)
        self._apply_alignment()
        self._init_data_link(datasource, datafield, read_only)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)

    # -- what the field holds -------------------------------------------

    @property
    def pixmap_value(self):
        """The decoded picture, or None when there is none to show."""
        return self._pixmap

    @property
    def data(self):
        """The raw bytes in the field, or None."""
        return self._data

    @property
    def is_empty(self):
        """True when the field holds no picture."""
        return self._data is None

    def update_from_field(self):
        value = self.field_value()
        self._data = (bytes(value)
                      if isinstance(value, (bytes, bytearray, memoryview))
                      else None)
        self._pixmap = None
        if self._data is not None and self.auto_display:
            self._decode()
        self._render()

    def _decode(self):
        pixmap = QPixmap()
        if self._data and pixmap.loadFromData(self._data):
            self._pixmap = pixmap
            return True
        return False

    def load_picture(self):
        """Decode the blob now, for a control with ``auto_display`` off."""
        if self._pixmap is not None:
            return True
        if self._decode():
            self._render()
            return True
        return False

    # -- drawing ---------------------------------------------------------

    def _apply_alignment(self):
        self.setAlignment(Qt.AlignCenter if self.center
                          else Qt.AlignLeft | Qt.AlignTop)

    def placeholder(self):
        """The text shown when there is no picture to draw."""
        if self._data is None:
            return "(no picture)"
        return f"({len(self._data)} bytes, double click to show)"

    def _render(self):
        if self._pixmap is None:
            self.setPixmap(QPixmap())
            self.setText(self.placeholder())
            return
        self.setText("")
        if self.stretch:
            self.setPixmap(self._pixmap.scaled(
                self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.setPixmap(self._pixmap)

    def resizeEvent(self, event):
        QLabel.resizeEvent(self, event)
        self._render()

    def mouseDoubleClickEvent(self, event):
        self.load_picture()
        QLabel.mouseDoubleClickEvent(self, event)

    # -- writing back -----------------------------------------------------

    def set_pixmap(self, pixmap):
        """Write ``pixmap`` into the field, encoded as :attr:`image_format`.

        Returns
        -------
        bool
            True when the field was written to.

        """
        if pixmap is None or pixmap.isNull() or not self.can_modify():
            return False
        buffer = QBuffer()
        buffer.open(QBuffer.WriteOnly)
        pixmap.save(buffer, self.image_format)
        self._data = bytes(buffer.data())
        self.modified(self._data)
        self._pixmap = pixmap
        self._render()
        return True

    def load_from_file(self, filename):
        """Read a picture from ``filename`` and write it into the field."""
        return self.set_pixmap(QPixmap(filename))

    def save_to_file(self, filename):
        """Write the picture in the field out to ``filename``."""
        if self._data is None:
            return False
        with open(filename, "wb") as handle:
            handle.write(self._data)
        return True

    def paste(self):
        """Write the picture on the clipboard into the field."""
        return self.set_pixmap(QApplication.clipboard().pixmap())

    def copy(self):
        """Put the current picture on the clipboard."""
        if self.load_picture() is False or self._pixmap is None:
            return False
        QApplication.clipboard().setPixmap(self._pixmap)
        return True

    def cut(self):
        """Copy the picture to the clipboard and clear the field."""
        if not self.can_modify() or not self.copy():
            return False
        return self.clear_image()

    def clear_image(self):
        """Set the field to NULL."""
        if not self.can_modify():
            return False
        self.modified(None)
        self._data = None
        self._pixmap = None
        self._render()
        return True

    # -- keyboard, mouse and the menu -------------------------------------

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            self.copy()
        elif event.matches(QKeySequence.Paste):
            self.paste()
        elif event.matches(QKeySequence.Cut):
            self.cut()
        elif event.matches(QKeySequence.Delete):
            self.clear_image()
        else:
            QLabel.keyPressEvent(self, event)
            return
        event.accept()

    def _dropped_file(self, event):
        """The path of a single local file being dragged, or None."""
        data = event.mimeData()
        if not data.hasUrls() or len(data.urls()) != 1:
            return None
        url = data.urls()[0]
        if not url.isLocalFile():
            return None
        return url.toLocalFile()

    def dragEnterEvent(self, event):
        if self.can_modify() and self._dropped_file(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        filename = self._dropped_file(event)
        if filename and self.load_from_file(filename):
            event.acceptProposedAction()

    def _show_menu(self, position):
        menu = QMenu(self)
        show = menu.addAction("Show picture")
        show.setEnabled(self._pixmap is None and self._data is not None)
        menu.addSeparator()
        cut = menu.addAction("Cut")
        copy = menu.addAction("Copy")
        paste = menu.addAction("Paste")
        menu.addSeparator()
        load = menu.addAction("Load from file...")
        save = menu.addAction("Save to file...")
        clear = menu.addAction("Clear")

        has_picture = self._data is not None
        copy.setEnabled(has_picture)
        save.setEnabled(has_picture)
        cut.setEnabled(has_picture and self.can_modify())
        clear.setEnabled(has_picture and self.can_modify())
        for action in (paste, load):
            action.setEnabled(self.can_modify())

        chosen = menu.exec(self.mapToGlobal(position))
        if chosen is show:
            self.load_picture()
        elif chosen is cut:
            self.cut()
        elif chosen is copy:
            self.copy()
        elif chosen is paste:
            self.paste()
        elif chosen is clear:
            self.clear_image()
        elif chosen is load:
            filename, _ = QFileDialog.getOpenFileName(
                self, "Load picture", "", self.FILTER)
            if filename:
                self.load_from_file(filename)
        elif chosen is save:
            filename, _ = QFileDialog.getSaveFileName(
                self, "Save picture", "", self.FILTER)
            if filename:
                self.save_to_file(filename)

    # -- properties Qt Designer can edit -----------------------------------

    def _get_stretch(self):
        return self.stretch

    def _set_stretch(self, value):
        self.stretch = bool(value)
        self._render()

    def _get_center(self):
        return self.center

    def _set_center(self, value):
        self.center = bool(value)
        self._apply_alignment()
        self._render()

    def _get_auto_display(self):
        return self.auto_display

    def _set_auto_display(self, value):
        self.auto_display = bool(value)
        self._data_changed()

    stretchPicture = Property(bool, _get_stretch, _set_stretch)
    centerPicture = Property(bool, _get_center, _set_center)
    autoDisplay = Property(bool, _get_auto_display, _set_auto_display)


class DBCheckBox(QCheckBox, DataLink):
    """Check box bound to a field. Delphi's ``TDBCheckBox``.

    Attributes
    ----------
    value_checked : object
        Value written to the field when the box is checked.

    value_unchecked : object
        Value written to the field when the box is cleared.

    """

    def __init__(self, parent=None, datasource=None, datafield=None,
                 text="", value_checked=1, value_unchecked=0, read_only=False):
        QCheckBox.__init__(self, text, parent)
        self.value_checked = value_checked
        self.value_unchecked = value_unchecked
        self._init_data_link(datasource, datafield, read_only)
        self.clicked.connect(self._clicked)

    def _clicked(self, checked):
        self.modified(self.value_checked if checked else self.value_unchecked)

    def update_from_field(self):
        value = self.field_value()
        self.setChecked(self._matches(value, self.value_checked))

    @staticmethod
    def _matches(value, target):
        """Compare loosely, so a "1" typed in Designer matches an integer 1."""
        if value == target:
            return True
        return value is not None and str(value) == str(target)

    def _get_value_checked(self):
        return "" if self.value_checked is None else str(self.value_checked)

    def _set_value_checked(self, value):
        self.value_checked = value
        self._data_changed()

    def _get_value_unchecked(self):
        return "" if self.value_unchecked is None else str(self.value_unchecked)

    def _set_value_unchecked(self, value):
        self.value_unchecked = value

    valueChecked = Property(str, _get_value_checked, _set_value_checked)
    valueUnchecked = Property(str, _get_value_unchecked, _set_value_unchecked)

    def apply_read_only(self, flag):
        self.setEnabled(not flag)


class DBRadioGroup(QGroupBox, DataLink):
    """Radio group bound to a field. Delphi's ``TDBRadioGroup``.

    Attributes
    ----------
    items : list
        Captions shown next to the buttons.

    values : list
        Values written to the field, one per caption. Defaults to ``items``.

    columns : int
        How many columns the buttons are laid out in, like Delphi's
        ``Columns``. The buttons fill each column top to bottom.

    """

    def __init__(self, parent=None, datasource=None, datafield=None,
                 title="", items=None, values=None, columns=1,
                 read_only=False):
        QGroupBox.__init__(self, title, parent)
        self.items = list(items or [])
        self.values = list(values) if values else list(self.items)
        self.columns = max(1, columns)
        self._buttons = []
        self._layout = QGridLayout(self)
        self._rebuild_buttons()
        self._init_data_link(datasource, datafield, read_only)

    def _rebuild_buttons(self):
        for button in self._buttons:
            self._layout.removeWidget(button)
            button.deleteLater()
        self._buttons = []
        rows = -(-len(self.items) // self.columns) if self.items else 0
        for index, caption in enumerate(self.items):
            button = QRadioButton(str(caption), self)
            button.clicked.connect(self._clicked)
            self._layout.addWidget(button, index % rows, index // rows)
            self._buttons.append(button)

    def _get_item_list(self):
        return ";".join(str(item) for item in self.items)

    def _set_item_list(self, value):
        self.items = [part for part in (value or "").split(";") if part]
        if len(self.values) != len(self.items):
            self.values = list(self.items)
        self._rebuild_buttons()
        self._data_changed()

    def _get_value_list(self):
        return ";".join(str(value) for value in self.values)

    def _set_value_list(self, value):
        self.values = [part for part in (value or "").split(";") if part]
        self._data_changed()

    def _get_column_count(self):
        return self.columns

    def _set_column_count(self, value):
        self.columns = max(1, int(value))
        self._rebuild_buttons()
        self._data_changed()

    itemList = Property(str, _get_item_list, _set_item_list)
    valueList = Property(str, _get_value_list, _set_value_list)
    columnCount = Property(int, _get_column_count, _set_column_count)

    def _clicked(self):
        for button, value in zip(self._buttons, self.values):
            if button.isChecked():
                self.modified(value)
                return

    def update_from_field(self):
        value = self.field_value()
        for button, item in zip(self._buttons, self.values):
            button.setChecked(item == value)

    def apply_read_only(self, flag):
        for button in self._buttons:
            button.setEnabled(not flag)


class DBComboBox(QComboBox, DataLink):
    """Combo box over a fixed list of values. Delphi's ``TDBComboBox``.

    The values come from :attr:`items`, not from another table. Use
    :class:`DBLookupComboBox` when the list has to be read from a table.
    """

    def __init__(self, parent=None, datasource=None, datafield=None,
                 items=None, values=None, editable=False, read_only=False):
        QComboBox.__init__(self, parent)
        self.items = list(items or [])
        self.values = list(values) if values else list(self.items)
        self.setEditable(editable)
        self.addItems([str(item) for item in self.items])
        self._init_data_link(datasource, datafield, read_only)
        self.activated.connect(self._activated)

    def _rebuild_items(self):
        blocked = self.blockSignals(True)
        try:
            self.clear()
            self.addItems([str(item) for item in self.items])
        finally:
            self.blockSignals(blocked)
        self._data_changed()

    def _get_item_list(self):
        return ";".join(str(item) for item in self.items)

    def _set_item_list(self, value):
        self.items = [part for part in (value or "").split(";") if part]
        if len(self.values) != len(self.items):
            self.values = list(self.items)
        self._rebuild_items()

    def _get_value_list(self):
        return ";".join(str(value) for value in self.values)

    def _set_value_list(self, value):
        self.values = [part for part in (value or "").split(";") if part]
        self._data_changed()

    itemList = Property(str, _get_item_list, _set_item_list)
    valueList = Property(str, _get_value_list, _set_value_list)

    def _activated(self, index):
        if 0 <= index < len(self.values):
            self.modified(self.values[index])

    def update_from_field(self):
        value = self.field_value()
        index = self.values.index(value) if value in self.values else -1
        if self.currentIndex() != index:
            self.setCurrentIndex(index)

    def apply_read_only(self, flag):
        self.setEnabled(not flag)


class DBListBox(QListWidget, DataLink):
    """List box over a fixed list of values. Delphi's ``TDBListBox``."""

    def __init__(self, parent=None, datasource=None, datafield=None,
                 items=None, values=None, read_only=False):
        QListWidget.__init__(self, parent)
        self.items = list(items or [])
        self.values = list(values) if values else list(self.items)
        self.addItems([str(item) for item in self.items])
        self._init_data_link(datasource, datafield, read_only)
        self.itemClicked.connect(self._item_clicked)

    def _rebuild_items(self):
        blocked = self.blockSignals(True)
        try:
            self.clear()
            self.addItems([str(item) for item in self.items])
        finally:
            self.blockSignals(blocked)
        self._data_changed()

    def _get_item_list(self):
        return ";".join(str(item) for item in self.items)

    def _set_item_list(self, value):
        self.items = [part for part in (value or "").split(";") if part]
        if len(self.values) != len(self.items):
            self.values = list(self.items)
        self._rebuild_items()

    def _get_value_list(self):
        return ";".join(str(value) for value in self.values)

    def _set_value_list(self, value):
        self.values = [part for part in (value or "").split(";") if part]
        self._data_changed()

    itemList = Property(str, _get_item_list, _set_item_list)
    valueList = Property(str, _get_value_list, _set_value_list)

    def _item_clicked(self, item):
        index = self.row(item)
        if 0 <= index < len(self.values):
            self.modified(self.values[index])

    def update_from_field(self):
        value = self.field_value()
        index = self.values.index(value) if value in self.values else -1
        if self.currentRow() != index:
            self.setCurrentRow(index)

    def apply_read_only(self, flag):
        self.setEnabled(not flag)


class LookupControl(DataLink):
    """Shared behaviour of the lookup controls. Delphi's ``TDBLookupControl``.

    A lookup control shows the rows of one dataset (the *list source*) and
    stores the key of the selected row into a field of another dataset (the
    *data source*).

    The source the list comes from is :attr:`list_source`.

    Attributes
    ----------
    key_field : str
        Column of the list dataset whose value is stored.

    list_field : str or list
        Column, or columns, of the list dataset that are displayed. Several
        columns can be given as a list or separated by a semicolon, the way
        Delphi's ``ListField`` accepts them.

    list_fields : list
        The displayed columns, after ``list_field`` has been split.

    separator : str
        Placed between the values when several columns are displayed.

    navigates : bool
        When True, picking an entry also moves the cursor of the list
        dataset. That turns the control into a master selector, so detail
        datasets linked to the list source follow the selection.

    """

    def _init_lookup(self, list_source, key_field, list_field,
                     datasource=None, datafield=None, navigates=None,
                     read_only=False, separator=" "):
        self._list_source = None
        self.key_field = key_field
        self.list_field = list_field
        self.separator = separator
        if list_field is None:
            self.list_fields = []
        elif isinstance(list_field, str):
            self.list_fields = [name.strip()
                                for name in list_field.split(";")
                                if name.strip()]
        else:
            self.list_fields = list(list_field)
        self.keys = []
        self.navigates = navigates if navigates is not None else datafield is None
        self._list_source_name = ""
        self._init_data_link(datasource, datafield, read_only)
        self.set_list_source(list_source)

    def _get_list_source_name(self):
        return self._list_source_name

    def _set_list_source_name(self, name):
        self._list_source_name = name or ""
        source = design_source(self._list_source_name)
        if source is not None:
            try:
                self.set_list_source(source)
            except Exception:
                pass

    def _get_key_field(self):
        return self.key_field or ""

    def _set_key_field(self, name):
        self.key_field = name or None
        self.fill()

    def _get_list_field(self):
        return self.list_field or ""

    def _set_list_field(self, value):
        self.list_field = value
        self.list_fields = [name.strip() for name in (value or "").split(";")
                            if name.strip()]
        self.fill()

    def _get_separator(self):
        return self.separator

    def _set_separator(self, value):
        self.separator = value
        self.fill()

    listSourceName = Property(str, _get_list_source_name,
                              _set_list_source_name)
    keyField = Property(str, _get_key_field, _set_key_field)
    listField = Property(str, _get_list_field, _set_list_field)
    separatorText = Property(str, _get_separator, _set_separator)

    @property
    def list_source(self):
        """The source the list is filled from."""
        return self._list_source

    @property
    def list_dataset(self):
        """The dataset the list is filled from."""
        return None if self._list_source is None else self._list_source.dataset

    def set_list_source(self, list_source):
        """Attach the dataset the entries are read from."""
        if self._list_source is not None:
            try:
                self._list_source.dataset_changed.disconnect(self.fill)
                self._list_source.data_changed.disconnect(self._list_scrolled)
            except (RuntimeError, TypeError):
                pass
        self._list_source = list_source
        if list_source is not None:
            dataset = list_source.dataset
            if dataset is not None:
                for name in [self.key_field] + self.list_fields:
                    if name not in dataset.fields:
                        raise Exception(
                            f"Column {name} not found in {dataset.tablename}")
            list_source.dataset_changed.connect(self.fill)
            list_source.data_changed.connect(self._list_scrolled)
        self.fill()
        return self

    def fill(self):
        """Reload the entries from the list dataset."""
        dataset = self.list_dataset
        self.keys = []
        captions = []
        if dataset is not None and dataset.active:
            for row in range(dataset.record_count):
                self.keys.append(dataset.value_at(row, self.key_field))
                parts = [dataset.value_at(row, name)
                         for name in self.list_fields]
                captions.append(self.separator.join(
                    "" if part is None else str(part) for part in parts))
        self._updating = True
        try:
            self.set_entries(captions)
        finally:
            self._updating = False
        self._data_changed()
        self._refresh_state()

    def _list_scrolled(self, sender=None):
        if self.navigates and self._datafield is None:
            self._data_changed()

    @property
    def selected_key(self):
        """Key of the entry currently shown."""
        index = self.selected_index()
        return self.keys[index] if 0 <= index < len(self.keys) else None

    def picked(self, index):
        """Handle the user picking entry ``index``."""
        if self._updating or not 0 <= index < len(self.keys):
            return
        key = self.keys[index]
        if self._datafield is not None:
            self.modified(key)
        if self.navigates:
            dataset = self.list_dataset
            if dataset is not None:
                dataset.go_to_row(index)
        self.key_changed.emit(key)

    def update_from_field(self):
        if self._datafield is not None:
            value = self.field_value()
        else:
            dataset = self.list_dataset
            if dataset is None or dataset.is_empty:
                self.select_index(-1)
                return
            value = dataset.value_at(dataset.rec_no - 1, self.key_field)
        index = self.keys.index(value) if value in self.keys else -1
        self.select_index(index)

    def can_modify(self):
        if self._datafield is None:
            dataset = self.list_dataset
            return (dataset is not None and dataset.active
                    and not self._read_only)
        return DataLink.can_modify(self)

    def _refresh_state(self):
        if self._datafield is None:
            dataset = self.list_dataset
            self.setEnabled(dataset is not None and dataset.active)
            self.apply_read_only(self._read_only)
            return
        DataLink._refresh_state(self)

    # -- to be provided by the control ---------------------------------

    def set_entries(self, captions):
        """Replace the visible entries with ``captions``."""
        raise NotImplementedError

    def selected_index(self):
        """Index of the entry currently shown, -1 when none."""
        raise NotImplementedError

    def select_index(self, index):
        """Show entry ``index``, -1 clears the selection."""
        raise NotImplementedError


class DBLookupComboBox(QComboBox, LookupControl):
    """Combo box filled from another table. Delphi's ``TDBLookupComboBox``.

    Two ways to use it:

    * with ``datasource`` and ``datafield`` it edits a foreign key column of
      the record shown by that source,
    * without them it acts as a selector over ``list_source``, moving that
      dataset's cursor, so every detail dataset linked to the list source
      follows along.

    """

    key_changed = Signal(object)

    def __init__(self, parent=None, list_source=None, key_field=None,
                 list_field=None, datasource=None, datafield=None,
                 navigates=None, read_only=False, separator=" ",
                 drop_down_rows=None):
        QComboBox.__init__(self, parent)
        self._init_lookup(list_source, key_field, list_field,
                          datasource, datafield, navigates, read_only,
                          separator)
        if drop_down_rows:
            self.setMaxVisibleItems(drop_down_rows)
        self.activated.connect(self.picked)

    def set_entries(self, captions):
        self.clear()
        self.addItems(captions)

    def selected_index(self):
        return self.currentIndex()

    def select_index(self, index):
        if self.currentIndex() != index:
            self.setCurrentIndex(index)

    def apply_read_only(self, flag):
        self.setEnabled(not flag)


class DBLookupListBox(QListWidget, LookupControl):
    """List box filled from another table. Delphi's ``TDBLookupListBox``."""

    key_changed = Signal(object)

    def __init__(self, parent=None, list_source=None, key_field=None,
                 list_field=None, datasource=None, datafield=None,
                 navigates=None, read_only=False, separator=" "):
        QListWidget.__init__(self, parent)
        self._init_lookup(list_source, key_field, list_field,
                          datasource, datafield, navigates, read_only,
                          separator)
        self.currentRowChanged.connect(self.picked)

    def set_entries(self, captions):
        self.clear()
        self.addItems(captions)

    def selected_index(self):
        return self.currentRow()

    def select_index(self, index):
        if self.currentRow() != index:
            self.setCurrentRow(index)

    def apply_read_only(self, flag):
        self.setEnabled(not flag)


class RecordProxy:
    """Makes one row of a dataset look like the current record.

    Data aware controls always read the current record of their dataset. A
    proxy pins them to a fixed row instead, which is what lets
    :class:`DBCtrlGrid` put a live set of controls on every panel. Anything
    not listed here is delegated to the real dataset.

    """

    def __init__(self, dataset, row):
        self._dataset = dataset
        self._row = row

    def __getattr__(self, name):
        return getattr(self._dataset, name)

    @property
    def row(self):
        """Row this proxy is pinned to."""
        return self._row

    def set_row(self, row):
        """Pin the proxy to ``row``."""
        self._row = row

    @property
    def is_empty(self):
        return not 0 <= self._row < self._dataset.record_count

    @property
    def rec_no(self):
        return self._row + 1

    @property
    def state(self):
        if self._is_current():
            return self._dataset.state
        if not self._dataset.active:
            return DataSetState.INACTIVE
        return DataSetState.BROWSE

    @property
    def editing(self):
        return self._is_current() and self._dataset.editing

    def _is_current(self):
        return self._dataset.rec_no - 1 == self._row

    def field_value(self, name):
        if self._is_current() and self._dataset.editing:
            return self._dataset.field_value(name)
        return self._dataset.value_at(self._row, name)

    def set_field_value(self, name, value):
        self._dataset.go_to_row(self._row)
        self._dataset.set_field_value(name, value)

    def __getitem__(self, name):
        return self.field_value(name)

    def __setitem__(self, name, value):
        self.set_field_value(name, value)


class RecordSource(QObject):
    """A data source pinned to one row, for one panel of a control grid.

    It carries the same signals as
    :class:`~dbwidgets.dataset.DataSource`, so every data aware control
    works against it unchanged.

    """

    data_changed = Signal(object)
    state_changed = Signal()
    dataset_changed = Signal()
    update_data = Signal()

    def __init__(self, dataset, row=0, parent=None):
        super().__init__(parent)
        self._proxy = RecordProxy(dataset, row)

    @property
    def dataset(self):
        """The :class:`RecordProxy` standing in for the dataset."""
        return self._proxy

    @property
    def row(self):
        """Row the panel shows."""
        return self._proxy.row

    def set_row(self, row):
        """Show ``row`` and tell the controls to redraw."""
        self._proxy.set_row(row)
        self.dataset_changed.emit()
        self.notify()

    def notify(self):
        """Tell the controls that the record may have changed."""
        self.data_changed.emit(None)
        self.state_changed.emit()


class _CtrlGridPanel(QFrame):
    """One panel of a :class:`DBCtrlGrid`."""

    clicked = Signal(int)

    def __init__(self, parent, index):
        QFrame.__init__(self, parent)
        self.index = index
        self.setFrameShape(QFrame.StyledPanel)
        self.setAutoFillBackground(True)

    def mousePressEvent(self, event):
        self.clicked.emit(self.index)
        QFrame.mousePressEvent(self, event)


def default_panel_builder(panel, source):
    """Lay a read only label out for every field of the record.

    Used by :class:`DBCtrlGrid` when no builder was given, so that a grid
    promoted in Qt Designer still shows something.

    """
    layout = QHBoxLayout(panel)
    layout.setContentsMargins(8, 4, 8, 4)
    dataset = source.dataset
    for name in (dataset.field_names if dataset is not None else []):
        layout.addWidget(QLabel(f"{name}:", panel))
        layout.addWidget(DBText(panel, source, name))
    layout.addStretch(1)


class DBCtrlGrid(QWidget):
    """Repeating panel, one per record. Delphi's ``TDBCtrlGrid``.

    Delphi repeats the panel by painting it once per record, so only the
    panel of the current record is live. Here every panel carries its own
    :class:`RecordSource`, so the controls on all of them are real and
    interactive. Clicking a panel makes its record current.

    Attributes
    ----------
    panels : list
        The panel widgets, in display order.

    panel_sources : list
        The :class:`RecordSource` behind each panel.

    """

    def __init__(self, parent=None, datasource=None, builder=None,
                 rows=3, panel_height=90):
        """
        Parameters
        ----------
        datasource : dbwidgets.dataset.DataSource
            Source holding the dataset to walk.

        builder : callable, optional
            Called once per panel as ``builder(panel, panel_source)``. Put
            the controls for one record on ``panel``, binding them to
            ``panel_source`` the way you would to any data source. When it
            is left out, :func:`default_panel_builder` shows every field.

        rows : int, optional
            How many panels are shown at a time.

        panel_height : int, optional
            Height of one panel in pixels.

        """
        QWidget.__init__(self, parent)
        # a widget promoted in Qt Designer is built with a parent and
        # nothing else, so a builder cannot be required here
        self.builder = builder or default_panel_builder
        self._datasource_name = ""
        self.rows = rows
        self.panel_height = panel_height
        self._datasource = None
        self._top_row = 0
        self._syncing = False
        self.panels = []
        self.panel_sources = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._column = QVBoxLayout()
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(2)
        layout.addLayout(self._column, 1)

        self.scrollbar = QScrollBar(Qt.Vertical, self)
        self.scrollbar.valueChanged.connect(self._scrolled)
        layout.addWidget(self.scrollbar)

        if datasource is not None:
            self.set_data_source(datasource)

    @property
    def datasource(self):
        """The attached data source."""
        return self._datasource

    @property
    def dataset(self):
        """The dataset the panels walk."""
        return None if self._datasource is None else self._datasource.dataset

    @property
    def top_row(self):
        """Index of the record shown by the first panel."""
        return self._top_row

    def set_builder(self, builder):
        """Replace the panel builder and rebuild the panels."""
        self.builder = builder or default_panel_builder
        self._build_panels()
        self._refresh()
        return self

    def _get_data_source_name(self):
        return self._datasource_name

    def _set_data_source_name(self, name):
        self._datasource_name = name or ""
        source = design_source(self._datasource_name)
        if source is not None:
            self.set_data_source(source)

    def _get_panel_rows(self):
        return self.rows

    def _set_panel_rows(self, value):
        self.rows = max(1, int(value))
        self._build_panels()
        self._refresh()

    def _get_panel_height(self):
        return self.panel_height

    def _set_panel_height(self, value):
        self.panel_height = max(20, int(value))
        for panel in self.panels:
            panel.setFixedHeight(self.panel_height)

    dataSourceName = Property(str, _get_data_source_name,
                              _set_data_source_name)
    panelRows = Property(int, _get_panel_rows, _set_panel_rows)
    panelHeight = Property(int, _get_panel_height, _set_panel_height)

    def set_data_source(self, datasource):
        """Attach ``datasource``, build the panels and fill them."""
        if self._datasource is not None:
            try:
                self._datasource.data_changed.disconnect(self._data_changed)
                self._datasource.dataset_changed.disconnect(self._data_changed)
            except (RuntimeError, TypeError):
                pass
        self._datasource = datasource
        self._build_panels()
        if datasource is not None:
            datasource.data_changed.connect(self._data_changed)
            datasource.dataset_changed.connect(self._data_changed)
        self._refresh()
        return self

    def _build_panels(self):
        for panel in self.panels:
            self._column.removeWidget(panel)
            panel.deleteLater()
        self.panels = []
        self.panel_sources = []
        dataset = self.dataset
        if dataset is None:
            return
        for index in range(self.rows):
            panel = _CtrlGridPanel(self, index)
            panel.setFixedHeight(self.panel_height)
            panel.clicked.connect(self._panel_clicked)
            source = RecordSource(dataset, index, self)
            self.builder(panel, source)
            self._column.addWidget(panel)
            self.panels.append(panel)
            self.panel_sources.append(source)
        self._column.addStretch(1)

    def _panel_clicked(self, index):
        dataset = self.dataset
        if dataset is None:
            return
        row = self._top_row + index
        if 0 <= row < dataset.record_count:
            dataset.go_to_row(row)

    def _scrolled(self, value):
        if self._syncing:
            return
        self._top_row = value
        self._refresh(follow_cursor=False)

    def _data_changed(self, sender=None):
        self._refresh()

    def _refresh(self, follow_cursor=True):
        dataset = self.dataset
        if dataset is None:
            return
        count = dataset.record_count
        maximum = max(0, count - self.rows)

        if follow_cursor and not dataset.is_empty:
            current = dataset.rec_no - 1
            if current < self._top_row:
                self._top_row = current
            elif current >= self._top_row + self.rows:
                self._top_row = current - self.rows + 1
        self._top_row = max(0, min(self._top_row, maximum))

        self._syncing = True
        try:
            self.scrollbar.setRange(0, maximum)
            self.scrollbar.setPageStep(self.rows)
            self.scrollbar.setValue(self._top_row)
        finally:
            self._syncing = False

        current = dataset.rec_no - 1 if not dataset.is_empty else -1
        for index, (panel, source) in enumerate(
                zip(self.panels, self.panel_sources)):
            row = self._top_row + index
            panel.setVisible(row < count)
            if row < count:
                source.set_row(row)
                panel.setFrameShadow(QFrame.Raised if row == current
                                     else QFrame.Plain)


class DBNavigator(QWidget):
    """Row of buttons driving a dataset. Delphi's ``TDBNavigator``.

    The buttons enable and disable themselves from the dataset state, the
    same way the VCL navigator does.

    Attributes
    ----------
    buttons : dict
        The ``QPushButton`` objects, keyed by the names in
        :attr:`BUTTON_ORDER`.

    confirm_delete : bool
        Ask before deleting a record.

    """

    BUTTON_ORDER = ["first", "prior", "next", "last", "insert", "delete",
                    "edit", "post", "cancel", "refresh"]

    CAPTIONS = {
        "first": "|<", "prior": "<", "next": ">", "last": ">|",
        "insert": "+", "delete": "-", "edit": "✐", "post": "✓",
        "cancel": "✗", "refresh": "↻",
    }

    TOOLTIPS = {
        "first": "First", "prior": "Prior", "next": "Next", "last": "Last",
        "insert": "Insert", "delete": "Delete", "edit": "Edit",
        "post": "Post", "cancel": "Cancel", "refresh": "Refresh",
    }

    def __init__(self, parent=None, datasource=None, visible_buttons=None,
                 confirm_delete=True):
        """
        Parameters
        ----------
        datasource : dbwidgets.dataset.DataSource
            Source holding the dataset to drive.

        visible_buttons : list, optional
            Names of the buttons to show, defaults to all of them.

        confirm_delete : bool, optional
            Ask before deleting a record.

        """
        QWidget.__init__(self, parent)
        self.confirm_delete = confirm_delete
        self._datasource = None
        self.buttons = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self._layout = layout
        self._datasource_name = ""
        self._build_buttons(visible_buttons or self.BUTTON_ORDER)

        if datasource is not None:
            self.set_data_source(datasource)
        else:
            self._refresh_state()

    def _build_buttons(self, names):
        for button in self.buttons.values():
            self._layout.removeWidget(button)
            button.deleteLater()
        self.buttons = {}
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.spacerItem() is None and item.widget() is not None:
                item.widget().deleteLater()
        for name in names:
            if name not in self.CAPTIONS:
                continue
            button = QPushButton(self.CAPTIONS[name], self)
            button.setToolTip(self.TOOLTIPS[name])
            button.setMaximumWidth(40)
            button.clicked.connect(
                lambda checked=False, action=name: self._clicked(action))
            self._layout.addWidget(button)
            self.buttons[name] = button
        self._layout.addStretch(1)
        self._refresh_state()

    def _get_data_source_name(self):
        return self._datasource_name

    def _set_data_source_name(self, name):
        self._datasource_name = name or ""
        source = design_source(self._datasource_name)
        if source is not None:
            self.set_data_source(source)

    def _get_visible_buttons(self):
        return ";".join(self.buttons.keys())

    def _set_visible_buttons(self, value):
        names = [part.strip() for part in (value or "").split(";")
                 if part.strip()]
        self._build_buttons(names or self.BUTTON_ORDER)

    def _get_confirm_delete(self):
        return self.confirm_delete

    def _set_confirm_delete(self, value):
        self.confirm_delete = bool(value)

    dataSourceName = Property(str, _get_data_source_name,
                              _set_data_source_name)
    visibleButtons = Property(str, _get_visible_buttons, _set_visible_buttons)
    confirmDelete = Property(bool, _get_confirm_delete, _set_confirm_delete)

    @property
    def datasource(self):
        """The attached data source."""
        return self._datasource

    @property
    def dataset(self):
        """The dataset the navigator drives."""
        return None if self._datasource is None else self._datasource.dataset

    def set_data_source(self, datasource):
        """Attach ``datasource`` and start driving its dataset."""
        if self._datasource is not None:
            try:
                self._datasource.state_changed.disconnect(self._refresh_state)
                self._datasource.data_changed.disconnect(self._refresh_state)
                self._datasource.dataset_changed.disconnect(self._refresh_state)
            except (RuntimeError, TypeError):
                pass
        self._datasource = datasource
        if datasource is not None:
            datasource.state_changed.connect(self._refresh_state)
            datasource.data_changed.connect(self._refresh_state)
            datasource.dataset_changed.connect(self._refresh_state)
        self._refresh_state()
        return self

    def _clicked(self, action):
        dataset = self.dataset
        if dataset is None:
            return
        if action == "delete":
            if self.confirm_delete:
                answer = QMessageBox.question(
                    self, "Delete", "Delete this record?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if answer != QMessageBox.Yes:
                    return
            dataset.delete()
        else:
            getattr(dataset, action)()

    def _refresh_state(self, sender=None):
        dataset = self.dataset
        active = dataset is not None and dataset.active
        if not active:
            for button in self.buttons.values():
                button.setEnabled(False)
            return

        editing = dataset.editing
        browsing = not editing
        has_rows = not dataset.is_empty
        at_first = dataset.rec_no <= 1
        at_last = dataset.rec_no >= dataset.record_count

        enabled = {
            "first": browsing and has_rows and not at_first,
            "prior": browsing and has_rows and not at_first,
            "next": browsing and has_rows and not at_last,
            "last": browsing and has_rows and not at_last,
            "insert": browsing and dataset.can_insert,
            "delete": browsing and has_rows and dataset.can_update,
            "edit": browsing and has_rows and dataset.can_update,
            "post": editing,
            "cancel": editing,
            "refresh": browsing,
        }
        for name, button in self.buttons.items():
            button.setEnabled(enabled[name])


class GridColumn:
    """One column of a :class:`DBGrid`. Delphi's ``TColumn``.

    Attributes
    ----------
    field_name : str
        Column of the dataset this grid column shows.

    title : str
        Text in the header, defaults to the field name.

    width : int or None
        Width in pixels, None sizes the column to its contents.

    alignment : Qt.Alignment or None
        Alignment of the cell text.

    read_only : bool
        When True this column cannot be edited in place.

    format : callable or str or None
        How to render a value: a function taking the value, or a format
        string such as ``"{:.2f}"``.

    """

    def __init__(self, field_name, title=None, width=None, alignment=None,
                 read_only=False, format=None):
        self.field_name = field_name
        self.title = field_name if title is None else title
        self.width = width
        self.alignment = alignment
        self.read_only = read_only
        self.format = format

    def display(self, value):
        """Render ``value`` for the display role."""
        if value is None:
            return ""
        if self.format is None:
            return display_value(value)
        if callable(self.format):
            return self.format(value)
        return self.format.format(value)

    def __repr__(self):
        return f"<GridColumn {self.field_name}>"


class DataSetTableModel(QAbstractTableModel):
    """Qt item model over a :class:`~dbwidgets.dataset.DataSet`.

    This is what makes :class:`DBGrid` scale: rows are read from the dataset
    on demand instead of being copied into widget items.

    The dataset it reads is :attr:`dataset`, the columns it shows are
    :attr:`columns`, and :attr:`visible_fields` is their names.

    """

    def __init__(self, dataset=None, columns=None, read_only=False,
                 parent=None):
        """
        Parameters
        ----------
        columns : list, optional
            Column names, dicts of :class:`GridColumn` arguments, or
            :class:`GridColumn` objects. Defaults to every column of the
            dataset.

        """
        QAbstractTableModel.__init__(self, parent)
        self._dataset = None
        self._column_spec = list(columns) if columns else None
        self.read_only = read_only
        self.columns = []
        self._inserting = False
        self.set_dataset(dataset)

    @property
    def dataset(self):
        """The dataset this model reads from."""
        return self._dataset

    @property
    def visible_fields(self):
        """Names of the columns shown, in display order."""
        return [column.field_name for column in self.columns]

    def column_by_name(self, name):
        """The :class:`GridColumn` showing ``name``, or None."""
        for column in self.columns:
            if column.field_name == name:
                return column
        return None

    @property
    def column_spec(self):
        """The column list as it was asked for, None means every field."""
        return self._column_spec

    def set_columns(self, columns):
        """Replace the column list, ``None`` shows every field."""
        self._column_spec = list(columns) if columns else None
        self._reset()

    def _build_columns(self):
        if self._dataset is None:
            return []
        if not self._column_spec:
            return [GridColumn(name) for name in self._dataset.field_names]
        columns = []
        for item in self._column_spec:
            if isinstance(item, GridColumn):
                columns.append(item)
            elif isinstance(item, dict):
                columns.append(GridColumn(**item))
            else:
                columns.append(GridColumn(item))
        return columns

    def set_dataset(self, dataset):
        """Attach ``dataset`` and reset the model."""
        self.beginResetModel()
        if self._dataset is not None:
            try:
                self._dataset.layout_changed.disconnect(self._reset)
                self._dataset.state_changed.disconnect(self._state_changed)
                self._dataset.data_changed.disconnect(self._record_changed)
            except (RuntimeError, TypeError):
                pass
        self._dataset = dataset
        if dataset is not None:
            dataset.layout_changed.connect(self._reset)
            dataset.state_changed.connect(self._state_changed)
            dataset.data_changed.connect(self._record_changed)
        self.columns = self._build_columns()
        self._inserting = self.is_inserting
        self.endResetModel()

    def _reset(self):
        self.beginResetModel()
        self.columns = self._build_columns()
        self._inserting = self.is_inserting
        self.endResetModel()

    @property
    def is_inserting(self):
        """True while the dataset is holding an unposted new record."""
        return (self._dataset is not None
                and self._dataset.state is DataSetState.INSERT)

    @property
    def insert_row(self):
        """Index of the pending new record, -1 when there is none.

        Delphi's grid shows a blank row while the dataset is inserting, and
        that is where the new record is typed in. The row is appended after
        the loaded records and reads from the edit buffer.

        """
        return self._dataset.record_count if self.is_inserting else -1

    def _state_changed(self, state=None):
        if self.is_inserting != self._inserting:
            self.beginResetModel()
            self._inserting = self.is_inserting
            self.endResetModel()

    def _record_changed(self):
        row = self.insert_row
        if row >= 0 and self.columns:
            self.dataChanged.emit(self.index(row, 0),
                                  self.index(row, len(self.columns) - 1))

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid() or self._dataset is None:
            return 0
        return self._dataset.record_count + (1 if self.is_inserting else 0)

    def columnCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            if 0 <= section < len(self.columns):
                return self.columns[section].title
            return None
        return section + 1

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or self._dataset is None:
            return None
        column = self.columns[index.column()]
        if role == Qt.TextAlignmentRole:
            return column.alignment
        if role not in (Qt.DisplayRole, Qt.EditRole):
            return None
        if index.row() == self.insert_row:
            value = self._dataset.field_value(column.field_name)
        else:
            value = self._dataset.value_at(index.row(), column.field_name)
        if role == Qt.EditRole:
            return display_value(value)
        return column.display(value)

    def flags(self, index):
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if not index.isValid() or self.read_only or self._dataset is None:
            return flags
        column = self.columns[index.column()]
        if column.read_only:
            return flags
        if not self._dataset.is_data_field(column.field_name):
            return flags
        if isinstance(self._dataset.field_value(column.field_name),
                      (bytes, bytearray, memoryview)):
            return flags
        if index.row() == self.insert_row:
            # the key is typed in by hand on a new record
            return flags | Qt.ItemIsEditable
        if not self._dataset.can_update:
            return flags
        if column.field_name in self._dataset.key_fields:
            return flags
        return flags | Qt.ItemIsEditable

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or self._dataset is None or self.read_only:
            return False
        name = self.columns[index.column()].field_name
        dataset = self._dataset
        converted = coerce(dataset.fields[name].column, value)
        if index.row() == self.insert_row:
            # stay in insert mode, the navigator posts the record
            dataset.set_field_value(name, converted)
            return True
        dataset.go_to_row(index.row())
        dataset.edit()
        dataset.set_field_value(name, converted)
        dataset.post()
        return True

    def sort(self, column, order=Qt.AscendingOrder):
        """Reorder the dataset by the column at ``column``."""
        dataset = self._dataset
        if dataset is None or not getattr(dataset, "can_sort", False):
            return
        if not 0 <= column < len(self.columns):
            return
        direction = "asc" if order == Qt.AscendingOrder else "desc"
        dataset.order_by = f'"{self.columns[column].field_name}" {direction}'
        dataset.refresh()


class DBGrid(QTableView):
    """Grid bound to a dataset. Delphi's ``TDBGrid``.

    Selecting a row moves the dataset cursor, and moving the cursor from
    anywhere else moves the selection, so a grid, a navigator and a set of
    edit controls on the same source all stay on the same record.
    """

    def __init__(self, parent=None, datasource=None, columns=None,
                 read_only=False, sortable=True):
        """
        Parameters
        ----------
        datasource : dbwidgets.dataset.DataSource
            Source holding the dataset to display.

        columns : list, optional
            Column names, dicts of :class:`GridColumn` arguments, or
            :class:`GridColumn` objects. Defaults to every column.

        read_only : bool, optional
            When True the cells cannot be edited in place.

        sortable : bool, optional
            When True, clicking a header reorders the dataset.

        """
        QTableView.__init__(self, parent)
        self._datasource = None
        self._datasource_name = ""
        self._syncing = False
        self._sort_section = -1
        self._sort_order = Qt.AscendingOrder
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)

        header = self.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionsClickable(sortable)
        if sortable:
            header.sectionClicked.connect(self.sort_by_column)

        self.table_model = DataSetTableModel(None, columns, read_only, self)
        self.setModel(self.table_model)
        self.table_model.modelReset.connect(self._apply_column_widths)
        self.selectionModel().currentRowChanged.connect(self._row_selected)
        if datasource is not None:
            self.set_data_source(datasource)

    @property
    def columns(self):
        """The :class:`GridColumn` objects shown by the grid."""
        return self.table_model.columns

    def _get_data_source_name(self):
        return self._datasource_name

    def _set_data_source_name(self, name):
        self._datasource_name = name or ""
        source = design_source(self._datasource_name)
        if source is not None:
            self.set_data_source(source)

    def _get_column_names(self):
        # report what was asked for: the model cannot resolve the names
        # until a dataset is attached, which is later in Designer
        spec = self.table_model.column_spec
        if spec is not None:
            return ";".join(str(getattr(item, "field_name", item))
                            for item in spec)
        return ";".join(self.table_model.visible_fields)

    def _set_column_names(self, value):
        names = [part.strip() for part in (value or "").split(";")
                 if part.strip()]
        self.table_model.set_columns(names or None)
        self._apply_column_widths()

    def _get_grid_read_only(self):
        return self.table_model.read_only

    def _set_grid_read_only(self, value):
        self.table_model.read_only = bool(value)

    def _get_sortable(self):
        return self.horizontalHeader().sectionsClickable()

    def _set_sortable(self, value):
        self.horizontalHeader().setSectionsClickable(bool(value))

    dataSourceName = Property(str, _get_data_source_name,
                              _set_data_source_name)
    columnNames = Property(str, _get_column_names, _set_column_names)
    gridReadOnly = Property(bool, _get_grid_read_only, _set_grid_read_only)
    sortable = Property(bool, _get_sortable, _set_sortable)

    def sort_by_column(self, section):
        """Sort by the column at ``section``, toggling the direction.

        This is what a click on the header runs. Nothing happens when the
        dataset cannot be reordered, as is the case for a
        :class:`~dbwidgets.dataset.QueryDataSet`.

        """
        dataset = self.dataset
        if dataset is None or not getattr(dataset, "can_sort", False):
            return
        if section == self._sort_section:
            self._sort_order = (Qt.DescendingOrder
                                if self._sort_order == Qt.AscendingOrder
                                else Qt.AscendingOrder)
        else:
            self._sort_section = section
            self._sort_order = Qt.AscendingOrder
        header = self.horizontalHeader()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(section, self._sort_order)
        self.table_model.sort(section, self._sort_order)
        self._cursor_moved()

    def _apply_column_widths(self):
        columns = self.table_model.columns
        # an explicit width means the caller wants that width, so the last
        # section must not stretch over it
        self.horizontalHeader().setStretchLastSection(
            not any(column.width for column in columns))
        self.resizeColumnsToContents()
        for index, column in enumerate(columns):
            if column.width:
                self.setColumnWidth(index, column.width)

    @property
    def datasource(self):
        """The attached data source."""
        return self._datasource

    @property
    def dataset(self):
        """The dataset shown by the grid."""
        return None if self._datasource is None else self._datasource.dataset

    def set_data_source(self, datasource):
        """Attach ``datasource`` and show its dataset."""
        if self._datasource is not None:
            try:
                self._datasource.data_changed.disconnect(self._cursor_moved)
                self._datasource.dataset_changed.disconnect(self._cursor_moved)
            except (RuntimeError, TypeError):
                pass
        self._datasource = datasource
        self.table_model.set_dataset(
            None if datasource is None else datasource.dataset)
        if datasource is not None:
            datasource.data_changed.connect(self._cursor_moved)
            datasource.dataset_changed.connect(self._cursor_moved)
        self._apply_column_widths()
        self._cursor_moved()
        return self

    def _row_selected(self, current, previous):
        if self._syncing or not current.isValid():
            return
        dataset = self.dataset
        if dataset is None:
            return
        self._syncing = True
        try:
            dataset.go_to_row(current.row())
        finally:
            self._syncing = False

    def _cursor_moved(self, sender=None):
        if self._syncing:
            return
        dataset = self.dataset
        if dataset is None:
            return
        if self.table_model.is_inserting:
            row = self.table_model.insert_row
        elif dataset.is_empty:
            return
        else:
            row = dataset.rec_no - 1
        if self.currentIndex().row() == row:
            return
        self._syncing = True
        try:
            self.selectRow(row)
        finally:
            self._syncing = False
