from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from threading import RLock
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(title="AfricaPay Infrastructure API", version="0.1.0")
WEBHOOK_SECRET = os.getenv("AFRICAPAY_WEBHOOK_SECRET", "dev-only-change-me")


class PaymentStatus(str, Enum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class MerchantCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    country: str = Field(default="GA", min_length=2, max_length=2, pattern="^[A-Z]{2}$")
    currency: str = Field(default="XAF", min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    commission_bps: int = Field(default=500, ge=0, le=3000)


class PaymentCreate(BaseModel):
    merchant_id: str
    order_reference: str = Field(min_length=1, max_length=128)
    amount: int = Field(gt=0, le=100_000_000, description="Montant en unité mineure; XAF sans décimales")
    currency: str = Field(default="XAF", min_length=3, max_length=3)
    country: str = Field(default="GA", min_length=2, max_length=2)
    payment_method: str = Field(pattern="^(AIRTEL_MONEY|MOOV_MONEY|MTN_MOMO|ORANGE_MONEY|SANDBOX)$")
    metadata: dict[str, Any] = Field(default_factory=dict)


@dataclass
class Merchant:
    id: str
    name: str
    country: str
    currency: str
    commission_bps: int
    created_at: int = field(default_factory=lambda: int(time.time()))


@dataclass
class Payment:
    id: str
    merchant_id: str
    order_reference: str
    amount: int
    currency: str
    country: str
    payment_method: str
    commission: int
    merchant_net: int
    status: PaymentStatus = PaymentStatus.PENDING
    provider_reference: str | None = None
    created_at: int = field(default_factory=lambda: int(time.time()))
    updated_at: int = field(default_factory=lambda: int(time.time()))
    metadata: dict[str, Any] = field(default_factory=dict)


class Store:
    def __init__(self) -> None:
        self.lock = RLock()
        self.merchants: dict[str, Merchant] = {}
        self.payments: dict[str, Payment] = {}
        self.idempotency: dict[tuple[str, str], str] = {}
        self.events: list[dict[str, Any]] = []

    def event(self, kind: str, payment: Payment, details: dict[str, Any] | None = None) -> None:
        self.events.append({"id": str(uuid.uuid4()), "type": kind, "payment_id": payment.id,
                            "merchant_id": payment.merchant_id, "created_at": int(time.time()),
                            "details": details or {}})


store = Store()


def as_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, Merchant):
        return {"id": obj.id, "name": obj.name, "country": obj.country,
                "currency": obj.currency, "commission_bps": obj.commission_bps,
                "created_at": obj.created_at}
    return {"id": obj.id, "merchant_id": obj.merchant_id, "order_reference": obj.order_reference,
            "amount": obj.amount, "currency": obj.currency, "country": obj.country,
            "payment_method": obj.payment_method, "commission": obj.commission,
            "merchant_net": obj.merchant_net, "status": obj.status.value,
            "provider_reference": obj.provider_reference, "created_at": obj.created_at,
            "updated_at": obj.updated_at, "metadata": obj.metadata}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "africapay-api", "mode": "sandbox"}


@app.post("/v1/merchants", status_code=201)
def create_merchant(payload: MerchantCreate) -> dict[str, Any]:
    with store.lock:
        merchant = Merchant(id=f"mer_{uuid.uuid4().hex[:16]}", **payload.model_dump())
        store.merchants[merchant.id] = merchant
        return as_dict(merchant)


@app.get("/v1/merchants/{merchant_id}")
def get_merchant(merchant_id: str) -> dict[str, Any]:
    merchant = store.merchants.get(merchant_id)
    if not merchant:
        raise HTTPException(404, "Merchant not found")
    return as_dict(merchant)


@app.post("/v1/payment-intents", status_code=201)
def create_payment(payload: PaymentCreate, idempotency_key: str = Header(..., alias="Idempotency-Key")) -> dict[str, Any]:
    if len(idempotency_key) < 8 or len(idempotency_key) > 128:
        raise HTTPException(400, "Idempotency-Key must contain 8 to 128 characters")
    with store.lock:
        merchant = store.merchants.get(payload.merchant_id)
        if not merchant:
            raise HTTPException(404, "Merchant not found")
        if payload.currency != merchant.currency or payload.country != merchant.country:
            raise HTTPException(422, "Payment currency/country does not match merchant configuration")
        idem = (merchant.id, idempotency_key)
        existing_id = store.idempotency.get(idem)
        if existing_id:
            existing = store.payments[existing_id]
            if (existing.order_reference, existing.amount, existing.currency, existing.payment_method) != (
                payload.order_reference, payload.amount, payload.currency, payload.payment_method
            ):
                raise HTTPException(409, "Idempotency key already used with different payment data")
            return as_dict(existing)
        commission = int((Decimal(payload.amount) * Decimal(merchant.commission_bps) / Decimal(10_000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        payment = Payment(id=f"pay_{uuid.uuid4().hex[:20]}", merchant_id=merchant.id,
                          order_reference=payload.order_reference, amount=payload.amount,
                          currency=payload.currency, country=payload.country,
                          payment_method=payload.payment_method, commission=commission,
                          merchant_net=payload.amount - commission, metadata=payload.metadata)
        store.payments[payment.id] = payment
        store.idempotency[idem] = payment.id
        store.event("payment.created", payment)
        return as_dict(payment)


@app.post("/v1/sandbox/payments/{payment_id}/complete")
def sandbox_complete(payment_id: str, outcome: str = "success") -> dict[str, Any]:
    if outcome not in {"success", "failure"}:
        raise HTTPException(422, "outcome must be success or failure")
    with store.lock:
        payment = store.payments.get(payment_id)
        if not payment:
            raise HTTPException(404, "Payment not found")
        if payment.status in {PaymentStatus.SUCCEEDED, PaymentStatus.FAILED}:
            return as_dict(payment)
        payment.status = PaymentStatus.SUCCEEDED if outcome == "success" else PaymentStatus.FAILED
        payment.provider_reference = f"sbx_{secrets.token_hex(8)}"
        payment.updated_at = int(time.time())
        store.event("payment.succeeded" if outcome == "success" else "payment.failed", payment)
        return as_dict(payment)


def webhook_signature(body: bytes) -> str:
    return hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


@app.post("/v1/webhooks/sandbox")
async def sandbox_webhook(request: Request, x_africapay_signature: str = Header(...)) -> dict[str, Any]:
    body = await request.body()
    expected = webhook_signature(body)
    if not hmac.compare_digest(expected, x_africapay_signature):
        raise HTTPException(401, "Invalid webhook signature")
    try:
        payload = await request.json()
        payment_id = payload["payment_id"]
        outcome = payload["outcome"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Invalid webhook payload") from None
    if outcome not in {"success", "failure"}:
        raise HTTPException(422, "Invalid outcome")
    return sandbox_complete(payment_id, outcome)


@app.get("/v1/payments/{payment_id}")
def get_payment(payment_id: str) -> dict[str, Any]:
    payment = store.payments.get(payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    return as_dict(payment)


@app.get("/v1/merchants/{merchant_id}/transactions")
def merchant_transactions(merchant_id: str) -> dict[str, Any]:
    if merchant_id not in store.merchants:
        raise HTTPException(404, "Merchant not found")
    items = [as_dict(p) for p in store.payments.values() if p.merchant_id == merchant_id]
    return {"merchant_id": merchant_id, "count": len(items), "transactions": items,
            "totals": {"gross": sum(p.amount for p in store.payments.values() if p.merchant_id == merchant_id and p.status == PaymentStatus.SUCCEEDED),
                       "commission": sum(p.commission for p in store.payments.values() if p.merchant_id == merchant_id and p.status == PaymentStatus.SUCCEEDED),
                       "merchant_net": sum(p.merchant_net for p in store.payments.values() if p.merchant_id == merchant_id and p.status == PaymentStatus.SUCCEEDED)}}


@app.get("/v1/events")
def list_events() -> dict[str, Any]:
    return {"count": len(store.events), "events": store.events}
