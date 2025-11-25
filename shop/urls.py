from django.views.generic import TemplateView
from django.urls import path, include

urlpatterns = [
    path("", TemplateView.as_view(template_name="shop.html"), name="shop-ui"),
    path("api/", include("orders.urls")),
]
