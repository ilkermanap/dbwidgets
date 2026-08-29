"""
Photograph Qt Designer for the documentation.

Runs Designer under the offscreen platform with examples/city_form.ui open
and a project pointing at a throwaway copy of test.db, so the pictures in the
walkthrough are the real thing and match the example the text uses.

    python tools/capture_designer_docs.py
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(ROOT, "docs", "source", "images")
WANTED = "07_property_editor_only.png"


def write_project(folder):
    """The project examples/city_form.ui expects."""
    shutil.copy(os.path.join(ROOT, "test.db"), os.path.join(folder, "test.db"))
    path = os.path.join(folder, "dbwidgets.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({
            "database": {"driver": "sqlite", "filename": "test.db"},
            "sources": {
                "city": {"table": "city", "order_by": '"name"'},
                "district": {
                    "table": "district", "master": "city",
                    "order_by": '"name"',
                    "lookups": [{
                        "name": "city_name", "key_field": "city_id",
                        "source": "city", "lookup_key_field": "id",
                        "result_field": "name",
                    }],
                },
            },
        }, handle, indent=2, ensure_ascii=False)
    return path


def designer_binary():
    path = os.path.join(os.path.dirname(sys.executable), "..", "lib",
                        f"python{sys.version_info.major}."
                        f"{sys.version_info.minor}", "site-packages",
                        "PySide6", "Designer.app", "Contents", "MacOS",
                        "Designer")
    return os.path.normpath(path)


def main():
    designer = designer_binary()
    if not os.path.isfile(designer):
        print("Designer not found")
        return 1

    os.makedirs(IMAGES, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="dbwidgets-docs-shots-")
    write_project(folder)

    environment = dict(os.environ)
    environment.update({
        "QT_QPA_PLATFORM": "offscreen",
        "VIRTUAL_ENV": os.path.dirname(os.path.dirname(sys.executable)),
        # Designer.app/Contents/MacOS -> site-packages is four levels up
        "PYTHONPATH": os.pathsep.join([ROOT, os.path.normpath(os.path.join(
            os.path.dirname(designer), "..", "..", "..", ".."))]),
        "PYSIDE_DESIGNER_PLUGINS": os.path.join(ROOT, "designer_plugins"),
        "DBWIDGETS_DESIGNER_HOOK": os.path.join(
            ROOT, "tools", "designer_capture_hook.py"),
        "DBWIDGETS_DESIGNER_SHOTS": IMAGES,
        "DBWIDGETS_PROJECT": os.path.join(folder, "dbwidgets.json"),
    })
    framework = ("/Library/Developer/CommandLineTools/Library/Frameworks/"
                 f"Python3.framework/Versions/{sys.version_info.major}."
                 f"{sys.version_info.minor}/Python3")
    if os.path.isfile(framework):
        environment["DYLD_INSERT_LIBRARIES"] = framework

    for stale in glob.glob(os.path.join(IMAGES, "*.png")):
        os.remove(stale)

    process = subprocess.Popen(
        [designer, os.path.join(ROOT, "examples", "city_form.ui")],
        env=environment, cwd=folder,
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    target = os.path.join(IMAGES, WANTED)
    for _ in range(90):
        if os.path.exists(target):
            break
        time.sleep(1)
    time.sleep(1)
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
    shutil.rmtree(folder, ignore_errors=True)

    # an intermediate step, not used by the documentation
    unused = os.path.join(IMAGES, "02_grid_properties.png")
    if os.path.exists(unused):
        os.remove(unused)

    shots = sorted(os.path.basename(p)
                   for p in glob.glob(os.path.join(IMAGES, "*.png")))
    print(f"{len(shots)} pictures in docs/source/images: {', '.join(shots)}")
    return 0 if shots else 1


if __name__ == "__main__":
    sys.exit(main())
