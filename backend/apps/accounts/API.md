# Accounts API

Base URL: `/api/accounts/`. JSON requests use `Content-Type: application/json`. Protected routes require `Authorization: Bearer <access>`.

| Method and URL | Authentication | Request JSON | Success |
| --- | --- | --- | --- |
| `POST /register/` | None | `{"email":"person@example.com","password":"...","password_confirm":"..."}` | `201`: message and safe `{id,email}`; account remains inactive until verified |
| `POST /verify-email/` | None | `{"email":"person@example.com","token":"..."}` | `200`: verified message |
| `POST /resend-verification/` | None | `{"email":"person@example.com"}` | `200`: generic message whether or not a matching unverified account exists |
| `POST /login/` | None | `{"email":"person@example.com","password":"..."}` | `200`: `{access,refresh}` |
| `POST /token/refresh/` | Refresh token in body | `{"refresh":"..."}` | `200`: new access and rotated refresh; prior refresh is revoked |
| `POST /logout/` | Access token | `{"refresh":"..."}` | `204`: refresh token revoked; it must belong to authenticated user |
| `GET /me/` | Access token | — | `200`: safe profile (`id,email,first_name,last_name,date_joined`) |
| `PATCH /me/` | Access token | Any of `{"first_name":"...","last_name":"..."}` | `200`: updated safe profile |
| `POST /change-password/` | Access token | `{"current_password":"...","new_password":"..."}` | `200`: success message |
| `POST /password-reset/request/` | None | `{"email":"person@example.com"}` | `200`: generic message to prevent account enumeration |
| `POST /password-reset/confirm/` | None | `{"email":"person@example.com","token":"...","new_password":"..."}` | `200`: password reset message |

Validation failures return `400` with field errors. Invalid credentials and unverified accounts have the same login error. Expired, invalid, or used email/password tokens return `400`; unauthenticated protected requests return `401`; throttled requests return `429`. Registration and sensitive public endpoints have IP based DRF throttles (5/minute for login; 5/hour for other sensitive endpoints). The default Django cache is process-local; use a shared Redis cache in a multi-worker deployment to make throttles consistent across workers.

The OpenAPI document is available at `/api/schema/` and Swagger UI at `/api/docs/`.

## Security and deployment behavior

Verification and reset tokens are generated from 32 cryptographically random bytes, sent only by email, and stored as SHA-256 digests with an expiry and used timestamp. Resending invalidates prior outstanding tokens. The digest is appropriate here because the token has high entropy; unlike a human password, it does not need a slow password hash. A database leak alone does not reveal usable tokens. Use a real configured email backend in deployment through `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` or `EMAIL_USE_SSL`, and `DEFAULT_FROM_EMAIL`. Development defaults to Django's console backend.

Access JWTs last 10 minutes and are stateless, so logout cannot immediately invalidate an already issued access token. Refresh JWTs last one day, rotate on use, and blacklist the previous value. Password changes/reset blacklist all outstanding refresh tokens; password-hash revocation checking also rejects access tokens issued with the prior password. Simple JWT signs tokens with Django's secret key, which must be secret and stable across application instances.
