"""The MCPB bundle holds what its manifest points to."""
import importlib.util
import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_bundle_holds_the_entry_point_and_package(tmp_path):
    spec = importlib.util.spec_from_file_location("mcpb_build", ROOT / "mcpb" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with zipfile.ZipFile(mod.build(tmp_path / "x.mcpb")) as z:
        names = set(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
    assert {manifest["server"]["entry_point"], "pyproject.toml", "README.md",
            "src/google_sa_mcp/__main__.py"} <= names
    used = {a[len("${user_config."):-1] for a in manifest["server"]["mcp_config"]["args"]
            if a.startswith("${user_config.")}
    assert used == set(manifest["user_config"])
