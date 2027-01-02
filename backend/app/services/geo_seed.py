"""Built-in reference gazetteer (well-known public coordinates).

Country entries are approximate country centroids; city entries are
well-known city-centre coordinates. Every seeded coordinate carries
provenance (`coordinate_source`, `verification_status`, `precision`) so
the UI can distinguish verified city coordinates from approximate
country centroids. Coordinates are never invented per-record: a record
only receives coordinates through a gazetteer name (country or city)
actually matched in its own text/entities.
"""

COORDINATE_SOURCE = "builtin-gazetteer-v1"
COUNTRY_VERIFICATION = "verified_reference"
CITY_VERIFICATION = "verified_reference"

# code -> (latitude, longitude) approximate country centroid
COUNTRY_CENTROIDS: dict[str, tuple[float, float]] = {
    "YE": (15.5518, 47.8014), "SA": (23.8859, 45.0792), "AE": (24.2278, 54.4078),
    "OM": (21.4735, 55.9754), "QA": (25.3548, 51.1839), "BH": (26.0275, 50.5500),
    "KW": (29.3117, 47.4818), "IQ": (33.2232, 43.6793), "SY": (34.9963, 38.0079),
    "LB": (33.8547, 35.8623), "PS": (31.9522, 35.3025), "IL": (31.0461, 34.8516),
    "JO": (31.2461, 36.5869), "EG": (26.8206, 30.8025), "LY": (26.3351, 17.2283),
    "SD": (15.5931, 32.5333), "IR": (32.4279, 53.6880), "TR": (38.9637, 35.2433),
    "GB": (54.0, -2.5), "FR": (46.6034, 2.3517), "DE": (51.0834, 10.4234),
    "IT": (42.8333, 12.8333), "ES": (40.2454, -3.6088), "RU": (61.5240, 105.3188),
    "US": (39.8283, -98.5795), "CA": (56.1304, -106.3468), "BR": (-14.2350, -51.9253),
    "ZA": (-28.9784, 24.7132), "NG": (9.0820, 8.6753), "ET": (9.1450, 40.4897),
    "CN": (35.0000, 104.0000), "JP": (36.2048, 138.2529), "IN": (21.1278, 78.3622),
    "KR": (36.5000, 127.9000),
    "DZ": (28.0339, 1.6596), "MA": (31.7917, -7.0926), "TN": (33.8869, 9.5375),
}

# Countries referenced by the city gazetteer but not yet seeded in DB:
# code -> (name_en, name_ar)
EXTRA_COUNTRIES: dict[str, tuple[str, str]] = {
    "DZ": ("Algeria", "الجزائر"),
    "MA": ("Morocco", "المغرب"),
    "TN": ("Tunisia", "تونس"),
    "UA": ("Ukraine", "أوكرانيا"),
    "PL": ("Poland", "بولندا"),
    # Batch 88: every CITY_GAZETTEER country code (these previously relied
    # on the PHC country seed existing; on a fresh DB the gazetteer cities
    # inserted country_id=NULL and aborted seed_geo/get_or_create).
    "AE": ("United Arab Emirates", "الإمارات"), "BH": ("Bahrain", "البحرين"),
    "BR": ("Brazil", "البرازيل"), "CA": ("Canada", "كندا"), "CN": ("China", "الصين"),
    "DE": ("Germany", "ألمانيا"), "EG": ("Egypt", "مصر"), "ES": ("Spain", "إسبانيا"),
    "ET": ("Ethiopia", "إثيوبيا"), "FR": ("France", "فرنسا"),
    "GB": ("United Kingdom", "بريطانيا"), "IL": ("Israel", "إسرائيل"),
    "IN": ("India", "الهند"), "IQ": ("Iraq", "العراق"), "IR": ("Iran", "إيران"),
    "IT": ("Italy", "إيطاليا"), "JO": ("Jordan", "الأردن"), "JP": ("Japan", "اليابان"),
    "KR": ("South Korea", "كوريا الجنوبية"), "KW": ("Kuwait", "الكويت"),
    "LB": ("Lebanon", "لبنان"), "LY": ("Libya", "ليبيا"), "NG": ("Nigeria", "نيجيريا"),
    "OM": ("Oman", "عُمان"), "PS": ("Palestine", "فلسطين"), "QA": ("Qatar", "قطر"),
    "RU": ("Russia", "روسيا"), "SA": ("Saudi Arabia", "السعودية"),
    "SD": ("Sudan", "السودان"), "SY": ("Syria", "سوريا"), "TR": ("Turkey", "تركيا"),
    "US": ("United States", "الولايات المتحدة"), "YE": ("Yemen", "اليمن"),
    "ZA": ("South Africa", "جنوب أفريقيا"),
}

# (name_ar, name_en, country_code, latitude, longitude) — city centres
CITY_GAZETTEER: list[tuple[str, str, str, float, float]] = [
    ("صنعاء", "Sanaa", "YE", 15.3694, 44.1910),
    ("عدن", "Aden", "YE", 12.7855, 45.0187),
    ("بغداد", "Baghdad", "IQ", 33.3152, 44.3661),
    ("الرياض", "Riyadh", "SA", 24.7736, 46.7386),
    ("جدة", "Jeddah", "SA", 21.4858, 39.1925),
    ("مكة", "Mecca", "SA", 21.3891, 39.8579),
    ("المدينة المنورة", "Medina", "SA", 24.5247, 39.5692),
    ("دبي", "Dubai", "AE", 25.2760, 55.2962),
    ("أبوظبي", "Abu Dhabi", "AE", 24.4539, 54.3773),
    ("الدوحة", "Doha", "QA", 25.2854, 51.5310),
    ("المنامة", "Manama", "BH", 26.2285, 50.5860),
    ("مدينة الكويت", "Kuwait City", "KW", 29.3759, 47.9774),
    ("مسقط", "Muscat", "OM", 23.5880, 58.3829),
    ("عمان", "Amman", "JO", 31.9454, 35.9284),
    ("القدس", "Jerusalem", "PS", 31.7683, 35.2137),
    ("رام الله", "Ramallah", "PS", 31.9023, 35.2042),
    ("غزة", "Gaza City", "PS", 31.5017, 34.4668),
    ("بيروت", "Beirut", "LB", 33.8938, 35.5016),
    ("دمشق", "Damascus", "SY", 33.5138, 36.2765),
    ("حلب", "Aleppo", "SY", 36.2021, 37.1343),
    ("القاهرة", "Cairo", "EG", 30.0444, 31.2357),
    ("الإسكندرية", "Alexandria", "EG", 31.2001, 29.9187),
    ("طرابلس", "Tripoli", "LY", 32.8966, 13.1913),
    ("الخرطوم", "Khartoum", "SD", 15.5007, 32.5599),
    ("طهران", "Tehran", "IR", 35.6892, 51.3890),
    ("أنقرة", "Ankara", "TR", 39.9334, 32.8597),
    ("إسطنبول", "Istanbul", "TR", 41.0082, 28.9784),
    ("موسكو", "Moscow", "RU", 55.7558, 37.6173),
    ("واشنطن", "Washington", "US", 38.8951, -77.0364),
    ("نيويورك", "New York", "US", 40.7128, -74.0060),
    ("لندن", "London", "GB", 51.5074, -0.1278),
    ("باريس", "Paris", "FR", 48.8566, 2.3522),
    ("برلين", "Berlin", "DE", 52.5200, 13.4049),
    ("روما", "Rome", "IT", 41.9028, 12.4964),
    ("مدريد", "Madrid", "ES", 40.4168, -3.7038),
    ("بكين", "Beijing", "CN", 39.9042, 116.4074),
    ("طوكيو", "Tokyo", "JP", 35.6762, 139.6503),
    ("نيودلهي", "New Delhi", "IN", 28.6139, 77.2090),
    ("سيول", "Seoul", "KR", 37.5665, 126.9780),
    ("أديس أبابا", "Addis Ababa", "ET", 9.0054, 38.7636),
    ("لاغوس", "Lagos", "NG", 6.4650, 3.4064),
    ("جوهانسبرغ", "Johannesburg", "ZA", -26.2041, 28.0473),
    ("ريو دي جانيرو", "Rio de Janeiro", "BR", -22.9068, -43.1729),
    ("أوتاوا", "Ottawa", "CA", 45.4215, -75.6972),
    ("تل أبيب", "Tel Aviv", "IL", 32.0853, 34.7818),
    ("البصرة", "Basra", "IQ", 30.5085, 47.7804),
    ("الموصل", "Mosul", "IQ", 36.3350, 43.0617),
    ("أربيل", "Erbil", "IQ", 36.1911, 44.0094),
    ("كربلاء", "Karbala", "IQ", 32.6160, 44.0240),
    ("النجف", "Najaf", "IQ", 31.9900, 44.3147),
    ("بنغازي", "Benghazi", "LY", 32.1160, 20.0661),
    ("الجزائر", "Algiers", "DZ", 36.7372, 3.0865),
    ("الرباط", "Rabat", "MA", 34.0209, -6.8416),
    ("تونس", "Tunis", "TN", 36.8065, 10.1815),
    # --- Yemen (priority coverage, Batch 5) ---
    ("تعز", "Taiz", "YE", 13.5793, 44.0209),
    ("الحديدة", "Hodeidah", "YE", 14.7979, 42.9545),
    ("المكلا", "Mukalla", "YE", 14.5425, 49.1292),
    ("سيئون", "Sayun", "YE", 15.9673, 48.7768),
    ("مأرب", "Marib", "YE", 15.4626, 45.3229),
    ("صعدة", "Saada", "YE", 16.9419, 43.7638),
    ("ذمار", "Dhamar", "YE", 14.5453, 44.4038),
    ("إب", "Ibb", "YE", 13.9664, 44.1781),
    ("لحج", "Lahij", "YE", 13.0544, 45.0203),
    ("الحوطة", "Al Hawtah", "YE", 13.0544, 45.0203),
    ("زنجبار", "Zinjibar", "YE", 13.1286, 45.3814),
    ("عتق", "Ataq", "YE", 14.5366, 46.8289),
    ("الغيضة", "Al Ghaydah", "YE", 16.2083, 52.1733),
    ("حجة", "Hajjah", "YE", 15.6939, 43.5956),
    ("عمران", "Amran", "YE", 15.6614, 43.9433),
    ("البيضاء", "Al Bayda", "YE", 13.9769, 45.5720),
    ("رداع", "Rada'a", "YE", 14.4106, 44.8414),
    ("المحويت", "Al Mahwit", "YE", 15.4672, 43.5444),
    ("الحزم", "Al Hazm", "YE", 16.0833, 45.0167),
    ("حديبو", "Hadibu", "YE", 12.6508, 54.0218),
    ("سقطرى", "Socotra", "YE", 12.5158, 53.9140),
    ("الشحر", "Ash Shihr", "YE", 14.7500, 49.6000),
    ("تريم", "Tarim", "YE", 15.9667, 48.7833),
    ("شبام", "Shibam", "YE", 15.9275, 48.6289),
    ("الضالع", "Ad Dali", "YE", 13.6969, 44.7269),
    ("يريم", "Yarim", "YE", 14.2819, 44.3814),
    # --- Palestine ---
    ("الخليل", "Hebron", "PS", 31.5326, 35.0994),
    ("نابلس", "Nablus", "PS", 32.2211, 35.2545),
    ("رفح", "Rafah", "PS", 31.2900, 34.2550),
    ("خان يونس", "Khan Younis", "PS", 31.3469, 34.3036),
    ("جنين", "Jenin", "PS", 32.4563, 35.2985),
    ("بيت لحم", "Bethlehem", "PS", 31.7054, 35.2055),
    # --- Additional regional / world ---
    ("صلالة", "Salalah", "OM", 17.0197, 54.0933),
    ("العقبة", "Aqaba", "JO", 29.5321, 35.0063),
    ("الدمام", "Dammam", "SA", 26.4207, 50.0888),
    ("كييف", "Kyiv", "UA", 50.4501, 30.5234),
    ("وارسو", "Warsaw", "PL", 52.2297, 21.0122),
]
