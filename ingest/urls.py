from django.conf.urls import url

from . import views

urlpatterns = [
    url(r"^webhooks/payment", views.webhooks_payment, name="payment_webhook"),
]
