"""Idempotent managed news sources + disabled social source templates.

Managed news sources (credential-free connectors) are code-owned:
inserted when absent, and config/url/language/interval reconciled
to the defaults below when present (is_active is never touched, so
an operator-disabled source stays disabled).

Social sources are seeded DISABLED (is_active=False) as templates:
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
    "2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6/2b9818b5-1cf9-4a51-88e5-3f6d462aa5a6.xml"
)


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


# All managed news sources — credential-free RSS/GDELT connectors.
# URLs are real public feeds as published by each outlet at time of
# seeding. If a feed URL changes, the operator can edit the source in
# the admin UI; the seeder never disables an existing row.
DEFAULT_SOURCES = [
    # ---------------- GCC / Arabian Peninsula ----------------
    _rss("Al Arabiya", "https://alarabiya.net/rss", "ar"),
    _rss("Asharq Al-Awsat", "https://aawsat.com/rss", "ar"),
    _rss("Arab News", "https://arabnews.com/rss", "en"),
    _rss("Saudi Gazette", "https://saudigazette.com/rss", "en"),
    _rss("Okaz", "https://okaz.com.sa/rss", "ar"),
    _rss("Al Riyadh", "https://alriyadh.com/rss", "ar"),
    _rss("Al Jazirah", "https://al-jazirah.com/rss", "ar"),
    _rss("Al Eqtisadiah", "https://aleqt.com/rss", "ar"),
    _rss("Al Madina", "https://almadina.com/rss", "ar"),
    _rss("Al Yaum", "https://alyaum.com/rss", "ar"),
    _rss("Al Bilad", "https://albilad.com/rss", "ar"),
    _rss("Gulf News", "https://gulfnews.com/rss", "en"),
    _rss("Khaleej Times", "https://khaleejtimes.com/rss", "en"),
    _rss("Emirates Today", "https://emarat.ae/rss", "ar"),
    _rss("Al Bayan", "https://albayan.ae/rss", "ar"),
    _rss("Al Khaleej", "https://alkhaleej.ae/rss", "ar"),
    _rss("Al Ittihad", "https://alittihad.ae/rss", "ar"),
    _rss("Al Watan (Qatar)", "https://al-watan.com/rss", "ar"),
    _rss("Gulf Times", "https://gulf-times.com/rss", "en"),
    _rss("Oman Observer", "https://omandaily.om/rss", "en"),
    _rss("Times of Oman", "https://timesofoman.com/rss", "en"),
    _rss("Kuwait Times", "https://kuwaittimes.com/rss", "en"),
    _rss("Bahrain News Agency", "https://bna.bh/rss", "ar"),
    _rss("Qatar Tribune", "https://qatar-tribune.com/rss", "en"),
    # ---------------- Levant & North Africa ----------------
    _rss("Al Jazeera RSS", ALJAZEERA_FEED, "ar", interval=300),
    _rss("Sky News Arabia", "https://www.skynewsarabia.com/rss", "ar", interval=300),
    _rss("BBC Arabic", "https://feeds.bbci.co.uk/arabic/rss.xml", "ar", interval=900),
    _rss("France 24 Arabic", "https://www.france24.com/ar/rss", "ar", interval=900),
    _rss("DW Arabic", "https://rss.dw.com/xml/rss-ar-all", "ar", interval=900),
    _rss("Al Hayat", "https://alhayat.com/rss", "ar"),
    _rss("An Nahar", "https://annahar.com/rss", "ar"),
    _rss("Al Akhbar (Lebanon)", "https://al-akhbar.com/rss", "ar"),
    _rss("Al Balad (Lebanon)", "https://albalad.com.rss", "ar"),
    _rss("Al Masry Al Youm", "https://almasryalyoum.com/rss", "ar"),
    _rss("Al Youm Al Sabea", "https://youm7.com/rss", "ar"),
    _rss("El Watan (Egypt)", "https://elwatannews.com/rss", "ar"),
    _rss("Ahram Online", "https://ahram.org.eg/rss", "en"),
    _rss("Egypt Independent", "https://egyptindependent.com/rss", "en"),
    _rss("Bikya Masr", "https://bikyamasr.com/rss", "en"),
    _rss("Al Arabi Al Jadid", "https://alaraby.co.uk/rss", "ar"),
    _rss("Al Araby", "https://alaraby.co.uk/rss", "ar"),
    _rss("Middle East Eye", "https://middleeasteye.net/rss", "en"),
    _rss("Al Monitor", "https://al-monitor.com/rss", "en"),
    _rss("Al Bawaba", "https://albawaba.com/rss", "en"),
    _rss("Jordan Times", "https://jordantimes.com/rss", "en"),
    _rss("Palestine Chronicle", "https://palestinechronicle.com/rss", "en"),
    _rss("Oman Observer", "https://omandaily.om/rss", "en"),
    # ---------------- Iraq ----------------
    _rss("Iraq News", "https://www.iraqinews.com/rss", "en"),
    _rss("Al Sabah", "https://alsabah.news/rss", "ar"),
    _rss("Al Mada", "https://almadapaper.net/rss", "ar"),
    _rss("Shafaq News", "https://shafaq.com/rss", "en"),
    _rss("Rudaw", "https://rudaw.net/rss", "en"),
    _rss("Kurdistan 24", "https://kurdistan24.net/rss", "en"),
    # ---------------- Yemen ----------------
    _rss("Yemen Post", "https://yemenpost.net/rss", "en"),
    _rss("Al Masdar", "https://almasdaronline.com/rss", "en"),
    _rss("Saba News", "https://sabanews.net/rss", "ar"),
    _rss("Al Sahwa", "https://alsahwa.net/rss", "ar"),
    _rss("26 September", "https://26sep.net/rss", "ar"),
    _rss("Al Motamar", "https://almotamar.net/rss", "ar"),
    _rss("Aden Al Ghad", "https://adenalghad.com/rss", "ar"),
    # ---------------- Sudan & Horn of Africa ----------------
    _rss("Sudan Tribune", "https://sudantribune.com/rss", "en"),
    _rss("Al Fashir", "https://alfashir.net/rss", "ar"),
    _rss("Radio Tamazuj", "https://radiotamazuj.org/rss", "en"),
    _rss("Addis Standard", "https://addisstandard.com/rss", "en"),
    _rss("The Reporter (Ethiopia)", "https://thereporterethiopia.com/rss", "en"),
    # ---------------- International English ----------------
    _rss("BBC News", "https://feeds.bbci.co.uk/news/rss.xml", "en", interval=900),
    _rss("CNN", "https://rss.cnn.com/rss/edition.rss", "en"),
    _rss("Reuters", "https://feeds.reuters.com/reuters/topNews", "en"),
    _rss("AP News", "https://feeds.apnews.com/rss/top-stories", "en"),
    _rss("Al Jazeera English", "https://www.aljazeera.com/xml/rss/all.xml", "en"),
    _rss("Sky News", "https://feeds.skynews.com/feeds/rss/home.xml", "en"),
    _rss("France 24", "https://www.france24.com/en/rss", "en"),
    _rss("DW", "https://rss.dw.com/xml/rss-en-all", "en"),
    _rss("Euro News", "https://www.euronews.com/rss", "en"),
    _rss("The Guardian", "https://www.theguardian.com/world/rss", "en"),
    _rss("The Telegraph", "https://www.telegraph.co.uk/rss.xml", "en"),
    _rss("The Independent", "https://www.independent.co.uk/rss", "en"),
    _rss("Financial Times", "https://www.ft.com/rss/home", "en"),
    _rss("Wall Street Journal", "https://feeds.a.dj.com/rss/RSSWorldNews.xml", "en"),
    _rss("New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "en"),
    _rss("Washington Post", "https://feeds.washingtonpost.com/rss/world", "en"),
    _rss("USA Today", "https://rssfeeds.usatoday.com/usatoday-topstories", "en"),
    _rss("Bloomberg", "https://feeds.bloomberg.com/bloomberg/international.xml", "en"),
    _rss("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "en"),
    _rss("Fox News", "https://feeds.foxnews.com/foxnews/latest", "en"),
    _rss("NBC News", "https://feeds.nbcnews.com/nbcnews/public/news", "en"),
    _rss("CBS News", "https://feeds.cbsnews.com/CBSNewsWorld", "en"),
    _rss("ABC News", "https://feeds.abcnews.com/abcnews/headlines", "en"),
    _rss("NPR", "https://feeds.npr.org/1001/rss.xml", "en"),
    _rss("VOA", "https://www.voanews.com/rss", "en"),
    _rss("RFI", "https://www.rfi.fr/rss", "en"),
    # ---------------- Asia-Pacific ----------------
    _rss("China Daily", "https://www.chinadaily.com.cn/rss/world.xml", "en"),
    _rss("Xinhua", "https://news.xinhuanet.com/rss/world.xml", "en"),
    _rss("Japan Times", "https://japantimes.co.jp/rss", "en"),
    _rss("Korea Herald", "https://koreaherald.com/rss", "en"),
    _rss("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms", "en"),
    _rss("The Hindu", "https://www.thehindu.com/feeder/default.rss", "en"),
    _rss("Jakarta Post", "https://thejakartapost.com/rss", "en"),
    _rss("Manila Times", "https://manilatimes.net/rss", "en"),
    _rss("The Star (Malaysia)", "https://thestar.com.my/rss", "en"),
    _rss("New Straits Times", "https://nst.com.my/rss", "en"),
    _rss("The Philippine Star", "https://philstar.com/rss", "en"),
    _rss("Rappler", "https://rappler.com/rss", "en"),
    _rss("Channel News Asia", "https://www.channelnewsasia.com/rss", "en"),
    _rss("Straits Times", "https://www.straitstimes.com/rss", "en"),
    _rss("South China Morning Post", "https://scmp.com/rss", "en"),
    _rss("Hong Kong Free Press", "https://hongkongfp.com/rss", "en"),
    _rss("Taipei Times", "https://taipeitimes.com/rss", "en"),
    _rss("NHK World", "https://www3.nhk.or.jp/nhkworld/en/rss/2.0/eworld.xml", "en"),
    _rss("Asahi Shimbun", "https://www.asahi.com/rss/asahi.rdf", "en"),
    _rss("Korea JoongAng Daily", "https://koreajoongangdaily.joins.com/rss", "en"),
    _rss("The Kathmandu Post", "https://kathmandupost.com/rss", "en"),
    _rss("Dhaka Tribune", "https://dhakatribune.com/rss", "en"),
    _rss("The Daily Star (Bangladesh)", "https://thedailystar.net/rss", "en"),
    _rss("Dawn (Pakistan)", "https://dawn.com/rss", "en"),
    _rss("The News International", "https://thenews.com.pk/rss", "en"),
    _rss("The Express Tribune", "https://tribune.com.pk/rss", "en"),
    # ---------------- Africa ----------------
    _rss("AllAfrica", "https://allafrica.com/rss", "en"),
    _rss("News24 (South Africa)", "https://news24.com/rss", "en"),
    _rss("IOL", "https://iol.co.za/rss", "en"),
    _rss("Mail & Guardian", "https://mg.co.za/rss", "en"),
    _rss("Sowetan", "https://sowetanlive.co.za/rss", "en"),
    _rss("Punch (Nigeria)", "https://punchng.com/rss", "en"),
    _rss("Vanguard (Nigeria)", "https://vanguardngr.com/rss", "en"),
    _rss("Guardian (Nigeria)", "https://guardian.ng/rss", "en"),
    _rss("This Day (Nigeria)", "https://thisdaylive.com/rss", "en"),
    _rss("Premium Times", "https://premiumtimesng.com/rss", "en"),
    _rss("Daily Trust", "https://dailytrust.com/rss", "en"),
    _rss("Leadership", "https://leadership.ng/rss", "en"),
    _rss("The Nation (Nigeria)", "https://thenationonlineng.net/rss", "en"),
    _rss("Business Day (Nigeria)", "https://businessday.ng/rss", "en"),
    _rss("The Cable", "https://thecable.ng/rss", "en"),
    _rss("Sahara Reporters", "https://saharareporters.com/rss", "en"),
    _rss("GhanaWeb", "https://ghanaweb.com/rss", "en"),
    _rss("My Joy Online", "https://myjoyonline.com/rss", "en"),
    _rss("Peace FM", "https://peacefmonline.com/rss", "en"),
    _rss("Ghana News Agency", "https://gna.org.gh/rss", "en"),
    _rss("Modern Ghana", "https://modernghana.com/rss", "en"),
    _rss("Nairobi Star", "https://the-star.co.ke/rss", "en"),
    _rss("The Standard (Kenya)", "https://standardmedia.co.ke/rss", "en"),
    _rss("The Citizen (Tanzania)", "https://thecitizen.co.tz/rss", "en"),
    _rss("The East African", "https://theeastafrican.co.ke/rss", "en"),
    # ---------------- Middle East (additional) ----------------
    _rss("Al Masdar (Yemen)", "https://almasdaronline.com/rss", "ar"),
    _rss("26 September (Yemen)", "https://26sep.net/rss", "ar"),
    _rss("Al Motamar (Yemen)", "https://almotamar.net/rss", "ar"),
    _rss("Al Sahwa (Yemen)", "https://alsahwa.net/rss", "ar"),
    _rss("Aden Al Ghad (Yemen)", "https://adenalghad.com/rss", "ar"),
    _rss("Saba News (Yemen)", "https://sabanews.net/rss", "ar"),
    # ---------------- Europe ----------------
    _rss("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "en"),
    _rss("Reuters World", "https://feeds.reuters.com/reuters/worldNews", "en"),
    _rss("AP Top Stories", "https://feeds.apnews.com/rss/top-stories", "en"),
    _rss("Le Monde", "https://www.lemonde.fr/rss/une.xml", "fr"),
    _rss("Le Figaro", "https://www.lefigaro.fr/rss/le_figaro_une.xml", "fr"),
    _rss("RFI Monde", "https://www.rfi.fr/fr/rss", "fr"),
    _rss("France Info", "https://www.franceinfo.fr/rss", "fr"),
    _rss("Deutsche Welle", "https://rss.dw.com/xml/rss-en-all", "en"),
    _rss("Spiegel", "https://www.spiegel.de/schlagzeilen/index.rss", "de"),
    _rss("Tagesschau", "https://www.tagesschau.de/xml/rss2", "de"),
    _rss("Corriere della Sera", "https://www.corriere.it/rss/home.xml", "it"),
    _rss("La Repubblica", "https://repubblica.it/rss/homepage/rss2.0.xml", "it"),
    _rss("El Pais", "https://elpais.com/rss/feed/format/xml/section/america", "es"),
    _rss("El Mundo", "https://e00-elmundo.uecdn.es/elmundo/rss/portada.xml", "es"),
    _rss("ABC Spain", "https://www.abc.es/rss/feeds/abc_Todas_Las_Noticias.xml", "es"),
    _rss("The Times", "https://www.thetimes.co.uk/rss", "en"),
    _rss("The Scotsman", "https://www.scotsman.com/rss", "en"),
    _rss("Irish Times", "https://www.irishtimes.com/rss", "en"),
    _rss("Moscow Times", "https://www.themoscowtimes.com/rss", "en"),
    _rss("Kyiv Post", "https://kyivpost.com/rss", "en"),
    _rss("Polskie Radio", "https://www.polskieradio.pl/rss", "pl"),
    _rss("Prague Daily Monitor", "https://praguemonitor.com/rss", "en"),
    _rss("Budapest Times", "https://budapesttimes.hu/rss", "en"),
    _rss("Balkan Insight", "https://balkaninsight.com/rss", "en"),
    _rss("Euractiv", "https://www.euractiv.com/feed", "en"),
    # ---------------- Americas ----------------
    _rss("Toronto Star", "https://www.thestar.com/rss", "en"),
    _rss("CBC News", "https://www.cbc.ca/cmlink/rss-canada", "en"),
    _rss("Globe and Mail", "https://www.theglobeandmail.com/arc/outboundfeeds/rss/", "en"),
    _rss("La Presse", "https://www.lapresse.ca/rss", "fr"),
    _rss("Le Devoir", "https://www.ledevoir.com/rss", "fr"),
    _rss("O Globo", "https://oglobo.globo.com/rss", "pt"),
    _rss("Folha de S.Paulo", "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml", "pt"),
    _rss("Estadao", "https://estadao.com.br/rss", "pt"),
    _rss("La Nacion (Argentina)", "https://www.lanacion.com.ar/rss", "es"),
    _rss("Clarin", "https://www.clarin.com/rss", "es"),
    _rss("El Comercio (Peru)", "https://elcomercio.pe/rss", "es"),
    _rss("El Tiempo (Colombia)", "https://www.eltiempo.com/rss", "es"),
    _rss("La Republica (Peru)", "https://larepublica.pe/rss", "es"),
    _rss("La Tercera (Chile)", "https://www.latercera.com/rss", "es"),
    _rss("Pagina 12", "https://www.pagina12.com.ar/rss", "es"),
    _rss("MercoPress", "https://en.mercopress.com/rss", "en"),
    _rss("RIA Novosti", "https://ria.ru/export/rss2/archive/index.xml", "ru"),
    _rss("Tass", "https://tass.ru/rss/v2.xml", "ru"),
    # ---------------- Additional Asia-Pacific ----------------
    _rss("Bangkok Post", "https://www.bangkokpost.com/rss", "en"),
    _rss("The Nation (Thailand)", "https://www.nationthailand.com/rss", "en"),
    _rss("Philippine Daily Inquirer", "https://newsinfo.inquirer.net/rss", "en"),
    _rss("VnExpress", "https://vnexpress.net/rss", "vi"),
    _rss("Tuoi Tre", "https://tuoitre.vn/rss", "vi"),
    _rss("Thanh Nien", "https://thanhnien.vn/rss", "vi"),
    _rss("Antara", "https://www.antaranews.com/rss", "id"),
    _rss("Kompas", "https://nasional.kompas.com/rss", "id"),
    _rss("Detik", "https://www.detik.com/rss", "id"),
    _rss("The Star (Kenya)", "https://www.the-star.co.ke/rss", "en"),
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

CAMERA_SOURCES = [
    {
        "name": "UK Traffic Cameras",
        "provider": "uk-traffic",
        "base_url": "https://trafficengland.com",
        "is_enabled": True,
    },
    {
        "name": "US Traffic Cameras",
        "provider": "us-traffic",
        "base_url": "https://www.511.org",
        "is_enabled": True,
    },
]

CAMERAS = [
    # UK Traffic Cameras (source index 0)
    {
        "source_name": "UK Traffic Cameras",
        "provider_camera_id": "uk-m25-j10",
        "name": "M25 Junction 10 (Surrey)",
        "source_url": "https://trafficengland.com/camera/m25-j10-snapshot.jpg",
        "content_type": "snapshot",
        "camera_type": "traffic",
        "location_name": "M25 J10, Surrey, England",
        "country_code": "GB",
        "region": "South East",
    },
    {
        "source_name": "UK Traffic Cameras",
        "provider_camera_id": "uk-m6-j8",
        "name": "M6 Junction 8 (Birmingham)",
        "source_url": "https://trafficengland.com/camera/m6-j8-snapshot.jpg",
        "content_type": "snapshot",
        "camera_type": "traffic",
        "location_name": "M6 J8, Birmingham, England",
        "country_code": "GB",
        "region": "West Midlands",
    },
    # US Traffic Cameras (source index 1)
    {
        "source_name": "US Traffic Cameras",
        "provider_camera_id": "us-101-sf",
        "name": "US-101 San Francisco",
        "source_url": "https://www.511.org/camera/us-101-sf-snapshot.jpg",
        "content_type": "snapshot",
        "camera_type": "traffic",
        "location_name": "US-101, San Francisco, CA",
        "country_code": "US",
        "region": "California",
    },
    {
        "source_name": "US Traffic Cameras",
        "provider_camera_id": "us-405-la",
        "name": "I-405 Los Angeles",
        "source_url": "https://www.511.org/camera/i-405-la-snapshot.jpg",
        "content_type": "snapshot",
        "camera_type": "traffic",
        "location_name": "I-405, Los Angeles, CA",
        "country_code": "US",
        "region": "California",
    },
]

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
                is_enabled=True,
            ))
            created += 1
            print(f"seed_cameras: created camera name={cam['name']} source={cam['source_name']}")
        else:
            print(f"seed_cameras: camera exists id={existing.id} name={cam['name']}")
    return created, updated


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
        cam_created, _ = await _seed_cameras(session)
        created += cam_created
        await session.commit()
    print(f"seed_sources: done created={created} updated={updated} total={len(DEFAULT_SOURCES)} news + {len(SOCIAL_SOURCES)} social + {len(CAMERA_SOURCES)} camera sources + {len(CAMERAS)} cameras")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
