from http import HTTPStatus
from typing import Optional
from django.db import transaction
from celery import shared_task
from .models import ProviderEvent, Order
import requests
from django.conf import settings
import logging

logger = logging.getLogger(__name__)
requests_session = requests.Session()


def to_downstream(task, event: ProviderEvent):
    try:
        requests_session.post(
            settings.INGEST_DOWNSTREAM_URL,
            json={
                "provider_event_id": event.provider_event_id,
                "order_id": event.order.id,
                "event_type": event.event_type,
            },
            timeout=5,
        ).raise_for_status()
    except requests.HTTPError as exc:
        logger.warning(
            "При отправке события %s в downsteram, возникла ошибка: %s",
            event,
            exc,
        )
        if (
            exc.response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            or exc.response.status_code in range(500, 600)
        ):
            raise task.retry()
        raise


@shared_task(bind=True, max_retries=10, retry_backoff=True)
@transaction.atomic
def ingest_task(self, provider_event_id: str):
    provider_event: Optional[ProviderEvent] = ProviderEvent.objects.filter(
        provider_event_id=provider_event_id
    ).first()
    if not provider_event:
        logger.warning("Событие с id %s не найдена в базе", provider_event_id)
        self.retry(countdown=5)
    if provider_event.processed:
        logger.info("Событие %s уже обработано", provider_event)
        # Аналогичного эффекта можно достичь, если класть event_id в redis,
        # но redis не обеспечивает такой же надёжности
        return

    logger.info("Приступаю к отправке события %s в downsteram", provider_event)

    # select_for_update в той форме, что есть в джанге 1.11 также заблокирует
    # и вставку в ProviderEvent. Чтобы такого не было, нужно использовать
    # select for no key update. В интерфейс queryset'а эта опция добавлена в
    # поздних версиях джанги. такой хак поддерживает и работу с орм и мелкую
    # оптимизацию
    if "postgres" in settings.DATABASES.get("default", {}).get("ENGINE", ""):
        order_to_update: Order = Order.objects.raw(
            "select * from ingest_order where id = %s for no key update",
            [provider_event.order_id],
        )[0]
    else:
        order_to_update: Order = (
            Order.objects.select_for_update(nowait=True)
            .filter(id=provider_event.order.id)
            .get()
        )
    to_downstream(self, provider_event)
    if (
        provider_event.event_type == ProviderEvent.CHARGE_SUCCEEDED
        and order_to_update.state == Order.CREATED
    ):
        order_to_update.state = Order.CHARGED
    elif (
        provider_event.event_type == ProviderEvent.DISPUTE_OPENED
        and order_to_update.state in [Order.CREATED, Order.CHARGED]
    ):
        order_to_update.state = Order.DISPUTED
    elif provider_event.event_type == ProviderEvent.REFUND_CREATED:
        order_to_update.state = Order.REFUNDED

    provider_event.processed = True
    provider_event.save()
    order_to_update.save()
    logger.info("Событие %s успешно обработано", provider_event)
