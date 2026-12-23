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

import collections
from collections.abc import Callable, Sequence
import configparser
import functools
import hashlib
from http.cookiejar import Cookie
import inspect
import json
import logging
import os
import os.path
from pathlib import Path
import pickle  # nosec B403
import platform
import shutil
import subprocess  # nosec B78 B603 B404
import sys
import tempfile
import time
import urllib
from urllib.parse import urlparse
import uuid
import warnings

import requests
from requests import JSONDecodeError
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .. import common_utils
from ..adr_utils import build_query_url, table_attr
from ..common_utils import PDFPageSize, populate_template
from ..compatibility import DEFAULT_ANSYS_INSTALL_VERSION, validate_supported_server_install_version
from ..constants import JSON_ATTR_KEYS
from ..exceptions import (
    ADRException,
    InvalidAnsysPath,
    JSONImportError,
    UnsupportedServerVersionError,
)
from . import exceptions, filelock, report_objects, report_utils
from .encoders import BaseEncoder

QtCore = None
QtGui = None
QtWidgets = None
has_qt = False

logger = logging.getLogger("ansys.dynamicreporting.core")
logging.getLogger("urllib3.connectionpool").setLevel(logging.CRITICAL)

# The collections ItemREST.categories accepts: category names or ItemCategoryREST
# objects in a list, tuple or set. A bare string is not a collection of categories.
_ItemCategory = str | report_objects.ItemCategoryREST
_ItemCategories = list[_ItemCategory] | tuple[_ItemCategory, ...] | set[_ItemCategory]


@functools.lru_cache(maxsize=1)
def _load_qt():
    """Load the optional Qt stack only when a GUI-specific path needs it."""
    global QtCore, QtGui, QtWidgets, has_qt

    try:
        from qtpy import QtCore as imported_qtcore
        from qtpy import QtGui as imported_qtgui
        from qtpy import QtWidgets as imported_qtwidgets
    except ImportError:
        has_qt = False
        return False

    QtCore = imported_qtcore
    QtGui = imported_qtgui
    QtWidgets = imported_qtwidgets
    has_qt = True
    return True


def print_allowed():
    # Note: calling print() from a pythonw interpreter (e.g. template_editor launched
    # via the icon) can cause the interpreter to crash.  We will allow print, but only
    # if this is not a pythonw instance.
    return not sys.executable.lower().endswith("pythonw.exe")


def run_nexus_utility(args, use_software_gl=False, exec_basis=None, ansys_version=None):
    # Run the nexus_utility.py script with the command and parameters in the args list
    # are we on windows
    is_windows = report_utils.enve_arch().startswith("win")
    # is_linux = report_utils.enve_arch().startswith("lin")
    product_root = exec_basis
    install_version = ansys_version
    # export_report_as_pdf reports a missing local installation as OSError.
    if product_root is None or not install_version:
        try:
            resolved_install = common_utils.resolve_install_info(
                ansys_installation=product_root, ansys_version=install_version
            )
            if resolved_install.install_dir is not None:
                product_root = resolved_install.install_dir
            if not install_version:
                install_version = resolved_install.version
        except InvalidAnsysPath:
            product_root = None
            if not install_version:
                install_version = int(DEFAULT_ANSYS_INSTALL_VERSION)
    install_version_str = str(install_version)
    # run any DB migrations using Python 3...
    app_file = "cpython" + install_version_str
    if product_root is None:
        # Do not search PATH when resolution proves that no install is available.
        # FileNotFoundError satisfies the OSError contract.
        raise FileNotFoundError(f"Unable to run '{app_file}': no local ADR installation was found.")
    django_dir = os.path.join(product_root, "nexus" + install_version_str, "django")
    nexus_utility = os.path.join(product_root, "nexus" + install_version_str, "nexus_utility.py")
    app = os.path.join(product_root, "bin", app_file)
    if is_windows:
        app += ".bat"
    # try the absolute name and if failing, assume it is in the PATH
    if not os.path.exists(app):
        app = app_file
    # run nexus_utility.py
    params = dict(
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        cwd=django_dir,
    )
    # Build the command line
    cmd = [app]
    cmd.append(nexus_utility)
    # Use software OpenGL to work around platform issues (e.g. Qt requiring OpenGL)
    if use_software_gl:
        cmd.append("-X")
    cmd.extend(args)
    if is_windows:
        params["creationflags"] = subprocess.CREATE_NO_WINDOW
    subprocess.call(args=cmd, **params)  # nosec B603 B78


class Server:
    """
    Report Server interface.

    Implements REST protocols.
    """

    def __init__(self, url=None, username=None, password=None, ansys_version=None):
        # Check on the validity of url formatting
        if url is not None:
            o = urlparse(url)
            is_valid = True if o.scheme and o.netloc else False
            if is_valid is False:
                if print_allowed():
                    print("Error: invalid URL. Setting it to None")
                url = None
        self._ansys_version = ansys_version
        self.cur_url = url
        self.cur_username = username
        self.cur_password = password
        self.cur_servername = None
        # These are used to simplify the non-EnSight API
        self._default_session = None
        self._default_dataset = None
        self._default_session_digest = ""
        self._default_dataset_digest = ""
        self._last_error = ""
        # track the target server's version
        self._api_version = None

        self._magic_token = None

        # Keep an http session around for caching and retries
        self._http_session = self._create_http_session()

    @staticmethod
    def _create_http_session() -> requests.Session:
        """Create a requests session configured with ADR's retry policy."""
        session = requests.Session()
        retry_strategy = Retry(connect=3, backoff_factor=0.5)
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session

    @property
    def api_version(self) -> float:
        """Return the validated server API version.

        Raises
        ------
        UnsupportedServerVersionError
            If the server reports a missing, malformed, or unsupported Ansys version.
        """
        if self._api_version is None:
            self.validate()
        return self._api_version

    @property
    def acls_enabled(self):
        """Read only var to check if server has acls turned ON."""
        # DO NOT CACHE THIS! If you do, that will require a restart
        # of the temp editor when the server changes the setting,
        # which we don't want.
        return self.get_api_version().get("acls", False)

    def generate_magic_token(self, max_age=None):
        url = self.get_URL()
        if url is None:
            raise Exception("No server URL selected")
        url += "/api/auth/magic-token/"
        data = {"username": self.get_username(), "password": self.get_password()}
        if max_age is not None:
            data["max_age"] = max_age
        headers = {"Content-type": "application/json", "Accept": "application/json"}
        r = self._http_session.post(url, data=json.dumps(data), headers=headers)
        if r.status_code == requests.codes.ok:
            return r.json().get("token")
        elif r.status_code == requests.codes.bad_request:
            raise Exception("Invalid credentials to request a magic token")
        else:
            raise Exception("Unable to access the remote report server")

    def _validate_magic_token(self, token):
        url = self.get_URL()
        if url is None:
            raise Exception("No server URL selected")
        url += "/api/auth/magic-token/verify/"
        headers = {"Content-type": "application/json", "Accept": "application/json"}
        r = self._http_session.post(url, data=json.dumps({"token": token}), headers=headers)
        if r.status_code == requests.codes.ok:
            return True
        elif r.status_code == requests.codes.bad_request:
            return False
        else:
            raise Exception("Unable to access the remote report server")

    @property
    def magic_token(self):
        # if token is None or token has expired
        # verify and regen automatically so the user does not need to worry about this.
        if self._magic_token is None or not self._validate_magic_token(self._magic_token):
            self._magic_token = self.generate_magic_token()
        return self._magic_token

    @magic_token.setter
    def magic_token(self, value):
        self._magic_token = value

    @classmethod
    def get_object_digest(cls, obj):
        m = hashlib.md5()  # nosec B324
        m.update(pickle.dumps(obj))  # nosec B324
        return m.digest()

    @classmethod
    def add_query_to_url(cls, url, query):
        if "?" in url:
            return url + "&" + query
        return url + "?" + query

    def set_URL(self, url):
        if url == self.cur_url:
            return
        self.cur_url = url
        self.cur_servername = None

    def get_URL(self):
        return self.cur_url

    def get_url_with_magic_token(self, url=None):
        if url is None:
            url = self.get_URL()
        return self.add_query_to_url(url, f"magic_token={self.magic_token}")

    def build_request_url(self, url):
        return self.get_URL() + url

    def set_username(self, u):
        self.cur_username = u

    def set_password(self, p):
        self.cur_password = p

    def get_username(self):
        return self.cur_username

    def get_password(self):
        return self.cur_password

    def get_last_error(self):
        s = self._last_error
        self._last_error = ""
        return s

    def valid_database(self):
        if self.cur_url and self.cur_url.startswith("http"):
            return True
        return False

    def get_api_version(self):
        url = self.get_URL()
        if url is None:
            raise Exception("No server URL selected")
        url += "/item/api_version/"
        auth = self.get_auth()
        r = self._http_session.get(url, auth=auth)
        if r.status_code == requests.codes.ok:
            return r.json()
        elif r.status_code == requests.codes.forbidden:
            raise exceptions.PermissionDenied("Invalid credentials to access the report server")
        else:
            raise Exception("Unable to access the remote report server")

    def get_server_name(self):
        if self.cur_servername is None:
            try:
                self.validate()
            except UnsupportedServerVersionError:
                raise
            except Exception as e:
                logger.debug(f"Warning: {str(e)}")
                pass
        if self.cur_servername is None:
            return self.get_URL()
        return self.cur_servername

    def validate(self) -> float:
        """Validate the server connection and advertised product compatibility.

        Raises
        ------
        UnsupportedServerVersionError
            If the server reports a missing, malformed, or unsupported Ansys version.
        """
        server_info = self.get_api_version()
        if "server_name" in server_info:
            self.cur_servername = server_info["server_name"]
        ansys_version = validate_supported_server_install_version(server_info.get("ansys_version"))
        api_version = float(server_info["version"])
        self._api_version = api_version
        self._ansys_version = ansys_version
        return self._api_version

    def stop_server_allowed(self):
        # this call uses the api_stop_local_test REST call to check to see
        # if the server can be shutdown by this user
        url = self.get_URL()
        if url is None:
            return False
        url += "/item/api_stop_local_test/"
        auth = self.get_auth()
        try:
            result = self._http_session.get(url, auth=auth)
            if not result.ok:
                return False
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            return False
        return True

    def stop_local_server(self):
        url = self.get_URL()
        if url is None:
            raise Exception("No server URL selected")
        url += "/item/api_stop_local/"
        auth = self.get_auth()
        try:
            # note this request will fail as it does not return anything!!!
            self._http_session.get(url, auth=auth)
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            pass
        self.set_URL(None)
        self.set_password(None)
        self.set_username(None)

    def get_auth(self):
        if self.cur_username and self.cur_password and (len(self.cur_username) > 0):
            return (self.cur_username.encode("utf-8"), self.cur_password.encode("utf-8"))
        return None

    def get_user_groups(self):
        if not self.valid_database():
            return []
        obj_uri = "/api/user-groups/"
        uri = self.build_request_url(obj_uri)
        auth = self.get_auth()
        r = self._http_session.get(uri, auth=auth)
        if r.status_code != requests.codes.ok:
            return []
        try:
            return [str(obj_data.get("name")) for obj_data in r.json()]
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            return []

    def get_object_guids(self, objtype=report_objects.Template, query=None):
        if not self.valid_database():
            return []
        obj_uri = objtype.get_list_url()
        uri = self.build_request_url(obj_uri)
        new_api = "/api/" in uri
        if new_api:
            uri = self.add_query_to_url(uri, "fields=guid")
        else:
            uri = self.add_query_to_url(uri, "guidsonly=1")
        # treat None and "" as having no query specified
        if query:
            # translate raw queries into URL savvy text
            tmp = query.strip("\"'").replace("|", "%7C").replace(";", "%3B").replace("#", "%23")
            uri = self.add_query_to_url(uri, f"query={tmp}")
        auth = self.get_auth()
        r = self._http_session.get(uri, auth=auth)
        if r.status_code != requests.codes.ok:
            return []
        try:
            if new_api:
                return [str(obj_data.get("guid")) for obj_data in r.json()]
            else:
                return [str(i) for i in r.json()["guid_list"]]
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            return []

    def get_objects(self, objtype=report_objects.Template, query=None):
        if not self.valid_database():
            return []
        if inspect.ismethod(objtype):
            obj_uri = getattr(
                inspect.getmodule(objtype),
                objtype.__qualname__.split(".<locals>", 1)[0].rsplit(".", 1)[0],
            ).get_list_url()
        else:
            obj_uri = objtype.get_list_url()
        uri = self.build_request_url(obj_uri)
        # treat None and "" as having no query specified
        if query:
            # translate raw queries into URL savvy text
            tmp = query.strip("\"'").replace("|", "%7C").replace(";", "%3B").replace("#", "%23")
            uri = self.add_query_to_url(uri, f"query={tmp}")

        auth = self.get_auth()
        r = self._http_session.get(uri, auth=auth)
        if r.status_code != requests.codes.ok:
            return []
        try:
            ret = []
            for d in r.json():
                if inspect.ismethod(objtype):
                    t = objtype(d)
                else:
                    t = objtype()
                t.server_api_version = self.api_version
                t.from_json(d)
                ret.append(t)
            return ret
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            return []

    def get_object_from_guid(self, guid, objtype=report_objects.TemplateREST):
        if not self.valid_database():
            return None
        obj = objtype()
        obj.guid = guid
        obj_uri = obj.get_detail_url()
        uri = self.build_request_url(obj_uri)
        auth = self.get_auth()
        r = self._http_session.get(uri, auth=auth)
        if r.status_code != requests.codes.ok:
            if r.status_code == requests.codes.forbidden:
                raise exceptions.PermissionDenied(
                    r.json().get("detail", "You do not have permission to perform this action.")
                )

            return None
        try:
            if inspect.ismethod(objtype):
                obj = objtype(r.json())
            obj.server_api_version = self.api_version
            obj.from_json(r.json())
            return obj
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            return None

    def _get_push_request_info(self, obj):
        """
        So we have been using PUT requests for both POST and PUT operations, which is
        wrong and an anti-pattern.

        As a starting point to fix this,
        we are moving towards doing the right thing beginning with
        ItemCategoryREST objects. We introduce a flag `saved` in the baseREST
        obj which will be used to identify if an obj we have was already
        saved/pushed or not. Based on this check, we return the right request.<method>
        :param obj:
        :return:
        """
        if hasattr(obj, "server_api_version"):
            # if the object server version and the current server version do
            # not match, convert them (if possible)
            if (obj.server_api_version is not None) and (obj.server_api_version < self.api_version):
                obj.update_api_version(self.api_version)

        obj_uri, obj_data = obj.get_url_data()
        uri = self.build_request_url(obj_uri)
        new_api = "/api/" in uri
        if new_api:
            # in future, this will be applicable to all REST APIs
            if obj.saved:
                # if it was already saved, it should be an update.
                method = self._http_session.put
            else:
                method = self._http_session.post
        else:
            # to maintain backwards compat with existing/old REST APIs
            method = self._http_session.put

        return method, uri, obj_data

    def put_objects(self, in_objects):
        if not self.valid_database():
            return requests.codes.service_unavailable
        objects = in_objects
        if not isinstance(in_objects, collections.abc.Iterable):
            objects = [in_objects]
        # Pre-screen the object list.  If any of the objects reference the
        # current session or dataset and they have not yet been pushed or
        # have changed from the last time they were pushed, push them first...
        session = self.get_default_session()
        session_digest = Server.get_object_digest(session)
        dataset = self.get_default_dataset()
        dataset_digest = Server.get_object_digest(dataset)
        # only do this if either the session or dataset have changed from the last push...
        if (session_digest != self._default_session_digest) or (
            dataset_digest != self._default_dataset_digest
        ):
            for o in objects:
                if isinstance(o, report_objects.ItemREST):
                    if (o.session == session.guid) and (
                        session_digest != self._default_session_digest
                    ):
                        error = self.put_objects([session])
                        if error != requests.codes.ok:
                            return error
                        self._default_session_digest = session_digest
                    if (o.dataset == dataset.guid) and (
                        dataset_digest != self._default_dataset_digest
                    ):
                        error = self.put_objects([dataset])
                        if error != requests.codes.ok:
                            return error
                        self._default_dataset_digest = dataset_digest
        # ok, push the real objects...

        auth = self.get_auth()
        success = requests.codes.ok
        for o in objects:
            request_method, uri, obj_data = self._get_push_request_info(o)
            # the new way of json dumping before push might break older APIs so we
            # fall back to the older way.
            if self.api_version < 1:
                data = obj_data
                headers = {}
            else:
                # we need this because we now push complex structures.
                data = json.dumps(obj_data, cls=BaseEncoder)
                headers = {"Content-type": "application/json", "Accept": "application/json"}
            # Push the object
            try:
                r = request_method(uri, auth=auth, data=data, headers=headers)
            except Exception as e:
                if print_allowed():
                    print(f"Unable to push object {o}: {e}")
                raise

            if r.status_code == requests.codes.bad_request:  # pragma: no cover
                # One special case: perhaps the session/dataset was deleted and the cache not invalidated?
                # In this case, we would get a 400 back and the response text would include 'Invalid pk'.  So,
                # we try to push the dataset and session again and then re-push the object.  Only try this once!
                if isinstance(o, report_objects.ItemREST) and "Invalid pk" in r.text:
                    repushed = False
                    if o.session == session.guid:
                        error = self.put_objects([session])
                        if error != requests.codes.ok:
                            return error
                        repushed = True
                    if o.dataset == dataset.guid:
                        error = self.put_objects([dataset])
                        if error != requests.codes.ok:
                            return error
                        repushed = True
                    # try one more time..
                    if repushed:
                        r = request_method(uri, auth=auth, data=data, headers=headers)
                else:
                    self._last_error = r.text
                    exceptions.raise_bad_request_error(r)
            elif r.status_code == requests.codes.forbidden:
                raise exceptions.PermissionDenied(
                    r.json().get("detail", "You do not have permission to perform this action.")
                )

            # do we need to push a file?
            file_data = o.get_url_file()
            if file_data:
                files = {"file": (file_data[1], file_data[2])}
                url = self.cur_url + file_data[0]
                try:
                    r = self._http_session.put(url, auth=auth, files=files)
                except Exception as e:
                    logger.debug(f"Warning: {str(e)}")
                    r = requests.Response()
                    r.status_code = requests.codes.client_closed_request
            ret = r.status_code
            # we map 201 (created) to 200 (ok) to simplify error handling...
            if ret == requests.codes.created:
                ret = requests.codes.ok
            # we map 202 (accepted) to 200 (ok) to simplify error handling...
            if ret == requests.codes.accepted:
                ret = requests.codes.ok
            # record and errors
            if ret != requests.codes.ok:
                if ret == requests.codes.forbidden:
                    raise exceptions.PermissionDenied(
                        r.json().get("detail", "You do not have permission to perform this action.")
                    )

                self._last_error = r.text
                success = ret
        return success

    def del_objects(self, in_objects):
        if not self.valid_database():
            return requests.codes.service_unavailable
        objects = in_objects
        if not isinstance(in_objects, collections.abc.Iterable):
            objects = [in_objects]
        auth = self.get_auth()
        success = requests.codes.ok
        for o in objects:
            obj_uri, obj_data = o.get_url_data()
            uri = self.build_request_url(obj_uri)
            # delete the object
            r = self._http_session.delete(uri, auth=auth)
            ret = r.status_code
            # the output should be 204 no_content
            if ret != requests.codes.no_content:
                if ret == requests.codes.bad_request:
                    exceptions.raise_bad_request_error(r)
                if ret == requests.codes.forbidden:
                    raise exceptions.PermissionDenied(
                        r.json().get("detail", "You do not have permission to perform this action.")
                    )
                success = ret
        return success

    def get_file(self, obj, fileobj):
        if self.valid_database():
            file_url = getattr(obj, "fileurl", None)
            if file_url is not None:
                # get the file
                r = report_utils.run_web_request("GET", self, file_url, stream=True)
                if r is not None:
                    if r.status_code == requests.codes.ok:
                        for chunk in r.iter_content(1024):
                            fileobj.write(chunk)
                    return r.status_code

        return requests.codes.service_unavailable

    # this method will copy all of the object (obj_type=class) that
    # match the passed query into this (self) database...
    # Allowed obj_type are "item", "template"...
    # the progress object must implement the QProgressDialog interface methods:
    # setLabelText(), setMaximum(), setValue() (and wasCanceled() when progress_qt is True).
    def copy_items(
        self,
        source: "Server",
        obj_type: str = "item",
        query: str | None = None,
        progress: object = None,
        categories: _ItemCategories | None = None,
        progress_qt: bool = True,
    ) -> bool:
        copy_list = []
        # get the items to copy...
        if obj_type == "item":
            # basic objects
            objs = source.get_objects(objtype=report_objects.ItemREST, query=query)
            for o in objs:
                if categories:
                    o.categories = categories
                copy_list.append(o)
            # now the associated datasets
            dataset_set = set()
            session_set = set()
            for o in copy_list:
                dataset_set.add(o.dataset)
                session_set.add(o.session)
            nobjs = len(dataset_set) + len(session_set)
            n = 0
            if progress:
                progress.setLabelText("Scanning datasets...")
                progress.setMaximum(nobjs)
                progress.setValue(n)
            for guid in dataset_set:
                obj = source.get_object_from_guid(guid, objtype=report_objects.DatasetREST)
                if obj:
                    copy_list.insert(0, obj)
                n += 1
                if progress:
                    progress.setValue(n)
            # now the associated sessions
            if progress:
                progress.setLabelText("Scanning sessions...")
            for guid in session_set:
                obj = source.get_object_from_guid(guid, objtype=report_objects.SessionREST)
                if obj:
                    copy_list.insert(0, obj)
                n += 1
                if progress:
                    progress.setValue(n)
        elif obj_type == "template":
            # get the selected templates
            if progress:
                progress.setLabelText("Scanning templates...")
            objs = source.get_objects(objtype=report_objects.TemplateREST, query=query)
            # record all of the GUIDs we currently have...
            copy_set = set()
            for o in objs:
                copy_list.append(o)
                copy_set.add(o.guid)
            # expand to the parent/children, looking for GUIDs we need...
            while True:
                add_set = set()
                for o in copy_list:
                    if o.parent:
                        if o.parent not in copy_set:
                            add_set.add(o.parent)
                    o.reorder_children()
                    for c in o.children:
                        if c not in copy_set:
                            add_set.add(c)
                # are we done?
                if len(add_set) == 0:
                    break
                for guid in add_set:
                    obj = source.get_object_from_guid(guid, objtype=report_objects.TemplateREST)
                    if obj:
                        copy_list.append(obj)
                    copy_set.add(guid)  # we at least tried, so avoid infinite loop...
            # It takes two passes to save templates, once without children and once with
            # The common case will handle the latter, so we handle the former here
            nobjs = len(copy_list)
            n = 0
            success = requests.codes.ok
            for obj in copy_list:
                if progress:
                    progress.setValue(n)
                    if progress_qt:
                        if progress.wasCanceled():
                            return False
                tmp_parent = obj.parent
                obj.parent = None
                tmp_children = obj.children
                obj.children = []
                ret = self.put_objects([obj])
                if ret != requests.codes.ok:
                    success = ret
                obj.parent = tmp_parent
                obj.children = tmp_children
                n += 1
            if progress:
                progress.setValue(nobjs)
            if success != requests.codes.ok:
                return False
        # Ok, put the object in the new database...
        # The progress bar should not include the secondary types: sessions, datasets
        skip_count_types = [report_objects.DatasetREST, report_objects.SessionREST]
        nobjs = 0
        for obj in copy_list:
            if type(obj) not in skip_count_types:
                nobjs += 1
        n = 0
        if progress:
            if progress_qt:
                s = f"Importing: {report_utils.from_local_8bit(obj_type)}"
            else:
                s = f"Importing: {obj_type}"
            progress.setLabelText(s)
            progress.setMaximum(nobjs)

        for obj in copy_list:
            try:
                if progress:
                    progress.setValue(n)
                    if progress_qt:
                        if progress.wasCanceled():
                            return False
                # special case for items with file payloads
                file_url = getattr(obj, "fileurl", None)
                if file_url:
                    # need to pull the file from this url...
                    obj.fileobj = tempfile.NamedTemporaryFile()
                    if source.get_file(obj, obj.fileobj) != requests.codes.ok:
                        obj.fileobj = None
                self.put_objects([obj])
                # clean up temp file
                fileobj = getattr(obj, "fileobj", None)
                if fileobj:
                    fileobj.close()
                if type(obj) not in skip_count_types:
                    n += 1
            except Exception as e:
                if print_allowed():
                    print(f"Failure while copying {obj}: {e}")
                return False
        if progress:
            progress.setValue(nobjs)
        return True

    # The server class is the basis of the non-EnSight API
    # to simplify the API, the server maintains a current
    # session and dataset object.  The user may modify these
    # objects and if they do a put on items that reference these
    # objects, they will be automatically pushed as well.
    def create_session(self, application="Nexus Python API"):
        session = report_objects.SessionREST()
        session.application = application
        session.version = "1.0"
        session.hostname = platform.node()
        session.platform = report_utils.enve_arch()
        return session

    def get_default_session(self):
        if not self._default_session:
            self._default_session = self.create_session()
            self._default_session_digest = ""
        return self._default_session

    def set_default_session(self, session, validate_digest=False):
        if not isinstance(session, report_objects.SessionREST):
            raise ValueError("Session must be an instance of report_objects.SessionREST")
        self._default_session = session
        self._default_session_digest = ""
        if validate_digest:
            self._default_session_digest = self.get_object_digest(self._default_session)

    def get_default_dataset(self):
        if not self._default_dataset:
            self._default_dataset = report_objects.DatasetREST()
            self._default_dataset_digest = ""
            self._default_dataset.format = "none"
            self._default_dataset.filename = "none"
        return self._default_dataset

    def set_default_dataset(self, dataset, validate_digest=False):
        if not isinstance(dataset, report_objects.DatasetREST):
            raise ValueError("Dataset must be an instance of report_objects.DatasetREST")
        self._default_dataset = dataset
        self._default_dataset_digest = ""
        if validate_digest:
            self._default_dataset_digest = self.get_object_digest(self._default_dataset)

    def create_item_category(self, name="New category"):
        """Create a new item category."""
        item_categ = report_objects.ItemCategoryREST()
        if name:
            item_categ.name = name
        return item_categ

    def create_item(self, name="Unnamed Item", source="Nexus Python API", sequence=0):
        item = report_objects.ItemREST()
        # the item needs to know the current server's api version
        # in order to determine how to parse the server's response
        item.server_api_version = self.api_version
        item.dataset = self.get_default_dataset().guid
        item.session = self.get_default_session().guid
        if name:
            item.name = name
        if source:
            item.source = source
        if sequence:
            item.sequence = sequence
        return item

    def create_template(self, name="New Template", parent=None, report_type="Layout:basic"):
        """
        Method to create a new template Input parameters:

        name:  name of the template to create
        parent: template to use as the parent of the new template
        report_type: type of report
        """
        templ = report_objects.TemplateREST.factory({"report_type": report_type})
        templ.report_type = report_type
        if name:
            templ.name = name
        if parent is not None:
            parent.children.append(templ.guid)
            templ.parent = parent.guid
        return templ

    def _download_report(self, url, file_name, directory_name=None):
        resp = self._http_session.get(url, allow_redirects=True, stream=True, timeout=300)
        if resp.status_code != requests.codes.ok:
            try:
                detail = resp.json()["detail"]
            except (JSONDecodeError, KeyError):
                detail = f"Failed to export the PPTX report {file_name} at {url}: error {resp.status_code}"
            raise Exception(detail)
        # get abs path
        if directory_name:
            file_path = (Path(directory_name) / Path(file_name)).resolve()
        else:
            file_path = Path(file_name).resolve()
        # write to disk in chunks to avoid zip bomb attacks
        with open(file_path, "wb") as report:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    report.write(chunk)

    def build_url_with_query(self, report_guid, query, item_filter=None, rest_api=False):
        url = self.get_URL()
        if rest_api:
            url += f"/api/generate-report/?view={str(report_guid)}"
        else:
            url += f"/reports/report_display/?view={str(report_guid)}"
        for key in query:
            value = query[key]
            if value is None:
                url += f"&{key}"
            else:
                url += f"&{key}={value}"
        if item_filter:
            query_str = build_query_url(logger=None, item_filter=item_filter)
            url += query_str
        return url

    def _download_report_as_html_bundle(
        self,
        report_guid: str | uuid.UUID,
        directory_name: str | os.PathLike[str],
        query: dict[str, object] | None = None,
        item_filter: str | None = None,
        filename: str = "index.html",
        no_inline_files: bool = False,
        ansys_version: int | str | None = None,
    ) -> None:
        """Download a standalone HTML bundle for a report-generation request.

        This private helper centralizes the remote HTML-download flow used by
        standalone HTML export. Callers are responsible for preparing the final
        query dictionary, including the desired ``print`` target, before
        delegating here.

        Raises
        ------
        UnsupportedServerVersionError
            If the server reports a missing, malformed, or unsupported Ansys version.
        """
        directory_path = os.path.abspath(directory_name)
        from ansys.dynamicreporting.core.utils.report_download_html import ReportDownloadHTML

        url = self.build_url_with_query(report_guid, query, item_filter)
        # Resolve the connected server version once, reusing validation state
        # when available. Explicit overrides can still proceed if the best-effort
        # probe fails because some callers already know which namespace they need.
        try:
            connected_ansys_version = (
                self._ansys_version
                if self._api_version is not None
                else self.get_api_version().get("ansys_version")
            )
        except Exception:
            if ansys_version is None:
                raise
            connected_ansys_version = None
        resolved_ansys_version = ansys_version
        if resolved_ansys_version is None:
            # Ask the server for the Ansys version number when possible so the
            # downloader rewrites static asset paths against the same product
            # namespace the report was generated with.
            resolved_ansys_version = validate_supported_server_install_version(
                connected_ansys_version
            )
            self._ansys_version = resolved_ansys_version
        else:
            # Best-effort UX: keep the explicit override as the source of truth,
            # but warn when the connected server advertises a different asset
            # namespace.  Ignore probe failures because the override exists to
            # support cases where /item/api_version/ is unavailable or wrong.
            if connected_ansys_version is not None and str(connected_ansys_version) != str(
                resolved_ansys_version
            ):
                warning_message = (
                    f"Explicit HTML export ansys_version {resolved_ansys_version} does not match "
                    f"connected server version {connected_ansys_version}; continuing with the "
                    "override."
                )
                logger.warning(warning_message)
                warnings.warn(warning_message, UserWarning, stacklevel=2)

        worker = ReportDownloadHTML(
            url=url,
            directory=directory_path,
            filename=filename,
            no_inline_files=no_inline_files,
            ansys_version=resolved_ansys_version,
        )
        worker.download()

    def _authenticate_browser_pdf_web_session(self) -> requests.Session | None:
        """Authenticate a cookie-isolated session for browser-facing report pages."""
        credentials = self.get_auth()
        if credentials is None:
            return None

        username, passwd = credentials
        login_url = self.build_request_url("/login/")
        session = self._create_http_session()

        # Browser-facing report pages require a Django session login rather than REST auth.
        init_response = session.get(login_url)
        csrf_token = init_response.cookies.get("csrftoken")
        if csrf_token:
            login_response = session.post(
                login_url,
                data={
                    "username": username,
                    "password": passwd,
                    "csrfmiddlewaretoken": csrf_token,
                    "next": "/",
                },
            )
            if login_response.status_code == requests.codes.ok:
                return session

        return None

    def _get_browser_auth_cookies(self) -> list[dict[str, object]]:
        """Return Playwright cookie objects for authenticated browser-report access.

        ADR's report-display pages are browser-facing Django views, not REST API
        endpoints. This helper logs an isolated ``requests.Session`` into that web
        experience and converts the resulting cookies into Playwright's cookie
        format so the live browser-PDF path reuses the same authenticated web
        session without polluting the shared REST session's cookie jar.
        """
        # Anonymous server objects have no login state to mirror into Chromium, so the
        # remote renderer should open the report without seeded browser cookies.
        if self.get_auth() is None:
            return []

        session = self._authenticate_browser_pdf_web_session()
        if session is None:
            raise ADRException(
                "Unable to authenticate the browser PDF web session for report export."
            )

        base_url = self.get_URL()
        cookies: list[dict[str, object]] = []
        for cookie in session.cookies:
            cookies.append(self._build_playwright_cookie(cookie, base_url=base_url))
        return cookies

    @staticmethod
    def _build_playwright_cookie(
        cookie: Cookie, *, base_url: str | None = None
    ) -> dict[str, object]:
        """Convert one requests cookie into Playwright's cookie dictionary shape."""
        playwright_cookie: dict[str, object] = {
            "name": cookie.name,
            # http.cookiejar allows a value-less cookie (value is None), but Playwright's cookie
            # schema requires a string value, so normalize a missing value to an empty string.
            "value": cookie.value if cookie.value is not None else "",
            "secure": bool(cookie.secure),
        }

        # Playwright requires either ``url`` or both ``domain`` and ``path``.
        # Preserve the server-issued domain/path pair when available so the
        # browser context sees the same scoping rules as requests.
        if cookie.domain:
            playwright_cookie["domain"] = cookie.domain
            playwright_cookie["path"] = cookie.path or "/"
        elif base_url:
            playwright_cookie["url"] = base_url
        else:
            raise ADRException(
                f"Browser PDF authentication cookie is missing a domain and base URL: {cookie.name!r}"
            )

        if cookie.expires is not None:
            playwright_cookie["expires"] = float(cookie.expires)

        # http.cookiejar exposes non-standard cookie attributes through public accessors.
        # Use those instead of reaching into the Cookie object's private storage.
        for attr_name in ("HttpOnly", "httponly"):
            if cookie.has_nonstandard_attr(attr_name):
                playwright_cookie["httpOnly"] = True
                break
        for attr_name in ("SameSite", "samesite"):
            if cookie.has_nonstandard_attr(attr_name):
                playwright_cookie["sameSite"] = cookie.get_nonstandard_attr(attr_name)
                break

        return playwright_cookie

    def export_report_as_html(
        self,
        report_guid: str | uuid.UUID,
        directory_name: str | os.PathLike[str],
        query: dict[str, object] | None = None,
        item_filter: str | None = None,
        filename: str = "index.html",
        no_inline_files: bool = False,
        ansys_version: int | str | None = None,
    ) -> None:
        """Export a report as a standalone HTML bundle.

        Raises
        ------
        UnsupportedServerVersionError
            If the server reports a missing, malformed, or unsupported Ansys version.
        """
        html_query = dict(query or {})
        html_query["print"] = "html"
        self._download_report_as_html_bundle(
            report_guid=report_guid,
            directory_name=directory_name,
            query=html_query,
            item_filter=item_filter,
            filename=filename,
            no_inline_files=no_inline_files,
            ansys_version=ansys_version,
        )

    @common_utils.renamed_parameter("file_name", "filename", since="1.1.0", removed_in="2.0")
    def export_report_as_browser_pdf(
        self,
        report_guid,
        filename,
        *,
        query=None,
        item_filter=None,
        landscape=False,
        margins=None,
        page_size=PDFPageSize.A3,
        width=None,
        height=None,
        # Mirrors _BasePlaywrightPDFRenderer._DEFAULT_RENDER_TIMEOUT; kept as a literal so importing
        # this module does not eagerly import the Playwright renderer module (and Playwright with it).
        render_timeout=30.0,
        ansys_installation=None,
        ansys_version=None,
    ):
        """
        Export a report as a browser-fidelity PDF.

        This method uses a headless browser to open the live ADR report page and
        print it to PDF.  That keeps the browser-PDF path simple on the remote
        server side: unlike the serverless path, there is already a running web
        server, so the browser can render the report directly instead of staging
        an offline HTML export first.

        Parameters
        ----------
        report_guid : str
            The GUID of the report to export.
        filename : str
            The name of the output PDF file.

            .. versionchanged:: 1.1.0
                Renamed from ``file_name``, which still works as a deprecated
                keyword until 2.0.
        query : dict, optional
            A dictionary of query parameters to include in the report generation request.
            These play the same role on the remote-service side that ``context`` does
            for serverless rendering. This method merges them with ``print='pdf'`` for
            the live browser-render request without mutating the caller's dictionary.
        item_filter : str, optional
            ADR filter string to include in the report generation request.
        landscape : bool, optional
            Whether to render the PDF in landscape orientation. Default is False (portrait).
        margins : dict, optional
            PDF margin lengths expressed as strings using unitless pixels or the ``px``,
            ``in``, ``cm``, or ``mm`` units (for example ``"10mm"`` or ``"0.5in"``).
            Keys can include ``top``, ``right``, ``bottom``, and ``left``.
        page_size : PDFPageSize or None, optional
            Fixed PDF page format. Default is ``PDFPageSize.A3``. A fixed format takes
            precedence over ``width`` and ``height``. Set to ``None`` to use custom dimensions.
        width : str or float, optional
            Custom page width used with ``height`` when ``page_size`` is ``None``.
        height : str or float, optional
            Custom page height used with ``width`` when ``page_size`` is ``None``.
        render_timeout : float, optional
            The maximum time in seconds to wait for the report to render in the headless browser before
            timing out. Default is 30 seconds.
        ansys_installation : str, optional
            Local Ansys installation root, forwarded from the connected service, used to locate the
            product-shipped browser binary for the local render. The underlying renderer requires
            this value together with ``ansys_version`` instead of falling back to an ambient browser.
        ansys_version : int, optional
            Ansys version paired with ``ansys_installation`` to locate the product-shipped browser
            binary. This remote-service path renders the live report URL in a local headless browser
            using that product-shipped browser binary, so it does not rely on a separately installed one.
        """
        if not filename:
            raise ADRException("A non-empty filename must be provided for browser PDF export.")

        # Copy the caller's query dictionary so the browser-specific ``print='pdf'`` flag does
        # not leak back into the caller's reusable request configuration.
        browser_query = dict(query or {})
        browser_query["print"] = "pdf"
        output_path = Path(os.path.abspath(filename))

        try:
            # Import lazily so regular server workflows do not pay the Playwright import cost
            # unless they actually request browser-fidelity PDF output.
            from .pdf_renderer import _ReportURLPlaywrightPDFRenderer

            report_url = self.build_url_with_query(report_guid, browser_query, item_filter)
            browser_auth_cookies = self._get_browser_auth_cookies()

            # The remote layer supplies navigation and authentication only;
            # the shared renderer owns page-geometry validation and pagination.
            renderer = _ReportURLPlaywrightPDFRenderer(
                url=report_url,
                auth_cookies=browser_auth_cookies,
                landscape=landscape,
                margins=margins,
                page_size=page_size,
                width=width,
                height=height,
                render_timeout=render_timeout,
                ansys_installation=ansys_installation,
                ansys_version=ansys_version,
                logger=logger,
            )
            pdf_bytes = renderer.render_pdf()
            # Keep filesystem failures under the same ADRException contract as the render flow
            # so callers do not have to distinguish between browser and write-path failures.
            output_path.write_bytes(pdf_bytes)

        except ADRException:
            raise
        except Exception as exc:
            # Keep the caller-facing error ADR-owned while preserving the underlying setup,
            # renderer, or write-path failure as the chained cause for debugging.
            logger.debug("Browser PDF export failed.", exc_info=True)
            raise ADRException("Browser PDF export failed.") from exc

    @common_utils.renamed_parameter("file_name", "filename", since="1.1.0", removed_in="2.0")
    def export_report_as_pdf(
        self,
        report_guid: str,
        filename: str | os.PathLike[str],
        query: dict[str, object] | None = None,
        item_filter: str | None = None,
        page: Sequence[int] | None = None,
        parent: object = None,
        delay: int | None = None,
        exec_basis: str | None = None,
        ansys_version: int | str | None = None,
    ) -> None:
        if query is None:
            query = {}
        query["print"] = "pdf"
        url = self.build_url_with_query(report_guid, query, item_filter)
        file_path = os.path.abspath(filename)
        # Only a Qt parent requests in-process export. Other callers can skip Qt entirely.
        if report_objects._is_qt_object(parent) and _load_qt():
            # instance() can return a core-only application. QWebEngineView is a
            # widget, so it needs a QApplication and must run on the application's
            # GUI thread. Only then ask for the screen the worker uses to read DPI.
            # If Qt has no primary screen, use the separate process below.
            app = QtCore.QCoreApplication.instance()
            if (
                isinstance(app, QtWidgets.QApplication)
                and QtCore.QThread.currentThread() == app.thread()
                and app.primaryScreen() is not None
            ):
                try:
                    from .report_download_pdf import NexusPDFSave
                except (ImportError, AttributeError):
                    logger.debug(
                        "Could not load the PDF renderer in this session. "
                        "Trying to export in a separate process."
                    )
                    NexusPDFSave = None
                if NexusPDFSave is not None:
                    worker = NexusPDFSave(app)
                    _ = worker.save_page_pdf(url, filename=file_path, page=page, delay=delay)
                    return

        # ok, there is a bug in the 3.7 implementation of subprocess where
        # args are not properly encoded under Windows.  To pass a URL, you
        # cannot use '?' and '&' chars.  So, we support base64 encodes
        # of the URLs here. Non-Qt callers use this subprocess path so they do not
        # pull Qt into the current process.
        url = report_utils.encode_url(url)
        cmd = ["report_save_pdf", url, file_path]
        if page is not None:
            page_string = "X".join(str(x) for x in page)
            cmd.append(page_string)
        if delay is not None:
            cmd.append(str(delay))
        run_nexus_utility(
            cmd, use_software_gl=True, exec_basis=exec_basis, ansys_version=ansys_version
        )

    @common_utils.renamed_parameter("file_name", "filename", since="1.1.0", removed_in="2.0")
    def export_report_as_pptx(self, report_guid, filename, query=None):
        """Method to export a report template with guid of report_guid as a pptx file of
        name filename.

        .. versionchanged:: 1.1.0
            ``file_name`` was renamed to ``filename``. ``file_name`` still works as
            a deprecated keyword until 2.0.
        """
        if query is None:
            query = {}
        query["format"] = "pptx"
        url = self.build_url_with_query(report_guid, query, rest_api=True)
        self._download_report(url, filename)

    def get_pptx_from_report(self, report_guid, directory_name=None, query=None):
        """
        Method to scrape and download pptx files from a report.

        Since PPTX Templates are well, templates, there can be many of them possibly
        organized in a parent-child hierarchy within a report. Here, we scrape links to
        pptx files in the report and download them to the user specified directory.
        """
        if query is None:
            query = {}
        url = self.build_url_with_query(report_guid, query)
        resp = self._http_session.get(url, allow_redirects=True, stream=True, timeout=300)
        if resp.status_code == requests.codes.ok:
            try:
                # Read response with streaming to avoid zip bomb attacks
                html_content = resp.content.decode(resp.encoding or "utf-8")
                links = report_utils.get_links_from_html(html_content)
                for link in links:
                    url = urlparse(link)
                    q_params = dict(urllib.parse.parse_qsl(url.query))
                    file_format = q_params.get("format")
                    if file_format != "pptx":
                        continue
                    self._download_report(link, q_params["filename"], directory_name=directory_name)
            except Exception as e:
                if print_allowed():
                    print(f"Unable to get pptx from report '{report_guid}': {e}")
        else:
            raise Exception(f"The server returned an error code {resp.status_code}")

    def export_templates_to_dict(self, report_guid: str) -> dict:
        """Export a report's template tree as a JSON import document.

        Parameters
        ----------
        report_guid : str
            GUID of the root template of the report.

        Returns
        -------
        dict
            The document, which :meth:`import_templates_from_json` reads.
        """
        # Imported here so that importing the package doesn't load the import code.
        from .json_import import build_template_document

        return build_template_document(*self._collect_templates(report_guid))

    def export_templates_to_json(self, report_guid: str, filename: str | os.PathLike) -> None:
        """Export a report's template tree to a JSON import document file.

        Parameters
        ----------
        report_guid : str
            GUID of the root template of the report.
        filename : str or os.PathLike
            Path of the JSON file. An existing file is replaced.
        """
        # Imported here so that importing the package doesn't load the import code.
        from .json_import import save_document

        save_document(self.export_templates_to_dict(report_guid), filename)

    def get_templates_as_dict(self, root_guid):
        """
        Convert report templates rooted at the specified root_guid into a JSON-compatible dictionary.

        .. deprecated:: 1.1.0
            Use :meth:`export_templates_to_dict`. This method and the template
            format it returns will be removed in 2.0.

        Parameters
        ----------
        root_guid : str
            The GUID of the root template to start the conversion.

        Returns
        -------
        dict
            A Python dictionary representation of the template hierarchy.
        """
        common_utils.warn_deprecated(
            "'Server.get_templates_as_dict'",
            "'Server.export_templates_to_dict'",
            since="1.1.0",
            removed_in="2.0",
        )
        return self._get_templates_as_dict(root_guid)

    def _get_templates_as_dict(self, root_guid):
        """Build the template tree rooted at ``root_guid``, keyed by ``Template_N``."""
        templates_data, _ = self._collect_templates(root_guid)
        return templates_data

    def _collect_templates(self, root_guid: str) -> tuple[dict[str, dict], dict[str, int]]:
        """Return the ``Template_N`` tree under ``root_guid``, and the ``N`` of each GUID."""
        templates_data = {}
        templates = self.get_objects(objtype=report_objects.TemplateREST)
        template_guid_id_map = {root_guid: 0}
        self._build_template_data(root_guid, templates_data, templates, template_guid_id_map)
        return templates_data, template_guid_id_map

    def store_json(self, root_guid, filename):
        """
        Given a root guid, generate a JSON file rooted this guid, and store the file on disk

        .. deprecated:: 1.1.0
            Use :meth:`export_templates_to_json`. This method and the template
            format it writes will be removed in 2.0.
        """
        common_utils.warn_deprecated(
            "'Server.store_json'",
            "'Server.export_templates_to_json'",
            since="1.1.0",
            removed_in="2.0",
        )
        self._store_json(root_guid, filename)

    def _store_json(self, root_guid, filename):
        """Write the template tree rooted at ``root_guid`` to a read-only JSON file."""
        templates_data = self._get_templates_as_dict(root_guid)
        with open(filename, "w", encoding="utf-8") as json_file:
            json.dump(templates_data, json_file, indent=4)

        # Make the file read-only
        os.chmod(filename, 0o444)

    def import_templates_from_json(
        self, document: str | Path | dict, *, logger: logging.Logger | None = None
    ) -> int:
        """Import a report's template tree from a JSON document into this server.

        Reads the same document as
        :meth:`ansys.dynamicreporting.core.Service.import_templates_from_json`,
        which documents the format. Unlike it, this method keeps the report name
        when the server already has a report with that name, and it doesn't
        remove the templates created before an invalid one.

        Parameters
        ----------
        document : str, pathlib.Path, or dict
            Path to the JSON document, or the already-decoded document.
        logger : logging.Logger, optional
            Logger for warnings. The package logger is used when it is ``None``.

        Returns
        -------
        int
            Number of templates created.

        Raises
        ------
        InvalidPath
            If the JSON file is missing or can't be read.
        JSONImportError
            If the document or any of its templates is invalid, or the templates
            can't be saved.
        """
        # Imported here so that importing the package doesn't load the import code.
        from .json_import import load_template_document

        # Fall back to the package logger, so warnings are never silently dropped.
        logger = logger or logging.getLogger("ansys.dynamicreporting.core")
        templates = load_template_document(document, logger)
        if not templates:
            return 0
        try:
            self._load_templates(templates, logger)
        except JSONImportError:
            raise
        except Exception as exc:
            # The template loader reports invalid templates with several exception
            # types; the import reports them all as a JSONImportError, like the item import.
            raise JSONImportError(extra_detail=str(exc)) from exc
        return len(templates)

    def load_templates_from_file(self, file_path: str | Path) -> None:
        """
        Load templates from a JSON file.

        .. deprecated:: 1.1.0
            Use :meth:`import_templates_from_json`, which reads the versioned JSON
            import document. This method and the template format it reads will
            be removed in 2.0.

        Parameters
        ----------
        file_path : str or Path
            The path to the JSON file containing the templates to load.

        Raises
        ------
        FileNotFoundError
            If the given file_path does not exist.
        JSONImportError
            If the file is not valid JSON or does not hold a valid template tree, or
            creating or saving a template fails. The original error is chained as
            ``__cause__``.
        """
        common_utils.warn_deprecated(
            "'Server.load_templates_from_file'",
            "'Server.import_templates_from_json'",
            since="1.1.0",
            removed_in="2.0",
        )
        if not Path(file_path).exists():
            raise FileNotFoundError(f"The file '{file_path}' does not exist.")

        try:
            with open(file_path, encoding="utf-8") as f:
                templates_json = json.load(f)
        except ValueError as exc:
            raise JSONImportError(extra_detail=f"{file_path} is not valid JSON: {exc}") from exc

        self._load_templates(templates_json)

    def load_templates(self, templates: dict, logger: logging.Logger | None = None) -> None:
        """
        Load templates from a Python dict.

        .. deprecated:: 1.1.0
            Use :meth:`import_templates_from_json`, which reads the versioned JSON
            import document. This method and the template format it reads will
            be removed in 2.0.

        Parameters
        ----------
        templates : dict
            A dictionary containing the templates to load. Ideally, it is supposed to be converted from JSON.
        logger : logging.Logger, optional
            Logger for warnings. The package logger is used when it is ``None``.

        Raises
        ------
        JSONImportError
            If the mapping is not a valid template tree, creating or saving a template
            fails, or the server rejects the upload. The original error is chained as
            ``__cause__``.
        """
        common_utils.warn_deprecated(
            "'Server.load_templates'",
            "'Server.import_templates_from_json'",
            since="1.1.0",
            removed_in="2.0",
        )
        self._load_templates(templates, logger)

    def _load_templates(self, templates: dict, logger: logging.Logger | None = None) -> None:
        """
        Load templates from a Python dict.

        All templates are built before any is uploaded. If the upload fails, the
        templates it already created are removed.

        Parameters
        ----------
        templates : dict
            A dictionary containing the templates to load. Ideally, it is supposed to be converted from JSON.
        logger : logging.Logger, optional
            Logger for warnings. The package logger is used when it is ``None``.

        Raises
        ------
        JSONImportError
            If the mapping is not a valid template tree, creating or saving a template
            fails, or the server rejects the upload. The original error is chained as
            ``__cause__``.
        """
        # Fall back to the package logger, so warnings are never silently dropped.
        logger = logger or logging.getLogger("ansys.dynamicreporting.core")
        try:
            root_id_str = common_utils.validate_template_tree(templates, logger)
            root_template = self._populate_template(
                root_id_str, templates[root_id_str], None, logger
            )
            # Build every template before uploading, so a bad value uploads nothing.
            to_push = [root_template]
            self._build_templates_from_parent(
                root_id_str, root_template, templates, to_push, logger
            )
            try:
                status = self.put_objects(to_push)
            except Exception:
                self._remove_imported(to_push, logger)
                raise
            if status != requests.codes.ok:
                # Read before the cleanup, which can overwrite _last_error.
                error = self._last_error
                self._remove_imported(to_push, logger)
                raise JSONImportError(
                    extra_detail=f"the server rejected the import (HTTP {status}): {error}"
                )
        except JSONImportError:
            raise
        except Exception as exc:
            logger.exception("The JSON import failed.")
            raise JSONImportError(extra_detail=str(exc)) from exc

    def _create_import_template(
        self,
        name: str,
        parent: report_objects.TemplateREST | None,
        report_type: str,
    ) -> report_objects.TemplateREST:
        """Create a template for an import, linking it only to its parent.

        ``create_template`` also lists the new template in ``parent.children``. The
        server rejects a parent that lists children it does not have yet, and it builds
        each parent's children list itself as the children are saved.
        """
        template = self.create_template(name=name, report_type=report_type)
        if parent is not None:
            template.parent = parent.guid
        return template

    def _populate_template(self, id_str, attr, parent_template, logger=None):
        return populate_template(
            id_str, attr, parent_template, self._create_import_template, logger
        )

    def _build_templates_from_parent(
        self,
        parent_id_str: str,
        parent_template: report_objects.TemplateREST,
        templates_json: dict,
        built: list[report_objects.TemplateREST],
        logger: logging.Logger | None = None,
    ) -> None:
        """Build the child templates of ``parent_id_str`` locally and append them to ``built``.

        Parents always come before their children in ``built``.
        """
        children_id_strs = templates_json[parent_id_str]["children"]
        if not children_id_strs:
            return

        child_templates = []
        for child_id_str in children_id_strs:
            child_attr = templates_json[child_id_str]
            child_template = self._populate_template(
                child_id_str, child_attr, parent_template, logger
            )
            child_templates.append(child_template)

        new_guids = {
            child_id_str: str(child_template.guid)
            for child_id_str, child_template in zip(children_id_strs, child_templates)
        }
        common_utils.remap_child_boxes(parent_template, new_guids)
        built.extend(child_templates)

        for child_id_str, child_template in zip(children_id_strs, child_templates):
            self._build_templates_from_parent(
                child_id_str, child_template, templates_json, built, logger
            )

    _IMPORT_PAYLOAD_SETTERS: dict[str, Callable[[report_objects.ItemREST, object], None]] = {
        report_objects.ItemREST.type_str: report_objects.ItemREST.set_payload_string,
        report_objects.ItemREST.type_html: report_objects.ItemREST.set_payload_html,
        report_objects.ItemREST.type_tbl: report_objects.ItemREST.set_payload_table,
        report_objects.ItemREST.type_tree: report_objects.ItemREST.set_payload_tree,
        report_objects.ItemREST.type_img: report_objects.ItemREST.set_payload_image,
        report_objects.ItemREST.type_anim: report_objects.ItemREST.set_payload_animation,
        report_objects.ItemREST.type_scn: report_objects.ItemREST.set_payload_scene,
        report_objects.ItemREST.type_file: report_objects.ItemREST.set_payload_file,
    }
    """Item type to the :class:`report_objects.ItemREST` payload setter.

    Its keys are the item types the JSON import accepts in service mode.
    """

    def import_items_from_json(
        self, document: str | Path | dict, *, logger: logging.Logger | None = None
    ) -> int:
        """Import report items from a JSON document into this server.

        Backs :meth:`ansys.dynamicreporting.core.Service.import_items_from_json`,
        which documents the format, the return value and the errors.

        Parameters
        ----------
        document : str, pathlib.Path, or dict
            Path to the JSON document, or the already-decoded document.
        logger : logging.Logger, optional
            Logger for warnings. The package logger is used when it is ``None``.

        Returns
        -------
        int
            Number of items created.
        """
        # Imported here so that importing the package doesn't load the import code.
        from .json_import import build_items, load_item_document

        # Fall back to the package logger, so warnings are never silently dropped.
        logger = logger or logging.getLogger("ansys.dynamicreporting.core")
        raw_items, base_dir = load_item_document(document, logger)
        if not raw_items:
            return 0
        in_progress = []
        try:

            def build(item_type, fields, attrs):
                rest_item = self.create_item()
                # Set directly: create_item() skips empty values, which would break
                # parity with serverless.
                rest_item.name = fields["name"]
                rest_item.source = fields["source"]
                rest_item.sequence = fields.get("sequence", 0)
                rest_item.set_tags(fields.get("tags", ""))
                payload = fields["content"]
                if isinstance(payload, dict):
                    # Copy, so the setter doesn't change the caller's document.
                    # ItemREST keeps extra attributes, such as table settings,
                    # inside the payload.
                    payload = {**payload, **attrs}
                # File setters open the payload file and leave it open for the upload.
                # Track the item first, so its file is still closed if the setter
                # fails after opening it.
                in_progress.append(rest_item)
                payload_setter = self._IMPORT_PAYLOAD_SETTERS[item_type]
                payload_setter(rest_item, payload)
                return rest_item

            items = build_items(
                raw_items,
                build,
                item_types=self._IMPORT_PAYLOAD_SETTERS.keys(),
                file_types=report_objects.ItemREST.file_types,
                extra_attrs={report_objects.ItemREST.type_tbl: table_attr + ("rowlbls", "collbls")},
                base_dir=base_dir,
                logger=logger,
            )
            try:
                status = self.put_objects(items)
            except Exception:
                self._remove_imported(items, logger)
                raise
            if status != requests.codes.ok:
                # Read before the cleanup, which can overwrite _last_error.
                error = self._last_error
                self._remove_imported(items, logger)
                raise JSONImportError(
                    extra_detail=f"the server rejected the import (HTTP {status}): {error}"
                )
        except JSONImportError:
            raise
        except Exception as exc:
            logger.exception("The JSON import failed.")
            raise JSONImportError(extra_detail=str(exc)) from exc
        finally:
            for rest_item in in_progress:
                if rest_item.fileobj is not None:
                    rest_item.fileobj.close()
        return len(items)

    def _remove_imported(self, objects: list, logger: logging.Logger) -> None:
        """Best-effort removal of a failed JSON import. Logs a warning for each failure.

        Objects are removed in reverse push order, so child templates go before
        their parents.
        """
        for obj in reversed(objects):
            # One object at a time: del_objects reports only the last failure of a batch.
            try:
                status = self.del_objects([obj])
            except Exception as exc:
                # Never let a cleanup error hide the error that caused the cleanup.
                status = exc
            # 404 means the object never reached the server, which needs no cleanup.
            if status not in (requests.codes.ok, requests.codes.not_found):
                logger.warning(
                    "Could not remove %s %s from the partial import: %s",
                    type(obj).__name__,
                    obj.guid,
                    status,
                )

    def _build_template_data(self, guid, templates_data, templates, template_guid_id_map):
        curr_template = None
        for template in templates:
            if template.guid == guid:
                curr_template = template

        curr_template_key = f"Template_{template_guid_id_map[curr_template.guid]}"
        templates_data[curr_template_key] = {}
        for field in JSON_ATTR_KEYS:
            value = getattr(curr_template, field, None)
            if value is None:
                continue
            templates_data[curr_template_key][field] = value

        templates_data[curr_template_key]["params"] = curr_template.get_params()
        templates_data[curr_template_key]["sort_selection"] = curr_template.get_sort_selection()
        if curr_template.parent is None:
            templates_data[curr_template_key]["parent"] = None
            templates_data[curr_template_key]["guid"] = str(uuid.uuid4())
        else:
            templates_data[curr_template_key]["parent"] = (
                f"Template_{template_guid_id_map[curr_template.parent]}"
            )

        templates_data[curr_template_key]["children"] = []
        children_guids = curr_template.children
        for child_guid in children_guids:
            curr_size = len(template_guid_id_map)
            template_guid_id_map[child_guid] = curr_size
            templates_data[curr_template_key]["children"].append(f"Template_{curr_size}")

        # Don't combine these 2 for loops, as we want to have consecutive IDs for children
        for child_guid in children_guids:
            self._build_template_data(child_guid, templates_data, templates, template_guid_id_map)


def create_new_local_database(
    parent,
    directory="",
    return_info=None,
    run_local=False,
    raise_exception=False,
    exec_basis=None,
    ansys_version=None,
):
    """
    Create a new, empty sqlite database  If parent is not None, a QtGui will be
    used.

    :param parent:  If using Qt, this is the parent to all Qt dialogs.  In non-Qt cases, None should be passed.
    :param str directory: The database directory to create.
    :param dict return_info: If set to a dictionary, will return the 'directory' of the created database.
    :param bool run_local: If True, create the database directly in-process by running Django migrations and seeding the default user/group. If False, invoke ``nexus_utility create_new_database`` in a separate process.
    :param bool raise_exception: If True, the function will raise exceptions on errors instead of returning False
    :param str exec_basis: path to the ADR installation to use.
    :param ansys_version int: version corresponding to the installation.

    :return bool: True on success and False on failure.
    """
    if parent and _load_qt():  # pragma: no cover
        title = "Select an empty folder to create the database in"
        fn = QtWidgets.QFileDialog.getExistingDirectory(parent, title, directory)
        if len(fn) == 0:
            return False
        db_dir = QtCore.QFileInfo(fn).absoluteFilePath()
    else:
        db_dir = os.path.abspath(directory)

    # if the directory does not exist, make it...
    try:
        # this will throw if it fails or if the directory already exists...
        os.makedirs(db_dir)
    except OSError as e:
        if not os.path.isdir(db_dir):
            if parent and _load_qt():  # pragma: no cover
                QtWidgets.QMessageBox.critical(
                    parent,
                    "Invalid database location",
                    "The selected directory could not be accessed.",
                )

            if raise_exception:
                raise exceptions.DBDirNotCreatedError(
                    f"The selected directory did not exist and an attempt to create it failed: {e}"
                )

            return False

    # we do not expect to see: 'db.sqlite3' or 'media' in this folder
    if os.path.isdir(os.path.join(db_dir, "media")) or os.path.isfile(
        os.path.join(db_dir, "db.sqlite3")
    ):
        if parent and _load_qt():
            msg = "The selected directory already appears to have a database in it."
            QtWidgets.QMessageBox.critical(parent, "Invalid database location", msg)

        if raise_exception:
            raise exceptions.DBExistsError(
                "The selected directory already appears to have a database in it"
            )

        return False

    # Check for Linux TZ issue
    report_utils.apply_timezone_workaround()

    try:
        if run_local:
            # Make a random string that could be used as a secret key for the database
            # take two UUID1 values, run them through md5 and concatenate the digests.
            secret_key = hashlib.md5(uuid.uuid1().bytes).hexdigest()  # nosec B327 B324
            secret_key += hashlib.md5(uuid.uuid1().bytes).hexdigest()  # nosec B327 B324
            # And make a target file (.nexdb) for auto launching of the report viewer...
            f = open(os.path.join(db_dir, "view_report.nexdb"), "w")
            if len(secret_key):
                f.write(secret_key)
            f.close()
            if exec_basis and ansys_version:
                # A complete explicit pair fully specifies the Django layout.
                django_dir = os.path.join(exec_basis, f"nexus{int(ansys_version)}", "django")
            else:
                django_dir = str(
                    common_utils._resolve_validated_django_dir(
                        ansys_installation=exec_basis, ansys_version=ansys_version
                    )
                )
            # In Python 3, we use the migration command to build the new database file and add the 'nexus'
            # superuser programmatically.  We Also stamp the current csf version into the media directory.
            os.environ["CEI_NEXUS_SECRET_KEY"] = secret_key
            os.environ["CEI_NEXUS_LOCAL_DB_DIR"] = db_dir
            os.environ["CEI_NEXUS_LOCAL_MEDIA_DIR"] = db_dir
            os.environ["CEI_NEXUS_LOCAL_ALLOW_REMOTE_ACCESS"] = "1"
            os.environ["CEI_NEXUS_SERVE_STATIC_FILES"] = "1"
            os.environ["DJANGO_SETTINGS_MODULE"] = "ceireports.settings"
            # make it possible to import ceireports.settings
            if django_dir not in sys.path:
                sys.path.append(django_dir)
            error = False
            if parent and _load_qt():
                QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WaitCursor))
            try:
                import django

                django.setup()
                from django.core import management

                management.call_command("migrate")
                from django.contrib.auth.models import Group, Permission, User

                # Super user
                User.objects.create_superuser("nexus", "", "cei")
                user = User.objects.get(username="nexus")
                # Nexus group with all permissions
                group = Group.objects.create(name="nexus")
                for p in Permission.objects.all():
                    group.permissions.add(p)
                # and the nexus user
                group.user_set.add(user)
                group.save()
                os.makedirs(os.path.join(db_dir, "media"))
            except Exception as e:
                logger.debug(f"Warning: {str(e)}")
                error = True
            if parent and _load_qt():
                QtWidgets.QApplication.restoreOverrideCursor()
            # Unset the environmental vars...
            os.environ.pop("CEI_NEXUS_SECRET_KEY")
            os.environ.pop("CEI_NEXUS_LOCAL_DB_DIR")
            os.environ.pop("CEI_NEXUS_LOCAL_MEDIA_DIR")
            os.environ.pop("CEI_NEXUS_LOCAL_ALLOW_REMOTE_ACCESS")
            os.environ.pop("CEI_NEXUS_SERVE_STATIC_FILES")
            os.environ.pop("DJANGO_SETTINGS_MODULE")
            if error:
                raise RuntimeError("Unable to generate a new database by migration.")
        else:
            # Run the nexus_utility.py script with the command 'create_new_database'
            # This will route back to this exact same code (in a different process) with
            # the run_local variable set to True.
            #
            # If you connect to a Nexus version 232 or prior, the database path is expected
            # as normal. From 241 on, the database path is expected to be encoded. So
            # a version check is needed to decide if we should encode db_dir or not.
            if ansys_version:
                install_version = int(ansys_version)
            else:
                resolved_install = common_utils.resolve_install_info(ansys_installation=exec_basis)
                install_version = resolved_install.version
            if install_version > 240:
                db_dir_encoded = report_utils.encode_url(db_dir)
            else:
                db_dir_encoded = db_dir
            run_nexus_utility(
                ["create_new_database", db_dir_encoded],
                exec_basis=exec_basis,
                ansys_version=ansys_version,
            )

    except Exception as e:
        if parent and _load_qt():
            msg = "The creation of a new, local database failed with the error:"
            QtWidgets.QMessageBox.critical(
                parent,
                "Database creation failed",
                msg + str(e),
            )

        if raise_exception:
            raise exceptions.DBCreationFailedError(
                f"The creation of a new, local database failed with the error:{e}"
            )

        return False

    if type(return_info) == dict:
        return_info["directory"] = db_dir
        return True

    if parent and _load_qt():
        msg = "A new Nexus database has been created in the folder:"
        QtWidgets.QMessageBox.information(
            parent,
            "Database creation successful",
            msg + str(db_dir),
        )
    return True


# Utility method for killing a local server at Python exit...
def stop_background_local_server(server_dirname: str, reason: str = "pythonserverapi_atexit"):
    # write a shutdown file into the directory and let the core handle it...
    pathname = os.path.join(server_dirname, "shutdown")
    try:
        with open(pathname, mode="w", encoding="utf8") as f:
            f.write(reason)
    except Exception as e:
        if print_allowed():
            print(
                f"Error: unable to cause the Nexus server in {server_dirname} to shutdown.\n{str(e)}"
            )
    # Wait for the status file to be removed.  One of the last steps in
    # the Nexus server shutdown sequence is to remove this file.  We will
    # give it a minute or so to respond before returning.
    pathname = os.path.join(server_dirname, "nexus.status")
    start_time = time.time()
    while (time.time() - start_time) < 120.0:
        # if the file is removed, we will assume the server is shutdown
        if not os.path.isfile(pathname):
            break
        # don't burn up a CPU
        time.sleep(0.01)


# Delete the database
def delete_database(db_dir: str):
    # Delete the database directory and all its content
    if not validate_local_db(db_dir):
        # Validate the directory database before deleting it
        if print_allowed():
            print(f"Error: Unable to delete the database: {db_dir} is not a database dir")
    else:
        try:
            # Check if there is a nexus.status file. If yes, it means there is a Nexus service running on that
            # database. Check if the hostname matches the local machine. If not, do not delete the database
            # If it's the same, give it some time for the service to shut down. If in this window of time the
            # nexus.status file is finally deleted, now delete the database directory.
            marked_to_delete = True
            pathname = os.path.join(db_dir, "nexus.status")
            if os.path.isfile(pathname):
                marked_to_delete = False  # assume something is wrong.
                fp = open(pathname, encoding="utf8")
                config = configparser.ConfigParser(interpolation=None)
                config.read_file(fp, source=pathname)
                if config.has_section("system"):
                    if config.has_option("system", "hostname"):
                        if config.get("system", "hostname") == platform.node():
                            marked_to_delete = True
            if marked_to_delete:
                start_time = time.time()
                while (time.time() - start_time) < 120.0:
                    time.sleep(0.01)
                    if not os.path.isfile(pathname):
                        shutil.rmtree(db_dir, ignore_errors=True)
                        if not os.path.isdir(db_dir):
                            # If db_dir does not exist any more, exit. Otherwise, stay in the while loop
                            break
        except Exception as e:
            if print_allowed():
                print(f"Error: can not delete {db_dir} with error:\n{str(e)}")


def validate_local_db_version(db_dir, version_max=None, version_min=None):
    """
    Check the version number from the file in the media directory
    :param db_dir: The directory to check the version number of
    :param version_max: The maximum version number supported
    :param version_min: The minimum version number supported
    :return: True if the database version number is valid
    """
    if version_min is None:
        version_min = -1.0
    if version_max is None:
        version_max = common_utils.resolve_install_info().version / 10.0
    version_file = os.path.join(os.path.abspath(db_dir), "media", "csf_conversion_version")
    if not os.path.isfile(version_file):
        return True
    try:
        with open(version_file) as f:
            # String will have the form:  xy.z0 or xy.z0Rq
            # we compare vs xy.z portion of the float which is the release version
            # the Rq portion is used to allow for multiple revisions during development
            number = float(f.readline().split("R")[0])
            if number > version_max:
                return False
            if number < version_min:
                return False
    except Exception as e:
        logger.debug(f"Warning: {str(e)}")
        return False
    return True


def validate_local_db(db_dir, version_check=False, version_max=None, version_min=None):
    """
    Verify that the database directory contains the sqlite database file and a media
    directory By default, the version number is not checked.

    If one wants the version number checked,
    the parameter should be set to the maximum allowed version number (float).
    :param db_dir: The directory to check the version number of
    :param version_check: If true, check the release number
    :param version_max: The maximum version number supported (defaulted to validate_local_db_version)
    :param version_min: The minimum version number supported (defaulted to validate_local_db_version)
    :return: True if the database is valid
    """
    database_dir = os.path.abspath(db_dir)
    if not os.path.isfile(os.path.join(database_dir, "db.sqlite3")):
        return False
    if not os.path.isdir(os.path.join(database_dir, "media")):
        return False
    if version_check:
        if not validate_local_db_version(
            database_dir, version_max=version_max, version_min=version_min
        ):
            return False
    return True


def launch_local_database_server(
    parent,
    directory="",
    no_directory_prompt=False,
    port=8000,
    connect=None,
    terminate_on_python_exit=False,
    delete_db_on_python_exit=False,
    username="nexus",
    password="cei",
    verbose=True,
    return_info=None,
    use_debug=False,
    raise_exception=False,
    use_system_tray=None,
    server_timeout=180.0,
    parent_process=None,
    exec_basis=None,
    ansys_version=None,
    **kwargs,
):
    """
    Start up a local Django server for a local sqlite file.  If parent is not None, a
    QtGui will be used to fill in missing inputs.  By default, if
    terminate_on_python_exit is False and a Qt parent has been specified, the server
    launched will include an icon and menu in the system tray, making it possible for a
    user to stop the server via a GUI.  If use_system_tray is set to True or False, it
    will be used to override the interpretation of terminate_on_python_exit as a flag
    for the system tray.

    :param parent:  If using Qt, this is the parent to all Qt dialogs.  In non-Qt cases, None should be passed.
    :param str directory: The database directory to launch the server from.
    :param bool no_directory_prompt: Do not prompt the user for a directory if a parent is specified.
    :param int port: The default port to start the server on.  0=select one dynamically.
    :param Server connect: If set to a Server instance, fill in the URL and other details for the launched server.
    :param bool terminate_on_python_exit: If True, the server will be killed via Python atexit() method.
    :param bool delete_db_on_python_exit: if True and also terminate_on_python_exit True, the database will
        be deleted via Python atexit() method.
    :param str username: The username to access the database with
    :param str password: The password to access the database with
    :param bool verbose: If True, increase the verbosity of output
    :param dict return_info: If set to a dictionary, will return the 'directory' and 'port' of the launched server.
    :param bool use_debug: If True, the server will be run in debug mode.
    :param bool raise_exception: If True, the function will raise exceptions on errors instead of returning False
    :param bool use_system_tray: If True (and parent is not None), a GUI will be placed in the system tray.  See above.
    :param float server_timeout: Number of seconds to continue to try to connect to the new server before giving up.
    :param int parent_process: If provided, when the specified process id terminates, stop the Nexus server.

    :param int instance_count: Number of Nexus server instances [1-10] to launch
    :param str server_hostname: Hostname to run the server on (external hostname)
    :param int internal_base_port: Port number base to allocate server instances, etc.  0=select dynamically
    :param str server_name: Human readable name to use for the database.
    :param str postgresql_url: URL to the PostgreSQL database to use: "postgresql://user:password@host:port/database"
    :param bool acls: Enable/disable per-item ACL functionality (default: False).
    :param bool allow_remote_access: If False, access to the server will only be allowed from localhost.
    :param bool allow_iframe_embedding: Allow Nexus pages to be displayed in iframes (default: False).
    :param int max_upload_size: Maximum size of a data item upload in megabytes [1,20000] (default: 5000).
    :param str exec_basis: path to the CEI installation to use for the nexus_launcher command.
    :param ansys_version int: version corresponding to the launcher

    :return bool: True on success and False on failure.

    :raises: TypeError, ServerPortUnavailableError, DBNotFoundError, ServerPortInUseError,
        ServerLaunchError, ServerConnectionError
    """

    # Valid kwargs keys
    valid_keys = [
        "instance_count",
        "server_hostname",
        "internal_base_port",
        "server_name",
        "postgresql_url",
        "acls",
        "allow_remote_access",
        "allow_iframe_embedding",
        "max_upload_size",
    ]
    # convert kwargs into a settings override dictionary
    settings = dict()
    for key, value in kwargs.items():
        if key not in valid_keys:
            if raise_exception:
                raise TypeError(f'Unknown keyword: "{key}"')
            else:
                return False
        else:
            # integers are valid, bool -> true,false, skip None
            if type(value) is int:
                settings[key] = str(value)
            elif type(value) is bool:
                settings[key] = str(value).lower()
            elif value is not None:
                settings[key] = str(value)

    if return_info is None:
        return_info = dict()

    # Check for Linux TZ issue
    report_utils.apply_timezone_workaround()

    # Try to use a lock file to prevent port scanning collisions
    # We create a lockfiles in the user's home directory.  Under windows, we use LOCALAPPDATA to avoid
    # the case where a home dir may be mounted remotely, potentially causing permission issues when writing.
    # On all other OSes we fall back to ~
    homedir = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    api_lock_filename = os.path.join(homedir, ".nexus_api.lock")
    # Nexus uses two lockfiles:
    #    .nexus.lock is held whenever port scanning is going on.  It can be held by this function or by nexus_launcher
    #    .nexus_api.lock is used by the Python API to ensure exclusivity (e.g. while a server is launching)
    local_lock = None
    try:  # nosec
        # create a file lock
        local_lock = filelock.nexus_file_lock(api_lock_filename)
        local_lock.acquire()
    except Exception as e:
        logger.debug(f"Warning: {str(e)}")
        pass
    # We may need to do port scanning
    if port is None:  # nosec
        lock_filename = os.path.join(homedir, ".nexus.lock")
        scanning_lock = None
        try:
            # create a file lock
            scanning_lock = filelock.nexus_file_lock(lock_filename)
            scanning_lock.acquire()
        except Exception as e:
            logger.debug(f"Warning: {str(e)}")
            pass
        # Note: QWebEngineView cannot access http over 65535, so limit ports to 65534
        ports = report_utils.find_unused_ports(1)
        port = -1
        if ports:
            port = ports[0]

        if scanning_lock:
            scanning_lock.release()
        if port == -1:
            if raise_exception:
                raise exceptions.ServerPortUnavailableError(
                    "Unable to find an unused port to run the server"
                )
            return False

    # Handle the directory
    if parent and _load_qt():  # pragma: no cover
        # skip the directory prompt if directory is valid
        if no_directory_prompt:
            db_dir = os.path.abspath(directory)
        else:
            f = "Nexus database (db.sqlite3)"
            fn = QtWidgets.QFileDialog.getOpenFileName(
                parent,
                "Select the database file",
                directory,
                f,
                f,
                QtWidgets.QFileDialog.DontConfirmOverwrite,
            )[0]
            if len(fn) == 0:
                if local_lock:
                    local_lock.release()
                return False
            db_dir = QtCore.QFileInfo(fn).absoluteDir().absolutePath()

        # we expect to see: 'manage.py' and 'media' in this folder
        if not validate_local_db(db_dir):
            msg = "The selected database file does not appear to be a valid database."
            QtWidgets.QMessageBox.critical(parent, "Invalid database", msg)
            if local_lock:
                local_lock.release()
            if raise_exception:
                raise exceptions.DBNotFoundError(
                    "The database file and/or the media directory does not exist."
                )
            return False

        # Check the version number of the database
        if not validate_local_db_version(db_dir):
            msg = "The selected database is newer than the version supported by this version of Nexus."
            msg += "\nPlease use a more recent version of the software to start this server."
            QtWidgets.QMessageBox.critical(parent, "Newer database detected", msg)
            if local_lock:
                local_lock.release()
            return False

        # if in verbose mode, let the user adjust the port number
        if verbose:
            # Pick a port number
            title = "Select local Nexus server port"
            msg = "Select the port where the local Nexus server will be launched"
            port, ok = QtWidgets.QInputDialog.getInt(parent, title, msg, port, 1024, 65534)
            if not ok:
                if local_lock:
                    local_lock.release()
                return False
    else:
        db_dir = os.path.abspath(directory)
        # Check both the files and version
        if not validate_local_db(db_dir, version_check=True, version_max=ansys_version):
            if local_lock:
                local_lock.release()
            if raise_exception:
                # if the DB was found, it means the failure was from the version check that followed.
                if validate_local_db(db_dir):
                    raise exceptions.DBVersionInvalidError(
                        "The database version number is incorrect. "
                        "It was likely generated by a newer version of Nexus."
                    )
                else:
                    raise exceptions.DBNotFoundError(
                        "The database file and/or the media directory does not exist."
                    )
            return False

    # Check to see if there is already a server running on this URI
    # build a server and try it

    tmp_server = Server(
        url=f"http://127.0.0.1:{port}",
        username=username,
        password=password,
        ansys_version=ansys_version,
    )
    try:
        # validate will throw exceptions or return a float.
        _ = tmp_server.validate()
        # if we have a valid version number, then do not start a server!!!
        if parent and _load_qt():
            msg = "There appears to be a local Nexus server already running on that port.\nPlease stop that server first or select a different port."
            QtWidgets.QMessageBox.critical(parent, "Server already running", msg)
        if local_lock:
            local_lock.release()
        if raise_exception:
            raise exceptions.ServerPortInUseError(
                "There appears to be a local Nexus server already running on that port.\nPlease stop that server first or select a different port."
            )
        return False
    except UnsupportedServerVersionError:
        if local_lock:
            local_lock.release()
        if raise_exception:
            raise
        return False
    except Exception as e:
        logger.debug(
            f"This can throw an error at the validate step but still be able to start a new server: {str(e)}"
        )
        pass

    # Start the busy cursor
    if parent and _load_qt():
        QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WaitCursor))

    # Here we run nexus_launcher with the following command line:
    # nexus_launcher.bat start --db_directory {dirname} --server_port {port} --internal_base_port {port} --instance_count 1
    # we might add:
    # --debug    if running in debug mode
    # --tray 1   if we are not terminating on exit and we have a Qt interface
    # Note: for the time being, we force the django instance count to be one.  This is in line with the older
    # implementation of the API and is needed for things like coverage tests.  We can consider relaxing this
    # in the future.
    product_root = exec_basis
    install_version = ansys_version
    install_missing = False
    if product_root:
        exename = os.path.join(product_root, "bin", f"nexus_launcher{install_version}")
    else:
        # Missing installations must reach the launch error handler so it can
        # release the file lock and honor raise_exception.
        resolved_install = common_utils.resolve_install_info(ansys_version=install_version)
        product_root = resolved_install.install_dir
        install_version = resolved_install.version
        if product_root is None:
            # Use the expected launcher name only in the error message.
            exename = f"nexus_launcher{install_version}"
            install_missing = True
        else:
            exename = os.path.join(product_root, "bin", f"nexus_launcher{install_version}")
    is_windows = report_utils.enve_arch().startswith("win")
    if is_windows:
        exename += ".bat"
    command = [
        exename,
        "start",
        "--db_directory",
        db_dir,
        "--server_port",
        str(port),
    ]

    if parent_process:
        command.extend(["--parent_process", str(parent_process)])

    if verbose:
        command.extend(["--verbose", "1"])

    if use_debug:
        command.extend(["--debug", "1"])

    # kwargs to be passed on the command line
    for key, value in settings.items():
        command.extend([f"--{key}", value])

    # if we are running in a mode where we know Qt is ok
    # we will enable the system tray interface.
    local_use_tray = not terminate_on_python_exit
    if use_system_tray is not None:
        local_use_tray = use_system_tray
    if local_use_tray and parent and _load_qt():
        command.extend(["--tray", "1"])

    # Capture stderr to leverage nexus_launcher CLI error checking.  Grabbing stdout as well, but not
    # used at the moment
    params = dict(
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, cwd=db_dir
    )
    if is_windows:
        params["creationflags"] = subprocess.CREATE_NO_WINDOW
    else:
        params["close_fds"] = True

    # Actually try to launch the server
    try:  # nosec
        if install_missing:
            raise FileNotFoundError(
                f"Unable to run '{exename}': no local ADR installation was found."
            )
        # Run the launcher to start the server
        # Note: this process only returns if the server is shutdown or there is an error
        monitor_process = subprocess.Popen(command, **params)  # nosec B78 B603
    except Exception as e:
        logger.debug(f"Warning: {str(e)}")
        if parent and _load_qt():
            QtWidgets.QApplication.restoreOverrideCursor()
            msg = "Launching a server for the selected local database failed. Error:"
            QtWidgets.QMessageBox.critical(parent, "Unable to launch", msg + str(e))
        if local_lock:
            local_lock.release()
        if raise_exception:
            raise exceptions.ServerLaunchError(
                f"Launching a server for the selected local database failed: {e}"
            )
        return False

    # Verify the new server is running and responding.
    t0 = time.time()
    while True:
        monitor_alive = monitor_process.poll() is None
        # if we ran out of patience or the monitor process is dead, we have an error
        if ((time.time() - t0) > server_timeout) or (not monitor_alive):
            if parent and _load_qt():
                QtWidgets.QApplication.restoreOverrideCursor()
                msg = "Unable to connect to the launched local Nexus server."
                QtWidgets.QMessageBox.critical(parent, "Unable to launch", msg)
            # If it is still alive, try to tell the monitor to shut down
            if monitor_alive:
                stop_background_local_server(db_dir, reason="python API")
            # return the error
            if local_lock:
                local_lock.release()
            if raise_exception:
                msg = "Server monitoring process lost. Unable to connect to local Nexus server."
                if monitor_alive:
                    msg = f"Connection timeout. Unable to connect to local Nexus server in {server_timeout} seconds."
                else:
                    output_text = monitor_process.stderr.read().decode("utf-8")
                    idx = output_text.find("error: ")
                    if idx > 0:
                        # just the "error: ..." text.
                        msg = output_text[idx:]
                        # replace '--' to make the messages generally match the keywords
                        msg = msg.replace("argument --", "argument ")
                raise exceptions.ServerConnectionError(msg)
            return False
        try:
            # If we can validate the server, then it is up and running
            _ = tmp_server.validate()
            break
        except exceptions.PermissionDenied:
            stop_background_local_server(db_dir)
            if local_lock:
                local_lock.release()
            raise exceptions.ServerConnectionError(
                "Access to server denied.  Potential username/password error."
            )
        except UnsupportedServerVersionError:
            stop_background_local_server(db_dir)
            if local_lock:
                local_lock.release()
            if raise_exception:
                raise
            return False
        except Exception as e:
            # we will try again
            logger.debug(
                f"This can throw an error at the validate steps if it's just starting, but still work: {str(e)}"
            )
            pass

    # detach from stdout, stderr to avoid buffer blocking
    monitor_process.stderr.close()
    monitor_process.stdout.close()

    # On Windows, if terminate_on_python_exit is True, we take care of cleaning up in the atexit handler.
    # If it is False, a race condition can appear as the garbage collector cleans up in random order.
    # To prevent a spurious WinError 6 message from the race condition, set the monitor_process.returncode to 0.
    # This prevents Popen.__del__ from calling _WaitForSingleObject on a potentially-closed handle
    # during garbage collection finalization. The process still gets cleaned up correctly.
    if not terminate_on_python_exit:
        monitor_process.returncode = 0

    # Allow another API launch to continue
    if local_lock:
        local_lock.release()

    if parent and _load_qt():
        QtWidgets.QApplication.restoreOverrideCursor()
        if verbose:
            hostname = settings.get("server_hostname", "127.0.0.1")
            msg = "A new server has been launched at"
            msg += f" <a href='http://{hostname}:{port}'>http://{hostname}:{port}</a>"
            QtWidgets.QMessageBox.information(parent, "Nexus server launched", msg)
    # go ahead and assign the connection to any server we were passed
    if connect is not None:
        connect.set_URL(tmp_server.get_URL())
        connect.set_username(tmp_server.get_username())
        connect.set_password(tmp_server.get_password())
    # if requested, we can kill the server on termination of the Python interpreter
    if terminate_on_python_exit:
        # Two implementations here, depending on the caller
        try:
            # For code running in the EnSight embedded interpreter, atexit is never called.  We
            # use the 'trf' monitor system to handle this case instead.  This is needed to handle
            # command language playback.
            import ensight

            # Note: if the ensight type hint stub is included, the error will
            # happen in the ensight.query() call as an AttributeError
            preferences_path = ensight.query(ensight.PREFERENCESPATH)
            idx = 0
            while idx < 10000:
                s = f"nexus_server_{os.getpid()}_{idx}.dat"
                filename = os.path.join(preferences_path, s)
                if os.path.isfile(filename):
                    idx += 1
                    continue
                fp = open(filename, "wb")
                fp.write(f"{os.getpid()} {db_dir}\n".encode())
                if delete_db_on_python_exit:
                    # If we want to delete the database, then use pid = -2 to mark this in the file
                    fp.write(f"-2 {db_dir}\n".encode())
                fp.close()
                break
        except (ModuleNotFoundError, AttributeError):
            # For other, cpython cases like the template_editor, we use the standard atexit system.
            import atexit

            if delete_db_on_python_exit:
                atexit.register(delete_database, db_dir)
            atexit.register(stop_background_local_server, db_dir)

    # return some handy info
    return_info["directory"] = db_dir
    return_info["port"] = port
    return True
