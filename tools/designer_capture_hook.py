"""
Runs inside Qt Designer and photographs it.

Qt Designer is a Qt application, so under the offscreen platform it renders
into memory with no window on anybody's screen, and a plugin loaded into its
process can grab its widgets directly. That is how the Designer part of the
demo video is made: the frames are the real Designer, not a mock up.

The plugin runs this file when ``DBWIDGETS_DESIGNER_HOOK`` points at it.
Pictures are written to ``DBWIDGETS_DESIGNER_SHOTS``.
"""

import os

from PySide6.QtCore import QItemSelectionModel, QModelIndex, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QMainWindow,
    QMdiArea,
    QTreeView,
    QTreeWidget,
)

SHOTS = os.environ.get("DBWIDGETS_DESIGNER_SHOTS", "/tmp/designer-shots")
WIDTH, HEIGHT = 1600, 1000

state = {}


def main_window():
    app = QApplication.instance()
    for widget in app.topLevelWidgets():
        if isinstance(widget, QMainWindow) and widget.isVisible():
            return widget
    return None


def docks(main):
    return {dock.windowTitle(): dock for dock in main.findChildren(QDockWidget)}


def settle():
    app = QApplication.instance()
    for _ in range(6):
        app.processEvents()


def save(name):
    settle()
    path = os.path.join(SHOTS, f"{name}.png")
    state["main"].grab().save(path)
    print(f"designer shot: {path}", flush=True)


def find_row(model, text, parent=None):
    """Depth first search for the index whose text is ``text``."""
    parent = QModelIndex() if parent is None else parent
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        if str(model.data(index)) == text:
            return index
        found = find_row(model, text, index)
        if found is not None and found.isValid():
            return found
    return None


def step_layout():
    """Make the window big and give the widget box room to show its names."""
    main = main_window()
    state["main"] = main
    main.resize(WIDTH, HEIGHT)
    panels = docks(main)
    state["docks"] = panels

    box = panels.get("Widget Box")
    if box is not None:
        main.resizeDocks([box], [260], Qt.Horizontal)
    # the right hand docks are too narrow to show a property value whole
    right = [panels[name] for name in ("Object Inspector", "Property Editor")
             if name in panels]
    if right:
        main.resizeDocks(right, [340] * len(right), Qt.Horizontal)
    for name in ("Resource Browser", "Action Editor", "Signal/Slot Editor"):
        if name in panels:
            panels[name].hide()

    area = main.findChild(QMdiArea)
    if area is not None:
        windows = area.subWindowList()
        if windows:
            form = windows[0]
            form.move(20, 10)
            form.resize(660, 560)
            state["form"] = form
    settle()
    QTimer.singleShot(1200, step_widget_box)


def step_widget_box():
    """Open the dbwidgets group so the controls are visible in the box."""
    box = state["docks"].get("Widget Box")
    trees = (box.findChildren(QTreeWidget) + box.findChildren(QTreeView)) \
        if box else []
    for tree in trees:
        model = tree.model()
        if model is None:
            continue
        index = find_row(model, "dbwidgets")
        if index is None:
            continue
        for row in range(model.rowCount()):
            tree.collapse(model.index(row, 0))
        tree.expand(index)
        tree.scrollTo(index, QTreeView.PositionAtTop)
        tree.setCurrentIndex(index)
    save("01_widget_box")
    QTimer.singleShot(900, step_form)


def select_object(name):
    """Click a widget in the object inspector, as a person would."""
    inspector = state["docks"].get("Object Inspector")
    if inspector is None:
        return
    for tree in inspector.findChildren(QTreeView):
        model = tree.model()
        if model is None:
            continue
        index = find_row(model, name)
        if index is None:
            continue
        tree.expandAll()
        tree.setCurrentIndex(index)
        tree.selectionModel().select(
            index, QItemSelectionModel.ClearAndSelect
            | QItemSelectionModel.Rows)
        tree.scrollTo(index)
    settle()


def show_property(name):
    """Scroll the property editor to one of our own properties."""
    editor = state["docks"].get("Property Editor")
    if editor is None:
        return
    for tree in editor.findChildren(QTreeView):
        model = tree.model()
        if model is None:
            continue
        tree.expandAll()
        index = find_row(model, name)
        if index is not None:
            tree.scrollTo(index, QTreeView.PositionAtCenter)
            tree.setCurrentIndex(index)
    settle()


def step_form():
    select_object("districtGrid")
    show_property("dataSourceName")
    save("02_grid_properties")
    QTimer.singleShot(900, step_picker)


def step_picker():
    select_object("cityPicker")
    show_property("listSourceName")
    save("03_picker_properties")
    QTimer.singleShot(700, step_dialogs)


def crop(widget, name):
    """Save one widget on its own, for a close up in the documentation."""
    settle()
    widget.grab().save(os.path.join(SHOTS, f"{name}.png"))
    print(f"designer shot: {name}", flush=True)


def step_dialogs():
    """Photograph the connection dialog, both tabs."""
    try:
        from dbwidgets.connection import ConnectionDialog
        from dbwidgets.designer_plugin import project_path

        dialog = ConnectionDialog(project_path(), state["main"])
        dialog.resize(660, 430)
        dialog.show()
        crop(dialog, "04_connection_dialog")
        dialog.tabs.setCurrentIndex(1)
        crop(dialog, "05_sources_dialog")
        dialog.close()
    except Exception as error:                       # pragma: no cover
        print(f"dialog capture failed: {error}", flush=True)
    QTimer.singleShot(500, step_panels)


def step_panels():
    """Close ups of the panels a form is built with."""
    panels = state["docks"]
    if "Widget Box" in panels:
        crop(panels["Widget Box"], "06_widget_box_only")
    if "Property Editor" in panels:
        select_object("districtGrid")
        show_property("dataSourceName")
        crop(panels["Property Editor"], "07_property_editor_only")
    QTimer.singleShot(500, finish)


def finish():
    print("designer capture done", flush=True)
    QApplication.instance().quit()
    # Designer keeps its event loop alive under the offscreen platform
    os._exit(0)


os.makedirs(SHOTS, exist_ok=True)
QTimer.singleShot(5000, step_layout)
