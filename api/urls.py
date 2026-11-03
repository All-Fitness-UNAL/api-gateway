"""Routes of the contract API, mounted under `/api/v1/`."""

from django.urls import include, path, re_path

from api import views

urlpatterns = [
    path('', include('accounts.urls')),
    path('', include('profiles.urls')),
    path('', include('plans.urls')),
    path('', include('progress.urls')),
    # Unknown API routes answer the contract 404 body, even with DEBUG on.
    re_path(r'^.*$', views.not_found),
]
