"""The server as a client starts it: a real process speaking MCP over stdio. No Google access."""
import asyncio
import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@pytest.mark.parametrize("key_file", [False, True])
def test_server_starts_over_stdio_and_lists_its_tools(tmp_path, key_file):
    cdir, work = tmp_path / "config", tmp_path / "work space"
    (cdir / "profiles").mkdir(parents=True)
    work.mkdir()
    cdir.chmod(0o700)
    (cdir / "profiles").chmod(0o700)
    profile = cdir / "profiles" / "default.json"
    profile.write_text(json.dumps({"credentials": {"file": "sa-key.json"}}), encoding="utf-8")
    profile.chmod(0o600)
    key = ["--key-file", str(cdir / "sa-key.json")] if key_file else ["--profile", "default"]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "google_sa_mcp", *key, "--workspace", str(work)],
        env={**os.environ, "GOOGLE_SA_MCP_CONFIG_DIR": str(cdir)})

    async def names():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return {t.name for t in (await session.list_tools()).tools}

    found = asyncio.run(asyncio.wait_for(names(), 60))
    assert {"drive_list", "docs_read", "sheets_read", "slides_read"} <= found and len(found) == 30
