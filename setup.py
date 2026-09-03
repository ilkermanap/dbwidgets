import re

import setuptools

# The README points at files in the repository. Those links resolve on
# GitHub but not on the project page, so make them absolute for the package.
RAW = "https://raw.githubusercontent.com/ilkermanap/dbwidgets/master/"

with open("README.md", "r", encoding="utf-8") as fh:
        long_description = re.sub(r"(!\[[^\]]*\]\()(?!https?://)",
                                  r"\1" + RAW, fh.read())

setuptools.setup ( name = 'dbwidgets',
                   version = '0.1.0',
                   description = 'Database aware widgets for PySide6',
                   author = 'Ilker Manap',
                   author_email='ilkermanap@gmail.com',
                   long_description = long_description,
                   long_description_content_type="text/markdown",
                   url="https://github.com/ilkermanap/dbwidgets",
                   # PyPI rejects the old License :: classifiers, PEP 639
                   # replaced them with an SPDX expression
                   license="LGPL-3.0-or-later",
                   license_files=["LICENSE"],
                   packages=setuptools.find_packages(exclude=['tests',
                                                             'tests.*']),
                   python_requires='>=3.9',
                   install_requires=[
                           'PySide6',
                   ],
                   extras_require={
                           'postgresql': ['psycopg2-binary'],
                           'mysql': ['PyMySQL'],
                           'mariadb': ['PyMySQL'],
                           'test': ['pytest', 'pgserver', 'psycopg2-binary',
                                    'PyMySQL'],
                           'docs': ['sphinx', 'sphinx_rtd_theme', 'rst2pdf'],
                   },
                   classifiers=[
                           "Programming Language :: Python :: 3",
                           "Operating System :: OS Independent",
                           "Programming Language :: Python :: 3.9",
                           "Programming Language :: Python :: 3.10",
                           "Programming Language :: Python :: 3.11",
                           "Environment :: X11 Applications :: Qt",
                           "Topic :: Database :: Front-Ends",
                           "Topic :: Software Development :: "
                           "User Interfaces",
                           "Development Status :: 4 - Beta",
                   ],
                   
)

