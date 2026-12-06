from types import SimpleNamespace
import ssl
from urllib.error import URLError

import certifi

import deepseek_web
import http_ssl


def test_get_ssl_context_falls_back_to_certifi_when_system_paths_missing(monkeypatch):
    http_ssl.get_ssl_context.cache_clear()
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(
        ssl,
        "get_default_verify_paths",
        lambda: SimpleNamespace(cafile=None, capath=None),
    )

    recorded = {}
    sentinel = object()

    def fake_create_default_context(*, cafile=None):
        recorded["cafile"] = cafile
        return sentinel

    monkeypatch.setattr(ssl, "create_default_context", fake_create_default_context)
    ctx = http_ssl.get_ssl_context()
    assert ctx is sentinel
    assert recorded["cafile"] == certifi.where()
    http_ssl.get_ssl_context.cache_clear()


def test_get_ssl_context_respects_ssl_cert_file_env(monkeypatch):
    http_ssl.get_ssl_context.cache_clear()
    monkeypatch.setenv("SSL_CERT_FILE", "/custom/ca.pem")

    recorded = {}
    sentinel = object()

    def fake_create_default_context(*, cafile=None):
        recorded["cafile"] = cafile
        return sentinel

    monkeypatch.setattr(ssl, "create_default_context", fake_create_default_context)
    ctx = http_ssl.get_ssl_context()
    assert ctx is sentinel
    assert recorded["cafile"] is None
    http_ssl.get_ssl_context.cache_clear()


def test_is_ssl_cert_error_detects_wrapped_urlerror():
    cert_err = ssl.SSLCertVerificationError("certificate verify failed")
    wrapped = URLError(cert_err)
    assert http_ssl.is_ssl_cert_error(wrapped)
    assert not http_ssl.is_ssl_cert_error(URLError("connection refused"))


def test_deepseek_web_request_tool_uses_noredirect_and_https_handler(monkeypatch):
    handlers_seen = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"results": []}'

    class FakeOpener:
        def open(self, _req, timeout=12):
            return FakeResponse()

    def fake_build_opener(*handlers):
        handlers_seen.extend(handlers)
        return FakeOpener()

    monkeypatch.setattr(deepseek_web, "build_opener", fake_build_opener)
    payload = deepseek_web.request_tool("search", {"query": "test"}, "fake-key", retries=0)
    assert payload == {"results": []}
    assert any(isinstance(h, deepseek_web.NoRedirect) for h in handlers_seen)
    assert any(isinstance(h, deepseek_web.HTTPSHandler) for h in handlers_seen)
