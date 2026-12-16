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
import os
from types import SimpleNamespace
import warnings

import pytest

from ansys.dynamicreporting.core import PDFPageSize, Report, Service
from ansys.dynamicreporting.core.exceptions import ADRException
from ansys.dynamicreporting.core.utils import report_remote_server


@pytest.mark.ado_test
def test_geturl_report(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    url = my_report.get_url()
    assert "http:" in url


@pytest.mark.ado_test
def test_geturl_report_deprecated(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        _ = my_report.get_url(filter="A|i_type|cont|image;")
    assert "The 'filter' parameter is deprecated" in str(w[-1].message)


@pytest.mark.ado_test
def test_geturl_report_with_filter(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    url = my_report.get_url(item_filter="A|b_type|cont|image;")
    assert "http:" in url


def test_visualize_report(adr_service_query) -> None:
    success = False
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            my_report = adr_service_query.get_report(report_name="My Top Report")
            my_report.visualize(filter="A|i_type|cont|image;")
        success = True
    except SyntaxError:
        success = False
    assert success is True and "The 'filter' parameter is deprecated" in str(w[-1].message)


def test_visualize_deprecated(adr_service_query) -> None:
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        my_report.visualize()
        my_report.visualize(new_tab=True)
        success = True
    except SyntaxError:
        success = False
    assert success is True


def test_iframe_report(adr_service_query) -> None:
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        _ = my_report.get_iframe()
        success = True
    except SyntaxError:
        success = False
    assert success is True


def test_iframe_report_deprecated(adr_service_query) -> None:
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            _ = my_report.get_iframe(filter='"A|b_type|cont|image;"')
        success = True
    except SyntaxError:
        success = False
    assert success is True and "The 'filter' parameter is deprecated" in str(w[-1].message)


@pytest.mark.ado_test
def test_unit_report_url(request) -> None:
    logfile = os.path.join(request.fspath.dirname, "outfile_3.txt")
    a = Service(logfile=logfile)
    a.serverobj = report_remote_server.Server()
    myreport = Report(service=a)
    _ = myreport.get_url()
    err_msg = False
    with open(logfile) as file:
        for line in file:
            if "" in line:
                err_msg = True
    assert err_msg


def test_unit_report_visualize(request) -> None:
    logfile = os.path.join(request.fspath.dirname, "outfile_6.txt")
    a = Service(logfile=logfile)
    a.serverobj = report_remote_server.Server()
    myreport = Report(service=a)
    myreport.visualize()
    err_msg = False
    with open(logfile) as file:
        for line in file:
            if "Error: could not obtain url for report" in line:
                err_msg = True
    assert err_msg


@pytest.mark.ado_test
def test_unit_report_iframe(request) -> None:
    logfile = os.path.join(request.fspath.dirname, "outfile_6.txt")
    a = Service(logfile=logfile)
    a.serverobj = report_remote_server.Server()
    myreport = Report(service=a)
    _ = myreport.get_iframe()
    err_msg = False
    with open(logfile) as file:
        for line in file:
            if "No connection to any server" in line:
                err_msg = True
    assert err_msg


@pytest.mark.ado_test
def test_unit_no_url(request) -> None:
    logfile = os.path.join(request.fspath.dirname, "outfile_6.txt")
    a = Service(logfile=logfile)
    a.serverobj = report_remote_server.Server()
    myreport = Report(service=a)
    _ = myreport.get_url()
    err_msg = False
    with open(logfile) as file:
        for line in file:
            if "No connection to any server" in line:
                err_msg = True
    assert err_msg


def test_export_pdf_returns_false_on_failure(tmp_path, monkeypatch) -> None:
    def fake_export_report_as_pdf(**kwargs):
        raise RuntimeError("Simulated pdf export failure")

    serverobj = SimpleNamespace()
    monkeypatch.setattr(serverobj, "export_report_as_pdf", fake_export_report_as_pdf, raising=False)
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-export-pdf"),
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        success = my_report.export_pdf(filename=str(tmp_path / "report.pdf"))

    assert success is False
    assert len(w) == 1
    assert issubclass(w[-1].category, UserWarning)
    assert "Simulated pdf export failure" in str(w[-1].message)
    # The warning points at the caller, not at the renamed_parameter decorator.
    assert w[-1].filename == __file__


@pytest.mark.ado_test
def test_save_as_pdf(adr_service_query, request, get_exec) -> None:
    exec_basis = get_exec
    if exec_basis:
        success = False
        try:
            my_report = adr_service_query.get_report(report_name="My Top Report")
            pdf_file = os.path.join(request.fspath.dirname, "again_mytest")
            success = my_report.export_pdf(filename=pdf_file)
        except Exception as e:
            print(f"Exception received: {str(e)}")
            success = False
    else:  # If no local installation, then skip this test
        success = True
    assert success is True


@pytest.mark.ado_test
def test_save_as_pdf_with_filter(adr_service_query, request, get_exec) -> None:
    exec_basis = get_exec
    if exec_basis:
        success = False
        try:
            my_report = adr_service_query.get_report(report_name="My Top Report")
            pdf_file = os.path.join(request.fspath.dirname, "again_mytest_filter")
            success = my_report.export_pdf(filename=pdf_file, item_filter="A|i_type|cont|image;")
        except Exception as e:
            print(f"Exception received: {str(e)}")
            success = False
    else:  # If no local installation, then skip this test
        success = True
    assert success is True


def test_export_browser_pdf_forwards_options(tmp_path, monkeypatch) -> None:
    """Keep the public Report facade lossless across the server export boundary."""
    captured: dict[str, object] = {}

    def fake_export_report_as_browser_pdf(report_guid, filename, **kwargs):
        captured["report_guid"] = report_guid
        captured["filename"] = filename
        captured.update(kwargs)

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_browser_pdf", fake_export_report_as_browser_pdf, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-browser-pdf"),
        # Forwarded as ansys_installation/ansys_version so the remote render uses the packed browser.
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    output_file = tmp_path / "browser-report.pdf"
    margins = {"top": "8mm", "right": "14mm", "bottom": "8mm", "left": "14mm"}
    success = my_report.export_browser_pdf(
        filename=str(output_file),
        query_params={"colormode": "dark"},
        item_filter="A|i_tags|cont|dp=dp227;",
        landscape=True,
        margins=margins,
        page_size=PDFPageSize.A3,
        width="12in",
        height="18in",
        render_timeout=12.5,
    )

    # Width and height remain observable even with a fixed format; precedence is
    # enforced by the renderer rather than silently rewriting public inputs here.
    assert success is True
    assert captured["report_guid"] == "report-guid"
    assert captured["filename"] == str(output_file)
    assert captured["query"] == {"colormode": "dark"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["landscape"] is True
    assert captured["margins"] == margins
    assert captured["page_size"] is PDFPageSize.A3
    assert captured["width"] == "12in"
    assert captured["height"] == "18in"
    assert captured["render_timeout"] == 12.5
    assert captured["ansys_installation"] == "/opt/ansys/v271"
    assert captured["ansys_version"] == 271


def test_export_browser_pdf_returns_false_on_failure(tmp_path, monkeypatch) -> None:
    def fake_export_report_as_browser_pdf(report_guid, filename, **kwargs):
        raise RuntimeError("Simulated browser export failure")

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_browser_pdf", fake_export_report_as_browser_pdf, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-browser-pdf"),
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(filename=str(tmp_path / "browser-report.pdf"))

    assert success is False


def test_export_browser_pdf_warns_with_specific_readiness_failure_reason(
    tmp_path, monkeypatch
) -> None:
    # A renderer readiness timeout (e.g. Plotly charts never finishing) surfaces as an
    # ADRException with a specific reason. That reason must reach the caller through both the
    # log and a UserWarning, not just a generic failure message, even though the caller only
    # sees a boolean return value.
    failure_reason = "Browser PDF rendering failed: Plotly charts timed out after 120.0s"

    def fake_export_report_as_browser_pdf(report_guid, filename, **kwargs):
        raise ADRException(failure_reason)

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_browser_pdf", fake_export_report_as_browser_pdf, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-browser-pdf"),
        _ansys_installation="/opt/ansys/v271",
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        success = my_report.export_browser_pdf(
            filename=str(tmp_path / "browser-report.pdf"), render_timeout=120.0
        )

    assert success is False
    assert len(w) == 1
    assert issubclass(w[-1].category, UserWarning)
    assert failure_reason in str(w[-1].message)
    # The warning points at the caller, not at the renamed_parameter decorator.
    assert w[-1].filename == __file__


def test_export_browser_pdf_returns_false_without_service(tmp_path) -> None:
    my_report = Report(
        service=None, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(filename=str(tmp_path / "browser-report.pdf"))

    assert success is False


def test_export_browser_pdf_returns_false_without_serverobj(tmp_path) -> None:
    service = SimpleNamespace(serverobj=None, logger=logging.getLogger("test-report-export-guards"))
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    success = my_report.export_browser_pdf(filename=str(tmp_path / "browser-report.pdf"))

    assert success is False


def test_export_html_preserves_service_asset_version_override() -> None:
    """Keep the legacy high-level Report.export_html asset-version behavior."""
    captured: dict[str, object] = {}

    def fake_export_report_as_html(**kwargs):
        captured.update(kwargs)

    service = SimpleNamespace(
        serverobj=SimpleNamespace(export_report_as_html=fake_export_report_as_html),
        logger=logging.getLogger("test-report-export-html"),
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    assert my_report.export_html(directory_name="html-output") is True
    assert captured["ansys_version"] == 271


def test_export_html_returns_false_on_failure(tmp_path, monkeypatch) -> None:
    def fake_export_report_as_html(**kwargs):
        raise RuntimeError("Simulated html export failure")

    serverobj = SimpleNamespace()
    monkeypatch.setattr(
        serverobj, "export_report_as_html", fake_export_report_as_html, raising=False
    )
    service = SimpleNamespace(
        serverobj=serverobj,
        logger=logging.getLogger("test-report-export-html"),
        _ansys_version=271,
    )
    my_report = Report(
        service=service, report_name="My Top Report", report_obj=SimpleNamespace(guid="report-guid")
    )

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        success = my_report.export_html(directory_name=str(tmp_path))

    assert success is False
    assert len(w) == 1
    assert issubclass(w[-1].category, UserWarning)
    assert "Simulated html export failure" in str(w[-1].message)


@pytest.mark.ado_test
def test_save_as_html(adr_service_query) -> None:
    success = False
    try:
        my_report = adr_service_query.get_report(report_name="My Top Report")
        success = my_report.export_html(directory_name="htmltest_again")
    except Exception as e:
        print(f"Exception received: {str(e)}")
        success = False
    assert success is True


def test_get_guid(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    guid = my_report.get_guid()
    assert len(guid) > 0


def test_get_report_script(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")

    # call web component <script> & defined expected output
    expected_script = """
        class ReportFetchComponent extends HTMLElement {
            constructor() {
                super();
            }

            loadDependencies(tgtList, createTgt="", appendTgt = ""){
                const promiseQueue = [];
                for(let tgt of tgtList){
                    promiseQueue.push(
                        (function(){
                            return new Promise((resolve, reject)=>{
                                let ele = document.createElement(createTgt);
                                ele.addEventListener("load", () => {
                                    return resolve(true)
                                }, {once:true});
                                if(ele.tagName === "SCRIPT"){
                                    tgt.src ?
                                        ele.setAttribute("src", `${tgt.getAttribute("src")}`)
                                        :
                                        ele.innerHTML = tgt.innerHTML;
                                    ele.type = "text/javascript";
                                    ele.async = false;
                                }else if(ele.tagName === "LINK"){
                                    ele.type = "text/css";
                                    ele.rel = tgt.rel;
                                    ele.setAttribute("href", `${tgt.getAttribute("href")}`);
                                }else{
                                    ele.innerHTML = tgt.innerHTML;
                                }
                                if(appendTgt){
                                    document.querySelector(appendTgt).appendChild(ele);
                                }
                                if(tgt.tagName === "STYLE" || !tgt.src){
                                    resolve(true)
                                }
                                ele.addEventListener("error", () => {
                                    return reject(new Error(`${this} failed to load.`))
                                }, {once:true})
                            })
                        })()
                    )
                }
                return Promise.all(promiseQueue)
            }


            removeScript(root){
                return new Promise((resolve, reject)=>{
                    try{
                        const scriptList = root.querySelectorAll(" script")
                        for(let i = 0; i < scriptList.length; i++){
                            // loop thru the script list and remove <script> one by one
                            scriptList[i].remove()
                            if(i === scriptList.length-1){
                                // once reach and remove the final <script>, then resolve
                                resolve(true)
                            }
                        }
                    }catch(err){
                        reject(err)
                    }
                })
            }


            reportFetch(prefix, guid, query){
                return new Promise((resolve, reject)=>{
                    fetch(`/${prefix}/${guid}/${query}`)
                    .then(res=>{
                        // get the html text first
                        return res.text();
                    })
                    .then(report=>{
                        // convert the html text to DOM object (for querySelector... later)
                        return new DOMParser().parseFromString(report, 'text/html')
                    })
                    .then(reportHTML=>{
                        // get the <adr-report-root>'s children & back_to_top button
                        // since "return_to_top btn" is not inside <adr-report-root>
                        const reportRoot = reportHTML.querySelector('adr-report-root');
                        const returnToTop = reportHTML.querySelector('a#return_to_top');
                        // async loaded script/link/style (append and load BEFORE report body mounted in the DOM)
                        const asyncLinks = reportHTML.querySelectorAll('head>link');
                        const asyncStyles = reportHTML.querySelectorAll('head>style, body>style');
                        // :not(...) in querySelector is not support in Chrome v87 (Qt Web Engine)
                        // thus, use .filter() for backward compatibility
                        // Store all <script> with src path that are not base/report_item/report_display.js
                        // under <head> & <body>, included nested <script> inside <adr-report-root> as a variable
                        // (*Note base/report_item/report_display.js depend on report HTML elements, so need to
                        //  append AFTER report body is mounted)
                        const asyncScripts = [...reportHTML.querySelectorAll(`head>script[src], body script[src]`)].filter(el=>{
                            return !el.src.endsWith('base.js') &&
                                !el.src.endsWith('report_item.js') &&
                                !el.src.endsWith('report_display.js')
                        });
                        const asyncScriptsInLine = [...reportHTML.querySelectorAll('head>script')].filter(el=>!el.src);
                        // defer loaded script (append and load AFTER report body mounted in the DOM)
                        // Store all inline <script> & base/report_item/report_display.js under <body>,
                        // included nested script inside <adr-report-root> as a variable.
                        // (we'll remove these scripts later and then append/load/run all over again
                        const deferScripts = [...reportHTML.querySelectorAll('body script')].filter(el=>{
                            return !el.src ||
                                el.src.endsWith('base.js') ||
                                el.src.endsWith('report_item.js') ||
                                el.src.endsWith('report_display.js');
                        });
                        // promise chain: ORDER MATTERS!!
                        Promise.all([
                            // load async dependencies first
                            this.loadDependencies(asyncLinks, 'link', 'head'),
                            this.loadDependencies(asyncStyles, 'style', 'head'),
                            this.loadDependencies(asyncScripts, 'script', 'head')
                        ]).then(()=>{
                            // after resolved, then load async inline script
                            // (*Order matters!! as inline script may depend on the async <script> with src)
                            return this.loadDependencies(asyncScriptsInLine, 'script', 'head')
                        }).then(()=>{
                            // Start handling the report contents...
                            return new Promise((resolve, reject)=>{
                                // append core report <section>
                                try{
                                    // remove all nested <script> first under <adr-report-root> as we'll append all these
                                    // <script> later, load, and run again, thus, need to clean up the duplicated scripts
                                    this.removeScript(reportRoot)
                                        // Once remove the script then append the report body (Now no nested <script>)
                                        .then(()=>this.innerHTML = reportRoot.innerHTML + returnToTop.outerHTML)
                                        .then(()=>{
                                            // once report children > 0, namely...done appending then resolve and return
                                            // the scripts stored initially as a variable (deferScripts) for append & load
                                            if(this.childElementCount > 0){
                                                return resolve(deferScripts)
                                            }
                                        })
                                }catch(err){
                                    reject(err)
                                }
                            })
                        }).then(deferScripts => {
                            // append & load all nested <script> inside <adr-report-root>
                            return this.loadDependencies(deferScripts, 'script', 'adr-report')
                        })
                    })
                    .catch(function (err) {
                        // There was an error
                        console.warn('Something went wrong.', err);
                        reject(err);
                    });
                })
            }

            connectedCallback(){
                const prefix = this.getAttribute('prefix') || "";
                const guid = this.getAttribute('guid') || "";
                const query = this.getAttribute('query').replaceAll("|", "%7C").replaceAll(";", "%3B") || "";
                const reportPath = this.getAttribute('reportURL') || "";
                const width = this.getAttribute('width') || "";
                const height = this.getAttribute('height') || "";
                if(prefix && guid){
                    // fetch report
                    return this.reportFetch(prefix, guid, query);
                }
                if(reportPath){
                    // use <iframe> instead
                    const iframeEle = document.createElement('iframe');
                    iframeEle.src = reportPath;
                    iframeEle.width = width;
                    iframeEle.height = height;
                    return this.appendChild(iframeEle);
                }
            }
        }
        customElements.define("adr-report", ReportFetchComponent);

    """
    clean_script = " ".join(my_report.get_report_script().split())
    clean_expected_script = " ".join(expected_script.split())
    # check script content
    script_check = clean_script == clean_expected_script

    assert script_check


def test_get_report_component(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")

    # call web component <adr-report> & define expected output
    # check 1: with prefix & host-style-path
    clean_web_component_prefix = " ".join(
        my_report.get_report_component("report", "", "style.css").split()
    )
    expected_prefix_attr = (
        f'prefix="report" guid="{my_report.get_guid()}" query="" host-style-path="style.css"'
    )
    clean_expected_web_component_prefix = " ".join(
        f"<adr-report {expected_prefix_attr}></adr-report>".split()
    )
    web_component_prefix_check = clean_web_component_prefix == clean_expected_web_component_prefix

    # check 2: NO prefix & host-style-path
    clean_web_component_iframe = " ".join(my_report.get_report_component().split())
    expected_iframe_attr = f'reportURL="{my_report.get_url()}" width="1000" height="800"'
    clean_expected_web_component_iframe = " ".join(
        f"<adr-report {expected_iframe_attr}></adr-report>".split()
    )
    web_component_iframe_check = clean_web_component_iframe == clean_expected_web_component_iframe

    assert web_component_prefix_check and web_component_iframe_check


@pytest.mark.ado_test
def test_export_json(adr_service_query) -> None:
    my_report = adr_service_query.get_report(report_name="My Top Report")
    current_script_path = os.path.abspath(__file__)
    json_file = os.path.join(
        os.path.dirname(current_script_path), "test_data", "test_export_json.json"
    )
    my_report.export_json(json_file)
    with open(json_file, encoding="utf-8") as file:
        templates_json = json.load(file)
        for template_json in templates_json.values():
            if template_json["parent"] is None:
                assert template_json["name"] == "My Top Report"
                break
    os.chmod(json_file, 0o777)
    os.remove(json_file)
