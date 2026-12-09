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

import importlib
import json
import os
import stat
import sys
import uuid
from pathlib import Path
from random import random as r

import numpy as np
import pytest
from django.core.exceptions import ImproperlyConfigured as DjangoImproperlyConfigured

from ansys.dynamicreporting.core.exceptions import (
    ADRException,
    ImproperlyConfiguredError,
    InvalidPath,
    JSONImportError,
)
from ansys.dynamicreporting.core.serverless import ADR, PDFPageSize


def _enve_modules() -> dict[str, object]:
    """Return the modules associated with optional native ``enve`` loading."""
    return {
        name: module
        for name, module in sys.modules.items()
        if name == "enve" or name == "enve_common" or name.startswith("enve_common.")
    }


@pytest.mark.unit
def test_import_enve_uses_later_candidate_after_import_failure(tmp_path, monkeypatch):
    """A failed native candidate must not prevent a later one from loading."""
    bad_candidate = tmp_path / "bad_candidate"
    bad_package = bad_candidate / "enve_common"
    bad_package.mkdir(parents=True)
    (bad_package / "__init__.py").write_text(
        'import os\nos.environ["CEI_UDILPATH"] = "bad_candidate"\n'
        'raise ImportError("broken native extension")\n'
    )

    good_candidate = tmp_path / "good_candidate"
    good_package = good_candidate / "enve_common"
    good_package.mkdir(parents=True)
    (good_package / "__init__.py").write_text(
        'import os\nos.environ["CEI_UDILPATH"] = __path__[0]\nfrom . import enve\n'
    )
    (good_package / "enve.py").write_text('ORIGIN = "good_candidate"\n')

    original_modules = _enve_modules()
    for name in original_modules:
        sys.modules.pop(name, None)
    monkeypatch.delenv("CEI_UDILPATH", raising=False)
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    importlib.invalidate_caches()

    try:
        assert ADR._import_enve([bad_candidate, good_candidate]) is None
        assert sys.path[0] == str(good_candidate)
        assert str(bad_candidate) not in sys.path
        assert sys.modules["enve_common.enve"].ORIGIN == "good_candidate"
        assert os.environ["CEI_UDILPATH"] == str(good_package)
    finally:
        for name in _enve_modules():
            sys.modules.pop(name, None)
        sys.modules.update(original_modules)
        importlib.invalidate_caches()


@pytest.mark.unit
def test_import_enve_uses_direct_module_fallback(tmp_path, monkeypatch):
    """Older product layouts should load a directly packaged ``enve.py``."""
    candidate = tmp_path / "direct_candidate"
    candidate.mkdir()
    (candidate / "enve.py").write_text('ORIGIN = "direct_candidate"\n')

    original_modules = _enve_modules()
    original_udi_path = os.environ.get("CEI_UDILPATH")
    for name in original_modules:
        sys.modules.pop(name, None)
    monkeypatch.delenv("CEI_UDILPATH", raising=False)
    monkeypatch.setattr(sys, "path", [str(tmp_path)])
    importlib.invalidate_caches()

    try:
        assert ADR._import_enve([candidate]) is None
        assert sys.path[0] == str(candidate)
        assert sys.modules["enve"].ORIGIN == "direct_candidate"
    finally:
        for name in _enve_modules():
            sys.modules.pop(name, None)
        sys.modules.update(original_modules)
        if original_udi_path is None:
            os.environ.pop("CEI_UDILPATH", None)
        else:
            os.environ["CEI_UDILPATH"] = original_udi_path
        importlib.invalidate_caches()


@pytest.mark.unit
def test_import_enve_restores_state_when_every_candidate_fails(tmp_path, monkeypatch):
    """A failed native candidate must not leave its package state behind."""
    from types import ModuleType

    bad_candidate = tmp_path / "bad_candidate"
    bad_package = bad_candidate / "enve_common"
    bad_package.mkdir(parents=True)
    (bad_package / "__init__.py").write_text(
        'import os\nos.environ["CEI_UDILPATH"] = "bad_candidate"\n'
        'raise ImportError("broken native extension")\n'
    )

    original_modules = _enve_modules()
    original_udi_path = os.environ.get("CEI_UDILPATH")
    for name in original_modules:
        sys.modules.pop(name, None)
    sentinel_common = ModuleType("enve_common")
    sentinel_enve = ModuleType("enve_common.enve")
    sys.modules["enve_common"] = sentinel_common
    sys.modules["enve_common.enve"] = sentinel_enve
    os.environ["CEI_UDILPATH"] = "pre-existing-udi-path"
    isolated_path = [str(tmp_path)]
    monkeypatch.setattr(sys, "path", isolated_path)
    importlib.invalidate_caches()

    try:
        error = ADR._import_enve([bad_candidate])

        assert isinstance(error, ImportError)
        assert sys.path == isolated_path
        assert sys.modules["enve_common"] is sentinel_common
        assert sys.modules["enve_common.enve"] is sentinel_enve
        assert os.environ["CEI_UDILPATH"] == "pre-existing-udi-path"
    finally:
        for name in _enve_modules():
            sys.modules.pop(name, None)
        sys.modules.update(original_modules)
        if original_udi_path is None:
            os.environ.pop("CEI_UDILPATH", None)
        else:
            os.environ["CEI_UDILPATH"] = original_udi_path
        importlib.invalidate_caches()


@pytest.mark.unit
def test_import_enve_reports_missing_module_without_candidates(tmp_path, monkeypatch):
    """Missing ``enve`` must be reported even when no product path is available."""
    original_modules = _enve_modules()
    for name in original_modules:
        sys.modules.pop(name, None)
    monkeypatch.setattr(sys, "path", [str(tmp_path)])

    try:
        assert isinstance(ADR._import_enve([]), ImportError)
    finally:
        for name in _enve_modules():
            sys.modules.pop(name, None)
        sys.modules.update(original_modules)


@pytest.mark.unit
def test_get_embedded_python_version_stops_after_first_valid_runtime(monkeypatch):
    """Embedded Python runtime discovery should use only one product runtime."""
    from types import SimpleNamespace

    import ansys.dynamicreporting.core.serverless.adr as adr_module

    class ProductRoot:
        def __truediv__(self, _):
            return self

        def glob(self, pattern):
            assert pattern == "[Pp]ython-*"
            yield SimpleNamespace(name="Python-not-a-version", is_dir=lambda: True)
            yield SimpleNamespace(name="Python-3.12.11", is_dir=lambda: True)
            pytest.fail("Runtime discovery should stop after the first valid runtime.")

    monkeypatch.setattr(adr_module.platform, "system", lambda: "Windows")

    assert ADR._get_embedded_python_version(ProductRoot(), 261) == (3, 12)


@pytest.mark.unit
def test_get_embedded_python_version_returns_none_without_valid_runtime(tmp_path, monkeypatch):
    """Embedded Python runtime discovery returns ``None`` when no runtime is usable."""
    import ansys.dynamicreporting.core.serverless.adr as adr_module

    product_root = tmp_path / "CEI"
    runtime_directory = product_root / "apex261" / "machines" / "win64"
    (runtime_directory / "Python-not-a-version").mkdir(parents=True)

    monkeypatch.setattr(adr_module.platform, "system", lambda: "Windows")

    assert ADR._get_embedded_python_version(product_root, 261) is None


@pytest.mark.unit
def test_get_embedded_python_version_returns_none_when_runtime_glob_fails(monkeypatch):
    """Runtime discovery should tolerate an error while iterating product paths."""
    from types import SimpleNamespace

    import ansys.dynamicreporting.core.serverless.adr as adr_module

    class ProductRoot:
        def __truediv__(self, _):
            return self

        def glob(self, pattern):
            assert pattern == "[Pp]ython-*"
            yield SimpleNamespace(name="Python-not-a-version", is_dir=lambda: True)
            raise OSError("runtime directory disappeared")

    monkeypatch.setattr(adr_module.platform, "system", lambda: "Windows")

    assert ADR._get_embedded_python_version(ProductRoot(), 261) is None


@pytest.mark.unit
def test_warn_for_embedded_python_mismatch_before_animation_import(tmp_path, monkeypatch):
    """A Python mismatch should warn even before an animation is rendered."""
    from unittest.mock import Mock

    import ansys.dynamicreporting.core.serverless.adr as adr_module

    active_python_version = (sys.version_info.major, sys.version_info.minor)
    embedded_python_version = (active_python_version[0], active_python_version[1] + 1)
    product_root = tmp_path / "CEI"
    (
        product_root
        / "apex261"
        / "machines"
        / "win64"
        / f"Python-{embedded_python_version[0]}.{embedded_python_version[1]}.0"
    ).mkdir(parents=True)

    adr = object.__new__(ADR)
    adr._ansys_installation = product_root
    adr._ansys_version = 261
    adr._logger = Mock()
    monkeypatch.setattr(adr_module.platform, "system", lambda: "Windows")

    with pytest.warns(UserWarning, match="Serverless ADR is running on Python") as warning_info:
        adr._warn_for_embedded_python_mismatch()

    assert adr._embedded_python_version == embedded_python_version
    warning_message = str(warning_info[0].message)
    adr._logger.warning.assert_called_once_with(warning_message)
    assert f"Python {active_python_version[0]}.{active_python_version[1]}" in warning_message
    assert f"Python {embedded_python_version[0]}.{embedded_python_version[1]}" in warning_message
    assert "animation" not in warning_message.lower()


@pytest.mark.unit
@pytest.mark.parametrize(
    "embedded_python_version",
    [(3, 12), None],
    ids=["compatible_runtime", "missing_runtime"],
)
def test_embedded_python_mismatch_message_skips_non_mismatch(embedded_python_version):
    """Compatible or unavailable runtimes do not produce a warning message."""
    assert ADR._get_embedded_python_mismatch_message(embedded_python_version, (3, 12)) is None


@pytest.mark.unit
def test_render_report_does_not_preflight_animation_availability(monkeypatch):
    """Rendering does not query report items before template rendering."""
    import ansys.dynamicreporting.core.serverless.adr as adr_module

    class SuccessfulTemplate:
        """Template stand-in for a report that renders successfully."""

        def render(self, **kwargs):
            return "report rendered"

    adr = object.__new__(ADR)
    adr._request = None
    monkeypatch.setattr(
        adr_module.Item,
        "find",
        lambda *args, **kwargs: pytest.fail("Rendering should not preflight report items."),
    )
    monkeypatch.setattr(adr_module.Template, "get", lambda *args, **kwargs: SuccessfulTemplate())

    assert adr.render_report(name="StaticReport") == "report rendered"


@pytest.mark.ado_test
def test_create_no_setup():
    from ansys.dynamicreporting.core.serverless import Session

    with pytest.raises(RuntimeError):
        Session.create()


@pytest.mark.ado_test
def test_get_instance_error():
    with pytest.raises(RuntimeError):
        ADR.get_instance()


@pytest.mark.ado_test
def test_get_instance_no_setup():
    from ansys.dynamicreporting.core.constants import DOCKER_DEV_REPO_URL

    adr = ADR(  # noqa: F841
        ansys_installation="docker",
        docker_image=DOCKER_DEV_REPO_URL,
        media_url="/media1/",
        static_url="/static2/",
        in_memory=True,
    )
    assert ADR.get_instance() is adr


@pytest.mark.ado_test
def test_ensure_setup_error_no_setup():
    from ansys.dynamicreporting.core.constants import DOCKER_DEV_REPO_URL

    adr = ADR(  # noqa: F841
        ansys_installation="docker",
        docker_image=DOCKER_DEV_REPO_URL,
        media_url="/media1/",
        static_url="/static2/",
        in_memory=True,
    )

    with pytest.raises(RuntimeError):
        ADR.ensure_setup()


@pytest.mark.ado_test
def test_get_database_config_before_setup():
    assert ADR.get_database_config() is None


@pytest.mark.ado_test
def test_get_database_config_before_setup_raise():
    with pytest.raises(ImproperlyConfiguredError) as exc_info:
        ADR.get_database_config(raise_exception=True)

    assert isinstance(exc_info.value.__cause__, DjangoImproperlyConfigured)


@pytest.mark.ado_test
def test_is_setup_before_setup():
    assert not ADR.get_instance().is_setup


@pytest.mark.unit
def test_get_counts_use_database_level_queries(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from ansys.dynamicreporting.core.serverless import Item, Template

    item_manager = Mock()
    item_manager.count.return_value = 12
    template_manager = Mock()
    template_manager.filter.return_value.count.return_value = 4
    monkeypatch.setitem(
        Item._model_cls_registry,
        "Item",
        SimpleNamespace(objects=item_manager),
    )
    monkeypatch.setitem(
        Template._model_cls_registry,
        "Template",
        SimpleNamespace(objects=template_manager),
    )

    assert ADR.get_item_count() == 12
    assert ADR.get_report_count() == 4
    item_manager.count.assert_called_once_with()
    template_manager.filter.assert_called_once_with(parent=None)


@pytest.mark.unit
def test_close_restores_runtime_compatibility_callback(monkeypatch):
    from unittest.mock import Mock

    import ansys.dynamicreporting.core.serverless.adr as adr_module

    restore_calls: list[str] = []
    adr = object.__new__(ADR)
    adr._tmp_dirs = []
    adr._logger = Mock()
    adr._runtime_compat_restore = lambda: restore_calls.append("restored")
    monkeypatch.setattr(adr_module.connections, "close_all", lambda: None)

    adr.close()

    assert restore_calls == ["restored"]
    assert adr._runtime_compat_restore is None


@pytest.mark.ado_test
def test_get_instance(adr_serverless):
    assert ADR.get_instance() is adr_serverless


@pytest.mark.ado_test
def test_is_setup_after_setup(adr_serverless):
    assert adr_serverless.is_setup


@pytest.mark.ado_test
def test_has_static_files(adr_serverless):
    static_dir = adr_serverless.static_directory
    assert (Path(static_dir) / "admin" / "css" / "base.css").exists()


@pytest.mark.ado_test
def test_get_database_config_after_setup(adr_serverless):
    assert "default" in adr_serverless.get_database_config()


@pytest.mark.ado_test
def test_setup_after_setup(adr_serverless):
    with pytest.raises(RuntimeError):
        adr_serverless.setup(collect_static=True)


@pytest.mark.ado_test
def test_get_instance_session():
    from ansys.dynamicreporting.core.serverless import Session

    adr = ADR.get_instance()
    assert adr.session is not None and isinstance(adr.session, Session) and adr.session_guid


@pytest.mark.ado_test
def test_get_instance_dataset():
    from ansys.dynamicreporting.core.serverless import Dataset

    adr = ADR.get_instance()
    assert adr.dataset is not None and isinstance(adr.dataset, Dataset) and adr.dataset.guid


@pytest.mark.ado_test
def test_init_twice(adr_serverless):
    # return the same instance
    from ansys.dynamicreporting.core.constants import DOCKER_DEV_REPO_URL

    adr = ADR(
        ansys_installation="docker",
        docker_image=DOCKER_DEV_REPO_URL,
        db_directory=adr_serverless.db_directory,
        static_directory=adr_serverless.static_directory,
        media_url="/media1/",
        static_url="/static2/",
    )
    assert adr is adr_serverless


@pytest.mark.ado_test
def test_set_default_session(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Session

    session = Session.create(application="serverless test default sesh", tags="dp=dp227")
    adr_serverless.set_default_session(session)
    assert adr_serverless.session_guid == session.guid


@pytest.mark.ado_test
def test_set_default_session_no_session(adr_serverless):
    with pytest.raises(TypeError, match="Must be an instance of type 'Session'"):
        adr_serverless.set_default_session(None)


@pytest.mark.ado_test
def test_set_default_dataset(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Dataset

    dataset = Dataset.create(filename="serverless test default dataset", tags="dp=dp227")
    adr_serverless.set_default_dataset(dataset)
    assert adr_serverless.dataset.guid == dataset.guid


@pytest.mark.ado_test
def test_set_default_dataset_no_dataset(adr_serverless):
    with pytest.raises(TypeError, match="Must be an instance of type 'Dataset'"):
        adr_serverless.set_default_dataset(None)


@pytest.mark.ado_test
def get_static_url(adr_serverless):
    assert adr_serverless.static_url == "/static/"


@pytest.mark.ado_test
def get_media_url(adr_serverless):
    assert adr_serverless.media_url == "/media/"


@pytest.mark.ado_test
def test_create_html(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    # HTML item
    item_html = (
        "<h1>Heading 1</h1>"
        "<h2>Heading 2</h2>"
        "<h3>Heading 3</h3>"
        "<h4>Heading 4</h4>"
        "<h5>Heading 5</h5>"
        "Two breaks below"
        "<br><br />"
        "<h6>Heading 6 (& one break below)</h6>"
        "<br>"
        "The end"
    )
    intro_html = adr_serverless.create_item(
        HTML,
        name="intro_html",
        content=item_html,
        source="sls-test",
    )
    assert HTML.get(name="intro_html").guid == intro_html.guid


@pytest.mark.ado_test
def test_create_item_type_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Template

    with pytest.raises(TypeError, match="Template is not a subclass of Item"):
        adr_serverless.create_item(Template, name="intro_html", content="lololol")


@pytest.mark.ado_test
def test_create_item_kwarg_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    with pytest.raises(TypeError, match="got an unexpected keyword argument 'foo'"):
        adr_serverless.create_item(
            HTML,
            name="intro_html",
            content="<h1>Heading 1</h1>",
            foo="bar",
        )


@pytest.mark.ado_test
def test_create_item_empty_kwarg_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.create_item(HTML)


@pytest.mark.ado_test
def test_get_item_count(adr_serverless):
    from ansys.dynamicreporting.core.serverless import String

    initial_count = adr_serverless.get_item_count()
    item = adr_serverless.create_item(
        String,
        name=f"test_get_item_count_{uuid.uuid4()}",
        content="Count this item.",
    )

    try:
        assert adr_serverless.get_item_count() == initial_count + 1
    finally:
        item.delete()


@pytest.mark.ado_test
def test_edit_html(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    adr_serverless.create_item(
        HTML,
        name="test_edit_html",
        content="<h1>Heading 1</h1>",
    )
    intro_html = HTML.get(name="test_edit_html")
    intro_html.content = "<h2>Heading 2</h2><br>"
    intro_html.save()

    assert "h1" not in HTML.get(guid=intro_html.guid).content


@pytest.mark.ado_test
def test_create_html_bad_content(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    with pytest.raises(ValueError):  # must be valid HTML
        adr_serverless.create_item(HTML, name="empty_html", content="lololol")


@pytest.mark.ado_test
def test_create_string(adr_serverless):
    from ansys.dynamicreporting.core.serverless import String

    # string
    item_text = "This section describes the settings for the simulation: initial conditions, solver settings, and such."
    intro_text = adr_serverless.create_item(
        String,
        name="intro_text",
        content=item_text,
        tags="dp=dp227 section=intro",
        source="sls-test",
    )

    assert String.get(name="intro_text").guid == intro_text.guid


@pytest.mark.ado_test
def test_create_anim(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Animation

    # anim
    anim = adr_serverless.create_item(
        Animation,
        name="intro_anim",
        content=str(Path(__file__).parent / "test_data" / "movie.mp4"),
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    assert Animation.get(name="intro_anim").guid == anim.guid


@pytest.mark.ado_test
def test_create_anim_no_file(adr_serverless):  # file does not exist
    from ansys.dynamicreporting.core.serverless import Animation

    with pytest.raises(ValueError):
        adr_serverless.create_item(
            Animation,
            name="bad_anim",
            content=str(Path(__file__).parent / "test_data" / "lolol.mp4"),
        )


@pytest.mark.ado_test
def test_create_anim_bad_format(adr_serverless):  # file is not a video
    from ansys.dynamicreporting.core.serverless import Animation

    with pytest.raises(ValueError):
        adr_serverless.create_item(
            Animation,
            name="bad_anim",
            content=str(Path(__file__).parent / "test_data" / "scene.avz"),
        )


@pytest.mark.ado_test
def test_create_file(adr_serverless):
    from ansys.dynamicreporting.core.serverless import File

    # file
    file = adr_serverless.create_item(
        File,
        name="intro_file",
        content=str(Path(__file__).parent / "test_data" / "input.pptx"),
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    assert File.get(name="intro_file").guid == file.guid


@pytest.mark.ado_test
def test_create_file_csf(adr_serverless):
    from ansys.dynamicreporting.core.serverless import File

    # csf
    intro_csf = adr_serverless.create_item(
        File,
        name="intro_csf",
        content=str(Path(__file__).parent / "test_data" / "scene1.csf"),
        tags="dp=dp227 section=data",
        source="sls-test",
        sequence=1,
    )

    assert File.get(name="intro_csf").guid == intro_csf.guid


@pytest.mark.ado_test
def test_create_image(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Image

    # image
    intro_image = adr_serverless.create_item(
        Image,
        name="intro_image",
        content=str(Path(__file__).parent / "test_data" / "nexus_logo.png"),
        tags="dp=dp227 section=data",
        source="sls-test",
    )

    assert Image.get(name="intro_image").guid == intro_image.guid


@pytest.mark.ado_test
def test_create_enhanced_image(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Image

    # enhanced image
    intro_enhanced_image = adr_serverless.create_item(
        Image,
        name="intro_enhanced_image",
        content=str(Path(__file__).parent / "test_data" / "case.tif"),
        tags="dp=dp227 section=data",
        source="sls-test",
    )

    assert Image.get(name="intro_enhanced_image").guid == intro_enhanced_image.guid


@pytest.mark.ado_test
def test_create_scene(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Scene

    # scene
    scene = adr_serverless.create_item(
        Scene,
        name="intro_scene",
        content=str(Path(__file__).parent / "test_data" / "scene.avz"),
        session=adr_serverless.session,  # random test
        dataset=adr_serverless.dataset,
        tags="dp=dp227 section=data",
        source="sls-test",
    )

    assert Scene.get(name="intro_scene").guid == scene.guid


@pytest.mark.ado_test
def test_create_table(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Table

    # table
    ics = []
    ips = []
    zet = []
    for i in range(30):
        ics.append(i / 5.0)
        ips.append(np.sin((i + 6 * 0) * np.pi / 10.0) + r() * 0.1)
        zet.append(np.cos((i + 6 * 0) * np.pi / 10.0) + r() * 0.1)

    intro_table = adr_serverless.create_item(
        Table,
        name="intro_table",
        content=np.array([ics, ips, zet], dtype="|S20"),
        tags="dp=0 type=hex8",
        source="sls-test",
    )

    intro_table.labels_row = ["X", "Sin", "Cos"]
    intro_table.set_tags("dp=dp227 section=data")
    intro_table.plot = "line"
    intro_table.xaxis = "X"
    intro_table.yaxis = ["Sin", "Cos"]
    intro_table.xaxis_format = "floatdot0"
    intro_table.yaxis_format = "floatdot1"
    intro_table.ytitle = "Values"
    intro_table.xtitle = "X"

    intro_table.save()

    assert Table.get(name="intro_table").guid == intro_table.guid


@pytest.mark.ado_test
def test_create_tree(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Tree

    # tree
    tree_content = [
        {"key": "root", "name": "Solver", "value": "My Solver"},
        {"key": "root", "name": "Number cells", "value": 10e6},
        {"key": "root", "name": "Mesh Size", "value": "1.0 mm^3"},
        {"key": "root", "name": "Mesh Type", "value": "Hex8"},
    ]
    # alternative way of creation
    tree = adr_serverless.create_item(
        Tree,
        name="intro_tree",
        content=tree_content,
        tags="dp=dp227 section=data",
        session=adr_serverless.session,
        dataset=adr_serverless.dataset,
        source="sls-test",
    )

    assert Tree.get(name="intro_tree").guid == tree.guid


@pytest.mark.parametrize(
    "backup_kwargs",
    [
        {"compress": True},
        {"ignore_primary_keys": True},
    ],
)
@pytest.mark.ado_test
def test_backup_success(adr_serverless, tmp_path, backup_kwargs):
    adr_serverless.backup_database(output_directory=str(tmp_path), **backup_kwargs)
    json_files = list(tmp_path.glob("*.gz" if "compress" in backup_kwargs else "*.json"))
    assert any(f.name.startswith("backup_") for f in json_files)


@pytest.mark.ado_test
def test_backup_in_memory_disallowed(adr_serverless, tmp_path, monkeypatch):
    monkeypatch.setattr(adr_serverless, "_in_memory", True)
    with pytest.raises(ADRException, match="Backup is not available in in-memory mode."):
        adr_serverless.backup_database(output_directory=str(tmp_path))


@pytest.mark.ado_test
def test_backup_invalid_output_directory(adr_serverless, tmp_path):
    # test path object and file at the same time
    random_file = tmp_path / "not_created_yet.txt"
    random_file.touch(exist_ok=True)
    with pytest.raises(InvalidPath, match="not a valid directory"):
        adr_serverless.backup_database(output_directory=random_file)


@pytest.mark.ado_test
def test_backup_invalid_database(adr_serverless, tmp_path):
    with pytest.raises(ADRException, match="must be configured first"):
        adr_serverless.backup_database(output_directory=tmp_path, database="not_a_database")


@pytest.mark.ado_test
def test_restore_invalid_database(adr_serverless, tmp_path):
    with pytest.raises(ADRException, match="must be configured first"):
        base_dir = Path(__file__).parent / "test_data"
        adr_serverless.restore_database(str(base_dir / "restoreme.json"), database="not_a_database")


@pytest.mark.ado_test
def test_restore_invalid_file_path(adr_serverless, tmp_path):
    with pytest.raises(InvalidPath, match="not a valid file"):
        adr_serverless.restore_database(tmp_path)


@pytest.mark.ado_test
def test_restore_backup_success(adr_serverless):
    base_dir = Path(__file__).parent / "test_data"
    # should restore without error
    adr_serverless.restore_database(str(base_dir / "restoreme.json"))


@pytest.mark.ado_test
def test_backup_django_command_failure(adr_serverless, tmp_path, monkeypatch):
    from ansys.dynamicreporting.core.serverless import adr as adr_module

    def fake_call_command(*args, **kwargs):
        raise Exception("backup error")

    monkeypatch.setattr(adr_module, "call_command", fake_call_command)
    with pytest.raises(ADRException):
        adr_serverless.backup_database(output_directory=str(tmp_path))


@pytest.mark.ado_test
def test_restore_django_command_failure(adr_serverless, tmp_path, monkeypatch):
    from ansys.dynamicreporting.core.serverless import adr as adr_module

    def fake_call_command(*args, **kwargs):
        raise Exception("restore error")

    monkeypatch.setattr(adr_module, "call_command", fake_call_command)
    with pytest.raises(ADRException):
        json_file = tmp_path / "bad.json"
        json_file.write_text('[{"invalid": "bad"}]')
        adr_serverless.restore_database(str(json_file))


@pytest.mark.ado_test
def test_get_ansys_installation(adr_serverless):
    assert adr_serverless.ansys_installation is not None and isinstance(
        adr_serverless.ansys_installation, str
    )


@pytest.mark.ado_test
def test_get_ansys_version(adr_serverless):
    assert adr_serverless.ansys_version is not None and isinstance(
        adr_serverless.ansys_version, int
    )


@pytest.mark.ado_test
def test_get_media_directory(adr_serverless):
    assert adr_serverless.media_directory is not None and isinstance(
        adr_serverless.media_directory, str
    )


@pytest.mark.ado_test
def test_create_demo_report(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr_serverless.create_template(
        BasicLayout, name="Serverless Simulation Report", parent=None, tags="dp=dp227"
    )
    top_parent.params = '{"HTML": "<h1>Serverless Simulation Report</h1>"}'
    top_parent.set_filter("A|i_tags|cont|dp=dp227;")
    top_parent.save()

    from ansys.dynamicreporting.core.serverless import TOCLayout

    toc_layout = adr_serverless.create_template(
        TOCLayout, name="TOC", parent=top_parent, tags="dp=dp227"
    )
    toc_layout.params = '{"TOCitems": 1, "HTML": "<h2>Table of Content</h2>"}'
    toc_layout.set_filter("A|i_name|eq|__NonexistentName__;")
    toc_layout.save()

    from ansys.dynamicreporting.core.serverless import PanelLayout

    intro_panel = adr_serverless.create_template(
        PanelLayout, name="Introduction", parent=top_parent, tags="dp=dp227"
    )
    intro_panel.params = '{"HTML": "<h2>Introduction</h2>", "properties": {"TOCItem": "1"}}'
    intro_panel.set_filter("A|i_tags|cont|section=intro;")
    intro_panel.save()

    from ansys.dynamicreporting.core.serverless import PanelLayout

    # alternate way of creation
    results_panel = PanelLayout.create(name="Results", parent=top_parent, tags="dp=dp227")
    results_panel.params = (
        '{"HTML": "<h2>Results</h2>\\nYour simulation results.", "properties": {"TOCItem": "1"}}'
    )
    results_panel.set_filter("A|i_tags|cont|section=data;")
    results_panel.save()
    # create_template() does this for you
    top_parent.children.append(results_panel)
    top_parent.save()

    from ansys.dynamicreporting.core.serverless import Template

    test_parent = Template.get(name="Serverless Simulation Report")
    assert test_parent.guid == top_parent.guid
    for child in test_parent.children:
        assert child.guid in top_parent.children_order


@pytest.mark.ado_test
def test_create_template_toc(adr_serverless):
    from ansys.dynamicreporting.core.serverless import TOCLayout

    toc_layout = adr_serverless.create_template(
        TOCLayout, name="test_create_template_toc", parent=None
    )
    toc_layout.set_filter("A|i_name|eq|__NonexistentName__;")
    toc_layout.save()

    assert TOCLayout.get(guid=toc_layout.guid).guid == toc_layout.guid


@pytest.mark.ado_test
def test_create_template_type_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import File

    with pytest.raises(TypeError, match="File is not a subclass of Template"):
        adr_serverless.create_template(File, name="test_create_template_toc", parent=None)


@pytest.mark.ado_test
def test_create_template_kwarg_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import TOCLayout

    with pytest.raises(TypeError, match="got an unexpected keyword argument 'foo'"):
        adr_serverless.create_template(
            TOCLayout,
            name="test_create_template_toc",
            parent=None,
            foo="bar",
        )


@pytest.mark.ado_test
def test_create_template_kwarg_empty_failure(adr_serverless):
    from ansys.dynamicreporting.core.serverless import TOCLayout

    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.create_template(TOCLayout)


@pytest.mark.ado_test
def test_get_report_count_counts_only_top_level_templates(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout, PanelLayout

    initial_count = adr_serverless.get_report_count()
    report = adr_serverless.create_template(
        BasicLayout,
        name=f"test_get_report_count_{uuid.uuid4()}",
        parent=None,
    )
    child = adr_serverless.create_template(
        PanelLayout,
        name=f"test_get_report_count_child_{uuid.uuid4()}",
        parent=report,
    )

    try:
        assert adr_serverless.get_report_count() == initial_count + 1
    finally:
        child.delete()
        report.delete()


@pytest.mark.ado_test
def test_get_report_basic(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr_serverless.create_template(BasicLayout, name="test_get_report", parent=None)
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()

    report = adr_serverless.get_report(guid=top_parent.guid)
    assert report.guid == top_parent.guid


@pytest.mark.ado_test
def test_get_report_empty_kwarg_failure(adr_serverless):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.get_report()


@pytest.mark.ado_test
def test_get_report_invalid_guid(adr_serverless):
    with pytest.raises(ADRException, match="Report not found"):
        adr_serverless.get_report(guid=str(uuid.uuid4()))


@pytest.mark.ado_test
def test_get_reports(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr_serverless.create_template(BasicLayout, name="test_get_reports", parent=None)
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()

    reports = adr_serverless.get_reports()
    assert len(reports) > 0


@pytest.mark.ado_test
def test_get_reports_w_fields(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr_serverless.create_template(
        BasicLayout, name="test_get_reports_w_fields", parent=None
    )
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()

    reports = adr_serverless.get_reports(fields=["guid", "name"])
    assert len(reports) > 0
    assert all(
        [
            isinstance(uuid.UUID(report[0]), uuid.UUID) and isinstance(report[1], str)
            for report in reports
        ]
    )


@pytest.mark.ado_test
def test_get_list_reports(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout, TOCLayout

    top_parent = adr_serverless.create_template(
        BasicLayout, name="test_get_list_reports", parent=None
    )
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()

    toc_layout = adr_serverless.create_template(
        TOCLayout, name="test_get_list_reports_toc", parent=top_parent
    )
    toc_layout.set_filter("A|i_name|eq|__NonexistentName__;")
    toc_layout.save()

    reports = adr_serverless.get_list_reports()
    assert len(reports) > 0


@pytest.mark.ado_test
def test_get_list_reports_w_r_type(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    top_parent = adr_serverless.create_template(
        BasicLayout, name="test_get_list_reports_w_r_type", parent=None
    )
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()
    reports = adr_serverless.get_list_reports(r_type="name")
    assert len(reports) > 0
    assert all([isinstance(name, str) for name in reports])


@pytest.mark.ado_test
def test_get_list_reports_w_r_type_reports(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout, Template

    top_parent = adr_serverless.create_template(
        BasicLayout, name="test_get_list_reports_w_r_type_reports", parent=None
    )
    top_parent.set_filter("A|i_name|eq|__NonexistentName__;")
    top_parent.save()
    reports = adr_serverless.get_list_reports(r_type=None)
    assert len(reports) > 0
    assert all([isinstance(rep, Template) for rep in reports])


@pytest.mark.ado_test
def test_get_list_reports_wrong_type(adr_serverless):
    with pytest.raises(ADRException, match="r_type must be one of"):
        adr_serverless.get_list_reports(r_type="wrong_type")


@pytest.mark.ado_test
def test_query_items(adr_serverless):
    from ansys.dynamicreporting.core.serverless import File, Item

    # file
    adr_serverless.create_item(
        File,
        name="query_test_file",
        content=str(Path(__file__).parent / "test_data" / "input.pptx"),
    )

    objs = adr_serverless.query(query_type=File, query="A|i_name|cont|query_test_file;")
    objs2 = adr_serverless.query(
        query_type=Item, query="A|i_type|cont|file;A|i_name|cont|query_test_file;"
    )
    assert len(objs) == 1 and len(objs2) == 1


@pytest.mark.ado_test
def test_query_items_wrong_type(adr_serverless):
    from ansys.dynamicreporting.core.serverless import ADR

    with pytest.raises(TypeError, match="is not a type of"):
        adr_serverless.query(query_type=ADR, query="A|i_name|cont|query_test_file;")


@pytest.mark.ado_test
def test_query_templates(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Template, TOCLayout

    toc_layout = adr_serverless.create_template(TOCLayout, name="test_query_templates")
    toc_layout.set_filter("A|i_name|eq|__NonexistentName__;")
    toc_layout.save()

    temps = adr_serverless.query(query_type=TOCLayout, query="A|t_name|eq|test_query_templates;")
    temps2 = adr_serverless.query(
        query_type=Template, query="A|t_types|cont|Layout:toc;A|t_name|eq|test_query_templates;"
    )

    assert len(temps) == 1 and len(temps2) == 1


@pytest.mark.ado_test
def test_query_no_templates(adr_serverless):
    from ansys.dynamicreporting.core.serverless import PPTXLayout, Template

    temps = adr_serverless.query(query_type=PPTXLayout, query="A|t_name|eq|pptx-select;")
    temps2 = adr_serverless.query(
        query_type=Template, query="A|t_types|cont|Layout:pptx;A|t_name|eq|pptx-select;"
    )

    assert not temps and not temps2


@pytest.mark.ado_test
def test_create_objects(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML, String

    kwargs = {
        "session": adr_serverless.session,
        "dataset": adr_serverless.dataset,
    }
    objs = [
        HTML(name="test_create_objects_html", content="<h1>Heading 1</h1>", **kwargs),
        String(name="test_create_objects_string", content="This is a test string.", **kwargs),
    ]
    count = adr_serverless.create_objects(objs)
    assert count == 2, "No objects created"


@pytest.mark.ado_test
def test_create_objects_non_iter(adr_serverless):
    from ansys.dynamicreporting.core.serverless import HTML

    kwargs = {
        "session": adr_serverless.session,
        "dataset": adr_serverless.dataset,
    }
    obj = HTML(name="test_create_objects_html", content="<h1>Heading 1</h1>", **kwargs)
    with pytest.raises(ADRException, match="objects must be an iterable"):
        adr_serverless.create_objects(obj)


@pytest.mark.ado_test
def test_delete_items(adr_serverless):
    from ansys.dynamicreporting.core.serverless import File, Item

    # file
    adr_serverless.create_item(
        File,
        name="test_delete_items",
        content=str(Path(__file__).parent / "test_data" / "input.pptx"),
        tags="test_delete_items",
    )

    del_items = adr_serverless.query(query_type=Item, query="A|i_tags|cont|test_delete_items;")
    count = del_items.delete()
    assert count == 1, "No items deleted"


@pytest.mark.ado_test
def test_delete_sessions(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Session

    _ = Session.create(application="test_delete_sessions", tags="test_delete_sessions;")
    del_sesh = adr_serverless.query(query_type=Session, query="A|s_tags|cont|test_delete_sessions;")
    count = del_sesh.delete()
    assert count == 1, "No sessions deleted"


@pytest.mark.ado_test
def test_delete_datasets(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Dataset

    _ = Dataset.create(filename="test_delete_datasets", tags="test_delete_datasets;")
    del_dataset = adr_serverless.query(
        query_type=Dataset, query="A|d_tags|cont|test_delete_datasets"
    )
    count = del_dataset.delete()
    assert count == 1, "No datasets deleted"


@pytest.mark.ado_test
def test_delete_templates(adr_serverless):
    from ansys.dynamicreporting.core.serverless import TOCLayout

    _ = adr_serverless.create_template(TOCLayout, name="test_delete_templates")
    temps = adr_serverless.query(query_type=TOCLayout, query="A|t_name|eq|test_delete_templates;")
    count = temps.delete()
    assert count == 1, "No templates deleted"


@pytest.mark.ado_test
def test_render_report(monkeypatch, adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless import template as template_module

    # Create a dummy template so that Template.get() can find it.
    dummy_template = adr_serverless.create_template(
        BasicLayout, name="TestReport", parent=None, tags="dp=dp227"
    )
    dummy_template.set_params({"HTML": "<h1>Test Report</h1>"})
    dummy_template.save()

    # Patch django.template.loader.render_to_string to return a fixed string.
    def fake_render_to_string(template_name, context, request):
        # Check that the expected template file is requested.
        assert template_name == "reports/report_display_simple.html"
        # Instead of an exact match, check for a few essential keys.
        assert context.get("plotly") == 1 and context.get("page_width") == 10.5
        return "dummy rendered content"

    monkeypatch.setattr(template_module, "render_to_string", fake_render_to_string)

    # Call render_report; it looks up the template by name ("TestReport") and then calls render.
    result = adr_serverless.render_report(
        name="TestReport",
        context={"plotly": 1, "pwidth": "10.5", "dpi": "96."},
        item_filter="A|i_tags|cont|dp=dp227;",
    )

    # Assert that the result is the string returned by the monkey-patched render_to_string.
    assert result == "dummy rendered content"


@pytest.mark.ado_test
def test_render_no_kwarg(adr_serverless):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.render_report()


@pytest.mark.ado_test
def test_render_invalid_template(adr_serverless):
    with pytest.raises(ADRException, match="Report rendering failed"):
        adr_serverless.render_report(name="InvalidTemplateName")


@pytest.mark.ado_test
def test_render_report_as_pptx_success(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import PPTXLayout
    from ansys.dynamicreporting.core.serverless import template as template_module

    # Create a valid PPTXLayout template
    _ = adr_serverless.create_template(PPTXLayout, name="TestPPTXReport", parent=None)

    # Mock the template's render_pptx method to avoid actual PPTX generation
    def fake_render_pptx(self, context, item_filter, request):
        return b"dummy pptx content"

    monkeypatch.setattr(template_module.PPTXLayout, "render_pptx", fake_render_pptx)

    # Call the method under test
    pptx_bytes = adr_serverless.render_report_as_pptx(
        name="TestPPTXReport", item_filter="A|i_tags|cont|dp=dp227;"
    )

    # Assert the result is the dummy content from the mock
    assert pptx_bytes == b"dummy pptx content"


@pytest.mark.ado_test
def test_render_report_as_pptx_no_kwarg(adr_serverless):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.render_report_as_pptx()


@pytest.mark.ado_test
def test_render_report_as_pptx_wrong_template_type(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    # Create a template that is NOT a PPTXLayout
    _ = adr_serverless.create_template(BasicLayout, name="NotAPPTXReport", parent=None)

    # Expect an ADRException because the template is not the correct type
    with pytest.raises(
        ADRException, match="The template must be of type 'PPTXLayout' to render as a PowerPoint"
    ):
        adr_serverless.render_report_as_pptx(name="NotAPPTXReport")


@pytest.mark.ado_test
def test_render_report_as_pptx_render_failure(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import PPTXLayout

    # Create a valid PPTXLayout template
    _ = adr_serverless.create_template(PPTXLayout, name="FailingPPTXReport", parent=None)

    # Mock the underlying render_pptx method to simulate a failure
    def fake_render_pptx_fails(self, context, item_filter, request):
        raise Exception("Simulated rendering engine failure")

    monkeypatch.setattr(PPTXLayout, "render_pptx", fake_render_pptx_fails)

    # Expect an ADRException because the underlying render call failed
    with pytest.raises(ADRException, match="PPTX Report rendering failed"):
        adr_serverless.render_report_as_pptx(name="FailingPPTXReport")


@pytest.mark.ado_test
def test_export_report_as_pptx_success(tmp_path, adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import PPTXLayout

    # Create a valid PPTXLayout template
    _ = adr_serverless.create_template(PPTXLayout, name="TestPPTXExport", parent=None)

    # Mock render_pptx to return dummy bytes
    def fake_render_pptx(self, context, item_filter, request):
        return b"dummy pptx content"

    monkeypatch.setattr(PPTXLayout, "render_pptx", fake_render_pptx)

    output_file = tmp_path / "output.pptx"
    adr_serverless.export_report_as_pptx(
        filename=output_file, name="TestPPTXExport", item_filter="A|i_tags|cont|dp=dp227;"
    )
    assert output_file.read_bytes() == b"dummy pptx content"


@pytest.mark.ado_test
def test_export_report_as_pptx_no_kwarg(tmp_path, adr_serverless):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.export_report_as_pptx(filename=tmp_path / "output.pptx")


@pytest.mark.ado_test
def test_export_report_as_pptx_wrong_template_type(tmp_path, adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    _ = adr_serverless.create_template(BasicLayout, name="NotATestPPTXExport", parent=None)
    with pytest.raises(
        ADRException,
        match="The template must be of type 'PPTXLayout' to export as a PowerPoint presentation",
    ):
        adr_serverless.export_report_as_pptx(
            filename=tmp_path / "output.pptx", name="NotATestPPTXExport"
        )


@pytest.mark.ado_test
def test_export_report_as_pptx_render_failure(tmp_path, adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import PPTXLayout

    _ = adr_serverless.create_template(PPTXLayout, name="FailingTestPPTXExport", parent=None)

    def fake_render_pptx_fails(self, context, item_filter, request):
        raise Exception("Simulated rendering engine failure")

    monkeypatch.setattr(PPTXLayout, "render_pptx", fake_render_pptx_fails)

    with pytest.raises(ADRException, match="PPTX Report rendering failed"):
        adr_serverless.export_report_as_pptx(
            filename=tmp_path / "output.pptx", name="FailingTestPPTXExport"
        )


@pytest.mark.ado_test
def test_export_report_as_html(adr_serverless, tmp_path, monkeypatch):
    """
    Export should produce a full standalone HTML doc.
    We return a FRAGMENT here (div + one static link) to exercise the wrapper.
    """
    from ansys.dynamicreporting.core.serverless import ADR, BasicLayout

    adr_serverless.create_template(BasicLayout, name="TestExportReport", parent=None)

    # Use whatever ADR is actually configured to serve as STATIC_URL
    href = f"{adr_serverless.static_url}website/content/site.css"

    def mock_render_report(self, name, **kwargs):
        # Use the provided static asset path that is known to exist.
        return (
            '<div class="body-content">'
            f'<link rel="stylesheet" type="text/css" href="{href}"/>'
            "</div>"
        )

    monkeypatch.setattr(ADR, "render_report", mock_render_report)

    output_path = adr_serverless.export_report_as_html(
        output_directory=tmp_path,
        name="TestExportReport",
    )

    assert output_path == tmp_path / "index.html"
    assert output_path.exists()

    # Unknown /static/* (i.e., non-ansys path) should flatten to ./media/<basename>
    assert (tmp_path / "media" / "site.css").exists()

    html = output_path.read_text(encoding="utf-8")
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "<title>Report - ADR</title>" in html
    assert "./media/favicon.ico" in html


@pytest.mark.ado_test
@pytest.mark.parametrize(
    ("context", "expected_context"),
    [
        (None, {"print": "html"}),
        ({"custom": "value", "print": "pdf"}, {"custom": "value", "print": "html"}),
    ],
)
def test_export_report_as_html_sets_html_print_context(
    adr_serverless, tmp_path, monkeypatch, context, expected_context
):
    """Standalone HTML export should force the TemplateEngine print target."""
    from ansys.dynamicreporting.core.serverless import ADR

    render_contexts = []

    def mock_render_report(self, name, **kwargs):
        render_contexts.append(kwargs["context"])
        return "<div>content</div>"

    monkeypatch.setattr(ADR, "render_report", mock_render_report)

    adr_serverless.export_report_as_html(
        output_directory=tmp_path,
        context=context,
        name="TestExportReport",
    )

    assert render_contexts == [expected_context]


@pytest.mark.ado_test
def test_export_report_html_no_static_dir_fails(adr_serverless, tmp_path, monkeypatch):
    """
    Ensures that the export fails with a configuration error if the
    static directory has not been set on the ADR instance.
    """
    # Temporarily remove the static_directory attribute to simulate the error condition.
    monkeypatch.setattr(adr_serverless, "_static_directory", None)

    with pytest.raises(
        ImproperlyConfiguredError, match="The 'static_directory' must be configured"
    ):
        adr_serverless.export_report_as_html(
            output_directory=tmp_path,
            name="AnyReport",
        )


@pytest.mark.ado_test
def test_export_report_html_no_kwarg_fails(adr_serverless, tmp_path):
    """
    Ensures that the export fails if no keyword argument (like 'name' or 'guid')
    is provided to find the template.
    """
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.export_report_as_html(output_directory=tmp_path)


@pytest.mark.ado_test
def test_copy_sessions(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Session

    tag = "dp=test_copy_sessions"

    Session.create(application="copy_sesh_1", tags=tag)
    Session.create(application="copy_sesh_2", tags=tag)

    count = adr_serverless.copy_objects(Session, "dest", query=f"A|s_tags|cont|{tag};")
    assert count == 2

    sessions = Session.filter(tags__icontains=tag, using="dest")
    assert len(sessions) == count


@pytest.mark.ado_test
def test_copy_datasets(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Dataset

    tag = "dp=test_copy_datasets"

    Dataset.create(filename="copy_dataset_1", tags=tag)
    Dataset.create(filename="copy_dataset_2", tags=tag)

    count = adr_serverless.copy_objects(Dataset, "dest", query=f"A|d_tags|cont|{tag};")
    assert count == 2

    datasets = Dataset.filter(tags__icontains=tag, using="dest")
    assert len(datasets) == count


@pytest.mark.ado_test
def test_copy_items(adr_serverless, tmp_path):
    from ansys.dynamicreporting.core.serverless import Image, Item, String

    tag = "dp=test_copy_items"

    adr_serverless.create_item(String, name="copy_item_1", content="This is a test item.", tags=tag)
    adr_serverless.create_item(
        Image,
        name="copy_item_2",
        content=str(Path(__file__).parent / "test_data" / "nexus_logo.png"),
        tags=tag,
    )

    count = adr_serverless.copy_objects(
        Item, "dest", query=f"A|i_tags|cont|{tag};", target_media_dir=tmp_path
    )
    assert count == 2

    items = Item.filter(tags__icontains=tag, using="dest")
    assert len(items) == count


@pytest.mark.ado_test
def test_copy_items_no_target_media_dir(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Image, Item

    tag = "dp=test_copy_items_no_target_media_dir"

    adr_serverless.create_item(
        Image,
        name="copy_item_4",
        content=str(Path(__file__).parent / "test_data" / "nexus_logo.png"),
        tags=tag,
    )

    count = adr_serverless.copy_objects(Image, "dest", query=f"A|i_tags|cont|{tag};")
    assert count == 1

    items = Item.filter(tags__icontains=tag, using="dest")
    assert len(items) == count


@pytest.mark.ado_test
def test_copy_items_test_run(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Image, Item

    tag = "dp=test_copy_items_test_run"
    adr_serverless.create_item(
        Image,
        name="test_copy_items_test_run",
        content=str(Path(__file__).parent / "test_data" / "nexus_logo.png"),
        tags=tag,
    )

    count = adr_serverless.copy_objects(Image, "dest", query=f"A|i_tags|cont|{tag};", test=True)
    assert count == 1

    items = Item.filter(tags__icontains=tag, using="dest")
    assert len(items) != count


@pytest.mark.ado_test
def test_copy_items_wrong_type(adr_serverless):
    tag = "dp=test_copy_items_wrong_type"
    with pytest.raises(TypeError, match="is not a type of"):
        adr_serverless.copy_objects(ADR, "dest", query=f"A|i_tags|cont|{tag};")


@pytest.mark.ado_test
def test_copy_items_invalid_database(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Item

    tag = "dp=test_copy_items_invalid_database"
    with pytest.raises(ADRException, match="must be configured first"):
        adr_serverless.copy_objects(Item, "invalid_db", query=f"A|i_tags|cont|{tag};")


@pytest.mark.ado_test
def test_copy_templates(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout, PanelLayout, Template

    tag = "dp=test_copy_templates"
    template_name = "test_copy_template_report"
    report = adr_serverless.create_template(BasicLayout, name=template_name, parent=None, tags=tag)
    adr_serverless.create_template(PanelLayout, name="Introduction", parent=report)

    count = adr_serverless.copy_objects(Template, "dest", query=f"A|t_name|eq|{template_name};")
    assert count == 1

    templates = Template.filter(name=template_name, using="dest")
    assert len(templates) == count


@pytest.mark.ado_test
def test_copy_templates_children(adr_serverless):
    from ansys.dynamicreporting.core.serverless import BasicLayout, PanelLayout, Template

    tag = "dp=test_copy_templates_children"
    template_name = "test_copy_templates_children_report"
    report = adr_serverless.create_template(BasicLayout, name=template_name, parent=None, tags=tag)
    adr_serverless.create_template(PanelLayout, name="Introduction", parent=report, tags=tag)

    with pytest.raises(ADRException, match="Only top-level templates can be copied"):
        adr_serverless.copy_objects(Template, "dest", query=f"A|t_tags|cont|{tag};")


@pytest.mark.ado_test
def test_load_templates_from_file(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Template

    # Load templates from the sample JSON file
    sample_file = Path(__file__).parent.parent / "test_data" / "sample.json"
    adr_serverless.load_templates_from_file(sample_file)

    # Verify the root template
    root_template = (adr_serverless.query(query_type=Template, query="A|t_name|eq|A;"))[0]
    # root_template.store_json("haha.json")
    assert root_template is not None
    assert root_template.name == "A"
    assert root_template.report_type == "Layout:basic"
    assert root_template.get_params()["HTML"] == "<h1>Serverless Simulation Report</h1>"

    # Verify child templates
    child_templates = root_template.children
    assert len(child_templates) == 2

    child_b = next((child for child in child_templates if child.name == "B"), None)
    assert child_b is not None
    assert child_b.report_type == "Layout:panel"

    child_c = next((child for child in child_templates if child.name == "C"), None)
    assert child_c is not None
    assert child_c.report_type == "Layout:basic"
    assert child_c.get_params()["HTML"] == "<h2>Basic C</h2>"

    # Verify grandchild template
    grandchild_d = next((child for child in child_c.children if child.name == "D"), None)
    assert grandchild_d is not None
    assert grandchild_d.report_type == "Layout:basic"
    assert grandchild_d.get_params()["HTML"] == "<h2>Basic D</h2>"


@pytest.mark.ado_test
def test_load_templates_from_file_no_such_file(adr_serverless):
    with pytest.raises(FileNotFoundError, match="The file 'nonexistent.json' does not exist."):
        adr_serverless.load_templates_from_file("nonexistent.json")


@pytest.mark.ado_test
@pytest.mark.parametrize(
    "templates",
    [
        {},
        {
            "Template_0": {
                "name": "A",
                "report_type": "Layout:basic",
                "parent": "Template_1",
                "children": [],
            }
        },
    ],
)
def test_load_templates_from_file_requires_root(adr_serverless, tmp_path, templates):
    template_file = tmp_path / "rootless.json"
    template_file.write_text(json.dumps(templates), encoding="utf-8")

    with pytest.raises(JSONImportError, match="No report or root template"):
        adr_serverless.load_templates_from_file(template_file)


@pytest.mark.ado_test
def test_load_templates_rejects_an_invalid_file_before_saving(adr_serverless):
    from ansys.dynamicreporting.core.serverless import Template

    sample_file = Path(__file__).parent.parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    templates["Template_3"]["report_type"] = "Layout:invalid"
    existing_guids = set(Template.filter().values_list("guid", flat=True))

    with pytest.raises(JSONImportError, match="invalid 'report_type'"):
        adr_serverless.load_templates(templates)

    assert set(Template.filter().values_list("guid", flat=True)) == existing_guids


@pytest.mark.ado_test
def test_load_templates_rolls_back_child_save_failure(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import Template

    sample_file = Path(__file__).parent.parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    existing_guids = set(Template.filter().values_list("guid", flat=True))
    real_save = Template.save

    def fail_child_save(template, *args, **kwargs):
        if template.name == templates["Template_3"]["name"]:
            assert existing_guids < set(Template.filter().values_list("guid", flat=True))
            raise ADRException("Child save failed")
        return real_save(template, *args, **kwargs)

    monkeypatch.setattr(Template, "save", fail_child_save)

    with pytest.raises(ADRException, match="Child save failed"):
        adr_serverless.load_templates(templates)

    assert set(Template.filter().values_list("guid", flat=True)) == existing_guids


@pytest.mark.ado_test
@pytest.mark.parametrize(
    "field, value, error, message",
    [
        ("params", [], TypeError, "must be a dictionary"),
        ("sort_selection", "invalid", ValueError, "not among the acceptable inputs"),
    ],
)
def test_load_templates_rolls_back_invalid_child_field(
    adr_serverless, field, value, error, message
):
    from ansys.dynamicreporting.core.serverless import Template

    sample_file = Path(__file__).parent.parent / "test_data" / "sample.json"
    templates = json.loads(sample_file.read_text(encoding="utf-8"))
    # Template_3 is created last, after its ancestors are saved.
    templates["Template_3"][field] = value
    existing_guids = set(Template.filter().values_list("guid", flat=True))

    with pytest.raises(JSONImportError, match=message) as exc_info:
        adr_serverless.load_templates(templates)

    assert isinstance(exc_info.value.__cause__, error)
    assert set(Template.filter().values_list("guid", flat=True)) == existing_guids


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_success(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="TestBrowserPDF", parent=None)

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        return "<html><body><h1>Browser PDF</h1></body></html>"

    def fake_export(self):
        # The PDF renderer is mocked in this test, so only the pipeline wiring matters here.
        return None

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", lambda self: b"%PDF-mock")

    pdf_bytes = adr_serverless.render_report_as_browser_pdf(name="TestBrowserPDF")
    assert pdf_bytes == b"%PDF-mock"


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_no_kwarg(adr_serverless):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.render_report_as_browser_pdf()


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_no_static_dir(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    adr_serverless.create_template(BasicLayout, name="AnyBrowserPDF", parent=None)
    monkeypatch.setattr(adr_serverless, "_static_directory", None)

    with pytest.raises(
        ImproperlyConfiguredError, match="The 'static_directory' must be configured"
    ):
        adr_serverless.render_report_as_browser_pdf(name="AnyBrowserPDF")


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_render_failure(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    adr_serverless.create_template(BasicLayout, name="FailingBrowserPDF", parent=None)

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        raise Exception("Simulated browser render failure")

    monkeypatch.setattr(BasicLayout, "render", fake_render)

    with pytest.raises(ADRException, match="Report rendering failed"):
        adr_serverless.render_report_as_browser_pdf(name="FailingBrowserPDF")


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_renderer_failure(adr_serverless, monkeypatch):
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="FailingBrowserPDFRenderer", parent=None)

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        return "<html><body><h1>Browser PDF renderer failure</h1></body></html>"

    def fake_export(self):
        return None

    def fake_render_pdf(self):
        raise Exception("Simulated browser PDF renderer failure")

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", fake_render_pdf)

    with pytest.raises(ADRException, match="Browser PDF rendering failed") as exc_info:
        adr_serverless.render_report_as_browser_pdf(name="FailingBrowserPDFRenderer")

    assert type(exc_info.value.__cause__) is Exception
    assert str(exc_info.value.__cause__) == "Simulated browser PDF renderer failure"


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_template_render_failure_chains_cause(
    adr_serverless, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    adr_serverless.create_template(BasicLayout, name="FailingBrowserPDFTemplate", parent=None)

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        raise RuntimeError("Simulated template render failure")

    monkeypatch.setattr(BasicLayout, "render", fake_render)

    with pytest.raises(ADRException, match="Report rendering failed") as exc_info:
        adr_serverless.render_report_as_browser_pdf(name="FailingBrowserPDFTemplate")

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "Simulated template render failure"


@pytest.mark.ado_test
def test_export_report_as_browser_pdf_prefers_db_directory_for_scratch_files(
    adr_serverless, tmp_path, monkeypatch
):
    """Keep scratch placement and default page geometry on the file-export path."""
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="TestBrowserPDFExport", parent=None)
    db_directory = tmp_path / "db"
    db_directory.mkdir()
    monkeypatch.setattr(adr_serverless, "_db_directory", db_directory)
    captured: dict[str, object] = {}

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        return "<html><body><h1>Browser PDF export</h1></body></html>"

    def fake_export(self):
        return None

    def fake_init(
        self,
        html_dir,
        *,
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
        # Capture the renderer boundary: this test covers scratch placement and
        # verifies that omitted sizing still reaches the renderer as fixed A3.
        captured["html_dir"] = html_dir
        captured["landscape"] = landscape
        captured["margins"] = margins
        captured["page_size"] = page_size
        captured["width"] = width
        captured["height"] = height
        captured["render_timeout"] = render_timeout
        captured["ansys_installation"] = ansys_installation
        captured["ansys_version"] = ansys_version
        captured["logger"] = logger

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "__init__", fake_init)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", lambda self: b"%PDF-mock")

    output_dir = tmp_path / "exports"
    output_dir.mkdir()
    output_file = output_dir / "browser-output.pdf"
    margins = {"top": "1in", "right": "12mm", "bottom": "1in", "left": "12mm"}
    adr_serverless.export_report_as_browser_pdf(
        filename=output_file,
        margins=margins,
        name="TestBrowserPDFExport",
    )

    assert output_file.exists()
    assert output_file.read_bytes() == b"%PDF-mock"
    assert Path(captured["html_dir"]).parent == db_directory
    assert captured["margins"] == margins
    assert captured["page_size"] is PDFPageSize.A3
    assert captured["width"] is None
    assert captured["height"] is None
    assert captured["render_timeout"] == 30.0
    assert captured["ansys_installation"] == adr_serverless._ansys_installation
    assert captured["ansys_version"] == adr_serverless._ansys_version


@pytest.mark.ado_test
def test_browser_pdf_scratch_root_falls_back_for_external_database(
    adr_serverless, tmp_path, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import adr as adr_module

    monkeypatch.setattr(adr_serverless, "_db_directory", None)
    monkeypatch.setattr(adr_module.tempfile, "gettempdir", lambda: str(tmp_path))

    scratch_root = adr_serverless._resolve_browser_pdf_scratch_root()

    assert scratch_root == tmp_path / "adr_browser_pdf_scratch"
    assert scratch_root.is_dir()


@pytest.mark.ado_test
def test_browser_pdf_scratch_root_rejects_missing_database_directory(
    adr_serverless, tmp_path, monkeypatch
):
    monkeypatch.setattr(adr_serverless, "_db_directory", tmp_path / "missing-db")

    with pytest.raises(ADRException, match="database directory must exist"):
        adr_serverless._resolve_browser_pdf_scratch_root()


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_cleans_empty_fallback_scratch_root(
    adr_serverless, tmp_path, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless import adr as adr_module
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="FallbackScratchCleanup", parent=None)
    monkeypatch.setattr(adr_serverless, "_db_directory", None)
    monkeypatch.setattr(adr_module.tempfile, "gettempdir", lambda: str(tmp_path))
    captured: dict[str, Path] = {}

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        return "<html><body><h1>Fallback cleanup</h1></body></html>"

    def fake_export(self):
        return None

    def fake_init(
        self,
        html_dir,
        *,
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
        # The render helper stages browser-PDF bundles in a dedicated temp child. Once the
        # temporary child is gone, the empty fallback parent should also be removed cleanly.
        captured["html_dir"] = Path(html_dir)

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "__init__", fake_init)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", lambda self: b"%PDF-mock")

    pdf_bytes = adr_serverless.render_report_as_browser_pdf(name="FallbackScratchCleanup")

    scratch_root = tmp_path / "adr_browser_pdf_scratch"
    assert pdf_bytes == b"%PDF-mock"
    assert captured["html_dir"].parent == scratch_root
    assert not scratch_root.exists()


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_ignores_fallback_scratch_cleanup_oserror(
    adr_serverless, tmp_path, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless import adr as adr_module
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="FallbackScratchCleanupOSError", parent=None)
    monkeypatch.setattr(adr_serverless, "_db_directory", None)
    monkeypatch.setattr(adr_module.tempfile, "gettempdir", lambda: str(tmp_path))

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        return "<html><body><h1>Fallback cleanup OSError</h1></body></html>"

    def fake_export(self):
        return None

    def fake_init(
        self,
        html_dir,
        *,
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

    original_rmdir = Path.rmdir

    def raising_rmdir(path):
        if path == tmp_path / "adr_browser_pdf_scratch":
            raise OSError("scratch root busy")
        return original_rmdir(path)

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "__init__", fake_init)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", lambda self: b"%PDF-mock")
    monkeypatch.setattr(Path, "rmdir", raising_rmdir)

    pdf_bytes = adr_serverless.render_report_as_browser_pdf(name="FallbackScratchCleanupOSError")

    assert pdf_bytes == b"%PDF-mock"
    assert (tmp_path / "adr_browser_pdf_scratch").is_dir()


@pytest.mark.ado_test
def test_export_report_as_browser_pdf_no_kwarg(adr_serverless, tmp_path):
    with pytest.raises(ADRException, match="At least one keyword argument must be provided"):
        adr_serverless.export_report_as_browser_pdf(filename=tmp_path / "browser-output.pdf")


@pytest.mark.ado_test
def test_render_report_as_browser_pdf_with_page_options(adr_serverless, monkeypatch):
    """Forward report, exporter, page, and installation options through one pipeline."""
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless.html_exporter import (
        ServerlessReportExporter,
    )
    from ansys.dynamicreporting.core.utils.pdf_renderer import (
        _OfflinePlaywrightPDFRenderer,
    )

    adr_serverless.create_template(BasicLayout, name="TestBrowserPDFOptions", parent=None)
    captured: dict[str, object] = {}

    def fake_render(self, *, context=None, item_filter="", embed_scene_data=False, request=None):
        captured["render_context"] = context
        captured["item_filter"] = item_filter
        captured["embed_scene_data"] = embed_scene_data
        captured["request"] = request
        return "<html><body><p>Browser PDF options</p></body></html>"

    def fake_exporter_init(self, **kwargs):
        # Capture exporter construction so option forwarding is verified directly.
        captured["exporter_kwargs"] = kwargs

    def fake_export(self):
        # Keep the test focused on argument plumbing instead of exporter internals.
        return None

    def fake_init(
        self,
        html_dir,
        *,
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
        captured["html_dir"] = html_dir
        captured["landscape"] = landscape
        captured["margins"] = margins
        captured["page_size"] = page_size
        captured["width"] = width
        captured["height"] = height
        captured["render_timeout"] = render_timeout
        captured["ansys_installation"] = ansys_installation
        captured["ansys_version"] = ansys_version
        captured["logger"] = logger

    monkeypatch.setattr(BasicLayout, "render", fake_render)
    monkeypatch.setattr(ServerlessReportExporter, "__init__", fake_exporter_init)
    monkeypatch.setattr(ServerlessReportExporter, "export", fake_export)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "__init__", fake_init)
    monkeypatch.setattr(_OfflinePlaywrightPDFRenderer, "render_pdf", lambda self: b"%PDF-mock")

    margins = {"top": "8mm", "right": "14mm", "bottom": "8mm", "left": "14mm"}
    pdf_bytes = adr_serverless.render_report_as_browser_pdf(
        name="TestBrowserPDFOptions",
        context={"custom": "value"},
        item_filter="A|i_tags|cont|dp=dp227;",
        dark_mode=True,
        landscape=True,
        margins=margins,
        page_size=None,
        width="12in",
        height="18in",
        render_timeout=12.5,
    )

    # The staged HTML settings and renderer settings are separate boundaries;
    # pin both so a future facade change cannot drop one side of the request.
    assert pdf_bytes == b"%PDF-mock"
    exporter_kwargs = captured["exporter_kwargs"]
    assert isinstance(exporter_kwargs, dict)
    assert exporter_kwargs["html_content"] == "<html><body><p>Browser PDF options</p></body></html>"
    assert exporter_kwargs["filename"] == "index.html"
    assert exporter_kwargs["no_inline_files"] is True
    assert exporter_kwargs["dark_mode"] is True
    assert isinstance(captured["html_dir"], Path)
    assert captured["landscape"] is True
    assert captured["margins"] == margins
    assert captured["page_size"] is None
    assert captured["width"] == "12in"
    assert captured["height"] == "18in"
    assert captured["render_timeout"] == 12.5
    assert captured["ansys_installation"] == adr_serverless._ansys_installation
    assert captured["ansys_version"] == adr_serverless._ansys_version
    assert captured["render_context"] == {"custom": "value", "print": "pdf"}
    assert captured["item_filter"] == "A|i_tags|cont|dp=dp227;"
    assert captured["embed_scene_data"] is False
    assert captured["request"] is adr_serverless._request


@pytest.mark.ado_test
def test_export_report_as_browser_pdf_uses_template_guid_default_filename(
    adr_serverless, tmp_path, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import ADR
    from ansys.dynamicreporting.core.serverless import BasicLayout

    template = adr_serverless.create_template(BasicLayout, name="DefaultBrowserPDF", parent=None)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        ADR,
        "_render_template_as_browser_pdf",
        lambda self, template, **kwargs: b"%PDF-default-name",
    )

    adr_serverless.export_report_as_browser_pdf(name="DefaultBrowserPDF")

    assert (tmp_path / f"{template.guid}.pdf").read_bytes() == b"%PDF-default-name"


@pytest.mark.ado_test
def test_export_report_as_browser_pdf_default_filename_reuses_template_lookup(
    adr_serverless, tmp_path, monkeypatch
):
    from ansys.dynamicreporting.core.serverless import ADR
    from ansys.dynamicreporting.core.serverless import BasicLayout
    from ansys.dynamicreporting.core.serverless.template import Template

    template = adr_serverless.create_template(
        BasicLayout, name="SingleLookupBrowserPDF", parent=None
    )
    captured_calls: list[dict[str, str]] = []
    rendered_templates: list[Template] = []
    original_get = Template.get

    def capture_get(**kwargs):
        # The no-filename export path needs the template GUID after rendering. Capturing the
        # lookup count here locks in that ADR reuses the same resolved Template object instead
        # of querying the database a second time just to rebuild the default filename.
        captured_calls.append(dict(kwargs))
        return original_get(**kwargs)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Template, "get", staticmethod(capture_get))

    def fake_render_pdf(self, resolved_template, **kwargs):
        rendered_templates.append(resolved_template)
        return b"%PDF-single-lookup"

    monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", fake_render_pdf)

    adr_serverless.export_report_as_browser_pdf(name="SingleLookupBrowserPDF")

    assert captured_calls == [{"name": "SingleLookupBrowserPDF"}]
    assert rendered_templates == [template]
    assert (tmp_path / f"{template.guid}.pdf").read_bytes() == b"%PDF-single-lookup"


@pytest.mark.ado_test
@pytest.mark.parametrize("existing", [False, True])
def test_export_report_as_browser_pdf_prepares_destination(
    adr_serverless, tmp_path, monkeypatch, existing
):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    template = adr_serverless.create_template(
        BasicLayout, name="PreparedPDFDestination", parent=None
    )
    output_path = tmp_path / "new" / "nested" / "report.pdf"
    if existing:
        output_path.parent.mkdir(parents=True)
        output_path.write_bytes(b"Previous PDF contents longer than the replacement")

    def render_pdf(self, template, **kwargs):
        assert output_path.parent.is_dir()
        return b"%PDF-prepared"

    monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", render_pdf)

    adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)

    assert output_path.read_bytes() == b"%PDF-prepared"


@pytest.mark.ado_test
@pytest.mark.parametrize("destination", ["parent_file", "directory"])
def test_export_report_as_browser_pdf_destination_error_precedes_rendering(
    adr_serverless, tmp_path, monkeypatch, destination
):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    template = adr_serverless.create_template(
        BasicLayout, name="InvalidPDFDestination", parent=None
    )
    output_path = tmp_path / "blocked"
    if destination == "parent_file":
        output_path.write_bytes(b"Not a directory")
        output_path = output_path / "report.pdf"
    else:
        output_path.mkdir()

    def unexpected_render(self, template, **kwargs):
        pytest.fail("The browser must not render when the PDF destination is invalid")

    monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", unexpected_render)

    with pytest.raises(OSError):
        adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)


@pytest.mark.ado_test
@pytest.mark.parametrize("existing", [False, True])
def test_export_report_as_browser_pdf_render_failure_preserves_destination(
    adr_serverless, tmp_path, monkeypatch, existing
):
    from ansys.dynamicreporting.core.serverless import BasicLayout

    template = adr_serverless.create_template(BasicLayout, name="FailedPDFDestination", parent=None)
    output_path = tmp_path / "report.pdf"
    if existing:
        output_path.write_bytes(b"Existing PDF contents")

    def render_pdf(self, template, **kwargs):
        raise ADRException("PDF rendering failed")

    monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", render_pdf)

    with pytest.raises(ADRException, match="PDF rendering failed"):
        adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)

    if existing:
        assert output_path.read_bytes() == b"Existing PDF contents"
    else:
        assert not output_path.exists()


@pytest.mark.ado_test
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_export_report_as_browser_pdf_keeps_file_permissions(
    adr_serverless: ADR, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ansys.dynamicreporting.core.serverless import BasicLayout, Template

    template = adr_serverless.create_template(BasicLayout, name="PDFFilePermissions", parent=None)
    output_path = tmp_path / "report.pdf"
    pdf_stream = b"%PDF-original"

    def render_pdf(self: ADR, template: Template, **kwargs: object) -> bytes:
        return pdf_stream

    monkeypatch.setattr(ADR, "_render_template_as_browser_pdf", render_pdf)
    umask = os.umask(0)
    os.umask(umask)

    adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)

    assert stat.S_IMODE(output_path.stat().st_mode) == 0o666 & ~umask

    os.chmod(output_path, 0o640)
    pdf_stream = b"%PDF-replacement"
    adr_serverless.export_report_as_browser_pdf(filename=output_path, guid=template.guid)

    assert stat.S_IMODE(output_path.stat().st_mode) == 0o640
    assert output_path.read_bytes() == b"%PDF-replacement"
