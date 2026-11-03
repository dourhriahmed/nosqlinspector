#!/usr/bin/env python3
"""
Moroccan e-commerce dataset generator for NoSQLInspector experiments.

Produces (default sizes):
    customers.json  300 000      products.json    8 000
    orders.json   2 000 000      payments.json 1 800 000
    promos.json      20 000      shipping.json 1 700 000
          (1 000 public + 19 000 individual)
plus ground_truth.ndjson (every injected anomaly) and dataset_manifest.json.

Pure standard library (Python >= 3.8), streaming writes (low RAM, ~1 GB).
All people, cards, keys, RIBs and CINs are FAKE.

Usage:
    python generate_dataset.py                     # full dataset -> ./dataset_morocco
    python generate_dataset.py --scale 0.01        # 1 % quick test
    python generate_dataset.py --format ndjson     # one JSON document per line
    python generate_dataset.py --anomaly-rate 0.03 --seed 7 --out my_folder

Import into MongoDB (example):
    mongoimport --db ecommerce_ma --collection orders --file orders.json --jsonArray
    (or with --format ndjson, omit --jsonArray)
"""
import argparse
import json
import os
import random
import string
import sys
import time
import unicodedata
from datetime import datetime, timezone
from itertools import accumulate

# ----------------------------------------------------------------------------
# Time helpers
# ----------------------------------------------------------------------------
UTC = timezone.utc


def ts(y, m, d):
    return int(datetime(y, m, d, tzinfo=UTC).timestamp())


def iso(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def dstr(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d")


DAY = 86400
NOW = ts(2026, 10, 24)                       # "today" of the dataset
CUST_START, CUST_END = ts(2023, 1, 1), ts(2024, 12, 31)
ORD_START = ts(2025, 1, 1)
PROMO_LAUNCH_START, PROMO_LAUNCH_END = ts(2025, 1, 1), ts(2026, 9, 30)

# ----------------------------------------------------------------------------
# Moroccan reference data
# ----------------------------------------------------------------------------
FIRST_M = """Mohamed Youssef Ahmed Hamza Omar Ayoub Anas Mehdi Karim Reda Yassine Amine Said Hicham Rachid
Khalid Abdelilah Zakaria Soufiane Bilal Walid Imad Nabil Tarik Adil Hassan Brahim Driss Mustapha Abdelkader
Jamal Fouad Salim Ilyas Othmane Marouane Badr Ismail Younes Aymen Mourad Samir Taha Abderrahim Hatim Zouhair
Oussama Redouane Abdelghani Lahcen Mohcine Achraf Idriss Saad Nizar Hakim""".split()
FIRST_F = """Fatima Khadija Aicha Zineb Salma Imane Hajar Meryem Sara Ghita Kenza Houda Nadia Samira Latifa Loubna
Asmae Chaimae Ikram Soukaina Btissam Hanane Amina Yasmine Rania Lamia Siham Wafae Ghizlane Najat Malak Nour
Aya Lina Douae Rim Oumaima Sanaa Karima Hind Fadwa Safae Zaynab Jihane Hasna Naima Rajae Bouchra Sofia Dounia""".split()
LAST = ["Benali", "Alaoui", "Idrissi", "Tazi", "Bennani", "Fassi", "El Amrani", "Berrada", "Cherkaoui", "Lahlou",
        "Benjelloun", "Kettani", "Skalli", "Chraibi", "El Ouazzani", "Mansouri", "Haddad", "El Idrissi", "Amrani",
        "Naciri", "Ziani", "Sebti", "Lamrani", "Saidi", "Belkadi", "Bouzid", "Ouazzani", "El Fassi", "Benkirane",
        "Mernissi", "Tahiri", "Rahmouni", "Azouggagh", "Ait Lahcen", "Oubella", "Ouchen", "Boukhari", "Zahidi",
        "Daoudi", "El Khattabi", "Bouhaddou", "Ait Taleb", "El Mourabit", "Lahrichi", "Slimani", "Hajji", "Bakkali",
        "El Yousfi", "Mouline", "Benslimane", "Bouazza", "El Alami", "Ghazali", "Hamdaoui", "Jabri", "Khalfi",
        "Lazrak", "Maaroufi", "Nejjar", "Ouahbi", "Qasmi", "Raji", "Sbai", "Touil", "Zerouali", "Akhannouch",
        "Bekkali", "Chafik", "Draoui", "El Haddaoui", "Filali", "Guennoun", "Hilali"]

# name, region, zip base, standard shipping fee (MAD), population weight
CITIES = [
    ("Casablanca", "Casablanca-Settat", 20000, 25, 20), ("Rabat", "Rabat-Salé-Kénitra", 10000, 25, 7),
    ("Marrakech", "Marrakech-Safi", 40000, 35, 6), ("Fès", "Fès-Meknès", 30000, 35, 6),
    ("Tanger", "Tanger-Tétouan-Al Hoceïma", 90000, 35, 6), ("Agadir", "Souss-Massa", 80000, 35, 5),
    ("Salé", "Rabat-Salé-Kénitra", 11000, 25, 5), ("Meknès", "Fès-Meknès", 50000, 35, 4),
    ("Oujda", "Oriental", 60000, 40, 3), ("Kénitra", "Rabat-Salé-Kénitra", 14000, 30, 4),
    ("Tétouan", "Tanger-Tétouan-Al Hoceïma", 93000, 35, 3), ("Témara", "Rabat-Salé-Kénitra", 12000, 25, 3),
    ("Safi", "Marrakech-Safi", 46000, 40, 2), ("El Jadida", "Casablanca-Settat", 24000, 30, 2),
    ("Nador", "Oriental", 62000, 40, 2), ("Béni Mellal", "Béni Mellal-Khénifra", 23000, 40, 2),
    ("Mohammedia", "Casablanca-Settat", 28800, 25, 2), ("Khouribga", "Béni Mellal-Khénifra", 25000, 40, 1.5),
    ("Settat", "Casablanca-Settat", 26000, 30, 1.5), ("Laâyoune", "Laâyoune-Sakia El Hamra", 70000, 60, 1),
    ("Dakhla", "Dakhla-Oued Ed-Dahab", 73000, 60, 0.5), ("Essaouira", "Marrakech-Safi", 44000, 40, 0.7),
    ("Taza", "Fès-Meknès", 35000, 40, 1), ("Larache", "Tanger-Tétouan-Al Hoceïma", 92000, 40, 1),
    ("Ouarzazate", "Drâa-Tafilalet", 45000, 60, 0.5),
]
CITY_CW = list(accumulate(c[4] for c in CITIES))
STREET_TYPES = ["Rue", "Avenue", "Boulevard", "Rue", "Rue", "Avenue"]
STREET_NAMES = ["Mohammed V", "Hassan II", "Al Massira", "Moulay Youssef", "Zerktouni", "Allal Ben Abdellah",
                "Abdelmoumen", "Ibn Sina", "Al Qods", "20 Août", "de Palestine", "Omar Ibn Al Khattab", "de l'Atlas",
                "Ibn Batouta", "Al Andalous", "Moulay Ismail", "Mohammed VI", "Al Mouqawama", "Oued Fès",
                "Les FAR", "de la Liberté", "Al Qaraouiyine", "Ibn Tofail", "Mohammed Diouri", "Ibn Rochd",
                "Moulay Rachid", "Al Hansali", "de Fès", "des Orangers", "Imam Malik"]
RESIDENCES = ["Al Wifaq", "Yasmine", "Les Jardins", "Al Amal", "Les Palmiers", "Nakhil", "Rawda", "Al Manar",
              "Les Oliviers", "Majorelle", "Lotus", "Al Najah"]
EMAIL_DOMAINS = ["gmail.com", "gmail.com", "gmail.com", "hotmail.com", "hotmail.fr", "yahoo.fr", "yahoo.com",
                 "outlook.com", "menara.ma", "iam.ma"]
CARRIERS = [("Amana", "AM", 30), ("Barid Al-Maghrib", "CP", 15), ("Aramex", "AX", 15), ("CTM Messagerie", "CT", 10),
            ("Cathedis", "CD", 10), ("Chrono Diali", "CH", 20)]
CARRIER_CW = list(accumulate(c[2] for c in CARRIERS))
TEST_PANS = ["4111111111111111", "4012888888881881", "4242424242424242", "5555555555554444",
             "5105105105105100", "378282246310005", "6011111111111117", "3530111333300000"]
SUPPLIERS = ["Atlas Distribution", "Maroc Import", "Dar Souk", "Casa Grossiste", "Nord Logistique", "Souss Trading",
             "TechMaroc", "Fès Artisans Coop", "Sahara Négoce", "Rif Commerce", "Marrakech Wholesale", "Chaouia Agro"]
COLORS = ["noir", "blanc", "bleu", "rouge", "vert", "gris", "beige", "marron", "doré", "argent"]
OCCASIONS = ["Ramadan", "Aïd Al Fitr", "Aïd Al Adha", "Soldes d'été", "Soldes d'hiver", "Black Friday",
             "Rentrée scolaire", "Fête du Trône", "Marche Verte", "Nouvel An", "Bienvenue", "Fête des mères"]
IND_PREFIX = ["MERHBA", "SAHA", "BIENVENUE", "FIDELE", "MAROC", "ATLAS", "BARAKA", "HAYAT"]

# category, (items), (brands), (min price, max price), suffixes, is_food
CATEGORIES = [
    ("electronique", ["Smartphone", "Écouteurs sans fil", "Chargeur rapide", "Tablette", "Montre connectée",
                      "Enceinte Bluetooth", "Télévision LED", "Souris sans fil", "Clavier", "Powerbank",
                      "Ordinateur portable", "Casque audio"],
     ["Samsung", "Xiaomi", "Huawei", "Oppo", "Realme", "Apple", "Lenovo", "HP", "Logitech", "Anker", "Infinix"],
     (80, 14000), ["64 Go", "128 Go", "256 Go", "Pro", "Lite", "Plus", "2025", "2026", "Max"], False, 28),
    ("mode", ["Djellaba homme", "Caftan femme", "Jean slim", "T-shirt coton", "Baskets", "Babouches cuir",
              "Gandoura", "Robe d'été", "Veste", "Foulard", "Sac à main", "Chaussures de ville"],
     ["Nike", "Adidas", "Puma", "Lacoste", "Zara Home", "Defacto", "LC Waikiki", "Atlas Mode", "Dar Caftan",
      "Fès Cuir", "Maroc Style"],
     (49, 2500), ["S", "M", "L", "XL", "Classique", "Premium", "Été", "Hiver"], False, 22),
    ("maison", ["Tajine en terre cuite", "Théière marocaine", "Service à thé", "Tapis berbère", "Couscoussier",
                "Lampe artisanale", "Plateau en cuivre", "Coussin brodé", "Set de verres à thé", "Miroir sculpté",
                "Cocotte-minute", "Plaid"],
     ["Dar Al Maghrib", "Atlas Déco", "Maroc Artisan", "Tefal", "Moulinex", "Ikea", "Fès Poterie", "Safi Céramique"],
     (35, 6000), ["Petit modèle", "Grand modèle", "Beni Ouarain", "Zellige", "Traditionnel", "Moderne"], False, 18),
    ("beaute", ["Huile d'argan cosmétique", "Savon noir beldi", "Ghassoul", "Eau de rose", "Henné naturel",
                "Crème hydratante", "Parfum", "Shampoing", "Masque cheveux", "Rouge à lèvres"],
     ["Dar Al Argan", "Cosmetics Souss", "Nivea", "L'Oréal", "Garnier", "Maroc Beauté", "Atlas Nature"],
     (20, 1200), ["50 ml", "100 ml", "250 ml", "Bio", "Premium"], False, 10),
    ("alimentation", ["Huile d'argan alimentaire", "Amlou", "Miel d'oranger", "Dattes Medjool", "Thé vert menthe",
                      "Épices Ras el Hanout", "Olives de Meknès", "Safran de Taliouine", "Huile d'olive",
                      "Couscous", "Harissa", "Sellou"],
     ["Dar Al Argan", "Coopérative Taliouine", "Atlas Gold", "Oued Souss", "Terroir du Maroc", "Chaouia Bio"],
     (15, 900), ["250 g", "500 g", "1 kg", "1 L", "500 ml", "Bio"], True, 12),
    ("sport", ["Ballon de football", "Maillot de sport", "Tapis de yoga", "Haltères", "Raquette", "Vélo",
               "Sac de sport", "Gourde", "Chaussures running", "Short de sport"],
     ["Nike", "Adidas", "Puma", "Decathlon", "Kipsta", "Atlas Sport"],
     (30, 5000), ["Pro", "Junior", "Adulte", "Edition 2026"], False, 6),
    ("artisanat", ["Tapis Boucherouite", "Poterie de Safi", "Lanterne en fer forgé", "Babouches brodées",
                   "Panier en osier", "Coffret en bois de thuya", "Plateau en cuivre martelé", "Couverture Rifaine"],
     ["Coopérative Féminine", "Atelier Fès", "Maroc Artisan", "Dar Al Hirafa", "Essaouira Thuya"],
     (40, 8000), ["Fait main", "Grand", "Petit", "Collection 2026"], False, 4),
]
CAT_CW = list(accumulate(c[6] for c in CATEGORIES))

B64 = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
ALNUM = string.ascii_letters + string.digits
CIN_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return "".join(ch for ch in s.lower() if ch.isalnum())


# ----------------------------------------------------------------------------
# Output helpers
# ----------------------------------------------------------------------------
class Out:
    """Streams documents to disk as a JSON array or as NDJSON."""

    def __init__(self, path, ndjson):
        self.f = open(path, "w", encoding="utf-8", newline="\n", buffering=1 << 20)
        self.nd = ndjson
        self.first = True
        self.count = 0
        self.path = path

    def write(self, doc):
        s = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if self.nd:
            self.f.write(s + "\n")
        else:
            self.f.write(("[\n" if self.first else ",\n") + s)
            self.first = False
        self.count += 1

    def close(self):
        if not self.nd:
            self.f.write("[]\n" if self.first else "\n]\n")
        self.f.close()


class GroundTruth:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8", newline="\n", buffering=1 << 20)
        self.n = 0
        self.by_issue = {}

    def mark(self, collection, doc_id, field, issue):
        self.f.write(json.dumps({"collection": collection, "id": doc_id, "field": field, "issue": issue},
                                ensure_ascii=False, separators=(",", ":")) + "\n")
        self.n += 1
        key = f"{collection}.{issue}"
        self.by_issue[key] = self.by_issue.get(key, 0) + 1

    def close(self):
        self.f.close()


def progress(label, i, n, t0):
    if i % 100000 == 0 and i:
        el = time.time() - t0
        print(f"  {label}: {i:,}/{n:,}  ({el:.0f}s)", flush=True)


# ----------------------------------------------------------------------------
# Generators
# ----------------------------------------------------------------------------
def make_address(rng, city_idx=None):
    if city_idx is None:
        city_idx = rng.choices(range(len(CITIES)), cum_weights=CITY_CW)[0]
    name, region, zbase, fee, _ = CITIES[city_idx]
    addr = {
        "street": f"{rng.randint(1, 250)} {rng.choice(STREET_TYPES)} {rng.choice(STREET_NAMES)}",
        "city": name,
        "zip": str(zbase + rng.randint(0, 99)),
        "region": region,
        "country": "MA",
    }
    if rng.random() < 0.25:
        addr["complement"] = f"Résidence {rng.choice(RESIDENCES)}, Appt {rng.randint(1, 60)}"
    return addr, city_idx


def gen_customers(n, rng, out, gt, rate):
    custs = []              # (customer_id, address dict, city index)
    used = set()
    t0 = time.time()
    for i in range(1, n + 1):
        cid = f"C{i:06d}"
        male = rng.random() < 0.5
        fn = rng.choice(FIRST_M if male else FIRST_F)
        ln = rng.choice(LAST)
        addr, cidx = make_address(rng)
        base = f"{slug(fn)}.{slug(ln)}"
        if rng.random() < 0.6:
            base += str(rng.randint(1, 99))
        email = f"{base}@{rng.choice(EMAIL_DOMAINS)}"
        if email in used:
            email = f"{base}{i}@{rng.choice(EMAIL_DOMAINS)}"
        used.add(email)
        phone = "+212" + rng.choice("6667") + "".join(rng.choices(string.digits, k=8))
        doc = {
            "customer_id": cid, "first_name": fn, "last_name": ln, "gender": "M" if male else "F",
            "email": email, "phone": phone,
            "password": "$2b$12$" + "".join(rng.choices(B64, k=53)),
            "address": addr,
            "loyalty_points": min(5000, int(rng.expovariate(1 / 150))),
            "created_at": iso(rng.randint(CUST_START, CUST_END)),
        }
        if rng.random() < 0.30:   # CIN (national ID card number) stored by some shops
            doc["cin"] = rng.choice(CIN_LETTERS) + (rng.choice(CIN_LETTERS) if rng.random() < 0.5 else "") + \
                         "".join(rng.choices(string.digits, k=6 if rng.random() < 0.5 else 5))
        if rng.random() < rate:
            kind = rng.choice(["plaintext_password", "md5_password", "sha1_password", "null_email",
                               "invalid_phone", "negative_loyalty", "missing_street", "invalid_email"])
            if kind == "plaintext_password":
                doc["password"] = rng.choice(["Azerty123!", "motdepasse", "casablanca2025", "Maroc@2024", "123456",
                                              "Marrakech10"]) + str(rng.randint(0, 99))
                gt.mark("customers", cid, "password", "plaintext_password")
            elif kind == "md5_password":
                doc["password"] = "".join(rng.choices("0123456789abcdef", k=32))
                gt.mark("customers", cid, "password", "weak_hash_md5")
            elif kind == "sha1_password":
                doc["password"] = "".join(rng.choices("0123456789abcdef", k=40))
                gt.mark("customers", cid, "password", "weak_hash_sha1")
            elif kind == "null_email":
                doc["email"] = None
                gt.mark("customers", cid, "email", "null_value")
            elif kind == "invalid_phone":
                doc["phone"] = rng.choice(["0600-00", "+212 6", "06XX", "12345"])
                gt.mark("customers", cid, "phone", "invalid_format")
            elif kind == "negative_loyalty":
                doc["loyalty_points"] = -rng.randint(1, 100)
                gt.mark("customers", cid, "loyalty_points", "negative_value")
            elif kind == "missing_street":
                del doc["address"]["street"]
                gt.mark("customers", cid, "address.street", "missing_field")
            else:
                doc["email"] = doc["email"].replace("@", "")
                gt.mark("customers", cid, "email", "invalid_format")
        out.write(doc)
        custs.append((cid, addr, cidx))
        progress("customers", i, n, t0)
    return custs


def gen_products(n, rng, out, gt, rate):
    prices = []
    pw = [c[6] for c in CATEGORIES]
    for i in range(1, n + 1):
        pid = f"P{i:05d}"
        cat = rng.choices(CATEGORIES, cum_weights=CAT_CW)[0]
        cname, items, brands, (pmin, pmax), suffixes, food, _ = cat
        brand = rng.choice(brands)
        name = f"{rng.choice(items)} {brand} {rng.choice(suffixes)}"
        raw = pmin + (pmax - pmin) * (rng.random() ** 1.8)     # skew toward cheaper items
        base = max(10, int(raw / 10) * 10)
        price = float(base) - 0.10 if rng.random() < 0.5 and base > 10 else float(base)
        price = round(price, 2)
        prices.append(price)
        doc = {"product_id": pid, "name": name, "brand": brand, "category": cname, "currency": "MAD",
               "stock": int(rng.expovariate(1 / 80)) + rng.choice([0, 5, 10])}
        v = rng.random()
        if v < 0.70:      # current variant A
            doc["price"] = price
            doc["supplier"] = rng.choice(SUPPLIERS)
            doc["specifications"] = ({"weight_g": rng.choice([250, 500, 1000]),
                                      "origin": rng.choice(["Souss", "Fès", "Tafilalet", "Essaouira", "Rif"])}
                                     if food else {"color": rng.choice(COLORS),
                                                   "warranty_months": rng.choice([0, 6, 12, 24])})
        elif v < 0.90:    # current variant B
            doc["price"] = price
            doc["supplier"] = rng.choice(SUPPLIERS)
            doc["weight_kg"] = round(rng.uniform(0.1, 12), 2)
            doc["dimensions"] = {"l": rng.randint(5, 80), "w": rng.randint(5, 60), "h": rng.randint(2, 50)}
            doc["tags"] = rng.sample(["promo", "nouveau", "best-seller", "made-in-morocco", "bio", "eco", "cadeau"],
                                     k=rng.randint(1, 3))
        else:             # legacy variant C (drives schema-drift experiments)
            doc["unit_price"] = price
            doc["supplied_by"] = rng.choice(SUPPLIERS)
            doc["properties"] = {"color": rng.choice(COLORS), "weight_kg": round(rng.uniform(0.1, 12), 2)}
        if rng.random() < rate:
            kind = rng.choice(["price_as_string", "negative_price", "negative_stock", "missing_brand"])
            key = "unit_price" if "unit_price" in doc else "price"
            if kind == "price_as_string":
                doc[key] = str(doc[key])
                gt.mark("products", pid, key, "mixed_type")
            elif kind == "negative_price":
                doc[key] = -abs(doc[key])
                gt.mark("products", pid, key, "negative_value")
            elif kind == "negative_stock":
                doc["stock"] = -rng.randint(1, 20)
                gt.mark("products", pid, "stock", "negative_value")
            else:
                del doc["brand"]
                gt.mark("products", pid, "brand", "missing_field")
        out.write(doc)
    return prices


def gen_promos(n_total, n_public, custs, rng, out, gt, rate):
    public, individual = [], []     # tuples used later by the orders generator
    n_ind = n_total - n_public
    for i in range(1, n_public + 1):
        pid = f"PUB-{i:04d}"
        launch = rng.randint(PROMO_LAUNCH_START, PROMO_LAUNCH_END)
        expiry = launch + rng.randint(7, 60) * DAY
        r = rng.choice([5, 10, 10, 15, 15, 20, 25, 30])
        label = f"{rng.choice(OCCASIONS)} {dstr(launch)[:4]}"
        out.write({"promo_id": pid, "type": "public", "label": label, "discount_rate": r,
                   "launch_date": dstr(launch), "expiry_date": dstr(expiry)})
        public.append((pid, launch, expiry, r))
    for i in range(1, n_ind + 1):
        pid = f"IND-{i:05d}"
        cust = rng.randrange(len(custs))
        launch = rng.randint(PROMO_LAUNCH_START, PROMO_LAUNCH_END)
        expiry = launch + rng.randint(14, 120) * DAY
        code = f"{rng.choice(IND_PREFIX)}{i:05d}"
        doc = {"promo_id": pid, "type": "individual", "code": code, "customer_id": custs[cust][0]}
        if rng.random() < 0.6:
            r = rng.choice([5, 10, 10, 15, 20])
            doc["discount_rate"] = r
            amount = None
        else:
            r = None
            amount = float(rng.choice([20, 30, 50, 50, 100, 150, 200]))
            doc["discount_amount"] = amount
            doc["currency"] = "MAD"
        doc["launch_date"] = dstr(launch)
        doc["expiry_date"] = dstr(expiry)
        if rng.random() < rate:       # expiry before launch
            doc["expiry_date"] = dstr(launch - rng.randint(1, 30) * DAY)
            gt.mark("promo", pid, "expiry_date", "expiry_before_launch")
        out.write(doc)
        individual.append((pid, code, cust, launch, expiry, r, amount))
    return public, individual


def luhn_free_test_pan(rng):
    return rng.choice(TEST_PANS)


def gen_orders_payments_shipping(args, rng, custs, prices, public, individual,
                                 o_out, p_out, s_out, gt, rate):
    N, NP, NS = args.orders, args.payments, args.shipping
    n_prod = len(prices)

    # exact counts: which orders have a payment, and which of those are shipped
    flags = bytearray(N)
    pay_idx = rng.sample(range(N), NP)
    for i in pay_idx:
        flags[i] = 1
    for i in rng.sample(pay_idx, NS):
        flags[i] = 2
    del pay_idx

    ind_order = list(range(len(individual)))
    rng.shuffle(ind_order)
    ind_ptr = 0
    pay_n = ship_n = 0
    qty_cw = [70, 90, 97, 100]
    items_cw = [45, 75, 90, 97, 100]
    t0 = time.time()

    for i in range(N):
        oid = f"O-{i + 1:07d}"
        flag = flags[i]

        # ---- promo choice ------------------------------------------------
        promo = None
        cust_idx = None
        if public or individual:
            if rng.random() < args.promo_rate:
                if ind_ptr < len(ind_order) and (not public or rng.random() < args.individual_share):
                    pi = individual[ind_order[ind_ptr]]
                    ind_ptr += 1
                    promo = ("individual", pi[0], pi[1], pi[3], pi[4], pi[5], pi[6])
                    cust_idx = pi[2]
                elif public:
                    pu = public[int(len(public) * rng.random() ** 1.3)]
                    promo = ("public", pu[0], None, pu[1], pu[2], pu[3], None)

        # ---- date ----------------------------------------------------------
        hi_cap = NOW - 5 * DAY if flag == 2 else NOW - 3600
        lo, hi = ORD_START, hi_cap
        if promo:
            lo, hi = max(lo, promo[3]), min(hi, promo[4])
            if lo > hi:               # safety net (should not happen)
                promo, lo, hi = None, ORD_START, hi_cap
        ots = rng.randint(lo, hi)
        if cust_idx is None:
            cust_idx = rng.randrange(len(custs))
        cid, caddr, ccity = custs[cust_idx]

        # ---- items -----------------------------------------------------------
        k = rng.choices((1, 2, 3, 4, 5), cum_weights=items_cw)[0]
        picked = {int(n_prod * rng.random() ** 1.6) for _ in range(k)}
        items, subtotal = [], 0.0
        for pidx in picked:
            qty = rng.choices((1, 2, 3, 4), cum_weights=qty_cw)[0]
            up = prices[pidx]
            items.append({"product_id": f"P{pidx + 1:05d}", "quantity": qty, "unit_price": up})
            subtotal += qty * up
        subtotal = round(subtotal, 2)

        discount = 0.0
        if promo:
            if promo[5] is not None:
                discount = round(subtotal * promo[5] / 100.0, 2)
            else:
                discount = min(promo[6], subtotal)
        fee = 0.0 if subtotal >= 500 else float(CITIES[ccity][3])
        total = round(subtotal - discount + fee, 2)

        order = {"order_id": oid, "customer_id": cid, "order_date": iso(ots), "items": items,
                 "subtotal": subtotal}
        if promo:
            p = {"promo_id": promo[1], "type": promo[0], "discount": discount}
            if promo[2]:
                p["code"] = promo[2]
            order["promo"] = p
        order["shipping_fee"] = fee
        order["total"] = total
        order["currency"] = "MAD"

        # ---- shipping / payment / status -----------------------------------
        ship_doc = pay_doc = None
        delivered = False
        if flag == 2:
            ship_n += 1
            carrier, cprefix, _ = CARRIERS[rng.choices(range(len(CARRIERS)), cum_weights=CARRIER_CW)[0]]
            sts = ots + rng.randint(8 * 3600, 3 * DAY)
            extra = 2 if CITIES[ccity][3] >= 60 else 0
            dts = sts + (rng.randint(1, 5) + extra) * DAY + rng.randint(0, 40000)
            delivered = dts <= NOW
            if rng.random() < 0.90:
                saddr = caddr
            else:
                saddr, _ = make_address(rng)
            sid = f"SHP-{ship_n:07d}"
            ship_doc = {
                "shipping_id": sid, "order_id": oid, "carrier": carrier,
                "tracking_number": cprefix + "".join(rng.choices(string.digits, k=9)) + "MA",
                "address": saddr, "status": "delivered" if delivered else "in_transit",
                "shipped_date": dstr(sts), "delivered_date": dstr(dts) if delivered else None,
            }
            order["status"] = "delivered" if delivered else "shipped"
            if rng.random() < rate:
                kind = rng.choice(["delivered_without_date", "missing_tracking", "delivered_before_shipped"])
                if kind == "delivered_without_date" and delivered:
                    ship_doc["delivered_date"] = None
                    gt.mark("shipping", sid, "delivered_date", "delivered_without_date")
                elif kind == "delivered_before_shipped" and delivered:
                    ship_doc["delivered_date"] = dstr(sts - 2 * DAY)
                    gt.mark("shipping", sid, "delivered_date", "date_before_shipped")
                else:
                    ship_doc["tracking_number"] = None
                    gt.mark("shipping", sid, "tracking_number", "null_value")

        if flag >= 1:
            pay_n += 1
            pid = f"PAY-{pay_n:07d}"
            status = "success"
            if flag == 1:
                r = rng.random()
                status = "success" if r < 0.94 else ("failed" if r < 0.97 else "refunded")
                order["status"] = {"success": "paid", "failed": "payment_failed", "refunded": "refunded"}[status]
            if flag == 2 and delivered and rng.random() < 0.30:
                method, pdate = "cash_on_delivery", dts + rng.randint(0, 3600)
            else:
                method = rng.choices(("card", "mobile_wallet", "bank_transfer"), cum_weights=(70, 85, 100))[0]
                pdate = ots + rng.randint(30, 900)
            pay_doc = {"payment_id": pid, "order_id": oid, "date": iso(pdate), "method": method,
                       "amount": total, "currency": "MAD", "status": status}
            if method == "card":
                pay_doc["gateway"] = "CMI" if rng.random() < 0.7 else "Payzone"
                pay_doc["card_number"] = luhn_free_test_pan(rng)
                yy = int(iso(pdate)[2:4]) + rng.randint(1, 4)
                pay_doc["card_expiry"] = f"{rng.randint(1, 12):02d}/{yy:02d}"
                if rng.random() < 0.12:
                    kname = rng.choice(["gateway_api_key", "api_key", "secret_key"])
                    pay_doc[kname] = rng.choice(["sk_test_", "whsec_", "pk_test_"]) + "".join(rng.choices(ALNUM, k=24))
            elif method == "mobile_wallet":
                pay_doc["wallet"] = rng.choice(["Orange Money", "inwi money", "M-Wallet", "CIH Pay"])
            elif method == "bank_transfer":
                pay_doc["rib"] = "".join(rng.choices(string.digits, k=24))
            if rng.random() < rate:
                opts = ["amount_mismatch"] + (["cvv_stored", "expired_card"] if method == "card" else [])
                kind = rng.choice(opts)
                if kind == "amount_mismatch":
                    pay_doc["amount"] = round(total * rng.uniform(0.6, 1.5), 2)
                    gt.mark("payments", pid, "amount", "amount_differs_from_order_total")
                elif kind == "cvv_stored":
                    pay_doc["cvv"] = f"{rng.randint(0, 999):03d}"
                    gt.mark("payments", pid, "cvv", "cvv_stored_pci")
                else:
                    pay_doc["card_expiry"] = f"{rng.randint(1, 12):02d}/{int(iso(pdate)[2:4]) - rng.randint(1, 3):02d}"
                    gt.mark("payments", pid, "card_expiry", "expired_card")
        else:
            age_days = (NOW - ots) / DAY
            if age_days < 3:
                order["status"] = "pending"
            else:
                order["status"] = "cancelled" if rng.random() < 0.75 else "payment_failed"

        # ---- order anomalies (applied after payment so payment keeps true total)
        if rng.random() < rate:
            kind = rng.choice(["total_as_string", "total_mismatch", "orphan_customer", "negative_quantity"])
            if kind == "total_as_string":
                order["total"] = str(total)
                gt.mark("orders", oid, "total", "mixed_type")
            elif kind == "total_mismatch":
                order["total"] = round(total * rng.uniform(0.7, 1.4) + 1, 2)
                gt.mark("orders", oid, "total", "total_differs_from_items")
            elif kind == "orphan_customer":
                order["customer_id"] = f"C{rng.randint(900000, 999999)}"
                gt.mark("orders", oid, "customer_id", "orphan_reference")
            else:
                order["items"][0]["quantity"] = -abs(order["items"][0]["quantity"])
                gt.mark("orders", oid, "items.quantity", "negative_value")

        o_out.write(order)
        if pay_doc:
            p_out.write(pay_doc)
        if ship_doc:
            s_out.write(ship_doc)
        progress("orders", i + 1, N, t0)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Moroccan e-commerce dataset generator")
    ap.add_argument("--out", default="dataset_morocco", help="output folder")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply all collection sizes (e.g. 0.01)")
    ap.add_argument("--format", choices=["json", "ndjson"], default="json")
    ap.add_argument("--anomaly-rate", type=float, default=0.02, help="share of documents with an injected anomaly")
    ap.add_argument("--customers", type=int, default=300_000)
    ap.add_argument("--products", type=int, default=8_000)
    ap.add_argument("--orders", type=int, default=2_000_000)
    ap.add_argument("--payments", type=int, default=1_800_000)
    ap.add_argument("--shipping", type=int, default=1_700_000)
    ap.add_argument("--promos", type=int, default=20_000)
    ap.add_argument("--public-promos", type=int, default=1_000)
    ap.add_argument("--promo-rate", type=float, default=0.12, help="share of orders using a promo")
    ap.add_argument("--individual-share", type=float, default=0.09, help="share of promo orders using an individual promo")
    args = ap.parse_args()

    for name in ("customers", "products", "orders", "payments", "shipping", "promos", "public_promos"):
        setattr(args, name, max(1, round(getattr(args, name) * args.scale)))
    if args.public_promos > args.promos:
        args.public_promos = args.promos
    if not (args.shipping <= args.payments <= args.orders):
        sys.exit("Sizes must satisfy shipping <= payments <= orders")

    os.makedirs(args.out, exist_ok=True)
    nd = args.format == "ndjson"
    ext = "ndjson" if nd else "json"
    rng = random.Random(args.seed)
    rate = args.anomaly_rate
    t_start = time.time()
    print(f"Generating into '{args.out}' (seed={args.seed}, scale={args.scale}, format={args.format})")

    gt = GroundTruth(os.path.join(args.out, "ground_truth.ndjson"))
    outs = {k: Out(os.path.join(args.out, f"{k}.{ext}"), nd)
            for k in ("customers", "products", "promos", "orders", "payments", "shipping")}

    print("Customers...")
    custs = gen_customers(args.customers, rng, outs["customers"], gt, rate)
    print("Products...")
    prices = gen_products(args.products, rng, outs["products"], gt, rate)
    print("Promos...")
    public, individual = gen_promos(args.promos, args.public_promos, custs, rng, outs["promos"], gt, rate)
    print("Orders, payments, shipping...")
    gen_orders_payments_shipping(args, rng, custs, prices, public, individual,
                                 outs["orders"], outs["payments"], outs["shipping"], gt, rate)

    for o in outs.values():
        o.close()
    gt.close()

    manifest = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": args.seed, "scale": args.scale, "format": args.format, "anomaly_rate": rate,
        "dataset_reference_date": dstr(NOW), "currency": "MAD", "country": "MA",
        "counts": {k: o.count for k, o in outs.items()},
        "public_promos": args.public_promos, "individual_promos": args.promos - args.public_promos,
        "injected_anomalies_total": gt.n, "injected_anomalies_by_type": gt.by_issue,
        "baseline_sensitive_fields_by_design": {
            "customers": ["email", "phone", "password (bcrypt-format, fake)", "cin (30% of customers)", "address"],
            "payments": ["card_number (public test PANs, 70% of card payments)", "card_expiry",
                         "gateway_api_key / api_key / secret_key (12% of card payments, fake)", "rib (bank transfers, fake)"],
        },
        "notes": ["All personal data, keys, RIBs and CINs are fake; card numbers are public payment-gateway test PANs.",
                  "Bcrypt hashes are random strings with a valid bcrypt format (not real hashes).",
                  "Dates are ISO-8601 strings; all promo orders fall inside the promo validity window.",
                  "ground_truth.ndjson lists only injected anomalies, not the by-design sensitive fields above."],
    }
    with open(os.path.join(args.out, "dataset_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("\nDone in %.0f s" % (time.time() - t_start))
    for k, o in outs.items():
        print(f"  {k:10s} {o.count:>10,} docs  {os.path.getsize(o.path) / 1e6:8.1f} MB")
    print(f"  injected anomalies: {gt.n:,} (see ground_truth.ndjson)")


if __name__ == "__main__":
    main()