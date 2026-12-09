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
from pathlib import Path

import pytest

from ansys.dynamicreporting.core import DEFAULT_ANSYS_VERSION
from ansys.dynamicreporting.core.compatibility import (
    AUTO_DETECT_INSTALL_VERSIONS,
    DEFAULT_ANSYS_INSTALL_VERSION,
)
import ansys.dynamicreporting.core.common_utils as common_utils_module
from ansys.dynamicreporting.core.common_utils import (
    get_install_info,
    get_install_version,
    validate_template_tree,
)
from ansys.dynamicreporting.core.exceptions import InvalidAnsysPath, JSONImportError

CURRENT_VERSION = int(DEFAULT_ANSYS_VERSION)


def _path_is_never_dir(self) -> bool:
    """Pretend every probed path is absent during implicit install discovery."""
    # Force implicit install discovery to behave as if the machine has no candidates.
    return False


def _missing_default_release_root_factory(tmp_path):
    """Build a default release-root resolver that always points at a missing path."""

    def missing_default_release_root(install_version):
        """Return a default release root that is guaranteed not to exist."""
        # Point default probes at a guaranteed-missing path so only the test fixture drives behavior.
        return tmp_path / "nonexistent" / f"v{install_version}"

    return missing_default_release_root


def _make_fake_enve_module(fake_enve_dir):
    """Create a tiny ``enve`` stand-in whose ``home()`` returns the requested path."""

    class FakeEnve:
        @staticmethod
        def home():
            """Return the fake ``enve`` install root for the test."""
            # Mimic ``enve.home()`` without importing the real package.
            return fake_enve_dir

    return FakeEnve


# ansys_installation provided, valid using the legacy "CEI" folder.
@pytest.mark.ado_test
def test_get_install_info_valid_cei(tmp_path):
    """Resolve an explicit install root that uses the legacy ``CEI`` layout."""
    # Create a fake installation directory with a legacy "CEI" subfolder.
    install_dir = tmp_path / f"install_v{CURRENT_VERSION}"
    install_dir.mkdir()
    cei_dir = install_dir / "CEI"
    cei_dir.mkdir()
    # Create the expected nexus folder structure inside CEI.
    nexus_dir = cei_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    manage_py = nexus_dir / "manage.py"
    manage_py.write_text("dummy content")

    install, ver = get_install_info(ansys_installation=str(install_dir))
    # Expect that get_install_info selects the CEI folder and extracts the version.
    assert install == str(cei_dir)
    assert ver == CURRENT_VERSION


# ansys_installation provided, valid using the new "ADR" folder layout.
@pytest.mark.ado_test
def test_get_install_info_valid_adr(tmp_path):
    """Resolve an explicit install root that uses the newer ``ADR`` layout."""
    # Create a fake installation directory with the new "ADR" subfolder.
    install_dir = tmp_path / f"install_v{CURRENT_VERSION}"
    install_dir.mkdir()
    adr_dir = install_dir / "ADR"
    adr_dir.mkdir()
    # Create the expected nexus folder structure inside ADR.
    nexus_dir = adr_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(ansys_installation=str(install_dir))
    # ADR/ should be selected as the installation directory.
    assert install == str(adr_dir)
    assert ver == CURRENT_VERSION


# When both "ADR" and "CEI" exist, "ADR" (new layout) takes priority.
@pytest.mark.ado_test
def test_get_install_info_adr_takes_priority_over_cei(tmp_path):
    """Prefer ``ADR`` over ``CEI`` when both layouts exist under the same root."""
    install_dir = tmp_path / f"install_v{CURRENT_VERSION}"
    install_dir.mkdir()
    # Create both ADR and CEI subdirectories with valid nexus structures.
    for subdir in ["ADR", "CEI"]:
        d = install_dir / subdir
        d.mkdir()
        nexus_dir = d / f"nexus{CURRENT_VERSION}" / "django"
        nexus_dir.mkdir(parents=True)
        (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(ansys_installation=str(install_dir))
    # ADR/ should take priority over CEI/ since it is checked first.
    assert install == str(install_dir / "ADR")
    assert ver == CURRENT_VERSION


# ansys_installation provided, valid using the base directory (when neither ADR nor CEI folder exists).
@pytest.mark.ado_test
def test_get_install_info_valid_base(tmp_path):
    """Accept a bare install root when the nexus layout lives directly under it."""
    # Create a fake installation directory without an "ADR" or "CEI" subfolder.
    install_dir = tmp_path / f"install_v{CURRENT_VERSION}"
    install_dir.mkdir()
    # Create the required nexus folder structure directly in the base installation directory.
    nexus_dir = install_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(ansys_installation=str(install_dir))
    # Since neither 'install_dir/ADR' nor 'install_dir/CEI' exist, pick install_dir.
    assert install == str(install_dir)
    assert ver == CURRENT_VERSION


@pytest.mark.ado_test
def test_resolve_validated_django_dir_for_explicit_release_root(tmp_path):
    """Return a ``Path`` to Django beneath the selected ADR product root."""
    release_root = tmp_path / f"v{CURRENT_VERSION}"
    django_dir = release_root / "ADR" / f"nexus{CURRENT_VERSION}" / "django"
    django_dir.mkdir(parents=True)
    (django_dir / "manage.py").write_text("dummy content")

    resolved_django_dir = common_utils_module._resolve_validated_django_dir(
        ansys_installation=str(release_root)
    )

    assert resolved_django_dir == django_dir
    assert isinstance(resolved_django_dir, Path)


@pytest.mark.ado_test
def test_resolve_validated_django_dir_for_implicit_release_root(tmp_path, monkeypatch):
    """Validate the Django directory selected through implicit discovery."""
    release_root = tmp_path / f"v{CURRENT_VERSION}"
    django_dir = release_root / "ADR" / f"nexus{CURRENT_VERSION}" / "django"
    django_dir.mkdir(parents=True)
    (django_dir / "manage.py").write_text("dummy content")
    monkeypatch.setenv("PYADR_ANSYS_INSTALLATION", str(release_root))

    resolved_django_dir = common_utils_module._resolve_validated_django_dir()

    assert resolved_django_dir == django_dir


@pytest.mark.ado_test
def test_resolve_validated_django_dir_raises_when_no_install_is_found(tmp_path, monkeypatch):
    """Reject the tolerant resolver's no-install result."""
    for variable in [
        "PYADR_ANSYS_INSTALLATION",
        "CEIDEVROOTDOS",
        *(f"AWP_ROOT{version}" for version in AUTO_DETECT_INSTALL_VERSIONS),
    ]:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)
    monkeypatch.setattr(
        common_utils_module,
        "_default_release_root",
        _missing_default_release_root_factory(tmp_path),
    )

    with pytest.raises(InvalidAnsysPath, match="Could not locate a valid ADR installation"):
        common_utils_module._resolve_validated_django_dir()


@pytest.mark.ado_test
def test_resolve_validated_django_dir_rejects_incomplete_implicit_product_root(
    tmp_path, monkeypatch
):
    """Validate ``manage.py`` even when product-root discovery was implicit."""
    release_root = tmp_path / f"v{CURRENT_VERSION}"
    product_root = release_root / "ADR"
    product_root.mkdir(parents=True)
    missing_manage_py = product_root / f"nexus{CURRENT_VERSION}" / "django" / "manage.py"
    monkeypatch.setenv("PYADR_ANSYS_INSTALLATION", str(release_root))

    with pytest.raises(InvalidAnsysPath) as exc_info:
        common_utils_module._resolve_validated_django_dir()

    assert str(missing_manage_py) in str(exc_info.value)


# ansys_installation provided, but missing required nexus folder structure → raises InvalidAnsysPath.
@pytest.mark.ado_test
def test_get_install_info_invalid_missing_manage(tmp_path):
    """Reject install roots that do not contain the required ``manage.py`` layout."""
    install_dir = tmp_path / f"install_v{CURRENT_VERSION}"
    install_dir.mkdir()
    # Create "ADR" and "CEI" folders but do not create the required nexus folder structure.
    (install_dir / "ADR").mkdir()
    (install_dir / "CEI").mkdir()

    with pytest.raises(InvalidAnsysPath):
        get_install_info(ansys_installation=str(install_dir))


# ansys_installation is None, but PYADR_ANSYS_INSTALLATION is set to a valid installation (ADR layout).
@pytest.mark.ado_test
def test_get_install_info_env_pyadr_valid_adr(tmp_path, monkeypatch):
    """Use ``PYADR_ANSYS_INSTALLATION`` when it points at a valid ``ADR`` tree."""
    env_dir = tmp_path / f"env_install_v{CURRENT_VERSION}"
    env_dir.mkdir()
    # Create a valid ADR structure (new layout) inside the env directory.
    adr_dir = env_dir / "ADR"
    adr_dir.mkdir()
    nexus_dir = adr_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    monkeypatch.setenv("PYADR_ANSYS_INSTALLATION", str(env_dir))
    install, ver = get_install_info()
    # ADR/ is checked first, so it should be selected.
    assert install == str(adr_dir)
    assert ver == CURRENT_VERSION


# ansys_installation is None, but PYADR_ANSYS_INSTALLATION is set to a valid installation (legacy CEI layout).
@pytest.mark.ado_test
def test_get_install_info_env_pyadr_valid_cei(tmp_path, monkeypatch):
    """Use ``PYADR_ANSYS_INSTALLATION`` when it points at a valid ``CEI`` tree."""
    env_dir = tmp_path / f"env_install_v{CURRENT_VERSION}"
    env_dir.mkdir()
    # Create a valid CEI structure (legacy layout) inside the env directory.
    cei_dir = env_dir / "CEI"
    cei_dir.mkdir()
    nexus_dir = cei_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    monkeypatch.setenv("PYADR_ANSYS_INSTALLATION", str(env_dir))
    install, ver = get_install_info()
    # Only CEI/ exists, so it should be selected as fallback.
    assert install == str(cei_dir)
    assert ver == CURRENT_VERSION


# ansys_installation is None and AWP_ROOT{CURRENT_VERSION} with ADR layout.
@pytest.mark.ado_test
def test_get_install_info_env_awp_valid_adr(tmp_path, monkeypatch):
    """Use the matching ``AWP_ROOT###`` environment variable for a valid ``ADR`` tree."""
    awp_var = f"AWP_ROOT{CURRENT_VERSION}"
    awp_dir = tmp_path / f"awp_install_v{CURRENT_VERSION}"
    awp_dir.mkdir()
    # Create a valid ADR structure (new layout).
    adr_dir = awp_dir / "ADR"
    adr_dir.mkdir()
    nexus_dir = adr_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    monkeypatch.setenv(awp_var, str(awp_dir))
    # Ensure PYADR_ANSYS_INSTALLATION is not set.
    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)

    install, ver = get_install_info()
    # ADR/ should be selected.
    assert install == str(adr_dir)
    assert ver == CURRENT_VERSION


# ansys_installation is None and AWP_ROOT{CURRENT_VERSION} with legacy CEI layout.
@pytest.mark.ado_test
def test_get_install_info_env_awp_valid_cei(tmp_path, monkeypatch):
    """Use the matching ``AWP_ROOT###`` environment variable for a valid ``CEI`` tree."""
    awp_var = f"AWP_ROOT{CURRENT_VERSION}"
    awp_dir = tmp_path / f"awp_install_v{CURRENT_VERSION}"
    awp_dir.mkdir()
    # Create a valid CEI structure (legacy layout).
    cei_dir = awp_dir / "CEI"
    cei_dir.mkdir()
    nexus_dir = cei_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    monkeypatch.setenv(awp_var, str(awp_dir))
    # Ensure PYADR_ANSYS_INSTALLATION is not set.
    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)

    install, ver = get_install_info()
    # Only CEI/ exists, so it should be selected as fallback.
    assert install == str(cei_dir)
    assert ver == CURRENT_VERSION


# ansys_installation is None and no valid installation is found.
# We simulate this by forcing all candidate directories to report they are not directories.
@pytest.mark.ado_test
def test_get_install_info_none_no_valid(monkeypatch):
    """Return ``(None, CURRENT_VERSION)`` when no discovery candidate exists."""
    # Remove relevant environment variables.
    for var in ["PYADR_ANSYS_INSTALLATION", f"AWP_ROOT{CURRENT_VERSION}", "CEIDEVROOTDOS"]:
        monkeypatch.delenv(var, raising=False)
    # Override is_dir to always return False.
    monkeypatch.setattr(Path, "is_dir", _path_is_never_dir)

    install, ver = get_install_info()
    # No directory found; installation should be None and version defaults to CURRENT_VERSION.
    assert install is None
    assert ver == CURRENT_VERSION


@pytest.mark.ado_test
def test_get_install_info_implicit_falls_back_to_261_when_default_version_is_unavailable(
    monkeypatch, tmp_path
):
    """Fall back to the older compatible product line when the default bundled line is absent."""
    released_dir = tmp_path / "v261" / "ADR"
    released_dir.mkdir(parents=True)

    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.delenv(f"AWP_ROOT{CURRENT_VERSION}", raising=False)
    monkeypatch.setenv("AWP_ROOT261", str(released_dir.parent))
    monkeypatch.delenv("CEIDEVROOTDOS", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)

    # With no bundled-line install available, the released compatibility
    # fallback should still keep implicit discovery useful.
    install, ver = get_install_info()
    assert install == str(released_dir)
    assert ver == 261


@pytest.mark.ado_test
def test_get_install_info_implicit_prefers_default_version_over_261(monkeypatch, tmp_path):
    """Prefer the bundled default product line when both bundled and compatibility installs exist."""
    compatibility_dir = tmp_path / "v261" / "ADR"
    compatibility_dir.mkdir(parents=True)
    bundled_dir = tmp_path / f"v{CURRENT_VERSION}" / "ADR"
    bundled_dir.mkdir(parents=True)

    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.setenv("AWP_ROOT261", str(compatibility_dir.parent))
    monkeypatch.setenv(f"AWP_ROOT{CURRENT_VERSION}", str(bundled_dir.parent))
    monkeypatch.delenv("AWP_ROOT251", raising=False)
    monkeypatch.delenv("CEIDEVROOTDOS", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)

    # Keep the default constructors aligned with the current bundled-line
    # behavior from ``main`` whenever both installs are present.
    install, ver = get_install_info()
    assert install == str(bundled_dir)
    assert ver == CURRENT_VERSION


@pytest.mark.ado_test
def test_get_install_info_implicit_ignores_unsupported_versions(monkeypatch, tmp_path):
    """Ignore implicit installs that fall outside the supported auto-detect window."""
    supported_versions = {int(version) for version in AUTO_DETECT_INSTALL_VERSIONS}
    # Pick a version outside the configured implicit probe window so the test
    # continues to validate the support contract as releases advance.
    unsupported_version = max(supported_versions) + 10
    unsupported_dir = tmp_path / f"v{unsupported_version}" / "ADR"
    unsupported_dir.mkdir(parents=True)

    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.delenv(f"AWP_ROOT{CURRENT_VERSION}", raising=False)
    for version in AUTO_DETECT_INSTALL_VERSIONS:
        monkeypatch.delenv(f"AWP_ROOT{version}", raising=False)
    monkeypatch.setenv(f"AWP_ROOT{unsupported_version}", str(unsupported_dir.parent))
    monkeypatch.delenv("CEIDEVROOTDOS", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)
    # Redirect default filesystem probes to a non-existent path so a real
    # machine-wide Ansys installation does not interfere with this test.
    monkeypatch.setattr(
        common_utils_module,
        "_default_release_root",
        _missing_default_release_root_factory(tmp_path),
    )

    # When only an unsupported install root is present, implicit discovery
    # must ignore it and fall back to the package default version metadata.
    install, ver = get_install_info()
    assert install is None
    assert ver == int(DEFAULT_ANSYS_INSTALL_VERSION)


@pytest.mark.ado_test
def test_get_install_info_explicit_version_does_not_probe_other_versions(monkeypatch, tmp_path):
    """Honor an explicit install version instead of scanning sibling version roots."""
    target_dir = tmp_path / "v261" / "ADR"
    target_dir.mkdir(parents=True)
    ignored_dir = tmp_path / f"v{CURRENT_VERSION}" / "ADR"
    ignored_dir.mkdir(parents=True)

    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.setenv("AWP_ROOT261", str(target_dir.parent))
    monkeypatch.setenv(f"AWP_ROOT{CURRENT_VERSION}", str(ignored_dir.parent))
    monkeypatch.delenv("CEIDEVROOTDOS", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)

    install, ver = get_install_info(ansys_version=261)
    assert install == str(target_dir)
    assert ver == 261


@pytest.mark.ado_test
def test_get_install_info_explicit_default_version_is_still_supported(monkeypatch, tmp_path):
    """Keep explicit lookup working for the bundled default product line."""
    target_dir = tmp_path / f"v{CURRENT_VERSION}" / "ADR"
    target_dir.mkdir(parents=True)

    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.setenv(f"AWP_ROOT{CURRENT_VERSION}", str(target_dir.parent))
    monkeypatch.delenv("CEIDEVROOTDOS", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "enve", None)

    install, ver = get_install_info(ansys_version=CURRENT_VERSION)
    assert install == str(target_dir)
    assert ver == CURRENT_VERSION


# ansys_installation provided with no version in its path but with a provided ansys_version.
@pytest.mark.ado_test
def test_get_install_info_provided_ansys_version(tmp_path):
    """Use the caller-provided version when the install path itself has no ``v###`` marker."""
    provided_version = 300
    # Create a directory without a version pattern in its name.
    install_dir = tmp_path / "install_no_version"
    install_dir.mkdir()
    # Do not create a CEI folder so that the base directory itself is used.
    # Create the required nexus folder structure using the provided version.
    nexus_dir = install_dir / f"nexus{provided_version}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(
        ansys_installation=str(install_dir), ansys_version=provided_version
    )
    # Expect the base directory is returned and version equals the provided version.
    assert install == str(install_dir)
    assert ver == provided_version


@pytest.mark.ado_test
@pytest.mark.parametrize("falsy_version", [0, False])
def test_get_install_info_falsy_ansys_version_uses_default(tmp_path, falsy_version):
    """Treat falsy explicit versions as missing and fall back to the default install version."""
    install_dir = tmp_path / "install_no_version"
    install_dir.mkdir()
    nexus_dir = install_dir / f"nexus{DEFAULT_ANSYS_INSTALL_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(
        ansys_installation=str(install_dir), ansys_version=falsy_version
    )

    assert install == str(install_dir)
    assert ver == int(DEFAULT_ANSYS_INSTALL_VERSION)


@pytest.mark.ado_test
def test_get_install_info_detects_version_from_install_layout(tmp_path):
    """Infer the install version from a single unambiguous ``nexus###`` layout."""
    install_dir = tmp_path / "install_no_version"
    install_dir.mkdir()
    nexus_dir = install_dir / f"nexus{CURRENT_VERSION}" / "django"
    nexus_dir.mkdir(parents=True)
    (nexus_dir / "manage.py").write_text("dummy content")

    install, ver = get_install_info(ansys_installation=str(install_dir))

    assert install == str(install_dir)
    assert ver == CURRENT_VERSION


@pytest.mark.ado_test
@pytest.mark.parametrize("version_source", ["path", "layout"])
def test_inferred_install_version_precedes_conflicting_requested_version(tmp_path, version_source):
    """Path and layout inference precede the requested-version fallback."""
    if version_source == "path":
        supplied_root = tmp_path / f"v{CURRENT_VERSION}"
        product_root = supplied_root / "ADR"
    else:
        supplied_root = tmp_path / "copied_product"
        product_root = supplied_root

    django_dir = product_root / f"nexus{CURRENT_VERSION}" / "django"
    django_dir.mkdir(parents=True)
    (django_dir / "manage.py").write_text("dummy content")
    conflicting_version = int(AUTO_DETECT_INSTALL_VERSIONS[1])

    install, install_version = get_install_info(
        ansys_installation=str(supplied_root),
        ansys_version=conflicting_version,
    )

    assert install == str(product_root)
    assert install_version == CURRENT_VERSION


@pytest.mark.ado_test
def test_infer_install_version_from_product_root_returns_none_when_ambiguous(tmp_path, caplog):
    """Return ``None`` and log a warning when multiple layout versions are present."""
    product_root = tmp_path / "install_no_version"
    product_root.mkdir()
    expected_versions = [261, CURRENT_VERSION]
    for version in map(str, expected_versions):
        nexus_dir = product_root / f"nexus{version}" / "django"
        nexus_dir.mkdir(parents=True)
        (nexus_dir / "manage.py").write_text("dummy content")

    with caplog.at_level("WARNING"):
        detected_version = common_utils_module._infer_install_version_from_product_root(
            product_root
        )

    assert detected_version is None
    assert "Detected multiple ADR layout versions" in caplog.text
    assert str(sorted(expected_versions)) in caplog.text


# Test the branch for a valid 'enve' candidate.
@pytest.mark.ado_test
def test_get_install_info_with_enve(monkeypatch, tmp_path):
    """Use ``enve.home()`` as a discovery candidate when the module is available."""
    # Create a fake candidate directory for enve.home().
    fake_enve_dir = tmp_path / "fake_enve_home" / "v253"
    fake_enve_dir.mkdir(parents=True)

    # Create a fake enve module with a home() function returning our candidate.
    fake_enve = _make_fake_enve_module(fake_enve_dir)
    monkeypatch.setitem(__import__("sys").modules, "enve", fake_enve)

    # Remove interfering environment variables.
    for var in ["PYADR_ANSYS_INSTALLATION", "CEIDEVROOTDOS", f"AWP_ROOT{CURRENT_VERSION}"]:
        monkeypatch.delenv(var, raising=False)

    # Monkeypatch Path.is_dir so that our fake enve candidate is the only valid directory.
    def fake_is_dir(self):
        """Return ``True`` only for the fake ``enve`` home path."""
        if str(self) == str(fake_enve_dir):
            return True
        return False

    monkeypatch.setattr(Path, "is_dir", fake_is_dir)

    install, ver = get_install_info()
    assert install == str(fake_enve_dir)
    # get_install_version should extract 253 from "v253".
    assert ver == 253


@pytest.mark.ado_test
def test_get_install_info_with_ceidev(monkeypatch, tmp_path):
    """Use ``CEIDEVROOTDOS`` as a fallback discovery candidate when other env vars are absent."""
    # Create a candidate directory for CEIDEVROOTDOS.
    ceidev_dir = tmp_path / "ceidev_install" / f"v{CURRENT_VERSION}"
    ceidev_dir.mkdir(parents=True)

    # Set the environment variable CEIDEVROOTDOS to our candidate.
    monkeypatch.setenv("CEIDEVROOTDOS", str(ceidev_dir))

    # Remove other environment variables that may interfere.
    monkeypatch.delenv("PYADR_ANSYS_INSTALLATION", raising=False)
    monkeypatch.delenv(f"AWP_ROOT{CURRENT_VERSION}", raising=False)

    # Force the import of 'enve' to fail (so its candidate is not added).
    monkeypatch.setitem(__import__("sys").modules, "enve", None)

    def fake_is_dir(self):
        """Return ``True`` only for the fake ``CEIDEVROOTDOS`` path."""
        if str(self) == str(ceidev_dir):
            return True
        # For all other paths (e.g. the common default), return False.
        return False

    monkeypatch.setattr(Path, "is_dir", fake_is_dir)

    install, ver = get_install_info()
    assert install == str(ceidev_dir)
    assert ver == CURRENT_VERSION


@pytest.mark.unit
@pytest.mark.parametrize("guid", ["5c2b1a3e-0000-4000-8000-000000000000", None])
def test_check_template_accepts_guid_written_by_to_json(guid):
    """Template.to_json writes "guid", so loading the file must not warn about it."""
    from unittest.mock import Mock

    from ansys.dynamicreporting.core.common_utils import _check_template

    logger = Mock()
    template_attr = {
        "name": "A",
        "report_type": "Layout:basic",
        "tags": "",
        "item_filter": "",
        "params": {},
        "sort_selection": "",
        "guid": guid,
        "parent": None,
        "children": [],
    }

    _check_template("Template_0", template_attr, logger)

    logger.warning.assert_not_called()


@pytest.mark.unit
def test_check_template_still_warns_about_unknown_keys():
    """Keys that to_json never writes keep producing the extra-keys warning."""
    from unittest.mock import Mock

    from ansys.dynamicreporting.core.common_utils import _check_template

    logger = Mock()
    template_attr = {
        "name": "A",
        "report_type": "Layout:basic",
        "item_filter": "",
        "parent": None,
        "children": [],
        "extra_key": "",
    }

    _check_template("Template_0", template_attr, logger)

    logger.warning.assert_called_once_with(
        "There are some extra keys under 'Template_0': ['extra_key']"
    )


@pytest.mark.ado_test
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
        ("children_not_list", "must be a list"),
        ("missing_parent", "Missing parent"),
        ("parent_mismatch", "does not match"),
        ("root_cycle", "cycle"),
        ("detached_cycle", "cycle"),
        ("label_not_string", "must be a string"),
        ("entry_not_dict", "must be a dictionary"),
        ("filter_not_string", "filter must be a string"),
        ("mapping_not_dict", "Templates must be a dictionary"),
        ("parent_not_string", "'parent' entry under 'Template_3' must be a string or null"),
        ("child_not_string", "Each 'children' entry under 'Template_2' must be a string"),
        ("name_not_string", "'name' entry under 'Template_3' must be a string"),
    ],
)
def test_validate_template_tree_rejects_malformed_files(fault: str, message: str) -> None:
    sample_file = Path(__file__).parent.parent / "test_data" / "sample.json"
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
    elif fault == "children_not_list":
        templates["Template_3"]["children"] = None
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
    elif fault == "label_not_string":
        templates[0] = templates.pop("Template_3")
    elif fault == "entry_not_dict":
        templates["Template_3"] = "not a template"
    elif fault == "filter_not_string":
        templates["Template_3"]["item_filter"] = 5
    elif fault == "mapping_not_dict":
        templates = [templates]
    elif fault == "parent_not_string":
        templates["Template_3"]["parent"] = 5
    elif fault == "child_not_string":
        templates["Template_2"]["children"] = [None]
    elif fault == "name_not_string":
        templates["Template_3"]["name"] = None

    with pytest.raises(JSONImportError, match=message):
        validate_template_tree(templates)
