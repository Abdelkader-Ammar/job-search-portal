"""Map a free-text location ("Les Berges du Lac 3", "Megrine", "Sousse , Tunis") to one of
Tunisia's 24 governorates, "Toute la Tunisie" or "Étranger". Unknown places are kept as written.
"""
import re

from prep.utils import ascii_key

GOVERNORATES = {
    "tunis": "Tunis", "ariana": "Ariana", "ben arous": "Ben Arous", "manouba": "Manouba",
    "nabeul": "Nabeul", "zaghouan": "Zaghouan", "bizerte": "Bizerte", "beja": "Béja",
    "jendouba": "Jendouba", "kef": "Le Kef", "siliana": "Siliana", "sousse": "Sousse",
    "monastir": "Monastir", "mahdia": "Mahdia", "sfax": "Sfax", "kairouan": "Kairouan",
    "kasserine": "Kasserine", "sidi bouzid": "Sidi Bouzid", "gabes": "Gabès",
    "medenine": "Médenine", "tataouine": "Tataouine", "gafsa": "Gafsa", "tozeur": "Tozeur",
    "kebili": "Kébili",
}

# towns / neighbourhoods -> governorate
LOCALITIES = {
    "Le Kef": ["tajerouine"],
    "Tunis": ["bab bhar", "el agba", "lac", "berges du lac", "la marsa", "marsa", "carthage", "bardo", "charguia",
              "centre urbain nord", "montplaisir", "goulette", "menzah", "mutuelleville",
              "manar", "lafayette", "sidi bou said", "kram", "belvedere", "gammarth",
              "aouina", "omrane", "kheireddine", "ain zaghouan", "cite el khadra", "medina",
              "sidi daoud", "el ouardia", "ezzouhour", "sijoumi", "jardins de carthage"],
    "Ariana": ["gazala", "ennasr", "nasr", "soukra", "raoued", "mnihla", "borj louzir", "chotrana",
               "ghazela", "ghazala", "sidi thabet", "kalaat el andalous", "riadh el andalous",
               "cite ettadhamen", "ettadhamen"],
    "Ben Arous": ["mghira", "mohamadia", "megrine", "rades", "ezzahra", "hammam lif", "hammam chott", "mourouj",
                  "fouchana", "mohamedia", "boumhel", "bou mhel", "nouvelle medina", "mornag",
                  "borj cedria", "khalidia", "naassen", "sidi rezig", "zone industrielle ben arous"],
    "Manouba": ["mannouba", "den den", "douar hicher", "oued ellil", "tebourba", "mornaguia", "jedaida",
                "borj el amri"],
    "Nabeul": ["hammamet", "korba", "kelibia", "menzel temime", "grombalia", "soliman",
               "beni khalled", "dar chaabane", "menzel bouzelfa", "bou argoub", "bouargoub",
               "takelsa", "el haouaria", "beni khiar", "mrezga", "yasmine hammamet"],
    "Bizerte": ["menzel bourguiba", "mateur", "menzel jemil", "ras jebel", "menzel abderrahmane",
                "utique", "ghar el melh"],
    "Zaghouan": ["zriba", "jebel oust", "el fahs", "bir mcherga", "nadhour"],
    "Béja": ["medjez el bab", "testour", "nefza"],
    "Jendouba": ["tabarka", "ain draham", "bou salem"],
    "Siliana": ["makthar", "gaafour"],
    "Sousse": ["sidi el heni", "kalaa el kebira", "messaadine", "messadine", "khzema", "hammam sousse", "msaken", "akouda", "kalaa kebira", "kalaa sghira", "sahloul",
               "enfidha", "kantaoui", "sidi abdelhamid", "zaouia ksiba", "khezama", "bouficha",
               "hergla", "kondar", "sidi bou ali"],
    "Monastir": ["ksar helal", "bouhjar", "ksar hellal", "moknine", "jemmal", "sahline", "skanes", "ksibet", "teboulba",
                 "bekalta", "lamta", "bembla", "zeramdine", "ouerdanine", "beni hassen", "sayada"],
    "Mahdia": ["boumerdes", "ksour essef", "el jem", "chebba", "bou merdes", "souassi"],
    "Sfax": ["sakiet ezzit", "sakiet eddaier", "thyna", "mahres", "agareb", "jebeniana",
             "kerkennah", "el hencha", "gremda", "menzel chaker"],
    "Médenine": ["djerba", "jerba", "houmt souk", "midoun", "zarzis", "ben gardane", "ajim"],
    "Gabès": ["ghannouche", "ghannouch", "mareth", "el hamma", "metouia"],
    "Gafsa": ["metlaoui", "redeyef", "mdhilla", "moulares"],
    "Kébili": ["douz"],
    "Tozeur": ["nefta"],
    "Kairouan": ["haffouz", "sbikha", "bou hajla"],
    "Kasserine": ["sbeitla", "feriana", "thala"],
}

ABROAD = ["france", "paris", "lyon", "marseille", "dubai", "emirats", "abu dhabi", "qatar",
          "doha", "tripoli", "arabie", "saudi", "riyad", "koweit", "oman", "canada", "montreal",
          "allemagne", "germany", "belgique", "suisse", "italie", "espagne", "maroc",
          "algerie", "libye", "europe", "usa", "london", "royaume uni", "malte"]

WHOLE_COUNTRY = ["toute la tunisie", "tout la tunisie", "toutes les regions", "teletravail", "remote"]

# longest names first, so "hammam sousse" is tried before "sousse"
_RULES = sorted(
    [(k, "Toute la Tunisie") for k in WHOLE_COUNTRY]
    + [(k, g) for g, places in LOCALITIES.items() for k in places]
    + [(k, g) for k, g in GOVERNORATES.items()]
    + [(k, "Étranger") for k in ABROAD],
    key=lambda kv: -len(kv[0]),
)
_RULES = [(re.compile(rf"\b{re.escape(k)}\b"), g) for k, g in _RULES]


ARABIC_NAMES = {"سوسة": "Sousse", "صفاقس": "Sfax", "نابل": "Nabeul", "تونس": "Tunis"}


def to_governorate(location: str) -> str:
    if not location:
        return ""
    for name, gov in ARABIC_NAMES.items():  # a few locations are written in Arabic
        if name in location:
            return gov
    first = re.split(r"[,/;]| - ", location)[0]  # "Sousse , Tunis" -> "Sousse"
    for text in (ascii_key(first), ascii_key(location)):
        for rx, gov in _RULES:
            if rx.search(text):
                return gov
    return location.strip()
