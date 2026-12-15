# Khata API

## Local development

From the `backend` directory:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export DEV_MODE=1
export DATABASE_URL=sqlite:///./khata.db
export JWT_SECRET=dev-only-khata-secret-change-before-deploy
export CORS_ORIGINS=http://localhost:8080
uvicorn app.main:app --reload
```

In development only, `/auth/request-otp` returns `dev_otp` in the API response.
The browser app can then verify the code. Do not use real phone numbers or
customer data in this mode.

## Production requirements

Set `DEV_MODE=0`, a PostgreSQL `DATABASE_URL`, a random `JWT_SECRET` of at
least 32 characters, and `CORS_ORIGINS` to the exact HTTPS frontend origin.
The API refuses unsafe secret, database, and CORS defaults. Keep environment
secrets in the hosting provider, never in the frontend or this repository.

Phone OTP currently returns HTTP 503 outside development because the supplied
backend has no SMS delivery provider. Confirmation SMS is reported as
`provider_unconfigured` and is not logged or counted as sent. Configure an
approved SMS provider and its Indian DLT templates before enabling real phone
login or customer messages.

Run API tests from this directory with `pytest -q`. The schema is created with
SQLAlchemy `create_all`; use a proper migration strategy before applying
future schema changes to production data.
