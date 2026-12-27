"""
WebRuntime - the small HTTP surface CommercialBreaker actually uses.

The project does not need a general-purpose web framework.  This module owns
its route dispatch, request contexts, signed session cookie, static files, and
threaded streaming server using only the Python standard library.  The public
API deliberately resembles the former Flask surface so route modules stay
focused on application behavior rather than transport plumbing.
"""

from __future__ import annotations

import base64
import binascii
import contextvars
import hashlib
import hmac
import html
import json
import mimetypes
import os
import re
import secrets
import socket
import stat as stat_module
import threading
import traceback
from collections.abc import Iterable, Iterator, MutableMapping
from dataclasses import dataclass
from email.utils import formatdate, parsedate_to_datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qsl, unquote, urlsplit


class HTTPException(Exception):
    """An HTTP response represented as an exception during route dispatch."""

    def __init__(self, status: int, description: Optional[str] = None,
                 headers: Optional[dict[str, str]] = None):
        self.status = int(status)
        try:
            phrase = HTTPStatus(self.status).phrase
        except ValueError:
            phrase = "HTTP Error"
        self.description = description or phrase
        self.headers = headers or {}
        super().__init__(f"{self.status} {self.description}")


class Headers(MutableMapping[str, str]):
    """Case-insensitive, insertion-ordered HTTP header mapping."""

    def __init__(self, initial: Optional[Any] = None):
        self._entries: list[tuple[str, str]] = []
        if initial:
            items = initial.items() if hasattr(initial, "items") else initial
            for key, value in items:
                self[key] = str(value)

    def _index(self, key: str) -> Optional[int]:
        lowered = key.lower()
        for index, (name, _value) in enumerate(self._entries):
            if name.lower() == lowered:
                return index
        return None

    def __getitem__(self, key: str) -> str:
        index = self._index(key)
        if index is None:
            raise KeyError(key)
        return self._entries[index][1]

    @staticmethod
    def _sanitize(value: Any) -> str:
        # CR/LF in a header name or value would let a caller forge extra headers
        # or a response body, so every write path scrubs them - never just one.
        return str(value).replace("\r", "").replace("\n", "")

    def __setitem__(self, key: str, value: str) -> None:
        clean_key = self._sanitize(key)
        clean_value = self._sanitize(value)
        index = self._index(clean_key)
        if index is None:
            self._entries.append((clean_key, clean_value))
        else:
            original_name = self._entries[index][0]
            self._entries[index] = (original_name, clean_value)

    def add(self, key: str, value: str) -> None:
        self._entries.append((self._sanitize(key), self._sanitize(value)))

    def __delitem__(self, key: str) -> None:
        index = self._index(key)
        if index is None:
            raise KeyError(key)
        del self._entries[index]

    def __iter__(self):
        return (name for name, _value in self._entries)

    def __len__(self) -> int:
        return len(self._entries)

    def items(self):
        return list(self._entries)

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        try:
            return self[key]
        except KeyError:
            return default


class MultiDict:
    """Small duplicate-preserving query/form mapping."""

    def __init__(self, pairs: Optional[Iterable[tuple[str, str]]] = None):
        self._pairs = list(pairs or ())

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        for candidate, value in self._pairs:
            if candidate == key:
                return value
        return default

    def getlist(self, key: str) -> list[str]:
        return [value for candidate, value in self._pairs if candidate == key]

    def __contains__(self, key: object) -> bool:
        return any(candidate == key for candidate, _value in self._pairs)

    def items(self):
        seen = set()
        for key, value in self._pairs:
            if key not in seen:
                seen.add(key)
                yield key, value


class Session(dict):
    """Dictionary that records whether request handling changed it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.modified = False

    def __setitem__(self, key, value):
        if self.get(key, object()) != value:
            self.modified = True
        super().__setitem__(key, value)

    def __delitem__(self, key):
        self.modified = True
        super().__delitem__(key)

    def clear(self):
        if self:
            self.modified = True
        super().clear()

    def pop(self, key, *args):
        if key in self:
            self.modified = True
        return super().pop(key, *args)

    def popitem(self):
        self.modified = True
        return super().popitem()

    def setdefault(self, key, default=None):
        if key not in self:
            self.modified = True
        return super().setdefault(key, default)

    def update(self, *args, **kwargs):
        incoming = dict(*args, **kwargs)
        if any(self.get(key, object()) != value for key, value in incoming.items()):
            self.modified = True
        super().update(incoming)


@dataclass
class Request:
    method: str
    path: str
    headers: Headers
    args: MultiDict
    body: bytes
    remote_addr: str

    def __post_init__(self):
        self._form: Optional[MultiDict] = None
        self._json: Any = _UNSET

    @property
    def referrer(self) -> Optional[str]:
        return self.headers.get("Referer")

    @property
    def form(self) -> MultiDict:
        if self._form is None:
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type == "application/x-www-form-urlencoded":
                charset = _content_charset(self.headers.get("Content-Type"))
                text = self.body.decode(charset, errors="replace")
                self._form = MultiDict(parse_qsl(text, keep_blank_values=True))
            else:
                self._form = MultiDict()
        return self._form

    def get_json(self) -> Any:
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json" and not content_type.endswith("+json"):
            raise HTTPException(415, "Request body is not JSON")
        if self._json is _UNSET:
            try:
                charset = _content_charset(self.headers.get("Content-Type"))
                self._json = json.loads(self.body.decode(charset))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise HTTPException(400, f"Malformed JSON: {exc}") from exc
        return self._json


_UNSET = object()
_request_context: contextvars.ContextVar[Request] = contextvars.ContextVar("web_request")
_session_context: contextvars.ContextVar[Session] = contextvars.ContextVar("web_session")


def _context_value(variable: contextvars.ContextVar):
    """Read a request-scoped ContextVar, reporting absence in this module's terms.

    Every request-dependent entry point routes its lookup through here so that
    calling one off-request always raises the same RuntimeError, rather than a
    bare LookupError from whichever call site happened to touch the ContextVar.
    """
    try:
        return variable.get()
    except LookupError as exc:
        raise RuntimeError("No active web request context") from exc


class _ContextProxy:
    def __init__(self, variable: contextvars.ContextVar):
        object.__setattr__(self, "_variable", variable)

    def _value(self):
        return _context_value(object.__getattribute__(self, "_variable"))

    def __getattr__(self, name):
        return getattr(self._value(), name)

    def __setattr__(self, name, value):
        setattr(self._value(), name, value)

    def __getitem__(self, key):
        return self._value()[key]

    def __setitem__(self, key, value):
        self._value()[key] = value

    def __delitem__(self, key):
        del self._value()[key]

    def __contains__(self, key):
        return key in self._value()

    def __iter__(self):
        return iter(self._value())

    def __len__(self):
        return len(self._value())

    def get(self, key, default=None):
        return self._value().get(key, default)

    def getlist(self, key):
        return self._value().getlist(key)


request = _ContextProxy(_request_context)
session = _ContextProxy(_session_context)


class Response:
    """HTTP response supporting buffered and streamed bodies."""

    def __init__(self, body: Any = b"", status: int = 200,
                 mimetype: Optional[str] = None,
                 headers: Optional[dict[str, str]] = None):
        self.body = b"" if body is None else body
        self.status = int(status)
        self.headers = Headers(headers)
        if mimetype:
            self.mimetype = mimetype
        elif "Content-Type" not in self.headers and isinstance(self.body, str):
            self.mimetype = "text/html"

    @property
    def mimetype(self) -> Optional[str]:
        value = self.headers.get("Content-Type")
        return value.split(";", 1)[0].strip() if value else None

    @mimetype.setter
    def mimetype(self, value: str) -> None:
        if value.startswith("text/") or value in ("application/json", "application/xml"):
            self.headers["Content-Type"] = f"{value}; charset=utf-8"
        else:
            self.headers["Content-Type"] = value

    @property
    def is_streamed(self) -> bool:
        return not isinstance(self.body, (str, bytes, bytearray, memoryview))


class _FileBody:
    def __init__(self, file_handle, offset: int, length: int,
                 chunk_size: int = 64 * 1024):
        self._file = file_handle
        self.offset = offset
        self.length = length
        self.chunk_size = chunk_size

    def __iter__(self) -> Iterator[bytes]:
        self._file.seek(self.offset)
        remaining = self.length
        try:
            while remaining > 0:
                chunk = self._file.read(min(self.chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk
        finally:
            self.close()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None


@dataclass(frozen=True)
class _Route:
    rule: str
    methods: frozenset[str]
    handler: Callable
    regex: re.Pattern
    converters: dict[str, Callable[[str], Any]]


class Blueprint:
    """Route collection registered onto a WebApplication."""

    def __init__(self, name: str, import_name: str):
        self.name = name
        self.import_name = import_name
        self._routes: list[tuple[str, frozenset[str], Callable]] = []

    def route(self, rule: str, methods: Optional[list[str]] = None):
        allowed = frozenset(method.upper() for method in (methods or ["GET"]))

        def decorator(func: Callable):
            self._routes.append((rule, allowed, func))
            return func

        return decorator


class WebApplication:
    """Decorator-routed threaded HTTP application."""

    def __init__(self, name: str, *, max_request_body: int = 64 * 1024 * 1024,
                 request_timeout: float = 30.0):
        self.name = name
        self.max_request_body = int(max_request_body)
        self.request_timeout = float(request_timeout)
        self.secret_key: bytes | str = secrets.token_bytes(24)
        self._routes: list[_Route] = []
        self._before_request: list[Callable] = []
        self._after_request: list[Callable[[Response], Response]] = []
        self._error_handlers: list[tuple[type[BaseException], Callable]] = []
        self._server: Optional[_ApplicationServer] = None
        self._server_lock = threading.Lock()

    def route(self, rule: str, methods: Optional[list[str]] = None):
        allowed = frozenset(method.upper() for method in (methods or ["GET"]))

        def decorator(func: Callable):
            self._add_route(rule, allowed, func)
            return func

        return decorator

    def _add_route(self, rule: str, methods: frozenset[str], handler: Callable) -> None:
        regex, converters = _compile_rule(rule)
        self._routes.append(_Route(rule, methods, handler, regex, converters))

    def register_blueprint(self, blueprint: Blueprint) -> None:
        for rule, methods, handler in blueprint._routes:
            self._add_route(rule, methods, handler)

    def before_request(self, func: Callable):
        self._before_request.append(func)
        return func

    def after_request(self, func: Callable[[Response], Response]):
        self._after_request.append(func)
        return func

    def errorhandler(self, exception_type: type[BaseException]):
        def decorator(func: Callable):
            self._error_handlers.append((exception_type, func))
            return func

        return decorator

    def run(self, host: str = "127.0.0.1", port: int = 5000,
            debug: bool = False, threaded: bool = True,
            use_reloader: bool = False) -> None:
        del debug, use_reloader
        if not threaded:
            raise ValueError("WebRuntime requires threaded=True for streaming routes")
        with self._server_lock:
            if self._server is not None:
                raise RuntimeError("Web application is already running")
            self._server = _ApplicationServer((host, int(port)), self)
        try:
            print(f" * Serving {self.name} on http://{host}:{port}")
            self._server.serve_forever(poll_interval=0.25)
        finally:
            with self._server_lock:
                server = self._server
                self._server = None
            if server is not None:
                server.server_close()

    def shutdown(self) -> None:
        with self._server_lock:
            server = self._server
        if server is not None:
            server.shutdown()

    def _handle(self, raw_method: str, raw_target: str, raw_headers: Any,
                body: bytes, remote_addr: str) -> Response:
        method = raw_method.upper()
        split = urlsplit(raw_target)
        path = unquote(split.path or "/")
        headers = Headers(raw_headers.items())
        req = Request(
            method=method,
            path=path,
            headers=headers,
            args=MultiDict(parse_qsl(split.query, keep_blank_values=True)),
            body=body,
            remote_addr=remote_addr,
        )
        current_session = self._load_session(headers.get("Cookie"))
        request_token = _request_context.set(req)
        session_token = _session_context.set(current_session)
        try:
            response = self._dispatch(method, path)
            response = self._apply_after_hooks(response)
            if current_session.modified:
                response.headers["Set-Cookie"] = self._session_cookie(current_session)
            return response
        finally:
            _session_context.reset(session_token)
            _request_context.reset(request_token)

    def _dispatch(self, method: str, path: str) -> Response:
        matched_route = None
        matched_kwargs = None
        allowed_methods: set[str] = set()

        for route in self._routes:
            match = route.regex.fullmatch(path)
            if not match:
                continue
            allowed = set(route.methods)
            if "GET" in allowed:
                allowed.add("HEAD")
            allowed.add("OPTIONS")
            allowed_methods.update(allowed)
            if method in allowed:
                matched_route = route
                matched_kwargs = {
                    name: route.converters[name](value)
                    for name, value in match.groupdict().items()
                }
                break

        if matched_route is None and allowed_methods:
            if method == "OPTIONS":
                return Response(status=204, headers={"Allow": ", ".join(sorted(allowed_methods))})
            return self._handle_exception(HTTPException(
                405, headers={"Allow": ", ".join(sorted(allowed_methods))}
            ))
        if matched_route is None:
            return self._handle_exception(HTTPException(404))
        if method == "OPTIONS":
            return Response(status=204, headers={"Allow": ", ".join(sorted(allowed_methods))})

        try:
            for hook in self._before_request:
                result = hook()
                if result is not None:
                    return _coerce_response(result)
            result = matched_route.handler(**(matched_kwargs or {}))
            return _coerce_response(result)
        except BaseException as exc:
            return self._handle_exception(exc)

    def _handle_exception(self, exc: BaseException) -> Response:
        for exception_type, handler in reversed(self._error_handlers):
            if isinstance(exc, exception_type):
                try:
                    return _coerce_response(handler(exc))
                except BaseException as handler_exc:
                    exc = handler_exc
                    break
        if isinstance(exc, HTTPException):
            return _http_error_response(exc)
        traceback.print_exception(type(exc), exc, exc.__traceback__)
        return _http_error_response(HTTPException(500, "Internal Server Error"))

    def _apply_after_hooks(self, response: Response) -> Response:
        try:
            for hook in reversed(self._after_request):
                updated = hook(response)
                if updated is not None:
                    response = _coerce_response(updated)
            return response
        except BaseException as exc:
            return self._handle_exception(exc)

    def _secret_bytes(self) -> bytes:
        return self.secret_key if isinstance(self.secret_key, bytes) else str(self.secret_key).encode("utf-8")

    def _load_session(self, cookie_header: Optional[str]) -> Session:
        if not cookie_header:
            return Session()
        cookies = {}
        for part in cookie_header.split(";"):
            if "=" in part:
                key, value = part.strip().split("=", 1)
                cookies[key] = value
        encoded = cookies.get("session")
        # Anything we signed is base64 in both halves, so a non-ASCII cookie is
        # someone else's garbage: treat it as "no session" here rather than let
        # the HMAC below raise, which would 500 every request the client made
        # until it cleared the cookie by hand.
        if not encoded or "." not in encoded or not encoded.isascii():
            return Session()
        payload, signature = encoded.rsplit(".", 1)
        expected = _b64encode(hmac.new(
            self._secret_bytes(), payload.encode("ascii"), hashlib.sha256
        ).digest())
        if not hmac.compare_digest(signature, expected):
            return Session()
        try:
            data = json.loads(_b64decode(payload).decode("utf-8"))
            return Session(data if isinstance(data, dict) else {})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError, binascii.Error):
            return Session()

    def _session_cookie(self, current_session: Session) -> str:
        payload = _b64encode(json.dumps(
            dict(current_session), separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8"))
        signature = _b64encode(hmac.new(
            self._secret_bytes(), payload.encode("ascii"), hashlib.sha256
        ).digest())
        return f"session={payload}.{signature}; HttpOnly; Path=/"


class _ApplicationServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, application: WebApplication):
        self.application = application
        self.address_family = socket.AF_INET6 if ":" in server_address[0] else socket.AF_INET
        self._active_connections = set()
        self._connections_lock = threading.Lock()
        super().__init__(server_address, _RequestHandler)

    def process_request_thread(self, request_socket, client_address):
        with self._connections_lock:
            self._active_connections.add(request_socket)
        try:
            super().process_request_thread(request_socket, client_address)
        finally:
            with self._connections_lock:
                self._active_connections.discard(request_socket)

    def close_active_connections(self) -> None:
        with self._connections_lock:
            connections = list(self._active_connections)
        for connection in connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                connection.close()
            except OSError:
                pass

    def shutdown(self) -> None:
        super().shutdown()
        self.close_active_connections()

    def server_close(self) -> None:
        self.close_active_connections()
        super().server_close()


class _RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CommercialBreakerWeb/1.0"

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(self.server.application.request_timeout)

    def do_GET(self):
        self._serve()

    def do_HEAD(self):
        self._serve()

    def do_POST(self):
        self._serve()

    def do_PUT(self):
        self._serve()

    def do_PATCH(self):
        self._serve()

    def do_DELETE(self):
        self._serve()

    def do_OPTIONS(self):
        self._serve()

    def _serve(self) -> None:
        try:
            if (self.headers.get("Transfer-Encoding") or "").lower() not in ("", "identity"):
                self.close_connection = True
                raise HTTPException(501, "Transfer-Encoding is not supported")
            length_text = self.headers.get("Content-Length", "0")
            try:
                content_length = int(length_text)
            except ValueError:
                raise HTTPException(400, "Invalid Content-Length")
            if content_length < 0:
                raise HTTPException(400, "Invalid Content-Length")
            if content_length > self.server.application.max_request_body:
                self.close_connection = True
                raise HTTPException(413, "Request body is too large")
            body = self.rfile.read(content_length) if content_length else b""
            if len(body) != content_length:
                raise HTTPException(400, "Request body ended before Content-Length")
            response = self.server.application._handle(
                self.command, self.path, self.headers, body, self.client_address[0]
            )
        except (TimeoutError, socket.timeout):
            self.close_connection = True
            response = _http_error_response(HTTPException(408, "Request timed out"))
        except HTTPException as exc:
            response = _http_error_response(exc)
        except BaseException as exc:
            traceback.print_exception(type(exc), exc, exc.__traceback__)
            response = _http_error_response(HTTPException(500, "Internal Server Error"))
        self._write_response(response)

    def _write_response(self, response: Response) -> None:
        no_body = self.command == "HEAD" or response.status in (204, 304) or 100 <= response.status < 200
        iterator = None
        try:
            if response.is_streamed:
                iterator = iter(response.body)
                if no_body:
                    _close_iterable(response.body, iterator)
                    iterator = None
                elif "Content-Length" not in response.headers:
                    response.headers["Transfer-Encoding"] = "chunked"
            else:
                payload = _body_bytes(response.body)
                if "Content-Length" not in response.headers:
                    response.headers["Content-Length"] = str(len(payload))

            if "Content-Type" not in response.headers and response.status not in (204, 304):
                response.headers["Content-Type"] = "application/octet-stream"

            self.send_response(response.status)
            for key, value in response.headers.items():
                self.send_header(key, value)
            self.end_headers()

            if no_body:
                return
            if iterator is None:
                if payload:
                    self.wfile.write(payload)
                    self.wfile.flush()
                return

            chunked = (response.headers.get("Transfer-Encoding") or "").lower() == "chunked"
            for chunk in iterator:
                data = _body_bytes(chunk)
                if not data:
                    continue
                if chunked:
                    self.wfile.write(f"{len(data):X}\r\n".encode("ascii"))
                    self.wfile.write(data)
                    self.wfile.write(b"\r\n")
                else:
                    self.wfile.write(data)
                self.wfile.flush()
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            self.close_connection = True
        finally:
            if iterator is not None:
                _close_iterable(response.body, iterator)

    def log_message(self, format_string: str, *args) -> None:
        print(f"[WEB] {self.address_string()} - {format_string % args}")


def jsonify(value: Any) -> Response:
    return Response(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")),
        mimetype="application/json",
    )


def streaming_head_response(status: int = 200, mimetype: Optional[str] = None,
                            headers: Optional[dict[str, str]] = None) -> Response:
    """Headers-only answer to a HEAD probe against an endless stream.

    A live stream has no length and no cheap way to learn one, and starting the
    producer (ffmpeg, a broadcast antenna) just to answer a probe would burn a
    process per probe.  The body must therefore be an empty *iterator*, not an
    empty bytes object: only a streamed body makes the writer skip stamping
    ``Content-Length: 0``, which would otherwise tell Plex, Safari and tuner
    probes that the video is zero bytes long.  Do not "simplify" this to b"".
    """
    return Response(iter(()), status=status, mimetype=mimetype, headers=headers)


def redirect(location: str, code: int = 302) -> Response:
    escaped = html.escape(str(location), quote=True)
    body = (
        "<!DOCTYPE html><html><head><title>Redirecting</title></head>"
        f'<body><p>Redirecting to <a href="{escaped}">{escaped}</a>.</p></body></html>'
    )
    return Response(body, status=code, headers={"Location": str(location)})


def abort(status: int, description: Optional[str] = None) -> None:
    raise HTTPException(status, description)


def send_from_directory(directory: str | os.PathLike, filename: str,
                        mimetype: Optional[str] = None,
                        max_age: Optional[int] = None) -> Response:
    base = Path(directory).resolve()
    candidate = (base / filename).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise HTTPException(404) from exc
    return send_file(candidate, mimetype=mimetype, max_age=max_age)


def send_file(path: str | os.PathLike, mimetype: Optional[str] = None,
              max_age: Optional[int] = None) -> Response:
    file_path = Path(path)
    # Resolve the request first: conditional headers and Range decide what we
    # send, and failing here before the open() means no handle to leak.
    current_request = _context_value(_request_context)
    try:
        file_handle = open(file_path, "rb")
        file_stat = os.fstat(file_handle.fileno())
    except (FileNotFoundError, OSError) as exc:
        raise HTTPException(404) from exc
    if not stat_module.S_ISREG(file_stat.st_mode):
        file_handle.close()
        raise HTTPException(404)

    size = file_stat.st_size
    etag = f'"{file_stat.st_mtime_ns:x}-{size:x}"'
    last_modified = formatdate(file_stat.st_mtime, usegmt=True)
    headers = Headers({
        "ETag": etag,
        "Last-Modified": last_modified,
        "Accept-Ranges": "bytes",
    })
    if max_age is not None:
        headers["Cache-Control"] = f"no-cache, max-age={max(0, int(max_age))}"

    if_none_match = current_request.headers.get("If-None-Match")
    if if_none_match:
        if etag_matches(if_none_match, etag, weak=True):
            file_handle.close()
            return Response(status=304, headers=dict(headers.items()))
    elif _not_modified_since(
            current_request.headers.get("If-Modified-Since"), file_stat.st_mtime):
        file_handle.close()
        return Response(status=304, headers=dict(headers.items()))

    offset = 0
    length = size
    status = 200
    range_header = current_request.headers.get("Range")
    if_range = current_request.headers.get("If-Range")
    if range_header and (not if_range or _if_range_matches(if_range, etag, file_stat.st_mtime)):
        try:
            offset, length = _parse_byte_range(range_header, size)
        except BaseException:
            file_handle.close()
            raise
        status = 206
        headers["Content-Range"] = f"bytes {offset}-{offset + length - 1}/{size}"

    headers["Content-Length"] = str(length)
    resolved_mimetype = mimetype or mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    return Response(
        _FileBody(file_handle, offset, length),
        status=status,
        mimetype=resolved_mimetype,
        headers=dict(headers.items()),
    )


def _compile_rule(rule: str) -> tuple[re.Pattern, dict[str, Callable[[str], Any]]]:
    if not rule.startswith("/"):
        raise ValueError(f"Route must start with '/': {rule}")
    token_pattern = re.compile(r"<(?:(int|path):)?([A-Za-z_]\w*)>")
    position = 0
    parts = ["^"]
    converters: dict[str, Callable[[str], Any]] = {}
    for match in token_pattern.finditer(rule):
        parts.append(re.escape(rule[position:match.start()]))
        converter_name, parameter_name = match.groups()
        if converter_name == "int":
            parts.append(f"(?P<{parameter_name}>\\d+)")
            converters[parameter_name] = int
        elif converter_name == "path":
            parts.append(f"(?P<{parameter_name}>.+)")
            converters[parameter_name] = str
        else:
            parts.append(f"(?P<{parameter_name}>[^/]+)")
            converters[parameter_name] = str
        position = match.end()
    parts.append(re.escape(rule[position:]))
    parts.append("$")
    return re.compile("".join(parts)), converters


def _coerce_response(value: Any) -> Response:
    status = None
    headers = None
    if isinstance(value, tuple):
        if len(value) == 2:
            value, status = value
        elif len(value) == 3:
            value, status, headers = value
        else:
            raise TypeError("Response tuples must contain 2 or 3 values")

    if isinstance(value, HTTPException):
        response = _http_error_response(value)
    elif isinstance(value, Response):
        response = value
    elif isinstance(value, (dict, list)):
        response = jsonify(value)
    elif isinstance(value, (str, bytes, bytearray, memoryview)):
        response = Response(value)
    elif value is None:
        raise TypeError("Route returned no response")
    else:
        response = Response(value)

    if status is not None:
        response.status = int(status)
    if headers:
        for key, header_value in headers.items():
            response.headers[key] = str(header_value)
    return response


def _http_error_response(exc: HTTPException) -> Response:
    try:
        phrase = HTTPStatus(exc.status).phrase
    except ValueError:
        phrase = "HTTP Error"
    body = (
        "<!DOCTYPE html><html><head>"
        f"<title>{exc.status} {html.escape(phrase)}</title></head><body>"
        f"<h1>{html.escape(phrase)}</h1><p>{html.escape(exc.description)}</p>"
        "</body></html>"
    )
    return Response(body, status=exc.status, headers=exc.headers)


def _body_bytes(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, memoryview):
        return value.tobytes()
    if isinstance(value, str):
        return value.encode("utf-8")
    raise TypeError(f"Response chunks must be str or bytes, got {type(value).__name__}")


def _close_iterable(body: Any, iterator: Any) -> None:
    close = getattr(iterator, "close", None)
    if callable(close):
        close()
    if body is not iterator:
        close = getattr(body, "close", None)
        if callable(close):
            close()


def _content_charset(content_type: Optional[str]) -> str:
    if content_type:
        match = re.search(r"charset=([^;\s]+)", content_type, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip('"\'')
    return "utf-8"


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _not_modified_since(header: Optional[str], modified_time: float) -> bool:
    if not header:
        return False
    try:
        timestamp = parsedate_to_datetime(header).timestamp()
    except (TypeError, ValueError, OverflowError):
        return False
    return int(modified_time) <= int(timestamp)


def etag_matches(header: str, etag: str, *, weak: bool) -> bool:
    def normalized(value: str) -> str:
        value = value.strip()
        if weak and value.startswith("W/"):
            value = value[2:].strip()
        return value

    target = normalized(etag)
    for candidate in header.split(","):
        candidate = candidate.strip()
        if candidate == "*" or normalized(candidate) == target:
            return True
    return False


def _if_range_matches(header: str, etag: str, modified_time: float) -> bool:
    value = header.strip()
    if value.startswith('"') or value.startswith('W/"'):
        return not value.startswith("W/") and etag_matches(value, etag, weak=False)
    return _not_modified_since(value, modified_time)


def _parse_byte_range(header: str, size: int) -> tuple[int, int]:
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not match or size <= 0:
        raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
    start_text, end_text = match.groups()
    if not start_text and not end_text:
        raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
    if not start_text:
        suffix = int(end_text)
        if suffix <= 0:
            raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
        length = min(suffix, size)
        return size - length, length
    start = int(start_text)
    end = int(end_text) if end_text else size - 1
    if start >= size or end < start:
        raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
    end = min(end, size - 1)
    return start, end - start + 1
