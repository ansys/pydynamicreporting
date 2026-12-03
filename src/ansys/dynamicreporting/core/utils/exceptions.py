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
template_editor.exceptions
--------------------------
This module define all exceptions used in the code base for the template editor.
"""

import warnings

from ..exceptions import JSONImportError


class DBDirNotCreatedError(RuntimeError):
    """Raised when the database directory could not be created."""


class DBNotFoundError(FileNotFoundError):
    """Raised when the database file is not found."""


class DBVersionInvalidError(RuntimeError):
    """Raised when the database version is invalid."""


class DBExistsError(FileExistsError):
    """Raised when the database file already exists."""


class DBCreationFailedError(RuntimeError):
    """Raised when database creation fails."""


class ServerPortUnavailableError(RuntimeError):
    """Raised when no unused port to run the server is found."""


class ServerPortInUseError(RuntimeError):
    """Raised when port is already in use."""


class ServerLaunchError(RuntimeError):
    """Raised when server launch fails."""


class ServerConnectionError(ConnectionError):
    """Raised if unable to connect to server."""


class APIException(Exception):
    """Super class for REST API errors."""


class PermissionDenied(APIException):
    """Raised if user does not have permissions for a server request."""


class BadRequestError(APIException):
    """Raised if there is something wrong with client's request."""


class TemplateDoesNotExist(RuntimeError):
    """Raised when the template is not found"""


class TemplateReorderOutOfBounds(RuntimeError):
    """Raised when a template is reordered to be out of the size of the children"""


def __getattr__(name: str) -> type[JSONImportError]:
    """Resolve the removed ``TemplateEditorJSONLoadingError`` name to ``JSONImportError``.

    Keeps ``from ...utils.exceptions import TemplateEditorJSONLoadingError`` and
    ``except TemplateEditorJSONLoadingError`` working for external callers, with a
    ``DeprecationWarning`` at the import or attribute access.
    """
    if name == "TemplateEditorJSONLoadingError":
        warnings.warn(
            "The 'TemplateEditorJSONLoadingError' exception is deprecated. "
            "Use 'JSONImportError' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return JSONImportError
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def raise_bad_request_error(response):
    """
    Generates bad request error message and raises an exception.
    """
    error_messages = []
    for key, messages in response.json().items():
        error_messages.append(messages[0].replace("this field", key))
    message = " ".join(error_messages)
    raise BadRequestError(message)
