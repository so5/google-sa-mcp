"""Builds dist/google-sa-mcp.mcpb (a zip file) from this repository. Needs only Python."""
import json
import pathlib
import tomllib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def build(out: "pathlib.Path | None" = None) -> pathlib.Path:
    manifest = (ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if json.loads(manifest)["version"] != project["version"]:
        raise SystemExit("mcpb/manifest.json and pyproject.toml have different versions")
    files = {"manifest.json": ROOT / "mcpb" / "manifest.json", "server.py": ROOT / "mcpb" / "server.py"}
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        files[name] = ROOT / name
    for path in sorted((ROOT / "src").rglob("*.py")):
        files[path.relative_to(ROOT).as_posix()] = path
    out = out or ROOT / "dist" / "google-sa-mcp.mcpb"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files.items():
            z.write(path, name)
    return out


if __name__ == "__main__":
    print(build())
