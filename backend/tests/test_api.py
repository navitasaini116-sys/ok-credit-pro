import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
os.environ["DEV_MODE"] = "1"
os.environ["JWT_SECRET"] = "test-secret-with-more-than-thirty-two-characters"

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def login(phone="9876543210"):
    otp = client.post("/auth/request-otp", json={"phone": phone}).json()["dev_otp"]
    response = client.post("/auth/verify-otp", json={"phone": phone, "otp": otp}).json()
    return {"Authorization": f"Bearer {response['token']}"}


def test_auth_wrong_otp_and_flow():
    requested = client.post("/auth/request-otp", json={"phone": "9000000001"}).json()["dev_otp"]
    wrong_code = f"{(int(requested) + 1) % 1_000_000:06d}"
    assert client.post("/auth/verify-otp", json={"phone": "9000000001", "otp": wrong_code}).status_code == 400
    assert client.get("/customers").status_code == 401
    assert "Authorization" in login("9000000002")


def test_ledger_balance_dashboard_and_statement_csv():
    headers = login()
    customer_id = client.post(
        "/customers",
        json={"name": "Ramesh Kirana", "phone": "9123456780"},
        headers=headers,
    ).json()["id"]
    credit = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": "584.00", "send_sms": True},
        headers=headers,
    ).json()
    assert credit["balance"] == 584
    assert credit["sms"] == "provider_unconfigured"
    payment = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "received", "amount": "84.50"},
        headers=headers,
    ).json()
    assert payment["balance"] == 499.5
    assert len(client.get("/transactions", headers=headers).json()) == 2
    dashboard = client.get("/dashboard", headers=headers).json()
    assert dashboard["to_receive"] == 499.5 and dashboard["customers"] == 1
    assert dashboard["sms_used_this_month"] == 0
    assert "Running balance" in client.get(
        f"/customers/{customer_id}/statement.csv", headers=headers
    ).text


def test_transactions_reject_sub_paise_and_update_auditably():
    headers = login("9777777777")
    customer_id = client.post("/customers", json={"name": "A"}, headers=headers).json()["id"]
    invalid = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": "10.005"},
        headers=headers,
    )
    assert invalid.status_code == 422
    transaction = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": "10.01"},
        headers=headers,
    ).json()
    updated = client.put(
        f"/transactions/{transaction['id']}",
        json={"kind": "given", "amount": "12.51", "note": "Updated credit"},
        headers=headers,
    )
    assert updated.status_code == 200 and updated.json()["balance"] == 12.51
    payment = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "received", "amount": "5.00"},
        headers=headers,
    )
    assert payment.json()["balance"] == 7.51
    detail = client.get(f"/customers/{customer_id}", headers=headers).json()
    assert detail["transactions"][0]["kind"] == "received"


def test_soft_delete_and_tenant_isolation():
    first_user, second_user = login("9111111111"), login("9222222222")
    customer_id = client.post("/customers", json={"name": "A"}, headers=first_user).json()["id"]
    transaction_id = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": 100},
        headers=first_user,
    ).json()["id"]
    assert client.get(f"/customers/{customer_id}", headers=second_user).status_code == 404
    assert client.delete(f"/transactions/{transaction_id}", headers=second_user).status_code == 404
    assert client.delete(f"/transactions/{transaction_id}", headers=first_user).status_code == 204
    assert client.get(f"/customers/{customer_id}", headers=first_user).json()["balance"] == 0


def test_sms_is_not_claimed_or_logged_as_sent_without_a_provider():
    headers = login("9333333333")
    customer_id = client.post(
        "/customers",
        json={"name": "B", "phone": "9444444444"},
        headers=headers,
    ).json()["id"]
    result = client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": 1, "send_sms": True},
        headers=headers,
    ).json()
    assert result["sms"] == "provider_unconfigured"
    assert client.get("/dashboard", headers=headers).json()["sms_used_this_month"] == 0


def test_pdf_statement_and_customer_isolation():
    headers = login("9555555555")
    customer_id = client.post("/customers", json={"name": "Ramesh Kirana"}, headers=headers).json()["id"]
    client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "given", "amount": "1250.50", "note": "Rice + oil"},
        headers=headers,
    )
    client.post(
        f"/customers/{customer_id}/transactions",
        json={"kind": "received", "amount": "250"},
        headers=headers,
    )
    response = client.get(f"/customers/{customer_id}/statement.pdf", headers=headers)
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert len(response.content) > 1000
    other_user = login("9666666666")
    assert client.get(f"/customers/{customer_id}/statement.pdf", headers=other_user).status_code == 404
