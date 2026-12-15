import csv, hmac, io
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, services as svc
from .db import Base, engine, get_db
from .models import User, OtpCode, Business, Customer, Transaction
from .pdf import build_statement_pdf
from .schemas import OtpRequest, OtpVerify, BusinessIn, CustomerIn, TxnIn
from .security import normalize_phone, new_otp, hash_otp, make_token, current_user

Base.metadata.create_all(engine)
app = FastAPI(title="Khata API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)


# ---------- helpers ----------
def get_business(db: Session, user: User) -> Business:
    b = db.scalar(select(Business).where(Business.owner_id == user.id))
    if not b:
        b = Business(owner_id=user.id)
        db.add(b); db.commit()
    return b


def own_customer(db: Session, user: User, cid: int) -> Customer:
    b = get_business(db, user)
    c = db.get(Customer, cid)
    if not c or c.business_id != b.id or c.deleted_at:
        raise HTTPException(404, "Customer not found")
    return c


def customer_out(db: Session, c: Customer) -> dict:
    bal = svc.customer_balance(db, c.id)
    return {"id": c.id, "name": c.name, "phone": c.phone,
            "due_date": c.due_date, "balance": bal / 100,
            "owes_you": bal > 0}


def txn_out(t: Transaction) -> dict:
    return {"id": t.id, "kind": t.kind, "amount": t.amount_paise / 100, "note": t.note,
            "txn_date": t.txn_date, "created_at": t.created_at}


# ---------- auth ----------
@app.post("/auth/request-otp")
def request_otp(body: OtpRequest, db: Session = Depends(get_db)):
    if not config.DEV_MODE:
        raise HTTPException(503, "Phone OTP delivery is not configured for this deployment.")
    phone = normalize_phone(body.phone)
    recent = db.scalar(select(OtpCode).where(OtpCode.phone == phone).order_by(OtpCode.id.desc()))
    now = datetime.now(timezone.utc)
    if recent and recent.expires_at.replace(tzinfo=timezone.utc) - timedelta(seconds=config.OTP_TTL_SECONDS - 30) > now:
        raise HTTPException(429, "Please wait 30 seconds before requesting another OTP")
    code = new_otp()
    db.add(OtpCode(phone=phone, code_hash=hash_otp(phone, code),
                   expires_at=now + timedelta(seconds=config.OTP_TTL_SECONDS)))
    db.commit()
    # TODO: send via SMS provider (DLT-registered OTP template)
    return {"delivery": "development", "dev_otp": code}


@app.post("/auth/verify-otp")
def verify_otp(body: OtpVerify, db: Session = Depends(get_db)):
    phone = normalize_phone(body.phone)
    otp = db.scalar(select(OtpCode).where(OtpCode.phone == phone, OtpCode.used.is_(False))
                    .order_by(OtpCode.id.desc()))
    if not otp or otp.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(400, "OTP expired, request a new one")
    if otp.attempts >= config.OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many attempts, request a new OTP")
    otp.attempts += 1
    if not hmac.compare_digest(otp.code_hash, hash_otp(phone, body.otp)):
        db.commit()
        raise HTTPException(400, "Wrong OTP")
    otp.used = True
    user = db.scalar(select(User).where(User.phone == phone))
    new = user is None
    if new:
        user = User(phone=phone); db.add(user); db.flush()
    db.commit()
    get_business(db, user)
    return {"token": make_token(user.id), "new_user": new, "plan": user.plan}


# ---------- business ----------
@app.get("/business")
def read_business(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    return {"id": b.id, "name": b.name, "category": b.category, "language": b.language,
            "upi_id": b.upi_id, "plan": user.plan}


@app.put("/business")
def update_business(body: BusinessIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    for k, v in body.model_dump().items():
        setattr(b, k, v)
    db.commit()
    return read_business(user, db)


# ---------- customers ----------
@app.post("/customers", status_code=201)
def add_customer(body: CustomerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    phone = normalize_phone(body.phone) if body.phone else None
    c = Customer(business_id=b.id, name=body.name.strip(), phone=phone, due_date=body.due_date)
    db.add(c); db.flush()
    svc.audit(db, user.id, "create", "customer", c.id)
    db.commit()
    return customer_out(db, c)


@app.put("/customers/{cid}")
def update_customer(cid: int, body: CustomerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    customer = own_customer(db, user, cid)
    before = {"name": customer.name, "phone": customer.phone, "due_date": str(customer.due_date) if customer.due_date else None}
    customer.name = body.name
    customer.phone = normalize_phone(body.phone) if body.phone else None
    customer.due_date = body.due_date
    svc.audit(db, user.id, "update", "customer", customer.id, {
        "before": before,
        "after": {"name": customer.name, "phone": customer.phone, "due_date": str(customer.due_date) if customer.due_date else None},
    })
    db.commit()
    return customer_out(db, customer)


@app.get("/customers")
def list_customers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    rows = db.scalars(select(Customer).where(Customer.business_id == b.id, Customer.deleted_at.is_(None))
                      .order_by(Customer.name)).all()
    return [customer_out(db, c) for c in rows]


@app.get("/transactions")
def list_transactions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    rows = db.scalars(
        select(Transaction)
        .join(Customer)
        .where(
            Customer.business_id == b.id,
            Customer.deleted_at.is_(None),
            Transaction.deleted_at.is_(None),
        )
        .order_by(Transaction.txn_date.desc(), Transaction.id.desc())
    ).all()
    return [
        {
            **txn_out(txn),
            "customer_id": txn.customer_id,
            "customer_name": txn.customer.name,
            "customer_phone": txn.customer.phone,
            "due_date": txn.customer.due_date,
        }
        for txn in rows
    ]


@app.get("/customers/{cid}")
def get_customer(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = own_customer(db, user, cid)
    txns = db.scalars(select(Transaction).where(Transaction.customer_id == c.id, Transaction.deleted_at.is_(None))
                      .order_by(Transaction.txn_date.desc(), Transaction.id.desc())).all()
    return {**customer_out(db, c), "transactions": [txn_out(t) for t in txns]}


@app.delete("/customers/{cid}", status_code=204)
def delete_customer(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = own_customer(db, user, cid)
    c.deleted_at = datetime.now(timezone.utc)
    svc.audit(db, user.id, "delete", "customer", c.id)
    db.commit()


# ---------- transactions ----------
@app.post("/customers/{cid}/transactions", status_code=201)
def add_txn(cid: int, body: TxnIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = own_customer(db, user, cid)
    b = get_business(db, user)
    t = Transaction(customer_id=c.id, kind=body.kind, amount_paise=svc.paise(body.amount),
                    note=body.note, txn_date=body.txn_date or date.today())
    db.add(t); db.flush()
    svc.audit(db, user.id, "create", "transaction", t.id, {"kind": t.kind, "paise": t.amount_paise})
    sms = svc.send_confirmation_sms(db, user, c) if body.send_sms else "not_requested"
    db.commit()
    return {**txn_out(t), "balance": svc.customer_balance(db, c.id) / 100, "sms": sms}


@app.put("/transactions/{tid}")
def update_txn(tid: int, body: TxnIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    txn = db.get(Transaction, tid)
    if not txn or txn.deleted_at:
        raise HTTPException(404, "Transaction not found")
    own_customer(db, user, txn.customer_id)
    before = {"kind": txn.kind, "amount_paise": txn.amount_paise, "note": txn.note, "txn_date": str(txn.txn_date)}
    txn.kind = body.kind
    txn.amount_paise = svc.paise(body.amount)
    txn.note = body.note
    if body.txn_date:
        txn.txn_date = body.txn_date
    svc.audit(db, user.id, "update", "transaction", txn.id, {
        "before": before,
        "after": {"kind": txn.kind, "amount_paise": txn.amount_paise, "note": txn.note, "txn_date": str(txn.txn_date)},
    })
    db.commit()
    return {**txn_out(txn), "balance": svc.customer_balance(db, txn.customer_id) / 100}


@app.delete("/transactions/{tid}", status_code=204)
def delete_txn(tid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(Transaction, tid)
    if not t or t.deleted_at:
        raise HTTPException(404, "Transaction not found")
    own_customer(db, user, t.customer_id)  # ownership check
    t.deleted_at = datetime.now(timezone.utc)  # soft delete only
    svc.audit(db, user.id, "delete", "transaction", t.id, {"kind": t.kind, "paise": t.amount_paise})
    db.commit()


# ---------- dashboard & reports ----------
@app.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = get_business(db, user)
    custs = db.scalars(select(Customer).where(Customer.business_id == b.id, Customer.deleted_at.is_(None))).all()
    bals = [svc.customer_balance(db, c.id) for c in custs]
    used = svc.sms_used_this_month(db, user.id)
    return {
        "to_receive": sum(x for x in bals if x > 0) / 100,
        "to_give": -sum(x for x in bals if x < 0) / 100,
        "customers": len(custs),
        "sms_used_this_month": used,
        "sms_limit": config.FREE_SMS_PER_MONTH if user.plan == "free" else None,
    }


@app.get("/customers/{cid}/statement.csv")
def statement_csv(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = own_customer(db, user, cid)
    txns = db.scalars(select(Transaction).where(Transaction.customer_id == c.id, Transaction.deleted_at.is_(None))
                      .order_by(Transaction.txn_date, Transaction.id)).all()
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Date", "Type", "Given (udhar)", "Received (jama)", "Note", "Running balance"])
    run = 0
    for t in txns:
        run += t.amount_paise if t.kind == "given" else -t.amount_paise
        note = t.note or ""
        if note.startswith(("=", "+", "-", "@", "\t", "\r")):
            note = "'" + note
        w.writerow([t.txn_date, t.kind,
                    f"{t.amount_paise/100:.2f}" if t.kind == "given" else "",
                    f"{t.amount_paise/100:.2f}" if t.kind == "received" else "",
                    note, f"{run/100:.2f}"])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="statement-{c.id}.csv"'})


@app.get("/customers/{cid}/statement.pdf")
def statement_pdf(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = own_customer(db, user, cid)
    b = get_business(db, user)
    txns = db.scalars(select(Transaction).where(Transaction.customer_id == c.id, Transaction.deleted_at.is_(None))
                      .order_by(Transaction.txn_date, Transaction.id)).all()
    pdf = build_statement_pdf(b.name, c.name, c.phone, txns)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="statement-{c.id}.pdf"'})


@app.get("/health")
def health():
    return {"ok": True}
