"""Reads are retried on 429 / 5xx; writes are sent once."""
from unittest.mock import patch

import pytest
from googleapiclient.errors import HttpError
from googleapiclient.http import HttpMockSequence, HttpRequest

from google_sa_mcp import auth


def request(cls, statuses):
    http = HttpMockSequence([({"status": str(s)}, b"{}") for s in statuses])
    req = cls(http, lambda resp, content: content, "https://example.invalid/", method="GET")
    req._sleep = lambda seconds: None
    return req


def test_a_read_is_retried_and_a_write_is_not():
    assert request(auth.ReadRequest, [429, 503, 200]).execute() == b"{}"
    with pytest.raises(HttpError):
        request(auth.ReadRequest, [500] * 4).execute()
    with pytest.raises(HttpError):
        request(HttpRequest, [429, 200]).execute()


def test_only_read_only_clients_retry(tmp_path):
    services = auth.Services(auth.Profile("p", "k", None, []), str(tmp_path))
    services._info = {}
    seen = {}
    with patch("google.oauth2.service_account.Credentials.from_service_account_info"), \
            patch("googleapiclient.discovery.build", side_effect=lambda *a, **kw: seen.update(kw)):
        services.get("docs")
        assert seen["requestBuilder"] is auth.ReadRequest
        services.get("docs", write=True)
        assert seen["requestBuilder"] is HttpRequest
