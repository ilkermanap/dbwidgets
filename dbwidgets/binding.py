"""
Wiring data sources to widgets that were laid out in Qt Designer.

A widget dropped on a form in Designer cannot be handed a
:class:`~dbwidgets.dataset.DataSource` object, so it names one instead: the
``dataSourceName`` property holds a logical name such as ``"district"``, and
:func:`bind` resolves those names once the application has built the real
sources.

The same names are what makes live data possible inside Designer. When the
Designer plugin has loaded a project it calls :func:`set_design_sources`, and
from then on setting ``dataSourceName`` on a widget binds it straight away,
so the form shows real rows while it is being designed.
"""

from PySide6.QtWidgets import QWidget

_design_sources = {}


def set_design_sources(sources):
    """Install the sources widgets bind to while Qt Designer is running.

    Called by the Designer plugin. An application never calls this: at run
    time the registry stays empty and nothing binds until :func:`bind` is.

    Parameters
    ----------
    sources : dict
        Logical name to :class:`~dbwidgets.dataset.DataSource`.

    """
    global _design_sources
    _design_sources = dict(sources or {})


def design_sources():
    """The sources installed for design time, empty at run time."""
    return _design_sources


def design_source(name):
    """The design time source called ``name``, or None."""
    if not name:
        return None
    return _design_sources.get(name)


def data_aware_widgets(root):
    """Every widget under ``root`` that names a data source."""
    found = []
    for widget in [root] + root.findChildren(QWidget):
        if hasattr(widget, "dataSourceName") or \
                hasattr(widget, "listSourceName"):
            found.append(widget)
    return found


def bind(root, sources, strict=True):
    """Wire every data aware widget under ``root`` to a named source.

    Call it once, right after ``setupUi``::

        self.setupUi(self)
        bind(self, {"city": self.city_source,
                    "district": self.district_source})

    Parameters
    ----------
    root : QWidget
        The form. Its children are walked recursively.

    sources : dict
        Logical name to :class:`~dbwidgets.dataset.DataSource`.

    strict : bool, optional
        Raise when a widget names a source that is not in ``sources``. Turn
        it off to bind a form a piece at a time.

    Returns
    -------
    list
        The widgets that were bound.

    """
    bound = []
    for widget in data_aware_widgets(root):
        touched = False

        list_name = getattr(widget, "listSourceName", "")
        if list_name:
            source = sources.get(list_name)
            if source is None:
                if strict:
                    raise KeyError(
                        f"{widget.objectName() or widget} asks for list "
                        f"source {list_name!r}, which was not supplied")
            else:
                widget.set_list_source(source)
                touched = True

        name = getattr(widget, "dataSourceName", "")
        if name:
            source = sources.get(name)
            if source is None:
                if strict:
                    raise KeyError(
                        f"{widget.objectName() or widget} asks for data "
                        f"source {name!r}, which was not supplied")
            elif hasattr(widget, "dataField"):
                widget.set_data_source(source, widget.dataField or None)
                touched = True
            else:
                widget.set_data_source(source)
                touched = True

        if touched:
            bound.append(widget)
    return bound


def ui_loader(loader=None):
    """A ``QUiLoader`` that knows every dbwidgets control.

    ``pyside6-uic`` drops properties it does not recognise, so the
    ``dataSourceName`` and ``dataField`` set in Designer never reach the
    generated Python. Loading the ``.ui`` at run time keeps them, because
    the real class is instantiated and Qt applies the properties through the
    meta object system::

        form = ui_loader().load("form.ui")
        bind(form, project.sources)

    Parameters
    ----------
    loader : QUiLoader, optional
        An existing loader to register the controls with.

    Returns
    -------
    QUiLoader
        The loader, with every control registered.

    """
    from PySide6.QtUiTools import QUiLoader

    from . import dbcontrols

    loader = loader or QUiLoader()
    for name in dbcontrols.DESIGNER_WIDGETS:
        loader.registerCustomWidget(getattr(dbcontrols, name))
    return loader
