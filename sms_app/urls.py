from django.urls import path

from . import views

urlpatterns = [
    path("", views.send_sms_view, name="send_sms"),
    path("history/", views.history_view, name="history"),
    path("history/<int:pk>/", views.detail_view, name="message_detail"),
    path("history/<int:pk>/delete/", views.delete_view, name="message_delete"),
    path("history/<int:pk>/refresh/", views.refresh_status_view, name="refresh_status"),
]
