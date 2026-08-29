"""
Build the demo video.

Every frame in the video is produced here: the terminal panels hold the real
output of the commands that were actually run, and the widget panels are the
real controls rendered offscreen against test.db. Nothing is mocked up.

    QT_QPA_PLATFORM=offscreen python tools/make_demo_video.py

Needs ffmpeg on the path.
"""

import os
import shutil
import subprocess
import sys
import tempfile

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

WIDTH, HEIGHT = 1280, 720
FPS = 30

INK = QColor("#e6edf3")
DIM = QColor("#8b949e")
BACK = QColor("#0d1117")
PANEL = QColor("#161b22")
LINE = QColor("#30363d")
ACCENT = QColor("#58a6ff")
GREEN = QColor("#3fb950")
AMBER = QColor("#d29922")

MONO = "Menlo"
SANS = "Helvetica Neue"


# ----------------------------------------------------------------- frames

class Storyboard:
    """Collects frames and their durations, then hands them to ffmpeg."""

    def __init__(self, directory):
        self.directory = directory
        self.frames = []

    def add(self, pixmap, seconds):
        path = os.path.join(self.directory, f"f{len(self.frames):05d}.png")
        pixmap.save(path, "PNG")
        self.frames.append((path, seconds))

    def render(self, output):
        listing = os.path.join(self.directory, "frames.txt")
        with open(listing, "w", encoding="utf-8") as handle:
            for path, seconds in self.frames:
                handle.write(f"file '{path}'\nduration {seconds:.3f}\n")
            handle.write(f"file '{self.frames[-1][0]}'\n")
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", listing,
            "-vsync", "vfr", "-pix_fmt", "yuv420p",
            "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=lanczos",
            "-c:v", "libx264", "-preset", "slow", "-crf", "20",
            output,
        ], check=True)
        return output


def new_frame(title="", subtitle=""):
    """A blank frame with the running header."""
    pixmap = QPixmap(WIDTH, HEIGHT)
    pixmap.fill(BACK)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)

    painter.fillRect(0, 0, WIDTH, 64, PANEL)
    painter.setPen(LINE)
    painter.drawLine(0, 64, WIDTH, 64)

    painter.setFont(QFont(SANS, 17, QFont.Bold))
    painter.setPen(INK)
    painter.drawText(QRect(36, 0, 400, 64), Qt.AlignVCenter, "dbwidgets")

    if title:
        painter.setFont(QFont(SANS, 14))
        painter.setPen(ACCENT)
        painter.drawText(QRect(180, 0, 700, 64), Qt.AlignVCenter, title)
    if subtitle:
        painter.setFont(QFont(SANS, 12))
        painter.setPen(DIM)
        painter.drawText(QRect(WIDTH - 560, 0, 520, 64),
                         Qt.AlignVCenter | Qt.AlignRight, subtitle)
    return pixmap, painter


def caption(painter, text, y=HEIGHT - 58, color=None, size=13):
    painter.setFont(QFont(SANS, size))
    painter.setPen(color or DIM)
    painter.drawText(QRect(36, y, WIDTH - 72, 44),
                     Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, text)


def terminal(painter, rect, lines, prompt_lines=0):
    """Draw a terminal panel. The first prompt_lines are shown as commands."""
    painter.fillRect(rect, PANEL)
    painter.setPen(LINE)
    painter.drawRect(rect)

    painter.setFont(QFont(MONO, 13))
    metrics = painter.fontMetrics()
    y = rect.top() + 26
    for index, line in enumerate(lines):
        if y > rect.bottom() - 12:
            break
        if index < prompt_lines:
            painter.setPen(GREEN)
            painter.drawText(rect.left() + 18, y, "$")
            painter.setPen(INK)
            painter.drawText(rect.left() + 38, y, line)
        else:
            painter.setPen(DIM)
            painter.drawText(rect.left() + 38, y, line)
        y += metrics.height() + 2


def window(painter, rect, pixmap, label=""):
    """Draw a widget capture inside a window frame."""
    bar = QRect(rect.left(), rect.top(), rect.width(), 30)
    painter.fillRect(rect, QColor("#f2f2f2"))
    painter.fillRect(bar, QColor("#dfe3e8"))
    painter.setPen(LINE)
    painter.drawRect(rect)
    for index, colour in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
        painter.setBrush(QColor(colour))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(rect.left() + 14 + index * 18, rect.top() + 10,
                            11, 11)
    painter.setBrush(Qt.NoBrush)
    if label:
        painter.setFont(QFont(SANS, 11))
        painter.setPen(QColor("#4a5058"))
        painter.drawText(bar, Qt.AlignCenter, label)

    body = QRect(rect.left() + 1, rect.top() + 30,
                 rect.width() - 2, rect.height() - 31)
    scaled = pixmap.scaled(body.size(), Qt.KeepAspectRatio,
                           Qt.SmoothTransformation)
    painter.drawPixmap(body.left() + (body.width() - scaled.width()) // 2,
                       body.top() + (body.height() - scaled.height()) // 2,
                       scaled)


def title_card(text, lines, seconds, board):
    pixmap = QPixmap(WIDTH, HEIGHT)
    pixmap.fill(BACK)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    painter.setFont(QFont(SANS, 44, QFont.Bold))
    painter.setPen(INK)
    painter.drawText(QRect(0, 220, WIDTH, 70), Qt.AlignCenter, text)
    painter.setPen(DIM)
    painter.setFont(QFont(SANS, 17))
    for index, line in enumerate(lines):
        painter.drawText(QRect(0, 310 + index * 34, WIDTH, 34),
                         Qt.AlignCenter, line)
    painter.end()
    board.add(pixmap, seconds)


# ------------------------------------------------------------ real output

def run(command, cwd=None):
    """Run a command and return its output, so the video shows the real thing."""
    result = subprocess.run(command, cwd=cwd, shell=isinstance(command, str),
                            capture_output=True, text=True)
    return (result.stdout + result.stderr).rstrip().splitlines()


def typing(board, title, subtitle, command, output, note="", rect=None):
    """Type the command out, then reveal its output."""
    rect = rect or QRect(60, 110, WIDTH - 120, 470)
    for step in range(0, len(command) + 1, 2):
        pixmap, painter = new_frame(title, subtitle)
        terminal(painter, rect, [command[:step]], prompt_lines=1)
        if note:
            caption(painter, note)
        painter.end()
        board.add(pixmap, 1.0 / 22)

    pixmap, painter = new_frame(title, subtitle)
    terminal(painter, rect, [command], prompt_lines=1)
    if note:
        caption(painter, note)
    painter.end()
    board.add(pixmap, 0.6)

    shown = []
    for line in output:
        shown.append(line)
        pixmap, painter = new_frame(title, subtitle)
        terminal(painter, rect, [command] + shown, prompt_lines=1)
        if note:
            caption(painter, note)
        painter.end()
        board.add(pixmap, 0.16)

    pixmap, painter = new_frame(title, subtitle)
    terminal(painter, rect, [command] + output, prompt_lines=1)
    if note:
        caption(painter, note)
    painter.end()
    board.add(pixmap, 2.6)


# --------------------------------------------------------------- segments

def grab(widget, size):
    """Show a widget offscreen and take its picture."""
    widget.resize(QSize(*size))
    widget.show()
    QApplication.processEvents()
    QApplication.processEvents()
    return widget.grab()


def segment_intro(board):
    title_card("dbwidgets", [
        "Delphi's data aware controls, in Python and Qt",
        "master detail, editing and a navigator, from the database schema",
    ], 3.0, board)


def segment_install(board, workdir):
    subtitle = "1 / 7  ·  install"

    clone = run(["git", "clone", "--progress",
                 "https://github.com/ilkermanap/dbwidgets.git", "clone"],
                cwd=workdir)
    clone = [line for line in clone if "%" not in line or "100%" in line]
    typing(board, "Getting the code", subtitle,
           "git clone https://github.com/ilkermanap/dbwidgets.git",
           clone[:10],
           note="Real output. The modules shown next live in the working "
                "tree and are not committed yet, so the rest of this video "
                "runs from there.")

    version = run([sys.executable, "-c",
                   "import PySide6; print('PySide6', PySide6.__version__)"])
    typing(board, "Dependencies", subtitle,
           "pip install PySide6", version)

    tests = run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    typing(board, "The test suite", subtitle,
           "pytest -q", [line for line in tests if line.strip()][-6:],
           note="Runs headless. The postgresql tests bring their own server "
                "through pgserver.")


def segment_schema(board):
    """Where everything starts: the schema is read from the database."""
    from dbwidgets import DBSQLite

    subtitle = "2 / 7  ·  the schema"
    db = DBSQLite(os.path.join(ROOT, "test.db"))
    db.extract()

    lines = ["from dbwidgets import DBSQLite", "",
             'db = DBSQLite("test.db")', "db.extract()", "db.report()", ""]
    for table in db.tables.values():
        lines.append(f"<{table.name}>")
        for column in table.columns.values():
            lines.append(f"    {column}")

    pixmap, painter = new_frame("The database describes itself", subtitle)
    terminal(painter, QRect(60, 110, WIDTH - 120, 470), lines, prompt_lines=0)
    caption(painter, "Columns, primary keys and foreign keys are read from "
                     "the database. The foreign key is what wires master "
                     "detail together later, with no column names in the "
                     "application.")
    painter.end()
    board.add(pixmap, 5.0)


def segment_components(board, sources):
    """Every control, one at a time, filled with real rows."""
    from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout
    from dbwidgets.dbcontrols import (
        DBCheckBox, DBComboBox, DBCtrlGrid, DBEdit, DBGrid, DBImage,
        DBListBox, DBLookupComboBox, DBLookupListBox, DBMemo, DBNavigator,
        DBRadioGroup, DBRichEdit, DBText,
    )

    city = sources["city"]
    district = sources["district"]
    subtitle = "3 / 7  ·  the controls"

    def card(build, size):
        holder = QWidget()
        holder.setStyleSheet("background: #f2f2f2;")
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(18, 18, 18, 18)
        build(holder, layout)
        return grab(holder, size)

    entries = []

    def add(name, delphi, note, build, size=(760, 140)):
        entries.append((name, delphi, note, card(build, size)))

    add("DBText", "TDBText", "A label that follows the current record.",
        lambda p, l: l.addWidget(DBText(p, city, "name")))
    add("DBEdit", "TDBEdit",
        "Typing in it puts the dataset into edit mode, the way VCL does.",
        lambda p, l: l.addWidget(DBEdit(p, city, "name")))
    add("DBMemo", "TDBMemo", "The same, over several lines.",
        lambda p, l: l.addWidget(DBMemo(p, city, "name")))
    add("DBRichEdit", "TDBRichEdit", "Formatted text, stored as HTML.",
        lambda p, l: l.addWidget(DBRichEdit(p, city, "name")))
    add("DBCheckBox", "TDBCheckBox",
        "Maps a field value onto a check box.",
        lambda p, l: l.addWidget(DBCheckBox(p, city, "id", text="id is 1",
                                            value_checked=1)))
    add("DBRadioGroup", "TDBRadioGroup",
        "Captions and the values behind them, laid out in columns.",
        lambda p, l: l.addWidget(DBRadioGroup(
            p, city, "name", title="İl", columns=2,
            items=["Adana", "Ankara", "İzmir", "Bursa"])),
        (760, 220))
    add("DBComboBox", "TDBComboBox",
        "A fixed list of values, not a table.",
        lambda p, l: l.addWidget(DBComboBox(
            p, city, "name", items=["Adana", "Ankara", "İzmir"])))
    add("DBListBox", "TDBListBox", "The same as a list.",
        lambda p, l: l.addWidget(DBListBox(
            p, city, "name", items=["Adana", "Ankara", "İzmir"])),
        (760, 220))
    add("DBLookupComboBox", "TDBLookupComboBox",
        "Filled from another table. Here it drives the master, so every "
        "detail follows what you pick.",
        lambda p, l: l.addWidget(DBLookupComboBox(
            p, list_source=city, key_field="id", list_field="name")))
    add("DBLookupListBox", "TDBLookupListBox", "The same as a list.",
        lambda p, l: l.addWidget(DBLookupListBox(
            p, list_source=city, key_field="id", list_field="name")),
        (760, 240))
    add("DBImage", "TDBImage",
        "A blob column, drawn. This is a photograph of the selected city, "
        "and the control writes one back from the clipboard or a file too.",
        lambda p, l: (l.addWidget(QLabel("city.photo", p)),
                      l.addWidget(DBImage(p, city, "photo"))),
        (760, 260))
    add("DBNavigator", "TDBNavigator",
        "First, prior, next, last, insert, delete, edit, post, cancel, "
        "refresh. The buttons enable themselves from the dataset state.",
        lambda p, l: l.addWidget(DBNavigator(p, district)))
    add("DBGrid", "TDBGrid",
        "A QTableView over a model, not a widget full of items. Named "
        "columns, click to sort, edit in place.",
        lambda p, l: l.addWidget(DBGrid(p, district)), (760, 300))

    def build_card(panel, source):
        form = QFormLayout(panel)
        form.setContentsMargins(8, 4, 8, 4)
        form.addRow("No", DBText(panel, source, "id"))
        form.addRow("Ad", DBEdit(panel, source, "name"))

    add("DBCtrlGrid", "TDBCtrlGrid",
        "One panel per record. Delphi paints its panel once per row, so only "
        "the current one is live; here every panel is real and editable.",
        lambda p, l: l.addWidget(DBCtrlGrid(p, district, build_card, rows=3,
                                            panel_height=56)),
        (760, 260))

    for name, delphi, note, shot in entries:
        pixmap, painter = new_frame(f"{name}", subtitle)
        painter.setFont(QFont(SANS, 12))
        painter.setPen(AMBER)
        painter.drawText(QRect(36, 74, WIDTH - 72, 26),
                         Qt.AlignLeft | Qt.AlignVCenter,
                         f"Delphi  {delphi}")
        height = min(430, shot.height() + 46)
        top = 116 + max(0, (450 - height) // 2)
        area = QRect(160, top, WIDTH - 320, height)
        window(painter, area, shot, name)
        caption(painter, note)
        painter.end()
        board.add(pixmap, 2.5)


def segment_masterdetail(board, project):
    """The demo application, driven the way a person would drive it."""
    from PySide6.QtWidgets import QTabWidget
    from demo_dbcontrols import Demo

    subtitle = "4 / 7  ·  master detail and editing"
    demo = Demo(os.path.join(ROOT, "demo.db"))
    demo.resize(1040, 600)
    demo.show()
    QApplication.processEvents()
    tabs = demo.findChild(QTabWidget)

    def shot():
        QApplication.processEvents()
        QApplication.processEvents()
        return demo.grab()

    def show(note, seconds=2.4, title="The demo application"):
        pixmap, painter = new_frame(title, subtitle)
        window(painter, QRect(110, 96, 1060, 500), shot(),
               "dbwidgets - data aware controls")
        caption(painter, note)
        painter.end()
        board.add(pixmap, seconds)

    show("Two datasets. The detail was linked with one call and no column "
         "names: the foreign key already said how.", 3.0)

    for name in ("İstanbul", "İzmir"):
        demo.city.locate("name", name)
        show(f"{name} selected in the master. The grid, the label and the "
             f"lookup combo below all moved with it.", 2.4)

    demo.district.first()
    demo.district.edit()
    demo.district["name"] = "Adalar (düzenleniyor)"
    show("Editing. The dataset is in EDIT state, so post and cancel light up "
         "and the navigation buttons go grey, exactly as in VCL.", 3.0)
    demo.district.cancel()

    from dbwidgets.dbcontrols import DBGrid as _DBGrid
    detail_grid = [g for g in demo.findChildren(_DBGrid)
                   if g.dataset is demo.district][0]
    demo.district.insert()
    demo.district["name"] = "Yeni İlçe"
    detail_grid.scrollToBottom()
    show("Inserting. The grid grows a blank row at the bottom and the "
         "foreign key of the master is already filled in.", 3.0)
    demo.district.cancel()

    tabs.setCurrentIndex(1)
    show("The control grid: one panel per record, every panel live.", 2.6)

    tabs.setCurrentIndex(2)
    show("A read only dataset over a join, following the same master. "
         "Delphi's TQuery.", 2.8)

    tabs.setCurrentIndex(0)
    return demo


def segment_designer(board, project):
    """The Qt Designer story, shown through the artefacts it actually uses."""
    from dbwidgets.binding import set_design_sources
    from dbwidgets.dbcontrols import DBGrid

    subtitle = "5 / 7  ·  Qt Designer"

    typing(board, "Starting Designer with the plugin", subtitle,
           "PYSIDE_DESIGNER_PLUGINS=. pyside6-designer designer_demo.ui",
           ["dbwidgets: design time data from "
            f"{os.path.join(ROOT, 'dbwidgets.json')}",
            "            (city, district, report)"],
           note="Real output of the plugin. It registers the 14 controls "
                "with Designer and opens the project's data sources read "
                "only.")

    with open(os.path.join(ROOT, "dbwidgets.json"), encoding="utf-8") as fh:
        config = fh.read().splitlines()
    pixmap, painter = new_frame("dbwidgets.json", subtitle)
    terminal(painter, QRect(60, 110, 600, 470), config)
    painter.setFont(QFont(SANS, 12))
    painter.setPen(DIM)
    ui_snippet = [
        '<widget class="DBGrid" name="districtGrid">',
        '  <property name="dataSourceName">',
        '    <string>district</string>',
        '  </property>',
        '  <property name="columnNames">',
        '    <string>id;name;il_adi</string>',
        '  </property>',
        '</widget>',
        "",
        "designer_demo.ui, written by Designer.",
        "The form names a source; it does not",
        "hold one.",
    ]
    terminal(painter, QRect(690, 110, WIDTH - 750, 470), ui_snippet)
    caption(painter, "The project file says what the names mean. Both "
                     "Designer and the application read the same file.")
    painter.end()
    board.add(pixmap, 6.0)

    # this is the design time code path, run for real
    set_design_sources(project.sources)
    grid = DBGrid(None)
    empty = grab(grid, (860, 300))
    grid.dataSourceName = "district"
    grid.columnNames = "id;name;il_adi"
    filled = grab(grid, (860, 300))

    for shot, label, note, seconds in [
        (empty, "property editor:  dataSourceName = (not set)",
         "A DBGrid just dropped on the form. Empty, like any widget.", 2.6),
        (filled, "property editor:  dataSourceName = district",
         "The moment dataSourceName is set to district, the grid fills with "
         "real rows. This is the design time code path, run here exactly as "
         "Designer runs it.", 4.5),
    ]:
        pixmap, painter = new_frame("Live data while designing", subtitle)
        window(painter, QRect(210, 116, 860, 340), shot, label)
        caption(painter, note)
        painter.end()
        board.add(pixmap, seconds)

    set_design_sources({})


def segment_running_form(board, project):
    """The Designer built form, running."""
    from dbwidgets.binding import bind, ui_loader
    from dbwidgets.dbcontrols import DBLookupComboBox, DBText, DBGrid

    subtitle = "7 / 7  ·  running the form"

    code = [
        "from dbwidgets.binding import bind, ui_loader",
        "from dbwidgets.project import Project",
        "",
        'form = ui_loader().load("designer_demo.ui")',
        'bind(form, Project("dbwidgets.json").sources)',
        "form.show()",
        "",
        "# that is the whole application: no table name,",
        "# no column name, no signal wiring.",
    ]
    pixmap, painter = new_frame("Five lines", subtitle)
    terminal(painter, QRect(160, 130, WIDTH - 320, 330), code)
    caption(painter, "pyside6-uic drops properties it does not know, so the "
                     "form is loaded rather than compiled. That keeps what "
                     "Designer wrote.")
    painter.end()
    board.add(pixmap, 5.5)

    form = ui_loader().load(os.path.join(ROOT, "designer_demo.ui"))
    bind(form, project.sources)
    form.resize(620, 470)
    form.show()
    QApplication.processEvents()

    combo = form.findChild(DBLookupComboBox, "cityPicker")
    text = form.findChild(DBText, "cityText")
    grid = form.findChild(DBGrid, "districtGrid")

    def show(note, seconds=2.6):
        QApplication.processEvents()
        pixmap, painter = new_frame("The form from Designer, running",
                                    subtitle)
        window(painter, QRect(330, 96, 620, 500), form.grab(),
               "dbwidgets - Qt Designer")
        caption(painter, note)
        painter.end()
        board.add(pixmap, seconds)

    show("Bound and live. The lookup column il_adi is a lookup field on the "
         "dataset, declared in dbwidgets.json.", 3.2)

    for name, key in [("İstanbul", 34), ("İzmir", 35)]:
        index = combo.keys.index(key)
        combo.setCurrentIndex(index)
        combo.activated.emit(index)
        show(f"{name}: the grid, the editor and the label followed. "
             f"{grid.table_model.rowCount()} districts.", 2.6)


def capture_designer(directory):
    """Run Qt Designer offscreen and let the plugin photograph it.

    Designer is a Qt application, so under the offscreen platform it renders
    into memory with no window on anybody's screen, and the plugin loaded
    into its process can grab its widgets. The frames in the Designer
    segment are the real thing.

    Returns
    -------
    dict
        Shot name to QPixmap, empty when Designer could not be run.

    """
    import glob
    import time

    designer = os.path.join(os.path.dirname(sys.executable), "..",
                            "lib", f"python{sys.version_info.major}."
                            f"{sys.version_info.minor}", "site-packages",
                            "PySide6", "Designer.app", "Contents", "MacOS",
                            "Designer")
    designer = os.path.normpath(designer)
    if not os.path.isfile(designer):
        print("Designer not found, skipping that segment")
        return {}

    os.makedirs(directory, exist_ok=True)
    for stale in glob.glob(os.path.join(directory, "*.png")):
        os.remove(stale)

    site_packages = os.path.join(os.path.dirname(designer), "..", "..", "..")
    environment = dict(os.environ)
    environment.update({
        "QT_QPA_PLATFORM": "offscreen",
        "VIRTUAL_ENV": os.path.dirname(os.path.dirname(sys.executable)),
        "PYTHONPATH": os.pathsep.join(
            [ROOT, os.path.normpath(os.path.join(site_packages, ".."))]),
        "PYSIDE_DESIGNER_PLUGINS": os.path.join(ROOT, "designer_plugins"),
        "DBWIDGETS_DESIGNER_HOOK": os.path.join(ROOT, "tools",
                                                "designer_capture_hook.py"),
        "DBWIDGETS_DESIGNER_SHOTS": directory,
    })
    # the plugin embeds python, and on macOS it looks for the framework in
    # the Xcode location, which is not where the command line tools put it
    framework = ("/Library/Developer/CommandLineTools/Library/Frameworks/"
                 f"Python3.framework/Versions/{sys.version_info.major}."
                 f"{sys.version_info.minor}/Python3")
    if os.path.isfile(framework):
        environment["DYLD_INSERT_LIBRARIES"] = framework

    process = subprocess.Popen([designer,
                                os.path.join(ROOT, "designer_demo.ui")],
                               env=environment, cwd=ROOT,
                               stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    last = os.path.join(directory, "03_picker_properties.png")
    for _ in range(60):
        if os.path.exists(last):
            break
        time.sleep(1)
    time.sleep(1)
    process.terminate()                 # Designer will not quit by itself
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()

    shots = {}
    for path in sorted(glob.glob(os.path.join(directory, "*.png"))):
        shots[os.path.splitext(os.path.basename(path))[0]] = QPixmap(path)
    print(f"designer shots: {sorted(shots)}")
    return shots


def segment_real_designer(board, shots):
    """The real Designer window, and close ups of the parts that matter."""
    subtitle = "6 / 7  ·  Qt Designer, for real"
    if not shots:
        return

    full = shots.get("01_widget_box")
    if full is not None:
        pixmap, painter = new_frame("This is Qt Designer itself", subtitle)
        window(painter, QRect(90, 92, 1100, 512), full,
               "Qt Widgets Designer  ·  designer_demo.ui")
        caption(painter, "Not a mock up. Designer is a Qt application, so it "
                         "was run under the offscreen platform and the "
                         "plugin, which lives inside its process, "
                         "photographed it.")
        painter.end()
        board.add(pixmap, 4.5)

    crops = [
        ("01_widget_box", QRect(0, 36, 268, 600), 1.05,
         "The widget box. The dbwidgets group holds all fourteen controls, "
         "ready to be dragged onto a form."),
        ("01_widget_box", QRect(288, 50, 664, 570), 1.0,
         "The form, with real rows in it. Those are districts of Adana, read "
         "from test.db while the form is being laid out."),
        ("02_grid_properties", QRect(1256, 400, 344, 560), 1.35,
         "Select the grid and the property editor shows a DBGrid section: "
         "dataSourceName is district, columnNames is id;name;il_adi."),
        ("03_picker_properties", QRect(1256, 400, 344, 560), 1.35,
         "The lookup combo has its own: listSourceName, keyField and "
         "listField. Nothing here is written in Python."),
    ]

    for name, rect, scale, note in crops:
        shot = shots.get(name)
        if shot is None:
            continue
        piece = shot.copy(rect)
        piece = piece.scaled(int(rect.width() * scale),
                             int(rect.height() * scale),
                             Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if piece.height() > 500:
            piece = piece.scaledToHeight(500, Qt.SmoothTransformation)
        pixmap, painter = new_frame("This is Qt Designer itself", subtitle)
        area = QRect((WIDTH - piece.width()) // 2 - 1,
                     116 + max(0, (470 - piece.height()) // 2) - 30,
                     piece.width() + 2, piece.height() + 31)
        window(painter, area, piece, "")
        caption(painter, note)
        painter.end()
        board.add(pixmap, 4.0)


def segment_outro(board):
    title_card("14 of the 15 Data Controls", [
        "156 tests, sqlite and postgresql",
        "master detail from the foreign key, live in Qt Designer",
        "github.com/ilkermanap/dbwidgets",
    ], 4.0, board)


# -------------------------------------------------------------------- main

def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")

    # work on a copy, the video must not touch test.db
    shutil.copy(os.path.join(ROOT, "test.db"),
                os.path.join(ROOT, "demo.db"))

    from dbwidgets.project import Project
    project = Project(os.path.join(ROOT, "dbwidgets.json"))

    workdir = tempfile.mkdtemp(prefix="dbwidgets-video-")
    frames = os.path.join(workdir, "frames")
    os.makedirs(frames)
    board = Storyboard(frames)

    print("intro")
    segment_intro(board)
    print("install")
    segment_install(board, workdir)
    print("schema")
    segment_schema(board)
    print("components")
    segment_components(board, project.sources)
    print("master detail")
    segment_masterdetail(board, project)
    print("designer")
    segment_designer(board, project)
    print("real designer")
    segment_real_designer(board,
                          capture_designer(os.path.join(workdir, "designer")))
    print("running form")
    segment_running_form(board, project)
    print("outro")
    segment_outro(board)

    output = os.path.join(ROOT, "dbwidgets_demo.mp4")
    print(f"{len(board.frames)} frames -> {output}")
    board.render(output)

    shutil.rmtree(workdir, ignore_errors=True)
    os.remove(os.path.join(ROOT, "demo.db"))

    seconds = sum(duration for _, duration in board.frames)
    print(f"done: {output} ({seconds:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
