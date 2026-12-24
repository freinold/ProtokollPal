import importlib.util
import json
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[2]

LOGIN_SPEC = importlib.util.spec_from_file_location(
    "smoke_browser_login", ROOT / "scripts/smoke_browser_login.py"
)
assert LOGIN_SPEC is not None and LOGIN_SPEC.loader is not None
smoke_browser_login = importlib.util.module_from_spec(LOGIN_SPEC)
sys.modules["smoke_browser_login"] = smoke_browser_login
LOGIN_SPEC.loader.exec_module(smoke_browser_login)

UPLOAD_SPEC = importlib.util.spec_from_file_location(
    "smoke_browser_upload", ROOT / "scripts/smoke_browser_upload.py"
)
assert UPLOAD_SPEC is not None and UPLOAD_SPEC.loader is not None
smoke_browser_upload = importlib.util.module_from_spec(UPLOAD_SPEC)
UPLOAD_SPEC.loader.exec_module(smoke_browser_upload)

UPLOADS_PATH = smoke_browser_upload.UPLOADS_PATH
BROWSER_ORIGIN = "http://localhost:8080"
PRESIGNED_URL = (
    "http://localhost:9000/protokollpal-media/originals/abc/1.wav"
    "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=cred&X-Amz-Signature=signature"
)


def start_http_server(
    handler: type[BaseHTTPRequestHandler],
) -> tuple[HTTPServer, threading.Thread, str]:
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}"


def stop_http_server(server: HTTPServer, thread: threading.Thread) -> None:
    server.shutdown()
    thread.join()
    server.server_close()


def new_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False
    return session


def fake_response(
    status: int,
    headers: dict[str, str] | None = None,
    url: str = "http://gateway.invalid/",
) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.url = url
    response._content = b"{}"
    for name, value in (headers or {}).items():
        response.headers[name] = value
    return response


def test_build_wav_bytes_produces_a_valid_riff_wave_file() -> None:
    wav = smoke_browser_upload.build_wav_bytes(320)

    assert len(wav) == 44 + 320
    assert wav[0:4] == b"RIFF"
    assert struct.unpack("<I", wav[4:8])[0] == len(wav) - 8
    assert wav[8:12] == b"WAVE"
    assert wav[12:16] == b"fmt "
    assert struct.unpack("<I", wav[16:20])[0] == 16
    fmt = struct.unpack("<HHIIHH", wav[20:36])
    assert fmt == (1, 1, 16_000, 32_000, 2, 16)
    assert wav[36:40] == b"data"
    assert struct.unpack("<I", wav[40:44])[0] == 320


def test_build_wav_bytes_scales_with_the_payload() -> None:
    assert len(smoke_browser_upload.build_wav_bytes(0)) == 44
    assert len(smoke_browser_upload.build_wav_bytes(2)) == 46
    assert smoke_browser_upload.build_wav_bytes(2) != smoke_browser_upload.build_wav_bytes(4)


def test_build_wav_bytes_rejects_negative_payloads() -> None:
    with pytest.raises(ValueError):
        smoke_browser_upload.build_wav_bytes(-1)


def test_decode_xsrf_cookie_value_keeps_plain_tokens() -> None:
    token = "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
    assert smoke_browser_upload.decode_xsrf_cookie_value(token) == token


def test_decode_xsrf_cookie_value_url_decodes_escapes() -> None:
    assert smoke_browser_upload.decode_xsrf_cookie_value("test%20csrf%2Ftoken") == "test csrf/token"
    assert smoke_browser_upload.decode_xsrf_cookie_value("%41%42") == "AB"


def test_decode_xsrf_cookie_value_keeps_malformed_escapes_raw() -> None:
    assert smoke_browser_upload.decode_xsrf_cookie_value("%zz") == "%zz"
    assert smoke_browser_upload.decode_xsrf_cookie_value("abc%") == "abc%"
    assert smoke_browser_upload.decode_xsrf_cookie_value("abc%2") == "abc%2"
    assert smoke_browser_upload.decode_xsrf_cookie_value("%FF%FE") == "%FF%FE"


def test_find_xsrf_token_reads_the_cookie_scoped_to_the_url() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Set-Cookie", "SESSION=abc; Path=/; HttpOnly")
            self.send_header("Set-Cookie", "XSRF-TOKEN=tok%2Fen; Path=/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server, thread, base = start_http_server(Handler)
    try:
        session = new_session()
        session.get(f"{base}/login", timeout=5)

        token = smoke_browser_upload.find_xsrf_token(session.cookies, f"{base}{UPLOADS_PATH}")
        assert token == "tok/en"

        other_host = f"http://localhost:{server.server_port}/"
        assert smoke_browser_upload.find_xsrf_token(session.cookies, other_host) is None
        assert smoke_browser_upload.find_xsrf_token(new_session().cookies, f"{base}/") is None
    finally:
        stop_http_server(server, thread)


def test_storage_endpoint_is_derived_from_the_presigned_url() -> None:
    assert smoke_browser_upload.storage_endpoint(PRESIGNED_URL) == "http://localhost:9000"
    assert (
        smoke_browser_upload.storage_endpoint("https://storage.example.com:9443/bucket/key?x=1")
        == "https://storage.example.com:9443"
    )


def test_storage_endpoint_rejects_urls_without_a_host() -> None:
    with pytest.raises(ValueError):
        smoke_browser_upload.storage_endpoint("not-a-url")


def test_unsigned_object_url_strips_the_presign_query() -> None:
    assert (
        smoke_browser_upload.unsigned_object_url(PRESIGNED_URL)
        == "http://localhost:9000/protokollpal-media/originals/abc/1.wav"
    )


def test_select_wav_format_finds_the_wav_entry() -> None:
    formats = [
        {"id": "mp4", "extension": "mp4", "contentType": "video/mp4", "kind": "VIDEO"},
        {"id": "wav", "extension": "WAV", "contentType": "audio/wav", "kind": "AUDIO"},
    ]

    assert smoke_browser_upload.select_wav_format(formats) == formats[1]
    assert smoke_browser_upload.select_wav_format([formats[0]]) is None
    assert smoke_browser_upload.select_wav_format([]) is None


def test_preflight_grants_origin_only_when_allowed() -> None:
    assert smoke_browser_upload.preflight_grants_origin(
        fake_response(200, {"Access-Control-Allow-Origin": BROWSER_ORIGIN}), BROWSER_ORIGIN
    )
    assert smoke_browser_upload.preflight_grants_origin(
        fake_response(200, {"Access-Control-Allow-Origin": "*"}), BROWSER_ORIGIN
    )
    assert not smoke_browser_upload.preflight_grants_origin(
        fake_response(200, {"Access-Control-Allow-Origin": "http://other.invalid"}), BROWSER_ORIGIN
    )
    assert not smoke_browser_upload.preflight_grants_origin(fake_response(403), BROWSER_ORIGIN)


def test_expect_status_accepts_expected_codes() -> None:
    smoke_browser_upload.expect_status(fake_response(200), 200, "call")
    smoke_browser_upload.expect_status(fake_response(403), (401, 403), "call")


def test_expect_status_raises_without_leaking_the_url() -> None:
    secret_url = "http://localhost:9000/bucket/key?X-Amz-Signature=topsecret"

    with pytest.raises(RuntimeError) as error:
        smoke_browser_upload.expect_status(fake_response(500, url=secret_url), 200, "presigned PUT")

    message = str(error.value)
    assert "presigned PUT" in message
    assert "500" in message
    assert "topsecret" not in message
    assert "X-Amz" not in message
    assert secret_url not in message


def test_expect_status_can_include_safe_problem_detail() -> None:
    secret_url = "http://localhost:9000/bucket/key?X-Amz-Signature=topsecret"
    response = fake_response(403, url=secret_url)
    response._content = b'{"detail":"Invalid CSRF token"}'

    with pytest.raises(RuntimeError) as error:
        smoke_browser_upload.expect_status(
            response,
            201,
            "create upload intent",
            include_problem_detail=True,
        )

    message = str(error.value)
    assert "Invalid CSRF token" in message
    assert "topsecret" not in message
    assert secret_url not in message


def test_run_storage_call_returns_the_response() -> None:
    response = fake_response(200)
    assert smoke_browser_upload.run_storage_call("call", lambda: response) is response


def test_run_storage_call_sanitizes_request_errors() -> None:
    def failing_call() -> requests.Response:
        raise requests.ConnectionError(
            "http://localhost:9000/bucket/key?X-Amz-Signature=topsecret failed"
        )

    with pytest.raises(RuntimeError) as error:
        smoke_browser_upload.run_storage_call("presigned PUT", failing_call)

    message = str(error.value)
    assert "presigned PUT" in message
    assert "topsecret" not in message
    assert "X-Amz" not in message


class FakeGatewayState:
    """Emulates the pinned RefArch gateway CSRF contract on the upload routes."""

    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.index = 0
        self.requests: list[dict] = []

    @property
    def token(self) -> str:
        return self.tokens[min(self.index, len(self.tokens) - 1)]

    def rotate(self) -> None:
        self.index += 1


def start_fake_gateway(state: FakeGatewayState) -> tuple[HTTPServer, threading.Thread, str]:
    class Handler(BaseHTTPRequestHandler):
        def _record(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            state.requests.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "xsrf": self.headers.get("X-XSRF-TOKEN"),
                    "body": self.rfile.read(length) if length else b"",
                }
            )

        def _json(
            self,
            status: int,
            payload: dict,
            set_cookie: bool = False,
            rotate: bool = False,
        ) -> None:
            if rotate:
                state.rotate()
            body = json.dumps(payload).encode()
            self.send_response(status)
            if set_cookie or rotate:
                self.send_header("Set-Cookie", f"XSRF-TOKEN={state.token}; Path=/")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._record()
            if self.path == f"{UPLOADS_PATH}/formats":
                self._json(
                    200,
                    [{"id": "wav", "extension": "wav", "contentType": "audio/wav", "kind": "AUDIO"}],
                    set_cookie=True,
                )
            elif self.path.startswith(f"{UPLOADS_PATH}/"):
                self._json(200, {"status": "COMPLETED"})
            else:
                self._json(404, {"detail": "not found"})

        def do_POST(self) -> None:
            self._record()
            if self.headers.get("X-XSRF-TOKEN") != state.token:
                self._json(403, {"detail": "Invalid CSRF token"})
                return
            if self.path == UPLOADS_PATH:
                self._json(201, {"id": "upload-1", "status": "INTENT_CREATED"}, rotate=True)
            elif self.path.endswith("/complete"):
                self._json(200, {"status": "COMPLETED"}, rotate=True)
            elif self.path.endswith("/abort"):
                self._json(409, {"detail": "Completed originals are immutable"}, rotate=True)
            else:
                self._json(404, {"detail": "not found"})

        def log_message(self, *args: object) -> None:
            pass

    return start_http_server(Handler)


def test_gateway_client_echoes_the_xsrf_cookie_on_every_post() -> None:
    state = FakeGatewayState(["csrf-token-1"])
    server, thread, base = start_fake_gateway(state)
    try:
        session = new_session()
        formats = session.get(f"{base}{UPLOADS_PATH}/formats", timeout=5)
        assert formats.status_code == 200

        token = smoke_browser_upload.find_xsrf_token(session.cookies, f"{base}{UPLOADS_PATH}")
        assert token == "csrf-token-1"

        client = smoke_browser_upload.GatewayJsonClient(session, base)
        payload = {"filename": "a.wav", "sizeBytes": 46, "format": "wav"}
        assert client.post(UPLOADS_PATH, payload).status_code == 201
        assert client.post(f"{UPLOADS_PATH}/upload-1/complete").status_code == 200
        assert client.get(f"{UPLOADS_PATH}/upload-1").status_code == 200

        posts = [record for record in state.requests if record["method"] == "POST"]
        assert [record["xsrf"] for record in posts] == ["csrf-token-1", "csrf-token-1"]
        assert json.loads(posts[0]["body"]) == payload

        gets = [record for record in state.requests if record["method"] == "GET"]
        assert len(gets) == 2
        assert all(record["xsrf"] is None for record in gets)
    finally:
        stop_http_server(server, thread)


def test_gateway_post_without_the_xsrf_header_is_rejected() -> None:
    state = FakeGatewayState(["csrf-token-1"])
    server, thread, base = start_fake_gateway(state)
    try:
        session = new_session()
        session.get(f"{base}{UPLOADS_PATH}/formats", timeout=5)

        probe = session.post(f"{base}{UPLOADS_PATH}", json={"filename": "a.wav"}, timeout=5)

        assert probe.status_code == 403
        posts = [record for record in state.requests if record["method"] == "POST"]
        assert [record["xsrf"] for record in posts] == [None]
    finally:
        stop_http_server(server, thread)


def test_gateway_client_rereads_the_cookie_when_the_token_rotates() -> None:
    state = FakeGatewayState(["token-one", "token-two"])
    server, thread, base = start_fake_gateway(state)
    try:
        session = new_session()
        session.get(f"{base}{UPLOADS_PATH}/formats", timeout=5)

        client = smoke_browser_upload.GatewayJsonClient(session, base)
        assert client.post(UPLOADS_PATH, {"filename": "a.wav"}).status_code == 201
        assert client.post(f"{UPLOADS_PATH}/upload-1/complete").status_code == 200

        posts = [record for record in state.requests if record["method"] == "POST"]
        assert [record["xsrf"] for record in posts] == ["token-one", "token-two"]
    finally:
        stop_http_server(server, thread)


def test_gateway_client_refuses_to_post_without_an_xsrf_cookie() -> None:
    state = FakeGatewayState(["csrf-token-1"])
    server, thread, base = start_fake_gateway(state)
    try:
        client = smoke_browser_upload.GatewayJsonClient(new_session(), base)

        with pytest.raises(RuntimeError, match="XSRF-TOKEN"):
            client.post(UPLOADS_PATH, {"filename": "a.wav"})

        assert state.requests == []
    finally:
        stop_http_server(server, thread)


def start_fake_rustfs(
    allowed_origin: str,
) -> tuple[HTTPServer, threading.Thread, str, list[dict]]:
    records: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def _record(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            records.append(
                {
                    "method": self.command,
                    "origin": self.headers.get("Origin"),
                    "request_method": self.headers.get("Access-Control-Request-Method"),
                    "cookie": self.headers.get("Cookie"),
                    "content_type": self.headers.get("Content-Type"),
                    "body": self.rfile.read(length) if length else b"",
                }
            )

        def do_OPTIONS(self) -> None:
            self._record()
            origin = self.headers.get("Origin")
            granted = origin == allowed_origin
            self.send_response(200 if granted else 403)
            if granted:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "PUT")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_PUT(self) -> None:
            self._record()
            self.send_response(200)
            self.send_header("ETag", '"etag-1"')
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server, thread, base = start_http_server(Handler)
    return server, thread, base, records


def test_preflight_grants_only_the_allowed_origin() -> None:
    server, thread, base, records = start_fake_rustfs(BROWSER_ORIGIN)
    try:
        session = new_session()
        url = f"{base}/protokollpal-media/originals/abc/1.wav?X-Amz-Signature=sig"

        allowed = smoke_browser_upload.preflight(session, url, BROWSER_ORIGIN)
        rejected = smoke_browser_upload.preflight(session, url, "http://rejected.invalid")

        assert smoke_browser_upload.preflight_grants_origin(allowed, BROWSER_ORIGIN)
        assert not smoke_browser_upload.preflight_grants_origin(rejected, "http://rejected.invalid")
        assert [record["request_method"] for record in records] == ["PUT", "PUT"]
        assert [record["origin"] for record in records] == [BROWSER_ORIGIN, "http://rejected.invalid"]
    finally:
        stop_http_server(server, thread)


def test_put_to_storage_sends_origin_and_bytes_without_cookies_or_content_type() -> None:
    server, thread, base, records = start_fake_rustfs(BROWSER_ORIGIN)
    try:
        session = new_session()  # dedicated session: never sees gateway cookies
        payload = smoke_browser_upload.build_wav_bytes(8)
        url = f"{base}/protokollpal-media/originals/abc/1.wav?X-Amz-Signature=sig"

        response = smoke_browser_upload.put_to_storage(session, url, payload, BROWSER_ORIGIN)

        assert response.status_code == 200
        assert len(records) == 1
        record = records[0]
        assert record["method"] == "PUT"
        assert record["origin"] == BROWSER_ORIGIN
        assert record["cookie"] is None
        assert record["content_type"] is None
        assert record["body"] == payload
    finally:
        stop_http_server(server, thread)
