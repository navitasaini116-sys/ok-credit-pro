# OK Credit Pro

The web app is a static frontend; the Python API must be hosted separately.
It supports phone OTP authentication, business settings, customers, credit
(`given`) and payment (`received`) entries, balances, dashboard reports, and
per-customer CSV/PDF statements.

## Local setup

1. Follow [`backend/README.md`](backend/README.md) to install and run the API in
   local development mode.
2. Set `window.KHATA_API_CONFIG.baseUrl` in `api-config.js` to the API URL.
3. Serve this folder over HTTP (for example `python -m http.server 8080`) and
   open the frontend in a browser. Local development mode returns a test OTP
   in the API response; it must never be enabled in production.

For production, deploy the API with PostgreSQL, a long random `JWT_SECRET`,
`DEV_MODE=0`, and `CORS_ORIGINS` set to the exact HTTPS frontend origin. Phone
OTP and confirmation SMS are intentionally unavailable until an SMS provider
is integrated. Never store real customer data until production authentication,
database backups, privacy, and regulatory requirements are in place.
