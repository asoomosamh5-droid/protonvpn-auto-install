#!/usr/bin/env bash

OUTPUT="PROJECT_SUMMARY.txt"
echo "=== بدأ فحص مشروع NEWSINTEL PRO ===" > $OUTPUT
date >> $OUTPUT

echo -e "\n==================== 1. بنية المجلدات ====================" >> $OUTPUT
ls -la >> $OUTPUT
echo -e "\n--- شجرة المجلدات (بدون node_modules و .next و .git) ---" >> $OUTPUT
find . -maxdepth 3 -not -path '*/.*' -not -path '*node_modules*' -not -path '*__pycache__*' -not -path '*.next*' | sort >> $OUTPUT

echo -e "\n==================== 2. إعدادات النشر والبيئة (Render & Configs) ====================" >> $OUTPUT
if [ -f "render.yaml" ]; then
    echo "--- render.yaml ---" >> $OUTPUT
    cat render.yaml >> $OUTPUT
fi

if [ -f "frontend/next.config.js" ]; then
    echo "--- frontend/next.config.js ---" >> $OUTPUT
    cat frontend/next.config.js >> $OUTPUT
elif [ -f "frontend/next.config.mjs" ]; then
    echo "--- frontend/next.config.mjs ---" >> $OUTPUT
    cat frontend/next.config.mjs >> $OUTPUT
fi

if [ -f "frontend/package.json" ]; then
    echo "--- frontend/package.json (Dependencies) ---" >> $OUTPUT
    cat frontend/package.json >> $OUTPUT
fi

echo -e "\n==================== 3. فحص الباك إند (FastAPI / Auth / News) ====================" >> $OUTPUT
if [ -f "backend/app/main.py" ]; then
    echo "--- backend/app/main.py ---" >> $OUTPUT
    cat backend/app/main.py >> $OUTPUT
fi

if [ -f "backend/app/core/config.py" ]; then
    echo "--- backend/app/core/config.py ---" >> $OUTPUT
    cat backend/app/core/config.py >> $OUTPUT
fi

echo "--- البحث عن ملفات الـ Auth والتحقق من التوكن ---" >> $OUTPUT
find backend/app -type f \( -name "*auth*" -o -name "*deps*" -o -name "*security*" \) -exec echo "File: {}" \; -exec cat {} \; >> $OUTPUT 2>/dev/null

echo "--- ملفات News API Routers (لفحص سبب الـ 401) ---" >> $OUTPUT
find backend/app -type f -name "*news*.py" -exec echo "File: {}" \; -exec cat {} \; >> $OUTPUT 2>/dev/null

echo -e "\n==================== 4. فحص الفرونت إند (React Hooks & Dashboard) ====================" >> $OUTPUT
if [ -f "frontend/src/lib/use-live.ts" ]; then
    echo "--- frontend/src/lib/use-live.ts ---" >> $OUTPUT
    cat frontend/src/lib/use-live.ts >> $OUTPUT
fi

if [ -f "frontend/src/app/dashboard/page.tsx" ]; then
    echo "--- frontend/src/app/dashboard/page.tsx ---" >> $OUTPUT
    cat frontend/src/app/dashboard/page.tsx >> $OUTPUT
fi

echo "--- البحث عن Hooks مستخدمة بعد شروط return (سبب خطأ #310 / #185) ---" >> $OUTPUT
grep -rnE "(if\s*\(.*\)\s*return|useState|useEffect|useMemo|useCallback)" frontend/src/app --include="*.tsx" --include="*.ts" >> $OUTPUT 2>/dev/null

echo -e "\n==================== 5. حالة Git وآخر التعديلات ====================" >> $OUTPUT
git status >> $OUTPUT 2>/dev/null
git log --oneline -10 >> $OUTPUT 2>/dev/null

echo "=== اكتمل الفحص وتم حفظ النتيجة في: $OUTPUT ==="
