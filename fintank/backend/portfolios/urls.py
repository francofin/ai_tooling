from django.urls import path, register_converter

from . import contract, views


class PidConverter:
    # Contract patterns are anchored; the converter must not be, and Django's
    # route ends in \Z so a trailing newline cannot slip through.
    regex = contract.PID_RE.strip("^$")

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


class BuildIdConverter(PidConverter):
    regex = contract.BUILD_ID_RE.strip("^$")


register_converter(PidConverter, "pid")
register_converter(BuildIdConverter, "build_id")

app_name = "portfolios"

urlpatterns = [
    path("portfolios/", views.public_list, name="public_list"),
    path("portfolios/review/", views.review_list, name="review_list"),
    path("portfolios/review/diagnostics/", views.diagnostics_list, name="diagnostics_list"),
    path("portfolios/review/diagnostics/<build_id:run_id>/", views.diagnostics_detail, name="diagnostics_detail"),
    path("portfolios/review/<pid:pid>/<build_id:build_id>/", views.review_build, name="review_build"),
    path("portfolios/<pid:pid>/", views.public_detail, name="public_detail"),
]
