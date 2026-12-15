# OK Credit Pro

This static site uses Supabase for authentication and persistent, per-user
customer, credit-entry, and payment-entry data. Never put a Supabase
`service_role` key in this repository or in browser code.

## Connect a Supabase project

1. Create a Supabase project and open its SQL Editor.
2. Run [`supabase/schema.sql`](supabase/schema.sql). The tables use row-level
   security so each signed-in user can access only their own rows.
3. In **Project Settings → API**, copy the project URL and the publishable
   `anon` key. Add them to `supabase-config.js` as `url` and `anonKey`. The
   publishable anon key is intended for browser use; the service-role key is
   secret and must never be exposed.
4. In Supabase Authentication settings, set the site URL to your GitHub Pages
   URL and allow that URL as a redirect URL. Email confirmation may need to be
   enabled for new accounts.
5. Deploy the site over HTTPS. Sign up with a test account, confirm the email
   if required, then sign in.

The previous browser-only demo records are not imported automatically. Add
customers and ledger entries to the connected workspace after setup.

Customer records, transaction amounts, and contact details are sensitive
financial data. Use fictional data until you have reviewed applicable privacy,
security, retention, and financial regulations. This starter is not a payment
processor, credit bureau, or messaging service. Payment collection, automated
SMS/WhatsApp reminders, and production compliance require separately selected
providers and server-side integration.
