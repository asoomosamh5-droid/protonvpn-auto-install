"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "@/lib/api";

export type NewsTranslation = {
  translated_title: string | null;
  translated_summary: string | null;
  translated_content: string | null;
  provider: string | null;
  model: string | null;
};

const POLL_MS = 2500;
const JOB_CHECK_MS = 5000;
const TIMEOUT_MS = 120_000;
const TIMEOUT_ERROR = "translation-timeout";

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function hasTranslation(value: {
  available: boolean;
  translated_title?: string | null;
  translated_summary?: string | null;
  translated_content?: string | null;
}): boolean {
  return value.available && Boolean(
    value.translated_title || value.translated_summary || value.translated_content,
  );
}

/**
 * Enqueues (or reuses) an AI translation for an article and polls until the
 * translation row exists or the job fails/times out.
 *
 * The translation is stored server-side by app/ai/analysis.py::translate_article,
 * so a second call for the same (article, target) reuses the stored result
 * instead of creating a new job.
 */
export function useNewsTranslation(params: {
  articleId: number;
  sourceLanguage: string;
  targetLanguage: string;
  auto?: boolean;
  timeoutMessage?: string;
}) {
  const { articleId, sourceLanguage, targetLanguage, auto = false, timeoutMessage } = params;
  const [data, setData] = useState<NewsTranslation | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  const translate = useCallback(async (target: string, request?: number) => {
    const id = request ?? ++requestId.current;
    setData(null);
    setError(null);
    setLoading(true);

    const apply = (value: {
      available: boolean;
      translated_title: string | null;
      translated_summary: string | null;
      translated_content: string | null;
      provider: string | null;
      model: string | null;
    }) => {
      if (!hasTranslation(value)) return false;
      setData({
        translated_title: value.translated_title,
        translated_summary: value.translated_summary,
        translated_content: value.translated_content,
        provider: value.provider,
        model: value.model,
      });
      setError(null);
      return true;
    };

    try {
      const existing = await api.getTranslation(articleId, target);
      if (id !== requestId.current) return;
      if (apply(existing)) {
        setLoading(false);
        return;
      }

      const job = await api.translateArticle(articleId, target);
      if (id !== requestId.current) return;

      const deadline = Date.now() + TIMEOUT_MS;
      let lastJobCheck = 0;

      while (id === requestId.current && Date.now() < deadline) {
        await sleep(POLL_MS);
        if (id !== requestId.current) return;

        try {
          if (apply(await api.getTranslation(articleId, target))) {
            setLoading(false);
            return;
          }
        } catch {
          // The job may still be running; keep polling.
        }

        if (Date.now() - lastJobCheck >= JOB_CHECK_MS) {
          lastJobCheck = Date.now();
          try {
            const { jobs } = await api.getAiJobs(50);
            const jobState = jobs.find((item) => item.id === job.id);
            if (jobState?.status === "failed") {
              setError(jobState.error_message || "Translation failed");
              setLoading(false);
              return;
            }
          } catch {
            // The translation endpoint is still the source of truth.
          }
        }
      }

      if (id === requestId.current) {
        setError(timeoutMessage || TIMEOUT_ERROR);
        setLoading(false);
      }
    } catch (e) {
      if (id === requestId.current) {
        setError(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e));
        setLoading(false);
      }
    }
  }, [articleId, timeoutMessage]);

  useEffect(() => {
    const mine = ++requestId.current;
    setData(null);
    setError(null);
    setLoading(false);

    if (auto && sourceLanguage && sourceLanguage !== targetLanguage) {
      void translate(targetLanguage, mine);
    }

    return () => {
      // Invalidate any in-flight polling loop when the target/article changes.
      requestId.current = mine + 1;
    };
  }, [articleId, sourceLanguage, targetLanguage, auto, translate]);

  return { data, loading, error, translate };
}