"""Google API clients for a service account. Read tools use read-only scopes; write tools use write scopes."""
import threading

from googleapiclient.http import HttpRequest

from .config import Profile, fetch_credential_info

SCOPES = {
    "drive": ("https://www.googleapis.com/auth/drive.readonly", "https://www.googleapis.com/auth/drive"),
    "docs": ("https://www.googleapis.com/auth/documents.readonly", "https://www.googleapis.com/auth/documents"),
    "sheets": ("https://www.googleapis.com/auth/spreadsheets.readonly",
               "https://www.googleapis.com/auth/spreadsheets"),
    "slides": ("https://www.googleapis.com/auth/presentations.readonly",
               "https://www.googleapis.com/auth/presentations"),
}
API = {"drive": ("drive", "v3"), "docs": ("docs", "v1"), "sheets": ("sheets", "v4"), "slides": ("slides", "v1")}
# Reads are repeated (exponential backoff) on 429, 5xx, rate-limit 403s and connection errors. Writes are not:
# a batchUpdate or create that did go through would be applied twice.
READ_RETRIES = 3


class ReadRequest(HttpRequest):
    def execute(self, http=None, num_retries=READ_RETRIES):
        return super().execute(http=http, num_retries=num_retries)


class Services:
    """Builds (and caches) API clients. The key is fetched once, on first use.

    The cache is per thread: tools run in worker threads, and a client's HTTP connection (httplib2) is not
    thread-safe. Shared, two calls at once broke the connection or crashed the process."""

    def __init__(self, profile: Profile, cdir: str):
        self._profile, self._cdir = profile, cdir
        self._info = None
        self._info_lock = threading.Lock()
        self._local = threading.local()

    def get(self, service: str, write: bool = False):
        key = (service, write)
        cache = self._local.__dict__.setdefault("cache", {})
        if key not in cache:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            with self._info_lock:
                if self._info is None:
                    self._info = fetch_credential_info(self._profile, self._cdir)
            creds = service_account.Credentials.from_service_account_info(
                self._info, scopes=[SCOPES[service][1 if write else 0]])
            name, version = API[service]
            cache[key] = build(name, version, credentials=creds, cache_discovery=False,
                                     requestBuilder=HttpRequest if write else ReadRequest)
        return cache[key]
