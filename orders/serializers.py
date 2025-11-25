# orders/serializers.py
from rest_framework import serializers
from .models import Order, OrderItem

class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ("product_name", "unit_price_cents", "quantity", "line_total_cents")

class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True)
    class Meta:
        model = Order
        fields = ("id", "user", "total_amount_cents", "currency", "status", "stripe_payment_intent_id", "items", "created_at")
        read_only_fields = ("status", "stripe_payment_intent_id", "created_at")
