from base64 import b64encode
import json
import hashlib
import hmac
import requests
from uuid import uuid4

# Простой клиент для live-тестирования сервиса
INGEST_SECRET = "test-secret"
BASE_URL = "http://localhost:8000"


def generate_signature(payload: bytes) -> str:
    return b64encode(
        hmac.new(
            str(INGEST_SECRET).encode(),
            payload,
            hashlib.sha256,
        ).digest()
    ).decode()


event_id = str(uuid4())
payload = json.dumps(
    {
        "provider_event_id": event_id,
        "event_type": "charge.succeeded",
        "order": 1,
    }
).encode()
signature = generate_signature(payload)
print("signature is: ", signature)
print("event_id is: ", event_id)
response = requests.post(
    f"{BASE_URL}/v1/webhooks/payment",
    data=payload,
    headers={
        "Content-Type": "application/json",
        "CHECK-HEADER": signature,
    },
)
print("Received response: ", response)
