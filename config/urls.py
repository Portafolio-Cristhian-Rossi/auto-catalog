from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", include("panel.urls")),
    # La portada del admin es la nuestra.
    path("admin/", RedirectView.as_view(url="/", permanent=False)),
    # No hay login: si algo lleva a estas direcciones, vuelve al inicio.
    path("admin/login/", RedirectView.as_view(url="/", permanent=False)),
    path("admin/logout/", RedirectView.as_view(url="/", permanent=False)),
    path("admin/", admin.site.urls),
]

# La app es local: Django sirve las fotos directamente.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
