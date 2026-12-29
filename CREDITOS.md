# Créditos

AutoCatalog está hecho con el trabajo de estos proyectos. El instalador los incluye con
sus licencias originales, dentro de `python\` y `python\Lib\site-packages\`.

| Proyecto | Para qué se usa | Licencia |
|---|---|---|
| [Python](https://www.python.org/) | el lenguaje | PSF-2.0 |
| [Django](https://www.djangoproject.com/) | la aplicación y los formularios | BSD-3-Clause |
| [PyMuPDF](https://pymupdf.readthedocs.io/) y [MuPDF](https://mupdf.com/), de Artifex | verificar el PDF y arreglar sus links | AGPL-3.0 |
| [Pillow](https://python-pillow.github.io/) | las fotos | MIT-CMU |
| [Playwright](https://playwright.dev/python/), de Microsoft | imprimir el catálogo a PDF | Apache-2.0 |
| [pywebview](https://pywebview.flowrl.com/) | la ventana | BSD-3-Clause |
| [Python.NET](https://pythonnet.github.io/) y clr_loader | conectar la ventana con Windows | MIT |

También viajan las dependencias de esos proyectos: asgiref, sqlparse, tzdata, greenlet,
typing_extensions, bottle, proxy_tools, cffi, pycparser y Node.js (dentro de
Playwright).

El instalador se arma con [Inno Setup](https://jrsoftware.org/isinfo.php), de Jordan
Russell y Martijn Laan.

Las marcas que aparecen como ejemplo (Shimano, SRAM) son de sus dueños y no tienen
relación con este proyecto.

AutoCatalog usa la licencia AGPL-3.0, la misma que PyMuPDF: quien lo distribuya
modificado, o lo ofrezca por una red, tiene que publicar su código.
