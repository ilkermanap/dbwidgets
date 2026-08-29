"""
Setting up the database connection and the named sources, in a dialog.

This is what Qt Designer opens from its ``dbwidgets`` menu, and it is also
usable on its own::

    from dbwidgets.connection import ConnectionDialog
    ConnectionDialog.edit_project("dbwidgets.json")

It writes the same project file :class:`dbwidgets.project.Project` reads, so
the connection made here is the one the application uses later.
"""

import json
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import DBMySQL, DBPostgres, DBSQLite

#: Driver name in the project file, and how it reads in the dialog.
DRIVERS = [
    ("sqlite", "SQLite"),
    ("postgresql", "PostgreSQL"),
    ("mysql", "MySQL"),
    ("mariadb", "MariaDB"),
]

FILE_DRIVERS = {"sqlite"}


def connect(settings, directory=None):
    """Open the database a settings dictionary describes.

    Parameters
    ----------
    settings : dict
        The ``database`` block of a project file.

    directory : str, optional
        Directory a relative sqlite filename is resolved against.

    Returns
    -------
    dbwidgets.DB
        The connected database, already extracted.

    """
    driver = (settings.get("driver") or "sqlite").lower()
    if driver == "sqlite":
        filename = settings.get("filename") or ""
        if not filename:
            raise Exception("a sqlite database needs a file name")
        if directory and not os.path.isabs(filename):
            filename = os.path.join(directory, filename)
        db = DBSQLite(filename)
        db.extract()
        return db

    factory = DBPostgres if driver in ("postgres", "postgresql") else DBMySQL
    db = factory(host=settings.get("host"), port=settings.get("port"),
                 dbname=settings.get("dbname"),
                 username=settings.get("username"),
                 password=settings.get("password"))
    if not db.connected:
        raise Exception(f"could not connect to {settings.get('dbname')} "
                        f"on {settings.get('host')}")
    return db


class ConnectionPage(QWidget):
    """Driver, file or server, and a button that proves it works."""

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        settings = dict(settings or {})

        self.driver = QComboBox(self)
        for name, label in DRIVERS:
            self.driver.addItem(label, name)
        self.driver.currentIndexChanged.connect(self._driver_changed)

        self.filename = QLineEdit(self)
        browse = QPushButton("Browse...", self)
        browse.clicked.connect(self._browse)
        file_row = QHBoxLayout()
        file_row.setContentsMargins(0, 0, 0, 0)
        file_row.addWidget(self.filename)
        file_row.addWidget(browse)
        self.file_widget = QWidget(self)
        self.file_widget.setLayout(file_row)

        self.host = QLineEdit(self)
        self.port = QSpinBox(self)
        self.port.setRange(0, 65535)
        self.dbname = QLineEdit(self)
        self.username = QLineEdit(self)
        self.password = QLineEdit(self)
        self.password.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("Save the password in the project file",
                                  self)

        form = QFormLayout(self)
        form.addRow("Driver", self.driver)
        self.file_label = QLabel("Database file", self)
        form.addRow(self.file_label, self.file_widget)
        self.server_rows = []
        for label, widget in [("Host", self.host), ("Port", self.port),
                              ("Database", self.dbname),
                              ("User", self.username),
                              ("Password", self.password),
                              ("", self.remember)]:
            caption = QLabel(label, self)
            form.addRow(caption, widget)
            self.server_rows.append((caption, widget))

        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        test = QPushButton("Test connection", self)
        test.clicked.connect(self.test)
        form.addRow(test, self.status)

        self.set_settings(settings)

    # ------------------------------------------------------------------

    def set_settings(self, settings):
        """Fill the page in from the ``database`` block of a project."""
        driver = (settings.get("driver") or "sqlite").lower()
        driver = "postgresql" if driver == "postgres" else driver
        index = self.driver.findData(driver)
        self.driver.setCurrentIndex(max(0, index))
        self.filename.setText(settings.get("filename") or "")
        self.host.setText(settings.get("host") or "localhost")
        self.port.setValue(int(settings.get("port") or 0))
        self.dbname.setText(settings.get("dbname") or "")
        self.username.setText(settings.get("username") or "")
        self.password.setText(settings.get("password") or "")
        self.remember.setChecked(bool(settings.get("password")))
        self._driver_changed()

    def settings(self):
        """The ``database`` block this page describes."""
        driver = self.driver.currentData()
        if driver in FILE_DRIVERS:
            return {"driver": driver, "filename": self.filename.text().strip()}
        block = {
            "driver": driver,
            "host": self.host.text().strip(),
            "dbname": self.dbname.text().strip(),
            "username": self.username.text().strip(),
        }
        if self.port.value():
            block["port"] = self.port.value()
        if self.remember.isChecked() and self.password.text():
            block["password"] = self.password.text()
        return block

    def live_settings(self):
        """Like :meth:`settings`, but always carrying the typed password."""
        block = self.settings()
        if block["driver"] not in FILE_DRIVERS:
            block["password"] = self.password.text()
        return block

    def _driver_changed(self):
        is_file = self.driver.currentData() in FILE_DRIVERS
        self.file_label.setVisible(is_file)
        self.file_widget.setVisible(is_file)
        for caption, widget in self.server_rows:
            caption.setVisible(not is_file)
            widget.setVisible(not is_file)
        if not is_file and not self.port.value():
            self.port.setValue(
                5432 if self.driver.currentData() == "postgresql" else 3306)
        self.status.setText("")

    def _browse(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Database file", self.filename.text() or "",
            "SQLite databases (*.db *.sqlite *.sqlite3);;All files (*)")
        if filename:
            self.filename.setText(filename)

    def open_database(self, directory=None):
        """Connect with what the page currently says. Raises on failure."""
        return connect(self.live_settings(), directory)

    def test(self, directory=None):
        """Connect, and report how it went next to the button."""
        try:
            db = self.open_database(directory if isinstance(directory, str)
                                    else None)
        except Exception as error:
            self.status.setText(f"No: {error}")
            return None
        self.status.setText(f"Yes, {len(db.tables)} tables")
        return db


class SourcesPage(QWidget):
    """The tables to publish, and the master each one follows."""

    HEADERS = ["Use", "Table", "Name", "Master", "Order by"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.table = QTableWidget(0, len(self.HEADERS), self)
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch)

        self.hint = QLabel(
            "Tick the tables the form needs. A master is filled in from the "
            "foreign keys, and can be changed.", self)
        self.hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.hint)
        layout.addWidget(self.table)

    def load(self, db, sources=None):
        """List the tables of ``db``, ticking the ones already published."""
        sources = dict(sources or {})
        by_table = {}
        for name, entry in sources.items():
            by_table.setdefault((entry or {}).get("table", name), (name, entry))

        names = sorted(db.tables)
        self.table.setRowCount(len(names))
        for row, tablename in enumerate(names):
            name, entry = by_table.get(tablename, (tablename, None))
            entry = dict(entry or {})

            use = QTableWidgetItem()
            use.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            use.setCheckState(Qt.Checked if entry or not sources
                              else Qt.Unchecked)
            self.table.setItem(row, 0, use)

            fixed = QTableWidgetItem(tablename)
            fixed.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 1, fixed)
            self.table.setItem(row, 2, QTableWidgetItem(name))

            master = QComboBox(self)
            master.addItem("(none)", None)
            for other in names:
                if other != tablename:
                    master.addItem(other, other)
            detected = entry.get("master") or self._detect_master(db, tablename)
            if detected:
                index = master.findData(detected)
                if index >= 0:
                    master.setCurrentIndex(index)
            self.table.setCellWidget(row, 3, master)

            self.table.setItem(row, 4,
                               QTableWidgetItem(entry.get("order_by") or ""))
        self.table.resizeColumnsToContents()

    @staticmethod
    def _detect_master(db, tablename):
        """The table a foreign key of ``tablename`` points at, if any."""
        for column in db.tables[tablename].columns.values():
            if column.foreign_key_table:
                return column.foreign_key_table
        return None

    def sources(self):
        """The ``sources`` block this page describes."""
        block = {}
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).checkState() != Qt.Checked:
                continue
            tablename = self.table.item(row, 1).text()
            name = self.table.item(row, 2).text().strip() or tablename
            entry = {"table": tablename}
            master = self.table.cellWidget(row, 3).currentData()
            if master:
                entry["master"] = master
            order_by = self.table.item(row, 4).text().strip()
            if order_by:
                entry["order_by"] = order_by
            block[name] = entry

        # a master must be published under its own name to be referred to
        for name, entry in list(block.items()):
            master = entry.get("master")
            if master and master not in block:
                del entry["master"]
        return block


class ConnectionDialog(QDialog):
    """Connection settings and named sources, written to a project file.

    Attributes
    ----------
    path : str
        Project file the dialog reads and writes.

    """

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("dbwidgets - data sources")
        self.resize(660, 460)
        self.path = os.path.abspath(path)
        self.directory = os.path.dirname(self.path)
        self.config = self._read()

        self.connection = ConnectionPage(self.config.get("database"), self)
        self.sources = SourcesPage(self)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self.connection, "Connection")
        self.tabs.addTab(self.sources, "Sources")
        self.tabs.currentChanged.connect(self._tab_changed)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(buttons)

    def _read(self):
        if not os.path.isfile(self.path):
            return {}
        try:
            with open(self.path, encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:
            return {}

    def _tab_changed(self, index):
        if index != 1:
            return
        try:
            db = self.connection.open_database(self.directory)
        except Exception as error:
            QMessageBox.warning(self, "Connection",
                                f"Cannot list the tables: {error}")
            self.tabs.setCurrentIndex(0)
            return
        self.sources.load(db, self.config.get("sources"))

    def project(self):
        """The project this dialog describes."""
        return {"database": self.connection.settings(),
                "sources": self.sources.sources() or
                self.config.get("sources") or {}}

    def save(self):
        """Write the project file."""
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(self.project(), handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return self.path

    def accept(self):
        try:
            self.connection.open_database(self.directory)
        except Exception as error:
            QMessageBox.warning(self, "Connection", str(error))
            self.tabs.setCurrentIndex(0)
            return
        self.save()
        QDialog.accept(self)

    @classmethod
    def edit_project(cls, path, parent=None):
        """Show the dialog. Returns the path when it was saved, else None."""
        dialog = cls(path, parent)
        return dialog.save() if dialog.exec() == QDialog.Accepted else None
