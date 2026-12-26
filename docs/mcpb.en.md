# MCPB bundle (prototype)

[日本語](mcpb.md)

A bundle in the [MCPB](https://github.com/modelcontextprotocol/mcpb) format, to install into the Claude desktop app (Mac / Windows) without a terminal. **It is a prototype and has not been tried on a real machine yet** ([#8](https://github.com/so5/google-sa-mcp/issues/8)).

## Build

Run in the repository directory. Only Python 3.11 or later is needed.

```
python3 mcpb/build.py
```

This writes `dist/google-sa-mcp.mcpb`.

## Install

First get the service account key file (JSON) and share your files with the service account ([setup guide](setup.md), Japanese). No profile is needed.

1. Open `google-sa-mcp.mcpb` with the Claude desktop app (drag it onto the extensions page in the settings).
2. Choose the service account key file and the working folder. Use a folder made for this purpose only.
3. Enable the extension.

## To check on real machines

- Whether Python and the libraries are set up automatically on first start (without installing `uv` separately)
- Whether the file and folder pickers appear
- Whether a shared document can be read
- Whether paths with spaces or non-ASCII characters work for the key file and the working folder
- Both Mac and Windows

## The key

The key file is not copied; it is read from where you chose it, so moving it breaks the setup. The action log (`actions.log`) stays in `~/.config/google-sa-mcp/` as before.
