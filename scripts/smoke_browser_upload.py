#!/usr/bin/env python3
"""Exercise the RefArch browser upload flow against the real gateway and RustFS.

Flow: demo login through the gateway, list media formats, create a small WAV
upload intent, verify CORS preflights against the presigned RustFS URL, PUT the
bytes directly to RustFS, complete through the gateway, then verify version
pinning, completion replay idempotency, and abort semantics.

The pinned RefArch gateway enforces CSRF on unsafe methods: the XSRF-TOKEN
cookie must be echoed as the X-XSRF-TOKEN header on every gateway POST (the
gateway strips the cookie and X-XSRF-TOKEN headers again before relaying to the
backend). This script never prints tokens, cookies, or presigned URLs.
"""

import json
import os
import struct
import urllib.request
from collections.abc import Callable
from http.cookiejar import CookieJar
from urllib.parse import unquote, urlsplit

import requests

try:
    from smoke_browser_login import GATEWAY_URL, TIMEOUT, create_session, login
except ImportError:  # loaded by file path, e.g. from unit tests
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from smoke_browser_login import GATEWAY_URL, TIMEOUT, create_session, login

BROWSER_ORIGIN = os.getenv("BROWSER_ORIGIN", GATEWAY_URL).rstrip("/")
REJECTED_ORIGIN = "http://rejected.invalid"
UPLOADS_PATH = "/api/backend/v1/uploads"
XSRF_COOKIE_NAME = "XSRF-TOKEN"
XSRF_HEADER_NAME = "X-XSRF-TOKEN"
WAV_DATA_BYTES = 320
ANONYMOUS_DENIED_STATUSES = (401, 403)
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def build_wav_bytes(data_bytes: int = WAV_DATA_BYTES) -> bytes:
    """Build a minimal valid PCM WAV (mono, 16 kHz, 16-bit) with a silent payload."""
    if data_bytes < 0:
        raise ValueError("data_bytes must not be negative")
    header = b"".join(
        [
            b"RIFF",
            struct.pack("<I", 36 + data_bytes),
            b"WAVE",
            b"fmt ",
            struct.pack("<IHHIIHH", 16, 1, 1, 16_000, 32_000, 2, 16),
            b"data",
            struct.pack("<I", data_bytes),
        ]
    )
    return header + b"\x00" * data_bytes


def decode_xsrf_cookie_value(raw: str) -> str:
    """URL-decode an XSRF-TOKEN cookie value like the web frontend does.

    Falls back to the raw value when the percent-escapes are malformed,
    mirroring the decodeURIComponent try/catch in the frontend client.
    """
    index = 0
    while index < len(raw):
        if raw[index] == "%":
            if (
                index + 2 >= len(raw)
                or raw[index + 1] not in _HEX_DIGITS
                or raw[index + 2] not in _HEX_DIGITS
            ):
                return raw
            index += 3
        else:
            index += 1
    try:
        return unquote(raw, errors="strict")
    except UnicodeDecodeError:
        return raw


def find_xsrf_token(cookies: CookieJar, url: str) -> str | None:
    """Return the decoded XSRF-TOKEN cookie that would be sent to the given URL.

    Uses the cookie jar's own matching rules (domain, path, secure policy), so
    loopback and host-only cookie quirks are handled exactly like real requests.
    """
    probe = urllib.request.Request(url)
    cookies.add_cookie_header(probe)
    header = probe.get_header("Cookie")
    if not header:
        return None
    for part in header.split(";"):
        name, separator, value = part.strip().partition("=")
        if separator and name == XSRF_COOKIE_NAME:
            return decode_xsrf_cookie_value(value.strip('"'))
    return None


def storage_endpoint(url: str) -> str:
    """Derive the RustFS public endpoint (scheme://host:port) from a presigned URL."""
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        raise ValueError("presigned upload URL has no scheme or host")
    return f"{parts.scheme}://{parts.netloc}"


def unsigned_object_url(url: str) -> str:
    """Strip the presign query so the URL addresses the bare stored object."""
    return f"{storage_endpoint(url)}{urlsplit(url).path}"


def select_wav_format(formats: list[dict]) -> dict | None:
    """Find the registered WAV format definition in a /uploads/formats response."""
    for media_format in formats:
        if str(media_format.get("extension", "")).lower() == "wav":
            return media_format
    return None


def preflight_grants_origin(response: requests.Response, origin: str) -> bool:
    """True when a CORS preflight response grants the given origin."""
    allowed = response.headers.get("Access-Control-Allow-Origin")
    return allowed is not None and (allowed == "*" or allowed == origin)


def expect_status(
    response: requests.Response,
    expected: int | tuple[int, ...],
    what: str,
    *,
    include_problem_detail: bool = False,
) -> None:
    """Assert a status code without leaking request URLs into error messages."""
    expected_statuses = (expected,) if isinstance(expected, int) else expected
    if response.status_code not in expected_statuses:
        wanted = "/".join(str(code) for code in expected_statuses)
        message = f"{what}: expected HTTP {wanted}, got {response.status_code}"
        if include_problem_detail:
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if isinstance(payload, dict):
                detail = payload.get("detail") or payload.get("message")
                if detail:
                    message += f": {str(detail)[:500]}"
        raise RuntimeError(message)


def run_storage_call(what: str, call: Callable[[], requests.Response]) -> requests.Response:
    """Run a direct RustFS request without leaking the presigned URL on failure."""
    try:
        return call()
    except requests.RequestException as error:
        raise RuntimeError(f"{what} failed: {type(error).__name__}") from None


def preflight(session: requests.Session, url: str, origin: str) -> requests.Response:
    """Send a CORS preflight for a presigned PUT against RustFS."""
    return session.options(
        url,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "PUT",
        },
        timeout=TIMEOUT,
    )


def put_to_storage(
    session: requests.Session,
    url: str,
    content: bytes,
    origin: str,
) -> requests.Response:
    """PUT bytes directly to RustFS with an Origin header.

    No Content-Type is set so the presigned URL signature stays valid, mirroring
    the frontend. Use a dedicated session that never sees gateway cookies.
    """
    return session.put(
        url,
        data=content,
        headers={"Origin": origin},
        timeout=TIMEOUT,
    )


class GatewayJsonClient:
    """JSON client for the gateway browser routes.

    Reads the RefArch XSRF-TOKEN cookie before every POST and echoes it as the
    X-XSRF-TOKEN header; the pinned gateway requires that header on unsafe
    methods and strips it again before relaying to the backend.
    """

    def __init__(self, session: requests.Session, gateway_url: str) -> None:
        self._session = session
        self._base_url = gateway_url.rstrip("/")

    def get(self, path: str) -> requests.Response:
        return self._session.get(
            f"{self._base_url}{path}",
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
        )

    def post(self, path: str, payload: dict | None = None) -> requests.Response:
        url = f"{self._base_url}{path}"
        token = find_xsrf_token(self._session.cookies, url)
        if token is None:
            raise RuntimeError(
                f"no {XSRF_COOKIE_NAME} cookie for the gateway; refusing unsafe POST {path}"
            )
        return self._session.post(
            url,
            json=payload,
            headers={"Accept": "application/json", XSRF_HEADER_NAME: token},
            timeout=TIMEOUT,
        )


def main() -> None:
    session = create_session()
    login(session)

    formats_response = session.get(
        f"{GATEWAY_URL}{UPLOADS_PATH}/formats",
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    expect_status(formats_response, 200, "list upload formats")
    wav_format = select_wav_format(formats_response.json())
    if wav_format is None:
        raise RuntimeError("no WAV format registered; cannot run the upload smoke test")

    if find_xsrf_token(session.cookies, f"{GATEWAY_URL}{UPLOADS_PATH}") is None:
        raise RuntimeError(f"gateway did not set the {XSRF_COOKIE_NAME} cookie after login")
    gateway = GatewayJsonClient(session, GATEWAY_URL)

    wav = build_wav_bytes(WAV_DATA_BYTES)
    intent_payload = {
        "filename": "smoke-browser-upload.wav",
        "sizeBytes": len(wav),
        "format": wav_format["id"],
    }

    # The pinned gateway enforces CSRF: the same POST without the header is rejected.
    probe = session.post(
        f"{GATEWAY_URL}{UPLOADS_PATH}",
        json=intent_payload,
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    expect_status(probe, 403, "gateway POST without X-XSRF-TOKEN")

    intent_response = gateway.post(UPLOADS_PATH, intent_payload)
    expect_status(
        intent_response,
        201,
        "create upload intent",
        include_problem_detail=True,
    )
    intent = intent_response.json()
    upload_id = intent["id"]
    upload_url = intent.get("uploadUrl")
    if intent.get("mode") != "SINGLE" or intent.get("status") != "INTENT_CREATED":
        raise RuntimeError(
            f"unexpected intent state: mode={intent.get('mode')} status={intent.get('status')}"
        )
    if intent.get("declaredSizeBytes") != len(wav):
        raise RuntimeError("upload intent declared a different size than requested")
    if not upload_url:
        raise RuntimeError("upload intent returned no presigned upload URL")

    # The RustFS public endpoint is derived from the presigned upload URL; no
    # storage host is assumed. Direct storage calls use a dedicated session that
    # never sees gateway cookies.
    object_url = unsigned_object_url(upload_url)
    anonymous = requests.Session()

    allowed_preflight = run_storage_call(
        "allowed-origin preflight",
        lambda: preflight(anonymous, upload_url, BROWSER_ORIGIN),
    )
    if not preflight_grants_origin(allowed_preflight, BROWSER_ORIGIN):
        raise RuntimeError("RustFS preflight did not grant the browser origin")

    rejected_preflight = run_storage_call(
        "rejected-origin preflight",
        lambda: preflight(anonymous, upload_url, REJECTED_ORIGIN),
    )
    if preflight_grants_origin(rejected_preflight, REJECTED_ORIGIN):
        raise RuntimeError("RustFS preflight granted a rejected origin")

    put_response = run_storage_call(
        "presigned PUT",
        lambda: put_to_storage(anonymous, upload_url, wav, BROWSER_ORIGIN),
    )
    expect_status(put_response, 200, "presigned PUT")

    complete_response = gateway.post(f"{UPLOADS_PATH}/{upload_id}/complete")
    expect_status(complete_response, 200, "complete upload")
    completed = complete_response.json()
    pinned_version = completed.get("objectVersionId")
    pinned_size = completed.get("actualSizeBytes")
    if completed.get("status") != "COMPLETED":
        raise RuntimeError(f"upload not completed: status={completed.get('status')}")
    if pinned_size != len(wav):
        raise RuntimeError(f"actualSizeBytes {pinned_size} does not match the uploaded {len(wav)}")
    if completed.get("contentValidated") is not True:
        raise RuntimeError("contentValidated is not true")
    if not pinned_version:
        raise RuntimeError("completed upload has no objectVersionId")

    anonymous_get = run_storage_call(
        "anonymous object GET",
        lambda: anonymous.get(object_url, timeout=TIMEOUT),
    )
    expect_status(anonymous_get, ANONYMOUS_DENIED_STATUSES, "anonymous object GET")

    # The presigned PUT is still valid: replaying it with different bytes must
    # not move the object version pinned at completion time.
    replay_wav = build_wav_bytes(WAV_DATA_BYTES + 2)
    replay_put = run_storage_call(
        "replayed presigned PUT",
        lambda: put_to_storage(anonymous, upload_url, replay_wav, BROWSER_ORIGIN),
    )
    expect_status(replay_put, 200, "replayed presigned PUT")

    current_response = gateway.get(f"{UPLOADS_PATH}/{upload_id}")
    expect_status(current_response, 200, "get upload after replayed PUT")
    current = current_response.json()
    if current.get("objectVersionId") != pinned_version:
        raise RuntimeError("replayed PUT moved the pinned objectVersionId")
    if current.get("actualSizeBytes") != pinned_size:
        raise RuntimeError("replayed PUT moved the pinned actualSizeBytes")

    replay_response = gateway.post(f"{UPLOADS_PATH}/{upload_id}/complete")
    expect_status(replay_response, 200, "completion replay")
    replayed = replay_response.json()
    if (
        replayed.get("status") != "COMPLETED"
        or replayed.get("objectVersionId") != pinned_version
        or replayed.get("actualSizeBytes") != pinned_size
    ):
        raise RuntimeError("completion replay was not idempotent")

    abort_response = gateway.post(f"{UPLOADS_PATH}/{upload_id}/abort")
    expect_status(abort_response, 409, "abort completed upload")

    print(
        json.dumps(
            {
                "browserUpload": "ok",
                "uploadId": upload_id,
                "mode": intent["mode"],
                "status": completed["status"],
                "declaredSizeBytes": len(wav),
                "actualSizeBytes": pinned_size,
                "contentValidated": completed["contentValidated"],
                "objectVersionPinned": True,
                "csrfHeaderRequired": True,
                "preflightAllowedOrigin": True,
                "preflightRejectedOrigin": True,
                "anonymousAccessStatus": anonymous_get.status_code,
                "replayedPutStatus": replay_put.status_code,
                "pinnedVersionRetained": True,
                "completionReplayIdempotent": True,
                "abortCompletedStatus": abort_response.status_code,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
