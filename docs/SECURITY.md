# Security & Secret Handling

## How Secrets Are Handled
- All secrets (API keys, database passwords, session secrets, webhook secrets) live in environment variables only — never in source code, comments, or client-side bundles.
- Local development uses `.env` (gitignored). `.env.example` documents variable names with placeholder values only.
- Development and production use separate keys with least-privilege permissions.
- Secret keys are accessed only in server-side code, API routes, or serverless functions.

## Public vs. Secret Keys
- **Public-by-design keys** (e.g., `PUBLIC_*`, `NEXT_PUBLIC_*`, `VITE_*`, Supabase anon key, Stripe publishable key, Firebase web config): Safe to expose to the browser **only** when paired with domain/referrer restrictions and server-side Row Level Security (RLS).
- **Secret keys** (e.g., `DATABASE_URL`, `AUTH_SECRET`, `API_SECRET_KEY`, `EMAIL_API_KEY`, service-role keys): **Server only.** Never prefix with `PUBLIC_`, `NEXT_PUBLIC_`, `VITE_`, or `REACT_APP_`.

## If a Key Leaks (Incident Procedure)
1. **Revoke and rotate immediately:** Go to the provider's dashboard, revoke/delete the exposed key, and generate a new one.
2. **Check usage logs:** Inspect billing, API logs, and audit trails for unauthorized requests or unexpected spend.
3. **Update environment variables:** Replace the key in your hosting dashboard (and local `.env`), ensuring dev and prod remain separate.
4. **Redeploy:** Trigger a fresh deployment so running servers pick up the new key.
5. **Clean up code & history:** Remove the secret from code. If it was committed to Git, assume it is permanently compromised even after removal (rotation is mandatory).
