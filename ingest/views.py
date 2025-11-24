from django.db import IntegrityError
from .tasks import ingest_task
import hashlib
import hmac
import json
from base64 import b64encode
from http import HTTPStatus

from django import forms
from django.conf import settings
from django.http import HttpRequest, HttpResponse

from .models import ProviderEvent
import logging


def generate_signature(payload: bytes) -> str:
    return b64encode(
        hmac.new(
            str(settings.INGEST_SECRET).encode(),
            payload,
            hashlib.sha256,
        ).digest()
    ).decode()


class PaymentEventForm(forms.ModelForm):
    class Meta:
        model = ProviderEvent
        fields = "__all__"


logger = logging.getLogger(__name__)


def webhooks_payment(request: HttpRequest) -> HttpResponse:
    if request.content_type != "application/json" or not request.body:
        return HttpResponse(status=HTTPStatus.BAD_REQUEST)
    signature = request.META.get(
        f"HTTP_{settings.INGEST_CHECK_HEADER}".replace("-", "_"), ""
    )
    if signature != generate_signature(request.body):
        return HttpResponse(status=HTTPStatus.UNAUTHORIZED)

    data = json.loads(request.body.decode())
    form = PaymentEventForm(data)

    if form.is_valid():
        logging.info("Пришёл валидный запрос от провайдера: %s", request.body)
        try:
            payment_event: ProviderEvent = form.save()
        except IntegrityError:
            logger.warning(
                "Событие с таким id уже есть: %s",
                form.provider_event_id,
            )
        else:
            ingest_task.delay(payment_event.provider_event_id)
            logger.info(
                "Поставил событие %s в очередь",
                payment_event.provider_event_id,
            )
    else:
        logging.warning(
            "Пришёл невалидный запрос от провайдера: %s. Текст ошибки: %s",
            request.body,
            form.errors.as_text(),
        )
        if not form.has_error("provider_event_id"):
            return HttpResponse(status=HTTPStatus.BAD_REQUEST)

    return HttpResponse()
