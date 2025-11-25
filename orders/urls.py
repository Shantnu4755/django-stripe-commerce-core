# orders/urls.py
from django.urls import path
from .views import CreatePaymentIntentView, OrdersListView, StripeWebhookView

urlpatterns = [
    path("create-payment-intent/", CreatePaymentIntentView.as_view(), name="create-payment-intent"),
    path("orders/", OrdersListView.as_view(), name="orders-list"),
    path("stripe-webhook/", StripeWebhookView.as_view(), name="stripe-webhook"),
]
