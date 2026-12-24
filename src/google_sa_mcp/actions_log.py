"""Action log (JSON Lines, 0600). One line per tool call; content such as bodies is never recorded.
With `log_errors` in config.json, a failed call's line also carries its error message (for debugging)."""
import json
import os
import re
import sys
import time

MAX_ERROR_CHARS = 2000
# Error messages can quote parts of the request, so what looks like a credential is masked first.
SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"ya29\.[A-Za-z0-9_.\-]+"),                                    # access tokens
    re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"),       # JWTs
    re.compile(r"(?i)(?<=bearer )[A-Za-z0-9_.\-=+/]+"),
    re.compile(r"(?<=\?)[^\s\"'<>]*=[^\s\"'<>]*"),                              # URL query strings
)


def loggable(error: str) -> str:
    """Masked, then cut (in this order, so that the cut cannot leave half a secret unrecognised)."""
    for pattern in SECRETS:
        error = pattern.sub("***", error)
    return error if len(error) <= MAX_ERROR_CHARS else error[:MAX_ERROR_CHARS] + "…(cut)"


def log_action(cdir: str, profile: str, tool: str, ok: bool, target: "dict | None" = None,
               error: "str | None" = None) -> None:
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "profile": profile, "tool": tool, "ok": ok,
             "target": target or {}}
    if error is not None:
        entry["error"] = loggable(error)          # json.dumps keeps newlines escaped: one record per line
    try:
        os.makedirs(cdir, mode=0o700, exist_ok=True)
        fd = os.open(os.path.join(cdir, "actions.log"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"warning: could not write the action log ({e.__class__.__name__})", file=sys.stderr)
