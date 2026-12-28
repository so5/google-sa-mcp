# Scope

## What makes this MCP different

**With a service account (SA) alone, it enables fine-grained access control built on Google Drive's sharing.**

- Authentication is an SA key only. No OAuth user tokens (no consent screen, no app review, no refresh-token expiry).
- The boundary of what can be seen or written is Google's own sharing: only folders and files shared with the SA's email address are reachable; share as "Viewer" for read-only, "Editor" for writes.

An OAuth user token reaches the user's whole Drive, so it cannot be limited per folder. This MCP uses an SA instead.

## In scope

| Target | Operations |
|---|---|
| Google Drive | list, search, read, download, export to PDF, create folders, upload, update existing files, rename, move, copy, read, write and resolve comments |
| Docs | read, edit (text, formatting, tables, page breaks, headers and footers, ...), create |
| Sheets | read, write values, add, rename and reorder tabs, formatting, conditional formatting, charts, pivot tables, named ranges, data validation, create |
| Slides | read, add and reorder slides, shapes, tables, text, speaker notes, create |

See [design.en.md](design.en.md) for the tools and their arguments.

## Deliberately not possible

Irreversible operations, and operations that would open a route to carry information out, are not implemented.

- Deleting files, changing sharing permissions, sending mail.
- Deleting a tab, sheet or slide (a person does it in the editor).
- Inserting images or video (Google would fetch an external URL); Sheets formulas that fetch external URLs.
- Changing protected ranges; external data sources.
- Viewing or restoring revision history; listing the trash.

## Constraints from Google's APIs and from service accounts

- **Creating, uploading and copying files works only inside shared drives.** An SA has no storage quota, so it cannot own files in My Drive (`403 storageQuotaExceeded`). Creating folders works in My Drive too.
  - If a person creates an empty file (spares included) and shares it with the SA as "Editor", the SA can write its content. Spare files can be put in place by renaming and moving them ([design.en.md](design.en.md)).
  - Shared drives are a Google Workspace feature; personal Gmail accounts cannot create them. All Business editions, Starter included, can create them (Starter has fewer sharing controls; [edition comparison](https://knowledge.workspace.google.com/admin/getting-started/editions/compare-business-editions), checked 2026-12-26).
  - Whether users may create them is up to the administrator: Admin console → Apps → Google Workspace → Drive and Docs → Sharing settings → Shared drive creation ([help page](https://knowledge.workspace.google.com/admin/drive/allow-users-to-create-shared-drives)). An SA's address is outside your organization, so a setting that keeps outside users out of shared drives may prevent adding it (an inference; the help page does not mention service accounts).
- Human-owned files in My Drive can be moved (the owner does not change) and their content updated.
- Suggesting-mode edits in Docs cannot be created through the API; comments are used instead.
- **Apps Script (macros) cannot be added or changed.** The Apps Script API [does not work with service accounts](https://developers.google.com/apps-script/api/concepts) (checked 2026-12-28). Have the AI write the code and paste it in yourself under Extensions → Apps Script. Read it before running it (a script runs with your permissions and can send data elsewhere).
- The layout of an existing slide cannot be changed (Google refuses it); create the slide again with the wanted layout.
- The API cannot apply a different theme to a presentation. The colors and fonts of the current theme can be changed for every slide by editing its master.
- PDF export is refused by Google above 10 MB. A spreadsheet with several tabs exports all of them into one PDF.
- Writing plain text to a Doc, Sheet or Slides file with Drive update loses formatting or fails, so it is refused; use the Docs, Sheets and Slides tools.
- An SA shared as "Commenter" can comment but cannot change content.

What has not been investigated yet is tracked in the [issues](https://github.com/so5/google-sa-mcp/issues).

## Out of scope

- Gmail and Calendar (they need OAuth user tokens).
- Domain-wide-delegation SAs.
- Other Google services (Chat, Contacts, Tasks, ...).
- Exposing over HTTP, multi-user hosting.

## Design principles

- The boundary is Google's sharing. The MCP has no extra narrowing feature (allowed folders, allowed commands). To separate scopes, use one SA per project and share only what that project needs. For read-only access, share with the SA as "Viewer".
- One exception: a built-in deny list for local files that must not be uploaded (`upload_deny`), which the config file can replace.
- Agent-neutral. Runs over stdio.
- Out-of-range operations are refused with an explanatory error, never silently ignored.

## Configuration

- **Config directory:** default `~/.config/google-sa-mcp/`, overridable with `GOOGLE_SA_MCP_CONFIG_DIR`. It holds profiles (SA key location, etc.) and the action log.
- **Profile selection:** fixed at launch by `--profile NAME`. Tools take no profile argument, so the agent cannot switch profiles.
- **Binding to projects:** each agent's per-project MCP registration carries `--profile NAME`. The same program is registered per project with a different profile. A project that needs several SAs registers them under different names.
- **Split with the bridge:** protecting the config directory and project config files, and automating registration, are agy-slack-bridge's job. The MCP knows nothing about projects or the bridge.
