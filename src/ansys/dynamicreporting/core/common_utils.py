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

"""Shared utility helpers.

Install resolution uses four distinct path and version concepts:

- A *release root* is a version-level Ansys directory such as ``/ansys_inc/v271``.
- A *product root* is the resolved ``ADR`` or legacy ``CEI`` directory, or a
  copied product tree with the same contents directly at its root.
- A *Django directory* is ``<product_root>/nexus<install_version>/django``.
- An *install version* is the three-digit ``YYR`` code, such as ``271``. It is
  distinct from a dotted product release such as ``27.1`` and from the Python
  package version.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
import functools
import logging
import os
from pathlib import Path
import platform
import re
from typing import TYPE_CHECKING, ParamSpec, TypeVar
import warnings

import bleach

from .compatibility import AUTO_DETECT_INSTALL_VERSIONS, DEFAULT_ANSYS_INSTALL_VERSION
from .constants import JSON_REQUIRED_KEYS, JSON_TEMPLATE_KEYS, REPORT_TYPES
from .exceptions import InvalidAnsysPath, JSONImportError

if TYPE_CHECKING:
    # Only for type hints: report_objects imports this module at runtime.
    from .serverless.template import Template
    from .utils.report_objects import TemplateREST

logger = logging.getLogger(__name__)


# Keep the page-size enum outside the renderer module: both service and
# serverless entry points can share one public type without importing Playwright.
class PDFPageSize(str, Enum):
    """Named page formats passed to Chromium by browser-PDF export."""

    LETTER = "Letter"
    LEGAL = "Legal"
    TABLOID = "Tabloid"
    LEDGER = "Ledger"
    A0 = "A0"
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    A4 = "A4"
    A5 = "A5"
    A6 = "A6"

    def __str__(self) -> str:
        """Return the page-size value accepted by the browser renderer.

        Examples
        --------
        ``str(PDFPageSize.A4)`` returns ``"A4"``.
        """
        return self.value


def get_install_version(install_dir: Path) -> int | None:
    """Extract an install version from a ``v###`` path segment.

    The marker may use a lowercase or uppercase ``v`` and must occupy a complete
    path segment rather than appearing inside another directory name.

    Parameters
    ----------
    install_dir : Path
        Path that may contain a complete ``v###`` or ``V###`` segment.

    Returns
    -------
    int or None
        Three-digit install version, or ``None`` when the path has no matching
        segment.

    Examples
    --------
    Windows paths can use a marker such as
    ``C:\\Program Files\\ANSYS Inc\\v252``. Linux paths can use a marker such as
    ``/ansys_inc/v252``. Both yield ``252``.
    """
    matches = re.search(r"[\\/][vV]([0-9]{3})([\\/]|$)", str(install_dir))
    return int(matches.group(1)) if matches else None


def _infer_install_version_from_product_root(product_root: Path | None) -> int | None:
    """Infer the install version from a product root's ``nexus###`` layout.

    Some explicit installation paths, such as copied Docker layouts or temp
    directories created during tests, do not include a ``v###`` segment in the
    path itself. In those cases the shipped ADR tree still exposes the version
    through its ``nexus###/django/manage.py`` layout, which is stable across
    the supported installation formats.
    """
    if product_root is None or not product_root.is_dir():
        return None

    detected_versions: list[int] = []
    for child in product_root.iterdir():
        match = re.fullmatch(r"nexus(\d{3})", child.name)
        if match and (child / "django" / "manage.py").exists():
            detected_versions.append(int(match.group(1)))

    if len(detected_versions) == 1:
        return detected_versions[0]
    if len(detected_versions) > 1:
        # Surface the ambiguity so callers can understand why layout-based
        # inference fell back to a default version instead of picking one of
        # several matching ADR trees implicitly.
        logger.warning(
            "Detected multiple ADR layout versions under %s: %s. "
            "Falling back to the configured default install version.",
            product_root,
            sorted(detected_versions),
        )
    return None


def _resolve_install_version(
    product_root: Path | None, requested_install_version: int | None
) -> int:
    """Resolve the install version from path, layout, request, then default."""
    if product_root is not None:
        path_install_version = get_install_version(product_root)
        if path_install_version is not None:
            return path_install_version

    layout_install_version = _infer_install_version_from_product_root(product_root)
    if layout_install_version is not None:
        return layout_install_version
    # Falsy requested values such as ``0`` are treated as omitted.
    return requested_install_version or int(DEFAULT_ANSYS_INSTALL_VERSION)


@dataclass(frozen=True)
class InstallResolution:
    """Resolved ADR product root and install version.

    Attributes
    ----------
    install_dir : str or None
        Resolved product root, or ``None`` when implicit discovery finds no
        candidate.
    version : int
        Three-digit install version in ``YYR`` form, such as ``271``.
    """

    install_dir: str | None
    version: int


def _django_dir_for_product_root(product_root: Path, install_version: int) -> Path:
    """Return the Django directory for a product root and install version."""
    return product_root / f"nexus{install_version}" / "django"


def _product_roots_for_release_root(release_root: Path) -> list[Path]:
    """Return the ADR and CEI product roots under a release root."""
    return [release_root / "ADR", release_root / "CEI"]


def _default_release_root(install_version: str) -> Path:
    """Return the conventional release root for a three-digit install version."""
    if platform.system().startswith("Wind"):  # pragma: no cover
        return Path(rf"C:\Program Files\ANSYS Inc\v{install_version}")
    return Path(f"/ansys_inc/v{install_version}")


def _append_unique_candidate(candidates_by_path: dict[str, Path], candidate: Path) -> None:
    """Preserve candidate order while avoiding duplicate filesystem probes.

    A dict preserves insertion order, so using the string path as the key keeps
    uniqueness checks constant-time without coordinating separate list/set
    state.
    """
    candidates_by_path.setdefault(str(candidate), candidate)


def _build_product_root_candidates(
    ansys_installation: str | None = None, ansys_version: int | None = None
) -> list[Path]:
    """Return candidate ADR product roots in probe order."""
    product_roots_by_path: dict[str, Path] = {}

    if ansys_installation:
        # Explicit paths are checked as ADR, CEI, and then the supplied directory.
        supplied_root = Path(ansys_installation)
        for product_root in [
            *_product_roots_for_release_root(supplied_root),
            supplied_root,
        ]:
            _append_unique_candidate(product_roots_by_path, product_root)
        return list(product_roots_by_path.values())

    if "PYADR_ANSYS_INSTALLATION" in os.environ:
        configured_root = Path(os.environ["PYADR_ANSYS_INSTALLATION"])
        for product_root in [
            *_product_roots_for_release_root(configured_root),
            configured_root,
        ]:
            _append_unique_candidate(product_roots_by_path, product_root)

    try:
        import enve  # ty:ignore[unresolved-import]

        _append_unique_candidate(product_roots_by_path, Path(enve.home()))
    except ModuleNotFoundError:
        pass

    # When callers pin ``ansys_version``, probe only that version family.
    # Otherwise use the ordered fallback list to keep implicit discovery broad
    # without resorting to repeated brute-force filesystem scans.
    install_versions_to_probe = (
        (str(ansys_version),) if ansys_version is not None else AUTO_DETECT_INSTALL_VERSIONS
    )

    for install_version in install_versions_to_probe:
        awp_root_key = f"AWP_ROOT{install_version}"
        if awp_root_key in os.environ:
            release_root = Path(os.environ[awp_root_key])
            for product_root in _product_roots_for_release_root(release_root):
                _append_unique_candidate(product_roots_by_path, product_root)

    if "CEIDEVROOTDOS" in os.environ:
        _append_unique_candidate(product_roots_by_path, Path(os.environ["CEIDEVROOTDOS"]))

    for install_version in install_versions_to_probe:
        # Default release roots are the last probe source because env-based
        # overrides should remain higher precedence than machine-wide installs.
        release_root = _default_release_root(install_version)
        for product_root in _product_roots_for_release_root(release_root):
            _append_unique_candidate(product_roots_by_path, product_root)

    return list(product_roots_by_path.values())


def resolve_install_info(
    ansys_installation: str | None = None, ansys_version: int | None = None
) -> InstallResolution:
    """Resolve an ADR product root and three-digit install version.

    Parameters
    ----------
    ansys_installation : str, optional
        Explicit release root, product root, or copied product tree. An explicit
        path is checked before all implicit discovery sources.
    ansys_version : int, optional
        Requested three-digit install version. It restricts implicit versioned
        probes and is used as a fallback after path and layout inference.

    Returns
    -------
    InstallResolution
        Existing product-root candidate, if found, and the resolved install
        version. Implicit discovery remains tolerant and can return
        ``install_dir=None``.

    Raises
    ------
    InvalidAnsysPath
        Raised when an explicit installation cannot be resolved to the required
        ``nexus###/django/manage.py`` layout.
    """
    candidate_product_roots = _build_product_root_candidates(
        ansys_installation=ansys_installation, ansys_version=ansys_version
    )

    product_root: Path | None = None
    for candidate_product_root in candidate_product_roots:
        if candidate_product_root.is_dir():
            product_root = candidate_product_root
            break

    install_version = _resolve_install_version(product_root, ansys_version)

    if ansys_installation and (
        product_root is None
        or not (_django_dir_for_product_root(product_root, install_version) / "manage.py").exists()
    ):
        raise InvalidAnsysPath(
            "Unable to detect an installation in: "
            f"{[str(product_root) for product_root in candidate_product_roots]}"
        )

    return InstallResolution(
        install_dir=str(product_root) if product_root is not None else None,
        version=install_version,
    )


def _resolve_validated_django_dir(
    ansys_installation: str | None = None, ansys_version: int | None = None
) -> Path:
    """Resolve and validate the Django directory for an ADR product root.

    Parameters
    ----------
    ansys_installation : str, optional
        Explicit release root, product root, or copied product tree.
    ansys_version : int, optional
        Requested three-digit install version.

    Returns
    -------
    Path
        Validated ``nexus###/django`` directory.

    Raises
    ------
    InvalidAnsysPath
        Raised when no real install root with the required Django entry point
        can be validated.
    """
    resolved_install = resolve_install_info(
        ansys_installation=ansys_installation, ansys_version=ansys_version
    )
    if resolved_install.install_dir is None:
        raise InvalidAnsysPath(
            "Could not locate a valid ADR installation. No candidate install "
            "directory was found. Provide 'ansys_installation' or set a supported "
            "install environment variable."
        )
    product_root = Path(resolved_install.install_dir)
    django_dir = _django_dir_for_product_root(product_root, resolved_install.version)
    manage_py = django_dir / "manage.py"
    if not manage_py.exists():
        raise InvalidAnsysPath(
            f"Could not validate an ADR installation under '{product_root}'. "
            f"Missing required file: '{manage_py}'."
        )
    return django_dir


def get_install_info(
    ansys_installation: str | None = None, ansys_version: int | None = None
) -> tuple[str | None, int]:
    """Return the resolved product root and install version as a tuple.

    Parameters
    ----------
    ansys_installation : str, optional
        Explicit release root, product root, or copied product tree.
    ansys_version : int, optional
        Requested three-digit install version.

    Returns
    -------
    tuple[str or None, int]
        Resolved product root and install version.
    """
    resolved_install = resolve_install_info(
        ansys_installation=ansys_installation, ansys_version=ansys_version
    )
    return resolved_install.install_dir, resolved_install.version


def _check_template(
    template_id_str: str, template_attr: dict, logger: logging.Logger | None = None
) -> None:
    if not isinstance(template_attr, dict):
        raise JSONImportError(f"The entries under '{template_id_str}' must be a dictionary.")
    # Labels only link parents and children inside the file, so any string works.
    if not isinstance(template_id_str, str):
        raise JSONImportError(f"The template label {template_id_str!r} must be a string.")

    # Check missing required keys. The message wording is kept for existing callers.
    for required_key in JSON_REQUIRED_KEYS:
        if required_key not in template_attr:
            raise JSONImportError(
                f"The loaded JSON file is missing a necessary key: '{required_key}'\n"
                f"Please check the entries under '{template_id_str}'."
            )

    if not isinstance(template_attr["name"], str):
        raise JSONImportError(f"The 'name' entry under '{template_id_str}' must be a string.")

    if not isinstance(template_attr["children"], list):
        raise JSONImportError(f"The 'children' entry under '{template_id_str}' must be a list.")

    if template_attr["parent"] is not None and not isinstance(template_attr["parent"], str):
        raise JSONImportError(
            f"The 'parent' entry under '{template_id_str}' must be a string or null."
        )

    for child_name in template_attr["children"]:
        if not isinstance(child_name, str):
            raise JSONImportError(
                f"Each 'children' entry under '{template_id_str}' must be a string."
            )

    # Add warnings to the logger about the extra keys
    if logger:
        extra_keys = []
        for key in template_attr.keys():
            if key not in JSON_TEMPLATE_KEYS:
                extra_keys.append(key)
        if extra_keys:
            logger.warning(f"There are some extra keys under '{template_id_str}': {extra_keys}")

    # Check report_type
    if template_attr["report_type"] not in REPORT_TYPES:
        raise JSONImportError(
            f"The loaded JSON file has an invalid 'report_type' value: '{template_attr['report_type']}'"
        )

    # Check item_filter
    common_error_str = "The loaded JSON file does not follow the correct item_filter convention!\n"
    item_filter = template_attr.get("item_filter", "")
    if not isinstance(item_filter, str):
        raise JSONImportError(common_error_str + "The filter must be a string.")
    for query_stanza in item_filter.split(";"):
        if len(query_stanza) > 0:
            parts = query_stanza.split("|")
            if len(parts) != 4:
                raise JSONImportError(
                    f"{common_error_str}Each part should be divided by '|', "
                    f"while the input is '{query_stanza}' under '{template_id_str}', which does not have 3 '|'s"
                )
            if parts[0] not in ["A", "O"]:
                raise JSONImportError(
                    f"{common_error_str}The first part of the filter can only be 'A' or 'O', "
                    f"while the first part of the input is '{parts[0]}' under '{template_id_str}'"
                )
            prefix = ["i_", "s_", "d_", "t_"]
            if parts[1][0:2] not in prefix:
                raise JSONImportError(
                    f"{common_error_str}The second part of the filter can only be '{prefix}', "
                    f"while the second part of the input is '{parts[1]}' under '{template_id_str}'"
                )


def validate_template_tree(templates: dict, logger: logging.Logger | None = None) -> str:
    """Validate the structure and links of a template tree before persistence.

    Field values such as ``params`` and ``sort_selection`` are not checked here; the
    template model setters validate them when the templates are populated.

    Parameters
    ----------
    templates : dict
        JSON-compatible mapping of template IDs to attributes.
    logger : logging.Logger, optional
        Logger that receives a warning for each unknown key in a template entry.

    Returns
    -------
    str
        ID of the single root template.

    Raises
    ------
    JSONImportError
        If the hierarchy is invalid or a template has invalid or missing attributes.
    """
    if not isinstance(templates, dict):
        raise JSONImportError("Templates must be a dictionary.")
    # Check every entry first, so a malformed entry is reported as such instead of
    # as a missing root.
    for template_id, attributes in templates.items():
        _check_template(template_id, attributes, logger)

    root_ids = [
        template_id for template_id, attributes in templates.items() if attributes["parent"] is None
    ]
    if not root_ids:
        raise JSONImportError("No report or root template found in the provided templates.")
    if len(root_ids) != 1:
        raise JSONImportError("The provided templates must contain exactly one root template.")
    root_id = root_ids[0]

    child_parents = {}
    for template_id, attributes in templates.items():
        for child_id in attributes["children"]:
            if child_id not in templates:
                raise JSONImportError(f"Missing child template '{child_id}' under '{template_id}'.")
            if child_id in child_parents:
                raise JSONImportError(f"Child template '{child_id}' is listed more than once.")
            child_parents[child_id] = template_id

    if root_id in child_parents:
        raise JSONImportError(f"A cycle lists root template '{root_id}' as a child.")
    for template_id, attributes in templates.items():
        if template_id == root_id:
            continue
        parent_id = attributes["parent"]
        if parent_id not in templates:
            raise JSONImportError(f"Missing parent template '{parent_id}' for '{template_id}'.")
        if template_id not in child_parents:
            raise JSONImportError(
                f"Orphaned template '{template_id}' is not listed under its parent."
            )
        if child_parents[template_id] != parent_id:
            raise JSONImportError(
                f"The parent of '{template_id}' does not match its listed parent."
            )

    visited = set()
    visiting = set()
    for template_id in templates:
        if template_id in visited:
            continue
        pending = [(template_id, False)]
        while pending:
            current_id, finished = pending.pop()
            if finished:
                visiting.remove(current_id)
                visited.add(current_id)
            elif current_id in visiting:
                raise JSONImportError(f"A cycle includes template '{current_id}'.")
            elif current_id not in visited:
                visiting.add(current_id)
                pending.append((current_id, True))
                pending.extend((child_id, False) for child_id in templates[current_id]["children"])
    return root_id


def populate_template(
    id_str: str,
    attr: dict,
    parent_template: "Template | TemplateREST | None",
    create_template_func: Callable[..., "Template | TemplateREST"],
    logger: logging.Logger | None = None,
    *args: object,
) -> "Template | TemplateREST":
    # The loaders run validate_template_tree on the whole tree first, so ``attr`` is
    # already checked. ``logger`` is accepted for existing callers and is unused.
    template = create_template_func(
        *args, name=attr["name"], parent=parent_template, report_type=attr["report_type"]
    )
    template.set_params(attr["params"] if "params" in attr else {})
    if "sort_selection" in attr and attr["sort_selection"] != "":
        template.set_sort_selection(value=attr["sort_selection"])
    template.set_tags(attr["tags"] if "tags" in attr else "")
    template.set_filter(filter_str=attr["item_filter"] if "item_filter" in attr else "")

    return template


def remap_child_boxes(template: "Template | TemplateREST", new_guids: dict[str, str]) -> bool:
    """Point a box layout's child positions at the imported children.

    A box layout stores the position of each child in ``params["boxes"]`` under the
    child's GUID. An import gives every template a new GUID, so the keys must follow.

    Parameters
    ----------
    template : Template or TemplateREST
        The imported parent template.
    new_guids : dict
        Each child's GUID in the imported file mapped to its new GUID.

    Returns
    -------
    bool
        Whether ``template`` changed.
    """
    params = template.get_params()
    boxes = params.get("boxes")
    if not isinstance(boxes, dict) or new_guids.keys().isdisjoint(boxes):
        return False
    params["boxes"] = {new_guids.get(guid, guid): box for guid, box in boxes.items()}
    template.set_params(params)
    return True


PROPERTIES_EXEMPT = {
    "link_text",
    "userdef_name",
    "filter_x_title",
    "filter_y_title",
    "labels_column",
    "labels_row",
    "title",
    "line_marker_text",
    "plot_title",
    "xtitle",
    "ytitle",
    "ztitle",
    "nan_display",
    "table_title",
    "image_title",
    "slider_title",
    "TOCName",
}


def _check_string_for_html(value: str, field_name: str) -> None:
    """Helper function to validate that a string does not contain HTML content.

    Args:
        value: String value to validate
        field_name: Name of the field being validated for error messages

    Raises:
        ValueError: If the string contains HTML content
    """
    cleaned_string = bleach.clean(value, strip=True)
    if cleaned_string != value:
        raise ValueError(f"{field_name} contains HTML content. Value: {value}")


def check_dictionary_for_html(data):
    for key, value in data.items():
        # Do not validate HTML key
        if key == "HTML":
            continue

        # Recursive case for nested dictionaries
        if isinstance(value, dict):
            # Specific checks for properties key
            if key == "properties":
                subdict = {k: v for k, v in value.items() if k not in PROPERTIES_EXEMPT}
                check_dictionary_for_html(subdict)
            else:
                check_dictionary_for_html(value)

        # Check for lists
        elif isinstance(value, list):
            check_list_for_html(value, key)

        # Main check for strings
        elif isinstance(value, str):
            _check_string_for_html(value, key)

        # Ignore other types
        else:
            continue


def check_list_for_html(value_list, key):
    for item in value_list:
        if isinstance(item, str):
            _check_string_for_html(item, key)
        elif isinstance(item, dict):
            check_dictionary_for_html(item)
        elif isinstance(item, list):
            check_list_for_html(item, key)
        else:
            continue


def warn_deprecated(
    old: str, new: str, *, since: str, removed_in: str, stacklevel: int = 3
) -> None:
    """Emit a ``DeprecationWarning`` that names the replacement.

    Parameters
    ----------
    old : str
        What is deprecated, as it reads at the start of the message, for
        example ``"'ADR.load_templates'"`` or ``"The 'file_name' parameter"``.
    new : str
        The replacement, for example ``"'ADR.import_templates_from_json'"``.
    since : str
        Release that deprecated ``old``.
    removed_in : str
        Release that removes ``old``.
    stacklevel : int, optional
        Passed to :func:`warnings.warn`. The default, ``3``, points the warning
        at the code that called the deprecated function.
    """
    warnings.warn(
        f"{old} is deprecated since {since} and will be removed in {removed_in}. "
        f"Use {new} instead.",
        DeprecationWarning,
        stacklevel=stacklevel,
    )


_P = ParamSpec("_P")
_R = TypeVar("_R")


def renamed_parameter(
    old: str, new: str, *, since: str, removed_in: str
) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """Keep accepting a renamed keyword argument under its old name, with a warning.

    The decorated function keeps its new signature. A call that passes ``old``
    by keyword gets a ``DeprecationWarning`` and the value is passed on as
    ``new``. Passing both raises ``TypeError``.

    Parameters
    ----------
    old : str
        The deprecated parameter name.
    new : str
        The parameter name that replaces it.
    since : str
        Release that deprecated ``old``.
    removed_in : str
        Release that removes ``old``.

    Returns
    -------
    callable
        The decorator.
    """

    def decorator(func: Callable[_P, _R]) -> Callable[_P, _R]:
        @functools.wraps(func)
        def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> _R:
            if old in kwargs:
                if new in kwargs:
                    raise TypeError(
                        f"{func.__qualname__}() got both '{new}' and its deprecated "
                        f"alias '{old}'. Pass '{new}' only."
                    )
                warn_deprecated(
                    f"The '{old}' parameter", f"'{new}'", since=since, removed_in=removed_in
                )
                kwargs[new] = kwargs.pop(old)
            return func(*args, **kwargs)

        return wrapper

    return decorator
