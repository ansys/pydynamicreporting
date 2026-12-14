Caveats
========

Multiprocessing / Multithreading Usage
--------------------------------------

When using Serverless ADR in applications that involve multiple processes or threads,
Serverless ADR modifies the Python process environment and dynamically loads
required modules from the Ansys installation during setup. Because of this design,
proper initialization and lifecycle management are critical when using Serverless ADR
in applications involving multiple processes or threads.

Process-Level Initialization
----------------------------

- The ``ADR.setup()`` method configures Serverless ADR for the **entire process**.
- When your application uses multiprocessing (e.g., the ``multiprocessing`` module,
  Gunicorn workers, or other process-based concurrency), **each process must call**
  ``ADR.setup()`` before accessing Serverless ADR features.
- If ``setup()`` is not called in a new process, ADR APIs will fail or behave
  unpredictably due to missing environment configuration.

Example: Multiprocessing with Serverless ADR

.. code-block:: python

    import multiprocessing
    from ansys.dynamicreporting.core.serverless import ADR


    def worker_task():
        adr = ADR.get_instance()
        if not adr.is_setup:
            adr.setup()
        # Proceed with Serverless ADR API calls here


    if __name__ == "__main__":
        adr = ADR(ansys_installation="/path/to/ansys", db_directory="/path/to/db")
        adr.setup()

        # Spawn new processes
        processes = []
        for _ in range(4):
            p = multiprocessing.Process(target=worker_task)
            p.start()
            processes.append(p)

        for p in processes:
            p.join()

Thread-Level Behavior
---------------------

- Serverless ADR configuration applies process-wide and is shared by all threads.
- Call ``ADR.setup()`` once, before starting any threads that use Serverless ADR.
- While threads are running, do not call ``ADR.setup()`` or ``ADR.close()``, change the
  default session or dataset, or modify the same item or template from multiple threads.
- Do not use ``in_memory=True`` when multiple threads access Serverless ADR.
- When using a local SQLite database, run write operations one at a time.
- Run report rendering and export operations one at a time.

Example: Querying from multiple threads with Serverless ADR

.. code-block:: python

    import threading
    from ansys.dynamicreporting.core.serverless import ADR


    def thread_task():
        adr = ADR.get_instance()
        print(adr.get_item_count())


    if __name__ == "__main__":
        adr = ADR(ansys_installation="/path/to/ansys", db_directory="/path/to/db")
        adr.setup()  # Call once in main thread before starting other threads

        threads = []
        for _ in range(4):
            t = threading.Thread(target=thread_task)
            t.start()
            threads.append(t)

        for t in threads:
            t.join()

        adr.close()

Jupyter Notebook Usage
----------------------

In Jupyternotebooks, wait for each Serverless ADR operation to finish before starting another
from a different cell or background task.

External Venv Dependency Drift
------------------------------

When Serverless ADR is used from a standalone Python virtual environment (venv)
where the versions of installed packages are different from ADR's internal dependencies,
against an installed ADR product release, two independently versioned
environments are combined in one Python process:

- The internal ADR modules/dependencies that ship with the
  installed product release.
- The packages installed in the virtual environment that contains pydynamicreporting (the client).

If the client venv drifts ahead of the target product release,
``ADR.setup()`` can fail inside ``django.setup()`` while the product's modules are
being imported.

Current mitigation and recommendation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

PyDynamicReporting currently mitigates this class of failure in two ways:

- ``ADR.setup()`` now sanitizes the imported product settings before reaching into the product's modules.
  This allows the setup process to complete and the product's modules to be imported, even if the client venv
  has newer versions of dependencies that would otherwise cause import errors. This can patch known setting
  mismatches after the product settings module has been imported.

- The base dependency set in ``pyproject.toml`` now defines the broad
  compatibility envelope, while release-specific dependency
  pins live in ``constraints/``. This repository keeps a single
  checked-in ``uv.lock``, so release-specific stacks are documented as
  constraints files rather than mutually incompatible extras.

The compatibility shim is a safety net for known product-setting and dependency
API transitions. External-venv compatibility is still bounded by the target ADR
release and the packages installed in that environment.

Recommended practice for external venv usage:

- For the current ADR line bundled with a client major release, install
  ``ansys-dynamicreporting-core`` normally unless your workflow needs stricter
  pins. For example, the ``1.x`` client line is bundled with ADR ``27.1``.
- For the previous supported ADR line, use the matching constraints file when
  one is provided. For example, ``1.x`` also supports ADR ``26.1``, and
  ``constraints/v261.txt`` documents that release profile.
- The ADR ``26.1`` profile keeps Django 4.2 and Django REST Framework 3.15, so
  it does not include the newer Django or Django REST Framework security
  updates. Use ADR ``27.1`` to get them.
- The ADR ``26.1`` constraint profile is not supported on Python 3.14. Use
  Python 3.12 for Serverless ADR with ADR ``26.1``.
- Keep one external virtual environment per product release family.

If you are installing from PyPI instead of a local checkout and using a
constraints file, copy it from ``constraints/`` in the GitHub repository and
pass it to ``pip install -c ...``.

Example for ADR ``26.1`` from PyPI after downloading the matching constraints
file locally:

.. code-block:: bash

    pip install -c /path/to/v261.txt ansys-dynamicreporting-core

Feature-specific product requirements
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The compatibility window describes the product lines covered for regressions
and bug fixes. Some features can still require a newer product line when the
feature depends on files shipped by that product. For example, browser PDF
export requires ADR ``27.1`` or newer because the required browser binary is
shipped with ADR product line ``27`` and later.

Using Subprocesses for Multiple Configurations
----------------------------------------------

Problem
~~~~~~~

As mentioned before, ``ADR.setup()`` configures Serverless ADR at the **process level** and some components
cache configuration (paths, URLs, etc.) when first loaded. After a process is set up,
attempting to **reconfigure** that same process to different ``db_directory``,
``media_directory``, or ``static_directory`` values can lead to conflicts or
unpredictable behavior.

Why a subprocess fixes it
~~~~~~~~~~~~~~~~~~~~~~~~~

Each subprocess has its **own** interpreter and process-wide state. Running ADR in a
subprocess lets you start with a **fresh configuration**, do the work, and exit—no
state leaks between runs. This is the simplest, most reliable way to use different
directories within one overall application.

Minimal example
~~~~~~~~~~~~~~~

Child script (fresh ADR per run):

.. code-block:: python

    # run_task.py
    import os
    from ansys.dynamicreporting.core.serverless import ADR, String

    if __name__ == "__main__":
        adr = ADR(
            ansys_installation=os.environ.get("ANSYS_INSTALLATION", "/path/to/ansys"),
            db_directory=os.environ.get("ADR_DB_DIR", "/tmp/adr_db"),
            media_directory=os.environ.get("ADR_MEDIA_DIR", "/tmp/adr_media"),
            static_directory=os.environ.get("ADR_STATIC_DIR", "/tmp/adr_static"),
        )
        adr.setup()
        # Example work: create an item or render/export a report
        adr.create_item(String, name="intro", content="It's alive!", tags="example=1")
        print("OK")

Parent process (run different configs safely):

.. code-block:: python

    import os
    import subprocess
    import sys

    # Config A
    env_a = os.environ.copy()
    env_a.update(
        {
            "ADR_DB_DIR": "/srv/tenantA/db",
            "ADR_MEDIA_DIR": "/srv/tenantA/media",
            "ADR_STATIC_DIR": "/srv/tenantA/static",
            "ANSYS_INSTALLATION": "/opt/ansys/v261",
        }
    )
    subprocess.run([sys.executable, "run_task.py"], check=True, env=env_a)

    # Config B (same parent process, isolated child)
    env_b = os.environ.copy()
    env_b.update(
        {
            "ADR_DB_DIR": "/srv/tenantB/db",
            "ADR_MEDIA_DIR": "/srv/tenantB/media",
            "ADR_STATIC_DIR": "/srv/tenantB/static",
            "ANSYS_INSTALLATION": "/opt/ansys/v261",
        }
    )
    subprocess.run([sys.executable, "run_task.py"], check=True, env=env_b)

Guidelines
~~~~~~~~~~

- Treat ``ADR.setup()`` as **one-time per process**.
- To use different database/media/static directories in the same application, **spawn a subprocess** per configuration.
- Keep child scripts small: set directories, call ``setup()``, do the work, exit.
- On Windows, ensure subprocess entry points are guarded with ``if __name__ == "__main__":``.

Secret key in web applications
------------------------------

If ``CEI_NEXUS_SECRET_KEY`` is not set, Serverless ADR uses a random secret key that
is different in every process. Web applications that embed Serverless ADR must set
``CEI_NEXUS_SECRET_KEY`` to the same value in every worker process. Otherwise,
restarting the application signs users out, and sessions and CSRF tokens fail when
requests reach a different worker.

.. code-block:: bash

    export CEI_NEXUS_SECRET_KEY="a-long-random-secret"

Serverless ADR Usage Within Django Apps
---------------------------------------

- Serverless ADR internally configures Django settings and environment variables at the
  process level during ``ADR.setup()``.
- Because Django settings are designed to be configured once per process, **attempting
  to initialize Serverless ADR inside an existing Django application causes conflicts.**
- Specifically, setting up Serverless ADR tries to configure Django a second time, which
  is unsupported and results in errors or unpredictable behavior.
- This means **embedding or using Serverless ADR as a Django app within another Django
  project is not currently supported and strongly discouraged.**
- If you require integration, consider separating Serverless ADR usage into a dedicated
  process or microservice to avoid Django settings conflicts.

Summary and Best Practices
--------------------------

- Always call ``ADR.setup()`` once at the application startup or entry point.
- In multiprocessing scenarios, call ``setup()`` separately in each spawned process.
- Avoid calling ``setup()`` multiple times or concurrently within the same process.
- Share the ADR instance across threads within a process after setup completes.
- Avoid embedding Serverless ADR within other Django apps due to Django configuration conflicts.
- If unsure whether setup is needed, check ``adr.is_setup`` before calling.

By following these guidelines, you ensure stable and consistent Serverless ADR usage
in complex multi-threaded or multi-process environments without risking Django conflicts.
