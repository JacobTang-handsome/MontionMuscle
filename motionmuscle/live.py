"""Read-only loopback preview for synthetic or off-body BLE capture."""

from collections import deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock, Thread


class LiveWaveform:
    def __init__(self):
        self._rows = deque(maxlen=1000)
        self._lock = Lock()
        self._source = None

    def extend(self, samples, source):
        with self._lock:
            self._source = source
            self._rows.extend((sample.timestamp_us, sample.adc_code) for sample in samples)

    def response(self):
        with self._lock:
            return json.dumps({"source": self._source, "samples": list(self._rows)}).encode()


@contextmanager
def serve_live(waveform, port):
    page = Path(__file__).with_name("live.html").read_bytes()

    class PreviewHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body, mime = page, "text/html; charset=utf-8"
            elif self.path == "/waveform":
                body, mime = waveform.response(), "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", port), PreviewHandler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        worker.start()
        try:
            print(f"Live bench waveform: http://127.0.0.1:{server.server_port}", flush=True)
            yield
        finally:
            server.shutdown()
            worker.join()
