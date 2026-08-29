"""
Reading a dbwidgets project file.

A project file describes the database and the named data sources a form
uses, so that both the application and Qt Designer can build the same set of
sources from one place::

    {
      "database": {"driver": "sqlite", "filename": "test.db"},
      "sources": {
        "city":     {"table": "city", "order_by": "\\"name\\""},
        "district": {"table": "district", "master": "city"},
        "report":   {"sql": "select d.name, c.name as il from district d
                             join city c on c.id = d.city_id
                             where c.id = :id", "master": "city"}
      }
    }

Every entry under ``sources`` becomes a :class:`~dbwidgets.dataset.DataSet`
and a :class:`~dbwidgets.dataset.DataSource`, and ``master`` links a detail
to another entry. A ``sql`` entry becomes a
:class:`~dbwidgets.dataset.QueryDataSet` instead of a table dataset.

Paths inside the file are resolved against the file's own directory, so a
project can be moved without editing it.
"""

import json
import os

from . import DBPostgres, DBSQLite
from .dataset import DataSet, DataSource, QueryDataSet

PROJECT_FILENAME = "dbwidgets.json"


def find_project(start=None):
    """Look for ``dbwidgets.json``, walking up from ``start``.

    The environment variable ``DBWIDGETS_PROJECT`` wins when it is set, so
    that Qt Designer can be pointed at a project explicitly.

    Parameters
    ----------
    start : str, optional
        Directory to start from, defaults to the working directory.

    Returns
    -------
    str or None
        Path of the project file, None when there is none.

    """
    from_env = os.environ.get("DBWIDGETS_PROJECT")
    if from_env:
        return from_env if os.path.isfile(from_env) else None

    directory = os.path.abspath(start or os.getcwd())
    while True:
        candidate = os.path.join(directory, PROJECT_FILENAME)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(directory)
        if parent == directory:
            return None
        directory = parent


class Project:
    """The database and the named data sources described by a project file.

    Attributes
    ----------
    path : str
        Path of the project file.

    db : dbwidgets.DB
        The database, already extracted.

    datasets : dict
        Logical name to :class:`~dbwidgets.dataset.DataSet`.

    sources : dict
        Logical name to :class:`~dbwidgets.dataset.DataSource`, which is
        what :func:`dbwidgets.binding.bind` wants.

    read_only : bool
        Built for design time, so nothing can be written by accident.

    """

    def __init__(self, path, read_only=False):
        """
        Parameters
        ----------
        path : str
            Path of the project file.

        read_only : bool, optional
            Open the datasets so that they refuse to be edited. This is what
            Qt Designer uses, so that laying out a form cannot change data.

        """
        self.path = os.path.abspath(path)
        self.directory = os.path.dirname(self.path)
        with open(self.path, encoding="utf-8") as handle:
            self.config = json.load(handle)
        self.read_only = read_only
        self.db = self._connect()
        self.datasets = {}
        self.sources = {}
        self._build_sources()

    @classmethod
    def discover(cls, start=None, read_only=False):
        """Load the project found by :func:`find_project`, or return None."""
        path = find_project(start)
        if path is None:
            return None
        return cls(path, read_only=read_only)

    # ------------------------------------------------------------------

    def _connect(self):
        settings = dict(self.config.get("database") or {})
        driver = (settings.pop("driver", "sqlite") or "sqlite").lower()
        if driver == "sqlite":
            filename = settings.get("filename")
            if not filename:
                raise Exception(
                    f"{self.path}: a sqlite database needs a filename")
            if not os.path.isabs(filename):
                filename = os.path.join(self.directory, filename)
            db = DBSQLite(filename)
            db.extract()
            return db
        if driver in ("postgres", "postgresql"):
            db = DBPostgres(host=settings.get("host"),
                            port=settings.get("port"),
                            dbname=settings.get("dbname"),
                            username=settings.get("username"),
                            password=settings.get("password"))
            if not db.connected:
                raise Exception(f"{self.path}: could not connect to "
                                f"{settings.get('dbname')}")
            return db
        raise Exception(f"{self.path}: unknown driver {driver!r}")

    def _build_sources(self):
        entries = self.config.get("sources") or {}
        # masters first, so that a detail can be linked as it is built
        for name in self._in_dependency_order(entries):
            self._build_one(name, entries[name])

    def _in_dependency_order(self, entries):
        ordered = []
        pending = list(entries)
        while pending:
            progressed = False
            for name in list(pending):
                master = (entries[name] or {}).get("master")
                if master is None or master in ordered:
                    ordered.append(name)
                    pending.remove(name)
                    progressed = True
            if not progressed:
                raise Exception(
                    f"{self.path}: master detail links form a cycle, or name "
                    f"an entry that does not exist: {', '.join(pending)}")
        return ordered

    def _build_one(self, name, entry):
        entry = dict(entry or {})
        master = entry.get("master")
        sql = entry.get("sql")

        if sql:
            dataset = QueryDataSet(self.db, sql, entry.get("params"))
        else:
            table = entry.get("table", name)
            dataset = DataSet(self.db, table,
                              filter=entry.get("filter"),
                              filter_params=tuple(entry.get("filter_params")
                                                  or ()),
                              order_by=entry.get("order_by"))

        if master is not None:
            if master not in self.sources:
                raise Exception(
                    f"{self.path}: source {name!r} names an unknown master "
                    f"{master!r}")
            dataset.set_master_source(self.sources[master],
                                      entry.get("master_fields"),
                                      entry.get("detail_fields"))

        dataset.read_only = self.read_only
        source = DataSource(dataset)
        dataset.open()

        for spec in entry.get("lookups") or []:
            dataset.add_lookup_field(spec["name"], spec["key_field"],
                                     self.sources[spec["source"]],
                                     spec["lookup_key_field"],
                                     spec["result_field"])

        self.datasets[name] = dataset
        self.sources[name] = source
        return source

    def bind(self, root, strict=True):
        """Wire the widgets under ``root`` to this project's sources."""
        from .binding import bind
        return bind(root, self.sources, strict=strict)

    def __repr__(self):
        return f"<Project {self.path} sources={sorted(self.sources)}>"
