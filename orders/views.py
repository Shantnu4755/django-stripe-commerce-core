# orders/views.py
import stripe
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from .models import Order, OrderItem
from .serializers import OrderSerializer
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.generics import ListAPIView

stripe.api_key = settings.STRIPE_SECRET_KEY

class CreatePaymentIntentView(APIView):
    permission_classes = [permissions.AllowAny]  # change to IsAuthenticated if you require login

    @transaction.atomic
    def post(self, request):
        """
        Expected payload:
        {
            "items": [
                {"product_name":"Widget A", "unit_price_cents":500, "quantity":2},
                ...
            ],
            "currency":"usd"
        }
        """
        data = request.data
        items = data.get("items", [])
        currency = data.get("currency", "usd")

        if not items:
            return Response({"detail": "No items provided."}, status=status.HTTP_400_BAD_REQUEST)

        # server-side compute totals
        total_cents = 0
        for it in items:
            qty = int(it.get("quantity", 0))
            unit = int(it.get("unit_price_cents", 0))
            if qty <= 0 or unit < 0:
                return Response({"detail": "Invalid item data."}, status=status.HTTP_400_BAD_REQUEST)
            total_cents += qty * unit

        # Create DB order
        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            total_amount_cents=total_cents,
            currency=currency,
            status=Order.STATUS_CREATED,
            metadata={"client_ip": request.META.get("REMOTE_ADDR")}
        )
        # create items
        for it in items:
            qty = int(it["quantity"])
            unit = int(it["unit_price_cents"])
            OrderItem.objects.create(
                order=order,
                product_name=it.get("product_name", "")[:255],
                unit_price_cents=unit,
                quantity=qty,
                line_total_cents=unit * qty
            )

        # Create Stripe PaymentIntent with metadata including our order id
        intent = stripe.PaymentIntent.create(
            amount=total_cents,
            currency=currency,
            metadata={"order_id": str(order.id)},
            # optional: enable_payment_method_types=["card"]
        )

        # save intent id on order for cross-ref
        order.stripe_payment_intent_id = intent["id"]
        order.save(update_fields=["stripe_payment_intent_id"])

        return Response({"client_secret": intent["client_secret"], "order_id": str(order.id)})


class OrdersListView(ListAPIView):
    permission_classes = [permissions.AllowAny]  # or IsAuthenticated
    serializer_class = OrderSerializer

    def get_queryset(self):
        # If you have auth and want to show per-user:
        if self.request.user.is_authenticated:
            return Order.objects.filter(user=self.request.user).order_by("-created_at")
        # else show all for demo; limit in production
        return Order.objects.order_by("-created_at")[:50]


# Webhook endpoint
@method_decorator(csrf_exempt, name="dispatch")
class StripeWebhookView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        payload = request.body
        sig_header = request.META.get("HTTP_STRIPE_SIGNATURE", "")
        webhook_secret = settings.STRIPE_WEBHOOK_SECRET

        try:
            event = stripe.Webhook.construct_event(
                payload=payload, sig_header=sig_header, secret=webhook_secret
            )
        except ValueError:
            return Response(status=400)
        except stripe.error.SignatureVerificationError:
            return Response(status=400)

        # Handle the event
        if event["type"] == "payment_intent.succeeded":
            intent = event["data"]["object"]
            pi_id = intent["id"]
            metadata = intent.get("metadata", {})
            order_id = metadata.get("order_id")
            if order_id:
                try:
                    order = Order.objects.get(id=order_id)
                    order.status = Order.STATUS_PAID
                    order.save(update_fields=["status"])
                except Order.DoesNotExist:
                    # optionally log
                    pass
            else:
                # fallback: try to find by stripe_payment_intent_id
                try:
                    order = Order.objects.get(stripe_payment_intent_id=pi_id)
                    order.status = Order.STATUS_PAID
                    order.save(update_fields=["status"])
                except Order.DoesNotExist:
                    pass

        # handle other event types as needed

        return Response({"received": True})
