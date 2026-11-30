"""Root URLconf for the tests: plugin URLs mounted the way the LMS mounts them.

``lms/urls.py`` extends its patterns with ``get_plugin_url_patterns(ProjectType.LMS)``
(the real ``edx_django_utils`` function is used here).
"""

from edx_django_utils.plugins import get_plugin_url_patterns

urlpatterns = get_plugin_url_patterns("lms.djangoapp")
