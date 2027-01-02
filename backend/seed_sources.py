"""Idempotent managed news sources + disabled social source templates.

Managed news sources (credential-free connectors) are code-owned:
inserted when absent, and config/url/language/interval reconciled
to the defaults below when present (is_active is never touched, so
an operator-disabled source stays disabled).

Keyless public social readers (telegram_web / youtube_rss) are
managed ACTIVE sources like RSS — no credential exists to add.

Credentialed social sources are seeded DISABLED (is_active=False) as templates:
every social connector requires an operator API credential from
environment variables (X_BEARER_TOKEN, REDDIT_CLIENT_ID/SECRET,
TELEGRAM_BOT_TOKEN, YOUTUBE_API_KEY). Add the key in the deployment
environment, then enable the row in the admin UI. Meta/TikTok are
intentionally omitted: their connectors are stubs that never return
data, so seeding rows for them would only produce permanent errors.

Run inside the backend container (DB is network-internal):
    python seed_sources.py
"""
import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, check_db_connection
from app.db.models import Camera, CameraSource, NewsSource

ALJAZEERA_FEED = (
    "https://www.aljazeera.net/aljazeerarss/"
    "a7c186be-1baa-4bd4-9d80-a84db769f779/73d0e1b4-532f-45ef-b135-bfdff8b8cab9"
)  # Batch 89: probe-verified current feed id (was rotating stale GUID)


def _rss(name: str, url: str, language: str, interval: int = 900, limit: int = 25):
    return {
        "name": name,
        "type": "rss",
        "url": url,
        "language": language,
        "is_active": True,
        "collect_interval_seconds": interval,
        "config": {"url": url, "limit": limit, "language": language},
    }


def _telegram_web(name: str, channel: str, language: str = "ar", interval: int = 900):
    """Keyless public Telegram channel (t.me/s preview page)."""
    return {
        "name": name,
        "type": "telegram_web",
        "url": f"https://t.me/s/{channel}",
        "language": language,
        "is_active": True,
        "collect_interval_seconds": interval,
        "config": {"channel": channel, "language": language, "limit": 25},
    }


def _youtube_rss(name: str, channel_id: str, handle: str | None = None,
                 language: str = "ar", interval: int = 1800):
    """Keyless public YouTube channel RSS feed (videos.xml)."""
    cfg = {"channel_id": channel_id, "language": language, "limit": 25}
    if handle:
        cfg["handle"] = handle
    return {
        "name": name,
        "type": "youtube_rss",
        "url": f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}",
        "language": language,
        "is_active": True,
        "collect_interval_seconds": interval,
        "config": cfg,
    }


# All managed news sources — credential-free RSS/GDELT connectors.
# URLs are real public feeds as published by each outlet at time of
# seeding. If a feed URL changes, the operator can edit the source in
# the admin UI; the seeder never disables an existing row.
DEFAULT_SOURCES = [
    # ---------------- GCC / Arabian Peninsula ----------------
    _rss("Al Arabiya", "https://alarabiya.net/rss", "ar"),
    _rss("Asharq Al-Awsat", "https://aawsat.com/feed", "ar"),
    _rss("Arab News", "https://arabnews.com/rss", "en"),
    _rss("Al Riyadh", "https://alriyadh.com/rss", "ar"),
    _rss("Al Jazirah", "https://al-jazirah.com/rss", "ar"),
    _rss("Al Yaum", "https://alyaum.com/rss", "ar"),
    _rss("Al Bilad", "https://albilad.com/rss", "ar"),
    _rss("Al Khaleej", "https://alkhaleej.ae/rss", "ar"),
    _rss("Times of Oman", "https://timesofoman.com/feed", "en"),
    _rss("Bahrain News Agency", "https://bna.bh/rss", "ar"),
    # ---------------- Levant & North Africa ----------------
    _rss("Al Jazeera RSS", ALJAZEERA_FEED, "ar", interval=300),
    _rss("Sky News Arabia", "https://www.skynewsarabia.com/rss", "ar", interval=300),
    _rss("BBC Arabic", "https://feeds.bbci.co.uk/arabic/rss.xml", "ar", interval=900),
    _rss("France 24 Arabic", "https://www.france24.com/ar/rss", "ar", interval=900),
    _rss("DW Arabic", "https://rss.dw.com/xml/rss-ar-all", "ar", interval=900),
    _rss("RT Arabic", "https://arabic.rt.com/rss/", "ar"),
    _rss("Al Watan (Saudi)", "https://www.alwatan.com.sa/rss.xml", "ar"),
    _rss("An Nahar", "https://annahar.com/rss", "ar"),
    _rss("Al Akhbar (Lebanon)", "https://al-akhbar.com/rss", "ar"),
    _rss("El Watan (Egypt)", "https://elwatannews.com/rss", "ar"),
    _rss("Ahram Online", "https://ahram.org.eg/rss", "en"),
    _rss("Egypt Independent", "https://www.egyptindependent.com/feed/", "en"),
    _rss("Bikya Masr", "https://bikyamasr.com/feed", "en"),
    _rss("Al Monitor", "https://al-monitor.com/rss", "en"),
    _rss("Jordan Times", "https://jordantimes.com/rss", "en"),
    _rss("Palestine Chronicle", "https://palestinechronicle.com/rss", "en"),
    # ---------------- Iraq ----------------
    _rss("Iraq News", "https://www.iraqinews.com/feed/", "en"),
    _rss("Al Mada", "https://almadapaper.net/feed/", "ar"),
    # ---------------- Yemen ----------------
    _rss("Yemen Post", "https://yemenpost.net/rss", "en"),
    _rss("Al Masdar", "https://almasdaronline.com/rss", "en"),
    _rss("Aden Al Ghad", "https://www.adngad.net/feed", "ar"),  # Batch 80: canonical domain (adenalghad.com dead)
    # ---------------- Sudan & Horn of Africa ----------------
    _rss("Sudan Tribune", "https://sudantribune.com/rss", "en"),
    _rss("Radio Tamazuj", "https://www.radiotamazuj.org/feed", "en"),
    _rss("Addis Standard", "https://addisstandard.com/rss", "en"),
    _rss("The Reporter (Ethiopia)", "https://thereporterethiopia.com/rss", "en"),
    # ---------------- International English ----------------
    _rss("BBC News", "https://feeds.bbci.co.uk/news/rss.xml", "en", interval=900),
    _rss("CNN", "https://rss.cnn.com/rss/edition.rss", "en"),
    _rss("Al Jazeera English", "https://www.aljazeera.com/xml/rss/all.xml", "en"),
    _rss("Sky News", "https://feeds.skynews.com/feeds/rss/home.xml", "en"),
    _rss("France 24", "https://www.france24.com/en/rss", "en"),
    _rss("DW", "https://rss.dw.com/xml/rss-en-all", "en"),
    _rss("Euro News", "https://www.euronews.com/rss", "en"),
    _rss("The Guardian", "https://www.theguardian.com/world/rss", "en"),
    _rss("The Telegraph", "https://www.telegraph.co.uk/rss.xml", "en"),
    _rss("Financial Times", "https://www.ft.com/rss/home/international", "en"),
    _rss("Wall Street Journal", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", "en"),
    _rss("New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "en"),
    _rss("Washington Post", "https://feeds.washingtonpost.com/rss/world", "en"),
    _rss("USA Today", "https://rssfeeds.usatoday.com/usatoday-topstories", "en"),
    _rss("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "en"),
    _rss("Fox News", "https://moxie.foxnews.com/google-publisher/latest.xml", "en"),
    _rss("NBC News", "https://feeds.nbcnews.com/nbcnews/public/news", "en"),
    _rss("CBS News", "https://feeds.cbsnews.com/CBSNewsWorld", "en"),
    _rss("NPR", "https://feeds.npr.org/1001/rss.xml", "en"),
    _rss("RFI", "https://www.rfi.fr/rss", "en"),
    # ---------------- Asia-Pacific ----------------
    _rss("Xinhua", "https://news.xinhuanet.com/rss/world.xml", "en"),
    _rss("Japan Times", "https://japantimes.co.jp/feed", "en"),
    _rss("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms", "en"),
    _rss("The Hindu", "https://www.thehindu.com/feeder/default.rss", "en"),
    _rss("Rappler", "https://www.rappler.com/feed/", "en"),
    _rss("Straits Times", "https://www.straitstimes.com/rss.xml", "en"),
    _rss("Hong Kong Free Press", "https://hongkongfp.com/feed/", "en"),
    _rss("NHK World", "https://www3.nhk.or.jp/nhkworld/en/rss/2.0/eworld.xml", "en"),
    _rss("Asahi Shimbun", "https://www.asahi.com/rss/asahi.rdf", "en"),
    _rss("The Kathmandu Post", "https://kathmandupost.com/rss", "en"),
    _rss("Dhaka Tribune", "https://dhakatribune.com/rss", "en"),
    _rss("The Daily Star (Bangladesh)", "https://thedailystar.net/rss.xml", "en"),
    # ---------------- Africa ----------------
    _rss("News24 (South Africa)", "https://www.news24.com:443/arc/outboundfeeds/rss/?outputType=xml", "en"),
    _rss("IOL", "https://iol.co.za/rss", "en"),
    _rss("Mail & Guardian", "https://mg.co.za/rss", "en"),
    _rss("Punch (Nigeria)", "https://rss.punchng.com/v1/category/latest_news", "en"),
    _rss("Vanguard (Nigeria)", "https://vanguardngr.com/rss", "en"),
    _rss("Guardian (Nigeria)", "https://guardian.ng/rss", "en"),
    _rss("This Day (Nigeria)", "https://www.thisdaylive.com/feed/", "en"),
    _rss("Daily Trust", "https://dailytrust.com/feed/", "en"),
    _rss("Leadership", "https://leadership.ng/feed/", "en"),
    _rss("The Nation (Nigeria)", "https://thenationonlineng.net/rss", "en"),
    _rss("Business Day (Nigeria)", "https://businessday.ng/feed/", "en"),
    _rss("The Cable", "https://thecable.ng/rss", "en"),
    _rss("Sahara Reporters", "https://saharareporters.com/rss", "en"),
    _rss("My Joy Online", "https://www.myjoyonline.com/feed/", "en"),
    _rss("The East African", "https://theeastafrican.co.ke/rss", "en"),
    # ---------------- Middle East (additional) ----------------
    # ---------------- Europe ----------------
    _rss("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "en"),
    _rss("Le Monde", "https://www.lemonde.fr/rss/une.xml", "fr"),
    _rss("RFI Monde", "https://www.rfi.fr/fr/rss", "fr"),
    _rss("France Info", "https://www.franceinfo.fr/rss", "fr"),
    _rss("Spiegel", "https://www.spiegel.de/schlagzeilen/index.rss", "de"),
    _rss("Tagesschau", "https://www.tagesschau.de/infoservices/alle-meldungen-100~rss2.xml", "de"),
    _rss("La Repubblica", "https://repubblica.it/rss/homepage/rss2.0.xml", "it"),
    _rss("El Mundo", "https://e00-elmundo.uecdn.es/elmundo/rss/portada.xml", "es"),
    _rss("The Scotsman", "https://www.scotsman.com/rss", "en"),
    _rss("Moscow Times", "https://www.themoscowtimes.com/rss/news", "en"),
    _rss("Kyiv Post", "https://kyivpost.com/feed", "en"),
    _rss("Polskie Radio", "https://www.polskieradio.pl/rss", "pl"),
    _rss("Prague Daily Monitor", "https://praguemonitor.com/feed.xml", "en"),
    _rss("Budapest Times", "https://budapesttimes.hu/rss", "en"),
    _rss("Balkan Insight", "https://balkaninsight.com/feed/", "en"),
    _rss("Euractiv", "https://www.euractiv.com/feed", "en"),
    # ---------------- Americas ----------------
    _rss("CBC News", "https://www.cbc.ca/webfeed/rss/rss-canada", "en"),
    _rss("Folha de S.Paulo", "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml", "pt"),
    _rss("La Republica (Peru)", "https://larepublica.pe/rss/home.xml", "es"),
    _rss("La Tercera (Chile)", "https://www.latercera.com/arc/outboundfeeds/rss/?outputType=xml", "es"),
    _rss("MercoPress", "https://en.mercopress.com/rss", "en"),
    _rss("RIA Novosti", "https://ria.ru/export/rss2/archive/index.xml", "ru"),
    _rss("Tass", "https://tass.ru/rss/v2.xml", "ru"),
    # ---------------- Additional Asia-Pacific ----------------
    _rss("Philippine Daily Inquirer", "https://newsinfo.inquirer.net/rss", "en"),
    _rss("Antara", "https://www.antaranews.com/rss/terkini", "id"),
    _rss("Kompas", "https://nasional.kompas.com/rss", "id"),
    # ---------------- Batch 80: Yemen surge + world additions (probed live) ----------------
    _rss("Al Mashhad Yemen", "https://www.almashhad.news/feed", "ar"),  # Batch 80
    _rss("Sahafah 24", "https://sah24.co/rss.php", "ar"),  # Batch 80
    _rss("Alsahwa Yemen", "https://alsahwa-yemen.net/rss", "ar"),  # Batch 80
    _rss("News Yemen", "https://www.newsyemen.net/feed", "en"),  # Batch 80
    _rss("Khabar Agency Yemen", "https://www.khabaragency.net/rss.xml", "ar"),  # Batch 80
    _rss("Yemenat", "https://yemenat.net/feed", "ar"),  # Batch 80
    _rss("Belqees News", "https://rss.belqees.net/feeds", "ar"),  # Batch 80
    _rss("Yemen Future", "https://yemenfuture.net/rss.xml", "ar"),  # Batch 80
    _rss("Al-Ayyam Yemen", "https://alayyam.info/rss/news.xml", "ar"),  # Batch 80
    _rss("Al Mawqea Post", "https://almawqeapost.com/rss.php", "ar"),  # Batch 80
    _rss("Iraq News Agency INA", "https://ina.iq/rss.xml", "ar"),  # Batch 80
    _rss("SANA Syria", "https://sana.sy/feed/", "ar"),  # Batch 80
    _rss("MAP Morocco Arabic", "https://mapnews.ma/ar/rss", "ar"),  # Batch 80
    _rss("The Hill", "https://thehill.com/feed/", "en"),  # Batch 80
    _rss("Axios", "https://api.axios.com/feed/", "en"),  # Batch 80
    _rss("ABC News Top Stories", "https://abcnews.go.com/abcnews/topstories", "en"),  # Batch 80
    _rss("Times of India Top Stories", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms", "en"),  # Batch 80
    _rss("Sydney Morning Herald World", "https://www.smh.com.au/rss/world.xml", "en"),  # Batch 80
    _rss("CBC World", "https://www.cbc.ca/webfeed/rss/rss-world", "en"),  # Batch 80
    _rss("Corriere della Sera", "https://www.corriere.it/rss/homepage.xml", "it"),  # Batch 80
    _rss("Anadolu English", "https://www.aa.com.tr/en/rss", "en"),  # Batch 80
    _rss("Anadolu Arabic", "https://www.aa.com.tr/ar/rss", "ar"),  # Batch 80
    _rss("BBC Persian", "https://feeds.bbci.co.uk/persian/rss.xml", "fa"),  # Batch 80
    _rss("BBC Hindi", "https://feeds.bbci.co.uk/hindi/rss.xml", "hi"),  # Batch 80
    _rss("BBC Mundo", "https://feeds.bbci.co.uk/mundo/rss.xml", "es"),  # Batch 80
    _rss("BBC Russian", "https://feeds.bbci.co.uk/russian/rss.xml", "ru"),  # Batch 80
    _rss("BBC Ukrainian", "https://feeds.bbci.co.uk/ukrainian/rss.xml", "uk"),  # Batch 80
    _rss("G1 Brazil", "https://g1.globo.com/rss/g1/", "pt"),  # Batch 80
    _rss("Arab News Pakistan", "https://www.arabnews.pk/rss.xml", "en"),  # Batch 80
    _rss("The Express Tribune", "https://tribune.com.pk/feed/news/", "en"),  # Batch 80
    _rss("El País", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/us/portada", "es"),  # Batch 80
    _rss("Der Spiegel International", "https://www.spiegel.de/international/index.rss", "en"),  # Batch 80
    _rss("Clarín", "https://www.clarin.com/rss/lo-ultimo/", "es"),  # Batch 80
    _rss("La Nación", "https://www.lanacion.com.ar/arc/outboundfeeds/rss/", "es"),  # Batch 80
    _rss("ANSA", "https://ansa.it/rss.xml", "it"),  # Batch 80
    _rss("ICRC", "https://www.icrc.org/en/rss/general", "en"),  # Batch 80
    _rss("GN Yemen AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Marib", "https://news.google.com/rss/search?q=%D9%85%D8%A3%D8%B1%D8%A8&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Hadramut", "https://news.google.com/rss/search?q=%D8%AD%D8%B6%D8%B1%D9%85%D9%88%D8%AA&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Sanaa", "https://news.google.com/rss/search?q=%D8%B5%D9%86%D8%B9%D8%A7%D8%A1&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Taiz", "https://news.google.com/rss/search?q=%D8%AA%D8%B9%D8%B2&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Houthis AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D9%88%D8%AB%D9%8A%D9%88%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Yemen War", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D8%B1%D8%A8+%D9%81%D9%8A+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Aden", "https://news.google.com/rss/search?q=%D8%B9%D8%AF%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Hodeidah", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D8%AF%D9%8A%D8%AF%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Lahij", "https://news.google.com/rss/search?q=%D9%84%D8%AD%D8%AC&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Mahra", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%85%D9%87%D8%B1%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Abyan", "https://news.google.com/rss/search?q=%D8%A3%D8%A8%D9%8A%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Shabwa", "https://news.google.com/rss/search?q=%D8%B4%D8%A8%D9%88%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Yemen Economy", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A7%D9%82%D8%AA%D8%B5%D8%A7%D8%AF+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Socotra", "https://news.google.com/rss/search?q=%D8%B3%D9%82%D8%B7%D8%B1%D9%89&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Red Sea AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A8%D8%AD%D8%B1+%D8%A7%D9%84%D8%A3%D8%AD%D9%85%D8%B1&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Saudi AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9&hl=ar&gl=SA&ceid=SA%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Gaza", "https://news.google.com/rss/search?q=%D8%BA%D8%B2%D8%A9&hl=ar&gl=PS&ceid=PS%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Iran Israel AR", "https://news.google.com/rss/search?q=%D8%A5%D9%8A%D8%B1%D8%A7%D9%86+%D8%A5%D8%B3%D8%B1%D8%A7%D8%A6%D9%8A%D9%84&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Yemen EN", "https://news.google.com/rss/search?q=Yemen&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Houthis EN", "https://news.google.com/rss/search?q=Houthis&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Lebanon AR", "https://news.google.com/rss/search?q=%D9%84%D8%A8%D9%86%D8%A7%D9%86&hl=ar&gl=LB&ceid=LB%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Syria AR", "https://news.google.com/rss/search?q=%D8%B3%D9%88%D8%B1%D9%8A%D8%A7&hl=ar&gl=SY&ceid=SY%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Iraq AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B9%D8%B1%D8%A7%D9%82&hl=ar&gl=IQ&ceid=IQ%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Middle East EN", "https://news.google.com/rss/search?q=Middle+East&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Gaza EN", "https://news.google.com/rss/search?q=Gaza&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN World EN", "https://news.google.com/rss/search?q=world+news&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Red Sea EN", "https://news.google.com/rss/search?q=Red+Sea+shipping&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Ukraine EN", "https://news.google.com/rss/search?q=Ukraine&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Sudan EN", "https://news.google.com/rss/search?q=Sudan&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Hajjah", "https://news.google.com/rss/search?q=%D8%AD%D8%AC%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Saada", "https://news.google.com/rss/search?q=%D8%B5%D8%B9%D8%AF%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Ibb", "https://news.google.com/rss/search?q=%D8%A5%D8%A8+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Dhamar", "https://news.google.com/rss/search?q=%D8%B0%D9%85%D8%A7%D8%B1&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Amran", "https://news.google.com/rss/search?q=%D8%B9%D9%85%D8%B1%D8%A7%D9%86+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Jawf", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AC%D9%88%D9%81+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Bayda", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A8%D9%8A%D8%B6%D8%A7%D8%A1+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Mahwit", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%85%D8%AD%D9%88%D9%8A%D8%AA&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Aden Port", "https://news.google.com/rss/search?q=%D9%85%D9%8A%D9%86%D8%A7%D8%A1+%D8%B9%D8%AF%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Raymah", "https://news.google.com/rss/search?q=%D8%B1%D9%8A%D9%85%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN PLC Yemen", "https://news.google.com/rss/search?q=%D9%85%D8%AC%D9%84%D8%B3+%D8%A7%D9%84%D9%82%D9%8A%D8%A7%D8%AF%D8%A9+%D8%A7%D9%84%D8%B1%D8%A6%D8%A7%D8%B3%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Sanaa Airport", "https://news.google.com/rss/search?q=%D9%85%D8%B7%D8%A7%D8%B1+%D8%B5%D9%86%D8%B9%D8%A7%D8%A1&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Yemeni Rial", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B1%D9%8A%D8%A7%D9%84+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Dhale", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B6%D8%A7%D9%84%D8%B9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Aid Yemen", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%85%D8%B3%D8%A7%D8%B9%D8%AF%D8%A7%D8%AA+%D8%A7%D9%84%D8%A5%D9%86%D8%B3%D8%A7%D9%86%D9%8A%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN UN Yemen", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A3%D9%85%D9%85+%D8%A7%D9%84%D9%85%D8%AA%D8%AD%D8%AF%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Hodeidah EN", "https://news.google.com/rss/search?q=Hodeidah&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Aden EN", "https://news.google.com/rss/search?q=Aden+Yemen&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Marib EN", "https://news.google.com/rss/search?q=Marib+Yemen&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Sanaa EN", "https://news.google.com/rss/search?q=Sanaa+Yemen&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Taiz EN", "https://news.google.com/rss/search?q=Taiz+Yemen&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Socotra EN", "https://news.google.com/rss/search?q=Socotra&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=1800),  # Batch 80
    _rss("GN Peace Yemen", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B3%D9%84%D8%A7%D9%85+%D9%81%D9%8A+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    _rss("GN Yemen Oil", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%86%D9%81%D8%B7+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=1800),  # Batch 80
    # ---------------- Social: public Telegram channels (no key) ----------------
    # Verified live 2026-12-26: public preview pages with same-day posts.
    _telegram_web("Al Arabiya on Telegram", "alarabiya"),
    _telegram_web("Al Hadath on Telegram", "alhadath"),
    _telegram_web("Asharq News on Telegram", "asharqnews"),
    _telegram_web("Al Masdar Online on Telegram", "almasdaronline"),  # Batch 80
    _telegram_web("Yemen Net on Telegram", "ALYMENET"),  # Batch 80
    _telegram_web("Yemen TV Channel on Telegram", "alyemenchannel"),  # Batch 80
    _telegram_web("Al Mawqea Post on Telegram", "almawqeapost"),  # Batch 80
    _telegram_web("Yemen News Network on Telegram", "NWSYEME"),  # Batch 80
    _telegram_web("France 24 Arabic on Telegram", "France24_Arabic"),  # Batch 80
    # ---------------- Social: public YouTube channels (no key) ----------------
    # Channel ids verified against each feed's published title 2026-12-26.
    _youtube_rss("Al Jazeera Net on YouTube", "UC7nv41HpN5wqwjC2EQykymQ", "AJArabic"),
    _youtube_rss("Al Jazeera on YouTube", "UCfiwzLy-8yKzIbsmZTzxDgw"),
    _youtube_rss("Sky News Arabia on YouTube", "UCIJXOvggjKtCagMfxvcCzAA", "skynewsarabia"),
    _youtube_rss("BBC News Arabic on YouTube", "UCelk6aHijZq-GJBBB9YpReA", "BBCNewsArabic"),
    _youtube_rss("Al Jazeera English on YouTube", "UCNye-wNBqNL5ZzHSJj3l8Bg",
                 "aljazeeraenglish", language="en"),
    # Batch 10 additions — channel ids/feed titles verified 2026-12-26.
    _youtube_rss("Al Arabiya TV on YouTube", "UCahpxixMCwoANAftn6IxkTg", "alarabiya"),
    _youtube_rss("DW News on YouTube", "UCknLrEdhRCp1aegoMqRaCZg", "dwnews", language="en"),
    _youtube_rss("France 24 on YouTube", "UCCCPCZNChQdGa9EkATeye4g", "France24", language="en"),
    # Batch 11 additions — channel ids/feed titles verified 2026-12-26.
    # (@AlMayadeen deliberately skipped: its feed title is
    # "تنسيقية الميادين", not the official channel.)
    _youtube_rss("Al Hadath on YouTube", "UCrj5BGAhtWxDfqbza9T9hqA", "alhadath"),
    _youtube_rss("Asharq News on YouTube", "UCRJUVYt9gjg8MnlGacySUdg", "asharqnews"),
    _youtube_rss("CNBC Arabia on YouTube", "UCMzjDiWXZgo3iwSxEn6by4A", "CNBCArabia"),
    _youtube_rss("DW Arabic on YouTube", "UC30ditU5JI16o5NbFsHde_Q", "DWArabic"),
    _youtube_rss("Al Jazeera Mubasher on YouTube", "UCCv1Pd24oPErw5S7zJWltnQ", "AlJazeeraMubasher"),
    # ---------------- Batch 68: verified world RSS (2026-12-30) ----------------
    _rss("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "en"),
    _rss("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "en"),
    _rss("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml", "en"),
    _rss("NYT Politics", "https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml", "en"),
    _rss("Washington Post Politics", "https://feeds.washingtonpost.com/rss/politics", "en"),
    _rss("Politico", "https://rss.politico.com/politics-news.xml", "en"),
    _rss("CBC Top Stories", "https://www.cbc.ca/webfeed/rss/rss-topstories", "en"),
    _rss("ABC Australia News", "https://www.abc.net.au/news/feed/51120/rss.xml", "en"),
    _rss("South China Morning Post", "https://www.scmp.com/rss/91/feed", "en"),
    _rss("The Straits Times", "https://www.straitstimes.com/news/world/rss.xml", "en"),
    _rss("NDTV Top Stories", "https://feeds.feedburner.com/ndtvnews-top-stories", "en"),
    _rss("The Hindu National", "https://www.thehindu.com/news/national/feeder/default.rss", "en"),
    _rss("Dawn", "https://www.dawn.com/feeds/home", "en"),
    _rss("Jerusalem Post", "https://www.jpost.com/rss/rssfeedsheadlines.aspx", "en"),
    _rss("Africanews", "https://www.africanews.com/feed/rss", "en"),
    _rss("Euronews", "https://www.euronews.com/rss?level=theme&name=news", "en"),
    _rss("CBS News Latest", "https://www.cbsnews.com/latest/rss/main", "en"),
    _rss("ABC News (US)", "https://abcnews.go.com/abcnews/topstories?id=rss", "en"),
    _rss("RT English", "https://www.rt.com/rss/", "en"),
    _rss("Yonhap News", "https://en.yna.co.kr/RSS/news.xml", "en"),
    _rss("Stuff (NZ)", "https://www.stuff.co.nz/rss", "en"),
    _rss("Asharq News", "https://www.asharq.com/rss.xml", "ar"),  # Batch 75
    _rss("Al Quds Al Arabi", "https://www.alquds.co.uk/feed/", "ar"),  # Batch 75
    _rss("Al Araby Al Jadeed", "https://www.alaraby.co.uk/feed", "ar"),  # Batch 75
    _rss("Elaph", "https://elaph.com/feed", "ar"),  # Batch 75
    _rss("Al Quds Newspaper", "https://alquds.com/ar/feed", "ar"),  # Batch 75
    _rss("Hespress", "https://www.hespress.com/feed", "ar"),  # Batch 75
    _rss("Yemen Monitor", "https://www.yemenmonitor.com/feed/", "ar"),  # Batch 75
    # ---------------- Batch 68: verified world YouTube channels ----------------
    _youtube_rss("CNN on YouTube", "UCupvZG-5ko_eiXAupbDfxWw", "CNN", language="en"),
    _youtube_rss("BBC News on YouTube", "UC16niRr50-MSBwiO3YDb3RA", "BBCNews", language="en"),
    _youtube_rss("BBC World Service on YouTube", "UCQXHTFnQYFTqN0MqmNh9EIA", "BBCWorldService", language="en"),
    _youtube_rss("Sky News on YouTube", "UCkFclpi8U9VJjfxLYoms7Aw", "SkyNews", language="en"),
    _youtube_rss("euronews on YouTube", "UCSrZ3UV4jOidv8ppoVuvW9Q", "euronews", language="en"),
    _youtube_rss("CBS News on YouTube", "UC-SJ6nODDmufqBzPBwCvYvQ", "CBSNews", language="en"),
    _youtube_rss("NBC News on YouTube", "UChDKyKQ59fYz3JO2fl0Z6sg", "NBCNews", language="en"),
    _youtube_rss("ABC News on YouTube", "UCBi2mrWuNuyYy4gbM6fU18Q", "ABCNews", language="en"),
    _youtube_rss("Fox News on YouTube", "UCqlYzSgsh5jdtWYfVIBoTDw", "FoxNews", language="en"),
    _youtube_rss("CNBC on YouTube", "UCH5_L3ytGbBziX0CLuYdQ1Q", "CNBC", language="en"),
    _youtube_rss("PBS NewsHour on YouTube", "UCCGAgYBFjY4GnsyAFJ8JSxw", "NewsHour", language="en"),
    _youtube_rss("WION on YouTube", "UCWEIPvoxRwn6llPOIn555rQ", "WIONews", language="en"),
    _youtube_rss("Times Now on YouTube", "UC6RJ7-PaXg6TIH2BzZfTV7w", "TimesNow", language="en"),
    _youtube_rss("NDTV on YouTube", "UCZFMm1mMw0F81Z37aaEzTUA", "ndtv", language="en"),
    _youtube_rss("Aaj Tak on YouTube", "UCYPvAwZP8pZhSMW8qs7cVCw", "aajtak", language="hi"),
    _youtube_rss("TRT World on YouTube", "UCnyCrv8b7bu0oWFXGyHaPzg", "TRTWorld", language="en"),
    _youtube_rss("CGTN on YouTube", "UCd94YCD7yp6d-YZSRYWyeFA", "CGTN", language="en"),
    _youtube_rss("NHK WORLD-JAPAN on YouTube", "UCSPEjw8F2nQDtmUKPFNF7_A", "NHKWORLDJAPAN", language="en"),
    _youtube_rss("Channel 4 News on YouTube", "UCTrQ7HXWRRxr7OsOtodr2_w", "Channel4News", language="en"),
    _youtube_rss("ITV News on YouTube", "UCFQgi22Ht00CpaOQLtvZx2A", "itvnews", language="en"),
    _youtube_rss("CNA on YouTube", "UC83jt4dlz1Gjl58fzQrrKZg", "channelnewsasia", language="en"),
    _youtube_rss("Middle East Eye on YouTube", "UCR0fZh5SBxxMNYdg0VzRFkg", "MiddleEastEye", language="en"),
    # ---------------- Batch 72: verified channelswave 2 (2026-12-31) ----------------
    _youtube_rss("Al Qahera News on YouTube", "UCi97xPhaYMe9HAzLCh8CC9g", "alqaheranews", language="ar"),
    _youtube_rss("CBC Egypt on YouTube", "UCB6sc84dcg6VQGB_d89sx2g", "CBCEgypt", language="ar"),
    _youtube_rss("MTV Lebanon News on YouTube", "UC9_XmAwE5szLHF76FjMylaw", "mtvlebanonnews", language="ar"),
    _youtube_rss("Al Jadeed on YouTube", "UC7raIdFUzRZDaMPOpMZ_2PA", "aljadeedtv", language="ar"),
    _youtube_rss("Alhurra on YouTube", "UCyscVWiJELkATSuU-RF2NLg", "Alhurra", language="ar"),
    _youtube_rss("TRT Arabi on YouTube", "UC5GvVahlgulCyo4cshSmbcg", "trtarabi", language="ar"),
    _youtube_rss("RT Arabic on YouTube", "UC5H45mcbuKR3aGRTpOO7Btg", "RT_Arabic", language="ar"),
    _youtube_rss("Geo News on YouTube", "UC_vt34wimdCzdkrzVejwX9g", "geonews", language="en"),
    _youtube_rss("SAMAA TV on YouTube", "UCJekW1Vj5fCVEGdye_mBN6Q", "samaatv", language="en"),
    _youtube_rss("Dunya News on YouTube", "UCG7xCQTxgy93j6r49wl48rw", "dunyanews", language="en"),
    _youtube_rss("ABP News on YouTube", "UCRWFSbif-RFENbBrSiez1DA", "abpnews", language="en"),
    _youtube_rss("Zee News on YouTube", "UCIvaYmXn910QMdemBG3v1pQ", "zeenews", language="en"),
    _youtube_rss("News18 India on YouTube", "UCPP3etACgdUWvizcES1dJ8Q", "news18india", language="en"),
    _youtube_rss("TRT Haber on YouTube", "UCBgTP2LOFVPmq15W-RH-WXA", "TRTHaber", language="tr"),
    _youtube_rss("A Haber on YouTube", "UCKQhfw-lzz0uKnE1fY1PsAA", "ahaber", language="tr"),
    _youtube_rss("CNN TÜRK on YouTube", "UCV6zcRug6Hqp1UX_FdyUeBg", "CNNturk", language="tr"),
    _youtube_rss("Africanews on YouTube", "UC1_E8NeF5QHY2dtdLRBCCLA", "africanews", language="en"),
    _youtube_rss("Global News on YouTube", "UChLtXXpo4Ge1ReTEboVvTDg", "GlobalNews", language="en"),
    _youtube_rss("CTV News on YouTube", "UCi7Zk9baY1tvdlgxIML8MXg", "CTVNews", language="en"),
    _youtube_rss("Suhail TV on YouTube", "UCWyEchuXMg1izJ4_ChyeySw", "SuhailTV", language="ar"),  # Batch 80
    _youtube_rss("Belqees TV on YouTube", "UCxA_zZwALQMmVMSZyLKC-Nw", "BelqeesTV", language="ar"),  # Batch 80
    _youtube_rss("Yemen Shabab TV on YouTube", "UCmOlikX7Mtlpdkg0EVt5Y_g", "YemenShababTV", language="ar"),  # Batch 80
    _youtube_rss("Al Mahriah TV on YouTube", "UCuP3I0KTQqLR0z9GT6mls9w", "AlMahriahTV", language="ar"),  # Batch 80
    _youtube_rss("Al Janoub Al Youm on YouTube", "UCujif4m1zaqxAmyAF90kjHQ", "AlJanoubAlYoum", language="ar"),  # Batch 80
    _youtube_rss("Socotra Online on YouTube", "UCVuHJS-peeIvROkfqtULFgg", "socotraonline", language="ar"),  # Batch 80
    _youtube_rss("Yemen Window on YouTube", "UCiYXfeCzi8qIW7cb2pyZ67g", "YemenWindow", language="ar"),  # Batch 80
    # ---------------- Batch 88: Yemen/region surge (probed live 2027-01-02) ----------------
    # Direct outlets: Ajel (50 items), Akhbaar24 (50), Press TV feed (111).
    _rss("Ajel News", "https://ajel.sa/rss.xml", "ar", interval=300),  # Batch 88
    _rss("Akhbaar24 SA", "https://www.akhbaar24.com/rss.xml", "ar", interval=300),  # Batch 88
    _rss("Press TV", "https://www.presstv.co.uk/rss.xml", "en", interval=600),  # Batch 88
    _telegram_web("Sabq on Telegram", "sabqorg", interval=600),  # Batch 88 (صحيفة سبق, 20 preview posts)
    _telegram_web("Press TV on Telegram", "presstv", "en", interval=600),  # Batch 88
    _telegram_web("Mehr News on Telegram", "mehrnews", "fa", interval=600),  # Batch 88 (خبرگزاری مهر)
    _telegram_web("AJ Network on Telegram", "ajnetwork", interval=900),  # Batch 88
    _rss("GN Houthis Today AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D9%88%D8%AB%D9%8A%D9%88%D9%86+%D8%A7%D9%84%D9%8A%D9%88%D9%85&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Red Sea Attacks AR", "https://news.google.com/rss/search?q=%D9%87%D8%AC%D9%85%D8%A7%D8%AA+%D8%A7%D9%84%D8%A8%D8%AD%D8%B1+%D8%A7%D9%84%D8%A3%D8%AD%D9%85%D8%B1&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Houthis Red Sea EN", "https://news.google.com/rss/search?q=Houthis+Red+Sea+attacks&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=900),  # Batch 88
    _rss("GN Hodeidah Port AR", "https://news.google.com/rss/search?q=%D9%85%D9%8A%D9%86%D8%A7%D8%A1+%D8%A7%D9%84%D8%AD%D8%AF%D9%8A%D8%AF%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Yemen Ports AR", "https://news.google.com/rss/search?q=%D9%85%D9%88%D8%A7%D9%86%D8%A6+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Bab Mandeb AR", "https://news.google.com/rss/search?q=%D8%A8%D8%A7%D8%A8+%D8%A7%D9%84%D9%85%D9%86%D8%AF%D8%A8&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Mukalla AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%85%D9%83%D9%84%D8%A7&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Yemen Gas AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%BA%D8%A7%D8%B2+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Central Bank Yemen", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A8%D9%86%D9%83+%D8%A7%D9%84%D9%85%D8%B1%D9%83%D8%B2%D9%8A+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Yemeni Govt AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D9%83%D9%88%D9%85%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86%D9%8A%D8%A9&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Southern Council AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D9%85%D8%AC%D9%84%D8%B3+%D8%A7%D9%84%D8%A7%D9%86%D8%AA%D9%82%D8%A7%D9%84%D9%8A+%D8%A7%D9%84%D8%AC%D9%86%D9%88%D8%A8%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Saudi Yemen AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9+%D8%A7%D9%84%D9%8A%D9%85%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Iran AR", "https://news.google.com/rss/search?q=%D8%A5%D9%8A%D8%B1%D8%A7%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Tehran AR", "https://news.google.com/rss/search?q=%D8%B7%D9%87%D8%B1%D8%A7%D9%86&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN IRGC AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%AD%D8%B1%D8%B3+%D8%A7%D9%84%D8%AB%D9%88%D8%B1%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Nuclear Iran AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%A7%D8%AA%D9%81%D8%A7%D9%82+%D8%A7%D9%84%D9%86%D9%88%D9%88%D9%8A+%D8%A7%D9%84%D8%A5%D9%8A%D8%B1%D8%A7%D9%86%D9%8A&hl=ar&gl=YE&ceid=YE%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Iran EN", "https://news.google.com/rss/search?q=Iran+Tehran&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=900),  # Batch 88
    _rss("GN Iran Nuclear EN", "https://news.google.com/rss/search?q=Iran+nuclear+talks&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=900),  # Batch 88
    _rss("GN Riyadh AR", "https://news.google.com/rss/search?q=%D8%A7%D9%84%D8%B1%D9%8A%D8%A7%D8%B6&hl=ar&gl=SA&ceid=SA%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Gulf Council AR", "https://news.google.com/rss/search?q=%D9%85%D8%AC%D9%84%D8%B3+%D8%A7%D9%84%D8%AA%D8%B9%D8%A7%D9%88%D9%86&hl=ar&gl=SA&ceid=SA%3Aar", "ar", interval=900),  # Batch 88
    _rss("GN Saudi EN", "https://news.google.com/rss/search?q=Saudi+Arabia+Riyadh&hl=en-US&gl=US&ceid=US%3Aen", "en", interval=900),  # Batch 88
    # Batch 90: Google-News site feeds for outlets whose direct RSS 403s
    # from datacenter IPs (probe-verified live, domain hits 100%).
    _rss("GN Arab News", "https://news.google.com/rss/search?q=site%3Aarabnews.com&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Riyadh", "https://news.google.com/rss/search?q=site%3Aalriyadh.com&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Jazirah", "https://news.google.com/rss/search?q=site%3Aal-jazirah.com&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Hadath", "https://news.google.com/rss/search?q=site%3Aalhadath.net&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Khaleej", "https://news.google.com/rss/search?q=site%3Aalkhaleej.ae&hl=ar&gl=AE&ceid=AE%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Ahram Online", "https://news.google.com/rss/search?q=site%3Aahram.org.eg&hl=ar&gl=EG&ceid=EG%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Arabiya", "https://news.google.com/rss/search?q=site%3Aalarabiya.net&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN El Watan EG", "https://news.google.com/rss/search?q=site%3Aelwatannews.com&hl=ar&gl=EG&ceid=EG%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Yaum", "https://news.google.com/rss/search?q=site%3Aalyaum.com&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Akhbar LB", "https://news.google.com/rss/search?q=site%3Aal-akhbar.com&hl=ar&gl=LB&ceid=LB%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Saba News", "https://news.google.com/rss/search?q=site%3Asabanews.net&hl=ar&gl=YE&ceid=YE%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Sudan Tribune", "https://news.google.com/rss/search?q=site%3Asudantribune.com&hl=ar&gl=SD&ceid=SD%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Masdar", "https://news.google.com/rss/search?q=site%3Aalmasdaronline.com&hl=ar&gl=YE&ceid=YE%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Masry Youm", "https://news.google.com/rss/search?q=site%3Aalmasryalyoum.com&hl=ar&gl=EG&ceid=EG%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Saudi Gazette", "https://news.google.com/rss/search?q=site%3Asaudigazette.com.sa&hl=ar&gl=SA&ceid=SA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Al Araby", "https://news.google.com/rss/search?q=site%3Aalaraby.co.uk&hl=ar&gl=QA&ceid=QA%3Aar", "ar"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
    _rss("GN Middle East Eye", "https://news.google.com/rss/search?q=site%3Amiddleeasteye.net&hl=en&gl=UK&ceid=GB%3Aen", "en"),  # Batch 90: GN site replacement (direct feed 403s from cloud IPs)
]

SOCIAL_SOURCES = [
    {
        "name": "X (Twitter)",
        "type": "x",
        "url": "https://api.twitter.com/2/tweets/search/recent",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"query": "news", "max_results": 25},
    },
    {
        "name": "Reddit r/worldnews",
        "type": "reddit",
        "url": "https://oauth.reddit.com/r/worldnews/new",
        "language": "en",
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"subreddit": "worldnews", "limit": 25},
    },
    {
        "name": "Telegram (Bot API)",
        "type": "telegram",
        "url": "https://api.telegram.org",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"limit": 100},
    },
    {
        "name": "YouTube",
        "type": "youtube",
        "url": "https://www.googleapis.com/youtube/v3/search",
        "language": None,
        "is_active": False,
        "collect_interval_seconds": 900,
        "config": {"max_results": 25, "order": "date"},
    },
]

# Batch 81: default keyless JSON sources (probed live) so the JSON
# sources page is populated out of the box; managed like RSS above.
JSON_SOURCES = [
    {
        "name": "USGS Earthquakes 4.5+ (JSON)",
        "type": "json",
        "url": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson",
        "language": "en",
        "is_active": True,
        "collect_interval_seconds": 3600,
        "config": {
            "endpoint": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson",
            "category": "events",
            "method": "GET",
            "record_path": "$.features",
            "field_mappings": [
                {"source_path": "properties.title", "target_field": "title", "required": True},
                {"source_path": "properties.url", "target_field": "url", "required": True},
                {"source_path": "properties.time", "target_field": "published_at"},
            ],
            "max_records_per_fetch": 50,
            "refresh_interval_seconds": 3600,
        },
    },
    {
        "name": "Hacker News — Yemen (JSON)",
        "type": "json",
        "url": "https://hn.algolia.com/api/v1/search?query=Yemen&tags=story&hitsPerPage=25",
        "language": "en",
        "is_active": True,
        "collect_interval_seconds": 1800,
        "config": {
            "endpoint": "https://hn.algolia.com/api/v1/search?query=Yemen&tags=story&hitsPerPage=25",
            "category": "news",
            "method": "GET",
            "record_path": "$.hits",
            "field_mappings": [
                {"source_path": "title", "target_field": "title", "required": True},
                {"source_path": "url", "target_field": "url", "required": True},
                {"source_path": "created_at", "target_field": "published_at"},
                {"source_path": "author", "target_field": "author"},
            ],
            "max_records_per_fetch": 25,
            "refresh_interval_seconds": 1800,
        },
    },
]

CAMERA_SOURCES = [
    {
        # Hong Kong Transport Department open data: official public CCTV
        # snapshot JPEGs, refreshed every 2 minutes (DATA.GOV.HK dataset
        # "Traffic snapshot images"). Verified live JPEGs 2026-12-26.
        # Coordinates below are the official per-camera lat/lng from the
        # TD locations XML (Traffic_Camera_Locations_En.xml), fetched
        # and matched by camera key on 2026-12-26 — nothing estimated.
        "name": "Hong Kong Traffic Cameras (TD)",
        "provider": "hk-td",
        "base_url": "https://tdcctv.data.one.gov.hk",
        "is_enabled": True,
    },
    {
        # Caltrans District 7 (Los Angeles) open CCTV data: real HLS
        # live video (wzmedia.dot.ca.gov, CORS-enabled) plus stills
        # refreshed every 2s. Verified live playlists 2026-12-27.
        "name": "California Traffic Cameras (Caltrans)",
        "provider": "caltrans-d7",
        "base_url": "https://wzmedia.dot.ca.gov",
        "is_enabled": True,
    },
]

def _hk_cam(key: str, road: str, region: str,
            latitude: float | None = None, longitude: float | None = None) -> dict:
    return {
        "source_name": "Hong Kong Traffic Cameras (TD)",
        "provider_camera_id": f"hk-{key.lower()}",
        "name": f"{road} [{key}]",
        "source_url": f"https://tdcctv.data.one.gov.hk/{key}.JPG",
        "content_type": "snapshot",
        "camera_type": "traffic",
        "location_name": f"{road}, Hong Kong",
        "country_code": "HK",
        "region": region,
        "latitude": latitude,
        "longitude": longitude,
    }


def _cal_cam(name, nearby, latitude, longitude, stream_url, snapshot_url):
    idx = stream_url.rsplit("CCTV-", 1)[1].split(".")[0]
    return {
        "source_name": "California Traffic Cameras (Caltrans)",
        "provider_camera_id": f"cal-cctv{idx}",
        "name": name,
        "source_url": snapshot_url,
        "content_type": "stream",
        "camera_type": "traffic",
        "location_name": f"{nearby}, California",
        "country_code": "US",
        "region": "California",
        "latitude": latitude,
        "longitude": longitude,
        "metadata": {"stream_url": stream_url, "snapshot_url": snapshot_url},
    }


CAMERAS = [
    _hk_cam("SM936F", "Cheung Pei Shan Road", "Tsuen Wan", 22.376537, 114.123052),
    _hk_cam("TC101F", "Cheung Tsing Bridge", "Kwai Tsing", 22.34896, 114.11235),
    _hk_cam("TW109F", "Castle Peak Road near Wo Yi Hop Road", "Kwai Tsing", 22.364891, 114.135378),
    _hk_cam("TW102F", "Kwai Chung Road near Container Terminal", "Kwai Tsing", 22.340916, 114.132378),
    _hk_cam("TW108F", "Kwai Chung Road near Kwai Hing MTR Station", "Kwai Tsing", 22.360808, 114.131563),
    _hk_cam("TW105F", "Kwai Tsing Road near Tsing Yi Bridge", "Kwai Tsing", 22.355243, 114.123128),
    _hk_cam("TW116F", "Texaco Road Flyover near Sha Tsui Road", "Kwai Tsing", 22.366982, 114.121658),
    _hk_cam("TW121F", "Tsing Kwai Highway/Cheung Tsing Tunnel", "Kwai Tsing", 22.34794, 114.1107),
    _hk_cam("H429F", "Aberdeen Praya Road near Fish Market", "Southern", 22.24845, 114.1505),
    _hk_cam("ST715F", "Sha Lek Highway near Prince Wales Hospital", "Sha Tin", 22.3776, 114.200431),
    _hk_cam("TC104F", "Tsing Kwai Highway Near Container Port 4", "Sham Shui Po", 22.338512, 114.132134),
    _cal_cam("I-405 : (323) I-605", "Long Beach", 33.787076, -118.095109,
             "https://wzmedia.dot.ca.gov/D7/CCTV-323.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i405323i605/i405323i605.jpg"),
    _cal_cam("I-10 : (101) Mcclure West", "Santa Monica", 34.0115, -118.4962,
             "https://wzmedia.dot.ca.gov/D7/CCTV-101.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i10101mcclurewest/i10101mcclurewest.jpg"),
    _cal_cam("I-110 : (196) Avenue 26 Off Ramp", "Cypress Park", 34.0837, -118.2215,
             "https://wzmedia.dot.ca.gov/D7/CCTV-196.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i110196avenue26offramp/i110196avenue26offramp.jpg"),
    _cal_cam("I-5 : (25) Meadowdale", "Elysian Park", 34.08842, -118.2369,
             "https://wzmedia.dot.ca.gov/D7/CCTV-25.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i525meadowdale/i525meadowdale.jpg"),
    _cal_cam("I-5 : (31) Zoo Drive", "Los Angeles", 34.15109, -118.28078,
             "https://wzmedia.dot.ca.gov/D7/CCTV-31.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i531zoodrive/i531zoodrive.jpg"),
    _cal_cam("I-5 : (40) North of Burbank Blvd", "Burbank", 34.18587, -118.32019,
             "https://wzmedia.dot.ca.gov/D7/CCTV-40.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i540northofburbankblvd/i540northofburbankblvd.jpg"),
    _cal_cam("I-5 : (41) San Fernando On-Ramp", "Burbank", 34.1942, -118.33019,
             "https://wzmedia.dot.ca.gov/D7/CCTV-41.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i541sanfernandoonramp/i541sanfernandoonramp.jpg"),
    _cal_cam("SR-170 : (97) Oxnard St", "North Hollywood", 34.17845, -118.39437,
             "https://wzmedia.dot.ca.gov/D7/CCTV-097.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/sr17097oxnardst/sr17097oxnardst.jpg"),
    _cal_cam("I-10 : (136) Fremont Ave", "Alhambra", 34.0689, -118.15098,
             "https://wzmedia.dot.ca.gov/D7/CCTV-136.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/i10136fremontave/i10136fremontave.jpg"),
    _cal_cam("SR-1 : (220) Crenshaw Blvd", "Torrance", 33.79214, -118.3335,
             "https://wzmedia.dot.ca.gov/D7/CCTV-220.stream/playlist.m3u8",
             "https://cwwp2.dot.ca.gov/data/d7/cctv/image/sr1220crenshawblvd/sr1220crenshawblvd.jpg"),
]

# Starter fixtures from earlier batches pointed at invented snapshot
# URLs (trafficengland.com / 511.org paths that never existed, HTTP
# 404). On every seed run these four rows are disabled and their URL
# cleared so the cameras page stops rendering broken images. Rows an
# operator created themselves (different ids) are never touched.
LEGACY_DEAD_CAMERA_IDS = ("uk-m25-j10", "uk-m6-j8", "us-101-sf", "us-405-la")


_RECONCILED_FIELDS = ("url", "language", "config", "collect_interval_seconds")


async def _seed_cameras(session) -> tuple[int, int]:
    """Idempotently seed starter camera sources and cameras."""
    created = updated = 0
    source_id_by_name: dict[str, int] = {}
    for src in CAMERA_SOURCES:
        existing = (await session.execute(
            select(CameraSource).where(CameraSource.name == src["name"])
        )).scalar_one_or_none()
        if existing is None:
            session.add(CameraSource(**src))
            await session.flush()
            existing = (await session.execute(
                select(CameraSource).where(CameraSource.name == src["name"])
            )).scalar_one()
            created += 1
            print(f"seed_cameras: created source name={src['name']} id={existing.id}")
        else:
            print(f"seed_cameras: source exists id={existing.id} name={src['name']}")
        source_id_by_name[src["name"]] = existing.id

    for cam in CAMERAS:
        source_id = source_id_by_name[cam["source_name"]]
        existing = (await session.execute(
            select(Camera).where(
                Camera.source_id == source_id,
                Camera.provider_camera_id == cam["provider_camera_id"],
            )
        )).scalar_one_or_none()
        if existing is None:
            session.add(Camera(
                source_id=source_id,
                provider_camera_id=cam["provider_camera_id"],
                name=cam["name"],
                source_url=cam["source_url"],
                content_type=cam["content_type"],
                camera_type=cam["camera_type"],
                location_name=cam["location_name"],
                country_code=cam["country_code"],
                region=cam["region"],
                latitude=cam.get("latitude"),
                longitude=cam.get("longitude"),
                is_enabled=True,
                cam_metadata=cam.get("metadata"),
            ))
            created += 1
            print(f"seed_cameras: created camera name={cam['name']} source={cam['source_name']}")
        else:
            # Reconcile the snapshot URL of seeded starter cameras so a
            # corrected endpoint reaches existing databases (operator
            # edits to other fields are left alone).
            changed = existing.source_url != cam["source_url"]
            if changed:
                existing.source_url = cam["source_url"]
            if cam.get("metadata"):
                merged = {**(existing.cam_metadata or {}), **cam["metadata"]}
                if merged != existing.cam_metadata:
                    existing.cam_metadata = merged
                    changed = True
            if cam.get("latitude") is not None and (
                existing.latitude != cam["latitude"]
                or existing.longitude != cam.get("longitude")
            ):
                existing.latitude = cam["latitude"]
                existing.longitude = cam.get("longitude")
                changed = True
            if changed:
                updated += 1
                print(f"seed_cameras: reconciled camera id={existing.id} name={cam['name']}")
            else:
                print(f"seed_cameras: camera exists id={existing.id} name={cam['name']}")

    # Disable the retired fabricated starter fixtures (see
    # LEGACY_DEAD_CAMERA_IDS): clear their dead URL and turn them off.
    for dead_id in LEGACY_DEAD_CAMERA_IDS:
        row = (await session.execute(
            select(Camera).where(Camera.provider_camera_id == dead_id)
        )).scalar_one_or_none()
        if row is not None and (row.source_url is not None or row.is_enabled):
            row.source_url = None
            row.is_enabled = False
            updated += 1
            print(f"seed_cameras: retired dead starter camera id={row.id} provider_camera_id={dead_id}")
    return created, updated



# Batch 88: source-name -> country code. The boot seeder resolves these to
# countries.id on create and fills country_id ONLY where currently NULL, so
# Yemen/region articles classify by country from their source (tab purity,
# map, chat country digest) instead of waiting for geo guessing.
_SOURCE_COUNTRY_CODES = {
    "Yemen Post": "YE",
    "Al Masdar": "YE",
    "Aden Al Ghad": "YE",
    "Al Mashhad Yemen": "YE",
    "Sahafah 24": "YE",
    "Alsahwa Yemen": "YE",
    "News Yemen": "YE",
    "Khabar Agency Yemen": "YE",
    "Yemenat": "YE",
    "Belqees News": "YE",
    "Yemen Future": "YE",
    "Al-Ayyam Yemen": "YE",
    "Al Mawqea Post": "YE",
    "Yemen Monitor": "YE",
    "Al Masdar Online on Telegram": "YE",
    "Yemen Net on Telegram": "YE",
    "Yemen TV Channel on Telegram": "YE",
    "Al Mawqea Post on Telegram": "YE",
    "Yemen News Network on Telegram": "YE",
    "Suhail TV on YouTube": "YE",
    "Belqees TV on YouTube": "YE",
    "Yemen Shabab TV on YouTube": "YE",
    "Al Mahriah TV on YouTube": "YE",
    "Al Janoub Al Youm on YouTube": "YE",
    "Socotra Online on YouTube": "YE",
    "Yemen Window on YouTube": "YE",
    "GN Yemen AR": "YE",
    "GN Marib": "YE",
    "GN Hadramut": "YE",
    "GN Sanaa": "YE",
    "GN Taiz": "YE",
    "GN Houthis AR": "YE",
    "GN Yemen War": "YE",
    "GN Aden": "YE",
    "GN Hodeidah": "YE",
    "GN Lahij": "YE",
    "GN Mahra": "YE",
    "GN Abyan": "YE",
    "GN Shabwa": "YE",
    "GN Yemen Economy": "YE",
    "GN Socotra": "YE",
    "GN Red Sea AR": "YE",
    "GN Hajjah": "YE",
    "GN Saada": "YE",
    "GN Ibb": "YE",
    "GN Dhamar": "YE",
    "GN Amran": "YE",
    "GN Jawf": "YE",
    "GN Bayda": "YE",
    "GN Mahwit": "YE",
    "GN Aden Port": "YE",
    "GN Raymah": "YE",
    "GN PLC Yemen": "YE",
    "GN Sanaa Airport": "YE",
    "GN Yemeni Rial": "YE",
    "GN Dhale": "YE",
    "GN Aid Yemen": "YE",
    "GN UN Yemen": "YE",
    "GN Yemen EN": "YE",
    "GN Houthis EN": "YE",
    "GN Hodeidah EN": "YE",
    "GN Aden EN": "YE",
    "GN Marib EN": "YE",
    "GN Sanaa EN": "YE",
    "GN Taiz EN": "YE",
    "GN Socotra EN": "YE",
    "GN Peace Yemen": "YE",
    "GN Yemen Oil": "YE",
    "GN Houthis Today AR": "YE",
    "GN Red Sea Attacks AR": "YE",
    "GN Houthis Red Sea EN": "YE",
    "GN Hodeidah Port AR": "YE",
    "GN Yemen Ports AR": "YE",
    "GN Bab Mandeb AR": "YE",
    "GN Mukalla AR": "YE",
    "GN Yemen Gas AR": "YE",
    "GN Central Bank Yemen": "YE",
    "GN Yemeni Govt AR": "YE",
    "GN Southern Council AR": "YE",
    "GN Saudi Yemen AR": "YE",
    "Al Arabiya": "SA",
    "Asharq Al-Awsat": "SA",
    "Arab News": "SA",
    "Al Riyadh": "SA",
    "Al Jazirah": "SA",
    "Al Yaum": "SA",
    "Al Bilad": "SA",
    "Al Watan (Saudi)": "SA",
    "Asharq News": "SA",
    "Asharq News on Telegram": "SA",
    "Asharq News on YouTube": "SA",
    "Al Arabiya TV on YouTube": "SA",
    "Al Arabiya on Telegram": "SA",
    "Al Hadath on Telegram": "SA",
    "Al Hadath on YouTube": "SA",
    "Ajel News": "SA",
    "Akhbaar24 SA": "SA",
    "Sabq on Telegram": "SA",
    "GN Saudi AR": "SA",
    "GN Riyadh AR": "SA",
    "GN Gulf Council AR": "SA",
    "GN Saudi EN": "SA",
    "Al Khaleej": "AE",
    "Sky News Arabia": "AE",
    "Sky News Arabia on YouTube": "AE",
    "Al Jazeera RSS": "QA",
    "Al Jazeera Net on YouTube": "QA",
    "Al Jazeera English on YouTube": "QA",
    "Al Jazeera Mubasher on YouTube": "QA",
    "AJ Network on Telegram": "QA",
    "BBC Persian": "IR",
    "GN Iran Israel AR": "IR",
    "Press TV": "IR",
    "Press TV on Telegram": "IR",
    "Mehr News on Telegram": "IR",
    "GN Iran AR": "IR",
    "GN Tehran AR": "IR",
    "GN IRGC AR": "IR",
    "GN Nuclear Iran AR": "IR",
    "GN Iran EN": "IR",
    "GN Iran Nuclear EN": "IR",
    "Iraq News": "IQ",
    "Al Mada": "IQ",
    "Iraq News Agency INA": "IQ",
    "GN Iraq AR": "IQ",
    "SANA Syria": "SY",
    "GN Syria AR": "SY",
    "An Nahar": "LB",
    "Al Akhbar (Lebanon)": "LB",
    "MTV Lebanon News on YouTube": "LB",
    "Al Jadeed on YouTube": "LB",
    "Palestine Chronicle": "PS",
    "GN Gaza": "PS",
    "GN Gaza EN": "PS",
    "El Watan (Egypt)": "EG",
    "Ahram Online": "EG",
    "Egypt Independent": "EG",
    "Al Qahera News on YouTube": "EG",
    "CBC Egypt on YouTube": "EG",
    "Jordan Times": "JO",
    "Bahrain News Agency": "BH",
    "Times of Oman": "OM",
    "MAP Morocco Arabic": "MA",
    "Hespress": "MA",
    "Sudan Tribune": "SD",
    "Dawn": "PK",
    # Batch 90: GN site replacements
    "GN Al Arabiya": "SA", "GN Al Hadath": "SA", "GN Arab News": "SA",
    "GN Al Yaum": "SA", "GN Al Riyadh": "SA", "GN Al Jazirah": "SA", "GN Saudi Gazette": "SA",
    "GN Al Khaleej": "AE",
    "GN Ahram Online": "EG", "GN El Watan EG": "EG", "GN Al Masry Youm": "EG",
    "GN Al Akhbar LB": "LB",
    "GN Saba News": "YE", "GN Al Masdar": "YE",
    "GN Sudan Tribune": "SD",
    "GN Al Araby": "QA",
}


# Batch 89 (probed live 2027-01-02): sources proven dead (DNS/404/410/
# non-XML/empty) — removed from DEFAULT_SOURCES above; the boot seeder
# disables any still-active row so the /sources wall of red FAILED
# badges stops growing. Re-add an entry + remove the name here only
# after re-probing it healthy.
RETIRED_SOURCE_NAMES = {
    "Al Masry Al Youm",
    "Al Mayadeen on Telegram",
    "CNBC Top News",
    "Gulf News",
    "Hurriyet Daily News",
    "Le Devoir",
    "Mareb Press on Telegram",
    "Middle East Eye",
    "New Straits Times",
    "O Globo",
    "Premium Times",
    "Saudi Gazette",
    "The Independent",
    "Toronto Star",
    "VOA",
    "NBC News Top Stories", "Clarin", "Times of India Latest",  # Batch 89: duplicates converged to same feed
}

# Batch 89: feeds that moved (probe-verified final URLs). The seeder
# rewrites url/config.url on existing rows when they differ.
_SOURCE_URL_REPAIRS = {
    "Al Jazeera RSS": "https://www.aljazeera.net/aljazeerarss/a7c186be-1baa-4bd4-9d80-a84db769f779/73d0e1b4-532f-45ef-b135-bfdff8b8cab9",
    "Al Mada": "https://almadapaper.net/feed/",
    "Al Quds Newspaper": "https://alquds.com/ar/feed",
    "Al Watan (Saudi)": "https://www.alwatan.com.sa/rss.xml",
    "Antara": "https://www.antaranews.com/rss/terkini",
    "Balkan Insight": "https://balkaninsight.com/feed/",
    "Belqees News": "https://rss.belqees.net/feeds",
    "Bikya Masr": "https://bikyamasr.com/feed",
    "Business Day (Nigeria)": "https://businessday.ng/feed/",
    "CBC News": "https://www.cbc.ca/webfeed/rss/rss-canada",
    "CBC Top Stories": "https://www.cbc.ca/webfeed/rss/rss-topstories",
    "Daily Trust": "https://dailytrust.com/feed/",
    "Dawn": "https://www.dawn.com/feeds/home",
    "Egypt Independent": "https://www.egyptindependent.com/feed/",
    "Elaph": "https://elaph.com/feed",
    "Financial Times": "https://www.ft.com/rss/home/international",
    "Fox News": "https://moxie.foxnews.com/google-publisher/latest.xml",
    "Hong Kong Free Press": "https://hongkongfp.com/feed/",
    "Iraq News": "https://www.iraqinews.com/feed/",
    "La Republica (Peru)": "https://larepublica.pe/rss/home.xml",
    "La Tercera (Chile)": "https://www.latercera.com/arc/outboundfeeds/rss/?outputType=xml",
    "Leadership": "https://leadership.ng/feed/",
    "Moscow Times": "https://www.themoscowtimes.com/rss/news",
    "My Joy Online": "https://www.myjoyonline.com/feed/",
    "News24 (South Africa)": "https://www.news24.com:443/arc/outboundfeeds/rss/?outputType=xml",
    "Prague Daily Monitor": "https://praguemonitor.com/feed.xml",
    "Punch (Nigeria)": "https://rss.punchng.com/v1/category/latest_news",
    "Radio Tamazuj": "https://www.radiotamazuj.org/feed",
    "Rappler": "https://www.rappler.com/feed/",
    "Tagesschau": "https://www.tagesschau.de/infoservices/alle-meldungen-100~rss2.xml",
    "The Express Tribune": "https://tribune.com.pk/feed/news/",
    "This Day (Nigeria)": "https://www.thisdaylive.com/feed/",
}


async def _seed_managed_sources(session) -> int:
    """Batch 68: idempotently insert managed news/social rows that do
    not exist yet (matched by name). Never updates or disables an
    existing row, so operator edits survive; a plain deploy adds the
    new sources without anyone running seed_sources.py by hand.

    Batch 88: additionally resolves _SOURCE_COUNTRY_CODES — new rows get
    country_id at creation, existing rows get it filled ONLY when NULL
    (an operator-set country is never overwritten)."""
    try:
        from app.services.geo import seed_geo

        await seed_geo(session)  # ensure country rows exist for the codes below
    except Exception:
        pass
    from app.db.models import Country

    codes = {c.code: c.id for c in (await session.execute(select(Country))).scalars().all()}
    created = filled = 0
    for src in list(DEFAULT_SOURCES) + list(SOCIAL_SOURCES) + list(JSON_SOURCES):  # Batch 81
        data = dict(src)
        code = _SOURCE_COUNTRY_CODES.get(data["name"])
        cid = codes.get(code) if code else None
        existing = (await session.execute(
            select(NewsSource).where(NewsSource.name == src["name"])
        )).scalar_one_or_none()
        if existing is None:
            if cid:
                data["country_id"] = cid
            session.add(NewsSource(**data))
            created += 1
            print(f"seed_sources: created managed name={src['name']}")
        elif cid and existing.country_id is None:
            existing.country_id = cid
            filled += 1
            print(f"seed_sources: country filled name={existing.name} code={code}")
    # Batch 89: retire proven-dead sources + apply verified URL repairs
    # to rows that already exist (the create-only loop above never
    # touches them).
    retired = repaired = 0
    for _rname in RETIRED_SOURCE_NAMES:
        _row = (await session.execute(
            select(NewsSource).where(NewsSource.name == _rname))).scalar_one_or_none()
        if _row is not None and _row.is_active:
            _row.is_active = False
            retired += 1
            print(f"seed_sources: retired (disabled) name={_rname}")
    for _rname, _rurl in _SOURCE_URL_REPAIRS.items():
        if _rname in RETIRED_SOURCE_NAMES:
            continue
        _row = (await session.execute(
            select(NewsSource).where(NewsSource.name == _rname))).scalar_one_or_none()
        if _row is not None and _row.url != _rurl:
            _row.url = _rurl
            _cfg = dict(_row.config or {})
            _cfg["url"] = _rurl
            _row.config = _cfg
            repaired += 1
            print(f"seed_sources: url repaired name={_rname}")
    print(f"seed_sources: managed reconcile created={created} country_filled={filled} retired={retired} repaired={repaired}")
    return created


async def main() -> int:
    if not await check_db_connection():
        print("seed_sources: database connection failed", file=sys.stderr)
        return 1
    created = updated = 0
    async with AsyncSessionLocal() as session:
        for src in DEFAULT_SOURCES:
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is None:
                session.add(NewsSource(**src))
                created += 1
                print(f"seed_sources: created name={src['name']}")
                continue
            changed = [f for f in _RECONCILED_FIELDS if getattr(existing, f) != src[f]]
            if changed:
                for f in changed:
                    setattr(existing, f, src[f])
                updated += 1
                print(f"seed_sources: updated name={src['name']} fields={changed}")
            else:
                print(f"seed_sources: exists id={existing.id} name={src['name']}")
        for src in SOCIAL_SOURCES:
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is not None:
                print(f"seed_sources: social exists id={existing.id} name={src['name']}")
                continue
            session.add(NewsSource(**src))
            created += 1
            print(f"seed_sources: created social (disabled) name={src['name']}")
        for src in JSON_SOURCES:  # Batch 81: manual-seed path parity
            existing = (await session.execute(
                select(NewsSource).where(NewsSource.name == src["name"])
            )).scalar_one_or_none()
            if existing is not None:
                print(f"seed_sources: json exists id={existing.id} name={src['name']}")
                continue
            session.add(NewsSource(**src))
            created += 1
            print(f"seed_sources: created json name={src['name']}")
        cam_created, _ = await _seed_cameras(session)
        created += cam_created
        await session.commit()
    print(f"seed_sources: done created={created} updated={updated} total={len(DEFAULT_SOURCES)} news + {len(SOCIAL_SOURCES)} social + {len(CAMERA_SOURCES)} camera sources + {len(CAMERAS)} cameras")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
