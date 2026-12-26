import argparse
import os
import sys

from .auth import Services
from .config import ConfigError, Profile, config_dir, load_config, load_profile
from .server import App, build_server
from .workspace import Workspace


def _key_file_profile(path: str) -> Profile:
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        raise ConfigError("--key-file must be an absolute path")
    return Profile("key-file", path, None, [])


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="google-sa-mcp", description="Google Drive/Docs/Sheets/Slides MCP server (stdio)")
    key = p.add_mutually_exclusive_group(required=True)
    key.add_argument("--profile", help="profile name (<config dir>/profiles/NAME.json)")
    key.add_argument("--key-file", help="absolute path of the service account key JSON, instead of a profile")
    p.add_argument("--workspace", required=True, help="absolute path of the directory local files may be "
                   "read from / written to")
    args = p.parse_args(argv)
    try:
        cdir = config_dir()
        profile = load_profile(cdir, args.profile) if args.profile is not None else _key_file_profile(args.key_file)
        config = load_config(cdir)
        workspace = Workspace(args.workspace)
    except (ConfigError, ValueError) as e:
        sys.exit(f"error: {e}")
    app = App(Services(profile, cdir), config, workspace, cdir, profile.name)
    build_server(app).run("stdio")


if __name__ == "__main__":
    main()
