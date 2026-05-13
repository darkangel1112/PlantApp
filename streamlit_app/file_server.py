"""
Helyi HTTP fájlszerver a PDF-ek böngészőn belüli megjelenítéséhez.

Miért kell? A modern böngészők biztonsági okokból blokkolják
a data:application/pdf;base64,... URL-eket iframe-ben.
Ezért indítunk egy minimális Python HTTP szervert a tükör mappára,
és az iframe src-je http://localhost:PORT/relative/path.pdf lesz.

A szerver daemon thread-en fut, az alkalmazással együtt leáll.
"""
import threading
import os
import socket
from http.server import HTTPServer, SimpleHTTPRequestHandler

_server: HTTPServer = None
_port: int = None
_root: str = None
_lock = threading.Lock()


def _find_free_port(start: int = 8502, end: int = 8600) -> int:
    for p in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("localhost", p))
                return p
            except OSError:
                continue
    return start


def start_file_server(root_dir: str) -> int:
    """Elindítja a fájlszervert (ha még nem fut). Visszaadja a portszámot."""
    global _server, _port, _root

    root_dir = os.path.abspath(root_dir)

    with _lock:
        # Ha már fut és ugyanarra a gyökérre → visszaadjuk a portot
        if _server is not None and _root == root_dir:
            return _port

        # Ha más root-ra fut → leállítjuk
        if _server is not None:
            try:
                _server.shutdown()
            except Exception:
                pass
            _server = None

        port = _find_free_port()

        class _SilentHandler(SimpleHTTPRequestHandler):
            """Néma handler – nem loggol a konzolra."""
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=root_dir, **kwargs)

            def log_message(self, fmt, *args):
                pass  # Csend

        srv = HTTPServer(("localhost", port), _SilentHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True, name="PDFFileServer")
        t.start()

        _server = srv
        _port = port
        _root = root_dir

    return port


def get_pdf_url(abs_file_path: str) -> str:
    """Visszaadja a PDF helyi HTTP URL-jét.
    A start_file_server()-t előtte meg kell hívni.
    """
    if _root is None or _port is None:
        return ""
    rel = os.path.relpath(abs_file_path, _root).replace("\\", "/")
    return f"http://localhost:{_port}/{rel}"


def is_running() -> bool:
    return _server is not None
