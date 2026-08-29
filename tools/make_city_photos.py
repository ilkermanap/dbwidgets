"""
Put a small photograph of every city into the demo database.

The pictures are the lead images of the Turkish Wikipedia articles for each
province. Only files hosted on Wikimedia Commons are taken, because Commons
accepts freely licensed work only; anything uploaded locally to a Wikipedia
is skipped rather than risk a non-free file. Every picture is cropped to the
same 4:3 shape and scaled to the same size, so the column stays small and
the DBImage example looks tidy.

Attribution for each file is written to CITY_PHOTO_CREDITS.md, which the
licences require.

    python tools/make_city_photos.py
    python tools/make_city_photos.py --size 200x150 --quality 80
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QColorSpace, QImage
from PySide6.QtWidgets import QApplication

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://tr.wikipedia.org/w/api.php"
AGENT = "dbwidgets-demo/1.0 (https://github.com/ilkermanap/dbwidgets)"
CREDITS = os.path.join(ROOT, "CITY_PHOTO_CREDITS.md")

# Commons only hosts freely licensed files; a local upload may be non-free
FREE_HOST = "/wikipedia/commons/"


#: Wikimedia asks unattended clients to keep well under a request a second.
PAUSE = 0.4


def fetch(url, binary=False, attempts=5):
    """Fetch a URL, backing off when Wikimedia asks us to slow down."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                payload = response.read()
            time.sleep(PAUSE)
            return payload if binary else json.loads(payload.decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503) or attempt == attempts - 1:
                raise
            wait = float(error.headers.get("Retry-After") or 0) or 2 ** attempt
            print(f"  slowing down for {wait:.0f}s")
            time.sleep(wait)
        except (urllib.error.URLError, OSError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)
    return None


def api(**parameters):
    parameters.setdefault("format", "json")
    parameters.setdefault("action", "query")
    return fetch(API + "?" + urllib.parse.urlencode(parameters))


def batched(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


#: Provinces whose article does not sit under the plain city name.
ALIASES = {"Hakkari": "Hakkâri"}

#: A lead image is sometimes a locator map or an emblem rather than a view
#: of the place. Those are rejected and a photograph is looked for instead.
NOT_A_PHOTO = ("map", "harita", "locator", "location", "flag", "bayrak",
               "coat_of_arms", "arma", "logo", "icon", "seal", "blank",
               "template", "symbol")

PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")


def looks_like_a_photo(filename):
    """True when a file name suggests a view rather than a diagram."""
    if not filename:
        return False
    lowered = filename.lower()
    if not lowered.endswith(PHOTO_SUFFIXES):
        return False
    return not any(word in lowered for word in NOT_A_PHOTO)


def article_photo(title, thumb):
    """First photograph used by an article, when its lead image is a map."""
    data = api(titles=title, prop="images", imlimit=60)
    pages = list(data.get("query", {}).get("pages", {}).values())
    if not pages:
        return None
    candidates = [name for name in
                  (strip_namespace(entry["title"])
                   for entry in pages[0].get("images", []))
                  if looks_like_a_photo(name)]
    for chunk in batched(candidates, 20):
        info = api(titles="|".join(f"File:{name}" for name in chunk),
                   prop="imageinfo", iiprop="url", iiurlwidth=thumb)
        for page in info.get("query", {}).get("pages", {}).values():
            first = (page.get("imageinfo") or [{}])[0]
            url = first.get("thumburl") or first.get("url")
            if url and FREE_HOST in url:
                return url, strip_namespace(page.get("title", ""))
    return None


def lead_images(titles, thumb):
    """Lead image of each article, as {title: (thumbnail url, file name)}."""
    found = {}
    for chunk in batched(titles, 40):
        data = api(titles="|".join(chunk), prop="pageimages",
                   pithumbsize=thumb, pilicense="free")
        for page in data.get("query", {}).get("pages", {}).values():
            thumbnail = page.get("thumbnail") or {}
            source = thumbnail.get("source")
            if source and FREE_HOST in source:
                found[page["title"]] = (source, page.get("pageimage"))
    return found


def page_images(names, thumb):
    """Lead image for every city, trying the alternative article titles.

    A few provinces do not sit under the plain city name: Hakkari's article
    is spelled Hakkâri, and Ordu and Tokat are disambiguated because the
    words mean something else.

    """
    found = {}
    pending = list(names)

    for build in (lambda name: name,
                  lambda name: ALIASES.get(name),
                  lambda name: f"{name} (il)"):
        if not pending:
            break
        wanted = {}
        for name in pending:
            title = build(name)
            if title:
                wanted[title] = name
        if not wanted:
            continue
        for title, entry in lead_images(list(wanted), thumb).items():
            url, filename = entry
            if not looks_like_a_photo(filename):
                replacement = article_photo(title, thumb)
                if replacement is None:
                    print(f"  {wanted[title]}: lead image is {filename}, "
                          f"no photograph found on the page")
                    continue
                print(f"  {wanted[title]}: {filename} is not a photograph, "
                      f"used {replacement[1]} instead")
                entry = replacement
            found[wanted[title]] = entry
        pending = [name for name in pending if name not in found]

    return found


def file_key(name):
    """A stable key for a file name.

    ``pageimages`` returns names with underscores while ``imageinfo``
    returns them with spaces, so one form has to be settled on before the
    two can be matched up.

    """
    return strip_namespace(name or "").replace("_", " ").strip()


def strip_namespace(title):
    """Drop the namespace from a title.

    The Turkish Wikipedia calls the file namespace ``Dosya:``, not ``File:``,
    so the prefix cannot be assumed to be five characters long.

    """
    return title.split(":", 1)[1] if ":" in title else title


def strip_html(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def credits_for(filenames):
    """Author and licence of each file, for the attribution list."""
    details = {}
    for chunk in batched(filenames, 40):
        data = api(titles="|".join(f"File:{name}" for name in chunk),
                   prop="imageinfo", iiprop="extmetadata|url")
        for page in data.get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            details[file_key(page.get("title", ""))] = {
                "artist": strip_html(meta.get("Artist", {}).get("value")),
                "licence": strip_html(
                    meta.get("LicenseShortName", {}).get("value")) or "see page",
                "page": info.get("descriptionurl", ""),
            }
    return details


def square_off(data, width, height, quality):
    """Crop to the wanted shape, scale to the wanted size, encode as JPEG."""
    image = QImage()
    if not image.loadFromData(data):
        return None
    wanted = width / height
    have = image.width() / image.height()
    if have > wanted:                       # too wide, trim the sides
        keep = int(image.height() * wanted)
        image = image.copy((image.width() - keep) // 2, 0, keep,
                           image.height())
    else:                                   # too tall, trim top and bottom
        keep = int(image.width() / wanted)
        image = image.copy(0, (image.height() - keep) // 3, image.width(),
                           keep)
    image = image.scaled(width, height, Qt.IgnoreAspectRatio,
                         Qt.SmoothTransformation)
    # a colour profile carried over from the original can be several times
    # the size of the picture itself at this scale
    image.setColorSpace(QColorSpace())
    image = image.convertToFormat(QImage.Format_RGB888)
    buffer = QBuffer()
    buffer.open(QBuffer.WriteOnly)
    image.save(buffer, "JPEG", quality)
    return bytes(buffer.data())


def rebuild_column(connection):
    """Replace the old stamp column with photo, keeping id and name."""
    cursor = connection.cursor()
    columns = [row[1] for row in cursor.execute("pragma table_info('city')")]
    if columns == ["id", "name", "photo"]:
        return
    cursor.execute("pragma foreign_keys=off")
    cursor.execute("""create table city_new (
                          id INTEGER NOT NULL,
                          name VARCHAR,
                          photo BLOB,
                          PRIMARY KEY (id))""")
    cursor.execute("insert into city_new (id, name) select id, name from city")
    cursor.execute("drop table city")
    cursor.execute("alter table city_new rename to city")
    connection.commit()
    cursor.execute("pragma foreign_keys=on")
    print("city.photo ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=os.path.join(ROOT, "test.db"))
    parser.add_argument("--size", default="160x120",
                        help="the size every picture is reduced to")
    parser.add_argument("--quality", type=int, default=72)
    parser.add_argument("--out", default=None,
                        help="also write the pictures to this folder")
    options = parser.parse_args()

    width, height = (int(part) for part in options.size.lower().split("x"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])

    connection = sqlite3.connect(options.database)
    rebuild_column(connection)
    cursor = connection.cursor()
    cities = cursor.execute("select id, name from city order by name").fetchall()
    names = [name for _, name in cities]

    print(f"asking Wikipedia for {len(names)} lead images...")
    images = page_images(names, max(width, height) * 3)
    missing = [name for name in names if name not in images]
    if missing:
        print(f"no free lead image for: {', '.join(missing)}")

    attribution = credits_for(
        sorted({filename for _, filename in images.values() if filename}))

    if options.out:
        os.makedirs(options.out, exist_ok=True)

    written, lines = 0, []
    for city_id, name in cities:
        entry = images.get(name)
        if entry is None:
            continue
        url, filename = entry
        try:
            data = square_off(fetch(url, binary=True), width, height,
                              options.quality)
        except Exception as error:
            print(f"{name}: {error}")
            continue
        if data is None:
            print(f"{name}: could not read the picture")
            continue
        cursor.execute("update city set photo = ? where id = ?",
                       (sqlite3.Binary(data), city_id))
        if options.out:
            with open(os.path.join(options.out, f"{name}.jpg"), "wb") as out:
                out.write(data)
        credit = attribution.get(file_key(filename), {})
        lines.append(f"| {name} | {filename} | {credit.get('artist', '')} | "
                     f"{credit.get('licence', '')} | {credit.get('page', '')} |")
        written += 1

    connection.commit()
    total = cursor.execute(
        "select sum(length(photo)) from city").fetchone()[0] or 0
    connection.close()

    with open(CREDITS, "w", encoding="utf-8") as handle:
        handle.write(
            "# City photograph credits\n\n"
            "The pictures in `city.photo` of `test.db` are the lead images "
            "of the Turkish Wikipedia articles for each province, taken from "
            "Wikimedia Commons and reduced to "
            f"{width}x{height}. Each one is listed here with its author and "
            "licence, as those licences require. Follow the file link for "
            "the full licence text.\n\n"
            "| City | File | Author | Licence | Source |\n"
            "|---|---|---|---|---|\n")
        handle.write("\n".join(lines) + "\n")

    print(f"{written} photographs written, {total / 1024:.0f} KiB of blobs")
    print(f"credits: {CREDITS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
