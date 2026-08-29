"""
Qt Designer plugin: the dbwidgets controls, with live data.

Designer loads this through ``designer_plugins/register_dbwidgets.py``,
which is the only file in that folder because Designer executes every Python
file in the directory it is pointed at::

    PYSIDE_DESIGNER_PLUGINS=/path/to/dbwidgets/designer_plugins pyside6-designer

The controls then appear in Designer's widget box, with their
``dataSourceName`` and ``dataField`` properties in the property editor.

If a project file is found (``dbwidgets.json`` next to the form, or the path
in ``DBWIDGETS_PROJECT``) its data sources are opened read only and handed
to :func:`dbwidgets.binding.set_design_sources`. From then on typing a
source name into a widget binds it, so the form shows real rows while it is
being laid out, the way the Delphi IDE does.

Nothing here runs at application run time. It is imported by Designer only.
"""

import os
import sys
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtDesigner import QPyDesignerCustomWidgetCollection
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from .binding import set_design_sources
from .dbcontrols import (
    DBCheckBox,
    DBComboBox,
    DBCtrlGrid,
    DBEdit,
    DBGrid,
    DBImage,
    DBListBox,
    DBLookupComboBox,
    DBLookupListBox,
    DBMemo,
    DBNavigator,
    DBRadioGroup,
    DBRichEdit,
    DBText,
)

GROUP = "dbwidgets"

WIDGETS = [
    (DBText, "Read only label bound to a field"),
    (DBEdit, "Single line editor bound to a field"),
    (DBMemo, "Multi line editor bound to a field"),
    (DBRichEdit, "Formatted text bound to a field"),
    (DBImage, "Picture bound to a blob field"),
    (DBCheckBox, "Check box bound to a field"),
    (DBRadioGroup, "Radio group bound to a field"),
    (DBComboBox, "Combo box over a fixed list of values"),
    (DBListBox, "List box over a fixed list of values"),
    (DBLookupComboBox, "Combo box filled from another table"),
    (DBLookupListBox, "List box filled from another table"),
    (DBNavigator, "First, prior, next, insert, post, cancel"),
    (DBGrid, "Grid bound to a data source"),
    (DBCtrlGrid, "Repeating panel, one per record"),
]


def load_design_time_data():
    """Open the project's data sources so Designer can show real rows.

    A failure here must never stop the widgets from registering, so the
    reason is printed and design time simply stays empty.

    Returns
    -------
    dbwidgets.project.Project or None
        The project that was loaded, None when there is none.

    """
    try:
        from .project import Project
    except Exception:                                # pragma: no cover
        traceback.print_exc()
        return None

    start = os.environ.get("DBWIDGETS_PROJECT_DIR") or os.getcwd()
    try:
        project = Project.discover(start, read_only=True)
    except Exception as error:
        print(f"dbwidgets: could not open the project: {error}",
              file=sys.stderr)
        return None

    if project is None:
        print("dbwidgets: no dbwidgets.json found, "
              "the controls will be empty in Designer", file=sys.stderr)
        return None

    set_design_sources(project.sources)
    print(f"dbwidgets: design time data from {project.path} "
          f"({', '.join(sorted(project.sources))})", file=sys.stderr)
    return project


def project_path():
    """Where the project file is, or where a new one would go."""
    from .project import PROJECT_FILENAME, find_project

    found = find_project(os.environ.get("DBWIDGETS_PROJECT_DIR")
                         or os.getcwd())
    if found:
        return found
    return os.path.join(os.environ.get("DBWIDGETS_PROJECT_DIR") or os.getcwd(),
                        PROJECT_FILENAME)


def edit_data_sources(parent=None):
    """Open the connection dialog, then refill every control on the form.

    This is what Designer's ``dbwidgets`` menu runs. Saving reconnects and
    reopens the sources, so the widgets on the open form show the new data
    without Designer being restarted.

    """
    from .connection import ConnectionDialog
    from .project import Project

    path = project_path()
    if ConnectionDialog.edit_project(path, parent) is None:
        return None
    return reload_project(path, parent)


def reload_project(path=None, parent=None):
    """Reopen the project and hand its sources to the controls."""
    from .project import Project

    global _project
    path = path or project_path()
    try:
        project = Project(path, read_only=True)
    except Exception as error:
        set_design_sources({})
        if parent is not None:
            QMessageBox.warning(parent, "dbwidgets",
                                f"Could not open the project:\n{error}")
        print(f"dbwidgets: could not open the project: {error}",
              file=sys.stderr)
        return None

    _project = project
    set_design_sources(project.sources)
    rebind_open_forms()
    print(f"dbwidgets: design time data from {project.path} "
          f"({', '.join(sorted(project.sources))})", file=sys.stderr)
    return project


def rebind_open_forms():
    """Re-apply every widget's dataSourceName, so the forms refill."""
    application = QApplication.instance()
    if application is None:
        return
    for widget in application.allWidgets():
        for owner, name in (("listSourceName", "listSourceName"),
                            ("dataSourceName", "dataSourceName")):
            if hasattr(widget, owner):
                try:
                    setattr(widget, name, getattr(widget, name))
                except Exception:
                    pass


def install_menu():
    """Put a dbwidgets menu on Designer's menu bar."""
    application = QApplication.instance()
    if application is None:
        return False
    windows = [w for w in application.topLevelWidgets()
               if isinstance(w, QMainWindow) and w.isVisible()]
    if not windows:
        return False
    main = windows[0]
    if main.findChild(QAction, "dbwidgetsDataSources") is not None:
        return True

    menu = main.menuBar().addMenu("dbwidgets")
    action = QAction("Data sources...", main)
    action.setObjectName("dbwidgetsDataSources")
    action.triggered.connect(lambda: edit_data_sources(main))
    menu.addAction(action)

    refresh = QAction("Reload project", main)
    refresh.triggered.connect(lambda: reload_project(parent=main))
    menu.addAction(refresh)
    return True


def _install_menu_when_ready(attempts=20):
    """Designer builds its main window after the plugin is imported."""
    if install_menu() or attempts <= 0:
        return
    QTimer.singleShot(500, lambda: _install_menu_when_ready(attempts - 1))


def register():
    """Register every control with Qt Designer."""
    for widget, tooltip in WIDGETS:
        QPyDesignerCustomWidgetCollection.registerCustomWidget(
            widget,
            group=GROUP,
            tool_tip=tooltip,
            module="dbwidgets.dbcontrols",
            xml=(f'<ui language="c++">'
                 f'<widget class="{widget.__name__}" '
                 f'name="{widget.__name__[2].lower()}{widget.__name__[3:]}"/>'
                 f'</ui>'),
        )


# Designer imports this module for its side effects.
_project = load_design_time_data()
register()
_install_menu_when_ready()


def _run_hook():
    """Run the script named by DBWIDGETS_DESIGNER_HOOK inside Designer.

    Used to capture Designer's own window for the demo video. It does
    nothing unless the variable is set.
    """
    path = os.environ.get("DBWIDGETS_DESIGNER_HOOK")
    if not path or not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as handle:
        code = compile(handle.read(), path, "exec")
    exec(code, {"__name__": "__dbwidgets_hook__", "__file__": path})


_run_hook()
