# Real email inteqrasiyası (SMTP2GO)

PlusOps 3 növ məktub göndərir:

| Məktub | Nə vaxt | Link |
|---|---|---|
| Email təsdiqi | Qeydiyyatdan sonra və "Resend verification" basılanda | `FRONTEND_URL/verify-email?email=…&token=…` |
| Parol sıfırlama | "Forgot password" formu göndəriləndə | `FRONTEND_URL/reset-password?email=…&token=…` |
| Workspace dəvəti | Admin kimisə dəvət edəndə | `FRONTEND_URL/invitations/accept?token=…` |

Hər məktub iki hissədən ibarətdir: düz mətn və HTML. Linki açan istifadəçi üçün forma avtomatik doldurulur:
- **Təsdiq linki:** email avtomatik təsdiqlənir.
- **Parol sıfırlama linki:** istifadəçi yalnız yeni parolu yazır.
- **Dəvət linki:** daxil olmuş istifadəçi workspace-ə avtomatik qoşulur. Daxil olmayıbsa, əvvəl login səhifəsinə yönləndirilir, sonra eyni linkə qaytarılır.

Link işləməsə, mətndəki token əl ilə də yapışdırıla bilər.

Məktubları Celery worker göndərir. Ona görə `celery_worker` konteyneri işləməlidir.

> **Pulsuz plan limitləri:** SMTP2GO-nun pulsuz planının aylıq və saatlıq limitlərini onların saytında
> (smtp2go.com → Pricing) yoxla. Limitlər dəyişə bilər, burada rəqəm yazmırıq.

---

## 1. SMTP2GO hesabı

1. https://www.smtp2go.com saytında qeydiyyatdan keç.
2. Hesabın email ünvanını təsdiqlə.
3. Pulsuz planı seç.

## 2. Göndərən domeni əlavə et və təsdiqlə

Məktubun `From` ünvanı sənin domenində olmalıdır, məsələn `no-reply@plusops.com`. Gmail və ya Outlook ünvanı ilə göndərilən məktublar spama düşür, ya da ümumiyyətlə çatmır.

1. SMTP2GO panelində **Sending → Verified Senders → Sender Domains → Add Sender Domain** bölməsinə keç.
2. Domeni yaz, məsələn `plusops.com`.
3. SMTP2GO sənə bir neçə DNS qeydi göstərəcək. Adətən bunlar **3 CNAME**-dir:
   - **DKIM** — imza açarı, məsələn `s123456._domainkey`;
   - **return-path** — SPF və bounce idarəsi üçün, məsələn `em123456`;
   - **link tracking** — izləmə linkləri üçün, məsələn `link`.
4. Bu qeydləri domenin DNS panelinə **olduğu kimi** əlavə et. DNS panelinin harada olduğu domeni haradan aldığından asılıdır (Cloudflare, Namecheap, GoDaddy və s.):
   - Tip: `CNAME`.
   - Ad (Host/Name): SMTP2GO-nun göstərdiyi kimi. Bəzi panellər domeni özü əlavə edir. Belə paneldə yalnız `s123456._domainkey` yaz, `s123456._domainkey.plusops.com` yazma.
   - Dəyər (Target/Value): SMTP2GO-nun göstərdiyi kimi.
   - **Cloudflare istifadə edirsənsə:** proxy (narıncı bulud) **söndürülməlidir**. Qeyd "DNS only" rejimində olmalıdır.
5. SMTP2GO-da **Verify** düyməsini bas. DNS-in yayılması bir neçə dəqiqədən 24-48 saata qədər çəkə bilər.

### SPF

Return-path CNAME-i SPF-i SMTP2GO tərəfində həll edir. Amma domendə artıq bir `TXT v=spf1 …` qeydi varsa, SMTP2GO-nun panelində göstərdiyi `include:` hissəsini həmin qeydə əlavə et. Domendə **yalnız bir** SPF qeydi ola bilər, ikinci qeyd əlavə etmə.

### DMARC (tövsiyə olunur)

Bu qeyd Gmail və Yahoo-ya çatma faizini artırır:

```
Tip:   TXT
Ad:    _dmarc
Dəyər: v=DMARC1; p=none; rua=mailto:dmarc@plusops.com
```

Hər şeyin düzgün işlədiyini bir neçə həftə izlə. Sonra `p=quarantine` qoymaq olar.

## 3. SMTP istifadəçisi yarat

1. **Sending → SMTP Users → Add SMTP User** bölməsinə keç.
2. İstifadəçi adı və parol yaz və onları yadda saxla.
3. Bu, SMTP2GO-ya daxil olduğun login-dən **fərqli** istifadəçidir. `.env`-ə məhz bu istifadəçi yazılır.

## 4. `.env`-i doldur

Kök qovluqdakı `.env` faylında (Docker stack üçün):

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=mail.smtp2go.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=<SMTP2GO SMTP istifadəçisi>
EMAIL_HOST_PASSWORD=<onun parolu>
EMAIL_TIMEOUT=30
DEFAULT_FROM_EMAIL=PlusOps <no-reply@plusops.com>
FRONTEND_URL=https://app.plusops.com
```

- **`EMAIL_PORT`:** 587 bloklanıbsa, `2525` və ya `8025` sına (`EMAIL_USE_TLS=True` qalır). Başqa variant: `465` + `EMAIL_USE_SSL=True` + `EMAIL_USE_TLS=False`. TLS və SSL birlikdə ola bilməz, production bu halda servisi işə salmır.
- **`DEFAULT_FROM_EMAIL`:** ünvan 2-ci addımda təsdiqlənmiş domendə olmalıdır.
- **`FRONTEND_URL`:** production-da `https://` ilə başlamalıdır, əks halda backend işə düşmür. Lokal Docker üçün `https://localhost` yaz (portu dəyişmisənsə, məsələn `https://localhost:8443`). Lokal Vite (`npm run dev`) üçün `backend/.env`-də `http://localhost:5173` olur.

Cloud mühitində (Railway və s.) eyni dəyişənləri platformanın "Environment Variables" bölməsinə yaz. Frontend Vercel-də olacaqsa, `FRONTEND_URL` Vercel-dəki domen olmalıdır.

## 5. Stack-i yenidən işə sal

```powershell
docker compose up -d
```

`.env` dəyişəndə konteynerlər yenidən yaradılır və yeni dəyərləri oxuyur. Worker-in də yenidən başladığını yoxla:

```powershell
docker compose ps
```

## 6. Yoxlama

### 6.1 Test məktubu

Bu, Django-nun daxili komandasıdır:

```powershell
docker compose exec backend python manage.py sendtestemail sənin@email.com
```

Məktub gəlirsə, SMTP bağlantısı işləyir. Xəta çıxarsa, aşağıdakı "Problemlər" bölməsinə bax.

### 6.2 Email təsdiqi

1. Saytda yeni email ilə qeydiyyatdan keç.
2. "Verify your PlusOps email" məktubu gəlməlidir.
3. **Verify email** düyməsini bas. Səhifə açılır, email avtomatik təsdiqlənir və login səhifəsinə yönləndirir.
4. Daxil ol.

### 6.3 Parol sıfırlama

1. Login səhifəsində **Forgot password?** düyməsini bas və email-i yaz.
2. "Reset your PlusOps password" məktubu gəlməlidir.
3. **Choose a new password** düyməsini bas, yeni parolu yaz, sonra yeni parolla daxil ol.

### 6.4 Workspace dəvəti

1. Settings → Members bölməsində başqa bir email-i dəvət et.
2. "Invitation to join …" məktubu gəlməlidir.
3. **Accept invitation** düyməsini bas:
   - həmin email ilə daxil olmusansa, birbaşa workspace-ə qoşulursan;
   - daxil olmamısansa, əvvəl login səhifəsi açılır, sonra qoşulursan.

Məktub gəlmirsə, worker log-larına bax:

```powershell
docker compose logs --tail=100 celery_worker
```

---

## Problemlər

| Əlamət | Səbəb və həll |
|---|---|
| `sendtestemail` uzun gözləyir, sonra timeout verir | Port bloklanıb (ISP və ya bulud provayderi 587/465-i bağlayır). `EMAIL_PORT=2525` və ya `8025` sına. |
| `SMTPAuthenticationError (535)` | `EMAIL_HOST_USER` və ya `EMAIL_HOST_PASSWORD` səhvdir. Hesab login-i yox, **SMTP User** yazılmalıdır. |
| `SSL: WRONG_VERSION_NUMBER` | 587 portunda `EMAIL_USE_SSL=True` qalıb. 587/2525 üçün TLS, 465 üçün SSL istifadə et. |
| Məktub spama düşür | Domen hələ təsdiqlənməyib və ya DKIM yaşıl deyil. SMTP2GO-da domenin statusuna bax, DMARC əlavə et, `From` ünvanının həmin domendə olduğunu yoxla. |
| SMTP2GO "sender not verified" deyir | `DEFAULT_FROM_EMAIL` təsdiqlənmiş domendə deyil. |
| DKIM "not verified" qalır | DNS qeydi səhv yazılıb: adda domen iki dəfə yazılıb və ya Cloudflare proxy-si açıqdır. `nslookup -type=CNAME s123456._domainkey.plusops.com` ilə yoxla. Yayılma 48 saata qədər çəkə bilər. |
| Məktubdakı link `localhost`-a aparır | `FRONTEND_URL` düzgün yazılmayıb. `.env`-i düzəlt və `docker compose up -d` et. |
| Backend işə düşmür: `FRONTEND_URL must be the public https://…` | Production-da `FRONTEND_URL` `https://` ilə başlamalıdır. |
| Heç bir məktub getmir, xəta da yoxdur | `celery_worker` işləmir. `docker compose ps` ilə yoxla, log-lara bax. SMTP2GO panelində **Reports → Activity** bölməsində məktubun SMTP2GO-ya çatıb-çatmadığını gör. |
