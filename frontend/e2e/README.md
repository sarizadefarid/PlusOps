# E2E testləri (Playwright)

Real brauzer (Chromium) → Vite (`:5174`) → Django (`:8001`, `config.settings.e2e`) → ayrıca `plusops_e2e` bazası.
Tətbiqin öz bazasına toxunulmur: hər işə salınmada `plusops_e2e` sıfırlanır və `seed_e2e` ilə doldurulur.

## İşə salmaq

```bash
cd frontend
npm run test:e2e            # bütün testlər (desktop + mobile)
npm run test:e2e -- auth    # yalnız auth.spec.ts
npm run test:e2e:ui         # interaktiv rejim
npm run test:e2e:report     # son hesabatı aç
```

Lokal: Docker Desktop açıq olmalıdır. `db` servisi avtomatik qaldırılır, backend `docker compose run` ilə işləyir.
CI-da `E2E_BACKEND=local` ilə Python birbaşa istifadə olunur.

## Faylllar

| Fayl | Nə yoxlayır |
|---|---|
| `auth.spec.ts` | login, səhv parol, qeydiyyat → email linki → təsdiq, parol sıfırlama |
| `workspace-rbac.spec.ts` | üzvlər, dəvət, viewer məhdudiyyətləri, tenant izolyasiyası |
| `modules.spec.ts` | projects, events, issues, dashboard (analytics), alerts, help |
| `mobile.spec.ts` | mobil drawer, Escape, səhifələrdə üfüqi daşma yoxdur (Pixel 7) |

Test istifadəçiləri `support/fixtures.ts`-dədir (parol: `E2e-Strong-Password-2026!`), backend-də
`backend/apps/accounts/management/commands/seed_e2e.py` ilə eynidir.
Göndərilən emaillər `e2e/.mail/` qovluğuna fayl kimi yazılır; testlər tokeni oradan oxuyur.
