// Batch 60: Arabic-first news display policy.
// In Arabic UI, an article is only shown when it has a stored Arabic
// title (title_ar) or its original title is already Arabic script.
// Untranslated items trigger a one-shot automatic translation request
// (api.translateArticle) and appear on later refetches once stored.

import { api } from "@/lib/api";

const ARABIC_SCRIPT = /[\u0600-\u06FF]/;

export interface TitleLike {
  id: number;
  title: string;
  title_ar?: string | null;
}

export function isShownArabic(a: TitleLike): boolean {
  return Boolean(a.title_ar) || ARABIC_SCRIPT.test(a.title);
}

export function displayNewsTitle(a: TitleLike): string {
  return a.title_ar || a.title;
}

const attempted = new Set<number>();

/** Fire-and-forget auto-translate for the first `limit` untranslated
 *  items not yet attempted this session. Failures are silent (the item
 *  simply stays hidden until the pipeline stores a translation). */
export function scheduleAutoTranslate(items: TitleLike[], limit = 3): number {  // Batch 61: returns fired count
  let fired = 0;
  for (const a of items) {
    if (fired >= limit) break;
    if (isShownArabic(a) || attempted.has(a.id)) continue;
    attempted.add(a.id);
    fired += 1;
    void api.translateArticle(a.id, "ar").catch(() => undefined);
  }
  return fired;
}
