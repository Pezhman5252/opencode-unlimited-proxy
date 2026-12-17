# راهنمای کامل نصب، اجرا و استفاده از opencode-unlimited-proxy در OpenCode

این راهنما از صفر تا ۱۰۰ توضیح می‌دهد که چطور پروژه `opencode-unlimited-proxy` را روی Linux، Windows و macOS نصب کنید، اجرا کنید، با OpenCode به آن وصل شوید و در صورت بروز مشکل آن را عیب‌یابی کنید.

> **خلاصه خیلی کوتاه:** این پروژه یک درگاه سازگار با OpenAI روی آدرس `http://127.0.0.1:8080/v1` اجرا می‌کند که درخواست‌های OpenCode را به سرویس رایگان OpenCode می‌رساند. داشبورد وب آن روی `http://127.0.0.1:8081` است. در حالت پیش‌فرض (Linux) از استخر WARP مدیریت‌شده توسط موتور استفاده می‌کند؛ روی Windows/macOS از حالت Bridge استفاده می‌شود.

---

## فهرست مطالب

1. [این پروژه چیست و چه چیزی را تضمین می‌کند؟](#1-این-پروژه-چیست-و-چه-چیزی-را-تضمین-میکند)
2. [حالت‌های اجرا و انتخاب مسیر درست](#2-حالتهای-اجرا-و-انتخاب-مسیر-درست)
3. [پیش‌نیازها](#3-پیشنیازها)
4. [دریافت کد پروژه](#4-دریافت-کد-پروژه)
5. [سناریو A: نصب و اجرا روی Linux با WARP پیش‌فرض](#5-سناریو-a-نصب-و-اجرا-روی-linux-با-warp-پیشفرض)
6. [سناریو B: نصب و اجرا روی Windows یا macOS با حالت Bridge](#6-سناریو-b-نصب-و-اجرا-روی-windows-یا-macos-با-حالت-bridge)
7. [سناریو C: استفاده از پروکسی‌های شخصی بدون WARP](#7-سناریو-c-استفاده-از-پروکسیهای-شخصی-بدون-warp)
8. [سناریو D (پیشرفته): استخر خارجی WARP](#8-سناریو-d-پیشرفته-استخر-خارجی-warp)
9. [اتصال OpenCode به درگاه](#9-اتصال-opencode-به-درگاه)
10. [استفاده روزمره، مدیریت و به‌روزرسانی](#10-استفاده-روزمره-مدیریت-و-بهروزرسانی)
11. [پایش سلامت و بررسی درگاه](#11-پایش-سلامت-و-بررسی-درگاه)
12. [عیب‌یابی کامل](#12-عیبیابی-کامل)
13. [امنیت، حریم خصوصی و شرایط استفاده](#13-امنیت-حریم-خصوصی-و-شرایط-استفاده)
14. [حذف یا توقف کامل](#14-حذف-یا-توقف-کامل)
15. [مرجع سریع متغیرهای محیطی و دستورات](#15-مرجع-سریع-متغیرهای-محیطی-و-دستورات)

---

## 1. این پروژه چیست و چه چیزی را تضمین می‌کند؟

`opencode-unlimited-proxy` یک گیت‌وی محلی و سازگار با OpenAI برای سرویس رایگان OpenCode است:

- آدرس API: `http://127.0.0.1:8080/v1`
- آدرس داشبورد وب: `http://127.0.0.1:8081`
- نیازی به API Key سرویس بالادستی ندارد و هزینه‌ای ایجاد نمی‌کند.
- درخواست‌ها را با اثر انگشت کلاینت رسمی OpenCode ارسال می‌کند تا محدودیت‌های نوع درخواست (Gateها) رد نشود.
- می‌تواند خروجی ترافیک را از چند بلوک خروجی مختلف (`/64` روی IPv6 یا `/32` روی IPv4) عبور دهد تا سهمیه روزانه بین چند بلوک تقسیم شود.

### چه چیزی را تضمین نمی‌کند؟

- **سهمیه نامحدود نمی‌دهد.** سهمیه سرویس رایگان به‌ازای هر بلوک خروجی محاسبه می‌شود و هر روز ساعت `00:00 UTC` ریست می‌شود.
- **تضمین نمی‌کند هر بلوک خروجی خالی باشد.** خروجی‌های WARP مشترک هستند و ممکن است بعضی از آن‌ها از قبل سهمیه‌شان تمام شده باشد؛ موتور در این حالت روی `429` یا `403` خروجی را عوض می‌کند و دوباره تلاش می‌کند.
- **در برابر تغییرات بالادستی تضمینی ندارد.** سرویس رایگان OpenCode ممکن است بدون اطلاع تغییر کند.
- **هیچ ارتباط رسمی‌ای با OpenCode، Cloudflare یا پروژه‌های بالادستی ندارد.**

> **هشدار مهم:** استفاده از IPهای چرخشی برای دور زدن محدودیت‌های سرویس رایگان ممکن است با شرایط استفاده OpenCode یا Cloudflare WARP در تضاد باشد. مسئولیت تصمیم و استفاده بر عهده خود شماست. قبل از اجرا بخش [شرایط استفاده](#13-امنیت-حریم-خصوصی-و-شرایط-استفاده) را بخوانید.

---

## 2. حالت‌های اجرا و انتخاب مسیر درست

پروژه چند حالت اجرا دارد. ابتدا حالت مناسب سیستم خود را انتخاب کنید:

| حالت | فایل Compose | سیستم پیشنهادی | WARP | توضیح |
|---|---|---|---|---|
| **پیش‌فرض: WARP مدیریت‌شده توسط موتور** | `stack/docker-compose.yml` | Linux (بومی) | فعال | نیازمند `network_mode: host`، خروجی UDP 2408 و در حالت ایده‌آل یک پیشوند IPv6 مسیریابی‌شده با طول `/64` یا کوتاه‌تر (مثل `/56`). مسیر آزمایش‌شده و توصیه‌شده روی Linux. |
| **Bridge بدون WARP** | `stack/docker-compose.bridge.yml` | Windows/macOS با Docker Desktop یا Linux بدون Host Network | غیرفعال | درگاه‌ها فقط روی `127.0.0.1` هاست منتشر می‌شوند. به‌صورت پیش‌فرض از `direct` (خروجی خود سیستم) استفاده می‌کند؛ اگر پروکسی نداشته باشید چرخش خروجی ندارد. نیازی به پذیرش شرایط WARP ندارد. |
| **پروکسی‌های شخصی** | همان Compose پیش‌فرض یا Bridge | همه سیستم‌ها | غیرفعال | `warp.enabled: false` می‌شود و آدرس پروکسی‌های HTTP/HTTPS/SOCKS5 در `proxies` (یا فایل `proxyfile`) قرار می‌گیرد. فقط سرویس‌های `config-init` و `opencode-engine` اجرا می‌شوند. |
| **استخر خارجی WARP (قدیمی)** | `stack/docker-compose.yml` تولیدشده با `generate-compose.py` | Linux | فعال | نیازمند کانتینرهای privileged و `/dev/net/tun`. روی Docker Desktop قابل اجرا نیست. گزینه پیشرفته است. |

### کدام مسیر را انتخاب کنم؟

- **Linux دارم و IPv6 مسیریابی‌شده (`/64` یا کوتاه‌تر) دارم:** سناریو A (WARP پیش‌فرض) بهترین گزینه است.
- **Linux دارم ولی IPv6 مسیریابی‌شده (`/64` یا کوتاه‌تر) ندارم:** می‌توانید حالت A را امتحان کنید، ولی WARP روی IPv4 مشترک می‌افتد که معمولاً سهمیه‌اش تمام است. برای نتیجه بهتر از پروکسی‌های شخصی (سناریو C) یا Bridge استفاده کنید.
- **Windows یا macOS دارم:** Docker Desktop به `network_mode: host` واقعی و `/dev/net/tun` دسترسی نمی‌دهد؛ پس **باید** از حالت Bridge (سناریو B) استفاده کنید. اگر چرخش خروجی می‌خواهید، در Bridge پروکسی‌های شخصی (سناریو C) را هم اضافه کنید.
- **پروکسی‌های HTTP/HTTPS خودم را دارم:** سناریو C را بروید؛ نه نیازی به WARP دارید و نه به شرایط Cloudflare.

---

## 3. پیش‌نیازها

### 3.1. نرم‌افزارهای لازم

- **Docker Engine** و **Docker Compose v2** (دستور `docker compose`، نه `docker-compose` قدیمی)
- **Git** برای دریافت پروژه
- **curl** برای بررسی سلامت و تست‌ها
- **bash** برای اسکریپت‌های `setup.sh` و `smoke.sh` (روی Windows: Git Bash)
- **Python 3** یا `python` برای اسکریپت‌های کمکی و تست‌ها (اسکریپت‌های اصلی در نبود Python هم تا حد زیادی fallback دارند)
- **OpenCode نسخه 2.5.x یا جدیدتر (از جمله 2.6.x؛ با 2.6.3 بررسی شد)** برای استفاده نهایی (ممکن است از قبل نصب شده باشد)

### 3.2. بررسی سریع ابزارهای نصب‌شده

در Linux/macOS (Terminal) یا Windows در PowerShell:

```bash
docker --version
docker compose version
git --version
curl --version
python3 --version
```

روی Windows اگر `python3` نبود، `python --version` را امتحان کنید. اگر `curl` در PowerShell با alias اشتباه شد، از `curl.exe --version` استفاده کنید.

اگر OpenCode را ندارید، آن را طبق مستندات رسمی OpenCode نصب کنید. یکی از روش‌های رایج نصب CLI:

```bash
curl -fsSL https://opencode.ai/install | bash
```

بعد از نصب بررسی کنید:

```bash
opencode --version
```

> **نکته:** نمونه کانفیگ این راهنما با فرمت `providers` (کلید `package` + `settings`) نوشته شده است؛ این فرمت در نسخه‌های 2.5.x و 2.6.x معتبر است (با OpenCode 2.6.3 بررسی شد). اگر نسخه قدیمی‌تری دارید، ابتدا OpenCode را به‌روزرسانی کنید.

> اگر از **OpenCode Desktop** استفاده می‌کنید، نیازی به نصب CLI نیست؛ همان فایل کانفیگ مشترک را ویرایش می‌کنید (بخش [اتصال OpenCode](#9-اتصال-opencode-به-درگاه)).

### 3.3. پیش‌نیازهای شبکه و سخت‌افزار

- **Linux برای WARP:** خروجی TCP 443 و **UDP 2408** به سمت Cloudflare آزاد باشد.
- **IPv6 پیشنهادی (برای حالت A):** یک پیشوند جهانی و مسیریابی‌شده با طول `/64` یا کوتاه‌تر روی اینترفیس اصلی (چیزی شبیه `2001:db8:1234:5678::/64` یا `2001:db8:1234::/56`).
- **پورت‌های محلی:** پورت‌های `8080` و `8081` روی `127.0.0.1` آزاد باشند (اگر اشغال هستند، در `.env` عوضشان کنید).
- **فضای دیسک:** حدود 100 مگابایت برای ایمیج موتور؛ حالت استخر خارجی تقریباً 150 مگابایت به‌ازای هر نود اضافه می‌کند.
- **Docker Desktop (Windows/macOS):** با بک‌اند WSL2 روی Windows.

### 3.4. آماده‌سازی Docker

- روی Linux اگر کاربر شما در گروه `docker` نیست:
  ```bash
  sudo usermod -aG docker "$USER"
  ```
  سپس یک بار خارج و وارد شوید (یا `newgrp docker`) تا دستورات `docker` بدون `sudo` کار کنند. اگر مایل نیستید، دستورات را با `sudo` اجرا کنید.
- روی Windows/macOS کافی است Docker Desktop نصب و در حال اجرا باشد.

---

## 4. دریافت کد پروژه

```bash
git clone https://github.com/Pezhman5252/opencode-unlimited-proxy.git
cd opencode-unlimited-proxy
```

ساختار مهم پروژه:

```text
stack/
  docker-compose.yml          حالت WARP مدیریت‌شده (تولیدشده — دستی ویرایش نکنید)
  docker-compose.bridge.yml   حالت Bridge بدون WARP
  config.json                 تنظیمات موتور و استخر WARP
  .env.example                قالب متغیرهای محیطی
  generate-compose.py         تولیدکننده docker-compose.yml
  opencode-proxy.service      یونیت systemd برای میزبانی دائمی
scripts/
  setup.sh                    ویزارد راه‌اندازی اولیه
  smoke.sh                    تست سلامت کامل استک
  gate-probe.py               بررسی مستقیم Gateهای سرویس بالادستی
  proxy-pool.py               تست و مدیریت پروکسی‌ها
docs/
  free-tier-gates.md          مستندات فنی Gateها و سهمیه
  gate-timeline.md            تاریخچه تغییرات بالادستی
```

> **نکته:** `stack/.env` در Git نادیده گرفته می‌شود و حاوی کلید و رمز شماست. آن را در Git commit نکنید و در اختیار دیگران قرار ندهید.

---

## 5. سناریو A: نصب و اجرا روی Linux با WARP پیش‌فرض

این مسیر اصلی و آزمایش‌شده پروژه است.

### 5.1. بررسی IPv6 و شبکه

پیشوند IPv6 خود را پیدا کنید:

```bash
ip -6 addr show scope global
ip -6 route show default
```

دنبال آدرسی مثل `2001:db8:1234:5678:..../64` بگردید. آدرس‌های `fe80::` (Link-Local) یا `::1` مناسب نیستند. پیشوند `/64` را یادداشت کنید؛ مثلاً `2001:db8:1234:5678::/64`.

خروجی UDP 2408 به Cloudflare نیز باید آزاد باشد. فایروال یا سرویس‌دهنده‌تان باید اجازه خروج UDP 2408 را بدهد.

### 5.2. اجرای ویزارد راه‌اندازی

در ریشه پروژه:

```bash
./scripts/setup.sh --accept-tos --ipv6 auto --generate-keys
```

اگر خطای `Permission denied` گرفتید:

```bash
bash scripts/setup.sh --accept-tos --ipv6 auto --generate-keys
```

این دستور:

- شرایط Cloudflare WARP را به‌صورت صریح می‌پذیرد (`--accept-tos`)
- پیشوند IPv6 جهانی سیستم را خودکار تشخیص می‌دهد؛ اگر آدرس تشخیص‌داده‌شده پیشوندی بلندتر از `/64` داشته باشد آن را با هشدار به شبکه `/64` همان آدرس کوتاه می‌کند (`--ipv6 auto`)
- یک API Key و رمز داشبورد تصادفی امن می‌سازد (`--generate-keys`)
- فایل `stack/.env` را می‌نویسد و در انتها کلید API و رمز WebUI را یک بار چاپ می‌کند

پیشوند صریح `--ipv6` و مقدار `WARP_SOURCE_IPV6` با طول `/64` یا کوتاه‌تر (مثلاً `/56` یا `/48`) پذیرفته می‌شوند و طول پیشوند صریح حفظ می‌شود؛ پیشوند بلندتر از `/64` رد می‌شود. در حالت `auto`، اگر آدرس سراسری تشخیص‌داده‌شده پیشوندی بلندتر از `/64` داشته باشد، اسکریپت پیش از نوشتن مقدار آن را با هشدار به شبکه `/64` کوتاه می‌کند.

**خروجی مهم ویزارد را ذخیره کنید**، به‌خصوص خط `Generated API Key` و `Generated WebUI Password`. این مقادیر داخل `stack/.env` هم ذخیره می‌شوند.

#### مثال‌های دیگر ویزارد

پیشوند IPv6 مشخص (طول `/64` یا کوتاه‌تر حفظ می‌شود):

```bash
./scripts/setup.sh --accept-tos --ipv6 2001:db8:1234:5678::/64 --generate-keys
./scripts/setup.sh --accept-tos --ipv6 2001:db8:1234::/56 --generate-keys
```

با اندازه استخر و پورت‌های دلخواه:

```bash
./scripts/setup.sh --accept-tos --ipv6 auto --generate-keys --pool-size 6 --port 8080 --webui-port 8081
```

با کلید دلخواه دستی (به‌جای تولید خودکار):

```bash
./scripts/setup.sh --accept-tos --ipv6 auto --key 'sk-your-secret-key'
```

محدودیت‌های کلید دستی: نباید کاراکترهای کنترلی، `"`، `\`، `&` یا `|` داشته باشد؛ چون مرحله `config-init` نمی‌تواند این کاراکترها را با خیال راحت جایگزین کند. استفاده از `--generate-keys` ساده‌تر و امن‌تر است. `--key` و `--generate-keys` را نمی‌توان هم‌زمان استفاده کرد. ویزارد یک کلید تکی می‌نویسد؛ برای چند کلید، `stack/.env` را دستی ویرایش کنید و `OPENCODE2API_SERVER_KEYS` را به‌صورت آرایه JSON از رشته‌های داخل گیومه دوتایی بگذارید، مثلاً `OPENCODE2API_SERVER_KEYS=["sk-one","sk-two"]`. `config-init` هم تک‌کلید و هم آرایه JSON را می‌پذیرد؛ در آرایه، escape با بک‌اسلش، کلید خالی، آرایه خالی، کامای اضافه و کاراکترهای بعد از `]` رد می‌شوند.

گزینه‌های ویزارد:

| گزینه | کاربرد |
|---|---|
| `--accept-tos` | پذیرش صریح شرایط Cloudflare WARP (فقط مسیر WARP) |
| `--ipv6 <prefix\|auto>` | تعیین پیشوند IPv6 (طول `/64` یا کوتاه‌تر) یا تشخیص خودکار؛ آدرس‌های فشرده مثل `2001:db8::1/64` به شبکه `/64` نرمال می‌شوند؛ پیشوند بلندتر از `/64` رد می‌شود و `auto` آدرس با پیشوند بلندتر را با هشدار به `/64` کوتاه می‌کند |
| `--generate-keys` | تولید API Key و رمز داشبورد تصادفی |
| `--key <apikey>` | تعیین کلید API دلخواه |
| `--port <port>` | پورت API روی `127.0.0.1` (پیش‌فرض 8080) |
| `--webui-port <port>` | پورت داشبورد روی `127.0.0.1` (پیش‌فرض 8081) |
| `--pool-size <n>` | اندازه استخر WARP بین 1 تا 32 (پیش‌فرض 4) |
| `--force` | بازنویسی `stack/.env` موجود در صورت وجود |

> **نکته مهم:** اگر `stack/.env` از قبل وجود داشته باشد، ویزارد بدون `--force` آن را بازنویسی نمی‌کند و فقط پیام می‌دهد که فایل قبلی نگه داشته شد. اگر می‌خواهید از نو بسازید، از `--force` استفاده کنید.

### 5.3. روش دستی (بدون ویزارد)

اگر نمی‌خواهید از `setup.sh` استفاده کنید:

```bash
cd stack
cp .env.example .env
```

سپس `stack/.env` را با ویرایشگر متن باز کنید و این مقادیر را تنظیم کنید:

```dotenv
WARP_ACCEPT_TOS=1
WARP_SOURCE_IPV6=2001:db8:1234:5678::/64
OPENCODE2API_SERVER_KEYS=sk-your-secret-key
# برای چند کلید: OPENCODE2API_SERVER_KEYS=["sk-one","sk-two"]
WEBUI_USERNAME=admin
WEBUI_PASSWORD=a-strong-password
```

توضیح موارد:

- `WARP_ACCEPT_TOS=1`: برای حالت WARP اجباری است؛ در غیر این صورت `config-init` با پیام عدم پذیرش شرایط متوقف می‌شود.
- `WARP_SOURCE_IPV6`: پیشوند IPv6 جهانی با طول `/64` یا کوتاه‌تر (مثلاً `/56`)؛ طول پیشوند صریح حفظ می‌شود. اگر خالی بماند WARP از IPv4 مشترک استفاده می‌کند که معمولاً سهمیه‌اش تمام است.
- `OPENCODE2API_SERVER_KEYS`: یک کلید API محلی یا آرایه JSON از کلیدها (رشته‌های داخل گیومه دوتایی) برای کلاینت‌ها؛ نباید کاراکتر کنترلی، `"`، `\`، `&` یا `|` داشته باشد. اگر خالی بماند مقدار پیش‌فرض `local-test-key` استفاده می‌شود.
- `WEBUI_USERNAME` و `WEBUI_PASSWORD`: اطلاعات ورود داشبورد؛ اگر خالی بمانند پیش‌فرض `admin` / `changeme-changeme` است.
- `LISTEN_PORT`، `WEBUI_PORT`، `WARP_POOL_SIZE`: اختیاری برای تغییر پورت‌ها و اندازه استخر.

> فایل `.env` را با `source` اجرا نکنید؛ فقط آن را ویرایش کنید. اسکریپت‌ها خودشان مقادیر لازم را بدون اجرای shell می‌خوانند.

### 5.4. اجرای استک

از ریشه پروژه:

```bash
(cd stack && docker compose up -d)
```

یا اگر داخل پوشه `stack` هستید:

```bash
docker compose up -d
```

در اولین اجرا:

1. ایمیج‌های لازم (از جمله ایمیج موتور `ghcr.io/jasonxu114514/opencode2api:v1.5.2`) در صورت نیاز دانلود می‌شوند.
2. سرویس `config-init` تنظیمات `stack/config.json` را با مقادیر `.env` (کلیدها به‌صورت تکی یا آرایه JSON، پورت‌ها، اندازه استخر و `source_ipv6`) در والیوم موتور می‌نویسد و در صورت تنظیم `proxyfile` آن را از `stack/` به والیوم کپی می‌کند.
3. موتور بالا می‌آید و ثبت WARP و ساخت استخر ممکن است چند ثانیه تا کمی بیشتر طول بکشد.

بررسی وضعیت کانتینرها:

```bash
docker compose -f stack/docker-compose.yml ps
```

مشاهده لاگ موتور:

```bash
docker logs -f ofu-engine
```

در لاگ‌ها دنبال خطوطی مثل `egress ... ready at <prefix>` بگردید. با `Ctrl+C` از لاگ‌ها خارج می‌شوید ولی کانتینر روشن می‌ماند.

### 5.5. بررسی اولیه سلامت

```bash
curl -s http://127.0.0.1:8080/healthz
```

برای خوانایی بهتر (اگر Python دارید):

```bash
curl -s http://127.0.0.1:8080/healthz | python3 -m json.tool
```

در حالت WARP، وضعیت مطلوب این است که `warp.status` برابر `ready` و `warp.active` حداقل ۱ باشد. مقادیر `standby` و `cooling` طبیعی هستند و به معنی خرابی نیستند.

### 5.6. اجرای تست دود (Smoke Test)

از ریشه پروژه:

```bash
./scripts/smoke.sh
```

اگر مجوز اجرا نبود:

```bash
bash scripts/smoke.sh
```

این اسکریپت مراحل زیر را بررسی می‌کند:

1. دسترسی‌پذیری موتور روی `/health` (کد 200 یا 404 پذیرفته می‌شود؛ این مرحله فقط پاسخ‌دهی را می‌سنجد، نه سلامت کامل را — برای سلامت از `/healthz` استفاده کنید)
2. برگشت فهرست مدل‌ها از `/v1/models`
3. وضعیت استخر خروجی (در حالت WARP: فعال بودن حداقل یک خروجی؛ در حالت Bridge: SKIP طبیعی است)
4. یک درخواست واقعی chat completion به مدل رایگان
5. تست Gateهای اثر انگشت (بدون ابزار و `stream:false`)
6. پاسخ‌دهی داشبورد WebUI روی پورت 8081

این اسکریپت کلید، پورت‌ها و WebUI را از `stack/.env` می‌خواند. اگر خواستید دستی مقادیر را بدهید:

```bash
./scripts/smoke.sh [base_url] [api_key] [model]
```

مثال:

```bash
./scripts/smoke.sh http://127.0.0.1:8080 'sk-your-secret-key' deepseek-v4.1-flash-free
```

`SKIP`هایی که درباره تمام‌شدن سهمیه روزانه یا نبود WARP در حالت Bridge هستند خطا نیستند؛ اما `FAIL` واقعی یعنی باید بخش عیب‌یابی را ببینید. در حالت WARP، یک درخواست ممکن است به دلیل چرخش خروجی‌ها کمی طول بکشد یا چند بار تلاش کند؛ این طبیعی است.

### 5.7. بررسی مستقیم سرویس بالادستی (اختیاری)

این اسکریپت به استک محلی نیاز ندارد و مستقیماً با OpenCode صحبت می‌کند:

```bash
./scripts/gate-probe.py
```

گزینه‌های مفید:

```bash
./scripts/gate-probe.py --model deepseek-v4.1-flash-free
./scripts/gate-probe.py --proxy http://127.0.0.1:18090
./scripts/gate-probe.py --endpoint https://opencode.ai/inference/openai/v1/chat/completions
```

کدهای خروجی:

- `0`: همه Gateها طبق مستندات سالم هستند.
- `1`: رفتار Gateها تغییر کرده و مستندات باید به‌روزرسانی شود.
- `2`: baseline با دلیل ناشناخته رد شده؛ نتیجه تست‌ها معتبر نیست.
- `3`: رد شدن به دلیل Region Block، اتمام سهمیه، مشکل احراز هویت یا نسخه قدیمی کلاینت است، نه تغییر Gate.

توجه: هر اجرا چند درخواست واقعی به سرویس رایگان می‌فرستد و مقداری از سهمیه همان بلوک خروجی را مصرف می‌کند.

---

## 6. سناریو B: نصب و اجرا روی Windows یا macOS با حالت Bridge

Docker Desktop روی Windows و macOS از Host Networking واقعی برای موتور WARP و از `/dev/net/tun` برای نودهای WARP پشتیبانی نمی‌کند. راه‌حل رسمی این پروژه برای این سیستم‌ها **حالت Bridge** است:

- کانتینر موتور روی شبکه Bridge معمولی اجرا می‌شود.
- فقط پورت‌های `8080` و `8081` روی `127.0.0.1` هاست منتشر می‌شوند (از بیرون قابل دسترسی نیستند).
- `config-init` در این حالت به‌صورت خودکار `warp.enabled` را در کانفیگ کپی‌شده غیرفعال می‌کند و `OPENCODE2API_SERVER_KEYS` (تک‌کلید یا آرایه JSON) را اعمال و `proxyfile` تنظیم‌شده را در والیوم موتور کپی می‌کند.
- ترافیک از `proxies` در `stack/config.json` خارج می‌شود؛ مقدار پیش‌فرض `["direct"]` یعنی خروجی مستقیم خود کانتینر از طریق NAT داکر (نه پروکسی‌های شفاف ویندوز مثل Proxifier).
- **چرخش خروجی ندارد** مگر اینکه پروکسی‌های شخصی به `proxies` اضافه کنید (بخش [سناریو C](#7-سناریو-c-استفاده-از-پروکسیهای-شخصی-بدون-warp)).
- نیازی به پذیرش شرایط Cloudflare WARP یا پیشوند IPv6 `/64` ندارد.

### 6.1. ساخت `stack/.env`

**راه اول: با Git Bash (اگر Git for Windows نصب است)**

در Git Bash داخل ریشه پروژه:

```bash
bash scripts/setup.sh --generate-keys
```

این دستور یک API Key و رمز WebUI تصادفی می‌سازد و در `stack/.env` ذخیره می‌کند. چون سیستم غیر Linux است، ویزارد پیام می‌دهد که حالت Bridge استفاده شود و نیازی به شرایط WARP ندارد. مقادیر چاپ‌شده را ذخیره کنید.

**راه دوم: دستی در PowerShell**

در ریشه پروژه:

```powershell
Copy-Item stack\.env.example stack\.env
notepad stack\.env
```

در فایل بازشده، خطوط زیر را فعال/تنظیم کنید (در صورت نیاز):

```dotenv
OPENCODE2API_SERVER_KEYS=sk-your-secret-key
WEBUI_USERNAME=admin
WEBUI_PASSWORD=a-strong-password
```

- `WARP_ACCEPT_TOS` و `WARP_SOURCE_IPV6` را برای Bridge لازم نیست تغییر دهید.
- اگر `OPENCODE2API_SERVER_KEYS` را خالی بگذارید، کلید پیش‌فرض `local-test-key` فعال می‌ماند.
- اگر `WEBUI_PASSWORD` را خالی بگذارید، رمز پیش‌فرض `changeme-changeme` فعال می‌ماند.
- اگر پورت‌های پیش‌فرض اشغال هستند، در `.env` مقدارهای `LISTEN_PORT` و `WEBUI_PORT` را تغییر دهید (مثلاً `18080` و `18081`). در Bridge، این مقادیر پورت منتشرشده روی هاست را عوض می‌کنند.

**راه سوم: در CMD**

```cmd
copy stack\.env.example stack\.env
notepad stack\.env
```

### 6.2. اجرای استک Bridge

از ریشه پروژه (در PowerShell، CMD یا Git Bash):

```bash
docker compose -f stack/docker-compose.bridge.yml up -d
```

اگر داخل پوشه `stack` هستید:

```bash
docker compose -f docker-compose.bridge.yml up -d
```

بررسی وضعیت:

```bash
docker compose -f stack/docker-compose.bridge.yml ps
docker logs ofu-engine-bridge
```

### 6.3. بررسی سلامت در Bridge

روی Windows PowerShell حتماً از `curl.exe` استفاده کنید تا با alias داخلی PowerShell اشتباه نشود:

```powershell
curl.exe -s http://127.0.0.1:8080/healthz
curl.exe -s http://127.0.0.1:8080/v1/models -H "Authorization: Bearer local-test-key"
```

اگر کلید سفارشی گذاشته‌اید، جای `local-test-key` همان کلید را بگذارید.

داشبورد: در مرورگر `http://127.0.0.1:8081` را باز کنید (فقط HTTP، نه HTTPS؛ و از `127.0.0.1` استفاده کنید نه `localhost`). اگر Proxifier، ProxyBridge یا ابزار مشابهی روی ویندوز اجرا می‌کنید، یک قاعده برای `localhost; 127.0.0.1; ::1` با عمل `Direct` بسازید و آن را بالای قاعده عمومی (catch-all) قرار دهید؛ وگرنه همین صفحه با خطای `ERR_EMPTY_RESPONSE` باز نمی‌شود (بخش ۱۲).

### 6.4. اجرای Smoke Test در Bridge

در Git Bash:

```bash
bash scripts/smoke.sh
```

اگر از PowerShell استفاده می‌کنید و Git Bash ندارید، می‌توانید وجود API و مدل‌ها را با `curl.exe` بررسی کنید و برای تست کامل از Git Bash استفاده کنید.

در Bridge انتظار می‌رود مرحله ۳ (WARP pool) و در صورت `direct` بودن استخر، بررسی پروکسی‌های محلی `SKIP` شوند. این طبیعی است چون WARP در Bridge غیرفعال است و پروکسی محلی وجود ندارد. مراحل مدل‌ها، chat و WebUI باید PASS شوند. اگر شبکه شما اجازه دسترسی مستقیم به OpenCode را نمی‌دهد (فیلترینگ، DNS آلوده یا خروجی مسدود)، `/healthz` وضعیت `degraded` نشان می‌دهد و مرحله chat شکست می‌خورد؛ در این حالت یک پروکسی HTTP/HTTPS در `proxies` قرار دهید (سناریو C) یا از VPN/TUN استفاده کنید. WebUI مستقل از این موضوع باید 200 بدهد.

### 6.5. نکات خاص Windows

- **Git Bash:** برای اجرای اسکریپت‌های `.sh` از Git for Windows استفاده کنید. اگر `./scripts/setup.sh` کار نکرد، از `bash scripts/setup.sh` استفاده کنید.
- **مسیر کانفیگ OpenCode روی Windows:** معمولاً `C:\Users\<USER>\.config\opencode\opencode.jsonc` است.
- **WSL2:** Docker Desktop باید با بک‌اند WSL2 فعال باشد. نیازی نیست پروژه را داخل WSL کپی کنید؛ همان مسیر ویندوزی کافی است.
- **Docker Desktop باید در حال اجرا باشد** وگرنه `docker` خطای daemon می‌دهد.
- اگر پورت 8080/8081 را عوض کردید، آدرس API و WebUI هم متناسب با آن تغییر می‌کند؛ مثلاً با `LISTEN_PORT=18080` آدرس API می‌شود `http://127.0.0.1:18080/v1`.

---

## 7. سناریو C: استفاده از پروکسی‌های شخصی بدون WARP

اگر پروکسی‌های HTTP/HTTPS یا SOCKS5 خودتان را دارید (پروکسی شرکتی، Tunneling و مانند آن؛ برای SOCKS5 از قالب `socks5h://host:port` استفاده کنید)، می‌توانید بدون WARP از آن‌ها استفاده کنید. این روش روی Linux، Windows (Bridge) و macOS کار می‌کند و نیازی به پذیرش شرایط WARP ندارد. ابزار `proxy-pool.py` فقط HTTP/HTTPS را تست می‌کند؛ پروکسی SOCKS5 را مستقیم در `proxies` بگذارید (موتور v1.5.2 آن را پشتیبانی می‌کند).

**نکته مهم درباره مسیردهی WARP:** تا وقتی `warp.enabled: true` باشد، ترافیک مدل‌های رایگان (anonymous/Zen) از استخر WARP موتور می‌رود و `proxies`/`proxyfile` برای آن مسیر استفاده نمی‌شوند؛ برای استفاده از پروکسی شخصی باید `warp.enabled: false` باشد. اگر می‌خواهید WARP اول باشد و پروکسی‌ها فقط در خرابی پشتیبان باشند، در `stack/config.json` مقدار `warp.proxy_fallback: true` را بگذارید (پیش‌فرض `false` است). fallback فقط برای خطای 429/محدودیت IP رایگان WARP یا در دسترس نبودن WARP فعال می‌شود، نه برای لغو درخواست توسط کلاینت، deadline یا رد قطعی بالادست؛ برای درخواست‌های تشخیصی یا pin شده نیز اجرا نمی‌شود. اگر در لیست fallback مقدار `direct` باشد، هنگام خرابی WARP می‌تواند IP عمومی/خروجی هاست را افشا کند.

### 7.1. آماده کردن فایل پروکسی‌ها

یک فایل متنی مثل `my_proxies.txt` بسازید؛ هر خط یک پروکسی:

```text
http://host1:3128
http://user:pass@host2:8080
https://host3:8443
```

خطوط خالی و خطوطی که با `#` شروع می‌شوند نادیده گرفته می‌شوند. پروکسی‌های SOCKS در این ابزار تست نمی‌شوند؛ اما موتور v1.5.2 ورودی `socks5h://` را می‌پذیرد و می‌توانید آن را مستقیم در فهرست `proxies` در `stack/config.json` قرار دهید (این مسیر با یک پروکسی SOCKS5 زنده تست شده است).

### 7.2. تست تک‌تک و گروهی

تست یک پروکسی:

```bash
./scripts/proxy-pool.py --test "http://host1:3128"
```

تست کل فایل:

```bash
./scripts/proxy-pool.py --file my_proxies.txt --output stack/proxies.txt
```

پروکسی‌های سالم در فایل خروجی (`stack/proxies.txt`) ذخیره می‌شوند. می‌توانید timeout و تعداد هم‌زمانی را تنظیم کنید:

```bash
./scripts/proxy-pool.py --file my_proxies.txt --output stack/proxies.txt --timeout 10 --concurrency 10
```

### 7.3. استفاده از `proxyfile` به‌جای `proxies`

می‌توانید به‌جای فهرست کردن پروکسی‌ها در `proxies`، آن‌ها را خط‌به‌خط در فایلی داخل `stack/` بگذارید و در `stack/config.json` مقدار `proxyfile` را به همان مسیر نسبی تنظیم کنید؛ مثلاً برای فایل `stack/my_proxies.txt` مقدار `"my_proxies.txt"`. خطوط خالی و خطوط شروع‌شده با `#` نادیده گرفته می‌شوند و ورودی‌های آن با `proxies` ترکیب و تکراری‌ها حذف می‌شوند. اگر `proxyfile` غیرخالی باشد، فایل باید از قبل موجود باشد؛ `config-init` آن را اعتبارسنجی می‌کند و از مانت فقط‌خواندنی `stack/` (`/host-stack`) به همان مسیر نسبی در والیوم موتور کپی می‌کند. فایل باید معمولی و غیر symlink و داخل `stack/` باشد: مسیر مطلق، `..`، `config.json` و `.env*` مجاز نیستند و فقط کاراکترهای `A-Za-z0-9._-/` در مسیر پذیرفته می‌شوند.

### 7.4. اعمال پروکسی‌ها روی کانفیگ

```bash
./scripts/proxy-pool.py --file my_proxies.txt --update-config
```

این دستور:

- `warp.enabled` را در `stack/config.json` برابر `false` می‌کند
- فهرست `proxies` را با پروکسی‌های سالم جایگزین می‌کند

اگر هیچ پروکسی سالمی پیدا نشود، `stack/config.json` تغییر نمی‌کند و دستور با خطا خارج می‌شود.

خروجی ترمینال `proxy-pool.py` (نتیجه تست‌ها، یادداشت خطاها و خلاصه `--update-config`) نام کاربری/رمز و query آدرس‌های پروکسی را با `***` می‌پوشاند، ولی فایل‌های خروجی (`--output`) و `stack/config.json` آدرس‌های واقعی را نگه می‌دارند؛ دسترسی این فایل‌ها را محدود کنید.

### 7.5. اجرای استک با پروکسی‌ها

فقط دو سرویس `config-init` و `opencode-engine` کافی است:

روی Linux (از ریشه پروژه):

```bash
docker compose -f stack/docker-compose.yml up -d config-init opencode-engine
```

یا داخل `stack`:

```bash
docker compose up -d config-init opencode-engine
```

روی Windows/macOS (Bridge):

```bash
docker compose -f stack/docker-compose.bridge.yml up -d config-init opencode-engine
```

سپس با `scripts/smoke.sh` بررسی کنید. مرحله ۳ این اسکریپت فقط استخر پروکسی محلی با قالب `http://127.0.0.1:<port>` (مثل نودهای قدیمی `18090`) یا `direct` را بررسی می‌کند. اگر پروکسی‌های شما روی میزبان دیگری هستند (مثل `http://proxy.example:3128` یا `socks5h://...`)، `smoke.sh` مرحله ۳ را `SKIP` می‌کند؛ این به معنی خرابی درگاه نیست. در این حالت درستی درگاه را با `/v1/models`، یک چت واقعی و داشبورد تأیید کنید و خود پروکسی را جداگانه با `curl -x` بررسی کنید.

> **نکته:** پروکسی‌های خود را در `stack/config.json` حفظ کنید. بعد از تغییر کانفیگ یا `.env`، کافی است استک را دوباره بالا بیاورید تا `config-init` کانفیگ را در والیوم بنویسد و سپس موتور را ری‌استارت کنید:
> ```bash
> # روی Linux (فایل پیش‌فرض):
> docker compose -f stack/docker-compose.yml up -d
> docker compose -f stack/docker-compose.yml restart opencode-engine
>
> # روی Windows/macOS (فایل Bridge):
> docker compose -f stack/docker-compose.bridge.yml up -d
> docker compose -f stack/docker-compose.bridge.yml restart opencode-engine
> ```

**پایداری و تلاش مجدد پروکسی.** هر ورودی ثابت در `proxies` برای هر درخواست فقط یک بار امتحان می‌شود (حداکثر تا `performance.max_anonymous_exits`، پیش‌فرض `8`). `retry.max_attempts` تلاش مجدد را برای لایه‌های دارای کلید و نقاط انتهایی چرخشی `#pool` اضافه می‌کند، نه برای یک پروکسی ثابت: یک پروکسی ناپایدار یعنی عدم failover و یک قطع ارتباط در مسیر تبدیل به `502 all upstream attempts failed` (در لاگ موتور: `...: EOF`) یا `504 upstream request timed out` (در لاگ: `context deadline exceeded`) می‌شود. `/healthz` مقدار `proxies.unhealthy` را نشان می‌دهد و موتور `proxy became unavailable` را لاگ می‌کند؛ پروکسی LAN روی دستگاه دیگری که به خواب می‌رود، IP عوض می‌کند یا packet loss دارد علت رایج است. دسترسی‌پذیری را از داخل کانتینر موتور تست کنید، نه فقط از هاست:

```bash
docker exec ofu-engine-bridge nc -z -w 5 <proxy-host> <proxy-port>   # Bridge
docker exec ofu-engine nc -z -w 5 <proxy-host> <proxy-port>          # Linux پیش‌فرض
```

مقدار `0` یعنی کانتینر می‌تواند اتصال TCP به پروکسی برقرار کند؛ timeout یا `1` مشکل را به مسیر شبکه/پروکسی نسبت می‌دهد. پروکسی پایدار روی همان هاست یا شبکه Docker را ترجیح دهید؛ برای داشتن failover چند ورودی پایدار را در `proxies` بگذارید (یا در صورت قابل‌قبول بودن خروج NAT کانتینر، `direct` را هم اضافه کنید — `direct` فقط یک بلوک سهمیه IPv4 دارد و در Docker Desktop قواعد VPN/Proxifier هاست را به ارث نمی‌برد). یک پروکسی SOCKS/HTTP ساده را با `#pool` علامت نزنید؛ این نشانه فقط برای سرویس‌دهنده‌هایی است که برای هر اتصال خروجی را عوض می‌کنند.

---

## 8. سناریو D (پیشرفته): استخر خارجی WARP

این حالت قدیمی برای Linux است و فقط در صورت نیاز خاص (مثلاً نبود IPv6 و تمایل به استخر نودهای WARP جداگانه) توصیه می‌شود. این حالت:

- نیازمند کانتینرهای `privileged`، `/dev/net/tun` و قابلیت `NET_ADMIN` است.
- روی Docker Desktop (Windows/macOS) اجرا نمی‌شود.
- از NAT مشترک IPv4 کلودفلر استفاده می‌کند و ممکن است بعضی نودها توسط `ofu-dedupe` به‌صورت عمدی `DRAINED` شوند.

مراحل:

1. در `stack/config.json` مقدار `warp.enabled` را `false` کنید (ساختار JSON را معتبر نگه دارید).
2. فایل Compose را با تولیدکننده بسازید:
   ```bash
   cd stack
   python3 generate-compose.py --nodes 6
   ```
   پورت‌های پیش‌فرض نودها از `18090` شروع می‌شوند. برای تغییر پورت پایه:
   ```bash
   python3 generate-compose.py --nodes 6 --base-port 19090
   ```
3. اجرا:
   ```bash
   docker compose up -d --build
   ```
4. پایش:
   ```bash
   docker logs ofu-dedupe
   docker logs ofu-engine
   docker compose logs -f tinyproxy-a
   ```
   وضعیت سالم یعنی هر نود serving آدرس خروجی متمایز دارد؛ نودهای `DRAINED` در صورت کمبود آدرس متمایز طبیعی هستند.

> **هرگز `stack/docker-compose.yml` را دستی ویرایش نکنید.** این فایل توسط `generate-compose.py` تولید می‌شود و CI همگام بودن آن را بررسی می‌کند. برای برگشت به حالت پیش‌فرض WARP، `warp.enabled` را دوباره `true` کنید و `python3 stack/generate-compose.py` را اجرا کنید.

---

## 9. اتصال OpenCode به درگاه

### 9.1. اطلاعات اتصال

| مورد | مقدار |
|---|---|
| Base URL | `http://127.0.0.1:8080/v1` (یا پورت سفارشی `LISTEN_PORT`) |
| API Key | کلیدی که ویزارد ساخت یا مقدار `OPENCODE2API_SERVER_KEYS` در `stack/.env`؛ پیش‌فرض `local-test-key` |
| WebUI | `http://127.0.0.1:8081` (یا `WEBUI_PORT` سفارشی) |
| Provider Name | `opencode-unlimited-proxy` (در نمونه کانفیگ زیر) |

### 9.2. محل فایل کانفیگ OpenCode

- **Linux/macOS:** `~/.config/opencode/opencode.jsonc`
- **Windows:** `C:\Users\<USER>\.config\opencode\opencode.jsonc` (معادل `%USERPROFILE%\.config\opencode\opencode.jsonc`)

اگر پوشه وجود ندارد:

```bash
mkdir -p ~/.config/opencode
```

در PowerShell:

```powershell
New-Item -ItemType Directory -Force "$HOME\.config\opencode"
```

### 9.3. نمونه کامل کانفیگ OpenCode (نسخه‌های 2.5.x و 2.6.x)

فایل `~/.config/opencode/opencode.jsonc` را باز کنید و در صورت نبود، بسازید. اگر از قبل تنظیماتی دارید، فقط بلوک `providers` و مدل را با فایل خودتان ادغام کنید تا بقیه تنظیمات پاک نشود.

```jsonc
// ~/.config/opencode/opencode.jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "model": "opencode-unlimited-proxy/deepseek-v4.1-flash-free",
  "providers": {
    "opencode-unlimited-proxy": {
      "package": "@opencode/ai/providers/openai-compatible",
      "name": "opencode-unlimited-proxy",
      "settings": {
        "baseURL": "http://127.0.0.1:8080/v1",
        "apiKey": "local-test-key"
      },
      "models": {
        "big-pickle": {},
        "muse-ember-1.1-free": {},
        "iceman-free": {},
        "deepseek-v4.1-flash-free": {},
        "flint-v1.1-free": {},
        "hy4-flash-free": {},
        "mimo-v2.6-flash-free": {},
        "nemotron-3.5-lightning-free": {},
        "nemotron-3.5-super-vl-free": {},
        "subq-savant-1.4-free": {}
      }
    }
  }
}
```

**نکات مهم کانفیگ:**

- اگر برای درگاه API Key سفارشی ساخته‌اید، مقدار `"apiKey": "local-test-key"` را با همان کلید عوض کنید.
- اگر پورت را عوض کرده‌اید، `baseURL` را هم به‌روز کنید (مثلاً `http://127.0.0.1:18080/v1`).
- در OpenCode نسخه‌های 2.5.x و 2.6.x بلوک provider باید زیر `providers` (جمع) باشد و ساختار هر provider به‌صورت `package` + `settings` است؛ از کلید قدیمی `provider` (مفرد) و فیلدهای `npm` + `options` استفاده نکنید. اگر این بلوک را داخل `provider` قدیمی بگذارید، خطای `Unsupported package for ...:` می‌گیرید.
- `package` باید دقیقاً `@opencode/ai/providers/openai-compatible` باشد.
- فهرست مدل‌ها در این نمونه یک **عکس لحظه‌ای** است، نه قرارداد دائمی. فهرست واقعی را همیشه از `/v1/models` بگیرید:
  ```bash
  curl -s http://127.0.0.1:8080/v1/models \
    -H "Authorization: Bearer local-test-key"
  ```
- اگر از `.json` به‌جای `.jsonc` استفاده می‌کنید، کامنت‌های `//` را حذف کنید تا JSON خالص باشد.
- بعد از ویرایش کانفیگ، OpenCode (CLI یا Desktop) را کامل ری‌استارت کنید.

### 9.4. تست در OpenCode

در Terminal:

```bash
opencode run "23*17 ?"
```

در صورت تنظیم درست، پاسخ باید `42` باشد. همچنین می‌توانید در رابط OpenCode (CLI یا Desktop) مدل `opencode-unlimited-proxy/deepseek-v4.1-flash-free` یا یکی دیگر از مدل‌های فهرست را انتخاب کنید.

### 9.5. درباره مدل‌ها و محدودیت‌ها

- مدل پیش‌فرض نمونه: `deepseek-v4.1-flash-free` که انتخاب امنی برای شروع است.
- مدل `jev-1.13-free` در فهرست بالا نیست چون یک مدل تصمیم‌گیری System One است، نه chat؛ عمداً از انتخابگر حذف شده است.
- مدل‌های Reasoning ممکن است بودجه `max_tokens` را صرف استدلال کنند و پاسخ خالی برگردانند؛ در این صورت `max_tokens` را بالا ببرید یا مدل دیگری انتخاب کنید.
- اگر نام یک مدل از فهرست حذف شده باشد، خطا می‌دهد (در موتور v1.5.2 ممکن است `410 Gone` باشد). نام‌های قدیمی را از کانفیگ حذف کنید و نام‌های زنده را از `/v1/models` بردارید.
- یک باگ شناخته‌شده تبدیل در مدل‌های Reasoning برای `messages[N].reasoning` در چندنوبتی وجود دارد؛ اگر خطای `[400] ... messages[N].reasoning` دیدید، مدل غیر Reasoning انتخاب کنید یا فیلد reasoning را از سمت کلاینت غیرفعال کنید.

### 9.6. استفاده از 9router / OmniRoute (اختیاری)

اگر از این ابزارها استفاده می‌کنید:

**9router:**

| فیلد | مقدار |
|---|---|
| Base URL | `http://127.0.0.1:8080/v1` |
| API key | کلید درگاه (`local-test-key` یا کلید ساخته‌شده) |
| Model prefix | مثلاً `oc2` |
| API type | `chat` |

سپس مدل را به شکل `oc2/deepseek-v4.1-flash-free` صدا بزنید. ممکن است 9router تست اتصال را `unavailable` نشان دهد، چون درخواست تست آن اثر انگشت کلاینت رسمی را ندارد؛ با یک درخواست واقعی بررسی کنید.

**OmniRoute:** یک نود OpenAI-compatible روی `http://127.0.0.1:8080/v1` با همان کلید اضافه کنید و مدل را از طریق `<prefix>/<model>` انتخاب کنید.

---

## 10. استفاده روزمره، مدیریت و به‌روزرسانی

### 10.1. دستورات اصلی مدیریت

از ریشه پروژه:

**حالت پیش‌فرض WARP:**

```bash
# اجرا
(cd stack && docker compose up -d)

# مشاهده وضعیت
docker compose -f stack/docker-compose.yml ps

# توقف و حذف کانتینرها (والیوم‌ها حفظ می‌شوند)
docker compose -f stack/docker-compose.yml down

# ری‌استارت موتور
docker compose -f stack/docker-compose.yml restart opencode-engine

# اعمال تغییرات config.json یا .env و ری‌استارت موتور
docker compose -f stack/docker-compose.yml up -d
docker compose -f stack/docker-compose.yml restart opencode-engine
```

**حالت Bridge:**

```bash
# اجرا
docker compose -f stack/docker-compose.bridge.yml up -d

# وضعیت
docker compose -f stack/docker-compose.bridge.yml ps

# توقف
docker compose -f stack/docker-compose.bridge.yml down

# اعمال تغییرات و ری‌استارت
docker compose -f stack/docker-compose.bridge.yml up -d
docker compose -f stack/docker-compose.bridge.yml restart opencode-engine
```

> `config-init` در هر بار `up -d` کانفیگ را از `stack/config.json` + متغیرهای `.env` دوباره داخل والیوم می‌نویسد. بنابراین ویرایش‌هایی که در داشبورد WebUI انجام دهید ممکن است در `up` بعدی از بین بروند. تغییرات پایدار را در `stack/config.json` یا `stack/.env` بدهید.

### 10.2. توقف بدون حذف داده‌ها

`docker compose ... stop` کانتینرها را متوقف می‌کند ولی حذف نمی‌کند. `down` کانتینرها و شبکه را حذف می‌کند ولی والیوم‌های نام‌دار (از جمله `stack_ofu-engine` یا `stack_ofu-engine-bridge`) را نگه می‌دارد.

اگر واقعاً می‌خواهید همه چیز از جمله والیوم پاک شود (غیرقابل بازگشت):

```bash
docker compose -f stack/docker-compose.yml down -v
```

### 10.3. به‌روزرسانی پروژه

```bash
git pull
```

اگر خودتان `stack/config.json` را تغییر داده‌اید (مثلاً اندازه استخر WARP یا فهرست پروکسی‌ها) یا قصد تغییر تعداد نودهای استخر خارجی را دارید، فایل Compose را دوباره بسازید:

```bash
python3 stack/generate-compose.py
```

> **هشدار:** اگر `warp.enabled` را `false` کرده‌اید (سناریو C)، اجرای `generate-compose.py` فایل `stack/docker-compose.yml` را به حالت استخر خارجی قدیمی (با سرویس‌های `warp`، `tinyproxy` و `ofu-dedupe`) برمی‌گرداند. در این حالت یا فقط `docker compose -f stack/docker-compose.yml pull` و `up -d` را اجرا کنید و یا اگر واقعاً استخر خارجی را می‌خواهید، مولد را اجرا کنید. تغییرات خودکار مخزن پس از `git pull` معمولاً خودشان شامل نسخه به‌روز `stack/docker-compose.yml` هستند.

اگر `warp.enabled: true` باشد، اجرای `generate-compose.py` فقط `docker-compose.yml` را در حالت WARP موتور بازتولید می‌کند و `proxies`/`proxyfile` موجود در `stack/config.json` را حفظ می‌کند. در حالت `warp.enabled: false` (استخر خارجی قدیمی) مولد آرایه `proxies` را با نودهای محلی بازنویسی می‌کند و `proxyfile` را تغییر نمی‌دهد.

سپس ایمیج‌ها را به‌روزرسانی و استک را دوباره اجرا کنید:

```bash
docker compose -f stack/docker-compose.yml pull
docker compose -f stack/docker-compose.yml up -d
```

در حالت Bridge:

```bash
docker compose -f stack/docker-compose.bridge.yml pull
docker compose -f stack/docker-compose.bridge.yml up -d
```

بعد از به‌روزرسانی دوباره `scripts/smoke.sh` را اجرا کنید.

### 10.4. پشتیبان‌گیری از تنظیمات

فایل‌های مهم برای نگه‌داری:

- `stack/.env` (کلیدها و رمزها — محرمانه)
- `stack/config.json` (تنظیمات WARP، پروکسی‌ها و پورت‌ها)
- فایل پروکسی‌ها اگر از سناریو C استفاده می‌کنید.

فایل `stack/docker-compose.yml` را دستی ویرایش یا کپی نکنید؛ نسخه اصلی در `stack/generate-compose.py` است.

---

## 11. پایش سلامت و بررسی درگاه

### 11.1. داشبورد وب

آدرس: `http://127.0.0.1:8081`

- نام کاربری پیش‌فرض: `admin`
- رمز پیش‌فرض: `changeme-changeme` (اگر ویزارد رمز جدید نساخته باشد)

در داشبورد توزیع درخواست‌ها، سلامت بالادستی، شمارنده‌ها و نرخ خطاها نمایش داده می‌شود.

> حتماً از `http://127.0.0.1:8081` استفاده کنید، نه `https://` یا `http://localhost:8081`؛ در غیر این صورت ممکن است خطای SSL ببینید.

### 11.2. سلامتی موتور و WARP

| حالت | دستور | نکته |
|---|---|---|
| WARP پیش‌فرض | `curl -s http://127.0.0.1:8080/healthz` | `warp.status=ready` و `warp.active >= 1` مطلوب است |
| Bridge | `curl -s http://127.0.0.1:8080/healthz` | WARP غیرفعال است؛ `proxies` و وضعیت `ready` را نشان می‌دهد |
| لاگ موتور WARP | `docker logs ofu-engine` | دنبال `warp`، `egress ... ready at`، `429`، `403` بگردید |
| لاگ موتور Bridge | `docker logs ofu-engine-bridge` | خطاهای اتصال یا احراز هویت را ببینید |
| استخر خارجی | `docker logs ofu-dedupe` | وضعیت live/distinct و DRAINED را نشان می‌دهد |

مثال مفید برای فیلتر لاگ:

```bash
docker logs ofu-engine 2>&1 | grep -iE 'warp|429|403'
```

### 11.3. بررسی مدل‌ها و تست چت با curl

(کلید را با کلید خودتان عوض کنید)

```bash
curl -s http://127.0.0.1:8080/v1/models \
  -H "Authorization: Bearer local-test-key"
```

تست یک پاسخ چت:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer local-test-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash-free",
    "stream": false,
    "max_tokens": 200,
    "messages": [
      {"role": "user", "content": "Reply with exactly: OK"}
    ]
  }'
```

اگر پاسخ پاسخ درست `OK` برگرداند، درگاه کار می‌کند.

---

## 12. عیب‌یابی کامل

| علامت / خطا | علت و راه‌حل |
|---|---|
| `permission denied` یا `cannot connect to Docker daemon` | Docker در حال اجرا نیست یا کاربر دسترسی ندارد. روی Linux گروه `docker` را تنظیم کنید یا با `sudo` اجرا کنید؛ روی Windows/macOS Docker Desktop را باز کنید. |
| `config-init` می‌گوید شرایط WARP پذیرفته نشده | در `stack/.env` باید `WARP_ACCEPT_TOS=1` باشد. اگر از ویزارد استفاده نکردید، دستی اضافه کنید یا `./scripts/setup.sh --accept-tos ...` را اجرا کنید. |
| روی Windows/macOS حالت پیش‌فرض اجرا نمی‌شود | Docker Desktop از Host Network/TUN پشتیبانی نمی‌کند. از `stack/docker-compose.bridge.yml` استفاده کنید (سناریو B). |
| `warp.status` برابر `degraded` یا `starting` است | ثبت WARP ناموفق یا محدودشده است. خروجی UDP 2408 و لاگ `docker logs ofu-engine` را بررسی کنید. |
| خطای `403 FreeTierError` | فقط به `type` نگاه نکنید؛ **پیام** مهم است: `can only be used from within OpenCode` یعنی Gate درخواست (با `gate-probe.py` بررسی کنید)؛ `not available in your country` یعنی Region Block که هیچ هدری حلش نمی‌کند؛ `Upgrade Required` یعنی اثر انگشت کلاینت قدیمی شده؛ مشکل احراز هویت یعنی کلید. |
| خطای OpenCode: `Unsupported package for <provider>/<model>:` | بلوک provider را داخل کلید قدیمی `provider` (مفرد) گذاشته‌اید که فقط `npm` + `options` را می‌شناسد. آن را زیر کلید `providers` (جمع) با `package` + `settings` منتقل کنید (فرمت جاری در 2.5.x و 2.6.x)؛ بخش ۹.۳. |
| خطای `429 FreeUsageLimitError` | سهمیه روزانه بلوک خروجی تمام شده است، نه خرابی درگاه. تا `00:00 UTC` صبر کنید، `warp.pool_size` یا `retry.max_attempts` را بالا ببرید، یا IPv6 `/64` مناسب تنظیم کنید. در Bridge با `direct` فقط یک بلوک دارید. |
| پاسخ Reasoning با HTTP 200 ولی محتوای خالی | مدل بودجه را صرف استدلال کرده است. `max_tokens` را بالا ببرید (مثلاً 300 یا بیشتر) یا مدل غیر Reasoning انتخاب کنید. |
| خطای `[400] ... messages[N].reasoning` در چندنوبتی | باگ شناخته‌شده تبدیل فیلد reasoning در مدل‌های Reasoning است. مدل غیر Reasoning انتخاب کنید یا فیلد reasoning را از سمت کلاینت غیرفعال کنید. |
| Browser خطای `SSL_ERROR_RX_RECORD_TOO_LONG` می‌دهد | از `https://` یا `localhost` استفاده کرده‌اید. از `http://127.0.0.1:8081` استفاده کنید. |
| `bind: address already in use` یا پورت اشغال است | پورت 8080 یا 8081 توسط برنامه دیگری گرفته شده. در `.env` مقدار `LISTEN_PORT` و `WEBUI_PORT` را عوض کنید، سپس استک را دوباره بالا بیاورید. |
| تغییرات `stack/config.json` اعمال نمی‌شود | موتور کانفیگ را از والیوم نام‌دار می‌خواند و `config-init` آن را دوباره می‌نویسد. بعد از ویرایش: `docker compose -f stack/docker-compose.yml up -d; docker compose -f stack/docker-compose.yml restart opencode-engine`. اگر لازم شد والیوم را از صفر بسازید: `docker compose -f stack/docker-compose.yml down; docker volume rm stack_ofu-engine; docker compose -f stack/docker-compose.yml up -d`. |
| خطای `rename ... device or resource busy` در استارت | مسیر کانفیگ را مستقیم bind mount کرده‌اید؛ باید توسط `config-init` کپی شود (فایل‌های Compose پروژه همین کار را می‌کنند). |
| `proxyconnect tcp: ... connection refused` | مربوط به حالت استخر خارجی قدیمی است: نود/پروکسی آن در دسترس نیست. `docker compose ps` و `docker logs ofu-warp-a` یا `docker logs ofu-proxy-a` را بررسی کنید. |
| `no healthy anonymous proxies available` | در حالت استخر خارجی همه نودها Health Check را رد کرده‌اند. ثبت WARP و لاگ نودها را بررسی کنید. |
| `502 all upstream attempts failed` (در لاگ: `...: EOF`) یا `504 upstream request timed out` / `context deadline exceeded` با پروکسی شخصی/SOCKS | مسیر پروکسی قبل از دریافت هدرهای بالادست متوقف یا قطع شده است. `/healthz` را از نظر `proxies.unhealthy`، لاگ موتور را از نظر `proxy became unavailable` یا `dial tcp <proxy>: i/o timeout`، و دسترسی TCP را از داخل کانتینر بررسی کنید (`docker exec ofu-engine-bridge nc -z -w 5 <proxy-host> <proxy-port>` یا `ofu-engine` روی Linux). یک پروکسی ثابت برای هر درخواست فقط یک تلاش دارد و از `retry.max_attempts` استفاده نمی‌کند؛ میزبان/شبکه پروکسی را درست کنید یا چند ورودی پایدار اضافه کنید. برنامه‌های هاست که از direct/VPN/Proxifier استفاده می‌کنند مسیر پروکسی کانتینر را به اشتراک نمی‌گذارند. |
| `/healthz` وضعیت `degraded` با `model_catalog_stale` (`models.stale: true`) نشان می‌دهد ولی پروکسی‌ها سالم‌اند | به‌روزرسانی دوره‌ای کاتالوگ ناموفق بوده و فهرست کش‌شده قدیمی‌تر از `stale_after_seconds` (600) است. مدل‌های فعلی هنوز کار می‌کنند؛ لاگ موتور را از نظر `model catalog refresh failed` یا `OpenCode capability catalog refresh failed` بررسی کنید، خروجی/پروکسی را سالم کنید و منتظر به‌روزرسانی موفق بعدی بمانید. |
| Smoke Test در Bridge در مرحله WARP `SKIP` می‌دهد | طبیعی است؛ در حالت Bridge موتور WARP را غیرفعال می‌کند و پورت محلی هم ندارد. |
| Smoke Test در حالت WARP می‌گوید سهمیه تمام است | تا `00:00 UTC` صبر کنید یا استخر را بزرگ‌تر کنید یا IPv6 `/64` را درست کنید. |
| OpenCode provider را نشان نمی‌دهد | مسیر فایل کانفیگ را بررسی کنید (`~/.config/opencode/opencode.jsonc`)، JSONC را از نظر کاما و آکولاد چک کنید، `baseURL` باید `/v1` داشته باشد، `package` دقیق باشد و بعد از ویرایش OpenCode را کامل ری‌استارت کنید. |
| OpenCode خطای اتصال یا 401 می‌دهد | موتور روشن است؟ `curl -s http://127.0.0.1:8080/healthz` را بررسی کنید. `apiKey` در OpenCode باید دقیقاً با یکی از کلیدهای `server_keys`/`OPENCODE2API_SERVER_KEYS` در `stack/.env` یکی باشد. پورت `baseURL` را هم بررسی کنید. |
| مدل در OpenCode پیدا یا اجرا نمی‌شود | نام مدل ممکن است از فهرست رایگان حذف شده باشد. فهرست زنده را با `/v1/models` بگیرید و فهرست `models` کانفیگ را با آن هماهنگ کنید. |
| `--ipv6 auto` پیشوندی پیدا نمی‌کند یا `--ipv6` خطا می‌دهد | خروجی `ip -6 addr show scope global` را بررسی کنید. آدرس باید Global و Routed باشد نه Link-Local. پیشوند صریح باید `/64` یا کوتاه‌تر (مثل `/56`) باشد و پیشوند بلندتر از `/64` رد می‌شود؛ در حالت `auto` آدرس با پیشوند بلندتر از `/64` با هشدار به شبکه `/64` کوتاه می‌شود. اگر پیشوندی ندارید، از Bridge/پروکسی شخصی استفاده کنید. |
| کلید دستی رد می‌شود | کلید نباید کاراکتر کنترلی، `"`، `\`، `&` یا `|` داشته باشد. از `--generate-keys` استفاده کنید. برای چند کلید، `OPENCODE2API_SERVER_KEYS` را در `.env` به‌صورت آرایه JSON معتبر بنویسید (رشته‌های داخل گیومه دوتایی، بدون escape با بک‌اسلش یا کامای اضافه). |
| اسکریپت `.sh` اجرا نمی‌شود (`Permission denied` / `bash: ...`) | از `bash scripts/setup.sh ...` یا در Windows از Git Bash استفاده کنید. |
| صفحه داشبورد باز نمی‌شود | پورت `WEBUI_PORT` (پیش‌فرض 8081) و روشن بودن کانتینر را بررسی کنید؛ آدرس درست `http://127.0.0.1:8081` است. |
| داشبورد خطای `ERR_EMPTY_RESPONSE` یا «This page isn't working» می‌دهد ولی کانتینر بالاست | یک ابزار پروکسی شفاف مثل Proxifier، ProxyBridge یا Clash TUN ترافیک `127.0.0.1` را هم به پروکسی می‌فرستد و پروکسی نمی‌تواند به loopback کلاینت برگردد. در Proxifier یک قاعده `Direct` برای `localhost; 127.0.0.1; ::1` بسازید (اگر قاعده `Localhost Bypass` از قبل هست، آن را فعال کنید) و آن را بالای قاعده catch-all قرار دهید. برای تشخیص، از داخل WSL دستور `curl http://127.0.0.1:8081/` را اجرا کنید؛ اگر 200 داد، مشکل از پروکسی ویندوز است، نه استک. |

---

## 13. امنیت، حریم خصوصی و شرایط استفاده

### 13.1. امنیت محلی

- این پروژه برای استفاده **تک‌کاربره و محلی** طراحی شده است. هر دو شنونده به‌صورت پیش‌فرض روی `127.0.0.1` bind می‌شوند.
- `anonymous: true` در `stack/config.json` یعنی درگاه از مسیر رایگان و بدون کلید بالادستی OpenCode استفاده می‌کند؛ با این حال کلاینت‌های محلی باید `server_keys` را در هدر `Authorization: Bearer ...` بفرستند. چون هر چیزی که به پورت 8080 دسترسی داشته باشد می‌تواند سهمیه شما را مصرف کند، **پورت 8080 را به شبکه/اینترنت باز نکنید.**
- کلید پیش‌فرض `local-test-key` و رمز `changeme-changeme` فقط برای محیط محلی امن هستند. حتماً از `--generate-keys` استفاده کنید یا مقادیر قوی بگذارید.
- فایل `stack/.env` حاوی اطلاعات محرمانه است؛ آن را در Git قرار ندهید و دسترسی آن را محدود کنید:
  ```bash
  chmod 600 stack/.env
  ```
- اگر می‌خواهید از سیستم دیگری به درگاه وصل شوید، آن را پشت VPN یا Reverse Proxy با TLS قرار دهید و احراز هویت واقعی (`server_keys` قوی) تنظیم کنید؛ bind را به `0.0.0.0` باز نکنید.

### 13.2. محدودیت سهمیه

- سرویس رایگان OpenCode سهمیه را به‌ازای هر بلوک خروجی محاسبه می‌کند: `/64` برای IPv6 و `/32` برای IPv4، با ریست روزانه در `00:00 UTC`.
- چند خروجی که همگی در یک بلوک باشند، یک سهمیه دارند نه چند سهمیه.
- WARP روی IPv4 از NAT مشترک استفاده می‌کند که معمولاً توسط کاربران دیگر مصرف شده است؛ به همین دلیل IPv6 `/64` توصیه می‌شود.
- چرخش خروجی سقف سهمیه را برنمی‌دارد؛ فقط سهمیه چند بلوک را در اختیار می‌گذارد.

### 13.3. شرایط استفاده Cloudflare WARP

- استفاده از WARP تابع شرایط Cloudflare Application Terms است: `https://www.cloudflare.com/application/terms/`
- Cloudflare صریحاً اعلام کرده WARP برای مخفی کردن هویت طراحی نشده و استفاده تجاری/چندکاربره یا ایجاد بار نامتعارف می‌تواند منجر به محدودیت یا بستن حساب شود.
- در این پروژه شرایط **به‌صورت خودکار پذیرفته نمی‌شود**؛ شما باید با `WARP_ACCEPT_TOS=1` یا `--accept-tos` صریحاً آن را بپذیرید. اگر با شرایط موافق نیستید، از Bridge یا پروکسی‌های شخصی (سناریو C) استفاده کنید.

### 13.4. شرایط استفاده OpenCode

- شرایط استفاده سرویس رایگان OpenCode در این پروژه بررسی حقوقی نشده است. ارسال درخواست با اثر انگشت کلاینت رسمی برای دور زدن محدودیت‌های سرویس رایگان ممکن است با شرایط OpenCode در تضاد باشد. تصمیم و مسئولیت آن بر عهده شماست.

### 13.5. مجوزها

- فایل‌های خود این پروژه تحت MIT هستند (`LICENSE`).
- بخش‌های شخص ثالث (از جمله `stack/warp/` با MIT و ایمیج موتور با GPL-3.0) در `NOTICE` توضیح داده شده‌اند.

---

## 14. حذف یا توقف کامل

### توقف و حذف کانتینرها (والیوم‌ها باقی می‌مانند)

حالت WARP پیش‌فرض:

```bash
docker compose -f stack/docker-compose.yml down
```

حالت Bridge:

```bash
docker compose -f stack/docker-compose.bridge.yml down
```

### حذف کامل داده‌های والیوم (غیرقابل بازگشت)

```bash
docker compose -f stack/docker-compose.yml down -v
```

یا:

```bash
docker compose -f stack/docker-compose.bridge.yml down -v
```

### حذف ایمیج‌ها (اختیاری)

```bash
docker image rm ghcr.io/jasonxu114514/opencode2api:v1.5.2
```

### حذف تنظیمات OpenCode

اگر دیگر نمی‌خواهید OpenCode از این درگاه استفاده کند، بلوک `"opencode-unlimited-proxy"` را از `providers` و مقدار `"model"` مربوط به آن را از فایل `~/.config/opencode/opencode.jsonc` حذف کنید و OpenCode را ری‌استارت کنید.

فایل `stack/.env` را هم می‌توانید حذف کنید (این فایل شامل کلید و رمز شماست):

```bash
rm stack/.env
```

---

## 15. مرجع سریع متغیرهای محیطی و دستورات

### 15.1. متغیرهای `stack/.env`

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `WARP_ACCEPT_TOS` | `0` | برای حالت WARP باید `1` باشد تا شرایط Cloudflare پذیرفته شود |
| `WARP_SOURCE_IPV6` | خالی | پیشوند IPv6 مسیریابی‌شده با طول `/64` یا کوتاه‌تر (مثلاً `/56` یا `/48`)؛ طول صریح حفظ می‌شود و پیشوند بلندتر از `/64` رد می‌شود؛ در نبود آن WARP از IPv4 مشترک استفاده می‌کند |
| `OPENCODE2API_SERVER_KEYS` | `local-test-key` | یک کلید محلی یا آرایه JSON از کلیدها (رشته‌های داخل گیومه دوتایی)؛ نباید کاراکتر کنترلی، `"`، `\`، `&` یا `|` داشته باشد |
| `WEBUI_USERNAME` | `admin` | نام کاربری داشبورد |
| `WEBUI_PASSWORD` | `changeme-changeme` | رمز داشبورد؛ حتماً عوض کنید |
| `LISTEN_PORT` | `8080` | پورت API روی `127.0.0.1` |
| `WEBUI_PORT` | `8081` | پورت داشبورد روی `127.0.0.1` |
| `WARP_POOL_SIZE` | `4` | اندازه استخر WARP (1 تا 32) |

### 15.2. تنظیمات مهم `stack/config.json`

| کلید | پیش‌فرض | توضیح |
|---|---|---|
| `listen` | `127.0.0.1:8080` | آدرس شنود API |
| `server_keys` | `["local-test-key"]` | کلید(های) مورد انتظار در هدر Authorization؛ با `OPENCODE2API_SERVER_KEYS` جایگزین می‌شود |
| `anonymous` | `true` | استفاده از مسیر رایگان بدون کلید بالادستی؛ در محیط محلی |
| `warp.enabled` | `true` | فعال بودن استخر WARP مدیریت‌شده موتور |
| `warp.pool_size` | `4` | اندازه استخر (قابل override با `WARP_POOL_SIZE` در `.env`) |
| `warp.stack` | `ipv6` | نوع استک WARP |
| `warp.source_ipv6` | `""` | با `WARP_SOURCE_IPV6` پر می‌شود |
| `warp.proxy_fallback` | `false` | فقط وقتی `warp.enabled: true` است: در صورت خطای 429/محدودیت IP رایگان WARP یا در دسترس نبودن WARP، درخواست‌های عادی را به `proxies`/`proxyfile` می‌فرستد؛ `direct` می‌تواند IP عمومی/خروجی هاست را افشا کند |
| `proxies` | `["direct"]` | فهرست پروکسی‌های HTTP/HTTPS یا SOCKS5 (`socks5h://`) یا `direct`؛ با `proxyfile` ترکیب و تکراری‌ها حذف می‌شوند |
| `proxyfile` | `""` | مسیر نسبی فایل پروکسی داخل `stack/`؛ اگر غیرخالی باشد باید فایل معمولی غیر symlink موجود باشد (نه `config.json`/`.env*`، بدون مسیر مطلق یا `..`) و `config-init` آن را به والیوم موتور کپی می‌کند |
| `retry.max_attempts` | `6` | تعداد تلاش/چرخش خروجی برای یک درخواست |
| `webui.listen` | `127.0.0.1:8081` | آدرس داشبورد |
| `webui.username` / `webui.password` | `admin` / `changeme-changeme` | اطلاعات ورود داشبورد |

### 15.3. دستورات پرکاربرد

```bash
# دریافت پروژه
git clone https://github.com/Pezhman5252/opencode-unlimited-proxy.git
cd opencode-unlimited-proxy

# Linux: راه‌اندازی WARP پیش‌فرض با ویزارد
./scripts/setup.sh --accept-tos --ipv6 auto --generate-keys

# Linux: اجرا
(cd stack && docker compose up -d)

# Windows/macOS: ساخت env (Git Bash) و اجرای Bridge
bash scripts/setup.sh --generate-keys
docker compose -f stack/docker-compose.bridge.yml up -d

# بررسی سلامت
curl -s http://127.0.0.1:8080/healthz
docker compose -f stack/docker-compose.yml ps

# تست کامل
./scripts/smoke.sh

# بررسی مستقیم Gateهای بالادستی (بدون نیاز به استک)
./scripts/gate-probe.py

# تست یک پروکسی
./scripts/proxy-pool.py --test "http://host:port"

# تست فهرست پروکسی و اعمال روی کانفیگ
./scripts/proxy-pool.py --file my_proxies.txt --update-config

# توقف استک
docker compose -f stack/docker-compose.yml down
docker compose -f stack/docker-compose.bridge.yml down
```

### 15.4. تست OpenCode

```bash
opencode run "23*17 ?"
```

اگر پاسخ `42` را دیدید، نصب و اتصال کامل انجام شده است.

---

موفق باشید!
