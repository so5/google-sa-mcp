import asyncio
import json
import os
from unittest.mock import MagicMock

import httplib2
import pytest
from googleapiclient.errors import HttpError

from google_sa_mcp import drive, office
from google_sa_mcp.config import Config
from google_sa_mcp.errors import ToolError, api_error_message
from google_sa_mcp.server import App, build_server
from google_sa_mcp.workspace import Workspace

FID = "1AbCdEfGhIjKlMnOpQrStUv"
DEST = "1ZyXwVuTsRqPoNmLkJiHgFe"


class FakeServices:
    def __init__(self, **svcs):
        self.svcs, self.calls = svcs, []

    def get(self, name, write=False):
        self.calls.append((name, write))
        return self.svcs[name]


def make_app(tmp_path, **svcs):
    return App(FakeServices(**svcs), Config(), Workspace(str(tmp_path)), str(tmp_path / "cfg"), "p")


def drive_service(parent_meta):
    svc = MagicMock()
    svc.files().get().execute.return_value = parent_meta
    svc.files().create().execute.return_value = {"id": "new1", "name": "n"}
    svc.files().copy().execute.return_value = {"id": "new2", "name": "n"}
    return svc


MY = {"id": DEST, "mimeType": drive.FOLDER_MIME}
SHARED = {"id": DEST, "mimeType": drive.FOLDER_MIME, "driveId": "0Axx"}


def test_create_copy_upload_refused_in_my_drive(tmp_path):
    svc = drive_service(MY)
    app = make_app(tmp_path, drive=svc)
    (tmp_path / "a.txt").write_text("x")
    svc.files().create.reset_mock()
    svc.files().copy.reset_mock()
    for call in (lambda: drive.create_native(app, "document", DEST, "n"), lambda: drive.copy(app, FID, DEST),
                 lambda: drive.upload(app, DEST, "a.txt")):
        with pytest.raises(ToolError, match="My Drive"):
            call()
    svc.files().create.assert_not_called()
    svc.files().copy.assert_not_called()


def test_create_copy_upload_in_shared_drive(tmp_path):
    svc = drive_service(SHARED)
    app = make_app(tmp_path, drive=svc)
    (tmp_path / "a.txt").write_text("x")
    assert "new1" in drive.create_native(app, "spreadsheet", DEST, "n")
    assert svc.files().create.call_args.kwargs["body"]["mimeType"] == "application/vnd.google-apps.spreadsheet"
    assert "new2" in drive.copy(app, FID, DEST, "copy")
    assert svc.files().copy.call_args.kwargs["body"] == {"parents": [DEST], "name": "copy"}
    assert "new1" in drive.upload(app, DEST, "a.txt")


def test_update_refuses_native_and_folder(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    for mime in ("application/vnd.google-apps.document", drive.FOLDER_MIME):
        svc = drive_service({"name": "n", "mimeType": mime})
        with pytest.raises(ToolError):
            drive.update(make_app(tmp_path, drive=svc), FID, "a.txt")
        svc.files().update.assert_not_called()


def test_move_removes_old_parents(tmp_path):
    svc = drive_service({"parents": ["p1", "p2"]})
    svc.files().update().execute.return_value = {"id": FID, "name": "n"}
    drive.move(make_app(tmp_path, drive=svc), FID, DEST)
    kw = svc.files().update.call_args.kwargs
    assert kw["addParents"] == DEST and kw["removeParents"] == "p1,p2"
    with pytest.raises(ToolError):
        drive.move(make_app(tmp_path, drive=svc), FID, FID)


def test_comments(tmp_path):
    svc = MagicMock()
    svc.replies().create().execute.return_value = {"id": "r1"}
    app = make_app(tmp_path, drive=svc)
    drive.comment_resolve(app, FID, "c1")
    assert svc.replies().create.call_args.kwargs["body"] == {"action": "resolve"}
    assert ("drive", True) in app.services.calls
    svc.comments().list().execute.return_value = {"comments": [{"id": "c1", "content": "hi"}]}
    assert "hi" in drive.comments_list(app, FID)


def test_export_pdf_rejects_non_native_and_saves(tmp_path, monkeypatch):
    svc = drive_service({"name": "t.txt", "mimeType": "text/plain"})
    with pytest.raises(ToolError, match="drive_download"):
        drive.export_pdf(make_app(tmp_path, drive=svc), FID)
    svc = drive_service({"name": "Report", "mimeType": "application/vnd.google-apps.spreadsheet"})
    monkeypatch.setattr(drive, "_download", lambda req: b"%PDF-1")
    path = drive.export_pdf(make_app(tmp_path, drive=svc), FID).splitlines()[0]
    assert path.endswith(os.path.join("scratch", "gdrive", "Report.pdf")) and open(path, "rb").read() == b"%PDF-1"


def test_export_pdf_says_a_spreadsheet_comes_whole(tmp_path, monkeypatch):
    drv = drive_service({"name": "Report", "mimeType": drive.NATIVE_MIMES["spreadsheet"]})
    monkeypatch.setattr(drive, "_download", lambda req: b"%PDF-1")
    sheets = MagicMock()
    execute = sheets.spreadsheets().get().execute
    app = make_app(tmp_path, drive=drv, sheets=sheets)
    execute.return_value = {"sheets": [{"properties": {"title": "Jan"}},
                                       {"properties": {"title": "Feb", "hidden": True}}]}
    out = drive.export_pdf(app, FID)
    assert 'no per-tab export. Tabs in order: "Jan", "Feb" (hidden, may be left out).' in out
    execute.return_value = {"sheets": [{"properties": {"title": "Jan"}}]}
    assert "Note" not in drive.export_pdf(app, FID)
    execute.side_effect = RuntimeError("boom")
    out = drive.export_pdf(app, FID)
    assert "no per-tab export" in out and "Tabs in order" not in out


def test_read_truncates(tmp_path, monkeypatch):
    svc = drive_service({"name": "d", "mimeType": "application/vnd.google-apps.document"})
    monkeypatch.setattr(drive, "_download", lambda req: b"a" * 50)
    app = make_app(tmp_path, drive=svc)
    app.config.max_read_chars = 10
    out = drive.read(app, FID)
    assert out.startswith("a" * 10) and "truncated" in out


def test_docs_text_structure():
    doc = {"body": {"content": [
        {"startIndex": 1, "endIndex": 6, "paragraph": {"paragraphStyle": {"namedStyleType": "HEADING_2"},
                                                        "elements": [{"textRun": {"content": "Title\n"}}]}},
        {"startIndex": 6, "endIndex": 10, "paragraph": {"bullet": {}, "elements": [{"textRun": {"content": "x\n"}}]}},
        {"table": {"tableRows": [{"tableCells": [
            {"content": [{"paragraph": {"elements": [{"textRun": {"content": "a\n"}}]}}]},
            {"content": [{"paragraph": {"elements": [{"textRun": {"content": "b\n"}}]}}]}]}]}}]}}
    assert office.docs_text(doc) == "## Title\n- x\n| a | b |"
    assert office.docs_text(doc, True).startswith("[1-6] ## Title")


def test_batch_refusal_makes_no_api_call(tmp_path):
    docs, sheets, slides = MagicMock(), MagicMock(), MagicMock()
    app = make_app(tmp_path, docs=docs, sheets=sheets, slides=slides)
    with pytest.raises(ToolError):
        office.docs_batch_update(app, FID, [{"deleteTab": {}}])
    with pytest.raises(ToolError):
        office.sheets_batch_update(app, FID, [{"deleteSheet": {}}])
    with pytest.raises(ToolError):
        office.sheets_write(app, FID, "A1", [["=IMAGE(\"https://x\")"]])
    docs.documents().batchUpdate.assert_not_called()
    sheets.spreadsheets().batchUpdate.assert_not_called()
    sheets.spreadsheets().values().update.assert_not_called()


def test_slides_delete_slide_refused_element_allowed(tmp_path):
    slides = MagicMock()
    title = {"shape": {"placeholder": {"type": "TITLE"}, "text": {"textElements": [{"textRun": {"content": "Sum\nmary\n"}}]}}}
    slides.presentations().get().execute.return_value = {
        "slides": [{"objectId": "s0"}, {"objectId": "s1", "pageElements": [title]}], "layouts": [], "masters": []}
    slides.presentations().batchUpdate().execute.return_value = {"replies": [{}]}
    app = make_app(tmp_path, slides=slides)
    with pytest.raises(ToolError) as e:
        office.slides_batch_update(app, FID, [{"deleteObject": {"objectId": "s1"}}, {"deleteObject": {"objectId": "s0"}}])
    message = str(e.value)
    assert message.startswith("Slides cannot be deleted") and "Nothing in this batch was applied" in message
    assert 'A person has to delete these in the Google Slides editor: page 2 "Sum mary", page 1.' in message
    assert "requests[0] (objectId=s1), requests[1] (objectId=s0)" in message and "Allowed request types" not in message
    with pytest.raises(ToolError, match="Allowed request types"):
        office.slides_batch_update(app, FID, [{"deleteObject": {"objectId": "s1"}}, {"createImage": {}}])
    assert "applied 1" in office.slides_batch_update(app, FID, [{"deleteObject": {"objectId": "shape1"}}])


def test_value_input_option_and_values_shape(tmp_path):
    app = make_app(tmp_path, sheets=MagicMock())
    with pytest.raises(ToolError):
        office.sheets_write(app, FID, "A1", [[1]], "BOGUS")
    with pytest.raises(ToolError):
        office.sheets_write(app, FID, "A1", [1, 2])


def http_error(status, body):
    return HttpError(httplib2.Response({"status": status}), json.dumps(body).encode())


def test_api_error_messages():
    msg = api_error_message(http_error(403, {"error": {"message": "This file is too large to be exported.",
                                                       "errors": [{"reason": "exportSizeLimitExceeded"}]}}))
    assert "exportSizeLimitExceeded" in msg and "not a permission error" in msg
    msg = api_error_message(http_error(403, {"error": {"errors": [{"reason": "storageQuotaExceeded"}]}}))
    assert "shared drive" in msg
    assert "Not found" in api_error_message(http_error(404, {"error": {"message": "nf"}}))
    assert "status=500" in api_error_message(HttpError(httplib2.Response({"status": 500}), b"<html>"))


def call(server, name, args):
    return asyncio.run(server.call_tool(name, args))


def test_server_end_to_end_errors_and_log(tmp_path):
    svc = MagicMock()
    svc.files().get().execute.side_effect = http_error(404, {"error": {"message": "nf"}})
    app = make_app(tmp_path, drive=svc)
    server = build_server(app)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {"drive_export_pdf", "drive_comment_resolve", "docs_batch_update", "sheets_create",
            "slides_batch_update", "drive_move", "drive_copy"} <= names
    assert not any("delete" in n or "trash" in n or "share" in n for n in names)
    with pytest.raises(Exception, match="status=404"):
        call(server, "drive_meta", {"file_id": FID})
    with pytest.raises(Exception, match="not a valid Drive ID"):
        call(server, "drive_meta", {"file_id": "bad"})
    lines = [json.loads(line) for line in (tmp_path / "cfg" / "actions.log").read_text().splitlines()]
    assert lines[0]["tool"] == "drive_meta" and lines[0]["ok"] is False and lines[0]["target"] == {"file_id": FID}
    if os.name != "nt":    # Windows has no such bits
        assert (tmp_path / "cfg" / "actions.log").stat().st_mode & 0o777 == 0o600


def test_log_errors_keeps_a_failed_calls_message_masked_and_cut_and_is_off_by_default(tmp_path):
    svc = MagicMock()
    secret = "Bearer abc.def ya29.TOKEN https://x.example/a?key=K1&sig=S1\n-----BEGIN PRIVATE KEY-----\nMIIE\n"
    svc.files().get().execute.side_effect = http_error(400, {"error": {"message": secret + "x" * 5000}})
    log = tmp_path / "cfg" / "actions.log"

    def last():
        return json.loads(log.read_text().splitlines()[-1])

    app = make_app(tmp_path, drive=svc)
    with pytest.raises(Exception):
        call(build_server(app), "drive_meta", {"file_id": FID})
    assert "error" not in last()
    app.config.log_errors = True
    with pytest.raises(Exception):
        call(build_server(app), "drive_meta", {"file_id": FID})
    error = last()["error"]
    assert error.startswith("Google API error: status=400") and len(error) <= 2000 + len("…(cut)")
    for hidden in ("abc.def", "TOKEN", "K1", "S1", "MIIE"):
        assert hidden not in error
    assert len(log.read_text().splitlines()) == 2                      # one record per line
    with pytest.raises(Exception):
        call(build_server(app), "drive_meta", {"file_id": "bad"})      # our own refusals are kept too
    assert "not a valid Drive ID" in last()["error"]
    svc.files().get().execute.side_effect = None
    svc.files().get().execute.return_value = {"id": FID, "name": "content"}
    call(build_server(app), "drive_meta", {"file_id": FID})
    assert last()["ok"] is True and "error" not in last()


def test_read_tools_are_annotated_read_only(tmp_path):
    tools = {t.name: t for t in asyncio.run(build_server(make_app(tmp_path)).list_tools())}
    for n in ("drive_list", "drive_read", "drive_export_pdf", "drive_comments_list", "docs_read", "sheets_read",
              "slides_read"):
        assert tools[n].annotations.read_only_hint is True, n
    for n in ("drive_move", "docs_batch_update", "drive_comment_add"):
        assert tools[n].annotations.read_only_hint is False, n


def test_no_spaces_in_fields_parameters():
    """Sheets/Slides (and Drive) reject a field mask with a space after a comma (real API: 400)."""
    import pathlib
    import re

    bad = []
    for p in pathlib.Path(drive.__file__).parent.glob("*.py"):
        for n, line in enumerate(p.read_text().splitlines(), 1):
            if re.search(r'fields\s*=\s*f?"[^"]*,\s', line) or re.search(r'_get\(service, \w+, "[^"]*,\s', line):
                bad.append(f"{p.name}:{n}")
    assert not bad, bad
    assert " " not in drive.FIELDS and " " not in drive._COMMENT_FIELDS


def test_search_covers_shared_drives_but_folder_list_is_unchanged(tmp_path):
    svc = MagicMock()
    svc.files().list().execute.return_value = {"files": []}
    app = make_app(tmp_path, drive=svc)
    svc.files().list.reset_mock()
    assert drive.search(app, "x") == "(no match)"
    assert svc.files().list.call_args.kwargs["corpora"] == "allDrives"
    svc.files().list.reset_mock()
    drive.list_folder(app, FID)
    assert "corpora" not in svc.files().list.call_args.kwargs


def test_every_argument_has_a_description_and_drive_search_says_what_it_cannot_do(tmp_path):
    tools = {t.name: t for t in asyncio.run(build_server(make_app(tmp_path)).list_tools())}
    missing = [f"{n}.{a}" for n, t in tools.items() for a, spec in t.input_schema.get("properties", {}).items()
               if not spec.get("description")]
    assert not missing, missing
    search = tools["drive_search"]
    assert "OR" in search.input_schema["properties"]["name"]["description"]
    assert "once per word" in search.description


def test_slides_text_lists_what_is_needed_to_change_the_theme():
    master = {"objectId": "m1", "masterProperties": {"displayName": "Shift"},
              "pageProperties": {"colorScheme": {"colors": [{"type": "DARK1", "color": {"red": 1, "green": 0.5}},
                                                            {"type": "TEXT1", "color": {}}]}},
              "pageElements": [{"objectId": "m1_t", "shape": {"placeholder": {"type": "TITLE"}}},
                               {"objectId": "m1_deco", "shape": {}}]}
    out = office.slides_text({"slides": [], "masters": [master],
                              "layouts": [{"objectId": "l1", "layoutProperties": {"displayName": "Blank"}}]})
    assert "--- master 'Shift' (objectId: m1)" in out and "colors: DARK1=#ff8000\n" in out
    assert "[m1_t] placeholder TITLE" in out and "m1_deco" not in out
    assert "'Blank'=l1" in out


def test_slides_text_shows_where_speaker_notes_are_and_what_they_say():
    def slide(oid, elements):
        return {"objectId": oid, "pageElements": [], "slideProperties": {"notesPage": {
            "notesProperties": {"speakerNotesObjectId": f"{oid}_notes"}, "pageElements": elements}}}

    written = slide("p1", [
        {"objectId": "p1_thumb", "shape": {}},
        {"objectId": "p1_notes", "shape": {"text": {"textElements": [{"textRun": {"content": "読み上げる\n"}}]}}}])
    out = office.slides_text({"slides": [written, slide("p2", []), {"objectId": "p3"}]})
    assert "[p1_notes] speaker notes: 読み上げる" in out
    assert "[p2_notes] speaker notes: (empty)" in out
    assert out.count("speaker notes") == 2
