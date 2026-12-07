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

import json
import logging
from os import environ
from pathlib import Path
from random import randint
import re
import sys
import uuid
from unittest.mock import Mock

import pytest
import requests

from ansys.dynamicreporting.core import PDFPageSize, Service, common_utils
from ansys.dynamicreporting.core.compatibility import (
    AUTO_DETECT_INSTALL_VERSIONS,
    SUPPORTED_PRODUCT_LINES,
    product_release_to_install_version,
)
from ansys.dynamicreporting.core.constants import DOCKER_DEV_REPO_URL
from ansys.dynamicreporting.core.exceptions import (
    ADRException,
    JSONImportError,
    UnsupportedServerVersionError,
)
from ansys.dynamicreporting.core.utils import exceptions as e
from ansys.dynamicreporting.core.utils import report_download_html as rd
from ansys.dynamicreporting.core.utils import report_objects as ro
from ansys.dynamicreporting.core.utils import report_remote_server as r
from ansys.dynamicreporting.core.utils.exceptions import BadRequestError, DBCreationFailedError


def _supported_server_install_version() -> str:
    """Return a server install version inside the current client support window."""
    return str(product_release_to_install_version(f"{SUPPORTED_PRODUCT_LINES[0]}.1"))


def _unsupported_server_install_version() -> str:
    """Return a server install version just before the current client support window."""
    return str(product_release_to_install_version(f"{int(SUPPORTED_PRODUCT_LINES[0]) - 1}.1"))


@pytest.mark.unit
@pytest.mark.parametrize("sort_selection", ["", "all", "first", "last"])
def test_populate_template_accepts_optional_fields(sort_selection):
    attributes = {
        "name": "Root",
        "report_type": "Layout:basic",
        "parent": None,
        "children": [],
        "sort_selection": sort_selection,
    }
    server = r.Server()

    template = common_utils.populate_template(
        "Template_0", attributes, None, server.create_template
    )

    assert template.get_sort_selection() == sort_selection
    assert template.get_filter() == ""


@pytest.mark.unit
@pytest.mark.parametrize("loader", ["remote", "serverless"])
@pytest.mark.parametrize(
    "fault, message",
    [
        ("no_root", "root template"),
        ("extra_root", "exactly one root"),
        ("orphan", "Orphaned"),
        ("two_parents", "listed more than once"),
        ("duplicate_child", "listed more than once"),
        ("missing_child", "Missing child"),
        ("missing_children", "children"),
        ("missing_parent", "Missing parent"),
        ("parent_mismatch", "does not match"),
        ("root_cycle", "cycle"),
        ("detached_cycle", "cycle"),
    ],
)
def test_load_templates_rejects_malformed_tree_before_creation(monkeypatch, loader, fault, message):
    sample_file = Path(__file__).parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    if fault == "no_root":
        templates["Template_0"]["parent"] = "Template_3"
    elif fault == "extra_root":
        templates["Template_1"]["parent"] = None
    elif fault == "orphan":
        templates["Template_0"]["children"].remove("Template_1")
    elif fault == "two_parents":
        templates["Template_1"]["children"].append("Template_3")
    elif fault == "duplicate_child":
        templates["Template_0"]["children"].append("Template_1")
    elif fault == "missing_child":
        del templates["Template_3"]
    elif fault == "missing_children":
        del templates["Template_3"]["children"]
    elif fault == "missing_parent":
        templates["Template_3"]["parent"] = "Template_99"
    elif fault == "parent_mismatch":
        templates["Template_3"]["parent"] = "Template_1"
    elif fault == "root_cycle":
        templates["Template_3"]["children"].append("Template_0")
    elif fault == "detached_cycle":
        templates["Template_0"]["children"] = []
        templates["Template_1"]["parent"] = "Template_3"
        templates["Template_1"]["children"] = ["Template_2"]
        templates["Template_2"]["parent"] = "Template_1"
        templates["Template_3"]["children"] = ["Template_1"]

    if loader == "remote":
        client = r.Server()
        writer = Mock(side_effect=AssertionError("Invalid templates must not be persisted"))
        monkeypatch.setattr(client, "put_objects", writer)
    else:
        from ansys.dynamicreporting.core.serverless import ADR

        client = object.__new__(ADR)
        client._logger = None
    factory = Mock(side_effect=AssertionError("Invalid templates must not be created"))
    monkeypatch.setattr(client, "_populate_template", factory)

    with pytest.raises(JSONImportError, match=message):
        client.load_templates(templates)

    factory.assert_not_called()
    if loader == "remote":
        writer.assert_not_called()


@pytest.mark.unit
def test_load_templates_preserves_remote_branch_parents(monkeypatch):
    sample_file = Path(__file__).parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    templates["Template_1"]["children"] = ["Template_4"]
    templates["Template_4"] = dict(templates["Template_3"], name="E", parent="Template_1")
    server = r.Server()
    save_templates = Mock(return_value=requests.codes.ok)
    monkeypatch.setattr(server, "put_objects", save_templates)

    server.load_templates(templates)

    (saved_templates,) = save_templates.call_args.args
    by_name = {template.name: template for template in saved_templates}
    assert set(by_name) == {"A", "B", "C", "D", "E"}
    assert by_name["E"].parent == by_name["B"].guid
    assert by_name["D"].parent == by_name["C"].guid


@pytest.mark.unit
def test_remote_load_templates_uploads_nothing_when_a_setter_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample_file = Path(__file__).parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    templates["Template_3"]["sort_selection"] = "invalid"
    server = r.Server()
    put_objects = Mock()
    del_objects = Mock()
    monkeypatch.setattr(server, "put_objects", put_objects)
    monkeypatch.setattr(server, "del_objects", del_objects)

    with pytest.raises(JSONImportError) as exc_info:
        server.load_templates(templates)

    assert isinstance(exc_info.value.__cause__, ValueError)
    put_objects.assert_not_called()
    del_objects.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize(
    "status, error",
    [(requests.codes.internal_server_error, None), (None, RuntimeError("connection lost"))],
)
def test_remote_load_templates_removes_a_failed_upload(
    monkeypatch: pytest.MonkeyPatch, status: int | None, error: RuntimeError | None
) -> None:
    sample_file = Path(__file__).parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    server = r.Server()
    put_objects = Mock(return_value=status, side_effect=error)
    del_objects = Mock(return_value=requests.codes.ok)
    monkeypatch.setattr(server, "put_objects", put_objects)
    monkeypatch.setattr(server, "del_objects", del_objects)

    with pytest.raises(JSONImportError):
        server.load_templates(templates)

    put_objects.assert_called_once()
    (uploaded,) = put_objects.call_args.args
    assert len(uploaded) == 4
    assert {template.name for template in uploaded} == {"A", "B", "C", "D"}
    assert uploaded[0].name == "A"
    assert [delete_call.args for delete_call in del_objects.call_args_list] == [
        ([template],) for template in reversed(uploaded)
    ]


def test_copy_item(adr_service_query, tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_copy_item"
    port = 8000 + randint(0, 3999)

    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=str(db_dir),
            port=port,
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=str(db_dir),
            port=port,
        )

    tmp_adr.start(create_db=True, exit_on_close=True, delete_db=True)
    try:
        s = tmp_adr.serverobj
        success = s.copy_items(
            source=adr_service_query.serverobj,
            obj_type="item",
            progress=False,
            progress_qt=False,
        )
    except Exception as e:
        print(f"Exception received: {str(e)}")
        success = False
    finally:
        tmp_adr.stop()
    assert success


@pytest.mark.ado_test
def test_start_stop(tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_start_stop"
    port_r = 8000 + randint(0, 3999)
    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=db_dir,
            port=port_r,
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=db_dir,
            port=port_r,
        )
    succ = True
    try:
        r.create_new_local_database(
            parent=None,
            directory=db_dir,
            exec_basis=tmp_adr._ansys_installation,
            ansys_version=tmp_adr._ansys_version,
        )
        r.launch_local_database_server(
            parent=None,
            directory=db_dir,
            terminate_on_python_exit=True,
            delete_db_on_python_exit=True,
            use_debug=True,
            exec_basis=tmp_adr._ansys_installation,
            ansys_version=400,
        )
        _ = r.validate_local_db(db_dir=db_dir, version_check=True)
        r.stop_background_local_server(server_dirname=db_dir)
    except Exception as e:
        print(f"Exception received: {str(e)}")
        succ = False
    assert succ


def test_validate_existing(adr_service_query) -> None:
    succ = True
    try:
        _ = r.validate_local_db(db_dir=adr_service_query._db_directory, version_check=True)
    except Exception as e:
        print(f"Exception received: {str(e)}")
        succ = False
    assert succ


def test_fail_newdb(tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_fail_newdb"
    db_dir.mkdir(parents=True)  # create beforehand
    port_r = 8000 + randint(0, 3999)
    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=db_dir,
            port=port_r,
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=db_dir,
            port=port_r,
        )
    succ = False
    try:
        r.create_new_local_database(
            parent=None,
            directory=db_dir,
            exec_basis=tmp_adr._ansys_installation,
            ansys_version=tmp_adr._ansys_version,
            raise_exception=True,
            run_local=True,
        )
    except DBCreationFailedError as e:
        succ = "Unable to generate a new database by migration" in str(e)
    assert succ


def test_none_url() -> None:
    a = r.Server()
    succ = a.get_server_name() is None
    succ_two = False
    try:
        a.acls_enabled
    except Exception as e:
        succ_two = "No server URL selected" in str(e)
    succ_three = False
    try:
        a.generate_magic_token()
    except Exception as e:
        succ_three = "No server URL selected" in str(e)
    succ_four = False
    try:
        a._validate_magic_token(token="")
    except Exception as e:
        succ_four = "No server URL selected" in str(e)
    succ_five = False
    try:
        a.magic_token
    except Exception as e:
        succ_five = "No server URL selected" in str(e)
    assert succ and succ_two and succ_three and succ_four and succ_five


def test_server_validate_records_supported_server_install_version(monkeypatch) -> None:
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=999)
    supported_version = _supported_server_install_version()
    monkeypatch.setattr(
        server,
        "get_api_version",
        lambda: {
            "version": "1.0",
            "server_name": "Supported ADR server",
            "ansys_version": supported_version,
        },
    )

    assert server.validate() == 1.0
    assert server._ansys_version == supported_version
    assert server.get_server_name() == "Supported ADR server"


@pytest.mark.parametrize(
    "server_info",
    [
        {"version": "1.0"},
        {"version": "1.0", "ansys_version": "abc"},
        {"version": "1.0", "ansys_version": _unsupported_server_install_version()},
    ],
)
def test_server_validate_rejects_missing_malformed_or_unsupported_install_version(
    monkeypatch, server_info
) -> None:
    server = r.Server(url="http://127.0.0.1:8000")
    get_api_version = Mock(return_value=server_info)
    monkeypatch.setattr(server, "get_api_version", get_api_version)

    for _ in range(2):
        with pytest.raises(UnsupportedServerVersionError):
            server.validate()
        assert server._api_version is None
        assert server._ansys_version is None

    assert get_api_version.call_count == 2


def test_get_server_name_preserves_unsupported_server_version(monkeypatch) -> None:
    server = r.Server(url="http://127.0.0.1:8000")
    monkeypatch.setattr(
        server,
        "get_api_version",
        lambda: {"version": "1.0", "ansys_version": _unsupported_server_install_version()},
    )

    with pytest.raises(UnsupportedServerVersionError):
        server.get_server_name()


def test_server_api_version_property_validates_server_install_version(monkeypatch) -> None:
    server = r.Server(url="http://127.0.0.1:8000")
    get_api_version = Mock(
        return_value={"version": "1.0", "ansys_version": _unsupported_server_install_version()}
    )
    monkeypatch.setattr(server, "get_api_version", get_api_version)

    for _ in range(2):
        with pytest.raises(UnsupportedServerVersionError):
            server.api_version
        assert server._api_version is None
        assert server._ansys_version is None

    assert get_api_version.call_count == 2


def test_server_token(adr_service_create) -> None:
    s = adr_service_create.serverobj
    token = s.generate_magic_token(max_age=10)
    succ = s._validate_magic_token(token=token)
    s.magic_token = token
    succ_two = token in s.get_url_with_magic_token()
    succ_three = s.get_last_error() == ""
    s.set_username(u=s.get_username())
    s.set_password(p=s.get_password())
    succ_four = s.get_server_name() == "ADR Database"
    succ_five = s.stop_server_allowed()
    assert succ and succ_two and succ_three and succ_four and succ_five


@pytest.mark.ado_test
def test_server_guids(adr_service_create) -> None:
    s = adr_service_create.serverobj
    succ = s.get_user_groups() == ["nexus"]
    succ_two = s.get_object_guids() == []
    s.get_object_from_guid(guid=str(uuid.uuid1()))
    succ_three = s.get_file(obj=None, fileobj=None) == requests.codes.service_unavailable
    assert succ and succ_two and succ_three


@pytest.mark.ado_test
def test_default() -> None:
    s = r.Server()
    succ = False
    try:
        s.set_default_dataset(dataset="a")
    except ValueError as e:
        succ = "must be an instance of report_objects.DatasetREST" in str(e)
    s.set_default_dataset(dataset=s.get_default_dataset(), validate_digest=True)
    succ_two = False
    try:
        s.set_default_session(session="a")
    except ValueError as e:
        succ_two = "must be an instance of report_objects.SessionREST" in str(e)
    s.set_default_session(session=s.get_default_session(), validate_digest=True)
    succ_three = isinstance(s.create_item_category(), ro.ItemCategoryREST)
    assert succ and succ_two and succ_three


@pytest.mark.ado_test
def test_template() -> None:
    s = r.Server()
    assert isinstance(s.create_template(parent=s.create_template()), ro.basicREST)


@pytest.mark.ado_test
def test_url_query() -> None:
    s = r.Server()
    s.cur_url = "http://localhost:8000"
    assert "&a=1&b=2" in s.build_url_with_query(
        report_guid=str(uuid.uuid1()), query={"a": 1, "b": 2}
    )


# todo: Error: Unable to delete the database: /tmp/pytest-of-runner/pytest-0/test_delete_db0/test_delete_db is not a database dir
def test_delete_db(tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_delete_db"
    port = 8000 + randint(0, 3999)

    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=str(db_dir),
            port=port,
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=str(db_dir),
            port=port,
        )
    r.create_new_local_database(
        parent=None,
        directory=db_dir,
        exec_basis=tmp_adr._ansys_installation,
        ansys_version=tmp_adr._ansys_version,
    )
    try:
        r.delete_database(db_dir=db_dir)
        succ = True
    except Exception as e:
        print(f"Exception received: {str(e)}")
        succ = False
    assert succ


def test_export_html(adr_service_query) -> None:
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        success = True
    except SyntaxError:
        success = False
    s = adr_service_query.serverobj
    s.export_report_as_html(report_guid=my_report.report.guid, directory_name="htmltest")
    assert success is True


def test_export_html_sets_html_print_query(monkeypatch) -> None:
    server = r.Server()
    captured: dict[str, object] = {}

    def fake_download_report_as_html_bundle(
        report_guid,
        directory_name,
        query=None,
        item_filter=None,
        filename="index.html",
        no_inline_files=False,
        ansys_version=None,
    ):
        captured["report_guid"] = report_guid
        captured["directory_name"] = directory_name
        captured["query"] = query
        captured["item_filter"] = item_filter
        captured["filename"] = filename
        captured["no_inline_files"] = no_inline_files
        captured["ansys_version"] = ansys_version

    monkeypatch.setattr(
        server,
        "_download_report_as_html_bundle",
        fake_download_report_as_html_bundle,
    )

    query = {"colormode": "dark"}
    server.export_report_as_html(
        report_guid="report-guid",
        directory_name="html-output",
        query=query,
        item_filter="A|i_tags|cont|dp=dp227;",
        filename="report.html",
        no_inline_files=True,
        ansys_version=252,
    )

    assert captured["report_guid"] == "report-guid"
    assert captured["directory_name"] == "html-output"
    assert captured["query"] == {"colormode": "dark", "print": "html"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["filename"] == "report.html"
    assert captured["no_inline_files"] is True
    assert captured["ansys_version"] == 252
    assert query == {"colormode": "dark"}


def test_download_html_bundle_uses_connected_server_version(tmp_path, monkeypatch) -> None:
    """Use the connected v261 server's asset namespace over the client's installation."""
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=271)
    downloader = Mock()
    captured: dict[str, object] = {}

    def fake_report_download_html(**kwargs):
        captured.update(kwargs)
        return downloader

    monkeypatch.setattr(server, "get_api_version", lambda: {"ansys_version": "261"})
    monkeypatch.setattr(rd, "ReportDownloadHTML", fake_report_download_html)

    server._download_report_as_html_bundle(
        report_guid="report-guid",
        directory_name=tmp_path / "html-output",
        query={"print": "html"},
    )

    assert captured["ansys_version"] == "261"
    downloader.download.assert_called_once_with()


def test_download_html_bundle_reuses_cached_connected_server_version(tmp_path, monkeypatch) -> None:
    """Avoid another API probe when connection validation already cached the server version."""
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=271)
    connected_version = _supported_server_install_version()
    server._api_version = 1.0
    server._ansys_version = connected_version
    downloader = Mock()
    captured: dict[str, object] = {}
    probe = Mock(side_effect=AssertionError("cached server version should be reused"))

    def fake_report_download_html(**kwargs):
        captured.update(kwargs)
        return downloader

    monkeypatch.setattr(server, "get_api_version", probe)
    monkeypatch.setattr(rd, "ReportDownloadHTML", fake_report_download_html)

    server._download_report_as_html_bundle(
        report_guid="report-guid",
        directory_name=tmp_path / "html-output",
        query={"print": "html"},
    )

    assert captured["ansys_version"] == connected_version
    probe.assert_not_called()
    downloader.download.assert_called_once_with()


def test_download_html_bundle_rejects_missing_connected_server_version(
    tmp_path, monkeypatch
) -> None:
    """Do not fall back to a local install version when the server cannot prove support."""
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=271)
    downloader = Mock()

    monkeypatch.setattr(server, "get_api_version", lambda: {})
    monkeypatch.setattr(rd, "ReportDownloadHTML", Mock(return_value=downloader))

    with pytest.raises(UnsupportedServerVersionError):
        server._download_report_as_html_bundle(
            report_guid="report-guid",
            directory_name=tmp_path / "html-output",
            query={"print": "html"},
        )
    downloader.download.assert_not_called()


def test_download_html_bundle_explicit_version_ignores_api_probe_failure(
    tmp_path, monkeypatch
) -> None:
    """Keep the explicit asset namespace when the best-effort probe fails."""
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=271)
    downloader = Mock()
    captured: dict[str, object] = {}
    probe = Mock(side_effect=RuntimeError("api down"))

    def fake_report_download_html(**kwargs):
        captured.update(kwargs)
        return downloader

    monkeypatch.setattr(server, "get_api_version", probe)
    monkeypatch.setattr(rd, "ReportDownloadHTML", fake_report_download_html)

    server._download_report_as_html_bundle(
        report_guid="report-guid",
        directory_name=tmp_path / "html-output",
        query={"print": "html"},
        ansys_version=252,
    )

    assert captured["ansys_version"] == 252
    probe.assert_called_once_with()
    downloader.download.assert_called_once_with()


def test_download_html_bundle_warns_on_explicit_version_mismatch(
    tmp_path, monkeypatch, caplog
) -> None:
    """Warn when the caller forces a different asset namespace than the server advertises."""
    server = r.Server(url="http://127.0.0.1:8000", ansys_version=271)
    connected_version = _supported_server_install_version()
    server._api_version = 1.0
    server._ansys_version = connected_version
    downloader = Mock()
    captured: dict[str, object] = {}
    probe = Mock(side_effect=AssertionError("cached server version should be reused"))

    def fake_report_download_html(**kwargs):
        captured.update(kwargs)
        return downloader

    monkeypatch.setattr(server, "get_api_version", probe)
    monkeypatch.setattr(rd, "ReportDownloadHTML", fake_report_download_html)

    with caplog.at_level(logging.WARNING, logger="ansys.dynamicreporting.core"):
        with pytest.warns(
            UserWarning,
            match=(
                "Explicit HTML export ansys_version 252 does not match connected "
                f"server version {connected_version}"
            ),
        ):
            server._download_report_as_html_bundle(
                report_guid="report-guid",
                directory_name=tmp_path / "html-output",
                query={"print": "html"},
                ansys_version=252,
            )

    assert captured["ansys_version"] == 252
    assert (
        f"Explicit HTML export ansys_version 252 does not match connected "
        f"server version {connected_version}" in caplog.text
    )
    probe.assert_not_called()
    downloader.download.assert_called_once_with()


def test_export_browser_pdf_renders_live_report_url(tmp_path, monkeypatch) -> None:
    from ansys.dynamicreporting.core.utils import pdf_renderer

    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    server.set_username("nexus")
    server.set_password("cei")
    captured: dict[str, object] = {}

    def fake_build_url_with_query(report_guid, query, item_filter=None, rest_api=False):
        captured["report_guid"] = report_guid
        captured["query"] = query
        captured["item_filter"] = item_filter
        captured["rest_api"] = rest_api
        return "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"

    def fail_if_html_downloaded(**kwargs):
        raise AssertionError("Remote browser-PDF export should not stage an offline HTML bundle.")

    fake_session = requests.Session()
    fake_session.cookies.set_cookie(
        requests.cookies.create_cookie(
            name="csrftoken",
            value="csrf-token",
            domain="127.0.0.1",
            path="/",
            expires=1234567890,
            rest={"SameSite": "Lax"},
        )
    )
    fake_session.cookies.set_cookie(
        requests.cookies.create_cookie(
            name="sessionid",
            value="session-token",
            domain="127.0.0.1",
            path="/",
            rest={"HttpOnly": None, "SameSite": "Lax"},
        )
    )

    class FakeRenderer:
        # Capture the live-render boundary without launching Chromium; lower-level
        # renderer tests own page validation and browser behavior.
        def __init__(
            self,
            url,
            *,
            auth_cookies=None,
            landscape=False,
            margins=None,
            page_size=PDFPageSize.A3,
            width=None,
            height=None,
            render_timeout=30.0,
            ansys_installation=None,
            ansys_version=None,
            logger=None,
        ):
            captured["renderer_url"] = url
            captured["renderer_auth_cookies"] = auth_cookies
            captured["renderer_landscape"] = landscape
            captured["renderer_margins"] = margins
            captured["renderer_page_size"] = page_size
            captured["renderer_width"] = width
            captured["renderer_height"] = height
            captured["renderer_render_timeout"] = render_timeout
            captured["renderer_ansys_installation"] = ansys_installation
            captured["renderer_ansys_version"] = ansys_version
            captured["renderer_logger"] = logger

        def render_pdf(
            self,
        ):
            return b"%PDF-browser"

    monkeypatch.setattr(server, "build_url_with_query", fake_build_url_with_query)
    monkeypatch.setattr(server, "_download_report_as_html_bundle", fail_if_html_downloaded)
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: fake_session)
    monkeypatch.setattr(pdf_renderer, "_ReportURLPlaywrightPDFRenderer", FakeRenderer)

    output_file = tmp_path / "browser-report.pdf"
    query = {"colormode": "dark"}
    margins = {"top": "8mm", "right": "14mm", "bottom": "8mm", "left": "14mm"}
    server.export_report_as_browser_pdf(
        report_guid="report-guid",
        file_name=str(output_file),
        query=query,
        item_filter="A|i_tags|cont|dp=dp227;",
        landscape=True,
        margins=margins,
        page_size=None,
        width="12in",
        height="18in",
        render_timeout=12.5,
        ansys_installation="/opt/ansys/v271",
        ansys_version=271,
    )

    assert output_file.read_bytes() == b"%PDF-browser"
    assert captured["renderer_url"] == (
        "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"
    )
    # The exact Playwright cookie shape is pinned by the dedicated _build_playwright_cookie tests;
    # here only assert the authenticated session's cookies are forwarded to the renderer, in order.
    assert [cookie["name"] for cookie in captured["renderer_auth_cookies"]] == [
        "csrftoken",
        "sessionid",
    ]
    # Custom dimensions must reach the shared renderer unchanged; this layer
    # only constructs the authenticated live-report URL and writes returned bytes.
    assert captured["renderer_landscape"] is True
    assert captured["renderer_margins"] == margins
    assert captured["renderer_page_size"] is None
    assert captured["renderer_width"] == "12in"
    assert captured["renderer_height"] == "18in"
    assert captured["renderer_render_timeout"] == 12.5
    # The connected service's local install is forwarded so the renderer uses the packed browser.
    assert captured["renderer_ansys_installation"] == "/opt/ansys/v271"
    assert captured["renderer_ansys_version"] == 271
    assert captured["report_guid"] == "report-guid"
    assert captured["query"] == {"colormode": "dark", "print": "pdf"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["rest_api"] is False
    assert query == {"colormode": "dark"}


def test_export_browser_pdf_requires_file_name() -> None:
    server = r.Server()

    with pytest.raises(ADRException, match="non-empty file_name"):
        server.export_report_as_browser_pdf(report_guid="report-guid", file_name="")


def test_export_browser_pdf_requires_install_metadata(tmp_path, monkeypatch) -> None:
    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    monkeypatch.setattr(
        server,
        "build_url_with_query",
        lambda report_guid, query, item_filter=None, rest_api=False: (
            "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"
        ),
    )

    with pytest.raises(
        ADRException,
        match="requires ansys_installation and ansys_version",
    ):
        server.export_report_as_browser_pdf(
            report_guid="report-guid",
            file_name=str(tmp_path / "browser-report.pdf"),
        )


def test_export_browser_pdf_wraps_renderer_failures(tmp_path, monkeypatch) -> None:
    from ansys.dynamicreporting.core.utils import pdf_renderer

    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    server.set_username("nexus")
    server.set_password("cei")

    def fake_build_url_with_query(report_guid, query, item_filter=None, rest_api=False):
        return "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"

    class FakeRenderer:
        # Accept the complete production signature so this failure test catches
        # wrapping behavior without masking argument-forwarding regressions.
        def __init__(
            self,
            url,
            *,
            auth_cookies=None,
            landscape=False,
            margins=None,
            page_size=PDFPageSize.A3,
            width=None,
            height=None,
            render_timeout=30.0,
            ansys_installation=None,
            ansys_version=None,
            logger=None,
        ):
            return None

        def render_pdf(self):
            raise RuntimeError("Simulated renderer failure")

    monkeypatch.setattr(server, "build_url_with_query", fake_build_url_with_query)
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: requests.Session())
    monkeypatch.setattr(pdf_renderer, "_ReportURLPlaywrightPDFRenderer", FakeRenderer)

    # The surfaced error stays ADR-owned while preserving the renderer failure as the cause.
    with pytest.raises(ADRException, match=r"Browser PDF export failed\.$") as exc_info:
        server.export_report_as_browser_pdf(
            report_guid="report-guid",
            file_name=str(tmp_path / "browser-report.pdf"),
            ansys_installation="/opt/ansys/v271",
            ansys_version=271,
        )
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "Simulated renderer failure"


def test_build_playwright_cookie_uses_base_url_when_cookie_has_no_domain() -> None:
    cookie = requests.cookies.create_cookie(
        name="sessionid",
        value="session-token",
        domain="",
        path="/",
        secure=False,
    )

    assert r.Server._build_playwright_cookie(cookie, base_url="http://127.0.0.1:8000") == {
        "name": "sessionid",
        "value": "session-token",
        "url": "http://127.0.0.1:8000",
        "secure": False,
        "httpOnly": True,
    }


def test_build_playwright_cookie_requires_domain_or_base_url() -> None:
    cookie = requests.cookies.create_cookie(
        name="sessionid",
        value="session-token",
        domain="",
        path="/",
        secure=False,
    )

    with pytest.raises(ADRException, match="missing a domain and base URL"):
        r.Server._build_playwright_cookie(cookie)


def test_build_playwright_cookie_normalizes_value_less_cookie_to_empty_string() -> None:
    cookie = requests.cookies.create_cookie(
        name="sessionid",
        value=None,
        domain="127.0.0.1",
        path="/",
        secure=False,
    )

    assert r.Server._build_playwright_cookie(cookie)["value"] == ""


def test_build_playwright_cookie_passes_through_present_same_site_value() -> None:
    cookie = requests.cookies.create_cookie(
        name="sessionid",
        value="session-token",
        domain="127.0.0.1",
        path="/",
        secure=False,
        rest={"httponly": None, "samesite": "Experimental"},
    )

    playwright_cookie = r.Server._build_playwright_cookie(cookie)

    assert playwright_cookie["httpOnly"] is True
    assert playwright_cookie["sameSite"] == "Experimental"


def test_authenticate_browser_pdf_web_session_uses_fresh_session_without_shared_cookies(
    monkeypatch,
) -> None:
    shared_session = Mock()
    shared_session.cookies = requests.cookies.RequestsCookieJar()
    session = Mock()
    init_response = Mock()
    init_response.cookies.get.return_value = "csrf-token"
    login_response = Mock(status_code=requests.codes.ok)
    session.get.return_value = init_response
    session.post.return_value = login_response
    server = r.Server(url="http://127.0.0.1:8000", username="nexus", password="cei")
    server._http_session = shared_session

    monkeypatch.setattr(server, "_create_http_session", lambda: session)

    assert server._authenticate_browser_pdf_web_session() is session
    shared_session.get.assert_not_called()
    shared_session.post.assert_not_called()
    assert shared_session.cookies.get("sessionid") is None
    session.get.assert_called_once_with("http://127.0.0.1:8000/login/")
    session.post.assert_called_once_with(
        "http://127.0.0.1:8000/login/",
        data={
            # Server.get_auth() returns encoded bytes, so the Django login helper must continue
            # forwarding the same credentials shape into the browser login POST.
            "username": b"nexus",
            "password": b"cei",
            "csrfmiddlewaretoken": "csrf-token",
            "next": "/",
        },
    )


def test_authenticate_browser_pdf_web_session_returns_none_when_web_login_fails(
    monkeypatch,
) -> None:
    shared_session = Mock()
    shared_session.cookies = requests.cookies.RequestsCookieJar()
    session = Mock()
    init_response = Mock()
    init_response.cookies.get.return_value = "csrf-token"
    login_response = Mock(status_code=requests.codes.forbidden)
    session.get.return_value = init_response
    session.post.return_value = login_response
    server = r.Server(url="http://127.0.0.1:8000", username="nexus", password="cei")
    server._http_session = shared_session
    monkeypatch.setattr(server, "_create_http_session", lambda: session)

    assert server._authenticate_browser_pdf_web_session() is None
    shared_session.get.assert_not_called()
    shared_session.post.assert_not_called()
    assert shared_session.cookies.get("sessionid") is None


def test_authenticate_browser_pdf_web_session_returns_none_without_csrf_token(
    monkeypatch,
) -> None:
    shared_session = Mock()
    shared_session.cookies = requests.cookies.RequestsCookieJar()
    session = Mock()
    init_response = Mock()
    init_response.cookies.get.return_value = None
    session.get.return_value = init_response
    server = r.Server(url="http://127.0.0.1:8000", username="nexus", password="cei")
    server._http_session = shared_session
    monkeypatch.setattr(server, "_create_http_session", lambda: session)

    assert server._authenticate_browser_pdf_web_session() is None
    session.post.assert_not_called()
    shared_session.get.assert_not_called()
    shared_session.post.assert_not_called()
    assert shared_session.cookies.get("sessionid") is None


def test_get_browser_auth_cookies_returns_empty_list_without_configured_auth(monkeypatch) -> None:
    server = r.Server()

    def fail_if_called():
        raise AssertionError("auth helper should not run")

    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", fail_if_called)

    assert server._get_browser_auth_cookies() == []


def test_get_browser_auth_cookies_requires_authenticated_session(monkeypatch) -> None:
    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    server.set_username("nexus")
    server.set_password("cei")

    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: None)

    with pytest.raises(ADRException, match="Unable to authenticate the browser PDF web session"):
        server._get_browser_auth_cookies()


def test_export_browser_pdf_wraps_output_write_failures(tmp_path, monkeypatch) -> None:
    from ansys.dynamicreporting.core.utils import pdf_renderer

    server = r.Server()
    server.set_URL("http://127.0.0.1:8000")
    server.set_username("nexus")
    server.set_password("cei")

    class FakeRenderer:
        def __init__(self, url, **kwargs):
            self.url = url

        def render_pdf(self):
            return b"%PDF-browser"

    monkeypatch.setattr(
        server,
        "build_url_with_query",
        lambda report_guid, query, item_filter=None, rest_api=False: (
            "http://127.0.0.1:8000/reports/report_display/?view=report-guid&print=pdf"
        ),
    )
    monkeypatch.setattr(server, "_authenticate_browser_pdf_web_session", lambda: requests.Session())
    monkeypatch.setattr(pdf_renderer, "_ReportURLPlaywrightPDFRenderer", FakeRenderer)

    output_directory = tmp_path / "browser-report.pdf"
    output_directory.mkdir()

    # A write-path failure is wrapped in the same clean ADR error while preserving the filesystem
    # error as the chained cause.
    with pytest.raises(ADRException, match=r"Browser PDF export failed\.$") as exc_info:
        server.export_report_as_browser_pdf(
            report_guid="report-guid",
            file_name=str(output_directory),
            ansys_installation="/opt/ansys/v271",
            ansys_version=271,
        )
    assert isinstance(exc_info.value.__cause__, OSError)


@pytest.mark.ado_test
def test_export_pdf(adr_service_query, get_exec) -> None:
    exec_basis = get_exec
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        success = True
    except SyntaxError:
        success = False
    s = adr_service_query.serverobj
    if exec_basis:
        if environ.get("ANSYS_REL_INT_I"):
            ansys_version = int(environ.get("ANSYS_REL_INT_I"))
        else:
            import re

            matches = re.search(r".*v([0-9]{3}).*", exec_basis)
            ansys_version = int(matches.group(1))
        s.export_report_as_pdf(
            report_guid=my_report.report.guid,
            file_name="mytest",
            exec_basis=exec_basis,
            ansys_version=ansys_version,
        )
    else:
        # If no local installation, then you can not run the routine for pdf conversion. OSError expected.
        try:
            s.export_report_as_pdf(report_guid=my_report.report.guid, file_name="mytest")
        except OSError:
            success = True
    assert success is True


@pytest.mark.ado_test
def test_export_pdf_with_filter(adr_service_query, get_exec) -> None:
    exec_basis = get_exec
    item_filter = "A|i_type|cont|image;"
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        success = True
    except SyntaxError:
        success = False
    s = adr_service_query.serverobj
    if exec_basis:
        if environ.get("ANSYS_REL_INT_I"):
            ansys_version = int(environ.get("ANSYS_REL_INT_I"))
        else:
            import re

            matches = re.search(r".*v([0-9]{3}).*", exec_basis)
            ansys_version = int(matches.group(1))
        s.export_report_as_pdf(
            report_guid=my_report.report.guid,
            file_name="mytest",
            exec_basis=exec_basis,
            ansys_version=ansys_version,
            item_filter=item_filter,
        )
    else:
        # If no local installation, then you can not run the routine for pdf conversion. OSError expected.
        try:
            s.export_report_as_pdf(
                report_guid=my_report.report.guid, file_name="mytest", item_filter=item_filter
            )
        except OSError:
            success = True
    assert success is True


# --- Regression tests: launcher paths must never surface InvalidAnsysPath -----
# The install-resolution hardening routed launcher paths through a strict resolver
# that raises InvalidAnsysPath when no local install is found. These tests lock the
# backward-compatible failure modes: run_nexus_utility must fail as OSError (the
# export_report_as_pdf contract), and launch_local_database_server must return False
# or raise ServerLaunchError per raise_exception -- never InvalidAnsysPath.
#
# The functions under test run the real resolver and error paths. Only external
# discovery inputs and the unrelated network probe are isolated from the host.


def _isolate_install_discovery(monkeypatch, tmp_path, *additional_versions) -> None:
    """Keep implicit install discovery independent of the host machine."""
    install_versions = (*AUTO_DETECT_INSTALL_VERSIONS, *additional_versions)
    for variable in [
        "PYADR_ANSYS_INSTALLATION",
        "CEIDEVROOTDOS",
        *(f"AWP_ROOT{version}" for version in install_versions),
    ]:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setitem(sys.modules, "enve", None)

    def missing_default_release_root(install_version):
        return tmp_path / "missing_installs" / f"v{install_version}"

    monkeypatch.setattr(common_utils, "_default_release_root", missing_default_release_root)


def _create_minimal_local_database(database_dir: Path) -> None:
    """Create the files required by ``validate_local_db()``."""
    database_dir.mkdir()
    (database_dir / "db.sqlite3").touch()
    (database_dir / "media").mkdir()


def _raise_no_running_server(self, *args, **kwargs):
    # Make the "is a server already running?" probe conclude "no" so execution
    # reaches the explicit missing-install guard without a network call.
    raise ConnectionError("no server running")


def _assert_api_lock_released(lock_dir: Path) -> None:
    """Prove that the launcher released its real API lock."""
    lock = r.filelock.nexus_file_lock(str(lock_dir / ".nexus_api.lock"))
    lock.acquire(timeout=0.1)
    try:
        assert lock.is_locked
    finally:
        lock.release()


@pytest.mark.ado_test
@pytest.mark.parametrize("raise_exception", [True, False])
def test_launch_existing_unsupported_server_fails_fast(
    monkeypatch, tmp_path, raise_exception
) -> None:
    database_dir = tmp_path / "database"
    _create_minimal_local_database(database_dir)
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(lock_dir))
    monkeypatch.setattr(
        r.Server,
        "validate",
        lambda self: (_ for _ in ()).throw(
            UnsupportedServerVersionError("server reports product release 25.1")
        ),
    )
    popen = Mock(side_effect=AssertionError("Popen must not run for an unsupported server"))
    monkeypatch.setattr(r.subprocess, "Popen", popen)

    def launch_server():
        return r.launch_local_database_server(
            parent=None,
            directory=str(database_dir),
            port=8000,
            raise_exception=raise_exception,
            verbose=False,
            exec_basis=str(tmp_path / "install"),
            ansys_version=int(_supported_server_install_version()),
        )

    if raise_exception:
        with pytest.raises(UnsupportedServerVersionError, match="25.1"):
            launch_server()
    else:
        assert launch_server() is False

    popen.assert_not_called()
    _assert_api_lock_released(lock_dir)


@pytest.mark.ado_test
@pytest.mark.parametrize("raise_exception", [True, False])
def test_launch_polling_unsupported_server_version_stops_without_retrying(
    monkeypatch, tmp_path, raise_exception
) -> None:
    database_dir = tmp_path / "database"
    _create_minimal_local_database(database_dir)
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(lock_dir))
    validate_calls = 0

    def validate_then_reject(self):
        nonlocal validate_calls
        validate_calls += 1
        if validate_calls == 1:
            raise ConnectionError("no server running")
        raise UnsupportedServerVersionError("server reports product release 25.1")

    class RunningProcess:
        stderr = Mock()
        stdout = Mock()

        def poll(self):
            return None

    stop_background_server = Mock()
    monkeypatch.setattr(r.Server, "validate", validate_then_reject)
    monkeypatch.setattr(r.subprocess, "Popen", Mock(return_value=RunningProcess()))
    monkeypatch.setattr(r, "stop_background_local_server", stop_background_server)

    def launch_server():
        return r.launch_local_database_server(
            parent=None,
            directory=str(database_dir),
            port=8000,
            raise_exception=raise_exception,
            verbose=False,
            exec_basis=str(tmp_path / "install"),
            ansys_version=int(_supported_server_install_version()),
        )

    if raise_exception:
        with pytest.raises(UnsupportedServerVersionError, match="25.1"):
            launch_server()
    else:
        assert launch_server() is False

    assert validate_calls == 2
    stop_background_server.assert_called_once_with(str(database_dir.resolve()))
    _assert_api_lock_released(lock_dir)


@pytest.mark.ado_test
def test_launch_polling_permission_denied_stops_without_retrying(monkeypatch, tmp_path) -> None:
    database_dir = tmp_path / "database"
    _create_minimal_local_database(database_dir)
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(lock_dir))
    validate_calls = 0

    def validate_then_deny(self):
        nonlocal validate_calls
        validate_calls += 1
        if validate_calls == 1:
            raise ConnectionError("no server running")
        raise r.exceptions.PermissionDenied("Invalid credentials")

    class RunningProcess:
        stderr = Mock()
        stdout = Mock()

        def poll(self):
            return None

    stop_background_server = Mock()
    popen = Mock(return_value=RunningProcess())
    monkeypatch.setattr(r.Server, "validate", validate_then_deny)
    monkeypatch.setattr(r.subprocess, "Popen", popen)
    monkeypatch.setattr(r, "stop_background_local_server", stop_background_server)

    with pytest.raises(e.ServerConnectionError, match="Potential username/password error"):
        r.launch_local_database_server(
            parent=None,
            directory=str(database_dir),
            port=8000,
            raise_exception=False,
            verbose=False,
            exec_basis=str(tmp_path / "install"),
            ansys_version=int(_supported_server_install_version()),
        )

    assert validate_calls == 2
    popen.assert_called_once()
    stop_background_server.assert_called_once_with(str(database_dir.resolve()))
    _assert_api_lock_released(lock_dir)


@pytest.mark.ado_test
def test_create_new_local_database_no_install_wraps_resolution_error(monkeypatch, tmp_path) -> None:
    """Wrap install-resolution failures in DBCreationFailedError."""
    _isolate_install_discovery(monkeypatch, tmp_path)

    with pytest.raises(DBCreationFailedError) as exc_info:
        r.create_new_local_database(
            parent=None,
            directory=tmp_path / "no_install_database",
            run_local=True,
            raise_exception=True,
        )

    assert "Could not locate a valid ADR installation" in str(exc_info.value)


@pytest.mark.ado_test
def test_run_nexus_utility_no_install_raises_oserror(monkeypatch, tmp_path) -> None:
    # export_report_as_pdf reports a missing local installation as OSError.
    _isolate_install_discovery(monkeypatch, tmp_path)

    with pytest.raises(OSError):
        r.run_nexus_utility(["report_save_pdf", "http://127.0.0.1:0", "out.pdf"])


@pytest.mark.ado_test
def test_run_nexus_utility_no_install_uses_explicit_version(monkeypatch, tmp_path) -> None:
    _isolate_install_discovery(monkeypatch, tmp_path)

    with pytest.raises(FileNotFoundError, match="cpython261"):
        r.run_nexus_utility(
            ["report_save_pdf", "http://127.0.0.1:0", "out.pdf"],
            ansys_version=261,
        )


@pytest.mark.ado_test
def test_run_nexus_utility_invalid_explicit_root_raises_oserror(tmp_path) -> None:
    """Translate strict resolution failure into the historical OSError contract."""
    invalid_release_root = tmp_path / "missing_release_root"

    with pytest.raises(OSError, match="no local ADR installation"):
        r.run_nexus_utility(
            ["report_save_pdf", "http://127.0.0.1:0", "out.pdf"],
            exec_basis=str(invalid_release_root),
        )


@pytest.mark.ado_test
def test_run_nexus_utility_preserves_complete_explicit_pair(monkeypatch, tmp_path) -> None:
    """Use a complete supported product-root/version pair without inference."""
    install_version = 261
    product_root = tmp_path / f"v{install_version}" / "ADR"
    django_dir = product_root / f"nexus{install_version}" / "django"
    django_dir.mkdir(parents=True)
    nexus_utility = product_root / f"nexus{install_version}" / "nexus_utility.py"
    nexus_utility.touch()
    app = product_root / "bin" / f"cpython{install_version}"
    app.parent.mkdir()
    app.touch()
    resolver = Mock(side_effect=AssertionError("complete explicit pairs must not be resolved"))
    utility_call = Mock(return_value=0)
    monkeypatch.setattr(common_utils, "resolve_install_info", resolver)
    monkeypatch.setattr(r.report_utils, "enve_arch", lambda: "linux")
    monkeypatch.setattr(r.subprocess, "call", utility_call)

    utility_args = ["report_save_pdf", "http://127.0.0.1:0", "out.pdf"]
    r.run_nexus_utility(
        utility_args,
        exec_basis=str(product_root),
        ansys_version=install_version,
    )

    resolver.assert_not_called()
    utility_call.assert_called_once_with(
        args=[str(app), str(nexus_utility), *utility_args],
        stdout=r.subprocess.DEVNULL,
        stderr=r.subprocess.DEVNULL,
        stdin=r.subprocess.DEVNULL,
        cwd=str(django_dir),
    )


@pytest.mark.ado_test
def test_validate_local_db_version_uses_resolved_install_version(monkeypatch, tmp_path) -> None:
    release_root = tmp_path / "v261"
    django_dir = release_root / "ADR" / "nexus261" / "django"
    django_dir.mkdir(parents=True)
    (django_dir / "manage.py").touch()
    monkeypatch.setenv("PYADR_ANSYS_INSTALLATION", str(release_root))

    media_dir = tmp_path / "media"
    media_dir.mkdir()
    (media_dir / "csf_conversion_version").write_text("27.1")

    assert r.validate_local_db_version(tmp_path) is False


@pytest.mark.ado_test
def test_launch_no_install_returns_false(monkeypatch, tmp_path) -> None:
    # The launch error handler returns False when raise_exception is disabled.
    _isolate_install_discovery(monkeypatch, tmp_path)
    database_dir = tmp_path / "database"
    _create_minimal_local_database(database_dir)
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(lock_dir))
    # Avoid a network call while allowing the real database and install checks to run.
    monkeypatch.setattr(r.Server, "validate", _raise_no_running_server)
    popen = Mock(side_effect=AssertionError("Popen must not run without an installation"))
    monkeypatch.setattr(r.subprocess, "Popen", popen)

    result = r.launch_local_database_server(
        parent=None,
        directory=str(database_dir),
        port=8000,
        raise_exception=False,
        verbose=False,
    )
    assert result is False
    popen.assert_not_called()
    _assert_api_lock_released(lock_dir)


@pytest.mark.ado_test
def test_launch_no_install_raises_server_launch_error(monkeypatch, tmp_path) -> None:
    # The launch error handler raises ServerLaunchError when requested.
    _isolate_install_discovery(monkeypatch, tmp_path)
    database_dir = tmp_path / "database"
    _create_minimal_local_database(database_dir)
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(lock_dir))
    monkeypatch.setattr(r.Server, "validate", _raise_no_running_server)
    popen = Mock(side_effect=AssertionError("Popen must not run without an installation"))
    monkeypatch.setattr(r.subprocess, "Popen", popen)

    with pytest.raises(e.ServerLaunchError):
        r.launch_local_database_server(
            parent=None,
            directory=str(database_dir),
            port=8000,
            raise_exception=True,
            verbose=False,
        )

    popen.assert_not_called()
    _assert_api_lock_released(lock_dir)


@pytest.mark.ado_test
def test_export_pptx_error(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    s = adr_service_query.serverobj
    success = False
    try:
        # exports the root report instead of the pptx link.
        s.export_report_as_pptx(report_guid=my_report.report.guid, file_name="mypresentation")
    except Exception as e:
        print(f"Expected exception received: {str(e)}")
        success = True
    assert success is True


def test_get_pptx(adr_service_query, tmp_path) -> None:
    db_dir = tmp_path / "test_get_pptx"
    my_report = adr_service_query.get_report(report_name="My Top Report")
    s = adr_service_query.serverobj
    try:
        # scrape all pptx reports from root report
        s.get_pptx_from_report(report_guid=my_report.report.guid, directory_name=db_dir, query=None)
    except Exception as e:
        print(f"Exception received: {str(e)}")
        success = False
    else:
        success = True
    assert success is True


def test_copy_template(adr_service_query, tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_copy_template"
    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=db_dir,
            port=8000 + randint(0, 3999),
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=db_dir,
            port=8000 + randint(0, 3999),
        )
    tmp_adr.start(create_db=True, exit_on_close=True, delete_db=True)
    s = tmp_adr.serverobj
    succ = s.copy_items(
        source=adr_service_query.serverobj, obj_type="template", progress=False, progress_qt=False
    )
    tmp_adr.stop()
    assert succ


def test_groups(adr_service_create) -> None:
    s = adr_service_create.serverobj
    succ = s.get_auth() == (b"nexus", b"cei")
    succ_two = s.get_user_groups() == ["nexus"]
    s.cur_username = ""
    succ_three = s.get_user_groups() == []
    s.cur_username = "nexus"
    assert succ and succ_two and succ_three


def test_acls_start(tmp_path, get_exec) -> None:
    db_dir = tmp_path / "test_acls_start"
    port_r = 8000 + randint(0, 3999)
    if get_exec != "":
        tmp_adr = Service(
            ansys_installation=get_exec,
            db_directory=db_dir,
            port=port_r,
        )
    else:
        tmp_adr = Service(
            ansys_installation="docker",
            docker_image=DOCKER_DEV_REPO_URL,
            db_directory=db_dir,
            port=port_r,
        )
    r.create_new_local_database(
        parent=None,
        directory=db_dir,
        exec_basis=tmp_adr._ansys_installation,
        ansys_version=tmp_adr._ansys_version,
    )
    succ = False
    try:
        r.launch_local_database_server(parent=None, directory=db_dir, raise_exception=True, aa=True)
    except TypeError as e:
        succ = "Unknown keyword:" in str(e)
    succ_two = not r.launch_local_database_server(
        parent=None, directory=db_dir, raise_exception=False, aa=True
    )
    succ_three = not r.launch_local_database_server(parent=None, directory=db_dir, acls=True)
    assert succ and succ_two and succ_three


@pytest.mark.ado_test
def test_get_templates_as_dict(adr_service_create) -> bool:
    server = adr_service_create.serverobj

    # Level 0
    template_01 = server.create_template(name="A", parent=None, report_type="Layout:basic")
    server.put_objects(template_01)

    # Level 1
    template_02 = server.create_template(name="B", parent=template_01, report_type="Layout:basic")
    template_04 = server.create_template(name="C", parent=template_01, report_type="Layout:basic")
    server.put_objects([template_02, template_04])

    # Level 2
    template_03 = server.create_template(name="D", parent=template_02, report_type="Layout:basic")
    server.put_objects(template_03)

    # Updates the reports with change in children
    server.put_objects(template_02)
    server.put_objects(template_01)

    templates = server.get_objects(objtype=ro.TemplateREST)
    for template in templates:
        if template.master:
            root_guid = template.guid
            break

    templates_json = server.get_templates_as_dict(root_guid)
    assert len(templates_json) == 4
    assert templates_json["Template_0"]["name"] == "A"
    assert templates_json["Template_0"]["report_type"] == "Layout:basic"
    assert templates_json["Template_0"]["tags"] == ""
    assert templates_json["Template_0"]["params"] == {}
    assert templates_json["Template_0"]["sort_selection"] == ""
    assert templates_json["Template_0"]["item_filter"] == ""
    assert templates_json["Template_0"]["parent"] is None
    assert templates_json["Template_0"]["children"] == ["Template_1", "Template_2"]
    server.del_objects(templates)


@pytest.mark.ado_test
def test_load_templates_from_file_no_such_file(adr_service_create) -> None:
    server = adr_service_create.serverobj
    with pytest.raises(FileNotFoundError, match="The file 'nonexistent.json' does not exist."):
        server.load_templates_from_file("nonexistent.json")


@pytest.mark.ado_test
def test_load_templates_from_file(adr_service_create) -> None:
    server = adr_service_create.serverobj

    # Path to the sample JSON file
    sample_file = Path(__file__).parent / "test_data" / "sample.json"

    # Call the method
    server.load_templates_from_file(sample_file)

    # Verify templates were loaded correctly
    templates = server.get_objects(objtype=ro.TemplateREST)
    assert len(templates) == 4
    assert any(template.name == "A" for template in templates)
    assert any(template.name == "B" for template in templates)
    assert any(template.name == "C" for template in templates)
    assert any(template.name == "D" for template in templates)

    # Clean up
    server.del_objects(templates)


@pytest.mark.ado_test
def test_load_templates(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    server.load_templates(templates_json)
    templates = server.get_objects(objtype=ro.TemplateREST)
    assert len(templates) == 4

    template_guid_map = {}
    for template in templates:
        template_guid_map[template.guid] = template.name

    for template in templates:
        if template.name == "A":
            assert template.report_type == "Layout:basic"
            assert template.tags == ""
            assert template.get_params() == {}
            assert template.get_property() == {}
            assert template.get_sort_fields() == []
            assert template.get_sort_selection() == ""
            assert template.item_filter == ""
            assert template.get_filter_mode() == "items"
            assert template.parent is None
            children = []
            for child in template.children:
                children.append(template_guid_map[child])
            assert children == ["B", "C"]
            break
    server.del_objects(templates)


@pytest.mark.ado_test
def test_check_templates_id_name(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "WRONG_NAME": {  # Error
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=re.escape("Missing parent template 'Template_0' for 'Template_1'."),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_check_templates_parent_name(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "WRONG_NAME",  # Error
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=re.escape("Missing parent template 'WRONG_NAME' for 'Template_1'."),
    ):
        server.load_templates(templates_json)
    templates = server.get_objects(objtype=ro.TemplateREST)
    server.del_objects(templates)


@pytest.mark.ado_test
def test_check_templates_children_name(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "WRONG_NAME"],  # Error
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=re.escape("Missing child template 'WRONG_NAME' under 'Template_0'."),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_check_templates_missing_necessary_key(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            # Missing name
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=(
            "The loaded JSON file is missing a necessary key: 'name'\n"
            "Please check the entries under 'Template_0'."
        ),
    ):
        server.load_templates(templates_json)


class CapturingHandler(logging.Handler):
    def __init__(self, level=logging.NOTSET):
        super().__init__(level)
        self.records = []  # Store log records

    def emit(self, record):
        self.records.append(self.format(record))  # Store formatted log message

    def get_recent_warnings(self):
        # Return the most recent warning and higher-level messages
        return [
            record for record in self.records if record.startswith("WARNING") or "WARNING" in record
        ]


@pytest.mark.ado_test
def test_check_templates_extra_keys_with_logger(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
            "extra_key": "",  # Extra key
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }

    capture_handler = CapturingHandler()
    formatter = logging.Formatter("%(levelname)s - %(message)s")
    capture_handler.setFormatter(formatter)
    adr_service_create.logger.setLevel(logging.WARNING)
    adr_service_create.logger.addHandler(capture_handler)

    server.load_templates(templates_json, adr_service_create.logger)

    recent_warnings = capture_handler.get_recent_warnings()
    assert (
        recent_warnings[-1]
        == "WARNING - There are some extra keys under 'Template_0': ['extra_key']"
    )


@pytest.mark.ado_test
def test_check_templates_report_type(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:WRONG",  # Error
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=("The loaded JSON file has an invalid 'report_type' value: 'Layout:WRONG'"),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_check_templates_item_filter_parts(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "A|d_name|cont;",  # Error
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=(
            "The loaded JSON file does not follow the correct item_filter convention!\n"
            "Each part should be divided by '|', while the input is 'A|d_name|cont' under 'Template_0', which does not have 4 '|'s"
        ),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_check_templates_item_filter_part0(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "W|d_name|cont|12-10.2_2.38.case;",  # Error
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=(
            "The loaded JSON file does not follow the correct item_filter convention!\n"
            "The first part of the filter can only be 'A' or 'O', while the first part of the input is 'W' under 'Template_0'"
        ),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_check_templates_item_filter_part1(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    templates_json = {
        "Template_0": {
            "name": "A",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "A|w_name|cont|12-10.2_2.38.case;",  # Error
            "parent": None,
            "children": ["Template_1", "Template_2"],
        },
        "Template_1": {
            "name": "B",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": ["Template_3"],
        },
        "Template_3": {
            "name": "D",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_1",
            "children": [],
        },
        "Template_2": {
            "name": "C",
            "report_type": "Layout:basic",
            "tags": "",
            "params": {},
            "sort_selection": "",
            "item_filter": "",
            "parent": "Template_0",
            "children": [],
        },
    }
    with pytest.raises(
        JSONImportError,
        match=re.escape(
            "The loaded JSON file does not follow the correct item_filter convention!\n"
            "The second part of the filter can only be '['i_', 's_', 'd_', 't_']', while the second part of the input is 'w_name' under 'Template_0'"
        ),
    ):
        server.load_templates(templates_json)


@pytest.mark.ado_test
def test_put_objects_bad_request_tmp_name(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_template = server.create_template(name="testing" * 255, report_type="Layout:box")
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure name has no more than 255 characters.")
    ):
        server.put_objects(test_template)


@pytest.mark.ado_test
def test_put_objects_bad_request_tmp_item_filter(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_template = server.create_template(name="testing", report_type="Layout:box")
    test_template.item_filter = "testing" * 1024
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure item_filter has no more than 1024 characters.")
    ):
        server.put_objects(test_template)


@pytest.mark.ado_test
def test_put_objects_bad_request_itm_name(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_item = server.create_item(name="testing" * 255)
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure name has no more than 255 characters.")
    ):
        server.put_objects(test_item)


@pytest.mark.ado_test
def test_put_objects_bad_request_itm_source(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_item = server.create_item(name="testing")
    test_item.source = "testing" * 80
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure source has no more than 80 characters.")
    ):
        server.put_objects(test_item)


@pytest.mark.ado_test
def test_put_objects_bad_request_itm_type(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_item = server.create_item(name="testing")
    test_item.type = "testing" * 16
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure type has no more than 16 characters.")
    ):
        server.put_objects(test_item)


@pytest.mark.ado_test
def test_put_objects_bad_request_ds_filename(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_dataset = server.get_default_dataset()
    test_dataset.filename = "testing" * 256
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure filename has no more than 256 characters.")
    ):
        server.put_objects(test_dataset)


@pytest.mark.ado_test
def test_put_objects_bad_request_ds_dirname(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_dataset = server.get_default_dataset()
    test_dataset.dirname = "testing" * 256
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure dirname has no more than 256 characters.")
    ):
        server.put_objects(test_dataset)


@pytest.mark.ado_test
def test_put_objects_bad_request_ds_format(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_dataset = server.get_default_dataset()
    test_dataset.format = "testing" * 50
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure format has no more than 50 characters.")
    ):
        server.put_objects(test_dataset)


@pytest.mark.ado_test
def test_put_objects_bad_request_se_hostname(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_session = server.get_default_session()
    test_session.hostname = "testing" * 50
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure hostname has no more than 50 characters.")
    ):
        server.put_objects(test_session)


@pytest.mark.ado_test
def test_put_objects_bad_request_se_platform(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_session = server.get_default_session()
    test_session.platform = "testing" * 50
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure platform has no more than 50 characters.")
    ):
        server.put_objects(test_session)


@pytest.mark.ado_test
def test_put_objects_bad_request_se_application(adr_service_create) -> bool:
    server = adr_service_create.serverobj
    test_session = server.get_default_session()
    test_session.application = "testing" * 40
    with pytest.raises(
        BadRequestError, match=re.escape("Ensure application has no more than 40 characters.")
    ):
        server.put_objects(test_session)
