"""URL configuration: the admin site and the contract API under `/api/v1/`."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('api.urls')),
]

handler400 = 'api.views.bad_request'
handler404 = 'api.views.not_found'
handler500 = 'api.views.server_error'
