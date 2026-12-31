import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.main import app, store, WEBHOOK_SECRET

client = TestClient(app)


def setup_function():
    store.merchants.clear()
    store.payments.clear()
    store.idempotency.clear()
    store.events.clear()


def merchant():
    response = client.post("/v1/merchants", json={"name": "Drama Demo", "country": "GA", "currency": "XAF", "commission_bps": 500})
    assert response.status_code == 201
    return response.json()


def payment(merchant_id, key="order-key-0001", amount=1500):
    return client.post("/v1/payment-intents", headers={"Idempotency-Key": key}, json={
        "merchant_id": merchant_id, "order_reference": "episode-order-1", "amount": amount,
        "currency": "XAF", "country": "GA", "payment_method": "SANDBOX"
    })


def test_health():
    assert client.get("/health").json()["mode"] == "sandbox"


def test_payment_commission_and_idempotency():
    m = merchant()
    first = payment(m["id"])
    second = payment(m["id"])
    assert first.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert first.json()["commission"] == 75
    assert first.json()["merchant_net"] == 1425


def test_idempotency_conflict():
    m = merchant()
    payment(m["id"])
    assert payment(m["id"], amount=2000).status_code == 409


def test_successful_payment_appears_in_merchant_totals():
    m = merchant()
    p = payment(m["id"]).json()
    done = client.post(f"/v1/sandbox/payments/{p['id']}/complete").json()
    assert done["status"] == "SUCCEEDED"
    totals = client.get(f"/v1/merchants/{m['id']}/transactions").json()["totals"]
    assert totals == {"gross": 1500, "commission": 75, "merchant_net": 1425}


def test_failed_payment_not_counted_in_settlement_totals():
    m = merchant()
    p = payment(m["id"]).json()
    client.post(f"/v1/sandbox/payments/{p['id']}/complete?outcome=failure")
    totals = client.get(f"/v1/merchants/{m['id']}/transactions").json()["totals"]
    assert totals == {"gross": 0, "commission": 0, "merchant_net": 0}


def test_webhook_signature_required():
    m = merchant()
    p = payment(m["id"]).json()
    body = json.dumps({"payment_id": p["id"], "outcome": "success"}).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    response = client.post("/v1/webhooks/sandbox", content=body, headers={"content-type": "application/json", "x-africapay-signature": sig})
    assert response.status_code == 200
    assert response.json()["status"] == "SUCCEEDED"


def test_invalid_webhook_signature_rejected():
    response = client.post("/v1/webhooks/sandbox", content=b'{"payment_id":"x","outcome":"success"}', headers={"content-type": "application/json", "x-africapay-signature": "bad"})
    assert response.status_code == 401


def test_merchant_currency_must_match():
    m = merchant()
    response = client.post("/v1/payment-intents", headers={"Idempotency-Key": "another-key-000"}, json={
        "merchant_id": m["id"], "order_reference": "x", "amount": 1000,
        "currency": "USD", "country": "GA", "payment_method": "SANDBOX"
    })
    assert response.status_code == 422
