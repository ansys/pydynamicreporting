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

"""Serverless ADR entry point.

This module defines the :class:`ADR` class, a singleton façade over the
Ansys Dynamic Reporting (ADR) stack that can be used without running the
full ADR/Nexus web server.

It is responsible for:

* Locating and validating an Ansys/Nexus installation (local or Docker).
* Configuring and bootstrapping Django (settings, databases, storage).
* Running migrations and geometry update checks.
* Managing default :class:`Session` and :class:`Dataset` instances.
* Providing high-level helpers to create/query :class:`Item` and
  :class:`Template` objects.
* Rendering and exporting reports to HTML, PDF, and PPTX.
* Copying items/templates across databases and media directories.

Typical usage involves creating a single :class:`ADR` instance, calling
:meth:`ADR.setup`, and then using the high-level methods for items,
templates, and report exports.
"""

import copy
import importlib
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from typing import Any, Callable
import uuid
import warnings
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.utils import get_random_secret_key
from django.db import DatabaseError, connections, transaction
from django.http import HttpRequest

from .base import ObjectSet
from .html_exporter import ServerlessReportExporter
from .item import Dataset, FilePayloadMixin, Item, Session, Table
from .template import PPTXLayout, Template
from ..adr_utils import get_logger
from ..compatibility import get_compatibility_warning_for_install_version
from ..common_utils import (
    PDFPageSize,
    _django_dir_for_product_root,
    populate_template,
    resolve_install_info,
    validate_template_tree,
)
from ..constants import CANONICAL_STATIC_URL
from ..docker_support import DockerLauncher
from ..exceptions import (
    ADRException,
    DatabaseMigrationError,
    GeometryMigrationError,
    ImproperlyConfiguredError,
    InvalidAnsysPath,
    InvalidPath,
    JSONImportError,
    StaticFilesCollectionError,
)
from ..utils import report_utils
from ..utils.geofile_processing import file_is_3d_geometry, rebuild_3d_geometry


class ADR:
    """
    Ansys Dynamic Reporting (ADR) class.

    This class provides a high-level API for interacting with ADR without
    running the full web server. It encapsulates setup,
    database configuration, media/static configuration, and report
    rendering/export.

    Parameters
    ----------
    ansys_installation : str, optional
        Path to an Ansys/Nexus installation. If ``"docker"``, ADR will
        spin up a Docker container and copy the core bits from it.
        If not provided, :func:`get_install_info` attempts to infer the
        installation location.
    ansys_version : int, optional
        Explicit Ansys version to use. If omitted, ADR tries to infer it
        from the installation content.
    db_directory : str, optional
        Directory for a local SQLite database (and media subdirectory).
        Either this or ``databases`` is required unless ``in_memory=True``.
        A missing directory is created. When media falls back to
        ``<db_directory>/media``, that subdirectory is created if needed.
    databases : dict, optional
        Full ``DATABASES`` configuration. If provided, it replaces
        the default SQLite configuration. Must include a ``"default"`` key.
    media_directory : str, optional
        Directory where uploaded media files are stored. If omitted, ADR
        uses ``CEI_NEXUS_LOCAL_MEDIA_DIR`` or falls back to
        ``<db_directory>/media``.
    static_directory : str, optional
        Directory where static files are collected. If omitted, static
        exports are not available.
    media_url : str, default: "/media/"
        Base URL (relative) for serving media files.
    static_url : str, default: "/static/"
        Base URL (relative) for serving static files.
    debug : bool, optional
        Explicit DEBUG flag. If omitted, the value from the ADR
        settings module is used.
    opts : dict, optional
        Extra environment variables to inject into :mod:`os.environ`
        before setup.
    request : HttpRequest, optional
        Request object, useful when ADR is used in a web context.
    logfile : str, optional
        Deprecated alias for ``log_output``.
    docker_image : str, optional
        Docker image URL to use when ``ansys_installation="docker"``.
        This argument is required when ``ansys_installation="docker"``.
    in_memory : bool, default: False
        If ``True``, ADR configures an in-memory SQLite database and
        temporary media/static directories, suitable for tests or
        ephemeral usage.
    log_output : str or os.PathLike, optional
        File path or ``"stdout"`` for ADR logs. The default is ``None``, which
        adds no output handler.
    log_level : int or str, optional
        Level for the shared ADR logger. The default is ``None``, which leaves
        the caller's logging level unchanged.

    Raises
    ------
    ADRException
        If Docker bootstrapping or installation copying fails.
    ImproperlyConfiguredError
        If required configuration such as DB or media directories is
        missing or invalid.
    InvalidAnsysPath
        If a valid Ansys installation cannot be located.
    InvalidPath
        If a configured path is missing or cannot be created.

    Notes
    -----
    If ``CEI_NEXUS_SECRET_KEY`` is not set or is empty, ADR sets it to a random
    key for the process. ADR uses this key to sign sessions, CSRF tokens and
    share links. Web applications that embed ADR must set
    ``CEI_NEXUS_SECRET_KEY`` themselves, so that every worker process and
    restart uses the same key. ADR does not read or write
    ``<db_directory>/view_report.nexdb``.

    Examples
    --------
    Basic local SQLite usage::

        install_loc = r"C:\\Program Files\\ANSYS Inc\\v261"
        db_dir = r"C:\\DBs\\docex"
        from ansys.dynamicreporting.core.serverless import ADR, String, BasicLayout

        adr = ADR(
            ansys_installation=install_loc,
            db_directory=db_dir,
            static_directory=r"C:\\DBs\\static",
        )
        adr.setup(collect_static=True)

        item = adr.create_item(
            String,
            name="intro_text",
            content="It's alive!",
            tags="dp=dp227 section=intro",
            source="sls-test",
        )
        template = adr.create_template(
            BasicLayout,
            name="Serverless Simulation Report",
            parent=None,
            tags="dp=dp227",
        )
        template.set_filter("A|i_tags|cont|dp=dp227;")
        template.save()

        html_content = adr.render_report(
            name="Serverless Simulation Report",
            context={},
            item_filter="A|i_tags|cont|dp=dp227;",
        )
    """

    _instance = None  # Singleton instance
    _is_setup = False  # Global setup flag

    def __new__(cls, *args, **kwargs):
        """Ensure a single ADR instance (singleton pattern)."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(
        self,
        *,
        ansys_installation: str | None = None,
        ansys_version: int | None = None,
        db_directory: str | None = None,
        databases: dict | None = None,
        media_directory: str | None = None,
        static_directory: str | None = None,
        media_url: str = "/media/",
        static_url: str = "/static/",
        debug: bool | None = None,
        opts: dict | None = None,
        request: HttpRequest | None = None,
        logfile: str | None = None,
        docker_image: str | None = None,
        in_memory: bool = False,
        log_output: str | os.PathLike[str] | None = None,
        log_level: int | str | None = None,
    ) -> None:
        # Basic attributes / configuration.
        self._db_directory = None
        self._media_directory = None
        self._static_directory = None
        self._media_url = media_url
        self._static_url = static_url
        self._debug = debug
        self._request = request  # Used when ADR is embedded in a web server.
        self._session: Session | None = None
        self._dataset: Dataset | None = None
        self._runtime_compat_restore: Callable[[], None] | None = None
        self._embedded_python_version: tuple[int, int] | None = None
        self._logger = get_logger(
            logfile,
            log_output=log_output,
            log_level=log_level,
        )
        self._tmp_dirs: list[tempfile.TemporaryDirectory] = []
        self._in_memory = in_memory

        # Apply extra environment variables early.
        if opts is None:
            opts = {}
        os.environ.update(opts)

        # Django signs sessions, CSRF tokens and share links with this key. Without it,
        # ADR's settings fall back to a built-in key that every installation shares, so
        # this process gets a random one. Web deployments must set CEI_NEXUS_SECRET_KEY,
        # so that all workers and restarts use the same key.
        if not os.environ.get("CEI_NEXUS_SECRET_KEY"):
            os.environ["CEI_NEXUS_SECRET_KEY"] = get_random_secret_key()

        # Configure database and media/static directories.
        if self._in_memory:
            # In-memory SQLite database configuration.
            self._databases = {
                "default": {
                    "ENGINE": "sqlite3",
                    "NAME": ":memory:",
                }
            }
            # Ephemeral media/static directories.
            tmp_media_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            self._media_directory = self._check_dir(Path(tmp_media_dir.name))
            tmp_static_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            self._static_directory = self._check_dir(Path(tmp_static_dir.name))
            self._tmp_dirs.extend([tmp_media_dir, tmp_static_dir])
        else:
            self._databases = databases or {}
            # Determine DB directory if databases config is not provided.
            if not self._databases:
                if db_directory is not None:
                    try:
                        self._db_directory = self._check_dir(db_directory)
                    except InvalidPath:
                        # Directory doesn't exist; create it. Media is created below, where
                        # its location is known: it may live outside the database directory.
                        self._db_directory = self._create_dir(db_directory)

                    os.environ["CEI_NEXUS_LOCAL_DB_DIR"] = str(db_directory)
                elif "CEI_NEXUS_LOCAL_DB_DIR" in os.environ:
                    self._db_directory = self._check_dir(os.environ["CEI_NEXUS_LOCAL_DB_DIR"])
                else:
                    raise ImproperlyConfiguredError(
                        "A database must be specified using either the 'db_directory'"
                        " or the 'databases' option."
                    )

            # Media directory resolution.
            if media_directory is not None:
                try:
                    self._media_directory = self._check_dir(media_directory)
                except InvalidPath:
                    self._media_directory = self._create_dir(media_directory)

                os.environ["CEI_NEXUS_LOCAL_MEDIA_DIR"] = str(self._media_directory.parent)
            # CEI_NEXUS_LOCAL_MEDIA_DIR points to the parent of "media".
            elif "CEI_NEXUS_LOCAL_MEDIA_DIR" in os.environ:
                self._media_directory = (
                    self._check_dir(os.environ["CEI_NEXUS_LOCAL_MEDIA_DIR"]) / "media"
                )
            elif self._db_directory is not None:  # fallback to the DB directory
                # Create it like an explicit media_directory, so an existing but empty
                # database directory (for example, made with mkdir first) also works.
                try:
                    self._media_directory = self._check_dir(self._db_directory / "media")
                except InvalidPath:
                    self._media_directory = self._create_dir(self._db_directory / "media")
            else:
                raise ImproperlyConfiguredError(
                    "A media directory must be specified using either the 'media_directory'"
                    " or the 'db_directory' option."
                )

            # Static directory resolution (only needed for static/export functionality).
            if static_directory is not None:
                try:
                    self._static_directory = self._check_dir(static_directory)
                except InvalidPath:
                    self._static_directory = self._create_dir(static_directory)

                os.environ["CEI_NEXUS_LOCAL_STATIC_DIR"] = str(static_directory)
            elif "CEI_NEXUS_LOCAL_STATIC_DIR" in os.environ:
                self._static_directory = self._check_dir(os.environ["CEI_NEXUS_LOCAL_STATIC_DIR"])

        # Resolve Ansys installation (local or Docker).
        if ansys_installation == "docker":
            if not docker_image:
                self._logger.error(
                    "docker_image must be provided when ansys_installation is set to 'docker'.\n"
                )
                raise ImproperlyConfiguredError(
                    "docker_image must be provided when ansys_installation is set to 'docker'."
                )
            # Bootstrap from Docker.
            try:
                docker_launcher = DockerLauncher(image_url=docker_image)
                docker_launcher.pull_image()
                docker_launcher.create_container()
            except Exception as e:
                error_message = f"Error during Docker setup: {str(e)}\n"
                self._logger.error(error_message)
                raise ADRException(error_message)

            # Copy installation from container to a local temp directory.
            # New Docker images use /Nexus/ADR, legacy images use /Nexus/CEI.
            # Try the new path first, then fall back to the legacy path.
            tmp_install_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            self._tmp_dirs.append(tmp_install_dir)
            try:
                docker_launcher.copy_to_host("/Nexus/ADR", dest=tmp_install_dir.name)
            except Exception:
                # Fall back to legacy path layout.
                try:
                    docker_launcher.copy_to_host("/Nexus/CEI", dest=tmp_install_dir.name)
                except Exception as e:  # pragma: no cover
                    error_message = f"Error copying the installation from the container: {str(e)}"
                    self._logger.error(error_message)
                    raise ADRException(error_message)

            # Tear down container regardless of copy outcome.
            try:
                docker_launcher.cleanup(close=True)
            except Exception as e:
                self._logger.warning(f"Problem shutting down container/service: {str(e)}")

            resolved_install = resolve_install_info(
                ansys_installation=tmp_install_dir.name,
                ansys_version=ansys_version,
            )
            product_root, self._ansys_version = (
                resolved_install.install_dir,
                resolved_install.version,
            )
        else:
            # Local ADR product root.
            resolved_install = resolve_install_info(
                ansys_installation=ansys_installation,
                ansys_version=ansys_version,
            )
            product_root, self._ansys_version = (
                resolved_install.install_dir,
                resolved_install.version,
            )

        if product_root is None:
            raise InvalidAnsysPath(f"Unable to detect an installation in: {ansys_installation}")
        self._ansys_installation = Path(product_root)
        # Mirror the service-mode check: warn after resolving the install
        # version, but do not block setup for an otherwise valid installation.
        #
        # Implicit auto-discovery no longer suppresses the warning. If a
        # machine only has an older unsupported ADR release available, setup
        # should still surface that compatibility risk to the caller.
        compatibility_warning = get_compatibility_warning_for_install_version(self._ansys_version)
        if compatibility_warning:
            warnings.warn(compatibility_warning, UserWarning, stacklevel=2)

    @staticmethod
    def _check_dir(dir_):
        """Validate that *dir_* exists and is a directory, returning it as a Path."""
        dir_path = Path(dir_) if not isinstance(dir_, Path) else dir_
        if not dir_path.exists() or not dir_path.is_dir():
            raise InvalidPath(extra_detail=dir_)
        return dir_path

    def _create_dir(self, dir_: str | os.PathLike[str]) -> Path:
        """Create *dir_* and any missing parents, returning it as a Path.

        Raises
        ------
        InvalidPath
            If the directory cannot be created, for example because a file has the
            same name or the parent directory is read-only.
        """
        dir_path = Path(dir_)
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._logger.error(f"Could not create the directory '{dir_path}': {e}")
            raise InvalidPath(extra_detail=f"{dir_path} could not be created: {e}") from e
        return dir_path

    @staticmethod
    def _migrate_db(db: str) -> None:
        """Run db migrations for the given database alias.

        For the ``"default"`` database, a ``nexus`` superuser and group
        (with all permissions) is created if none exists.
        """
        try:
            call_command("migrate", "--no-input", "--database", db, "--verbosity", 0)
        except Exception as e:
            raise DatabaseMigrationError(extra_detail=str(e))
        else:
            # Users/groups only for default DB.
            if db != "default":
                return

            from django.contrib.auth.models import Group, Permission, User

            if not User.objects.filter(is_superuser=True).exists():
                user = User.objects.create_superuser("nexus", "", "cei")
                # Create or reuse the 'nexus' group with all permissions.
                nexus_group, created = Group.objects.get_or_create(name="nexus")
                if created:
                    nexus_group.permissions.set(Permission.objects.all())
                nexus_group.user_set.add(user)

    @classmethod
    def get_database_config(cls: type["ADR"], raise_exception: bool = False) -> dict | None:
        """Return the multi database configuration, if available.

        Parameters
        ----------
        raise_exception : bool, default: False
            If ``True``, raise :class:`ImproperlyConfiguredError` when
            settings are not yet configured.

        Returns
        -------
        dict or None
            The database configuration mapping, or ``None`` if settings are not
            configured and ``raise_exception`` is ``False``.

        Raises
        ------
        ImproperlyConfiguredError
            If settings are not configured and
            ``raise_exception=True``.
        """
        try:
            from django.conf import settings

            return settings.DATABASES
        except ImproperlyConfigured as exc:
            if raise_exception:
                # Surface a clean ADR setup error while preserving Django's exception as the
                # chained cause for debugging.
                # This is a classmethod, so use the module logger accessor, not ``self._logger``.
                get_logger().debug(
                    "Settings are not configured; ADR setup() has not run.",
                    exc_info=True,
                )
                raise ImproperlyConfiguredError(
                    "The ADR instance has not been set up. Call setup() first."
                ) from exc
            return None

    def _is_sqlite(self, database: str) -> bool:
        """Return ``True`` if the given database alias uses a SQLite backend."""
        return not self._in_memory and "sqlite" in self.get_database_config().get(database, {}).get(
            "ENGINE", ""
        )

    def _get_db_path(self, database: str) -> str:
        """Return the filesystem path to the DB file for a SQLite database.

        If the engine is not SQLite, an empty string is returned.
        """
        if self._is_sqlite(database):
            return self.get_database_config().get(database, {}).get("NAME", "")
        return ""

    @classmethod
    def get_instance(cls) -> "ADR":
        """Retrieve the configured ADR singleton instance.

        Returns
        -------
        ADR
            The existing :class:`ADR` instance.

        Raises
        ------
        RuntimeError
            If no instance has been created yet.
        """
        if cls._instance is None:
            raise RuntimeError("There is no ADR instance available. Instantiate ADR first.")
        return cls._instance

    @classmethod
    def ensure_setup(cls) -> None:
        """Verify that :class:`ADR` has been instantiated and :meth:`setup` called.

        Raises
        ------
        RuntimeError
            If no instance exists or setup has not been completed.
        """
        if cls._instance is None or not cls._is_setup:
            raise RuntimeError("ADR has not been set up. Instantiate ADR first and call setup().")

    @staticmethod
    def _import_enve(candidate_paths: Iterable[Path]) -> ImportError | None:
        """Import the native ``enve`` module from available product paths.

        A failed native-module import can leave a partially initialized
        ``enve_common`` package, its directory on ``sys.path``, and a
        ``CEI_UDILPATH`` environment setting. Restore those between candidates
        so that one unusable product installation does not prevent a later
        compatible candidate from loading.

        Parameters
        ----------
        candidate_paths : Iterable[Path]
            Product directories that might contain the ``enve_common`` package
            or a directly importable ``enve`` module.

        Returns
        -------
        ImportError | None
            The final import error when ``enve`` cannot load; otherwise,
            ``None``.
        """
        try:
            importlib.import_module("enve")
        except ImportError as error:
            last_error = error
        else:
            return None

        for path in candidate_paths:
            if not path.is_dir():
                continue

            original_sys_path = sys.path.copy()
            original_udi_path = os.environ.get("CEI_UDILPATH")
            old_enve_modules = {
                name: module
                for name, module in sys.modules.items()
                if name in ("enve", "enve_common") or name.startswith("enve_common.")
            }
            for name in old_enve_modules:
                sys.modules.pop(name, None)

            sys.path.insert(0, str(path))
            try:
                # Newer product packaging exposes enve as a submodule.
                importlib.import_module("enve_common.enve")
            except ImportError:
                try:
                    # Older product packaging exposes enve directly.
                    importlib.import_module("enve")
                except ImportError as error:
                    last_error = error
                else:
                    return None
            else:
                return None

            sys.path[:] = original_sys_path
            for name in tuple(sys.modules):
                if name in ("enve", "enve_common") or name.startswith("enve_common."):
                    sys.modules.pop(name)
            sys.modules.update(old_enve_modules)
            if original_udi_path is None:
                os.environ.pop("CEI_UDILPATH", None)
            else:
                os.environ["CEI_UDILPATH"] = original_udi_path

        return last_error

    @staticmethod
    def _get_embedded_python_version(
        ansys_installation: Path, ansys_version: int
    ) -> tuple[int, int] | None:
        """Return the Python major/minor version bundled with an ADR installation.

        Parameters
        ----------
        ansys_installation : Path
            Resolved ADR or CEI product root.
        ansys_version : int
            Resolved three-digit Ansys product version.

        Returns
        -------
        tuple[int, int] | None
            The first Python major/minor version found in the product's Apex
            machine runtime directory, or ``None`` when none is found.
        """
        machine_directory = (
            "win64" if platform.system().lower().startswith("win") else "linux_2.6_64"
        )
        runtime_directory = (
            ansys_installation / f"apex{ansys_version}" / "machines" / machine_directory
        )
        try:
            for runtime_path in runtime_directory.glob("[Pp]ython-*"):
                if not runtime_path.is_dir():
                    continue
                match = re.fullmatch(
                    r"python-(\d+)\.(\d+)(?:\.\d+)?", runtime_path.name, flags=re.IGNORECASE
                )
                if match:
                    return (int(match.group(1)), int(match.group(2)))
        except OSError:
            return None
        return None

    @staticmethod
    def _get_embedded_python_mismatch_message(
        embedded_python_version: tuple[int, int] | None,
        active_python_version: tuple[int, int],
    ) -> str | None:
        """Return a compatibility message when Python cannot match the product runtime."""
        if embedded_python_version is None or active_python_version == embedded_python_version:
            return None

        embedded_version_text = f"{embedded_python_version[0]}.{embedded_python_version[1]}"
        active_version_text = f"{active_python_version[0]}.{active_python_version[1]}"
        return (
            f"Serverless ADR is running on Python {active_version_text}, but the Ansys "
            f"installation bundles Python {embedded_version_text} for native components. "
            "Some serverless components may not work correctly unless the Python major.minor "
            "versions match."
        )

    def _warn_for_embedded_python_mismatch(self) -> None:
        """Warn when the active interpreter differs from the product runtime."""
        self._embedded_python_version = self._get_embedded_python_version(
            self._ansys_installation, self._ansys_version
        )
        active_python_version = (sys.version_info.major, sys.version_info.minor)
        warning_message = self._get_embedded_python_mismatch_message(
            self._embedded_python_version, active_python_version
        )
        if warning_message is None:
            return

        self._logger.warning(warning_message)
        warnings.warn(warning_message, UserWarning, stacklevel=2)

    def setup(self, collect_static: bool = False) -> None:
        """Configure perform ADR initialization.

        This method:

        * Locates and imports the ``enve`` module used by animation rendering.
        * Adds the Nexus directory to ``sys.path`` and imports
          the serverless settings module.
        * Runs configuration
        * Runs database migrations for all configured databases.
        * Runs geometry migration/update checks.
        * Optionally collects static files to :attr:`_static_directory`.
        * Creates a default :class:`Session` and :class:`Dataset`.

        Parameters
        ----------
        collect_static : bool, optional
            If ``True``, run ``collectstatic`` into :attr:`_static_directory`.

        Raises
        ------
        ImportError
            If the Nexus settings could not be imported.
        DatabaseMigrationError
            If migrations fail on any database.
        GeometryMigrationError
            If geometry update checks fail.
        ImproperlyConfiguredError
            If settings or required paths are invalid.
        StaticFilesCollectionError
            If ``collectstatic`` fails.
        """
        if ADR._is_setup:
            raise RuntimeError("ADR has already been configured. setup() can only be called once.")

        # Try to import native 'enve', adding paths based on installation layout.
        if platform.system().lower().startswith("win"):
            dirs_to_check = [
                # Windows path from commonfiles
                self._ansys_installation.parent / "commonfiles" / "ensight_components" / "winx64",
                # Old Windows path
                self._ansys_installation.parent
                / "commonfiles"
                / "fluids"
                / "ensight_components"
                / "winx64",
                # Windows path from apex folder (new ADR layout)
                self._ansys_installation
                / f"apex{self._ansys_version}"
                / "machines"
                / "win64"
                / "CEI",
                # Windows path from apex folder (legacy CEI layout, same subdir name)
                # Note: the inner "CEI" directory under machines/ is unchanged
                # in both old and new layouts.
            ]
        else:  # Linux
            dirs_to_check = [
                # Linux path from commonfiles
                self._ansys_installation.parent / "commonfiles" / "ensight_components" / "linx64",
                # Old Linux path
                self._ansys_installation.parent
                / "commonfiles"
                / "fluids"
                / "ensight_components"
                / "linx64",
                # Linux path from apex folder (the inner 'CEI' directory
                # under machines/ is unchanged in both ADR and CEI layouts)
                self._ansys_installation
                / f"apex{self._ansys_version}"
                / "machines"
                / "linux_2.6_64"
                / "CEI",
            ]

        self._warn_for_embedded_python_mismatch()
        enve_error = self._import_enve(dirs_to_check)
        if enve_error is not None:
            msg = (
                "Animation rendering is unavailable because 'enve' could not be imported from "
                f"the Ansys installation: {enve_error}"
            )
            self._logger.warning(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)

        from ._compat import apply_runtime_compatibility_shims, sanitize_settings

        # Resolve the product Django path before enabling any process-wide
        # runtime shims so missing installs fail without changing process state.
        adr_path_added = False
        try:
            adr_path = (
                self._ansys_installation / f"nexus{self._ansys_version}" / "django"
            ).resolve(strict=True)
            adr_path_string = str(adr_path)
            if adr_path_string not in sys.path:
                sys.path.append(adr_path_string)
                adr_path_added = True

            # Apply runtime compatibility shims before importing the product's Django modules.
            self._runtime_compat_restore = apply_runtime_compatibility_shims(self._ansys_version)
            from ceireports import settings_serverless
        except BaseException as e:  # Restore shims even when notebook setup is interrupted.
            self._restore_runtime_compatibility_shims()
            if adr_path_added:
                sys.path.remove(adr_path_string)
            if isinstance(e, (AttributeError, ImportError, OSError, TypeError, ValueError)):
                raise ImportError(
                    f"Failed to initialize ADR from the Ansys installation: {e}"
                ) from e
            raise

        try:
            overrides = {}
            for setting in dir(settings_serverless):
                if setting.isupper():
                    overrides[setting] = getattr(settings_serverless, setting)

            # Allow explicit override of DEBUG.
            if self._debug is not None:
                overrides["DEBUG"] = self._debug

            # Override MEDIA_ROOT for serverless mode.
            overrides["MEDIA_ROOT"] = str(self._media_directory)

            # Configure static if a directory is provided.
            if self._static_directory is not None:
                # collect static files to this directory
                overrides["STATIC_ROOT"] = str(self._static_directory)
                # Replace STATICFILES_DIRS to only include the pre-collected directory
                # from the Ansys installation.
                source_static_dir = (
                    self._ansys_installation / f"nexus{self._ansys_version}" / "django" / "static"
                )
                if not source_static_dir.exists():
                    raise ImproperlyConfiguredError(
                        f"The static files directory '{source_static_dir}' does not exist in the "
                        "installation. Please check your Ansys installation and version."
                    )
                overrides["STATICFILES_DIRS"] = [str(source_static_dir)]

            # Enforce relative media/static URLs.
            if self._media_url is not None:
                if not self._media_url.startswith("/") or not self._media_url.endswith("/"):
                    raise ImproperlyConfiguredError(
                        "The 'media_url' option must be a relative URL and start and end with a "
                        "forward slash. Example: '/media/'"
                    )
                overrides["MEDIA_URL"] = self._media_url

            if self._static_url is not None:
                if not self._static_url.startswith("/") or not self._static_url.endswith("/"):
                    raise ImproperlyConfiguredError(
                        "The 'static_url' option must be a relative URL and start and end with a "
                        "forward slash. Example: '/static/'"
                    )
                overrides["STATIC_URL"] = self._static_url

            # Inject explicit database configuration if provided.
            if self._databases:
                if "default" not in self._databases:
                    raise ImproperlyConfiguredError(
                        """The 'databases' option must be a dictionary of the following format with
                        a "default" database specified.

                    {
                        "default": {
                            "ENGINE": "sqlite3",
                            "NAME": os.path.join(local_db_dir, "db.sqlite3"),
                            "USER": "user",
                            "PASSWORD": "adr",
                            "HOST": "",
                            "PORT": "",
                        }
                        "remote": {
                            "ENGINE": "postgresql",
                            "NAME": "my_database",
                            "USER": "user",
                            "PASSWORD": "adr",
                            "HOST": "127.0.0.1",
                            "PORT": "5432",
                        }
                    }
                    """
                    )
                for db in self._databases:
                    engine = self._databases[db]["ENGINE"]
                    self._databases[db]["ENGINE"] = f"django.db.backends.{engine}"
                # replace the database config
                overrides["DATABASES"] = self._databases

            # In-memory media storage configuration (no on-disk files).
            if self._in_memory:
                overrides.update(
                    {
                        "DEFAULT_FILE_STORAGE": "django.core.files.storage.InMemoryStorage",
                        "FILE_UPLOAD_HANDLERS": [
                            "django.core.files.uploadhandler.MemoryFileUploadHandler"
                        ],
                        "FILE_UPLOAD_MAX_MEMORY_SIZE": 1 * 10**9,  # 1 GB
                    }
                )

            # Work around Linux timezone issues when needed.
            report_utils.apply_timezone_workaround()

            # === Settings compatibility shim ===
            overrides = sanitize_settings(overrides)

            # Django settings + setup.
            try:
                from django.conf import settings

                if not settings.configured:
                    import django

                    settings.configure(**overrides)
                    django.setup()
            except ImproperlyConfigured as e:
                self._logger.debug(
                    "Settings could not be configured during ADR setup.",
                    exc_info=True,
                )
                raise ImproperlyConfiguredError(extra_detail=str(e)) from e

            # Run migrations.
            database_config = self.get_database_config()
            if database_config:
                for db in database_config:
                    self._migrate_db(db)
            elif self._db_directory is not None:
                self._migrate_db("default")

            # Geometry migration/update checks.
            try:
                from data.geofile_rendering import do_geometry_update_check

                do_geometry_update_check(self._logger.info)
            except Exception as e:
                raise GeometryMigrationError(extra_detail=str(e))

            # Optionally collect static files.
            if collect_static:
                if self._static_directory is None:
                    raise ImproperlyConfiguredError(
                        "The 'static_directory' option must be specified to collect static files."
                    )
                try:
                    call_command("collectstatic", "--no-input", "--verbosity", 0)
                except Exception as e:
                    raise StaticFilesCollectionError(extra_detail=str(e))

            # create session and dataset w/ defaults
            ADR._is_setup = True
            self._session = Session.create()
            self._dataset = Dataset.create()
        except BaseException:  # Restore shims and setup state on interruption too.
            ADR._is_setup = False
            self._session = None
            self._dataset = None
            self._restore_runtime_compatibility_shims()
            self._logger.debug(
                "ADR could not complete setup.",
                exc_info=True,
            )
            raise

    def _restore_runtime_compatibility_shims(self) -> None:
        """Restore any temporary process-wide compatibility shims."""
        if self._runtime_compat_restore is None:
            return

        restore = self._runtime_compat_restore
        self._runtime_compat_restore = None
        restore()

    def close(self) -> None:
        """Close DB connections and clean up any temporary directories.

        This is safe to call multiple times and is typically used when
        tearing down an ADR instance at process exit or the end of a test.
        """
        # Close database connections.
        try:
            connections.close_all()
        except DatabaseError:  # pragma: no cover
            pass

        self._restore_runtime_compatibility_shims()

        # Clean up any TemporaryDirectory objects we created.
        for tmp_dir in self._tmp_dirs:
            try:
                tmp_dir.cleanup()
            except OSError:
                self._logger.debug("Failed to clean up temporary ADR directory.", exc_info=True)

    def backup_database(
        self,
        output_directory: str | Path = ".",
        *,
        database: str = "default",
        compress: bool = False,
        ignore_primary_keys: bool = False,
    ) -> None:
        """Create a JSON (optionally gzipped) backup of an ADR database.

        Parameters
        ----------
        output_directory : str or Path, default: "."
            Directory in which to place the backup file.
        database : str, default: "default"
            ADR database alias to back up.
        compress : bool, default: False
            If ``True``, write a ``.json.gz`` file instead of plain JSON.
        ignore_primary_keys : bool, default: False
            If ``True``, use ``--natural-primary`` to ignore primary key
            values and rely on natural keys instead.

        Raises
        ------
        ADRException
            If in-memory mode is active, the target DB is not configured,
            the output directory is invalid, or the backup command fails.
        """
        if self._in_memory:
            raise ADRException("Backup is not available in in-memory mode.")
        if database != "default" and database not in self.get_database_config(raise_exception=True):
            raise ADRException(f"{database} must be configured first using the 'databases' option.")

        target_dir = Path(output_directory).resolve(strict=True)
        if not target_dir.is_dir():
            raise InvalidPath(extra_detail=f"'{output_directory}' is not a valid directory.")

        # Call Django management command to dump the database.
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        file_path = target_dir / f"backup_{timestamp}.json{'.gz' if compress else ''}"
        args = [
            "dumpdata",
            "--all",
            "--database",
            database,
            "--output",
            str(file_path),
            "--verbosity",
            0,
            "--natural-foreign",
        ]
        if ignore_primary_keys:
            args.append("--natural-primary")
        try:
            call_command(*args)
        except Exception as e:
            raise ADRException(f"Backup failed: {e}")

    def restore_database(self, input_file: str | Path, *, database: str = "default") -> None:
        """Restore a database from a JSON (or JSON.gz) dump file.

        Parameters
        ----------
        input_file : str or Path
            Path to the dump file.
        database : str, default: "default"
            Database alias to restore into.

        Raises
        ------
        ADRException
            If the target DB is not configured, the file does not exist,
            or the load command fails.
        """
        if database != "default" and database not in self.get_database_config(raise_exception=True):
            raise ADRException(f"{database} must be configured first using the 'databases' option.")

        backup_file = Path(input_file).resolve(strict=True)
        if not backup_file.is_file():
            raise InvalidPath(extra_detail=f"{input_file} is not a valid file.")

        try:
            call_command(
                "loaddata",
                str(backup_file),
                "--database",
                database,
                "--ignorenonexistent",
                "--verbosity",
                0,
            )
        except Exception as e:
            raise ADRException(f"Restore failed: {e}")

    @property
    def is_setup(self) -> bool:
        """Return ``True`` if :meth:`setup` has been successfully completed."""
        return ADR._is_setup

    @property
    def ansys_installation(self) -> str:
        """Absolute path to the resolved Ansys/Nexus installation."""
        return str(self._ansys_installation)

    @property
    def ansys_version(self) -> int:
        """Detected or configured Ansys version."""
        return self._ansys_version

    @property
    def db_directory(self) -> str:
        """Directory where the primary database resides.

        If :attr:`_db_directory` is not set, this attempts to infer the
        directory from the SQLite DB path associated with the default
        database alias.
        """
        db_dir = self._db_directory or Path(self._get_db_path("default")).parent
        return str(db_dir)

    @property
    def media_directory(self) -> str:
        """Directory where media files (uploads) are stored."""
        return str(self._media_directory)

    @property
    def static_directory(self) -> str:
        """Directory where static files are collected."""
        return str(self._static_directory)

    @property
    def static_url(self) -> str:
        """Relative URL prefix used for static files."""
        return self._static_url

    def get_installation_static_routes(self) -> dict[str, str]:
        """Return URL prefixes mapped to static directories in the installation.

        The returned routes let a host application serve ADR assets directly
        from the resolved Ansys installation without running ``collectstatic``.
        This method only describes the routes; it does not serve files or
        configure a web framework.

        Returns
        -------
        dict[str, str]
            URL prefixes mapped to absolute static directory paths. For
            example, for version 261 and ``static_url="/adr-static/"``, the
            keys are ``/adr-static/``, ``/static/`` and ``/ansys261/``. The
            first two map to the ``nexus261/django/static`` directory under
            :attr:`ansys_installation`, and ``/ansys261/`` maps to its
            ``ansys261`` subfolder.

        Raises
        ------
        ImproperlyConfiguredError
            If the installation directory, its ``nexus<version>/django/static``
            directory, or that directory's ``ansys<version>`` subfolder does
            not exist, or if ``static_url`` breaks one of these rules:

            - It is a string that starts and ends with ``/`` and is not ``/``.
            - It contains no whitespace or non-printable characters, no
              backslash, no ``?``, no ``#``, and no empty path segment
              (``//``).
            - It contains no ``.`` or ``..`` path segment, including
              percent-encoded forms such as ``%2e%2e``.
            - It can be ``/static/``, but it cannot be nested under
              ``/static/``, and it cannot be ``/ansys<version>/`` or nested
              under it.

            ``static_url`` is not compared with ``media_url``.
        """
        static_url = self._static_url
        if not isinstance(static_url, str):
            raise ImproperlyConfiguredError(
                f"The 'static_url' option {static_url!r} must be a string."
            )
        # Each rule has its own message because the exception text is the only
        # diagnostic. The character and segment rules reject prefixes that do not
        # reach this host as written: browsers remove tabs and newlines,
        # percent-encode other whitespace and non-printable characters, resolve
        # "." and ".." segments, including their "%2e" forms, and read a leading
        # "//" as the start of another host's URL. Django's static URL joining
        # also drops empty segments inside the prefix.
        prefix_rules = (
            ("start with '/'", static_url.startswith("/")),
            ("end with '/'", static_url.endswith("/")),
            ("name a path below the site root", static_url != "/"),
            (
                "not contain whitespace or non-printable characters",
                not any(char.isspace() or not char.isprintable() for char in static_url),
            ),
            ("not contain an empty path segment ('//')", "//" not in static_url),
            ("not contain a backslash ('\\')", "\\" not in static_url),
            ("not contain a query ('?')", "?" not in static_url),
            ("not contain a fragment ('#')", "#" not in static_url),
            (
                "not contain a '.' or '..' path segment, including percent-encoded forms",
                all(unquote(segment) not in {".", ".."} for segment in static_url.split("/")),
            ),
        )
        for rule, is_met in prefix_rules:
            if not is_met:
                raise ImproperlyConfiguredError(
                    f"The 'static_url' option {static_url!r} must {rule}."
                )

        installation_root = self._ansys_installation.resolve()
        if not installation_root.is_dir():
            raise ImproperlyConfiguredError(
                f"The resolved Ansys installation directory does not exist: '{installation_root}'."
            )

        static_root = (
            _django_dir_for_product_root(installation_root, self._ansys_version) / "static"
        ).resolve()
        if not static_root.is_dir():
            raise ImproperlyConfiguredError(
                f"The Ansys installation static directory does not exist: '{static_root}'."
            )

        # Viewer modules, Draco decoders and 3D proxy images are requested under
        # /ansys<version>/ whatever static_url is, for example
        # /ansys261/nexus/images/proxy_viewer.png, so this route is always returned.
        version_url = f"/ansys{self._ansys_version}/"
        version_static_root = (static_root / f"ansys{self._ansys_version}").resolve()
        if not version_static_root.is_dir():
            raise ImproperlyConfiguredError(
                "The Ansys installation versioned static directory does not exist: "
                f"'{version_static_root}'."
            )

        # static_url may be CANONICAL_STATIC_URL because both routes serve
        # static_root. Any other overlap gives one URL two targets: with
        # static_url="/ansys261/nexus/", /ansys261/nexus/x would map to both
        # static_root/x and static_root/ansys261/nexus/x.
        for reserved_url in (CANONICAL_STATIC_URL, version_url):
            if static_url == reserved_url and reserved_url == CANONICAL_STATIC_URL:
                continue
            if (
                static_url == reserved_url
                or static_url.startswith(reserved_url)
                or reserved_url.startswith(static_url)
            ):
                raise ImproperlyConfiguredError(
                    f"The configured static URL prefix '{static_url}' overlaps the required "
                    f"ADR static prefix '{reserved_url}'."
                )

        # Product pages also request some assets under CANONICAL_STATIC_URL, for
        # example /static/website/content/adr-web-components.css, so that route is
        # always returned. setdefault adds nothing when static_url is that prefix.
        routes = {static_url: str(static_root)}
        routes.setdefault(CANONICAL_STATIC_URL, str(static_root))
        routes[version_url] = str(version_static_root)
        return routes

    @property
    def media_url(self) -> str:
        """Relative URL prefix used for media files."""
        return self._media_url

    @property
    def session(self) -> Session:
        """Default :class:`Session` associated with this ADR instance."""
        return self._session

    @property
    def dataset(self) -> Dataset:
        """Default :class:`Dataset` associated with this ADR instance."""
        return self._dataset

    @session.setter
    def session(self, session: Session) -> None:
        """Replace the default :class:`Session`."""
        if not isinstance(session, Session):
            raise TypeError("Must be an instance of type 'Session'")
        self._session = session

    @dataset.setter
    def dataset(self, dataset: Dataset) -> None:
        """Replace the default :class:`Dataset`."""
        if not isinstance(dataset, Dataset):
            raise TypeError("Must be an instance of type 'Dataset'")
        self._dataset = dataset

    def set_default_session(self, session: Session) -> None:
        """Convenience method for setting :attr:`session`."""
        self.session = session

    def set_default_dataset(self, dataset: Dataset) -> None:
        """Convenience method for setting :attr:`dataset`."""
        self.dataset = dataset

    @property
    def session_guid(self) -> uuid.UUID:
        """GUID of the default :class:`Session`."""
        return self._session.guid

    def create_item(self, item_type: type[Item], **kwargs: Any) -> Item:
        """Create and persist a new :class:`Item` of the given type.

        Parameters
        ----------
        item_type : type[Item]
            Concrete :class:`Item` subclass (e.g. ``String``, ``HTML``).
        **kwargs : Any
            Field values to use when constructing the new item.

        Returns
        -------
        Item
            The newly created item instance.

        Raises
        ------
        TypeError
            If ``item_type`` is not a subclass of :class:`Item`.
        ADRException
            If no keyword arguments are provided.
        """
        if not issubclass(item_type, Item):
            raise TypeError(f"{item_type.__name__} is not a subclass of Item")
        if not kwargs:
            raise ADRException("At least one keyword argument must be provided to create the item.")
        return item_type.create(
            session=kwargs.pop("session", self._session),
            dataset=kwargs.pop("dataset", self._dataset),
            **kwargs,
        )

    @staticmethod
    def get_item_count() -> int:
        """Return the total number of items in the default database.

        Returns
        -------
        int
            Number of persisted :class:`Item` objects.
        """
        return Item._orm_model_cls.objects.count()

    @staticmethod
    def _create_template_with_parent(template_type: type[Template], **kwargs: Any) -> Template:
        """Internal helper to create a template and attach it to its parent."""
        template = template_type.create(**kwargs)
        parent = kwargs.get("parent")
        if parent is not None:
            parent.children.append(template)
            parent.save()
        return template

    @staticmethod
    def create_template(template_type: type[Template], **kwargs: Any) -> Template:
        """Create and persist a new :class:`Template` of the given type.

        Parameters
        ----------
        template_type : type[Template]
            Concrete :class:`Template` subclass (e.g. ``BasicLayout``).
        **kwargs : Any
            Attributes for template creation. May include ``parent``.

        Returns
        -------
        Template
            The newly created template instance.

        Raises
        ------
        TypeError
            If ``template_type`` is not a subclass of :class:`Template`.
        ADRException
            If no keyword arguments are provided.
        """
        if not issubclass(template_type, Template):
            raise TypeError(f"{template_type.__name__} is not a subclass of Template")
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to create the template."
            )
        return ADR._create_template_with_parent(template_type, **kwargs)

    @staticmethod
    def get_report_count() -> int:
        """Return the number of top-level reports in the default database.

        A report is a root :class:`Template` with no parent. Child templates
        are not included in the count.

        Returns
        -------
        int
            Number of persisted root templates.
        """
        return Template._orm_model_cls.objects.filter(parent=None).count()

    def _populate_template(self, id_str, attr, parent_template) -> Template:
        """Internal helper to create a :class:`Template` from JSON attributes.

        Delegates to :func:`populate_template` with this ADR's logger
        and :class:`Template` factory.
        """
        return populate_template(
            id_str,
            attr,
            parent_template,
            ADR._create_template_with_parent,
            self._logger,
            Template,
        )

    def _build_templates_from_parent(self, parent_id_str, parent_template, templates_json):
        """Recursively build child templates from a JSON template tree."""
        children_id_strs = templates_json[parent_id_str]["children"]
        if not children_id_strs:
            return

        for child_id_str in children_id_strs:
            child_attr = templates_json[child_id_str]
            child_template = self._populate_template(child_id_str, child_attr, parent_template)
            child_template.save()
            self._build_templates_from_parent(child_id_str, child_template, templates_json)

    def load_templates_from_file(self, file_path: str | Path) -> None:
        """Load a template tree from a JSON file.

        Parameters
        ----------
        file_path : str or Path
            Path to the JSON file containing templates exported via
            :meth:`Template.to_json`.

        Raises
        ------
        FileNotFoundError
            If the file does not exist.
        JSONImportError
            If the file is not valid JSON or does not hold a valid template tree, or
            creating or saving a template fails. The original error is chained as
            ``__cause__``.
        """
        if not Path(file_path).exists():
            raise FileNotFoundError(f"The file '{file_path}' does not exist.")

        try:
            with open(file_path, encoding="utf-8") as f:
                templates_json = json.load(f)
        except ValueError as exc:
            raise JSONImportError(extra_detail=f"{file_path} is not valid JSON: {exc}") from exc

        self.load_templates(templates_json)

    def load_templates(self, templates: dict) -> None:
        """Load a template tree from a Python dictionary.

        Parameters
        ----------
        templates : dict
            A mapping produced by :meth:`Template.to_dict`, typically by
            reading JSON and decoding it.

        Raises
        ------
        JSONImportError
            If the mapping is not a valid template tree, or creating or saving a template
            fails. The original error is chained as ``__cause__``.
        """
        try:
            root_id_str = validate_template_tree(templates, self._logger)
            with transaction.atomic():
                root_attr = templates[root_id_str]
                root_template = self._populate_template(root_id_str, root_attr, None)
                root_template.save()
                self._build_templates_from_parent(root_id_str, root_template, templates)
        except JSONImportError:
            raise
        except Exception as exc:
            self._logger.exception("The JSON import failed.")
            raise JSONImportError(extra_detail=str(exc)) from exc

    def import_items_from_json(self, document: str | Path | dict) -> int:
        """Import report items from a JSON document into the database.

        .. note::

           **Beta.** The document format and this API may change in a future
           release.

        Every item is checked and built first, and nothing is saved unless every
        item is valid. Relative file paths resolve against the folder that holds
        the JSON file, or against the current working directory for a dict.

        Parameters
        ----------
        document : str, pathlib.Path, or dict
            Path to the JSON document, or the already-decoded document.

        Returns
        -------
        int
            Number of items created.

        Raises
        ------
        InvalidPath
            If the JSON file is missing or can't be read.
        JSONImportError
            If the document or any of its items is invalid, or the items can't
            be saved. The message lists every problem.
        RuntimeError
            If ADR has not been set up.
        """
        # Imported here so that importing the package doesn't load the import code.
        from ..utils.json_item_import import build_items, load_document

        self.ensure_setup()
        application, raw_items, base_dir = load_document(document, self._logger)
        if not raw_items:
            return 0
        try:
            if application is None:
                session = self._session
            else:
                session = Session(application=application)

            def build(item_type, fields, attrs):
                item_cls = Item._type_registry[item_type]
                obj = item_cls(session=session, dataset=self._dataset, **fields)
                for key, value in attrs.items():
                    setattr(obj, key, value)
                return obj

            objs = build_items(
                raw_items,
                build,
                item_types=Item._type_registry.keys(),
                file_types=[
                    item_type
                    for item_type, item_cls in Item._type_registry.items()
                    if issubclass(item_cls, FilePayloadMixin)
                ],
                extra_attrs={Table.type: Table._properties},
                base_dir=base_dir,
                logger=self._logger,
            )
            # A new session goes first, so the items can point to it.
            to_save = objs if application is None else [session, *objs]
            try:
                ADR.create_objects(to_save)
            except Exception:
                try:
                    # Finds only the items that were saved. Each item's delete()
                    # also removes its media file.
                    Item.filter(guid__in=[obj.guid for obj in objs]).delete()
                    if application is not None and session.saved:
                        session.delete()
                except Exception as cleanup_exc:
                    # Never let a cleanup error hide the error that caused the cleanup.
                    self._logger.warning(
                        "Could not remove the partially imported items: %s", cleanup_exc
                    )
                raise
        except JSONImportError:
            raise
        except Exception as exc:
            self._logger.exception("The JSON import failed.")
            raise JSONImportError(extra_detail=str(exc)) from exc
        return len(objs)

    @staticmethod
    def get_report(**kwargs) -> Template:
        """Fetch a root report template (no parent) using template fields.

        Parameters
        ----------
        **kwargs : Any
            Filter arguments (for example, ``name="Report Name"``).

        Returns
        -------
        Template
            The matching root template.

        Raises
        ------
        ADRException
            If no kwargs are provided or the template cannot be found.
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )
        try:
            return Template.get(parent=None, **kwargs)
        except Exception as e:
            raise ADRException(f"Report not found: {e}")

    @staticmethod
    def get_reports(*, fields: list | None = None, flat: bool = False) -> ObjectSet | list:
        """Return all root report templates, optionally as a values-list.

        Parameters
        ----------
        fields : list, optional
            If provided, use ``values_list`` on the underlying queryset
            with these fields.
        flat : bool, default: False
            Passed through to ``values_list``. Typically used when a
            single field name is provided in ``fields``.

        Returns
        -------
        ObjectSet or list
            Either an :class:`ObjectSet` of templates or a list of
            field tuples/values.
        """
        out = Template.filter(parent=None)
        if fields:
            out = out.values_list(*fields, flat=flat)
        return out

    def get_list_reports(self, r_type: str | None = "name") -> ObjectSet | list:
        """Return a list of reports or just their names.

        Parameters
        ----------
        r_type : {"name", "report", None}, optional
            If ``"name"``, return a list of report names. If ``"report"`` or
            ``None``, return an :class:`ObjectSet` of templates.

        Returns
        -------
        ObjectSet or list
            Either templates or report names.

        Raises
        ------
        ADRException
            If ``r_type`` is not one of the supported options.
        """
        supported_types = ("name", "report")
        if r_type and r_type not in supported_types:
            raise ADRException(f"r_type must be one of {supported_types}")
        if not r_type or r_type == "report":
            return self.get_reports()
        # r_type == "name"
        return self.get_reports(
            fields=[r_type],
            flat=True,
        )

    def render_report(
        self,
        *,
        context: dict | None = None,
        item_filter: str = "",
        embed_scene_data: bool = False,
        **kwargs: Any,
    ) -> str:
        """Render a report as an HTML string.

        Parameters
        ----------
        context : dict, optional
            Context to pass to the report template.
        item_filter : str, optional
            ADR filter applied to items in the report.
        embed_scene_data: bool, optional
            Whether to include full scene data for 3D visualizations in the output HTML.
             This can increase the size of the output significantly, so it is disabled by default.
        **kwargs : Any
            Additional keyword arguments to pass to the report template. Eg: `guid`, `name`, etc.
            At least one keyword argument must be provided to fetch the report.

        Returns
        -------
        str
            Rendered HTML content (media type ``text/html``).

        Raises
        ------
        ADRException
            If no keyword arguments are provided or if the report rendering fails.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR
        >>> adr = ADR(ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v261", db_directory=r"C:\\DBs\\docex")
        >>> html_content = adr.render_report(name="Serverless Simulation Report", item_filter="A|i_tags|cont|dp=dp227;")
        >>> with open("report.html", "w", encoding="utf-8") as f:
        ...     f.write(html_content)
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )
        try:
            return Template.get(**kwargs).render(
                context=context,
                item_filter=item_filter,
                embed_scene_data=embed_scene_data,
                request=self._request,
            )
        except Exception as e:
            raise ADRException(f"Report rendering failed: {e}")

    def render_report_as_pptx(
        self, *, context: dict | None = None, item_filter: str = "", **kwargs: Any
    ) -> bytes:
        """Render a report as a PPTX byte stream.

        Only templates of type :class:`PPTXLayout` are supported.

        Parameters
        ----------
        context : dict, optional
            Context to pass to the report template.
        item_filter : str, optional
            ADR filter applied to items in the report.
        **kwargs : Any
            Additional keyword arguments to pass to the report template. Eg: `guid`, `name`, etc. At least one
            keyword argument must be provided to fetch the report.

        Returns
        -------
        bytes
            PPTX document bytes
            (media type
            ``application/vnd.openxmlformats-officedocument.presentationml.presentation``).

        Raises
        ------
        ADRException
            If no keyword arguments are provided or if the template is not of type PPTXLayout or
            if the report rendering fails.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR
        >>> adr = ADR(ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v261", db_directory=r"C:\\DBs\\docex")
        >>> adr.setup()
        >>> pptx_stream = adr.render_report_as_pptx(name="Serverless Simulation Report", item_filter="A|i_tags|cont|dp=dp227;")
        >>> with open("report.pptx", "wb") as f:
        ...     f.write(pptx_stream)
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )
        template = Template.get(**kwargs)
        if not isinstance(template, PPTXLayout):
            raise ADRException(
                "The template must be of type 'PPTXLayout' to render as a PowerPoint presentation."
            )
        try:
            return template.render_pptx(
                context=context,
                item_filter=item_filter,
                request=self._request,
            )
        except Exception as e:
            raise ADRException(f"PPTX Report rendering failed: {e}")

    def _resolve_browser_pdf_scratch_root(self) -> Path:
        """Return a writable root directory for browser-PDF scratch files.

        The browser-PDF path stages a self-contained offline report bundle before Chromium opens
        it. Reusing the ADR database directory keeps those scratch files on the same repository-
        managed volume when a local database directory is available. External database
        configurations do not have a local ADR database directory, so they fall back to a
        dedicated system temporary directory.

        Returns
        -------
        Path
            Existing directory used to host the temporary browser-PDF bundle.

        Raises
        ------
        ADRException
            If a configured ADR database directory does not exist.
        """
        db_directory = self._db_directory
        if db_directory:
            scratch_root = Path(db_directory)
            if scratch_root.exists() and scratch_root.is_dir():
                return scratch_root

            raise ADRException(
                "The ADR database directory must exist before browser PDF export scratch files can be created."
            )

        # External database configurations do not have a local ADR database directory. Use a
        # dedicated temp child so these scratch bundles do not mix with unrelated temp files.
        scratch_root = Path(tempfile.gettempdir()) / "adr_browser_pdf_scratch"
        scratch_root.mkdir(parents=True, exist_ok=True)
        return scratch_root

    def _cleanup_browser_pdf_scratch_root(self, scratch_root: Path) -> None:
        """Remove an empty fallback scratch parent after browser-PDF rendering.

        The per-render ``TemporaryDirectory`` is still responsible for deleting its own child
        directory. This helper only tries to remove the dedicated fallback parent that ADR
        created under the system temp directory for external-database configurations.
        """
        # When a local db_directory exists, the scratch root lives inside it and
        # the per-render TemporaryDirectory handles all cleanup.
        if self._db_directory is not None:
            return

        try:
            scratch_root.rmdir()
        except OSError:
            # Concurrent exports, stale child directories, or already-removed roots should not
            # turn a successful browser-PDF render into a cleanup failure.
            return

    def _render_template_as_browser_pdf(
        self,
        template: Template,
        *,
        context: dict | None = None,
        item_filter: str = "",
        dark_mode: bool = False,
        landscape: bool = False,
        margins: dict[str, str] | None = None,
        page_size: PDFPageSize | None = PDFPageSize.A3,
        width: str | float | None = None,
        height: str | float | None = None,
        render_timeout: float = 30.0,
    ) -> bytes:
        """Render one resolved template as a browser-fidelity PDF byte stream.

        The public browser-PDF entry points resolve the template up front so they can
        reuse the same object for both rendering and any export-time filename decisions.
        Keeping the staging/export/render pipeline here avoids duplicating that logic
        while still preventing a second ``Template.get(**kwargs)`` lookup.
        """
        if self._static_directory is None:
            raise ImproperlyConfiguredError(
                "The 'static_directory' must be configured for browser PDF export."
            )

        scratch_root = self._resolve_browser_pdf_scratch_root()

        try:
            # Import lazily so browser startup and Chromium use happen only on this export path.
            from ..utils.pdf_renderer import _OfflinePlaywrightPDFRenderer

            with tempfile.TemporaryDirectory(
                prefix="adr-browser-pdf-",
                dir=scratch_root,
                ignore_cleanup_errors=True,
            ) as tmp_dir:
                tmp_path = Path(tmp_dir)
                # Build the renderer first so invalid PDF options fail before the report render
                # and asset export pipeline does any meaningful work.
                renderer = _OfflinePlaywrightPDFRenderer(
                    html_dir=tmp_path,
                    landscape=landscape,
                    margins=margins,
                    page_size=page_size,
                    width=width,
                    height=height,
                    render_timeout=render_timeout,
                    ansys_installation=self._ansys_installation,
                    ansys_version=self._ansys_version,
                    logger=self._logger,
                )

                pdf_context = {"print": "pdf"}
                # Browser PDF stages the same print-mode HTML that export_report_as_html() uses,
                # but it renders from a concrete Template instance so the caller can reuse that
                # resolved object for default filenames and other metadata-derived decisions.
                # Keep ``embed_scene_data`` at the existing ``Template.render()`` default so this
                # path stays aligned with ``render_report()`` unless a future public browser-PDF
                # API intentionally exposes scene-data inlining as a separate option.
                try:
                    html_content = template.render(
                        context={**(context or {}), **pdf_context},
                        item_filter=item_filter,
                        request=self._request,
                    )
                except Exception as exc:
                    # Keep the caller-facing error ADR-owned while preserving the template-render
                    # failure as the chained cause for debugging.
                    self._logger.debug("Browser PDF template rendering failed.", exc_info=True)
                    raise ADRException("Report rendering failed.") from exc

                exporter = ServerlessReportExporter(
                    html_content=html_content,
                    output_dir=tmp_path,
                    media_dir=self._media_directory,
                    static_dir=self._static_directory,
                    media_url=self._media_url,
                    static_url=self._static_url,
                    filename="index.html",
                    no_inline_files=True,
                    ansys_version=str(self._ansys_version),
                    dark_mode=dark_mode,
                    debug=self._debug,
                    logger=self._logger,
                )
                exporter.export()

                return renderer.render_pdf()
        except ADRException:
            raise
        except Exception as exc:
            # Keep the caller-facing error ADR-owned while preserving the underlying browser or
            # staging failure as the chained cause for debugging.
            self._logger.debug("Browser PDF rendering failed.", exc_info=True)
            raise ADRException("Browser PDF rendering failed.") from exc
        finally:
            self._cleanup_browser_pdf_scratch_root(scratch_root)

    def render_report_as_browser_pdf(
        self,
        *,
        context: dict | None = None,
        item_filter: str = "",
        dark_mode: bool = False,
        landscape: bool = False,
        margins: dict[str, str] | None = None,
        page_size: PDFPageSize | None = PDFPageSize.A3,
        width: str | float | None = None,
        height: str | float | None = None,
        render_timeout: float = 30.0,
        **kwargs: Any,
    ) -> bytes:
        """Render a report as a browser-fidelity PDF byte stream via a headless browser.

        This method produces PDF output that matches the on-screen browser appearance
        by rendering in a headless browser. It requires ADR 27.1 or later and
        the product-shipped browser package.

        Parameters
        ----------
        context : dict, optional
            Additional rendering context.
        item_filter : str, optional
            Filter expression for report items.
        dark_mode : bool, optional
            Whether to render using a dark theme. Default ``False``.
        landscape : bool, optional
            Whether to use landscape orientation. Default ``False``.
        margins : dict[str, str], optional
            Page margins with ``top``, ``right``, ``bottom``, and ``left`` values expressed as
            strings using unitless pixels or the ``px``, ``in``, ``cm``, or ``mm`` units
            (for example ``"10mm"`` or ``"0.5in"``). If omitted, 10 mm margins are used on
            every side.
        page_size : PDFPageSize or None, optional
            Fixed PDF page format. Default ``PDFPageSize.A3``. A fixed format takes
            precedence over ``width`` and ``height``. Set to ``None`` to use custom dimensions.
        width : str or float, optional
            Custom page width used with ``height`` when ``page_size`` is ``None``.
        height : str or float, optional
            Custom page height used with ``width`` when ``page_size`` is ``None``.
        render_timeout : float, optional
            Maximum time, in seconds, for the browser render phase after the offline HTML
            bundle has been staged. This shared browser-side budget covers launch, navigation,
            readiness waits, and related browser preparation, but not server-side report
            rendering or offline asset export. Default ``30.0``.
        **kwargs : Any
            Additional keyword arguments used to fetch the report template.
            At least one keyword argument must be provided.

        Returns
        -------
        bytes
            PDF content generated by the headless browser.

        Raises
        ------
        ADRException
            If no keyword arguments are provided or browser PDF rendering fails.
        ImproperlyConfiguredError
            If ``static_directory`` is not configured.

        Notes
        -----
        Browser-PDF readiness waits cover ADR-owned signals such as web-component
        initialization, fonts, MathJax, Plotly, images, and videos. HTML items and
        layout ``HTML`` fragments are rendered as raw macro-expanded HTML by the
        underlying template system, so custom asynchronous JavaScript inside those
        fragments does not get a separate readiness hook here. Static HTML content is
        supported, but arbitrary async HTML content can still be captured before it
        finishes updating unless it settles through the built-in browser-PDF signals.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR, PDFPageSize
        >>> adr = ADR(
        ...     ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v271",
        ...     db_directory=r"C:\\DBs\\docex",
        ...     media_directory=r"C:\\DBs\\docex\\media",
        ...     static_directory=r"C:\\static",
        ... )
        >>> adr.setup(collect_static=True)
        >>> pdf_bytes = adr.render_report_as_browser_pdf(
        ...     name="Serverless Simulation Report",
        ...     landscape=True,
        ...     page_size=PDFPageSize.A3,
        ...     margins={"top": "12mm", "right": "12mm", "bottom": "12mm", "left": "12mm"},
        ... )
        >>> with open("browser-report.pdf", "wb") as f:
        ...     f.write(pdf_bytes)
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )

        template = Template.get(**kwargs)

        # Route byte-stream export through the same resolved-template pipeline
        # used by file export so both entry points apply identical page geometry.
        return self._render_template_as_browser_pdf(
            template,
            context=context,
            item_filter=item_filter,
            dark_mode=dark_mode,
            landscape=landscape,
            margins=margins,
            page_size=page_size,
            width=width,
            height=height,
            render_timeout=render_timeout,
        )

    def export_report_as_pptx(
        self,
        *,
        filename: str | Path = None,
        context: dict | None = None,
        item_filter: str = "",
        **kwargs: Any,
    ) -> None:
        """Render a PPTX report and write it to disk.

        If ``filename`` is not provided, the template's ``output_pptx``
        property is used, or a fallback based on the template GUID.

        Parameters
        ----------
        filename : str or Path, optional
            Target PPTX filename. If omitted, use the template's
            ``output_pptx`` property or ``"<guid>.pptx"``.
        context : dict, optional
            Context to pass to the report template.
        item_filter : str, optional
            ADR filter applied to items in the report.
        **kwargs : Any
            Additional keyword arguments to pass to the report template. Eg: `guid`, `name`, etc. At least one
            keyword argument must be provided to fetch the report.

        Returns
        -------
            None

        Raises
        ------
        ADRException
            If no keyword arguments are provided or if the template is not of type PPTXLayout or
            if the report rendering fails.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR
        >>> adr = ADR(ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v261", db_directory=r"C:\\DBs\\docex")
        >>> adr.setup()
        >>> adr.export_report_as_pptx(name="Serverless Simulation Report", item_filter="A|i_tags|cont|dp=dp227;")
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )
        template = Template.get(**kwargs)
        if not isinstance(template, PPTXLayout):
            raise ADRException(
                "The template must be of type 'PPTXLayout' to export as a PowerPoint presentation."
            )
        try:
            pptx_stream = template.render_pptx(
                context=context,
                item_filter=item_filter,
                request=self._request,
            )
        except Exception as e:
            raise ADRException(f"PPTX Report rendering failed: {e}")

        output_path = (
            Path(filename) if filename else Path(template.output_pptx or f"{template.guid}.pptx")
        )
        with open(output_path, "wb") as f:
            f.write(pptx_stream)
        self._logger.info(f"Successfully exported report to: {output_path}")

    def export_report_as_html(
        self,
        output_directory: str | Path,
        *,
        filename: str = "index.html",
        dark_mode: bool = False,
        context: dict | None = None,
        item_filter: str = "",
        **kwargs: Any,
    ) -> Path:
        """Export a report as a standalone HTML file (plus assets).

        Parameters
        ----------
        output_directory : str or Path
            Directory where the report will be exported. It is created if
            it does not exist.
        filename : str, default: "index.html"
            Name of the HTML file within ``output_directory``.
        dark_mode : bool, default: False
            If ``True``, the report is rendered using a dark theme (where
            supported).
        context : dict, optional
            Context to pass to the report template.
        item_filter : str, optional
            ADR filter applied to items in the report.
        **kwargs : Any
            Additional keyword arguments to pass to fetch the report template. Eg: `guid`, `name`, etc.
            At least one keyword argument must be provided to fetch the report.

        Returns
        -------
        Path
            Path to the generated HTML file.

        Raises
        ------
        ADRException
            If no keyword arguments are provided or if the static directory is not configured.
        ImproperlyConfiguredError
            If the static directory is not configured or if the output directory cannot be created.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR
        >>> adr = ADR(
                    ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v261",
                    db_directory=r"C:\\DBs\\docex",
                    media_directory=r"C:\\DBs\\docex\\media",
                    static_directory=r"C:\\static"
                )
        >>> adr.setup(collect_static=True)
        >>> output_path = adr.export_report_as_html(
                    Path.cwd() / "htmlex",
                    context={},
                    item_filter="A|i_tags|cont|dp=dp227;",
                    name="Serverless Simulation Report",
                )
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )
        if self._static_directory is None:
            raise ImproperlyConfiguredError(
                "The 'static_directory' must be configured to export a report."
            )

        output_dir = Path(output_directory)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Standalone HTML export sets the render target explicitly so TemplateEngine can
        # choose export-safe HTML behavior.
        html_context = {**(context or {}), "print": "html"}

        # Render HTML via the template system.
        html_content = self.render_report(
            context=html_context,
            item_filter=item_filter,
            **kwargs,
        )

        # Use the serverless exporter to inline assets, rewrite links, etc.
        exporter = ServerlessReportExporter(
            html_content=html_content,
            output_dir=output_dir,
            media_dir=self._media_directory,
            static_dir=self._static_directory,
            media_url=self._media_url,
            static_url=self._static_url,
            filename=filename,
            ansys_version=str(self._ansys_version),
            dark_mode=dark_mode,
            debug=self._debug,
            logger=self._logger,
        )
        exporter.export()

        # Return the path to the generated file.
        final_path = output_dir / filename
        self._logger.info(f"Successfully exported report to: {final_path}")
        return final_path

    def export_report_as_browser_pdf(
        self,
        *,
        filename: str | Path | None = None,
        context: dict | None = None,
        item_filter: str = "",
        dark_mode: bool = False,
        landscape: bool = False,
        margins: dict[str, str] | None = None,
        page_size: PDFPageSize | None = PDFPageSize.A3,
        width: str | float | None = None,
        height: str | float | None = None,
        render_timeout: float = 30.0,
        **kwargs: Any,
    ) -> None:
        """Export a report as a browser-fidelity PDF file via a headless browser.

        This method produces PDF output that matches the on-screen browser appearance
        by rendering in a headless browser. It requires ADR 27.1 or later and
        the product-shipped browser package.

        Parameters
        ----------
        filename : str or Path, optional
            Output PDF path. Missing parent directories are created.
            If omitted, uses ``"<guid>.pdf"``.
        context : dict, optional
            Additional rendering context.
        item_filter : str, optional
            Filter expression for report items.
        dark_mode : bool, optional
            Whether to render using a dark theme. Default ``False``.
        landscape : bool, optional
            Whether to use landscape orientation. Default ``False``.
        margins : dict[str, str], optional
            Page margins with ``top``, ``right``, ``bottom``, and ``left`` values expressed as
            strings using unitless pixels or the ``px``, ``in``, ``cm``, or ``mm`` units
            (for example ``"10mm"`` or ``"0.5in"``). If omitted, 10 mm margins are used on
            every side.
        page_size : PDFPageSize or None, optional
            Fixed PDF page format. Default ``PDFPageSize.A3``. A fixed format takes
            precedence over ``width`` and ``height``. Set to ``None`` to use custom dimensions.
        width : str or float, optional
            Custom page width used with ``height`` when ``page_size`` is ``None``.
        height : str or float, optional
            Custom page height used with ``width`` when ``page_size`` is ``None``.
        render_timeout : float, optional
            Maximum time, in seconds, for the browser render phase after the offline HTML
            bundle has been staged. This shared browser-side budget covers launch, navigation,
            readiness waits, and related browser preparation, but not server-side report
            rendering or offline asset export. Default ``30.0``.
        **kwargs : Any
            Additional keyword arguments used to fetch the report template.
            At least one keyword argument must be provided.

        Returns
        -------
            None

        Raises
        ------
        ADRException
            If no keyword arguments are provided or browser PDF rendering fails.
        ImproperlyConfiguredError
            If ``static_directory`` is not configured.
        OSError
            If the output directory or file cannot be created or opened.

        Notes
        -----
        An existing output file is replaced only after the new PDF is fully
        written, so a failed export leaves it unchanged. A new PDF gets the default
        file permissions, and a replaced PDF keeps its permissions. If ``filename``
        is an existing directory, ``IsADirectoryError`` is raised before rendering.

        Browser-PDF readiness waits cover ADR-owned signals such as web-component
        initialization, fonts, MathJax, Plotly, images, and videos. HTML items and
        layout ``HTML`` fragments are rendered as raw macro-expanded HTML by the
        underlying template system, so custom asynchronous JavaScript inside those
        fragments does not get a separate readiness hook here. Static HTML content is
        supported, but arbitrary async HTML content can still be captured before it
        finishes updating unless it settles through the built-in browser-PDF signals.

        Examples
        --------
        >>> from ansys.dynamicreporting.core.serverless import ADR, PDFPageSize
        >>> adr = ADR(
        ...     ansys_installation=r"C:\\Program Files\\ANSYS Inc\\v271",
        ...     db_directory=r"C:\\DBs\\docex",
        ...     media_directory=r"C:\\DBs\\docex\\media",
        ...     static_directory=r"C:\\static",
        ... )
        >>> adr.setup(collect_static=True)
        >>> adr.export_report_as_browser_pdf(
        ...     filename="browser-report.pdf",
        ...     name="Serverless Simulation Report",
        ...     item_filter="A|i_tags|cont|dp=dp227;",
        ...     landscape=True,
        ...     page_size=PDFPageSize.A3,
        ... )
        """
        if not kwargs:
            raise ADRException(
                "At least one keyword argument must be provided to fetch the report."
            )

        # Look the template up once: its GUID names the default file, and the same
        # object is rendered below without a second lookup.
        template = Template.get(**kwargs)
        if filename is not None:
            output_path = Path(filename)
        else:
            output_path = Path(f"{template.guid}.pdf")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        if output_path.is_dir():
            raise IsADirectoryError(f"The output path '{output_path}' is an existing directory.")

        pdf_stream = self._render_template_as_browser_pdf(
            template,
            context=context,
            item_filter=item_filter,
            dark_mode=dark_mode,
            landscape=landscape,
            margins=margins,
            page_size=page_size,
            width=width,
            height=height,
            render_timeout=render_timeout,
        )

        # Write to a temporary file in the destination folder, then move it over the
        # destination. An existing PDF is replaced only by a complete new one, and a
        # failed write leaves no partial file. The same folder keeps both files on one
        # filesystem, which os.replace needs. "xb" creates the file with the process's
        # normal permissions; tempfile would make it readable by its owner only.
        temp_path = output_path.with_name(f"{output_path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temp_path.open("xb") as temp_file:
                temp_file.write(pdf_stream)
            if output_path.exists():
                # Keep the permissions of the PDF being replaced.
                shutil.copymode(output_path, temp_path)
            os.replace(temp_path, output_path)
        except BaseException:
            # BaseException also covers KeyboardInterrupt and SystemExit.
            temp_path.unlink(missing_ok=True)
            raise
        self._logger.info(f"Successfully exported browser PDF to: {output_path}")

    @staticmethod
    def query(
        query_type: Session | Dataset | type[Item] | type[Template],
        *,
        query: str = "",
        **kwargs: Any,
    ) -> ObjectSet:
        """Run an ADR query against sessions, datasets, items, or templates.

        Parameters
        ----------
        query_type : type
            One of :class:`Session`, :class:`Dataset`, :class:`Item`
            subclass, or :class:`Template`.
        query : str, default: ""
            ADR query string (e.g. ``"A|i_tags|cont|dp=dp227;"``).
        **kwargs : Any
            Additional keyword arguments forwarded to ``.find``.

        Returns
        -------
        ObjectSet
            Query results wrapped in :class:`ObjectSet`.

        Raises
        ------
        TypeError
            If ``query_type`` is not a supported ADR model type.
        """
        if not issubclass(query_type, (Item, Template, Session, Dataset)):
            raise TypeError(
                f"'{query_type.__name__}' is not a type of Item, Template, Session, or Dataset"
            )
        return query_type.find(query=query, **kwargs)

    @staticmethod
    def create_objects(
        objects: list | ObjectSet,
        **kwargs: Any,
    ) -> int:
        """Persist multiple ADR objects, returning the count of saved objects.

        Parameters
        ----------
        objects : list or ObjectSet
            Iterable of ADR model instances to save.
        **kwargs : Any
            Additional keyword arguments passed to each object's ``save``
            method (for example, ``using="remote"``).

        Returns
        -------
        int
            Number of objects successfully saved.

        Raises
        ------
        ADRException
            If ``objects`` is not iterable.
        """
        if not isinstance(objects, Iterable):
            raise ADRException("objects must be an iterable")
        count = 0
        for obj in objects:
            # When copying across databases, reset the object's DB if needed.
            if obj.db and kwargs.get("using", "default") != obj.db:  # pragma: no cover
                # required if copying across databases
                obj.reinit()
            obj.save(**kwargs)
            count += 1
        return count

    def _copy_template(self, template: Template, **kwargs) -> Template:
        """Internal helper to deep-copy a template subtree into another DB.

        This performs a depth-first copy of ``template`` and all its
        descendants, preserving GUIDs and child ordering.
        """
        # Depth-first walk down from the root and copy children along the way.
        out_template = copy.deepcopy(template)
        if out_template.parent is not None:
            parent = out_template.parent
            # Parents are always copied first, so they should exist in the target.
            out_template.parent = Template.get(
                guid=parent.guid,
                using=kwargs.get("using", "default"),
            )
        # Preserve legacy ordering semantics.
        out_template.reorder_children()
        children = out_template.children
        out_template.children = []
        out_template.reinit()
        out_template.save(**kwargs)

        new_children: list[Template] = []
        for child in children:
            child.parent = out_template
            new_child = self._copy_template(child, **kwargs)
            new_children.append(new_child)
        out_template.children = new_children
        out_template.update_children_order()
        out_template.save(**kwargs)
        return out_template

    def copy_objects(
        self,
        object_type: Session | Dataset | type[Item] | type[Template],
        target_database: str,
        *,
        query: str = "",
        target_media_dir: str | Path = "",
        test: bool = False,
    ) -> int:
        """Copy ADR objects (and associated media) between databases.

        This method:

        * Queries objects of the given type from the **source** database
          (currently hard-coded to ``"default"``).
        * For :class:`Item` objects, ensures their :class:`Session` and
          :class:`Dataset` are also present in the target database, creating
          them as needed.
        * For :class:`Template` objects, only copies root templates
          (children are copied recursively).
        * Copies media files to a target media directory, optionally
          rebuilding 3D geometry files.

        Parameters
        ----------
        object_type : type
            One of :class:`Session`, :class:`Dataset`, :class:`Item`
            subclass, or :class:`Template`.
        target_database : str
            Target database alias to copy into.
        query : str, default: ""
            ADR query string used to select objects from the source DB.
        target_media_dir : str or Path, default: ""
            Target directory for media files, required when copying items
            with associated files and the target database is not SQLite.
        test : bool, default: False
            If ``True``, do not actually write anything; just log and
            return the count of objects that would be copied.

        Returns
        -------
        int
            Number of objects copied (or that would be copied in test mode).

        Raises
        ------
        ADRException
            If misconfigured (e.g. missing DB aliases, invalid media
            directory, non-top-level templates, or copy errors).
        """
        source_database = "default"  # TODO: allow caller to specify source DB.

        if not issubclass(object_type, (Item, Template, Session, Dataset)):
            raise TypeError(
                f"'{object_type.__name__}' is not a type of Item, Template, Session, or Dataset"
            )

        database_config = self.get_database_config(raise_exception=True)
        if target_database not in database_config or source_database not in database_config:
            raise ADRException(
                f"'{source_database}' and '{target_database}' must be configured first using the "
                "'databases' option."
            )

        objects = self.query(object_type, query=query)
        copy_list: list[Any] = []
        media_dir: Path | None = None

        if issubclass(object_type, Item):
            for item in objects:
                # Determine media directory if any item references a physical file.
                if getattr(item, "has_file", False) and media_dir is None:
                    if target_media_dir:
                        media_dir = Path(target_media_dir).resolve(strict=True)
                    elif self._is_sqlite(target_database):
                        media_dir = self._check_dir(
                            Path(self._get_db_path(target_database)).parent / "media"
                        )
                    else:
                        raise ADRException(
                            "'target_media_dir' argument must be specified because one of the "
                            "objects contains media to copy.'"
                        )

                # Ensure session and dataset exist in target DB (reuse if present).
                try:
                    session = Session.get(guid=item.session.guid, using=target_database)
                except Session.DoesNotExist:
                    session = Session.create(**item.session.as_dict(), using=target_database)
                try:
                    dataset = Dataset.get(guid=item.dataset.guid, using=target_database)
                except Dataset.DoesNotExist:
                    dataset = Dataset.create(**item.dataset.as_dict(), using=target_database)

                item.session = session
                item.dataset = dataset
                copy_list.append(item)
        elif issubclass(object_type, Template):
            # Only copy top-level templates (children are handled recursively).
            for template in objects:
                if template.parent is not None:
                    raise ADRException("Only top-level templates can be copied.")
                new_template = self._copy_template(template, using=target_database)
                copy_list.append(new_template)
        else:  # Session or Dataset
            copy_list = list(objects)

        if test:
            self._logger.info(f"Copying {len(copy_list)} objects...")
            return len(copy_list)

        try:
            count = self.create_objects(copy_list, using=target_database)
        except Exception as e:
            raise ADRException(f"Some objects could not be copied: {e}")

        # Copy associated media files, rebuilding 3D geometry when needed.
        if issubclass(object_type, Item) and media_dir is not None:
            for item in objects:
                if not getattr(item, "has_file", False):
                    continue
                shutil.copy(Path(item.content), media_dir)
                file_name = str((media_dir / Path(item.content).name).resolve(strict=True))
                if file_is_3d_geometry(file_name, file_item_only=(item.type == "file")):
                    rebuild_3d_geometry(file_name)

        return count
