# النشر على سيرفر خارجي (VPS) — ABBAD INTEL

التهيئة الحالية **standalone للإنتاج**: ملف واحد `docker-compose.production.yml`
لا يُدمج مع `docker-compose.yml` المحلي (دمج compose يوحّد `ports:` فكان سيكشف
الـbackend/frontend علناً متجاوزاً TLS). المنافذ المنشورة الوحيدة: **80/443 على nginx**.
الـDB/Redis على شبكة داخلية (`internal: true`) بلا أي منفذ مستضيف.

## المتطلبات على السيرفر
- VPS ‏(‎2GB RAM كحد أدنى)‎ بنظام Linux، وصول root/`sudo`.
- Docker + Docker Compose plugin، و `certbot` ‏(`apt install certbot`).
- سجل DNS ‏(A/AAAA) للدومين يشير إلى IP السيرفر **قبل** أول نشر (شهادة Let's Encrypt تحتاجه).
- فتح المنافذ 22/80/443 فقط في جدار النار.

## خطوات النشر الأولى
```bash
# 1) نقل المشروع إلى السيرفر (مثال من جهازك):
rsync -az --exclude node_modules --exclude .next --exclude __pycache__ \
  ./ user@SERVER:/opt/abbad-intel/
# أو: git clone <مستودعك> /opt/abbad-intel

# 2) على السيرفر:
cd /opt/abbad-intel
cp .env.production.example .env.production
chmod 600 .env.production

# 3) توليد الأسرار وملؤها في .env.production:
openssl rand -hex 32   # SECRET_KEY
openssl rand -hex 24   # POSTGRES_PASSWORD
openssl rand -hex 24   # REDIS_PASSWORD

# 4) ضبط الدومين في نفس الملف (قيمة واحدة في كل مكان):
#   DOMAIN=news.example.com
#   FRONTEND_URL=https://news.example.com
#   BACKEND_CORS_ORIGINS=["https://news.example.com"]

# 5) النشر (شهادات + بناء + ترحيلات Alembic + تشغيل + فحص صحة):
sudo ./deploy.sh
```

`deploy.sh` يقرأ `DOMAIN` من `.env.production` تلقائياً (أو من البيئة إن عُرّف)،
يتحقق أن `FRONTEND_URL` يحتوي نفس الدومين، يحصل على شهادة في `./certbot/conf`،
يبني الصور، يطبّق `alembic upgrade head`، ثم يفحص `/api/v1/health` عبر HTTPS المحلي.

## بعد النشر
- إنشاء المشرف: املأ `INITIAL_ADMIN_*` في `.env.production` ثم
  `docker compose --env-file .env.production -f docker-compose.production.yml run --rm backend python bootstrap_admin.py`
- تفعيل الجدولة (جمع/تنبيهات): `ENABLE_SCHEDULER=true` في `.env.production` ثم إعادة تشغيل الـbackend.
- النسخ الاحتياطي اليومي (cron):
  `0 2 * * * cd /opt/abbad-intel && ./scripts/pg-backup.sh ./backups newsintel`
- تجديد الشهادة (cron):
  `0 3 * * * certbot renew --webroot -w /opt/abbad-intel/certbot/www --config-dir /opt/abbad-intel/certbot/conf --work-dir /opt/abbad-intel/certbot/work --logs-dir /opt/abbad-intel/certbot/logs && docker compose --env-file /opt/abbad-intel/.env.production -f /opt/abbad-intel/docker-compose.production.yml exec nginx nginx -s reload`

## التحديثات اللاحقة
```bash
cd /opt/abbad-intel && git pull
sudo SKIP_CERTS=1 ./deploy.sh
```

## ملاحظات
- المتصفح يستخدم نفس الأصل (`NEXT_PUBLIC_API_URL` فارغ): `/api/v1` و`/ws/news`
  يمرّان عبر nginx إلى الـbackend — لا حاجة لأي دومين API منفصل.
- النشر بـIP فقط غير مدعوم بالتهيئة الحالية (nginx يتطلب `DOMAIN` وشهادة)؛ استخدم دوميناً.
- التطوير المحلي لم يتغير: `docker-compose.yml` كما هو.
