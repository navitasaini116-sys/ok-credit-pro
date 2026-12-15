import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from . import config
from .models import User, Customer, Transaction, SmsLog, AuditLog

def paise(rupees: Decimal | float | int) -> int:
    rounded = Decimal(str(rupees)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(rounded * 100)


def audit(db: Session, user_id: int, action: str, entity: str, entity_id: int, detail: dict | None = None):
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id,
                    detail=json.dumps(detail) if detail else None))


def customer_balance(db: Session, customer_id: int) -> int:
    """Positive = customer owes the shopkeeper (given - received), in paise."""
    given = db.scalar(select(func.coalesce(func.sum(Transaction.amount_paise), 0)).where(
        Transaction.customer_id == customer_id, Transaction.kind == "given", Transaction.deleted_at.is_(None)))
    received = db.scalar(select(func.coalesce(func.sum(Transaction.amount_paise), 0)).where(
        Transaction.customer_id == customer_id, Transaction.kind == "received", Transaction.deleted_at.is_(None)))
    return given - received


def sms_used_this_month(db: Session, user_id: int) -> int:
    n = datetime.now(timezone.utc)
    start = n.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count(SmsLog.id)).where(SmsLog.user_id == user_id, SmsLog.sent_at >= start)) or 0


def send_confirmation_sms(db: Session, user: User, customer: Customer) -> str:
    """Report that SMS delivery is unavailable until a provider is configured."""
    if not customer.phone:
        return "skipped_no_phone"
    if user.plan == "free" and sms_used_this_month(db, user.id) >= config.FREE_SMS_PER_MONTH:
        return "skipped_quota"
    return "provider_unconfigured"
