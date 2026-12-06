# Pre-Launch Checklist

Mark each item `[x]` when verified. Items marked `MANUAL` require your action in external dashboards.

## Secrets
- [ ] No hardcoded secrets in code or Git history (run `/secret-scan`)
- [ ] `.env` is in `.gitignore` and `.env.example` has placeholders only
- [ ] No secrets in public-prefixed variables (`VITE_`, `NEXT_PUBLIC_`, `REACT_APP_`, `PUBLIC_`)
- [ ] Separate dev and prod keys with least-privilege scopes
- [ ] `MANUAL` Production environment variables added in hosting dashboard
- [ ] `MANUAL` Spending limits and billing/usage alerts enabled on all paid APIs

## Data
- [ ] All important data stored in a managed database (no `localStorage`/in-memory/local files)
- [ ] User uploads stored in object storage (not app server disk)
- [ ] Schema changes managed via migrations; constraints and transactions in place
- [ ] Dev and prod databases are strictly separate
- [ ] `MANUAL` Automatic backups and point-in-time recovery (PITR) enabled
- [ ] `MANUAL` At least one restore test completed and logged in `docs/BACKUP-AND-RECOVERY.md`

## Security
- [ ] Trusted auth provider configured (no custom password storage)
- [ ] Server-side authorization and Row Level Security (RLS) enforced on every route/table
- [ ] Server-side input validation and parameterized queries/ORM on all endpoints
- [ ] XSS protections in place (no raw user HTML injection)
- [ ] CORS restricted to your own domains on authenticated APIs (no `*`)
- [ ] Rate limiting enabled on login, signup, password reset, and expensive endpoints
- [ ] HTTPS enforced; session cookies use `HttpOnly`, `Secure`, `SameSite`; security headers set
- [ ] File upload type/size limits enforced on server
- [ ] Admin routes protected on the server

## Quality
- [ ] Loading, empty, and error states implemented on all data-fetching views
- [ ] Friendly user errors; detailed errors logged on server only (no secrets/PII in logs)
- [ ] Mobile-first responsive layout and basic accessibility (labels, `alt`, keyboard, contrast)
- [ ] Unique titles/descriptions, Open Graph tags, `sitemap.xml`, `robots.txt`, favicon, custom 404
- [ ] Privacy Policy and Terms of Service pages live (aligned with DPDP Act 2023 / GDPR as applicable)
- [ ] `console.log`, dead code, and unused packages removed

## Operations
- [ ] `MANUAL` 2FA enabled on GitHub, hosting, database, domain registrar, and email accounts
- [ ] `MANUAL` Custom domain configured with valid HTTPS certificate
- [ ] `MANUAL` Uptime monitoring and error tracking configured
- [ ] `MANUAL` Hosting billing alerts enabled
- [ ] Rollback plan documented and verified in `README.md`
