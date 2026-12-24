import importlib.util
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "smoke_browser_login", ROOT / "scripts/smoke_browser_login.py"
)
assert SPEC is not None and SPEC.loader is not None
smoke_browser_login = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke_browser_login)


class FakeSession:
    def __init__(
        self,
        responses: dict[str, requests.Response],
        post_responses: dict[str, requests.Response] | None = None,
    ) -> None:
        self.responses = responses
        self.post_responses = post_responses or {}
        self.requested: list[str] = []
        self.posted: list[tuple[str, dict]] = []

    def get(self, url: str, **kwargs) -> requests.Response:
        self.requested.append(url)
        return self.responses[url]

    def post(self, url: str, **kwargs) -> requests.Response:
        self.posted.append((url, kwargs))
        return self.post_responses[url]


def html_response(url: str, html: str) -> requests.Response:
    response = requests.Response()
    response.url = url
    response.status_code = 200
    response._content = html.encode()
    response.encoding = "utf-8"
    return response


def test_direct_keycloak_form_needs_no_additional_navigation() -> None:
    response = html_response(
        "http://localhost:8100/auth/realms/protokollpal/login",
        '<form id="kc-form-login" action="/authenticate"></form>',
    )
    session = FakeSession({})

    login_response, form = smoke_browser_login.discover_login(session, response)

    assert login_response is response
    assert form is not None
    assert session.requested == []


def test_spring_login_page_follows_same_gateway_oauth2_link() -> None:
    authorization_url = "http://localhost:8080/oauth2/authorization/sso"
    keycloak_response = html_response(
        "http://localhost:8100/auth/realms/protokollpal/login",
        '<form id="kc-form-login" action="/authenticate"></form>',
    )
    session = FakeSession({authorization_url: keycloak_response})
    spring_response = html_response(
        "http://localhost:8080/login",
        '<a href="/oauth2/authorization/sso">Log in with sso</a>',
    )

    login_response, form = smoke_browser_login.discover_login(session, spring_response)

    assert login_response is keycloak_response
    assert form is not None
    assert session.requested == [authorization_url]


def test_external_oauth2_link_is_not_followed() -> None:
    session = FakeSession({})
    response = html_response(
        "http://localhost:8080/login",
        '<a href="https://example.invalid/oauth2/authorization/sso">Log in</a>',
    )

    login_response, form = smoke_browser_login.discover_login(session, response)

    assert login_response is response
    assert form is None
    assert session.requested == []


def test_secure_cookie_policy_only_relaxes_loopback_http() -> None:
    policy = smoke_browser_login.LoopbackSecureCookiePolicy()
    cookie = SimpleNamespace(secure=True)

    assert policy.return_ok_secure(cookie, urllib.request.Request("http://localhost:8100/auth"))
    assert policy.return_ok_secure(cookie, urllib.request.Request("http://127.0.0.1:8100/auth"))
    assert not policy.return_ok_secure(cookie, urllib.request.Request("http://example.com/auth"))
    assert policy.return_ok_secure(cookie, urllib.request.Request("https://example.com/auth"))


def test_create_session_uses_loopback_cookie_policy() -> None:
    session = smoke_browser_login.create_session()
    try:
        assert isinstance(
            session.cookies.get_policy(),
            smoke_browser_login.LoopbackSecureCookiePolicy,
        )
    finally:
        session.close()


def test_login_posts_demo_credentials_to_the_form_action() -> None:
    authorization_url = "http://localhost:8080/oauth2/authorization/sso"
    action_url = "http://localhost:8100/auth/realms/protokollpal/login-authenticate"
    keycloak_response = html_response(
        "http://localhost:8100/auth/realms/protokollpal/login",
        '<form id="kc-form-login" action="/auth/realms/protokollpal/login-authenticate">'
        '<input type="hidden" name="credentialId" value="hidden-value"/></form>',
    )
    final_response = html_response(action_url, "<html>logged in</html>")
    session = FakeSession(
        {
            "http://localhost:8080/": html_response(
                "http://localhost:8080/",
                '<a href="/oauth2/authorization/sso">Log in with sso</a>',
            ),
            authorization_url: keycloak_response,
        },
        {action_url: final_response},
    )

    result = smoke_browser_login.login(session)

    assert result is final_response
    assert session.requested == ["http://localhost:8080/", authorization_url]
    assert len(session.posted) == 1
    url, kwargs = session.posted[0]
    assert url == action_url
    assert kwargs["data"]["username"] == smoke_browser_login.USERNAME
    assert kwargs["data"]["password"] == smoke_browser_login.PASSWORD
    assert kwargs["data"]["credentialId"] == "hidden-value"


def test_login_raises_when_keycloak_returns_the_login_form_again() -> None:
    action_url = "http://localhost:8100/auth/realms/protokollpal/login-authenticate"
    keycloak_response = html_response(
        "http://localhost:8100/auth/realms/protokollpal/login",
        '<form id="kc-form-login" action="/auth/realms/protokollpal/login-authenticate"></form>',
    )
    session = FakeSession(
        {
            "http://localhost:8080/": keycloak_response,
        },
        {action_url: html_response(action_url, '<form id="kc-form-login"></form>')},
    )

    with pytest.raises(RuntimeError, match="rejected the demo login"):
        smoke_browser_login.login(session)


def test_login_raises_when_no_keycloak_form_is_reachable() -> None:
    session = FakeSession(
        {
            "http://localhost:8080/": html_response("http://localhost:8080/", "<html></html>"),
            "http://localhost:8080/api/backend/v1/status": html_response(
                "http://localhost:8080/api/backend/v1/status", "{}"
            ),
        }
    )

    with pytest.raises(RuntimeError, match="Could not start browser login"):
        smoke_browser_login.login(session)


def test_loopback_session_sends_secure_cookie_over_http() -> None:
    received_cookie_names: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/set":
                self.send_response(200)
                self.send_header("Set-Cookie", "SESSION=test-value; Path=/")
                self.send_header(
                    "Set-Cookie",
                    "AUTH_SESSION_ID=test-value; Secure; Path=/; SameSite=None",
                )
                self.end_headers()
                return

            cookie_header = self.headers.get("Cookie", "")
            names = {
                part.split("=", 1)[0].strip() for part in cookie_header.split(";") if part.strip()
            }
            received_cookie_names.extend(names)
            required_names = {"AUTH_SESSION_ID", "SESSION"}
            self.send_response(200 if required_names <= names else 400)
            self.end_headers()

        def log_message(self, _format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    session = smoke_browser_login.create_session()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        assert session.get(f"{base_url}/set", timeout=5).status_code == 200

        response = session.get(f"{base_url}/check", timeout=5)

        assert response.status_code == 200
        assert set(received_cookie_names) == {"AUTH_SESSION_ID", "SESSION"}
    finally:
        session.close()
        server.shutdown()
        thread.join()
        server.server_close()
