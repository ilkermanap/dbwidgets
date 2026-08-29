import setuptools


with open("README.md", "r") as fh:
        long_description = fh.read()

setuptools.setup ( name = 'dbwidgets',
                   version = '0.0.1',
                   description = 'Database aware widgets for PySide6',
                   author = 'Ilker Manap',
                   author_email='ilkermanap@gmail.com',
                   long_description = long_description,
                   long_description_content_type="text/markdown",
                   url="https://github.com/ilkermanap/dbwidgets",
                   packages=setuptools.find_packages(),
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
                           "License :: OSI Approved :: GNU Lesser General Public License v3 or later (LGPLv3)",
                           "Operating System :: OS Independent",
                   ],
                   
)

