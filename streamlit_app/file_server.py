"""
Helyi HTTP fájlszerver a PDF-ek böngészőn belüli megjelenítéséhez.

Miért kell? A modern böngészők biztonsági okokból blokkolják
a data:application/pdf;base64,... URL-eket iframe-ben.
Ezért indítunk egy minimális Python HTTP szervert a tükör mappára,
és az iframe src-je http://localhost:PORT/relative/path.pdf lesz.

A szerver daemon thread-en fut, az alkalmazással együtt leáll.

Változások (2026-05-31):
  - get_pdf_url() kiszolgálja a system temp mappában lévő PDF-eket is
    (pl. pikepdf által összefűzött merged PDF), /tmp/ prefix alatt.
"""
import threading
import os
import socket
import tempfile
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import unquote

_server: HTTPServer = None
_port: int = None
_root: str = None
_lock = threading.Lock()

_TEMP_PREFIX = "/tmp/"   # URL prefix a temp fájlokhoz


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
        if _server is not None and _root == root_dir:
            return _port

        if _server is not None:
            try:
                _server.shutdown()
            except Exception:
                pass
            _server = None

        port = _find_free_port()
        temp_dir = tempfile.gettempdir()

        class _Handler(BaseHTTPRequestHandler):
            """Néma handler – kiszolgálja a mirror és a temp mappa PDF-jeit."""

            def do_GET(self):
                path = unquote(self.path.split("?")[0])  # URL-dekódolás + query string levágása

                if path.startswith(_TEMP_PREFIX):
                    # Temp mappa fájl
                    fname = path[len(_TEMP_PREFIX):]
                    abs_path = os.path.join(temp_dir, fname)
                else:
                    # Mirror mappa fájl
                    rel = path.lstrip("/")
                    abs_path = os.path.join(root_dir, rel)

                abs_path = os.path.normpath(abs_path)

                # Biztonsági ellenőrzés: csak a két engedélyezett gyökéren belül
                in_root = abs_path.startswith(os.path.normpath(root_dir))
                in_temp = abs_path.startswith(os.path.normpath(temp_dir))
                if not (in_root or in_temp):
                    self.send_error(403)
                    return

                if not os.path.isfile(abs_path):
                    self.send_error(404)
                    return

                try:
                    with open(abs_path, "rb") as f:
                        data = f.read()
                    # Content-Type meghatározása kiterjesztés alapján
                    ext = os.path.splitext(abs_path)[1].lower()
                    content_type = {
                        ".pdf":  "application/pdf",
                        ".html": "text/html; charset=utf-8",
                        ".htm":  "text/html; charset=utf-8",
                        ".css":  "text/css",
                        ".js":   "application/javascript",
                        ".png":  "image/png",
                        ".jpg":  "image/jpeg",
                        ".jpeg": "image/jpeg",
                        ".gif":  "image/gif",
                        ".svg":  "image/svg+xml",
                        ".ico":  "image/x-icon",
                    }.get(ext, "application/octet-stream")
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    self.wfile.write(data)
                except Exception:
                    self.send_error(500)

            def log_message(self, fmt, *args):
                pass  # Csend

        srv = HTTPServer(("localhost", port), _Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True, name="PDFFileServer")
        t.start()

        _server = srv
        _port = port
        _root = root_dir

    return port


def get_pdf_url(abs_file_path: str) -> str:
    """Visszaadja a PDF helyi HTTP URL-jét.
    Kezeli a mirror_dir alatti és a system temp mappában lévő fájlokat is.
    """
    if _root is None or _port is None:
        return ""

    abs_file_path = os.path.normpath(abs_file_path)
    temp_dir = os.path.normpath(tempfile.gettempdir())

    if abs_file_path.startswith(temp_dir):
        # Temp fájl → /tmp/<filename>
        fname = os.path.basename(abs_file_path)
        return f"http://localhost:{_port}{_TEMP_PREFIX}{fname}"
    else:
        # Mirror fájl → relatív útvonal
        rel = os.path.relpath(abs_file_path, _root).replace("\\", "/")
        return f"http://localhost:{_port}/{rel}"


def get_popup_url(abs_file_path: str) -> str:
    """Visszaadja egy HTML fájl (pl. popup.html) helyi HTTP URL-jét.
    A fájlnak a mirror_dir-en belül kell lennie.
    """
    if _root is None or _port is None:
        return ""

    abs_file_path = os.path.normpath(abs_file_path)
    if not abs_file_path.startswith(os.path.normpath(_root)):
        return ""

    rel = os.path.relpath(abs_file_path, _root).replace("\\", "/")
    return f"http://localhost:{_port}/{rel}"


def is_running() -> bool:
    return _server is not None
