# قائمة رفع المشروع إلى السيرفر (الدفعات ٦–١١)

> الوضع الحالي: `origin/main` عند الدفعة ٥ (`f4ded95`). الدفعات ٦–١١ جاهزة
> كرقع متسلسلة. طبّقها **بالترتيب نفسه** على فرع واحد ثم ادفع مرة واحدة.

## ١) ترتيب الرقع (مهم)

| # | الرابط | المحتوى |
|---|---|---|
| ١ | https://paste.rs/ccWoR | الدفعتان ٦+٧ (قارئا Telegram/YouTube، الكاميرات، الطبقة المجانية/Neon) |
| ٢ | https://paste.rs/PE4GC | الدفعة ٨ (تحديث الواجهة والتنقل) |
| ٣ | https://paste.rs/L1DZm | الدفعة ٩ (التلفزيون المباشر، إحداثيات الكاميرات الرسمية) |
| ٤ | https://paste.rs/ed7EH | الدفعة ١٠ (حارس مساحة قاعدة البيانات + ٣ قنوات) |
| ٥ | رابط الدفعة ١١ في رسالة التسليم | ٥ قنوات موثّقة + بطاقة مساحة التخزين في صفحة صحة النظام |

> إن ظهر خطأ «already exists» عند تطبيق رقعة فمعناها أنك طبّقتها سابقاً — تخطّها.

## ٢) التطبيق والدفع (من مجلد المستودع)

```bash
git checkout main
git pull
# نزّل كل رقعة من رابطها أعلاه باسم واضح ثم:
git apply batch67-free.patch
git apply batch8.patch
git apply batch9.patch
git apply batch10.patch
git apply batch11.patch
git status            # تأكد: لا ملفات غريبة (PROJECT_CONTEXT.md إلخ)
git add backend frontend render.yaml docs
git commit -m "Batches 6-11: free-tier fit, UI refresh, live TV, retention guardrail, verified channels"
git push origin main
```

(اختياري لكن موصى به قبل الدفع: `pytest backend/tests/` و`npm test` في الواجهة —
المشروع لا يحتاج PostgreSQL ل/suite الأساسية لكن بعض الاختبارات القديمة تحتاجه.)

## ٣) إعدادات Render (مرة واحدة)

1. **Blueprint Sync**: بعد الدفع، من Render Dashboard افتح المشروع واضغط
   **Manual Deploy ← Deploy latest commit** أو انتظر النشر التلقائي.
   تتضمن `render.yaml` الآن: `AUTO_TRANSLATE_ENABLED=false`، تجميعة `120s`،
   `RETENTION_MAX_AGE_DAYS=90`، حجم اتصالات صغير مناسب للطبقة المجانية.
2. **`DATABASE_URL` (إلزامي!)**: من لوحة تحكم خدمة الخلفية ← Environment،
   الصق رابط اتصال **Neon** التجميعي (pooled) — لا تضعه في الكود أبداً.
   بدونها سيُستخدم PostgreSQL المجاني الذي يُحذف بعد ٣٠ يوماً.
3. تحقق أن `NEXT_PUBLIC_API_URL` في خدمة الواجهة يشير لعنوان الخلفية
   (مضبوط أصلاً في `render.yaml`).

## ٤) التحقق بعد النشر (بالترتيب)

- [ ] سجلّات الخلفية: `Ready` خلال أقل من دقيقة (المصادر تُبذر في الخلفية ولا تحجب المنفذ)
- [ ] `GET https://<backend>/api/v1/health` يعيد `200`
- [ ] افتح الواجهة ← `/live` تظهر القنوات (١٣ قناة بث مباشر)
- [ ] `/system-health` تعرض بطاقة **مساحة التخزين** مع عدّادات حقيقية
- [ ] بعد يوم: سجلّ `retention sweep` عند حذف أي محتوى قديم (المحفوظات مستثناة دائماً)

## ٥) ملاحظات

- الترجمة الآلية **مطفأة افتراضياً** على الخطة المجانية؛ فعّلها بـ
  `AUTO_TRANSLATE_ENABLED=true` + مزوّد فقط إن رفعت الخطة لاحقاً.
- تعطيل تنظيف المساحة: `RETENTION_MAX_AGE_DAYS=0` (غير موصى به على القاعدة الصغيرة).
- التراجع: من Render ← Deploys اختر نشراً سابقاً، أو `git revert` ثم دفع جديد.
