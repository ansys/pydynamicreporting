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

"""
Report module.

Module to handle Report instances.

A top-level report from an Ansys Dynamic Reporting database can be represented
as a ``Report`` instance. This class allows for easy creation and
manipulation of such objects.

Examples
--------
::

    import ansys.dynamicreporting.core as adr
    adr_service = adr.Service()
    ret = adr_service.connect()
    my_report = adr_service.get_report(report_name = "My First Report")
    my_report.visualize()
"""

import json
import logging
import os
import sys
import warnings
import webbrowser

from ansys.dynamicreporting.core.adr_utils import build_query_url, in_ipynb
from ansys.dynamicreporting.core.common_utils import (
    PDFPageSize,
    renamed_parameter,
    warn_deprecated,
)
from ansys.dynamicreporting.core.exceptions import ConnectionToServiceError
from ansys.dynamicreporting.core.utils import report_objects

LOGGER = logging.getLogger(__name__)

try:
    from IPython.display import IFrame
except ImportError:
    pass


# Generate the report object for the database
class Report:
    """
    Provides for generating the ``Report`` object for the database.

    Parameters
    ----------
    service : ansys.dynamicreporting.core.Service, optional
        Ansys Dynamic Reporting object that provides the connection to the database.
        The default is ``None``.
    report_name : str, optional
        Name of the report object in the database. The default is ``default``.
    report_obj : str, optional
        TemplateREST object from low-level ADR API. Do not modify.
    """

    def __init__(self, service=None, report_name="default", report_obj=None):
        self.report_name = report_name
        self.service = service
        if report_obj is None:
            self.__find_report_obj__()
        else:
            self.report = report_obj

    def _get_report_logger(self):
        """Return the most specific logger available for this report."""
        if self.service is not None and hasattr(self.service, "logger"):
            return self.service.logger
        return LOGGER

    def __find_report_obj__(self) -> bool:
        """
        Find the TemplateREST object corresponding to the Report object and set
        self.report to it.

        Returns
        -------
        bool
            ``True`` if a ``TemplateREST`` object was found and assigned to ``self.report``,
            ``False`` otherwise.
        """
        success = False
        all_reports = self.service.serverobj.get_objects(objtype=report_objects.TemplateREST)
        report_objs = [x for x in all_reports if x.name == self.report_name]
        if len(report_objs) > 0:
            all_top_levels = [x for x in report_objs if x.parent is None]
            if len(all_top_levels) > 0:
                self.report = all_top_levels[0]
                success = True
        return success

    def visualize(self, new_tab: bool = False, filter: str = "", item_filter: str = "") -> None:
        """
        Render the report.

        Parameters
        ----------
        new_tab : bool, optional
            Whether to render the report in a new tab if the current environment
            is a Jupyter notebook. The default is ``False``, in which case the
            report is rendered in the current location. If the environment is
            not a Jupyter notebook, the report is always rendered in a new tab.
        filter : str, optional
            DEPRECATED. Use item_filter instead.
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.
        item_filter : str, optional
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.

        Returns
        -------
        Report
            Rendered report.

        Examples
        --------
        Render a report in a new tab.
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = "My First Report")
            my_report.visualize(new_tab = True)
        """
        if filter:
            warnings.warn(
                "The 'filter' parameter is deprecated. Use 'item_filter' instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            item_filter = filter
        if in_ipynb() and not new_tab:  # pragma: no cover
            iframe = self.get_iframe()
            if iframe is None:  # pragma: no cover
                self.service.logger.error("Error: can not obtain IFrame for report")
            else:
                display(iframe)
        else:
            url = self.get_url(item_filter=item_filter)
            if url == "":  # pragma: no cover
                self.service.logger.error("Error: could not obtain url for report")
            else:
                webbrowser.open_new(url)

    def get_url(self, filter: str = "", item_filter: str = "") -> str:
        """
        Get the URL corresponding to the report.

        Parameters
        ----------
        filter : str, optional
            DEPRECATED. Use item_filter instead.
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.
        item_filter : str, optional
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.

        Returns
        -------
        str
            URL corresponding to the report. If no URL exists, an empty string is returned.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = 'Top report')
            report_url = my_report.get_url()
        """
        if self.service is None:  # pragma: no cover
            print("No connection to any report")
            return ""
        if filter:
            warnings.warn(
                "The 'filter' parameter is deprecated. Use 'item_filter' instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            item_filter = filter
        if self.service.serverobj is None:  # pragma: no cover
            self.service.logger.error("No connection to any server")
            return ""
        if self.service.url is None:
            self.service.logger.error("No connection to any server")
            return ""
        url = self.service.url + "/reports/report_display/?"
        if self.report:
            url += "view=" + self.report.guid + "&"
        else:  # pragma: no cover
            success = self.__find_report_obj__()
            if success:
                url += "view=" + self.report.guid + "&"
            else:
                self.service.logger.error(
                    "Can not identify TemplateREST obj corresponding to the report"
                )
                return ""
        url += "usemenus=off"
        url += build_query_url(logger=self.service.logger, item_filter=item_filter)
        return url

    def get_guid(self) -> str:
        """
        Get the guid corresponding to the report.

        Returns
        -------
        str
            guid corresponding to the report. If no guid exists, an empty string is returned.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = 'Top report')
            report_url = my_report.get_guid()
        """
        guid = ""
        report_logger = self._get_report_logger()
        if self.service is None:  # pragma: no cover
            report_logger.error("No connection to any report")
            return guid
        if self.service.serverobj is None or self.service.url is None:  # pragma: no cover
            report_logger.error("No connection to any server")
            return guid
        if self.report:
            guid = self.report.guid
        else:  # pragma: no cover
            success = self.__find_report_obj__()
            if success:
                guid = self.report.guid
            else:
                report_logger.error("Error: can not obtain the report guid")

        return guid

    def get_report_script(self) -> str:
        """
        A block of JavaScript script to define the web component for report fetching.
        Note that the function return a block of string that stands for JavaScript codes
        and need to be wrapped in a <script>...</script> HTML tag.

        .. note::

            This feature has been deprecated as of 2025 R2. Refer to the ``adr_offline_report_src.js``
            file in the ``django/utils/remote/adr_offline_report_src/`` directory, from the latest ADR
            installation. The new web component ``<adr-offline-report></adr-offline-report>`` supports
            report embed and style overwrites generated from both server and serverless ADR.


        Returns
        -------
        str
            JavaScript code to define the report fetching web component (as a block of string)
            that will get embedded in the HTML page

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = 'Top report')
            my_report.get_report_script()
        """
        # helper fn to load <script> <link> & <style> on report fetch
        loadScript = """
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
        """
        # helper fn to remove duplicated <script> on report fetch
        removeDuplicates = """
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
        """
        # report fetch main fn
        reportFetch = """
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
        """
        # component logic define
        component_logic = f"""
            class ReportFetchComponent extends HTMLElement {{
                constructor() {{
                    super();
                }}

                {loadScript}
                {removeDuplicates}
                {reportFetch}

                connectedCallback(){{
                    const prefix = this.getAttribute('prefix') || "";
                    const guid = this.getAttribute('guid') || "";
                    const query = this.getAttribute('query').replaceAll("|", "%7C").replaceAll(";", "%3B") || "";
                    const reportPath = this.getAttribute('reportURL') || "";
                    const width = this.getAttribute('width') || "";
                    const height = this.getAttribute('height') || "";

                    if(prefix && guid){{
                        // fetch report
                        return this.reportFetch(prefix, guid, query);
                    }}

                    if(reportPath){{
                        // use <iframe> instead
                        const iframeEle = document.createElement('iframe');
                        iframeEle.src = reportPath;
                        iframeEle.width = width;
                        iframeEle.height = height;
                        return this.appendChild(iframeEle);
                    }}
                }}
            }}

            customElements.define("adr-report", ReportFetchComponent);
        """  # noqa
        return component_logic

    def get_report_component(
        self,
        prefix: str = "",
        filter: str = "",
        style_path: str = "",
        width: int = 1000,
        height: int = 800,
        item_filter: str = "",
    ) -> str:
        """
        A HTML code of the web component for report fetching. By default, the web
        component uses iframe to embed the report. If users have provided additional
        configuration settings on their application server or on another proxy server,
        the web component will use fetch API to embed the report directly in the
        application.

        .. note::

            This feature has been deprecated as of 2025 R., Refer to the ``adr_offline_report_src.js``
            file in the ``django/utils/remote/adr_offline_report_src/`` directory, from the latest ADR
            installation. The new web component ``<adr-offline-report></adr-offline-report>`` supports
            report embed and style overwrites generated from both server and serverless ADR.


        Parameters
        ----------
        prefix : str, optional
            A user defined key in the server to reroute and fetch the report from ADR server. If not provided,
            the web component will use the default iframe to embed the report in the application.
        filter : str, optional
            DEPRECATED: use item_filter instead.
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.
        item_filter : str, optional
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.
        style_path: str, optional
            The hosting app's stylesheet path. The default is ``""``. The syntax is used to overwrite report
            styling using an external CSS file.
        width : int, optional
            Width of the iframe if the web component uses <iframe> to embed report. The default is ``1000``.
        height : int, optional
            Height of the iframe if the web component uses <iframe> to embed report. The default is ``800``.

        Returns
        -------
        str
            The web component HTML code (as string) that will get embedded in the HTML page

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = 'Top report')
            my_report.get_report_component()
        """
        if filter:
            warnings.warn(
                "The 'filter' parameter is deprecated. Use 'item_filter' instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            item_filter = filter
        # fetch method using predefined prefix rules in the proxy server OR using traditional <iframe>
        # add host-style-path attribute if specified (can only work when prefix is provided)
        host_style_path = f'host-style-path="{style_path}"' if style_path else ""
        fetch_method = (
            f'prefix="{prefix}" guid="{self.get_guid()}" query="{item_filter}" {host_style_path}'
            if prefix
            else f'reportURL="{self.get_url()}" width="{width}" height="{height}"'
        )
        component = f"<adr-report {fetch_method}></adr-report>"
        return component

    def get_iframe(
        self, width: int = 1000, height: int = 800, filter: str = "", item_filter: str = ""
    ):
        """
        Get the iframe object corresponding to the report.

        Parameters
        ----------
        width : int, optional
            Width of the iframe object. The default is ``1000``.
        height : int, optional
            Height of the iframe object. The default is ``800``.
        filter : str, optional
            DEPRECATED. Use item_filter instead.
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.
        item_filter : str, optional
            Query string for filtering. The default is ``""``. The syntax corresponds
            to the syntax for Ansys Dynamic Reporting. For more information, see
            _Query Expressions in the documentation for Ansys Dynamic Reporting.

        Returns
        -------
        iframe
            iframe object corresponding to the report. If no iframe can be generated,
            ``None`` is returned.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = "My Top Report")
            report_iframe = my_report.get_iframe()
        """
        if filter:
            warnings.warn(
                "The 'filter' parameter is deprecated. Use 'item_filter' instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            item_filter = filter
        if "IPython.display" in sys.modules:
            url = self.get_url(item_filter=item_filter)
            iframe = IFrame(src=url, width=width, height=height)
        else:
            iframe = None
        return iframe

    @renamed_parameter("file_name", "filename", since="1.1.0", removed_in="2.0")
    def export_pdf(
        self,
        filename: str = "",
        query_params: dict | None = None,
        item_filter: str | None = None,
        page: list | None = None,
        delay: int | None = None,
    ) -> bool:
        """
        Export report as PDF. Currently works only with a local ADR installation, and
        not a docker image.

        Parameters
        ----------
        filename : str
            Path and filename for the PDF file to export.

            .. versionchanged:: 1.1.0
                Renamed from ``file_name``, which still works as a deprecated
                keyword until 2.0.
        query_params : dict, optional
            Dictionary for parameters to apply to report template. Default: None
        item_filter: str, optional
            String corresponding to query to run on the database items before rendering the report.
            Default: None
        page : list, optional
            List of integers that represents the size of the exported pdf. Default: None, which
            corresponds to A4 size
        delay : int, optional
            Seconds to delay the start of the pdf export operation. Default: None, which
            corresponds to no delay

        Returns
        -------
        bool
            Success status of the PDF export: True if it worked, False otherwise.
            On failure, the reason is logged through the ADR logger and also raised as a
            ``UserWarning``, since a False return on its own does not carry that detail.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = "My Top Report")
            succ = my_report.export_pdf(filename=r'D:\\tmp\\myreport.pdf', query_params = {"colormode": "dark"})
            succ2 = my_report.export_pdf(filename=r'D:\\tmp\\onlyimages.pdf', item_filter = 'A|i_type|cont|image;')
        """
        success = False  # pragma: no cover
        report_logger = self._get_report_logger()
        if self.service is None:  # pragma: no cover
            report_logger.error("No connection to any report")
            return False
        if self.service.serverobj is None:  # pragma: no cover
            report_logger.error("No connection to any server")
            return False
        try:  # pragma: no cover
            if query_params is None:
                query_params = {}
            self.service.serverobj.export_report_as_pdf(
                report_guid=self.report.guid,
                filename=filename,
                query=query_params,
                item_filter=item_filter,
                page=page,
                parent=None,
                delay=delay,
                exec_basis=self.service._ansys_installation,
                ansys_version=self.service._ansys_version,
            )
            success = True
        except Exception as e:  # pragma: no cover
            # report_logger.error() alone is invisible unless the caller configured log
            # output, so also warn so the failure reason reaches a caller who only checks
            # the boolean return value.
            failure_message = f"Can not export pdf report: {str(e)}"
            report_logger.error(failure_message)
            # 3, not 2: the renamed_parameter decorator adds a frame above this method.
            warnings.warn(failure_message, UserWarning, stacklevel=3)
        return success

    def export_html(
        self,
        directory_name: str = "",
        query_params: dict | None = None,
        item_filter: str | None = None,
        filename: str | None = "index.html",
        no_inline_files: bool | None = False,
    ) -> bool:
        """
        Export report as static HTML.

        Parameters
        ----------
        directory_name : str
            Path for the HTML export directory
        query_params : dict, optional
            Dictionary for parameters to apply to report template. Default: None
        item_filter: str, optional
            String corresponding to query to run on the database items before rendering the report.
            Default: None
        filename : str, optional
            Filename for the exported static HTML file. Default: index.html
        no_inline_files : bool, optional
            If True, the information is exported as stand alone files instead of in line content
            in the static HTML. Default: False

        Returns
        -------
        bool
            Success status of the HTML export: True if it worked, False otherwise.
            On failure, the reason is logged through the ADR logger and also raised as a
            ``UserWarning``, since a False return on its own does not carry that detail.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v261')
            ret = adr_service.connect()
            my_report = adr_service.get_report(report_name = "My Top Report")
            succ = my_report.export_html(directory_name = r'D:\\tmp', query_params={"colormode": "dark"})
            succ2 = my_report.export_html(filename=r'D:\\tmp\\onlyimages.html', item_filter = 'A|i_type|cont|image;')
        """
        success = False
        report_logger = self._get_report_logger()
        if self.service is None:  # pragma: no cover
            report_logger.error("No connection to any report")
            return False
        if self.service.serverobj is None:  # pragma: no cover
            report_logger.error("No connection to any server")
            return False
        try:
            if query_params is None:
                query_params = {}
            self.service.serverobj.export_report_as_html(
                report_guid=self.report.guid,
                directory_name=directory_name,
                query=query_params,
                item_filter=item_filter,
                filename=filename,
                no_inline_files=no_inline_files,
                ansys_version=self.service._ansys_version,
            )
            success = True
        except Exception as e:  # pragma: no cover
            # report_logger.error() alone is invisible unless the caller configured log
            # output, so also warn so the failure reason reaches a caller who only checks
            # the boolean return value.
            failure_message = f"Can not export static HTML report: {str(e)}"
            report_logger.error(failure_message)
            warnings.warn(failure_message, UserWarning, stacklevel=2)
        return success

    @renamed_parameter("file_name", "filename", since="1.1.0", removed_in="2.0")
    def export_browser_pdf(
        self,
        filename: str,
        *,
        query_params: dict | None = None,
        item_filter: str | None = None,
        landscape: bool = False,
        margins: dict[str, str] | None = None,
        page_size: PDFPageSize | None = PDFPageSize.A3,
        width: str | float | None = None,
        height: str | float | None = None,
        # Mirrors _BasePlaywrightPDFRenderer._DEFAULT_RENDER_TIMEOUT; kept as a literal so importing
        # Report does not eagerly import the Playwright renderer module (and Playwright with it).
        render_timeout: float = 30.0,
    ) -> bool:
        """
        Export report as a browser-fidelity PDF.

        This export path requires a local ADR 27.1 or later installation with
        its product-shipped browser package.

        Unlike :meth:`export_pdf`, which uses the legacy server-side PDF path, this method
        asks a headless browser to render the report through ADR's browser-facing output and
        then print that browser view to PDF.

        Parameters
        ----------
        filename : str
            Path and filename for the PDF file to export.

            .. versionchanged:: 1.1.0
                Renamed from ``file_name``, which still works as a deprecated
                keyword until 2.0.
        query_params : dict, optional
            Dictionary for parameters to apply to the report template.
            These values are forwarded as report-generation URL
            query parameters. Default: None
        item_filter : str, optional
            String corresponding to query to run on the database items before rendering the report.
            Default: None
        landscape : bool, optional
            Whether to export the PDF in landscape orientation. Default: False
        margins : dict[str, str], optional
            Page margins with ``top``, ``right``, ``bottom``, and ``left`` values expressed as
            strings using unitless pixels or the ``px``, ``in``, ``cm``, or ``mm`` units
            (for example ``"10mm"`` or ``"0.5in"``). Default: None, which uses the renderer
            defaults.
        page_size : PDFPageSize or None, optional
            Fixed PDF page format. Default: ``PDFPageSize.A3``. A fixed format takes
            precedence over ``width`` and ``height``. Set to ``None`` to use custom dimensions.
        width : str or float, optional
            Custom page width used with ``height`` when ``page_size`` is ``None``.
        height : str or float, optional
            Custom page height used with ``width`` when ``page_size`` is ``None``.
        render_timeout : float, optional
            Maximum time, in seconds, to spend waiting for browser readiness signals.
            Default: 30.0

        Returns
        -------
        bool
            Success status of the browser PDF export: True if it worked, False otherwise.
            On failure, the specific reason (for example, which readiness step timed out) is
            logged through the ADR logger and also raised as a ``UserWarning``, since a False
            return on its own does not carry that detail.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation = r'C:\\Program Files\\ANSYS Inc\\v271')
            ret = adr_service.connect(url = "http://localhost:8000", username = "nexus", password = "cei")
            my_report = adr_service.get_report(report_name = "My Top Report")
            succ = my_report.export_browser_pdf(filename = r'D:\\tmp\\myreport.pdf', query_params = {"colormode": "dark"}, landscape = True)
        """
        report_logger = self._get_report_logger()
        if self.service is None:
            report_logger.error("No connection to any report")
            return False
        if self.service.serverobj is None:
            report_logger.error("No connection to any server")
            return False
        try:
            if query_params is None:
                query_params = {}
            self.service.serverobj.export_report_as_browser_pdf(
                self.report.guid,
                filename,
                query=query_params,
                item_filter=item_filter,
                landscape=landscape,
                margins=margins,
                page_size=page_size,
                width=width,
                height=height,
                render_timeout=render_timeout,
                # Forward the connected service's local Ansys install so the remote render
                # uses the product-shipped browser binary.
                ansys_installation=self.service._ansys_installation,
                ansys_version=self.service._ansys_version,
            )
            return True
        except Exception as e:
            # report_logger.error() alone is invisible unless the caller configured log
            # output, so also warn: that surfaces the specific failure reason (e.g. which
            # readiness step timed out) to a caller who only checks the boolean return value.
            failure_message = f"Can not export browser pdf report: {str(e)}"
            report_logger.error(failure_message)
            # 3, not 2: the renamed_parameter decorator adds a frame above this method.
            warnings.warn(failure_message, UserWarning, stacklevel=3)
            return False

    def export_templates_to_dict(self) -> dict:
        """Export this report's template tree as a JSON import document.

        .. note::

           **Beta.** The document format and this API may change in a future
           release.

        Returns
        -------
        dict
            The document, which :meth:`Service.import_templates_from_json` reads.

        Raises
        ------
        ConnectionToServiceError
            If the report is not connected to a service.
        """
        if self.service is None or self.service.serverobj is None:
            self._get_report_logger().error("No connection to any server")
            raise ConnectionToServiceError
        return self.service.serverobj.export_templates_to_dict(self.report.guid)

    def export_templates_to_json(self, filename: str | os.PathLike) -> None:
        """Export this report's template tree to a JSON import document file.

        .. note::

           **Beta.** The document format and this API may change in a future
           release.

        Parameters
        ----------
        filename : str or os.PathLike
            Path of the JSON file. An existing file is replaced. Unlike the
            deprecated export methods, the file isn't made read-only.

        Raises
        ------
        ConnectionToServiceError
            If the report is not connected to a service.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr
            adr_service = adr.Service(ansys_installation=r'C:\\Program Files\\ANSYS Inc\\v261')
            adr_service.connect(url='http://localhost:8020', username = "admin", password = "mypassword")
            report = adr_service.get_report(report_name="my_report_name")
            report.export_templates_to_json(r'C:\\tmp\\my_report.json')
        """
        # Imported here so that importing the package doesn't load the import code.
        from ansys.dynamicreporting.core.utils.json_import import save_document

        save_document(self.export_templates_to_dict(), filename)

    def export_json(self, json_file_path: str) -> None:
        """
        Export this report to a JSON-formatted file. The file is made read-only.

        .. deprecated:: 1.1.0
            Use :meth:`export_templates_to_json`, which writes the versioned JSON
            import document. This method and the template format it writes will
            be removed in 2.0.

        Parameters
        ----------
            json_file_path : str
                Path of the JSON file to be exported to.

        Returns
        -------
            None.

        Examples
        --------
        ::

            import ansys.dynamicreporting.core as adr

            adr_service = adr.Service(ansys_installation=r'C:\\Program Files\\ANSYS Inc\\v261')
            adr_service.connect(url='http://localhost:8020', username = "admin", password = "mypassword")
            report = adr_service.get_report(report_name="my_report_name")
            report.export_json(r'C:\\tmp\\my_json_file.json')
        """
        warn_deprecated(
            "'Report.export_json'",
            "'Report.export_templates_to_json'",
            since="1.1.0",
            removed_in="2.0",
        )
        try:
            self.service.serverobj._store_json(self.report.guid, json_file_path)
        except Exception as e:
            self.service.logger.error(
                f"Exporting to JSON terminated for report: {self.report_name}\nError details: {e}"
            )
