import http.cookiejar
import io
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from API.utils.WebRuntime import (
    Blueprint,
    HTTPException,
    Headers,
    Response,
    WebApplication,
    abort,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
    session,
    streaming_head_response,
)


def _loopback_v6_available():
    """Can this host actually bind ``::1``, not merely was Python built for it?

    ``socket.has_ipv6`` is a compile-time flag, so it stays True on hosts where
    IPv6 is disabled at runtime -- which is the normal state of a lot of CI
    containers and VMs. Asking the flag and then binding anyway turns a missing
    kernel feature into a test failure, so probe the bind itself instead.
    """
    if not socket.has_ipv6:
        return False
    try:
        probe = socket.socket(socket.AF_INET6)
    except OSError:
        return False
    try:
        probe.bind(("::1", 0))
    except OSError:
        return False
    finally:
        probe.close()
    return True


@contextmanager
def running_app(app, host="127.0.0.1"):
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    probe = socket.socket(family)
    probe.bind((host, 0))
    port = probe.getsockname()[1]
    probe.close()

    thread = threading.Thread(
        target=app.run,
        kwargs={"host": host, "port": port, "threaded": True},
        daemon=True,
    )
    thread.start()
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.02)
    else:
        raise AssertionError("WebRuntime did not bind its port")

    try:
        url_host = f"[{host}]" if ":" in host else host
        yield f"http://{url_host}:{port}"
    finally:
        app.shutdown()
        thread.join(timeout=5)
        if thread.is_alive():
            raise AssertionError("WebRuntime did not shut down")


def fetch(url, method="GET", data=None, headers=None, opener=None):
    encoded = data.encode("utf-8") if isinstance(data, str) else data
    req = urllib.request.Request(url, data=encoded, method=method, headers=headers or {})
    open_request = opener.open if opener is not None else urllib.request.urlopen
    try:
        with open_request(req, timeout=5) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(), dict(exc.headers)
        finally:
            exc.close()


class _StuckProcess:
    """Popen stand-in for an ffmpeg that ignores kill() and never exits."""

    def __init__(self):
        self.killed = False
        self.returncode = None
        self.stdout = io.BytesIO(b"")
        self.stderr = io.BytesIO(b"")

    def poll(self):
        return None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=timeout)


class _RecordingErrorManager:
    def __init__(self, reports):
        self._reports = reports

    def send_error_level(self, **kwargs):
        self._reports.append(kwargs)


class WebRuntimeTests(unittest.TestCase):
    def test_routes_forms_sessions_hooks_and_http_errors(self):
        app = WebApplication("runtime-test")
        bp = Blueprint("api", __name__)

        @bp.route("/echo/<int:item>", methods=["POST"])
        def echo(item):
            return jsonify({
                "item": item,
                "first": request.form.get("value"),
                "all": request.form.getlist("value"),
                "checked": "checked" in request.form,
            })

        @bp.route("/counter")
        def counter():
            session["count"] = session.get("count", 0) + 1
            return str(session["count"])

        @bp.route("/jump")
        def jump():
            return redirect("/counter")

        @bp.route("/missing")
        def missing():
            abort(404)

        @bp.route("/boom")
        def boom():
            raise RuntimeError("detonated")

        app.register_blueprint(bp)

        @app.after_request
        def mark(response):
            response.headers["X-Runtime"] = "owned"
            return response

        @app.errorhandler(Exception)
        def errors(exc):
            if isinstance(exc, HTTPException):
                return exc
            return Response(f"caught: {exc}", status=500, mimetype="text/plain")

        cookie_jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))

        with running_app(app) as base:
            status, body, headers = fetch(
                f"{base}/echo/7",
                method="POST",
                data="value=first&value=second&checked=on",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), {
                "item": 7,
                "first": "first",
                "all": ["first", "second"],
                "checked": True,
            })
            self.assertEqual(headers["X-Runtime"], "owned")

            self.assertEqual(fetch(f"{base}/counter", opener=opener)[1], b"1")
            self.assertEqual(fetch(f"{base}/counter", opener=opener)[1], b"2")
            self.assertEqual(fetch(f"{base}/jump", opener=opener)[1], b"3")

            status, _body, headers = fetch(f"{base}/echo/7")
            self.assertEqual(status, 405)
            self.assertIn("POST", headers["Allow"])

            status, body, headers = fetch(f"{base}/echo/7", method="OPTIONS")
            self.assertEqual(status, 204)
            self.assertEqual(body, b"")
            self.assertIn("POST", headers["Allow"])

            self.assertEqual(fetch(f"{base}/missing")[0], 404)
            status, body, _headers = fetch(f"{base}/boom")
            self.assertEqual(status, 500)
            self.assertEqual(body, b"caught: detonated")

    def test_request_body_limit_and_ipv6_binding(self):
        app = WebApplication("limit-test", max_request_body=4)

        @app.route("/body", methods=["POST"])
        def body():
            return "accepted"

        with running_app(app) as base:
            self.assertEqual(fetch(f"{base}/body", method="POST", data=b"12345")[0], 413)

        if _loopback_v6_available():
            ipv6_app = WebApplication("ipv6-test")

            @ipv6_app.route("/")
            def home():
                return "ipv6"

            with running_app(ipv6_app, host="::1") as base:
                self.assertEqual(fetch(base + "/")[1], b"ipv6")

    def test_static_files_ranges_and_traversal(self):
        app = WebApplication("file-test")
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            root = temp / "files"
            root.mkdir()
            sample = root / "sample.txt"
            sample.write_bytes(b"0123456789")
            os.utime(sample, (1700000000.1, 1700000000.1))
            (temp / "secret.txt").write_text("secret", encoding="utf-8")

            @app.route("/files/<path:filename>")
            def files(filename):
                return send_from_directory(root, filename, max_age=0)

            with running_app(app) as base:
                status, body, headers = fetch(f"{base}/files/sample.txt")
                self.assertEqual(status, 200)
                self.assertEqual(body, b"0123456789")
                self.assertEqual(headers["Accept-Ranges"], "bytes")
                self.assertEqual(headers["Content-Length"], "10")
                old_etag = headers["ETag"]
                old_last_modified = headers["Last-Modified"]
                for validator in ("*", f"W/{old_etag}", f'"other", {old_etag}'):
                    status, _body, _headers = fetch(
                        f"{base}/files/sample.txt",
                        headers={"If-None-Match": validator},
                    )
                    self.assertEqual(status, 304)

                status, body, headers = fetch(
                    f"{base}/files/sample.txt", headers={"Range": "bytes=2-5"}
                )
                self.assertEqual(status, 206)
                self.assertEqual(body, b"2345")
                self.assertEqual(headers["Content-Range"], "bytes 2-5/10")

                sample.write_bytes(b"abcdefghij")
                os.utime(sample, (1700000000.9, 1700000000.9))
                status, body, headers = fetch(
                    f"{base}/files/sample.txt",
                    headers={
                        "If-None-Match": old_etag,
                        "If-Modified-Since": old_last_modified,
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(body, b"abcdefghij")
                new_etag = headers["ETag"]

                status, body, _headers = fetch(
                    f"{base}/files/sample.txt",
                    headers={"Range": "bytes=2-5", "If-Range": old_etag},
                )
                self.assertEqual(status, 200)
                self.assertEqual(body, b"abcdefghij")

                status, body, headers = fetch(
                    f"{base}/files/sample.txt",
                    headers={"Range": "bytes=2-5", "If-Range": new_etag},
                )
                self.assertEqual(status, 206)
                self.assertEqual(body, b"cdef")
                self.assertEqual(headers["Content-Range"], "bytes 2-5/10")

                status, _body, _headers = fetch(f"{base}/files/%2e%2e/secret.txt")
                self.assertEqual(status, 404)

    def test_stream_disconnect_closes_generator(self):
        app = WebApplication("stream-test")
        closed = threading.Event()

        @app.route("/stream")
        def stream():
            def generate():
                try:
                    yield b"one"
                    while True:
                        time.sleep(0.02)
                        yield b"two"
                finally:
                    closed.set()

            return Response(generate(), mimetype="application/octet-stream")

        with running_app(app) as base:
            response = urllib.request.urlopen(f"{base}/stream", timeout=5)
            self.assertEqual(response.read(3), b"one")
            response.close()
            self.assertTrue(closed.wait(timeout=2))

    def test_head_on_stream_omits_length_but_keeps_it_on_buffered_routes(self):
        app = WebApplication("head-test")
        produced = threading.Event()

        @app.route("/live.ts")
        def live():
            if request.method == "HEAD":
                return streaming_head_response(
                    mimetype="video/mp2t", headers={"Cache-Control": "no-cache"}
                )

            def generate():
                produced.set()
                yield b"ts"

            return Response(generate(), mimetype="video/mp2t")

        @app.route("/plain")
        def plain():
            return "0123456789"

        with running_app(app) as base:
            status, body, headers = fetch(f"{base}/live.ts", method="HEAD")
            headers = {key.lower(): value for key, value in headers.items()}
            self.assertEqual(status, 200)
            self.assertEqual(body, b"")
            self.assertNotIn("content-length", headers)
            self.assertNotIn("transfer-encoding", headers)
            self.assertEqual(headers["content-type"], "video/mp2t")
            self.assertEqual(headers["cache-control"], "no-cache")
            self.assertFalse(produced.is_set(), "HEAD probe started the producer")

            # Ordinary HEAD semantics must not regress: same length as the GET.
            status, body, headers = fetch(f"{base}/plain", method="HEAD")
            headers = {key.lower(): value for key, value in headers.items()}
            self.assertEqual(status, 200)
            self.assertEqual(body, b"")
            self.assertEqual(headers["content-length"], "10")
            self.assertEqual(fetch(f"{base}/plain")[1], b"0123456789")

    def test_non_ascii_session_cookie_degrades_to_an_empty_session(self):
        app = WebApplication("cookie-test")

        @app.route("/counter")
        def counter():
            session["count"] = session.get("count", 0) + 1
            return str(session["count"])

        cookie_jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))

        with running_app(app) as base:
            # A signed cookie we issued still round-trips.
            self.assertEqual(fetch(f"{base}/counter", opener=opener)[1], b"1")
            self.assertEqual(fetch(f"{base}/counter", opener=opener)[1], b"2")

            for label, cookie in (
                ("non-ascii payload", "session=a\xe9b.BBBB"),
                ("non-ascii signature", "session=YWJj.BB\xe9B"),
                ("no separator", "session=\xe9"),
            ):
                with self.subTest(cookie=label):
                    status, body, _headers = fetch(
                        f"{base}/counter", headers={"Cookie": cookie}
                    )
                    self.assertEqual(status, 200)
                    self.assertEqual(body, b"1", "garbage cookie was not a fresh session")

    def test_ffmpeg_stream_close_survives_a_wait_that_times_out(self):
        from GUI.absolution.routes import watch

        process = _StuckProcess()
        reports = []
        original_manager = watch.get_error_manager
        watch.get_error_manager = lambda: _RecordingErrorManager(reports)
        try:
            stream = watch._FFmpegStream(process, "5", "http://127.0.0.1:8083/video/channel/5")
            stream.close()
            stream.close()  # close() stays idempotent
        finally:
            watch.get_error_manager = original_manager

        self.assertTrue(process.killed)
        self.assertEqual(len(reports), 1, "the stuck process was not reported once")
        self.assertEqual(reports[0]["operation"], "video_remux")

    def test_send_file_off_request_raises_the_runtime_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            sample = Path(temporary) / "sample.txt"
            sample.write_bytes(b"0123456789")

            with self.assertRaises(RuntimeError) as caught:
                send_file(sample)
            self.assertIn("No active web request context", str(caught.exception))

            with self.assertRaises(RuntimeError):
                send_from_directory(temporary, "sample.txt")

    def test_headers_add_strips_crlf_like_assignment(self):
        headers = Headers()
        headers.add("X-Injected\r\nEvil", "one\r\nSet-Cookie: pwned=1")
        headers["X-Set\nEvil"] = "two\r\nSet-Cookie: pwned=2"
        self.assertEqual(headers.items(), [
            ("X-InjectedEvil", "oneSet-Cookie: pwned=1"),
            ("X-SetEvil", "twoSet-Cookie: pwned=2"),
        ])


if __name__ == "__main__":
    unittest.main()
