import importlib.util
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import requests

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "smoke_browser_login", ROOT / "scripts/smoke_browser_login.py"
)
assert SPEC is not None and SPEC.loader is not None
smoke_browser_login = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke_browser_login)


class FakeSession:
    def __init__(self, responses: dict[str, requests.Response]) -> None:
        self.responses = responses
        self.requested: list[str] = []

    def get(self, url: str, **kwargs) -> requests.Response:
        self.requested.append(url)
        return self.responses[url]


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
