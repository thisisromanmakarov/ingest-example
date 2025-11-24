from unittest.mock import patch
from django.http import HttpResponse
from uuid import uuid4
import json
from django.test import TestCase
from http import HTTPStatus
from typing import cast
from django.conf import settings

from ingest.models import Order, ProviderEvent
from ingest.views import generate_signature


@patch("ingest.views.ingest_task")
class PaymentWebhookTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.order = Order.objects.create(state=Order.CREATED)
        self.header = f"HTTP_{settings.INGEST_CHECK_HEADER}".replace("-", "_")

    def test_webhook_hmac_check(self, _):
        payload = json.dumps(
            {
                "provider_event_id": str(uuid4()),
                "event_type": "charge.succeeded",
                "order": self.order.id,
            }
        ).encode()

        request_signature = generate_signature(payload)
        request_headers_correct_signature = {self.header: request_signature}

        resp_correct_signature = cast(
            HttpResponse,
            self.client.post(
                "/v1/webhooks/payment",
                data=payload,
                content_type="application/json",
                **request_headers_correct_signature,
            ),
        )
        self.assertEqual(resp_correct_signature.status_code, HTTPStatus.OK)

        request_headers_incorrect_signature = {
            f"HTTP_{settings.INGEST_CHECK_HEADER}": str(uuid4())
        }
        resp_incorrect_signature = cast(
            HttpResponse,
            self.client.post(
                "/v1/webhooks/payment",
                data=payload,
                content_type="application/json",
                **request_headers_incorrect_signature,
            ),
        )

        self.assertEqual(resp_incorrect_signature.status_code,
                         HTTPStatus.UNAUTHORIZED)

    def test_event_saved(self, _):
        """
        Проверяем, что событие сохраняется в базу данных
        """

        event_id = str(uuid4())
        payload = json.dumps(
            {
                "event_type": "charge.succeeded",
                "order": self.order.id,
                "provider_event_id": event_id,
            }
        ).encode()
        request_signature = generate_signature(payload)
        request_headers = {self.header: request_signature}

        self.client.post(
            "/v1/webhooks/payment",
            data=payload,
            content_type="application/json",
            **request_headers,
        )

        self.client.post(
            "/v1/webhooks/payment",
            data=payload,
            content_type="application/json",
            **request_headers,
        )

        self.assertEqual(
            ProviderEvent.objects.filter(provider_event_id=event_id).count(), 1
        )

    def test_schedule_ingest(self, ingest_task):
        event_id = str(uuid4())
        payload = json.dumps(
            {
                "provider_event_id": event_id,
                "event_type": "charge.succeeded",
                "order": self.order.id,
            }
        ).encode()
        signature = generate_signature(payload)

        request_headers = {self.header: signature}

        self.client.post(
            "/v1/webhooks/payment",
            data=payload,
            content_type="application/json",
            **request_headers,
        )
        ingest_task.delay.assert_called_with(event_id)
