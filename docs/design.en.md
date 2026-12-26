# Design

See [scope.en.md](scope.en.md) for the scope. This document describes the implemented tools, configuration and refusal conditions.
It started by carrying the behavior of `tools/gdrive_cli.py` of [agy-slack-bridge](https://github.com/so5/agy-slack-bridge) (since replaced) over to MCP tools.

## Basics

- Python (3.11 or later) with the official `mcp` SDK, over stdio. Runs on Linux, macOS and Windows (checked in CI).
- Launch: `google-sa-mcp --profile NAME --workspace DIR`. The environment variable `GOOGLE_SA_MCP_CONFIG_DIR` overrides the config directory. `--key-file <absolute path of the key>` can be given instead of a profile (used by the [MCPB bundle](mcpb.en.md)).
- `--workspace` is the range in which local files may be read or written, **required (absolute path)**. agy starts MCP servers in agy's own current directory, not the project directory, so the current directory is not relied on.

## Configuration

Layout of the config directory (default `~/.config/google-sa-mcp/`):

```
<config>/
  config.json            # global settings (optional)
  profiles/NAME.json     # profiles (how to obtain the SA key)
  actions.log            # action log (JSON Lines, 0600)
```

**Profile** (`profiles/NAME.json`; unknown keys are errors):

- `credentials.file`: path to the SA key (JSON; relative paths are relative to the config directory), or
- `credentials.command`: a command that prints the key to stdout (e.g. a password-manager CLI). Its stdout and stderr are never shown.
- Exactly one of the two.
- `credentials.paths` (optional): files whose permissions are checked and warned about.

**`config.json`** (all optional; unknown keys are errors):

| Key | Default | Meaning |
|---|---|---|
| `upload_deny.names` / `upload_deny.dirs` | below | File and folder names refused for upload. A value replaces the default rather than adding to it. Case-insensitive |
| `max_read_chars` | 200,000 | Cap on returned text; the cut is stated |
| `max_download_bytes` | 50 MB | Cap for `drive_download` and `drive_export_pdf`; above it nothing is saved |
| `max_upload_bytes` | 50 MB | Cap for `drive_upload` and `drive_update` |
| `batch_max_requests` | 100 | `requests` per `*_batch_update` call |
| `log_errors` | `false` | Keep the error message of failed calls in `actions.log` (for debugging) |

Default `upload_deny`: `.env*`, `*.pem`, `*.key`, `*.p12`, `id_rsa*`, `id_ed25519*`, `token*.json`, `*credentials*.json`, `*secret*`, `*.kdbx`, and the folders `.git`, `.venv`, `node_modules`, `.ssh`, `.aws`, `.gnupg`.

**File permissions:** on Linux and macOS a profile, `config.json` or their folder writable by others is refused, and a key file readable by others produces a warning. Windows has no such bits, so these checks are not made there (ACLs are not looked at).

**Scopes:** reads use read-only scopes (e.g. `drive.readonly`); only writes use write scopes.

## Common rules

- IDs are also accepted as Drive URLs; malformed IDs are refused.
- Local files are read and written only inside `--workspace` (symlinks resolved first). Downloads go to `<workspace>/scratch/gdrive/`.
- Deleting files and changing sharing permissions are not implemented.
- Failures are returned with `isError`. For Google API errors, status, `reason` and `message` are returned, minus secrets.
- **Retries:** reads are retried up to 3 times with exponential backoff on `429`, `5xx`, rate-limit `403` and connection errors. Writes are not retried (they could be applied twice).
- Every call appends one line to `actions.log` (time, profile, tool, success, target ID). Content is not recorded. Only with `log_errors` does a failed line also carry the error message (masked, at most 2,000 characters).
- The 11 read tools carry the MCP annotation `readOnlyHint: true` (information for display, not a safety basis).
- Tool names carry a service prefix (`drive_`, `docs_`, `sheets_`, `slides_`).

## Drive tools (16)

| Tool | Arguments | What it does |
|---|---|---|
| `drive_list` | `folder_id` | List a folder (ID, type, modified time, size, name), up to 200 |
| `drive_search` | `name`, `in_folder` (optional) | Substring search by name, up to 50 |
| `drive_meta` | `file_id` | Metadata |
| `drive_read` | `file_id` | Return as text (Docs and Slides as text, Sheets as CSV of the first tab, otherwise anything readable as text) |
| `drive_download` | `file_id` | Save to `<workspace>/scratch/gdrive/` and return the path (Docs and Slides as PDF, Sheets as xlsx) |
| `drive_export_pdf` | `file_id` | Export a Doc, Sheet or Slides file to PDF. Always the whole file; a spreadsheet includes all tabs (with several tabs, the result lists them and says to cut out the pages needed). Google refuses above 10 MB (explained as not a permission error) |
| `drive_comments_list` | `file_id` | Comments and replies, including whether resolved |
| `drive_comment_add` | `file_id`, `content` | Add a comment; works with "Commenter" sharing |
| `drive_comment_reply` | `file_id`, `comment_id`, `content` | Reply |
| `drive_comment_resolve` | `file_id`, `comment_id` | Mark resolved |
| `drive_mkdir` | `parent_id`, `name` | Create a folder, or return the existing one of that name. Works in My Drive |
| `drive_rename` | `file_id`, `name` | Rename |
| `drive_move` | `file_id`, `new_parent_id` | Move between folders (the owner does not change) |
| `drive_copy` | `file_id`, `folder_id`, `name` (optional) | Copy. **Refused unless the destination is in a shared drive** |
| `drive_upload` | `folder_id`, `local_path`, `name` (optional) | Create a new file. **Refused unless the destination is in a shared drive** |
| `drive_update` | `file_id`, `local_path` | Replace the content of a file. **Docs, Sheets, Slides and folders are refused** |

The upload source (`local_path`) must be a regular file inside `--workspace` that does not match `upload_deny`.

### When a new file is needed in My Drive

A service account (SA) has no storage quota, so in My Drive it can neither create nor copy files (it would own them). The refusal and the server instructions tell the agent:

- A person creates an empty file, shares it with the SA as Editor, and the SA writes the content. A Doc, Sheet or Slides file newly created on the web is not saved to Drive until its title is changed (until then the save status icon is not shown; checked 2026-12-26).
- If a person keeps a few **spare empty files** of each type, the agent can take one, give it its name and place with `drive_rename` and `drive_move`, and edit it, without asking each time. Keep the spare files inside a folder shared with the SA. Moving, renaming and editing in sequence has been verified on a real account (with a Slides file, 2026-12-26).

## Docs, Sheets and Slides tools (14)

Reads and common simple operations are individual tools. Detailed edits (formatting, tables, charts, adding slides, ...) go through one `*_batch_update` tool per service, which takes Google `batchUpdate` requests; **the server checks the request types against an allowlist** before sending.

| Service | Tool | What it does |
|---|---|---|
| Docs | `docs_read` | Text keeping headings, bullets and tables; `with_indexes` adds positions |
| | `docs_replace_text` | Replace every occurrence |
| | `docs_batch_update` | Apply allowed requests together |
| | `docs_create` | Create an empty document (shared drives only) |
| Sheets | `sheets_info` | Tab names, IDs, sizes |
| | `sheets_read` | Read a range |
| | `sheets_write` | Write a range (`RAW` or `USER_ENTERED`) |
| | `sheets_append` | Append rows to a table |
| | `sheets_batch_update` | Apply allowed requests together (pivot tables via `updateCells`) |
| | `sheets_create` | Create an empty spreadsheet (shared drives only) |
| Slides | `slides_read` | Slides, each element's text and object ID, the ID and text of the speaker notes, and the masters (color scheme, placeholder IDs) and layout IDs needed to change the theme |
| | `slides_replace_text` | Replace every occurrence |
| | `slides_batch_update` | Apply allowed requests together. Speaker notes are written with `insertText` / `deleteText` on the notes ID |
| | `slides_create` | Create an empty presentation (shared drives only) |

## Checks in `*_batch_update`

- Only types on the allowlist pass; **every other type is refused** (a type Google adds later does not pass silently).
- The allowlist is built into the server and cannot be configured.
- If anything is refused, nothing is applied. The reason and the allowed types are returned.

Refused **by design**:

- Deleting a tab, sheet or slide (`deleteTab`, `deleteSheet`, `deleteObject` aimed at a slide). For `deleteObject` the server reads the document to tell. When a slide was to be deleted, its page number and title are returned so a person can delete it.
- Images and video (Google would fetch an external URL, a route to carry information out).
- Adding, changing or deleting protected ranges; external data sources.
- Sheets formulas that fetch external URLs (`IMAGE`, `IMPORTDATA`, `IMPORTXML`, `IMPORTHTML`, `IMPORTFEED`, `IMPORTRANGE`), in any string at any depth of `sheets_write`, `sheets_append` and `sheets_batch_update`.

### Allowlist

**Docs:** `insertText`, `replaceAllText`, `deleteContentRange`, `updateTextStyle`, `updateParagraphStyle`, `createParagraphBullets`, `deleteParagraphBullets`, `insertTable`, `insertTableRow`, `insertTableColumn`, `deleteTableRow`, `deleteTableColumn`, `mergeTableCells`, `unmergeTableCells`, `updateTableCellStyle`, `updateTableRowStyle`, `updateTableColumnProperties`, `pinTableHeaderRows`, `insertPageBreak`, `insertSectionBreak`, `updateSectionStyle`, `updateDocumentStyle`, `createHeader`, `createFooter`, `deleteHeader`, `deleteFooter`, `createFootnote`, `createNamedRange`, `deleteNamedRange`, `replaceNamedRangeContent`, `addDocumentTab`, `updateDocumentTabProperties`

**Sheets:** `updateCells`, `repeatCell`, `appendCells`, `appendDimension`, `insertDimension`, `insertRange`, `deleteDimension`, `deleteRange`, `updateDimensionProperties`, `moveDimension`, `autoResizeDimensions`, `mergeCells`, `unmergeCells`, `updateBorders`, `setDataValidation`, `addConditionalFormatRule`, `updateConditionalFormatRule`, `deleteConditionalFormatRule`, `addNamedRange`, `updateNamedRange`, `deleteNamedRange`, `addSheet`, `updateSheetProperties`, `duplicateSheet`, `addChart`, `updateChartSpec`, `updateEmbeddedObjectPosition`, `updateEmbeddedObjectBorder`, `deleteEmbeddedObject`, `updateSpreadsheetProperties`, `sortRange`, `findReplace`, `copyPaste`, `cutPaste`, `pasteData`, `textToColumns`, `trimWhitespace`, `deleteDuplicates`, `addBanding`, `updateBanding`, `deleteBanding`, `setBasicFilter`, `clearBasicFilter`, `addFilterView`, `updateFilterView`, `deleteFilterView`, `addSlicer`, `updateSlicerSpec`, `addDimensionGroup`, `updateDimensionGroup`, `deleteDimensionGroup`

**Slides:** `createSlide`, `updateSlidesPosition`, `duplicateObject`, `createShape`, `createTable`, `createLine`, `createSheetsChart`, `replaceAllShapesWithSheetsChart`, `refreshSheetsChart`, `insertText`, `deleteText`, `replaceAllText`, `updateTextStyle`, `updateParagraphStyle`, `createParagraphBullets`, `deleteParagraphBullets`, `updateShapeProperties`, `updateLineProperties`, `updateLineCategory`, `rerouteLine`, `updatePageProperties`, `updateSlideProperties`, `updatePageElementTransform`, `updatePageElementAltText`, `updatePageElementsZOrder`, `groupObjects`, `ungroupObjects`, `insertTableRows`, `insertTableColumns`, `deleteTableRow`, `deleteTableColumn`, `mergeTableCells`, `unmergeTableCells`, `updateTableCellProperties`, `updateTableBorderProperties`, `updateTableColumnProperties`, `updateTableRowProperties`, `deleteObject` (page elements only)

`createSheetsChart` and `replaceAllShapesWithSheetsChart` take another spreadsheet's ID; they can only read what is shared with the SA, so they are allowed.

## Contract with the bridge (agy-slack-bridge)

- The bridge writes `--profile NAME` and `--workspace <absolute project path>` into each project's MCP registration.
- The permission unit is `mcp(server-name/tool-name)`. Read tools (`drive_list`, `drive_search`, `drive_meta`, `drive_read`, `drive_download`, `drive_export_pdf`, `drive_comments_list`, `docs_read`, `sheets_info`, `sheets_read`, `slides_read`) can be permanently allowed; write tools can require per-call approval.
- Tool and argument names (`folder_id`, `file_id`, `local_path`, ...) appear on the bridge's approval buttons; changes must be communicated to the bridge side.
- The bridge protects the MCP config directory, the install directory and the project config files.
