"""MCP server: tool registration. Logic lives in drive.py / office.py; checks in policy.py."""
import functools
from dataclasses import dataclass
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from . import drive, office
from .actions_log import log_action
from .auth import Services
from .config import Config, ConfigError
from .errors import ToolError, api_error_message
from .workspace import Workspace


def _d(text: str):
    return Field(description=text)


# Argument descriptions: the schema is all an agent sees, so each one says what the value is and what it is not.
FileId = Annotated[str, _d("ID of the file or folder, or its Drive URL.")]
FolderId = Annotated[str, _d("ID of the folder, or its Drive URL.")]
DocId = Annotated[str, _d("ID of the Google Doc, or its URL.")]
SheetId = Annotated[str, _d("ID of the Google Sheet, or its URL.")]
SlidesId = Annotated[str, _d("ID of the Google Slides file, or its URL.")]
CommentId = Annotated[str, _d("Full comment ID from drive_comments_list or drive_comment_add, with its prefix (e.g. \"doco.XXXX\").")]
LocalPath = Annotated[str, _d("Path of a file inside the workspace (relative to the workspace root, or absolute under it).")]
Find = Annotated[str, _d("Exact text to find (plain text, not a regular expression).")]
Replace = Annotated[str, _d("Text to put in its place.")]
MatchCase = Annotated[bool, _d("Case-sensitive match when true (default).")]
A1Range = Annotated[str, _d("A1 range with the tab name, e.g. 'Sheet1!A1:C10'.")]
Values = Annotated[list[list], _d("Rows of cell values, e.g. [[\"a\", 1], [\"b\", 2]].")]
InputOption = Annotated[str, _d("RAW stores values as given; USER_ENTERED parses them like typing in the UI (formulas, dates).")]


@dataclass
class App:
    services: Services
    config: Config
    workspace: Workspace
    config_dir: str
    profile_name: str


def _guarded(app: App, name: str, fn):
    """Turn failures into agent-readable ToolErrors (no secrets) and record every call."""

    @functools.wraps(fn)
    def inner(*args, **kwargs):
        target = {k: v for k, v in kwargs.items() if k.endswith("_id") and isinstance(v, str)}
        def failed(message: str) -> str:
            log_action(app.config_dir, app.profile_name, name, False, target,
                       message if app.config.log_errors else None)
            return message

        try:
            result = fn(*args, **kwargs)
        except ToolError as e:
            failed(str(e))
            raise
        except ConfigError as e:
            raise ToolError(failed(f"configuration problem: {e}")) from None
        except Exception as e:  # noqa: BLE001 - mapped below, anything unknown is re-raised as a crash
            from google.auth.exceptions import RefreshError
            from googleapiclient.errors import HttpError

            if isinstance(e, HttpError):
                raise ToolError(failed(api_error_message(e))) from None
            if isinstance(e, RefreshError):
                raise ToolError(failed("could not get an access token for the service account; check the key in "
                                       "the profile (it may be disabled or deleted)")) from None
            failed(f"{e.__class__.__name__}: {e}")
            raise
        log_action(app.config_dir, app.profile_name, name, True, target)
        return result

    return inner


def build_server(app: App) -> MCPServer:
    mcp = MCPServer("google-sa-mcp", instructions=(
        "Google Drive, Docs, Sheets and Slides for a service account. The service account sees only what a human "
        "shared with it. It has no storage quota: it cannot create files in My Drive (creating/copying works only "
        "in a shared drive); ask a human to create an empty file and share it as Editor, or, if they keep spare "
        "empty files for this, rename and move one of those. Docs, Sheets and Slides "
        "files are edited with the docs_*, sheets_* and slides_* tools, not drive_update. Apps Script cannot be "
        "added to or changed in a file (the Apps Script API does not work with service accounts): when a script is "
        "wanted, give the user the code and the steps to paste it in (Extensions > Apps Script) and let them read it "
        "before running it; consider whether a formula would do instead."))

    def tool(fn=None, *, read: bool):
        def register(f):
            wrapped = _guarded(app, f.__name__, f)
            mcp.tool(annotations=ToolAnnotations(read_only_hint=read, destructive_hint=False if read else None))(
                wrapped)
            return f

        return register(fn) if fn else register

    # --- Drive ---
    @tool(read=True)
    def drive_list(folder_id: FolderId) -> str:
        """List a Drive folder (ID, type, modified time, size, name). folder_id may be a Drive URL."""
        return drive.list_folder(app, folder_id)

    @tool(read=True)
    def drive_search(
        name: Annotated[str, _d("One word or fragment to look for inside file names (Drive's 'name contains' "
                                "match). Not a Drive search query: operators such as OR, AND, quotes, 'name contains' "
                                "or 'fullText' are not supported and would be searched literally.")],
        in_folder: Annotated[str | None, _d("Search only inside this folder (ID or Drive URL). Direct children only, "
                                            "no subfolders. Omit to search everywhere the service account can see.")] = None,
    ) -> str:
        """Search files by a substring of the name, optionally inside one folder. Only the name is searched, with one
        word or fragment per call; there is no Drive query syntax and no OR. To look for several words, call this
        tool once per word. Returns up to 50 matches."""
        return drive.search(app, name, in_folder)

    @tool(read=True)
    def drive_meta(file_id: FileId) -> str:
        """Metadata of a file or folder."""
        return drive.meta(app, file_id)

    @tool(read=True)
    def drive_read(file_id: FileId) -> str:
        """Read a file as text (Docs and Slides as text, Sheets as CSV (first tab only), other text files as is)."""
        return drive.read(app, file_id)

    @tool(read=True)
    def drive_download(file_id: FileId) -> str:
        """Save a file into <workspace>/scratch/gdrive/ and return the path (Docs/Slides as PDF, Sheets as xlsx)."""
        return drive.download(app, file_id)

    @tool(read=True)
    def drive_export_pdf(file_id: FileId) -> str:
        """Export a Google Doc, Sheet or Slides file to PDF in <workspace>/scratch/gdrive/ and return the path.
        Always the whole file: there is no per-page, per-slide or per-tab export, so cut the pages you need from
        the PDF. Google refuses above 10 MB."""
        return drive.export_pdf(app, file_id)

    @tool(read=True)
    def drive_comments_list(file_id: FileId) -> str:
        """List the comments and replies of a file (including resolved ones)."""
        return drive.comments_list(app, file_id)

    @tool(read=False)
    def drive_comment_add(file_id: FileId, content: Annotated[str, _d("Text of the comment.")]) -> str:
        """Add a comment to a file (use this instead of suggestion-mode edits). Works with Commenter sharing.
        Returns the comment ID (e.g. "doco.XXXX"); pass the whole ID, prefix included, to reply/resolve."""
        return drive.comment_add(app, file_id, content)

    @tool(read=False)
    def drive_comment_reply(file_id: FileId, comment_id: CommentId, content: Annotated[str, _d("Text of the reply.")]) -> str:
        """Reply to a comment. comment_id is the full ID from drive_comments_list or drive_comment_add (with its prefix)."""
        return drive.comment_reply(app, file_id, comment_id, content)

    @tool(read=False)
    def drive_comment_resolve(file_id: FileId, comment_id: CommentId) -> str:
        """Mark a comment as resolved."""
        return drive.comment_resolve(app, file_id, comment_id)

    @tool(read=False)
    def drive_mkdir(parent_id: Annotated[str, _d("ID of the parent folder, or its Drive URL.")], name: Annotated[str, _d("Name of the new folder.")]) -> str:
        """Create a folder (returns the existing one if the name exists). Works in My Drive too."""
        return drive.mkdir(app, parent_id, name)

    @tool(read=False)
    def drive_rename(file_id: FileId, name: Annotated[str, _d("The new name.")]) -> str:
        """Rename a file or folder."""
        return drive.rename(app, file_id, name)

    @tool(read=False)
    def drive_move(file_id: FileId, new_parent_id: Annotated[str, _d("ID of the destination folder, or its Drive URL.")]) -> str:
        """Move a file or folder to another folder."""
        return drive.move(app, file_id, new_parent_id)

    @tool(read=False)
    def drive_copy(file_id: FileId, folder_id: Annotated[str, _d("ID of the destination folder in a shared drive, or its URL.")], name: Annotated[str | None, _d("Name of the copy. Omit to keep the original name.")] = None) -> str:
        """Copy a file into a folder of a shared drive (the copy is owned by the service account, which has no
        storage quota, so copying into My Drive fails)."""
        return drive.copy(app, file_id, folder_id, name)

    @tool(read=False)
    def drive_upload(folder_id: Annotated[str, _d("ID of the destination folder in a shared drive, or its URL.")], local_path: LocalPath, name: Annotated[str | None, _d("Name in Drive. Omit to use the file name.")] = None) -> str:
        """Upload a new file from the workspace. Works only when the folder is in a shared drive."""
        return drive.upload(app, folder_id, local_path, name)

    @tool(read=False)
    def drive_update(file_id: FileId, local_path: LocalPath) -> str:
        """Replace the content of an existing non-Google-format file with a file from the workspace."""
        return drive.update(app, file_id, local_path)

    # --- Docs ---
    @tool(read=True)
    def docs_read(document_id: DocId, with_indexes: Annotated[bool, _d("Add [start-end] positions to each paragraph, for building docs_batch_update requests.")] = False) -> str:
        """Read a Google Doc as text keeping headings (#), bullets (-) and tables. with_indexes adds [start-end]
        positions for use in docs_batch_update."""
        return office.docs_read(app, document_id, with_indexes)

    @tool(read=False)
    def docs_replace_text(document_id: DocId, find: Find, replace: Replace, match_case: MatchCase = True) -> str:
        """Replace every occurrence of a string in a Google Doc."""
        return office.docs_replace_text(app, document_id, find, replace, match_case)

    @tool(read=False)
    def docs_batch_update(document_id: DocId, requests: Annotated[list[dict], _d("Docs API batchUpdate request objects, e.g. [{\"insertText\": {\"location\": {\"index\": 1}, \"text\": \"Hi\"}}].")]) -> str:
        """Apply Docs API batchUpdate requests (formatting, tables, bullets, headers/footers, named ranges ...).
        Only an allowlist of request types is accepted; deleting tabs and images are refused."""
        return office.docs_batch_update(app, document_id, requests)

    @tool(read=False)
    def docs_create(folder_id: Annotated[str, _d("ID of the folder in a shared drive, or its URL.")], name: Annotated[str, _d("Title of the new document.")]) -> str:
        """Create an empty Google Doc in a shared-drive folder."""
        return drive.create_native(app, "document", folder_id, name)

    # --- Sheets ---
    @tool(read=True)
    def sheets_info(spreadsheet_id: SheetId) -> str:
        """Title and sheets (tabs: ID, name, size) of a spreadsheet."""
        return office.sheets_info(app, spreadsheet_id)

    @tool(read=True)
    def sheets_read(spreadsheet_id: SheetId, range: A1Range) -> str:
        """Read values of an A1 range such as 'Sheet1!A1:C10'. Values come back as displayed text (numbers as strings)."""
        return office.sheets_read(app, spreadsheet_id, range)

    @tool(read=False)
    def sheets_write(spreadsheet_id: SheetId, range: A1Range, values: Values, value_input_option: InputOption = "RAW") -> str:
        """Write a 2-D list of values to an A1 range (RAW or USER_ENTERED). Formulas that fetch external URLs
        (IMAGE, IMPORT*) are refused."""
        return office.sheets_write(app, spreadsheet_id, range, values, value_input_option)

    @tool(read=False)
    def sheets_append(spreadsheet_id: SheetId, range: Annotated[str, _d("A1 range of (or inside) the table to append to, with the tab name, e.g. 'Sheet1!A1'.")], values: Values, value_input_option: InputOption = "RAW") -> str:
        """Append rows after the table found at the range."""
        return office.sheets_append(app, spreadsheet_id, range, values, value_input_option)

    @tool(read=False)
    def sheets_batch_update(spreadsheet_id: SheetId, requests: Annotated[list[dict], _d("Sheets API batchUpdate request objects, e.g. [{\"repeatCell\": {...}}].")]) -> str:
        """Apply Sheets API batchUpdate requests (formatting, conditional formatting, merge, tabs, charts, named
        ranges, data validation, pivot tables via updateCells ...). Only an allowlist of request types is
        accepted; deleting sheets is refused."""
        return office.sheets_batch_update(app, spreadsheet_id, requests)

    @tool(read=False)
    def sheets_create(folder_id: Annotated[str, _d("ID of the folder in a shared drive, or its URL.")], name: Annotated[str, _d("Title of the new spreadsheet.")]) -> str:
        """Create an empty Google Sheet in a shared-drive folder."""
        return drive.create_native(app, "spreadsheet", folder_id, name)

    # --- Slides ---
    @tool(read=True)
    def slides_read(presentation_id: SlidesId) -> str:
        """List the slides with object IDs and the text of each element, including each slide's speaker notes.
        To write notes, send insertText to the speaker notes objectId with slides_batch_update (to replace
        existing notes, send deleteText with textRange type ALL first; not when they are empty).
        The masters and layouts follow the slides. To restyle every slide, edit the master with
        slides_batch_update: colors with updatePageProperties (fields "colorScheme", all 12 listed colors, each
        {type, color: {red, green, blue}}), fonts with updateTextStyle on its placeholders. Switching to another
        theme is not possible through the API."""
        return office.slides_read(app, presentation_id)

    @tool(read=False)
    def slides_replace_text(presentation_id: SlidesId, find: Find, replace: Replace, match_case: MatchCase = True) -> str:
        """Replace every occurrence of a string in a presentation."""
        return office.slides_replace_text(app, presentation_id, find, replace, match_case)

    @tool(read=False)
    def slides_batch_update(presentation_id: SlidesId, requests: Annotated[list[dict], _d("Slides API batchUpdate request objects, e.g. [{\"createSlide\": {...}}].")]) -> str:
        """Apply Slides API batchUpdate requests (add/reorder slides, shapes, tables, text, charts ...). Only an
        allowlist of request types is accepted; images are refused. Slides themselves cannot be deleted
        (deleteObject works on shapes, tables and other page elements only): ask a person to delete a slide in
        the Google Slides editor, giving its page number and title."""
        return office.slides_batch_update(app, presentation_id, requests)

    @tool(read=False)
    def slides_create(folder_id: Annotated[str, _d("ID of the folder in a shared drive, or its URL.")], name: Annotated[str, _d("Title of the new presentation.")]) -> str:
        """Create an empty Google Slides file in a shared-drive folder."""
        return drive.create_native(app, "presentation", folder_id, name)

    return mcp
