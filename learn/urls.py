from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("course/<slug:course_slug>/", views.course_detail, name="course"),
    path("course/<slug:course_slug>/<slug:lesson_slug>/", views.lesson_detail, name="lesson"),
    path("api/check/", views.api_check, name="api_check"),
    path("api/finish/", views.api_finish, name="api_finish"),
    path("puzzles/", views.puzzle_list, name="puzzles"),
    path("puzzles/<slug:puzzle_slug>/", views.puzzle_detail, name="puzzle"),
    path("api/terminal/", views.api_terminal, name="api_terminal"),
    path("api/puzzle/hint/", views.api_puzzle_hint, name="api_puzzle_hint"),
    path("api/puzzle/submit/", views.api_puzzle_submit, name="api_puzzle_submit"),
    path("manage/", views.manage_home, name="manage"),
    path("manage/import/", views.manage_import, name="manage_import"),
    path("manage/order/", views.manage_order, name="manage_order"),
    path("manage/install-pack/", views.manage_install_pack, name="manage_install_pack"),
    path("manage/format/", views.manage_format, name="manage_format"),
    path("manage/example/", views.manage_example, name="manage_example"),
    path("manage/export/", views.manage_export, name="manage_export"),
    path("manage/action/", views.manage_action, name="manage_action"),
    path("connections/", views.connections, name="connections"),
    path("tools/password/", views.password_tool, name="password_tool"),
]
