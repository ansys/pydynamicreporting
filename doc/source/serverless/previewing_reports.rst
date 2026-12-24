Previewing Reports Locally
==========================

Use :meth:`ADR.preview_report() <ansys.dynamicreporting.core.serverless.adr.ADR.preview_report>`
to open one serverless ADR report in a browser. The local preview provides four
routes:

- ``/`` renders the selected report.
- The configured ``static_url`` serves files from ``static_directory``.
- The configured ``media_url`` serves files from ``media_directory``.
- ``/ansys<version>/``, for example ``/ansys261/``, serves the collected
  ``ansys<version>`` folder of ``static_directory``. The 3D viewer requests
  some of its files, such as toolbar images, from this URL instead of from
  ``static_url``.

The report is rendered again on each page request, so refreshing the browser
shows changes saved to the ADR database while the preview is running.

Collecting the Static Files
---------------------------

Configure a static directory and collect the ADR frontend files during setup:

.. code-block:: python

    from ansys.dynamicreporting.core.serverless import ADR

    adr = ADR(
        ansys_installation=r"C:\Program Files\ANSYS Inc\v261",
        db_directory=r"C:\ADR\DBs\preview",
        static_directory=r"C:\ADR\Static",
        static_url="/static/",
        media_url="/media/",
    )
    adr.setup(collect_static=True)

``adr.preview_report()`` reads directly from the collected static directory. It
raises an error if ``static_directory`` was not configured.

Starting the Preview
--------------------

After creating and saving the report, select it with the same lookup fields
accepted by ``render_report()``:

.. code-block:: python

    adr.preview_report(name="My Simulation Report")

The default URL is ``http://127.0.0.1:8000/``. The function opens that URL in
the default browser and blocks until you press ``Ctrl+C``.

Starting the preview applies Django's logging configuration again, as
``setup()`` does, so a log file that your code opened with mode ``"w"`` after
``setup()`` stops receiving records.

Pass rendering options when the preview needs a filter or custom context:

.. code-block:: python

    adr.preview_report(
        name="My Simulation Report",
        context={"plotly": 1},
        item_filter="A|i_tags|cont|project=demo;",
        embed_scene_data=True,
    )

For a headless session, disable the browser launch and choose a different
local port if needed:

.. code-block:: python

    adr.preview_report(
        name="My Simulation Report",
        host="127.0.0.1",
        port=8123,
        open_browser=False,
    )

Development Use Only
--------------------

The preview handles one request at a time and is intended for local examples
and debugging. It does not provide authentication, TLS, or the hardening
expected from a production web server. The default host binds only to the local
machine.

The preview serves the report and its files only to requests addressed to the
``host`` value, ``localhost``, ``127.0.0.1``, ``[::1]``, or a host name in
Django's ``ALLOWED_HOSTS`` setting, and returns HTTP 400 to any other host
name. For example, a preview started with ``host="0.0.0.0"`` returns 400 to a
request that uses another name or address of the machine.

For a long-running application, call ``render_report()`` from the application's
request handler and configure that application or its front-end server to map
``static_url`` and ``media_url`` to the corresponding ADR directories, and
``/ansys<version>/`` to the ``ansys<version>`` folder of ``static_directory``.
See :doc:`embedding_reports` for the embedding pattern.
