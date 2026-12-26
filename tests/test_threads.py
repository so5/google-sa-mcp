"""Tools run in worker threads; an HTTP connection must not be shared between them."""
import threading
from concurrent.futures import ThreadPoolExecutor

from google_sa_mcp import auth


def test_each_thread_gets_its_own_client_and_the_key_is_read_once(monkeypatch):
    fetched, built = [], []
    monkeypatch.setattr(auth, "fetch_credential_info", lambda p, c: fetched.append(1) or {})
    monkeypatch.setattr("google.oauth2.service_account.Credentials.from_service_account_info",
                        lambda info, scopes: None)
    monkeypatch.setattr("googleapiclient.discovery.build", lambda *a, **k: built.append(1) or object())
    services = auth.Services(None, "")
    both = threading.Barrier(2)

    def get(_):
        both.wait(10)
        first = services.get("drive")
        assert services.get("drive") is first
        return first

    with ThreadPoolExecutor(2) as ex:
        a, b = ex.map(get, range(2))
    assert a is not b and len(fetched) == 1 and len(built) == 2
