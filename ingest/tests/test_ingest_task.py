from http import HTTPStatus
import celery
import random
from uuid import uuid4
from requests import HTTPError, Response

from django.test import TestCase

from ingest.models import Order, ProviderEvent

from ingest.tasks import ingest_task

from unittest.mock import patch


@patch("ingest.tasks.requests_session")
class IngestTaskTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.order = Order.objects.create(state=Order.CREATED)
        self.event = ProviderEvent.objects.create(
            provider_event_id=str(uuid4()),
            event_type=ProviderEvent.REFUND_CREATED,
            order=self.order,
        )

    def test_downstream_called_once(self, requests_session):
        ingest_task(self.event.provider_event_id)
        ingest_task(self.event.provider_event_id)
        requests_session.post.assert_called_once()

    def test_retry_on_http_error(self, requests_session):
        err_response = Response()
        err_response.status_code = int(
            random.choice(
                [
                    HTTPStatus.TOO_MANY_REQUESTS,
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    HTTPStatus.NOT_IMPLEMENTED,
                    HTTPStatus.BAD_GATEWAY,
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    HTTPStatus.GATEWAY_TIMEOUT,
                    HTTPStatus.HTTP_VERSION_NOT_SUPPORTED,
                    HTTPStatus.VARIANT_ALSO_NEGOTIATES,
                    HTTPStatus.INSUFFICIENT_STORAGE,
                    HTTPStatus.LOOP_DETECTED,
                    HTTPStatus.NOT_EXTENDED,
                    HTTPStatus.NETWORK_AUTHENTICATION_REQUIRED,
                ]
            )
        )
        requests_session.post().raise_for_status.side_effect = HTTPError(
            response=err_response
        )
        with self.assertRaises(celery.exceptions.Retry):
            ingest_task(self.event.provider_event_id)

    def test_refund_before_charge(self, _):
        ingest_task(self.event.provider_event_id)

        self.event = ProviderEvent.objects.create(
            provider_event_id=str(uuid4()),
            event_type=ProviderEvent.CHARGE_SUCCEEDED,
            order=self.order,
        )
        ingest_task(self.event.provider_event_id)

        self.order.refresh_from_db()

        self.assertEqual(self.order.state, Order.REFUNDED)
