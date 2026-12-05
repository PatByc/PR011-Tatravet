# Separate administrator login verification — 2026-12-05

## Assumptions checked

- The existing `User` table has one shared clinic account; the migration assigns existing users the `CLINIC` role.
- Login resolves users by unique username, while sessions refer to a user ID. This allows independent accounts and session revocation.
- The dashboard service image includes Prisma migrations and the `tsx` script runner, so an account command can run inside Railway after deployment.
- The chosen administrator login `admin` is reserved: the clinic recovery command rejects that username and targets only `CLINIC`.

## Live endpoint measurement

Ran the full Playwright suite against a locally running production build and a temporary, isolated PostgreSQL 18 instance. The database had a clinic account, a separately provisioned administrator account, and `DEMO_MODE=true` fixtures. The 11 browser scenarios all passed:

1. Private endpoints reject unauthenticated requests and cross-origin login.
2. The clinic account signs in and uses the call workflow.
3. The dashboard remains usable on a mobile viewport.
4. New-call alerts appear while the panel is open.
5. Invalid credentials do not authenticate.
6. Note conflicts and session expiration are enforced.
7. Urgent callbacks are visible in history and analytics.
8. The administrator signs in, sees no password form, and receives 403 from the password API.
9. Changing the clinic password revokes clinic sessions while an administrator session stays valid.
10. Running `account:admin` rotates the administrator password, revokes administrator sessions, and leaves the clinic session valid.
11. Running `account` resets the clinic password while the administrator session and password remain valid.

The seven Vitest files also passed, including database integration tests on the same isolated instance (35 tests). `npm run typecheck` and `npm run build` passed. No production password or production database was used. Production administrator provisioning still requires the operator to enter a secret in the Railway service shell after deployment.
