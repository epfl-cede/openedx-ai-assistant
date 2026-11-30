"""Pytest bootstrap for the ``openedx-ai-assistant`` test suite.

Sets the lightweight Django settings module (which installs the fake
edx-platform modules into ``sys.modules``) and populates the Django app
registry. No edx-platform is ever placed on ``sys.path`` here.
"""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")

import django  # noqa: E402

import tests.settings  # noqa: E402,F401  (imports -> installs fakes)

django.setup()
