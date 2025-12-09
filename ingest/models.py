from django.db import models

# Create your models here.


class Order(models.Model):
    CHARGED = "CHARGED"
    REFUNDED = "REFUNDED"
    CREATED = "CREATED"
    DISPUTED = "DISPUTED"

    STATES = [
        (CREATED, "Created"),
        (CHARGED, "Charged"),
        (REFUNDED, "Refunded"),
        (DISPUTED, "Disputed"),
    ]
    id = models.BigAutoField(primary_key=True)
    state = models.TextField(choices=STATES)


class ProviderEvent(models.Model):
    CHARGE_SUCCEEDED = "charge.succeeded"
    REFUND_CREATED = "refund.created"
    DISPUTE_OPENED = "dispute.opened"

    EVENT_TYPE_CHOICES = [
        (CHARGE_SUCCEEDED, CHARGE_SUCCEEDED),
        (REFUND_CREATED, REFUND_CREATED),
        (DISPUTE_OPENED, DISPUTE_OPENED),
    ]
    provider_event_id = models.TextField(null=False, primary_key=True)
    event_type = models.TextField(choices=EVENT_TYPE_CHOICES, null=False)
    order = models.ForeignKey(Order, on_delete=models.PROTECT)
    processed = models.BooleanField(default=False)
