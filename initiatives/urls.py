from django.urls import path

from .views import initiatives as initiative_views

urlpatterns = [
    path("", initiative_views.initiative_list, name="initiative_list"),
    path("initiatives/new/", initiative_views.initiative_create, name="initiative_create"),
    path("initiatives/<int:pk>/", initiative_views.initiative_detail, name="initiative_detail"),
    path("initiatives/<int:pk>/edit/", initiative_views.initiative_edit, name="initiative_edit"),
    path("initiatives/<int:pk>/owners/", initiative_views.initiative_owners, name="initiative_owners"),
    path("initiatives/<int:pk>/archive/", initiative_views.initiative_archive, name="initiative_archive"),
]
