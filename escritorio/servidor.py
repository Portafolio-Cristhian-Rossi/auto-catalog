import logging
import threading

from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
from django.core.wsgi import get_wsgi_application


class Servidor:
    """Django en un hilo, en un puerto libre y solo para esta PC."""

    def __init__(self):
        self._http = None

    def iniciar(self):
        self._http = ThreadedWSGIServer(("127.0.0.1", 0), WSGIRequestHandler)
        self._http.set_app(StaticFilesHandler(get_wsgi_application()))
        # No registrar cada pedido (recién acá: armar la aplicación reconfigura el logging).
        logging.getLogger("django.server").setLevel(logging.ERROR)
        threading.Thread(target=self._http.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._http.server_port}/"

    def detener(self):
        if self._http:
            self._http.shutdown()
            self._http.server_close()
            self._http = None
