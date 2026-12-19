"use client";

import { Languages, Loader2, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { NewsArticle } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

import { useNewsTranslation } from "./use-news-translation";

function normalizeLanguage(value?: string | null): string {
  return (value || "ar").split("-")[0].split("_")[0].toLowerCase() || "ar";
}

export function NewsTranslationPanel({ article }: { article: NewsArticle }) {
  const { t, lang } = useI18n();
  const sourceLang = normalizeLanguage(article.language);
  const otherLang = lang === "ar" ? "en" : "ar";
  const targetLang = sourceLang === lang ? otherLang : lang;
  const auto = sourceLang !== lang;

  const { data, loading, error, translate } = useNewsTranslation({
    articleId: article.id,
    sourceLanguage: sourceLang,
    targetLanguage: targetLang,
    auto,
    timeoutMessage: t("tr_translation_timeout"),
  });

  return (
    <Card className="space-y-3 border-l-4 border-l-primary">
      <div className="flex flex-wrap items-center gap-2">
        <Languages className="h-4 w-4 text-primary" />
        <span className="text-sm font-semibold">{t("tr_ai_translation")}</span>
        <span className="text-xs text-muted-foreground">
          ({t("tr_translate_to")} {targetLang.toUpperCase()})
        </span>

        {loading && (
          <span className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
            <Loader2 className="h-3 w-3 animate-spin" />
            {t("tr_translating")}
          </span>
        )}

        {!loading && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => void translate(targetLang)}
            disabled={loading}
            title={t("tr_translate")}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {t("tr_translate")}
          </Button>
        )}
      </div>

      {error && (
        <p className="text-xs text-destructive" dir="auto">
          {t("tr_translation_error")}:{" "}
          {error === "translation-timeout" ? t("tr_translation_timeout") : error}
        </p>
      )}

      {data && (
        <div className="space-y-2 text-sm leading-relaxed" dir="auto">
          {data.translated_title && (
            <>
              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                {t("tr_translated")}
              </p>
              <p className="font-semibold">{data.translated_title}</p>
            </>
          )}

          {data.translated_summary && <p className="leading-relaxed">{data.translated_summary}</p>}

          {data.translated_content && data.translated_content !== data.translated_summary && (
            <details className="rounded border p-2 text-xs">
              <summary className="cursor-pointer font-medium">{t("tr_translated_content")}</summary>
              <p className="mt-2 whitespace-pre-line leading-relaxed">{data.translated_content}</p>
            </details>
          )}

          {data.provider && data.model && (
            <p className="text-[10px] text-muted-foreground">
              {t("tr_translated")} • {data.provider} {data.model}
            </p>
          )}
        </div>
      )}

      {!data && !loading && !error && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-xs text-muted-foreground">{t("tr_no_translation")}</p>
          <Button type="button" size="sm" onClick={() => void translate(targetLang)}>
            <Languages className="h-3.5 w-3.5" />
            {t("tr_translate")}
          </Button>
        </div>
      )}
    </Card>
  );
}