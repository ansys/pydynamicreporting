# Copyright (C) 2023 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""JSON item import through ``Server.import_items_from_json``, without a server.

Only the HTTP calls ``put_objects`` and ``del_objects`` are stubbed (see the
``rest_server`` fixture), so the real document checks, ``ItemREST`` setters and
cleanup run. Behavior that needs a real service or database is tested in
``tests/serverless/test_json_import.py``.
"""

import json
import logging
from pathlib import Path
import shutil
from unittest.mock import MagicMock

import pytest
import requests

from ansys.dynamicreporting.core.exceptions import InvalidPath, JSONImportError
from ansys.dynamicreporting.core.utils import report_objects
from ansys.dynamicreporting.core.utils.exceptions import BadRequestError, PermissionDenied

TEST_DATA = Path(__file__).parents[1] / "test_data"
PACKAGE_LOGGER = "ansys.dynamicreporting.core"


def _document(*items, **top):
    return {"schema_version": "1.0.0", "items": list(items), **top}


def _string(name="Summary", **extra):
    return {"type": "string", "name": name, "content": "Done.", **extra}


def _write(path, document):
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _pushed(server):
    """Return the objects sent in the single push."""
    server.put_objects.assert_called_once()
    return server.put_objects.call_args.args[0]


@pytest.mark.unit
def test_relative_file_paths_resolve_against_the_document_folder(
    rest_server, tmp_path, monkeypatch
):
    run = tmp_path / "run"
    (run / "media").mkdir(parents=True)
    (run / "media" / "solver.log").write_text("ok", encoding="utf-8")
    absolute = tmp_path / "elsewhere.log"
    absolute.write_text("ok", encoding="utf-8")
    # Run from another folder, so a path read from the working directory isn't found.
    monkeypatch.chdir(tmp_path)
    path = _write(
        run / "report.json",
        _document(
            {"type": "file", "name": "relative", "content": "media/solver.log"},
            {"type": "file", "name": "absolute", "content": str(absolute)},
            _string("path-like text", content="media/solver.log"),
        ),
    )

    assert rest_server.import_items_from_json(path) == 3

    relative, absolute_item, text = _pushed(rest_server)
    assert Path(relative.fileurl) == run / "media" / "solver.log"
    assert Path(absolute_item.fileurl) == absolute
    assert text.payloaddata == "media/solver.log"


@pytest.mark.unit
def test_relative_file_paths_in_a_dict_resolve_against_the_working_directory(
    rest_server, tmp_path, monkeypatch
):
    (tmp_path / "solver.log").write_text("ok", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    document = _document({"type": "file", "name": "log", "content": "solver.log"})

    assert rest_server.import_items_from_json(document) == 1
    assert _pushed(rest_server)[0].fileurl == "solver.log"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("document", "message"),
    [
        pytest.param(["not", "an", "object"], "JSON object", id="not-an-object"),
        pytest.param({"items": [_string()]}, "'schema_version' is required", id="no-version"),
        pytest.param(
            _document(_string(), schema_version="1.0"), "MAJOR.MINOR.PATCH", id="not-semver"
        ),
        pytest.param(_document(_string(), schema_version="2.0.0"), "isn't supported", id="major-2"),
        pytest.param(
            _document(_string(), schema_version="1.1.0"), "isn't supported", id="newer-minor"
        ),
        pytest.param({"schema_version": "1.0.0"}, "'items' is required", id="items-missing"),
        pytest.param(_document(items=None), "'items' is required", id="items-null"),
        pytest.param(_document(items={}), "'items' must be a list", id="items-not-a-list"),
        pytest.param(_document(_string(), application=5), "'application'", id="application"),
    ],
)
def test_a_broken_document_is_rejected_before_any_item(rest_server, document, message):
    with pytest.raises(JSONImportError, match=message):
        rest_server.import_items_from_json(document)
    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_any_patch_of_a_supported_version_is_accepted(rest_server):
    assert rest_server.import_items_from_json(_document(_string(), schema_version="1.0.7")) == 1


@pytest.mark.unit
def test_a_missing_file_raises_invalid_path(rest_server, tmp_path):
    with pytest.raises(InvalidPath):
        rest_server.import_items_from_json(tmp_path / "missing.json")


@pytest.mark.unit
def test_a_file_that_is_not_json_raises_json_import_error(rest_server, tmp_path):
    path = tmp_path / "report.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(JSONImportError, match="not valid JSON"):
        rest_server.import_items_from_json(path)


@pytest.mark.unit
def test_a_file_with_a_byte_order_mark_imports(rest_server, tmp_path):
    path = tmp_path / "report.json"
    path.write_text(json.dumps(_document(_string())), encoding="utf-8-sig")
    assert rest_server.import_items_from_json(path) == 1


@pytest.mark.unit
def test_every_bad_item_is_reported_and_nothing_is_sent(rest_server, caplog):
    document = _document(
        {"type": "text", "name": "bad type", "content": "x"},
        {"type": "string", "content": "x"},
        {"type": "string", "name": "null content", "content": None},
        _string("bool sequence", sequence=True),
        _string("good"),
    )

    with caplog.at_level(logging.DEBUG, logger=PACKAGE_LOGGER):
        with pytest.raises(JSONImportError) as excinfo:
            rest_server.import_items_from_json(document)

    message = str(excinfo.value)
    assert "4 problems" in message
    assert "items[0] ('bad type'): 'type'" in message
    assert "items[1] (None): 'name' is required" in message
    assert "items[2] ('null content'): 'content' is required" in message
    assert "items[3] ('bool sequence'): 'sequence'" in message
    assert "items[4]" not in message
    rest_server.put_objects.assert_not_called()
    # Validation problems are warnings; tracebacks only go to DEBUG.
    assert all(record.levelno < logging.ERROR for record in caplog.records)
    assert all(
        record.exc_info is None for record in caplog.records if record.levelno > logging.DEBUG
    )


@pytest.mark.unit
def test_empty_names_and_null_optional_keys_are_accepted(rest_server):
    document = _document(
        _string("", source=None, sequence=None, tags=None),
        _string("given", source="cli_app_json_import", sequence=3, tags="section=intro"),
    )

    assert rest_server.import_items_from_json(document) == 2

    defaults, given = _pushed(rest_server)
    assert (defaults.name, defaults.source, defaults.sequence, defaults.tags) == (
        "",
        "json_import",
        0,
        "",
    )
    assert (given.name, given.source, given.sequence, given.tags) == (
        "given",
        "cli_app_json_import",
        3,
        "section=intro",
    )


@pytest.mark.unit
def test_unknown_keys_are_ignored_with_a_warning(rest_server, caplog):
    # No logger is passed, so this also proves warnings reach the package logger.
    document = _document(_string(colour="red", plot="line"), app_id="old")

    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        assert rest_server.import_items_from_json(document) == 1

    for key in ("'app_id'", "'colour'", "'plot'"):
        assert key in caplog.text
    assert _pushed(rest_server)[0].payloaddata == "Done."


@pytest.mark.unit
def test_a_document_with_no_items_imports_nothing(rest_server, caplog):
    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        assert rest_server.import_items_from_json(_document(application="thermal_solver")) == 0
    assert "no items" in caplog.text
    rest_server.put_objects.assert_not_called()


@pytest.mark.unit
def test_a_rejected_push_removes_what_was_sent(rest_server):
    rest_server.put_objects.return_value = requests.codes.server_error
    rest_server._last_error = "disk full"

    with pytest.raises(JSONImportError, match="HTTP 500.*disk full"):
        rest_server.import_items_from_json(_document(_string(), application="thermal_solver"))

    sent = rest_server.put_objects.call_args.args[0]
    removed = [call.args[0][0] for call in rest_server.del_objects.call_args_list]
    assert {obj.guid for obj in removed} == {obj.guid for obj in sent}


@pytest.mark.unit
def test_a_failed_cleanup_is_logged_and_the_push_error_still_raised(rest_server, caplog):
    rest_server.put_objects.return_value = requests.codes.server_error
    rest_server.del_objects.side_effect = RuntimeError("connection lost")

    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        with pytest.raises(JSONImportError, match="HTTP 500"):
            rest_server.import_items_from_json(_document(_string()))

    assert "connection lost" in caplog.text


@pytest.mark.unit
def test_cleanup_removes_the_items_before_their_session(rest_server, caplog):
    rest_server.put_objects.return_value = requests.codes.server_error
    removed = []

    def delete(objects):
        (obj,) = objects
        # Like a server that refuses to delete a session that still has items.
        if isinstance(obj, report_objects.SessionREST) and len(removed) < 2:
            raise BadRequestError("the session still has items")
        removed.append(obj)
        return requests.codes.ok

    rest_server.del_objects.side_effect = delete
    document = _document(_string(), _string("second"), application="thermal_solver")

    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        with pytest.raises(JSONImportError):
            rest_server.import_items_from_json(document)

    session, first, second = rest_server.put_objects.call_args.args[0]
    assert removed == [second, first, session]
    assert "Could not remove" not in caplog.text


@pytest.mark.unit
def test_every_failed_removal_is_logged(rest_server, caplog):
    rest_server.put_objects.return_value = requests.codes.server_error
    # Use the real del_objects, so only the HTTP DELETE requests are stubbed. It
    # reports only the last failure of a batch, which here would be the 404.
    del rest_server.del_objects
    rest_server.cur_url = "http://adr.test"
    responses = iter([MagicMock(status_code=500), MagicMock(status_code=404)])
    rest_server._http_session = MagicMock()
    rest_server._http_session.delete.side_effect = lambda *args, **kwargs: next(responses)

    with caplog.at_level(logging.WARNING, logger=PACKAGE_LOGGER):
        with pytest.raises(JSONImportError):
            rest_server.import_items_from_json(_document(_string(), _string("second")))

    warnings = [r.getMessage() for r in caplog.records if "Could not remove" in r.getMessage()]
    assert len(warnings) == 1
    assert "500" in warnings[0]


@pytest.mark.unit
def test_an_error_raised_by_the_push_is_wrapped_and_cleaned_up(rest_server):
    rest_server.put_objects.side_effect = PermissionDenied("denied")

    with pytest.raises(JSONImportError) as excinfo:
        rest_server.import_items_from_json(_document(_string()))

    assert isinstance(excinfo.value.__cause__, PermissionDenied)
    rest_server.del_objects.assert_called_once()


@pytest.mark.unit
def test_opened_files_are_closed_when_a_later_item_fails(rest_server, tmp_path, monkeypatch):
    opened = []
    real_open = open

    def recording_open(*args, **kwargs):
        handle = real_open(*args, **kwargs)
        opened.append(handle)
        return handle

    # The file setters call the built-in open() through the report_objects module.
    monkeypatch.setattr(report_objects, "open", recording_open, raising=False)
    shutil.copy(TEST_DATA / "aa_00_0_alpha1.png", tmp_path / "contour.png")
    shutil.copy(TEST_DATA / "dam_break.mp4", tmp_path / "transient.mp4")
    document = _document(
        {"type": "image", "name": "Contour", "content": str(tmp_path / "contour.png")},
        {"type": "anim", "name": "Transient", "content": str(tmp_path / "transient.mp4")},
        {"type": "text", "name": "bad", "content": "x"},
    )

    with pytest.raises(JSONImportError):
        rest_server.import_items_from_json(document)

    assert opened, "the media items should have opened their files"
    assert all(handle.closed for handle in opened)
    rest_server.put_objects.assert_not_called()
