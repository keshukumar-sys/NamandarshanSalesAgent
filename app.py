import streamlit as st
import uuid
import datetime
import re
import time
from memory import save_memory


WEBSITE_SERVICES = {
    "uttarakhand": [
        "Badrinath",
        "Kedarnath",
        "Gangotri",
        "Yamunotri"
    ],

    "uttar pradesh": [
        "Ayodhya",
        "Kashi Vishwanath",
        "Prem Mandir",
        "Banke Bihari"
    ],

    "maharashtra": [
        "Shirdi Sai Baba",
        "Trimbakeshwar",
        "Siddhivinayak"
    ],

    "gujarat": [
        "Somnath"
    ],

    "rajasthan": [
        "Khatu Shyam Ji"
    ]
}
# ---------------------------------------------------
# PAGE CONFIG
# ---------------------------------------------------
st.set_page_config(
    page_title="Naman Darshan AI",
    page_icon="🙏",
    layout="wide"
)

# ---------------------------------------------------
# USER SESSION
# ---------------------------------------------------
if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())
if "booking_data" not in st.session_state:
    st.session_state.booking_data = {}
if "pending_booking" not in st.session_state:
    st.session_state.pending_booking = {}
if "user_lang" not in st.session_state:
    st.session_state.user_lang = None
if "submitted_val" not in st.session_state:
    st.session_state.submitted_val = None
# CHANGE 1 - Notebook
if "user_memory" not in st.session_state:
    st.session_state.user_memory = {
        "temple": "", "destination": "", "date": "",
        "departure_city": "", "people": "", "name": ""
    }
if "user_lang" not in st.session_state:
    st.session_state.user_lang = None
user_id = st.session_state.user_id
# ---------------------------------------------------
# HELPER
# ---------------------------------------------------
def fmt_time():
    now = datetime.datetime.now()
    return now.strftime("%I:%M %p").lstrip("0")
# ===================================================
# FINAL CODE - 
# ===================================================
def detect_language(text):
    """Detect the language of the current message, not the previous conversation."""
    raw = str(text or "").strip()
    low = raw.lower()
    if re.search(r"\bhinglish\b", low):
        return "hinglish"
    if re.search(r"\benglish\b", low):
        return "english"

    # Strong Hinglish/Hindi-in-Latin-script signals. Match whole words so that
    # English words containing fragments such as "hai" do not trigger Hinglish.
    hinglish_signals = {
        "kya", "kaise", "kaun", "kaunse", "konse", "mandir", "batao",
        "chahiye", "mujhe", "mera", "meri", "mere", "hai", "hain",
        "karna", "karni", "kar do", "karwa do", "banao", "bana",
        "bana do", "dikhao", "dijiye", "de dijiye", "kijiye",
        "mein", "aap", "aapka", "aapki", "iska", "iske",
        "kitna", "kab", "kahan", "ka", "ki", "ke", "aur", "kripya",
        "namaste", "namaskar", "pranam", "sampark", "chun", "chuniye"
    }
    tokens = set(re.findall(r"[a-z]+", low))
    has_hinglish = any(
        (signal in tokens) if " " not in signal else signal in low
        for signal in hinglish_signals
    )

    # Devanagari input should receive a Hinglish response (Latin script).
    if any("\u0900" <= ch <= "\u097f" for ch in raw):
        return "hinglish"
    return "hinglish" if has_hinglish else "english"



# One reusable Mongo connection for all catalogue and public-profile lookups.
_mongo_client = None
_mongo_db = None
_mongo_checked = False
_mongo_last_attempt = 0.0

def get_db():
    """Return the configured MongoDB database; connect lazily and reuse the client."""
    global _mongo_client, _mongo_db, _mongo_checked, _mongo_last_attempt
    if _mongo_db is not None:
        return _mongo_db
    if _mongo_checked and time.monotonic() - _mongo_last_attempt < 15:
        return None
    _mongo_checked = True
    _mongo_last_attempt = time.monotonic()
    try:
        from pymongo import MongoClient
        from config import MONGO_URI, DB_NAME
        if not MONGO_URI:
            print("[app] MONGO_URI is not configured.")
            return None
        _mongo_client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=4000,
            connectTimeoutMS=4000,
            socketTimeoutMS=8000,
            retryWrites=True,
        )
        _mongo_client.admin.command("ping")
        _mongo_db = _mongo_client[DB_NAME]
        print(f"[app] MongoDB connected (database: {DB_NAME}).")
        return _mongo_db
    except Exception as exc:
        _mongo_client = None
        _mongo_db = None
        print(f"[app] MongoDB connection unavailable: {type(exc).__name__}: {exc}")
        return None


def universal_hard_filter(user_input):
    """Returns: (found_flag, answer) - found_flag True/False"""
    text = user_input.lower()
    lang = detect_language(user_input)
    def en(a,b):
        return a if lang=="english" else b

    entity_map = {
        "puja":"pujas", "pujas":"pujas",
        "chadhava":"chadhavas", "chadava":"chadhavas",
        "prasad":"prasadams", "prasadam":"prasadams",
        "yatra":"Yatra_packages", "package":"Yatra_packages",
        "temple":"temples", "mandir":"temples",
        "darshan":"darshans", "aarti":"aartis",
    }
    target_coll = None
    for k,v in entity_map.items():
        if k in text:
            target_coll = v
            break
    if not target_coll:
        target_coll = "temples"

    stop_words = ["which","what","temple","temples","mandir","are","is","in","present","list","show","give","me","batao","dikhao","kaunse","konse","konsa","kaunsa","hai","hain","kya","ke","ki","ka","me","mein","mere","mera","meri","mujhe","kis","kidhar","kab","kaise","chahiye","wala","wali","puja","chadhava","prasad","prasadam","yatra","package","packages","price","detail","details"]
    words = [w for w in re.findall(r'[a-z]+', text) if w not in stop_words]
    if not words:
        return False, ""

    search_term = " ".join(words)
    db = get_db()
    if db is None:
        return False, ""

    try:
        if target_coll == "temples":
            results = list(db['temples'].find({"$or": [
                {"location": {"$regex": search_term, "$options": "i"}},
                {"state": {"$regex": search_term, "$options": "i"}},
                {"name": {"$regex": search_term, "$options": "i"}}]}))
        else:
            coll = db[target_coll]
            results = list(coll.find({"$or": [
                {"temple": {"$regex": search_term, "$options": "i"}},
                {"state": {"$regex": search_term, "$options": "i"}},
                {"name": {"$regex": search_term, "$options": "i"}},
                {"location": {"$regex": search_term, "$options": "i"}}]}))
    except:
        return False, ""

    if results:
        names = [r.get('name') or r.get('temple') or r.get('type') for r in results]
        names_str = ", ".join(names)
        if target_coll == "temples":
            ans = en(f"In {search_term.title()}, we have these temples in our service: {names_str}. Which one do you want to know about?",
                     f"{search_term.title()} me hamare paas ye mandir hai: {names_str}. Kis ke bare me janna hai?")
        elif target_coll == "pujas":
            ans = en(f"We have these pujas for {search_term.title()}: {names_str}. Which one do you want to book?",
                     f"{search_term.title()} ke liye hamare paas ye puja hai: {names_str}. Kaunsi book karni hai?")
        elif target_coll == "chadhavas":
            ans = en(f"We have these chadhava for {search_term.title()}: {names_str}. Which one do you want?",
                     f"{search_term.title()} ke liye ye chadhava hai: {names_str}. Kaunsa chahiye?")
        elif target_coll == "prasadams":
            ans = en(f"We have these prasadam for {search_term.title()}: {names_str}. Which one do you want?",
                     f"{search_term.title()} ke liye ye prasadam hai: {names_str}. Kaunsa chahiye?")
        elif target_coll == "Yatra_packages":
            ans = en(f"We have these yatra packages for {search_term.title()}: {names_str}. Which one do you want to know about?",
                     f"{search_term.title()} ke liye ye yatra packages hai: {names_str}. Kaunsa dekhna hai?")
        else:
            ans = en(f"We have for {search_term.title()}: {names_str}.", f"{search_term.title()} ke liye: {names_str}.")
        return True, ans

    # DB me nahi mila - yahan sorry mat bolna, aage LLM ko jane dena hai
    return False, search_term

def get_sorry_with_reference(search_term, lang):
    """Service na ho to Sorry + Call + Related Available Service - FINAL"""
    db = get_db()
    refs = []
    # search_term ko saaf karo - "temple list in uttarakhand" se "uttarakhand" nikalna hai
    clean = search_term.lower().replace("temple", "").replace("mandir", "").replace("list", "").replace("show", "").replace("dikhao", "").replace("batao", "").replace("in", " ").strip()
    # Extra words hatado
    for w in ["kaunse", "konse", "kitne", "kya", "hai", "hain", "me", "mein"]:
        clean = clean.replace(w, " ")
    clean = " ".join(clean.split())

    try:
        if db is not None and clean:
            # 1. Pehle RELATED dhoondho - same state / location / name wala
            related = list(db['temples'].find({"$or": [
                {"state": {"$regex": clean, "$options": "i"}},
                {"location": {"$regex": clean, "$options": "i"}},
                {"name": {"$regex": clean, "$options": "i"}}
            ]}).limit(3))
            refs = [t.get('name') for t in related if t.get('name')]

            # 2. Agar related kuch nahi mila to koi bhi 3 AVAILABLE service de do - man se nahi
            if not refs:
                any_temples = list(db['temples'].find({}).limit(3))
                refs = [t.get('name') for t in any_temples if t.get('name')]
    except:
        refs = []

    # DB me bhi kuch nahi hai to refs khali rakho - khota naam mat dalo
    refs_str = ", ".join(refs)

    # ===== LANGUAGE LOCK - User jaisi bhasha, waisi hi jawab =====
    if lang == "english":
        if refs_str:
            return f"Sorry, we currently don't provide this service in {clean.title()}. Our team will call you shortly and arrange it for you. Meanwhile, you can explore our available services: {refs_str}. Which one would you like to know about?"
        else:
            return f"Sorry, we currently don't provide this service in {clean.title()}. Our team will call you shortly and arrange it for you. Please share your number so we can help you better."
    else:
        # Hinglish - Hindi in English letters, NO Devanagari
        if refs_str:
            return f"Sorry, {clean.title()} me hum abhi ye service nahi dete hai. Hamari team aapko call par baat karke arrange kar degi. Tab tak aap hamari available services dekh sakte hai: {refs_str}. Kis ke bare me janna hai?"
        else:
            return f"Sorry, {clean.title()} me hum abhi ye service nahi dete hai. Hamari team aapko call par baat karke arrange kar degi. Aap apna number share kar dijiye, hum aapko help kar denge."

# --- OFFICIAL ONLY - Astrogyan by Naman Sharma ---
OFFICIAL_LINKS = {
    "website": "https://namandarshan.com",
    "astro": "https://namandarshan.com/astro-naman",
    "whatsapp": "https://wa.me/919311973199"
}
VEDIC_ASTRO = {
    "pandit": "Pt. Naman Sharma",
    "exp": "10+ Years, 1000+ Consultations, 4.8 Rating",
    "special": "Grah Shanti Puja, Satyanarayan Katha, Rudrabhishek, Navgraha Puja, Griha Pravesh, Marriage Rituals",
    "kundli": "Kundli - Birth date, time, place se Lagna, Moon Sign, Nakshatra",
}
# ==================================================
# DB SEARCH - ALL SERVICES
# ==================================================

def search_all_services(user_input):

    db = get_db()

    if db is None:
        return []

    collections = [
        "temple",
        "pujas",
        "prasadam",
        "chadhava",
        "darshan",
        "pandit",
        "packages"
    ]

    results = []

    for collection in collections:

        try:

            docs = list(
                db[collection].find({})
            )

            for doc in docs:

                text = str(doc).lower()

                if any(
                    word in text
                    for word in user_input.lower().split()
                ):

                    results.append(
                        {
                            "collection": collection,
                            "data": doc
                        }
                    )

        except:
            pass

    return results
# ==================================================
# DYNAMIC RESPONSE BUILDER
# ==================================================

def build_dynamic_response(
    user_input,
    lang
):

    results = search_all_services(
        user_input
    )

    if not results:
        return None

    item = results[0]

    doc = item["data"]

    collection = item["collection"]

    name = doc.get("name", "")

    if lang == "english":

        return f"""
✅ {collection.title()}

Name:
{name}

Here are the available service details.

Would you like booking assistance?
"""

    return f"""
✅ {collection.title()}

{name}

Yeh rahi service ki available jankari.

Booking karni hai?
"""

def get_intro(lang):
    if lang == "english":
        return """
🙏 Welcome to Naman Darshan

I can help you with:

• Darshan Booking
• Puja Booking
• Prasadam
• Chadhava
• Yatra Packages
• Astrology Consultation
• Kundali
• Pandit Booking

How may I help you today?
"""
    else:
        return """
🙏 Namaste

Main aapki madad kar sakta hu:

• Darshan Booking
• Puja Booking
• Prasadam
• Chadhava
• Yatra Package
• Astrology Consultation
• Kundali
• Pandit Booking

Batayiye aapko kis service ki jankari chahiye?
"""

def save_lead(db, collection, data):
    # Alag-alag DB - booking alag, kundali alag
    try:
        if db is not None:
            db[collection].insert_one(data)
            return True
    except:
        pass
    return False

def get_website_answer(user_input, lang):
          text = user_input.lower()
          for state, temples in WEBSITE_SERVICES.items():
              if state in text:
                  temple_list = ", ".join(temples)
                  if lang == "hinglish":
                      return f"{state.title()} me hum ye {len(temples)} darshan karwate hai: {temple_list}. Aapko kaha jana hai? Destination final kar dijiye."
                  else:
                      return f"In {state.title()} we offer {len(temples)} darshans: {temple_list}. Which one would you like to visit?"
          return None

def get_lang(text):
    low = text.lower().strip()

    # Hinglish tabhi jab Hinglish verb ho - "bana do / chahiye / kaise / batao"
    hindi_verbs = ["bana do", "banao", "bana", "chahiye", "kaise", "batao", "dikhao", "karni hai", "karna hai", "kar do", "kaha", "kab", "kitna", "mera", "mujhe", "namaste", "namaskar", "kya haal"]
    if any(w in low for w in hindi_verbs):
        return "hinglish"

    # English tabhi jab English structure ho - "for / online / please / create / book"
    english_markers = ["for", "online", "please", "create", "make", "book", "i want", "can you", "what", "how", "show", "give me", "need", "hello", "hi"]
    if any(w in low for w in english_markers):
        return "english"

    # Akela "puja / darshan" bola to Hinglish, "online darshan" bola to upar hi English pakad lega
    if low in ["puja", "darshan", "yatra", "kundali", "kundli"]:
        return "hinglish"

    return "english"

def extract_booking_details(pending_q):
    """Merge newly mentioned booking details into session data; never erase a known destination."""
    d = dict(st.session_state.get("booking_data") or {})
    text_low = str(pending_q or "").lower()

    m = re.search(r'(?<!\d)(\d{10})(?!\d)', str(pending_q))
    if m:
        d["phone"] = m.group(1)

    m = re.search(r'(\d+)\s*(?:log|people|persons?|adults?|members|travellers?|travelers?)', text_low)
    if m:
        d["people"] = m.group(1)

    m = re.search(r'(\d{1,2}\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?))', text_low)
    if m:
        d["date"] = m.group(1).strip()

    m = re.search(r'\b(?:from|starting from|departure city is|se)\s+([a-zA-Z ]{2,30}?)(?=\s+(?:to|for|on|date|with|and)\b|[,.;]|$)', text_low)
    if m:
        d["city"] = m.group(1).strip().title()

    cities = ["pune", "mumbai", "delhi", "nagpur", "nashik", "jaipur", "indore",
              "bhopal", "kolkata", "chennai", "bangalore", "bengaluru", "hyderabad"]
    for city in cities:
        if re.search(r"\b" + re.escape(city) + r"\b", text_low):
            d["city"] = city.title()
            break

    # Known destination aliases plus the actual temple names stored in MongoDB.
    destination_aliases = {
        "char dham": "Char Dham", "chardham": "Char Dham",
        "vaishno devi": "Vaishno Devi", "kashi": "Kashi Vishwanath",
        "rameshwaram": "Rameshwaram",
    }
    for alias, canonical in destination_aliases.items():
        if re.search(r"\b" + re.escape(alias) + r"\b", text_low):
            d["destination"] = canonical
            break

    known = [
        "gangotri", "yamunotri", "kedarnath", "badrinath", "uttarakhand",
        "uttar pradesh", "maharashtra", "gujarat", "rajasthan", "madhya pradesh",
        "tamil nadu", "west bengal", "odisha", "punjab", "kerala", "delhi",
        "assam", "himachal pradesh", "bihar", "andhra pradesh", "telangana",
        "karnataka", "jharkhand", "tirupati", "ayodhya", "vrindavan", "mathura",
        "ujjain", "somnath", "dwarka", "rameshwaram", "shirdi", "trimbakeshwar",
        "siddhivinayak", "grishneshwar", "bhimashankar", "omkareshwar",
        "meenakshi", "puri", "jagannath", "kamakhya", "khatu shyam",
        "naina devi", "golden temple", "pune", "mumbai", "nashik", "nagpur",
        "varanasi", "haridwar", "rishikesh", "madurai", "tirupati"
    ]
    for dest in known:
        if re.search(r"\b" + re.escape(dest) + r"\b", text_low):
            d["destination"] = dest.title()
            break

    # Discover any other exact temple name from the connected catalogue once per session.
    try:
        if "temple_name_catalog" not in st.session_state:
            db = get_db()
            catalog = []
            if db is not None:
                for collection_name in ("temples", "temple"):
                    try:
                        for doc in db[collection_name].find(
                            {}, {"name": 1, "templeName": 1, "_id": 0}
                        ).limit(1500):
                            name = doc.get("name") or doc.get("templeName")
                            if name:
                                catalog.append(str(name).strip())
                    except Exception:
                        continue
            st.session_state.temple_name_catalog = list(dict.fromkeys(catalog))
        for name in st.session_state.get("temple_name_catalog", []):
            if name and re.search(r"\b" + re.escape(name.lower()) + r"\b", text_low):
                d["destination"] = name
                break
    except Exception as exc:
        print(f"[app] Destination catalogue lookup skipped: {type(exc).__name__}")

    if d.get("destination"):
        d["temple"] = d["destination"]
    st.session_state.booking_data = d
    return d

# ===== 2. KUNDALI - FINAL ATTRACTIVE - Date/Time/Place se alag, Language se alag =====

# ==================================================
# ASTROLOGY / KUNDALI SALES FLOW (NO AUTO-GENERATION)
# ==================================================

ASTRO_OFFICIAL_LINK = "https://namandarshan.com/astro-naman"
SALES_WHATSAPP = "https://wa.me/919311973199"

def _get_collection_docs(db, names, limit=500):
    """Read from the first existing compatible Mongo collection name."""
    if db is None:
        return []
    for collection_name in names:
        try:
            collection = db[collection_name]
            docs = list(collection.find({}).limit(limit))
            if docs:
                return docs
        except Exception:
            continue
    return []

def get_public_astro_pandits(purpose=None, include_ritual=False):
    """Return approved public astrologer/Pandit profiles using a strict public-field allowlist."""
    db = get_db()
    docs = []
    public_projection = {
        "displayName": 1, "fullName": 1, "name": 1, "applyingFor": 1,
        "role": 1, "userType": 1, "profession": 1, "profileType": 1,
        "active": 1, "status": 1, "showOnWebsite": 1, "isVisible": 1,
        "areasOfExpertise": 1, "expertise": 1, "specialization": 1,
        "specializations": 1, "services": 1, "bio": 1,
        "experienceYears": 1, "consultationExperience": 1, "experience": 1,
        "languages": 1, "consultationModes": 1, "modes": 1,
        "chatFee": 1, "audioFee": 1, "videoFee": 1,
        "availabilityStatus": 1, "avatar": 1, "whatsappNumber": 1,
        "_id": 0,
    }
    if db is not None:
        for collection_name in ("pandits", "pandit", "astrologers"):
            try:
                docs.extend(list(db[collection_name].find({}, public_projection).limit(500)))
            except Exception:
                continue
    # Some deployments store public profiles in users; use only if dedicated
    # profile collections are empty, and fetch only approved public profile fields.
    if not docs and db is not None:
        try:
            docs = list(db["users"].find({}, public_projection).limit(500))
        except Exception:
            docs = []

    public_profiles = []
    for doc in docs:
        role = " ".join(str(doc.get(k, "")) for k in
                        ("applyingFor", "role", "userType", "profession", "profileType")).lower()
        expertise_value = (doc.get("areasOfExpertise") or doc.get("expertise") or
                           doc.get("specialization") or doc.get("specializations") or
                           doc.get("services") or [])
        if isinstance(expertise_value, dict):
            expertise_text = " ".join(str(v) for v in expertise_value.values())
        elif isinstance(expertise_value, (list, tuple, set)):
            expertise_text = " ".join(map(str, expertise_value))
        else:
            expertise_text = str(expertise_value)
        bio_text = str(doc.get("bio", ""))
        searchable = (role + " " + expertise_text + " " + bio_text).lower()

        is_astro = any(x in searchable for x in
                       ("astrolog", "jyotish", "kundli", "kundali", "horoscope"))
        is_ritual_pandit = any(x in searchable for x in
                               ("pandit", "priest", "purohit", "pujari", "vedic ritual",
                                "puja", "havan", "yagya", "yajna", "shanti"))
        if include_ritual:
            if not is_ritual_pandit:
                continue
        elif not is_astro:
            continue

        if doc.get("active") is False:
            continue
        status = str(doc.get("status", "approved")).strip().lower()
        if status not in ("approved", "active", "verified", "published"):
            continue
        if doc.get("showOnWebsite") is False or doc.get("isVisible") is False:
            continue

        public_profiles.append({
            "name": doc.get("displayName") or doc.get("fullName") or doc.get("name") or "Verified Pandit",
            "bio": doc.get("bio", ""),
            "expertise": expertise_value,
            "experience": doc.get("experienceYears") or doc.get("consultationExperience") or doc.get("experience") or "",
            "languages": doc.get("languages") or [],
            "modes": doc.get("consultationModes") or doc.get("modes") or [],
            "chat_fee": doc.get("chatFee"),
            "audio_fee": doc.get("audioFee"),
            "video_fee": doc.get("videoFee"),
            "availability": doc.get("availabilityStatus", ""),
            "avatar": doc.get("avatar", ""),
            "whatsapp": doc.get("whatsappNumber", ""),
        })

    # Remove duplicate public profiles while preserving order.
    unique = {}
    for profile in public_profiles:
        unique.setdefault(str(profile["name"]).strip().lower(), profile)
    public_profiles = list(unique.values())

    if purpose:
        purpose_low = purpose.lower()
        aliases = {
            "gruh shanti": ("gruh shanti", "grih shanti", "griha shanti", "grah shanti",
                            "graha shanti", "vastu shanti", "navgraha shanti"),
            "griha shanti": ("gruh shanti", "grih shanti", "griha shanti", "grah shanti",
                             "graha shanti", "vastu shanti", "navgraha shanti"),
        }
        needles = aliases.get(purpose_low, (purpose_low,))
        matched = []
        for profile in public_profiles:
            exp = profile.get("expertise") or ""
            if isinstance(exp, (list, tuple, set)):
                exp = " ".join(map(str, exp))
            haystack = (str(exp) + " " + str(profile.get("bio", ""))).lower()
            if any(term in haystack for term in needles):
                matched.append(profile)
        public_profiles = matched

    public_profiles.sort(key=lambda p: (
        str(p.get("availability", "")).lower() not in ("online", "available"),
        p["name"].lower()
    ))
    return public_profiles

def _format_astro_pandit_list(lang):
    profiles = get_public_astro_pandits()
    st.session_state.astro_pandit_options = profiles
    if not profiles:
        if lang == "english":
            return ("🙏 Yes, Naman Darshan offers Kundali preparation and astrology consultation "
                    "through experienced specialists. Please view our official astrology page "
                    f"or contact our team: {ASTRO_OFFICIAL_LINK}\nWhatsApp: {SALES_WHATSAPP}")
        return ("🙏 Haan, Naman Darshan par Kundali preparation aur astrology consultation ke liye "
                "experienced specialists available hain. Official page dekhiye ya hamari team se "
                f"sampark karein: {ASTRO_OFFICIAL_LINK}\nWhatsApp: {SALES_WHATSAPP}")

    lines = []
    for i, p in enumerate(profiles, 1):
        exp = f"{p['experience']} years experience" if p["experience"] else ""
        expertise = p["expertise"]
        if isinstance(expertise, list):
            expertise = ", ".join(str(x) for x in expertise)
        lang_values = p.get("languages") or []
        if not isinstance(lang_values, (list, tuple, set)):
            lang_values = [lang_values]
        mode_values = p.get("modes") or []
        if not isinstance(mode_values, (list, tuple, set)):
            mode_values = [mode_values]
        langs = ", ".join(str(x) for x in lang_values)
        modes = ", ".join(str(x) for x in mode_values)
        lines.append(f"{i}. {p['name']}")
        if exp:
            lines.append(f"   • Experience: {exp}")
        if expertise:
            lines.append(f"   • Specialization: {expertise}")
        if langs:
            lines.append(f"   • Languages: {langs}")
        if modes:
            lines.append(f"   • Consultation: {modes}")
        if p["availability"]:
            lines.append(f"   • Availability: {p['availability']}")
    if lang == "english":
        intro = ("🙏 Absolutely! Naman Darshan offers Kundali preparation and astrology consultation "
                 "with experienced Pandits and specialized astrology experts. They can guide you "
                 "personally through the process.\n\n"
                 "Available experts:")
        ending = ("\n\nPlease select a Pandit/astrologer by sending the number or name. "
                  "I will then share their profile and the official consultation link.")
    else:
        intro = ("🙏 Bilkul! Naman Darshan par Kundali banwane aur astrology consultation ki service available hai. "
                 "Hamare experienced Pandit ji aur astrology experts aapko personally guide karenge.\n\n"
                 "Available experts:")
        ending = ("\n\nKripya Pandit ji ko number ya naam se select kijiye. "
                  "Uske baad main unki profile aur official consultation link share karunga.")
    return intro + "\n" + "\n".join(lines) + ending


def _format_ritual_pandit_list(user_query, lang):
    """Show public Pandits whose listed expertise matches the requested ritual."""
    purpose = "gruh shanti" if any(term in user_query.lower() for term in
              ("gruh shanti", "grih shanti", "griha shanti", "grah shanti", "graha shanti", "गृह शांति", "ग्रह शांति")) else None
    matched = get_public_astro_pandits(purpose=purpose, include_ritual=True)
    all_profiles = matched
    exact_match = bool(matched)
    if purpose and not matched:
        all_profiles = get_public_astro_pandits(include_ritual=True)

    st.session_state.astro_pandit_options = all_profiles
    if not all_profiles:
        if lang == "english":
            return ("I couldn't verify a currently published Pandit profile for this request. "
                    f"Please contact our team so they can confirm the right expert: {SALES_WHATSAPP}")
        return ("Is request ke liye abhi koi published Pandit profile verify nahi ho payi. "
                f"Sahi expert confirm karne ke liye hamari team se sampark karein: {SALES_WHATSAPP}")

    lines = []
    for i, profile in enumerate(all_profiles, 1):
        exp = profile.get("experience") or "Not listed"
        expertise = profile.get("expertise") or "Specialization not listed"
        if isinstance(expertise, (list, tuple, set)):
            expertise = ", ".join(map(str, expertise))
        if isinstance(expertise, dict):
            expertise = ", ".join(f"{k}: {v}" for k, v in expertise.items())
        langs = profile.get("languages") or []
        if not isinstance(langs, (list, tuple, set)):
            langs = [langs]
        lines.append(f"{i}. {profile['name']}")
        lines.append(f"   • Experience: {exp}")
        lines.append(f"   • Specialization: {expertise}")
        if langs:
            lines.append(f"   • Languages: {', '.join(map(str, langs))}")
        if profile.get("availability"):
            lines.append(f"   • Availability: {profile['availability']}")

    if lang == "english":
        if purpose and exact_match:
            intro = "🙏 Here are the published Pandit profiles whose listed expertise matches Gruh/Griha Shanti:"
        elif purpose:
            intro = ("🙏 I couldn't find a profile explicitly listing Gruh/Griha Shanti. "
                     "Here are the currently published Pandit profiles; please confirm the ritual with the expert:")
        else:
            intro = "🙏 Here are the currently published Pandit profiles:"
        ending = ("\n\nSelect a Pandit by sending the number or name. "
                  "I'll share the selected public profile and official contact link.")
    else:
        if purpose and exact_match:
            intro = "🙏 Ye published Pandit profiles hain jinki listed specialization Gruh/Griha Shanti se match karti hai:"
        elif purpose:
            intro = ("🙏 Kisi profile mein Gruh/Griha Shanti explicitly listed nahi mili. "
                     "Neeche currently published Pandit profiles hain; ritual expert se confirm kar lijiye:")
        else:
            intro = "🙏 Ye currently published Pandit profiles available hain:"
        ending = ("\n\nPandit ji ko number ya naam se select kijiye. "
                  "Main selected profile aur official contact link share karunga.")
    return intro + "\n\n" + "\n".join(lines) + ending

def _format_selected_astro_pandit(profile, lang):
    expertise = profile.get("expertise", "")
    if isinstance(expertise, list):
        expertise = ", ".join(str(x) for x in expertise)
    language_values = profile.get("languages") or []
    if not isinstance(language_values, (list, tuple, set)):
        language_values = [language_values]
    mode_values = profile.get("modes") or []
    if not isinstance(mode_values, (list, tuple, set)):
        mode_values = [mode_values]
    languages = ", ".join(map(str, language_values)) or "Not specified"
    modes = ", ".join(map(str, mode_values)) or "Please confirm on official page"
    exp = profile.get("experience") or "Not specified"
    fees = []
    for label, key in [("Chat", "chat_fee"), ("Audio", "audio_fee"), ("Video", "video_fee")]:
        value = profile.get(key)
        if value is not None and value != "":
            fees.append(f"{label}: ₹{value}")
    fee_text = " | ".join(fees) if fees else "Please confirm current consultation fee on official page"
    expert_whatsapp = str(profile.get("whatsapp") or "").strip()
    whatsapp_line = f"Pandit WhatsApp: {expert_whatsapp}\n" if expert_whatsapp else ""
    if lang == "english":
        return (f"🙏 Selected Expert: {profile['name']}\n\n"
                f"About: {profile.get('bio') or 'Profile description not available.'}\n"
                f"Experience: {exp}\nSpecialization: {expertise or 'Please check official profile'}\n"
                f"Languages: {languages}\nConsultation modes: {modes}\nListed fees: {fee_text}\n\n"
                f"Official consultation link: {ASTRO_OFFICIAL_LINK}\n"
                f"{whatsapp_line}"
                f"Naman Darshan WhatsApp: {SALES_WHATSAPP}\n\n"
                "Please open the official link to contact the expert and confirm current availability and fees. "
                "If you would like our team to arrange a consultation, reply Book this expert and share your name, preferred date and mobile number.")
    return (f"🙏 Aapne select kiya: {profile['name']}\n\n"
            f"Parichay: {profile.get('bio') or 'Profile description available nahi hai.'}\n"
            f"Anubhav: {exp}\nSpecialization: {expertise or 'Official profile par dekhein'}\n"
            f"Bhasha: {languages}\nConsultation ke options: {modes}\nListed fees: {fee_text}\n\n"
            f"Official consultation link: {ASTRO_OFFICIAL_LINK}\n"
            f"{whatsapp_line}"
            f"Naman Darshan WhatsApp: {SALES_WHATSAPP}\n\n"
            "Expert se contact karne ke liye official link open kijiye aur current availability/fees confirm kar lijiye. "
            "Agar aap consultation arrange karwana chahte hain, Is expert ko book karna hai likhkar apna naam, preferred date aur mobile number bhejiye.")

def handle_astro_selection(user_input, lang):
    profiles = st.session_state.get("astro_pandit_options") or get_public_astro_pandits()
    low = user_input.lower().strip()
    match = re.search(r"\b(\d{1,2})\b", low)
    selected = None
    if match:
        idx = int(match.group(1)) - 1
        if 0 <= idx < len(profiles):
            selected = profiles[idx]
    if selected is None:
        for profile in profiles:
            if profile["name"].lower() in low or low in profile["name"].lower():
                selected = profile
                break
    if selected:
        st.session_state.selected_astro_pandit = selected["name"]
        st.session_state.pending_intent = ""
        return _format_selected_astro_pandit(selected, lang)
    if lang == "english":
        return "Please select an expert using the list number or the Pandit's name. For example, reply **1**."
    return "Kripya list mein se number ya Pandit ji ka naam bhejiye. Jaise **1** reply kijiye."

def get_astro_answer(pending_q, lang):
    """Sales handoff only. This function never calculates or generates a Kundali."""
    st.session_state.pending_intent = "astro_select"
    return _format_astro_pandit_list(lang)


# ==================================================
# DATABASE-FIRST SERVICE ANSWERS
# ==================================================

SERVICE_COLLECTIONS = {
    "temples": ["temples", "temple"],
    "pujas": ["pujas", "puja", "puja2"],
    "chadhavas": ["chadhavas", "chadhava"],
    "prasadams": ["prasadams", "prasadam"],
    "darshans": ["darshans", "darshan"],
    "aartis": ["aartis", "aarti"],
    "yatra": ["Yatra_packages", "yatra_packages", "yatraPackages", "yatra_packages_catalog"],
}

def _doc_title(doc):
    return str(doc.get("name") or doc.get("title") or doc.get("displayName") or doc.get("packageName") or doc.get("templeName") or "")

def _clean_text(value, max_chars=900):
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(_clean_text(x, 250) for x in value[:8])
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_clean_text(v, 180)}" for k, v in list(value.items())[:8])
    value = re.sub(r"<[^>]+>", " ", str(value))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:max_chars]

def _service_category(text):
    low = text.lower()
    if any(w in low for w in ["temple", "temples", "mandir"]):
        return "temples"
    if any(w in low for w in ["chadhava", "chadava", "offering"]):
        return "chadhavas"
    if any(w in low for w in ["prasad", "prasadam"]):
        return "prasadams"
    if any(w in low for w in ["puja", "pooja", "ritual", "abhishek", "havan"]):
        return "pujas"
    if any(w in low for w in ["aarti", "arti"]):
        return "aartis"
    if any(w in low for w in ["darshan"]):
        return "darshans"
    if any(w in low for w in ["yatra", "package", "tour", "pilgrimage"]):
        return "yatra"
    return None

def _is_list_request(text):
    low = text.lower()
    return (any(w in low for w in ["list", "all", "available", "show", "batao", "dikhao", "kaunse", "konse", "what do you have", "options"])
            or bool(re.search(r"\b(in|of)\s+[a-z]", low)))

def _is_order_record(doc):
    # packages.json currently contains order transactions (items/totalAmount/payment), not a Yatra catalogue.
    return any(k in doc for k in ["payment", "totalAmount"]) or (
        "items" in doc and not any(k in doc for k in ["packageName", "itinerary", "destination", "title"])
    )

def _format_service_doc(category, doc, lang):
    title = _doc_title(doc) or "Service"
    if lang == "english":
        labels = {
            "temples": "Temple", "pujas": "Puja", "chadhavas": "Chadhava",
            "prasadams": "Prasadam", "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra package"
        }
        parts = [f"🙏 {title}"]
        fields = [
            ("location", "Location"), ("address", "Address"), ("description", "Description"),
            ("about", "About"), ("longDescription", "Details"), ("benefits", "Benefits"),
            ("significance", "Significance"), ("samagri", "Samagri"), ("timing", "Timing"),
            ("duration", "Duration"), ("entryFee", "Entry fee"), ("templeTimings", "Temple timings"),
            ("connectivity", "How to reach"), ("features", "Features"), ("inclusions", "Inclusions"),
        ]
    else:
        labels = {
            "temples": "Mandir", "pujas": "Puja", "chadhavas": "Chadhava",
            "prasadams": "Prasadam", "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra package"
        }
        parts = [f"🙏 {title}"]
        fields = [
            ("location", "Location"), ("address", "Address"), ("description", "Jankari"),
            ("about", "Parichay"), ("longDescription", "Vistar se jankari"), ("benefits", "Labh"),
            ("significance", "Mahattva"), ("samagri", "Samagri"), ("timing", "Samay"),
            ("duration", "Duration"), ("entryFee", "Entry fee"), ("templeTimings", "Mandir timings"),
            ("connectivity", "Kaise pahunchein"), ("features", "Features"), ("inclusions", "Inclusions"),
        ]
    for key, label in fields:
        value = doc.get(key)
        if value:
            parts.append(f"{label}: {_clean_text(value, 650)}")
    faqs = doc.get("faqs") or []
    if faqs:
        parts.append("FAQs:")
        for faq in faqs[:3]:
            if isinstance(faq, dict) and (faq.get("question") or faq.get("answer")):
                parts.append(f"• {_clean_text(faq.get('question'), 180)} — {_clean_text(faq.get('answer'), 350)}")
    if lang == "english":
        parts.append("\nWould you like details about this service or help with booking?")
    else:
        parts.append("\nKya aapko is service ki aur jankari chahiye ya booking mein help karun?")
    return "\n\n".join(parts)

def database_service_answer(user_input, lang):
    db = get_db()
    if db is None:
        return None
    category = _service_category(user_input)
    if category is None:
        return None

    docs = _get_collection_docs(db, SERVICE_COLLECTIONS.get(category, []), 1000)
    if category == "yatra":
        docs = [d for d in docs if not _is_order_record(d) and _doc_title(d)]
    else:
        docs = [d for d in docs if d.get("isVisible", True) is not False]

    if category == "yatra" and not docs:
        if lang == "english":
            return ("I can help you explore Naman Darshan Yatra options. Current package details are not available to verify here, "
                    "so I won't guess package names, prices or itineraries. Please view the official Yatra page: https://namandarshan.com/yatra "
                    f"or contact our team at {SALES_WHATSAPP}.")
        return ("Main Naman Darshan Yatra options mein help kar sakta hoon. Current package details yahan verify nahi ho pa rahi hain, "
                "isliye main package name, price ya itinerary guess nahi karunga. Official page dekhiye: https://namandarshan.com/yatra "
                f"ya team se contact karein: {SALES_WHATSAPP}.")

    if not docs:
        return None

    low = user_input.lower()
    list_request = _is_list_request(user_input)
    # If user asks a broad category list, list the available visible catalogue entries.
    broad_category_query = list_request or any(x in low for x in [
        "list of temple", "list of puja", "list of chadhava", "all temples", "all puja", "all packages",
        "temple available", "puja available", "chadhava available"
    ])
    if broad_category_query:
        location_terms = [t for t in re.findall(r"[a-z0-9]+", low)
                          if t not in {"list", "of", "all", "available", "show", "give", "me", "the",
                                       "temple", "temples", "mandir", "mandirs", "in", "for", "what",
                                       "which", "are", "hai", "hain", "batao", "dikhao", "please"}]
        if location_terms:
            location_filtered = []
            for doc in docs:
                location_text = " ".join(str(doc.get(k, "")) for k in
                                         ["location", "state", "address", "templeName", "city"]).lower()
                if any(term in location_text for term in location_terms):
                    location_filtered.append(doc)
            if location_filtered:
                docs = location_filtered
        names = []
        for doc in docs:
            name = _doc_title(doc)
            if name and name not in names:
                location = doc.get("location") or doc.get("state") or doc.get("templeName")
                names.append(f"• {name}" + (f" — {_clean_text(location, 100)}" if location else ""))
        heading = {
            "temples": "Available temples" if lang == "english" else "Available mandir",
            "pujas": "Puja services available" if lang == "english" else "Available puja services",
            "chadhavas": "Chadhava services available" if lang == "english" else "Available chadhava services",
            "prasadams": "Prasadam services available" if lang == "english" else "Available prasadam services",
            "darshans": "Darshan services available" if lang == "english" else "Available darshan services",
            "aartis": "Aarti services available" if lang == "english" else "Available aarti services",
            "yatra": "Yatra packages available" if lang == "english" else "Available yatra packages",
        }.get(category, "Available services")
        return f"🙏 {heading}\n\n" + "\n".join(names[:100]) + (
            "\n\nWhich one would you like to know more about?" if lang == "english"
            else "\n\nAap kis service ke baare mein detail chahenge?"
        )

    # Rank matching records by overlap against title, location, description and FAQ text.
    tokens = [t for t in re.findall(r"[a-z0-9]+", low) if len(t) > 2]
    stop = {"what","which","where","when","how","show","give","list","tell","about","details","detail",
            "please","want","need","me","the","for","are","you","hai","hain","kya","kaise","batao","dikhao",
            "mujhe","mere","mera","meri","chahiye","ke","ki","ka","mein","me","kaunse","konse","all","available"}
    tokens = [t for t in tokens if t not in stop]
    scored = []
    for doc in docs:
        haystack = _clean_text(doc, 6000).lower()
        title = _doc_title(doc).lower()
        score = sum(2 if token in title else 1 for token in tokens if token in haystack)
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda x: x[0], reverse=True)
    if scored:
        return _format_service_doc(category, scored[0][1], lang)
    # For a single category question without an entity match, return a short verified catalogue list.
    names = [_doc_title(d) for d in docs if _doc_title(d)]
    if names:
        label = category.title()
        if lang == "english":
            return f"We currently have these {label} services available: " + ", ".join(names[:30]) + ". Which one would you like details about?"
        return f"Hamare paas ye {label} available hain: " + ", ".join(names[:30]) + ". Aap kiske details chahenge?"
    return None


def get_pandit_answer(pending_q, lang):

    if "pandit" not in pending_q.lower():
        return None

    if lang == "english":

        return f"""
🙏 Pandit Booking

Pandit:
{VEDIC_ASTRO['pandit']}

Experience:
{VEDIC_ASTRO['exp']}

Specialization:
{VEDIC_ASTRO['special']}

Please provide:

• Puja Name
• Date
• City
• Mobile Number

Official Astrology Consultation:

{OFFICIAL_LINKS['astro']}

WhatsApp:

{OFFICIAL_LINKS['whatsapp']}
"""

    else:

        return f"""
🙏 Pandit Booking

Pandit:
{VEDIC_ASTRO['pandit']}

Experience:
{VEDIC_ASTRO['exp']}

Specialization:
{VEDIC_ASTRO['special']}

Kripya bhejiye:

• Puja Ka Naam
• Date
• City
• Mobile Number

Official Astrology Consultation:

{OFFICIAL_LINKS['astro']}

WhatsApp:

{OFFICIAL_LINKS['whatsapp']}
"""
def booking_reply(pending_q, lang):

    d = dict(st.session_state.booking_data)
    low = pending_q.lower()

    # Phone
    m = re.search(r'\d{10}', pending_q)
    if m:
        d['phone'] = m.group(0)

    # Date
    m = re.search(
        r'(\d{1,2}\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(\s*\d{4})?)',
        low
    )
    if not m:
        m = re.search(r'\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\b', low)
    if m:
        d['date'] = m.group(0)

    # Name extraction
    first_part = pending_q.split(",")[0].strip()

    if (
        first_part
        and not re.search(r'\d', first_part)
        and first_part.lower() not in [
            "book",
            "yatra",
            "puja",
            "darshan",
            "kundali"
        ]
    ):

        if (
            len(first_part.split()) <= 3
            and not any(word in first_part.lower() for word in [
                "book", "booking", "puja", "pooja", "yatra", "package",
                "darshan", "chadhava", "chadava", "prasad", "pandit",
                "mandir", "temple", "kedarnath", "badrinath", "expert", "astrologer", "consultation", "him", "her"
            ])
        ):
            d["name"] = first_part.title()

    m2 = re.search(
        r'(?:naam|name)\s*(?:is|hai|:)?\s*([a-zA-Z ]+)',
        low
    )

    if m2:
        d["name"] = m2.group(1).strip().title()

    # Carry forward the selected astrology expert when the user books that expert.
    selected_expert = st.session_state.get("selected_astro_pandit")
    if selected_expert and (
        any(term in low for term in ["expert", "pandit", "astrologer", "consultation", "consult", "book this", "book him", "book her"])
        or ("book" in low and not any(term in low for term in ["puja", "pooja", "chadhava", "prasad", "darshan", "yatra"]))
    ):
        d["selected_expert"] = selected_expert

    # Booking Type
    if "type" not in d:

        if ("pandit" in low or "expert" in low or "astrologer" in low or "consultation" in low
                or (d.get("selected_expert") and "book" in low)):
            d["type"] = "Astrology Consultation"

        elif "puja" in low:
            d["type"] = "Puja Booking"

        elif "chadhava" in low or "chadava" in low:
            d["type"] = "Chadhava Booking"

        elif "darshan" in low:
            d["type"] = "Darshan Booking"

        elif "prasad" in low:
            d["type"] = "Prasadam Booking"

        elif "aarti" in low or "arti" in low:
            d["type"] = "Aarti Booking"

        elif "yatra" in low or "package" in low or "tour" in low:
            d["type"] = "Yatra Booking"

        elif "kedarnath" in low:
            d["type"] = "Kedarnath Darshan"

        elif "badrinath" in low:
            d["type"] = "Badrinath Darshan"

        elif "vaishno" in low:
            d["type"] = "Vaishno Devi Darshan"

        else:
            d["type"] = "Yatra Booking"

    st.session_state.booking_data = d

    # Missing Fields
    missing = []

    if "name" not in d:
        missing.append("Name")

    if "date" not in d:
        missing.append("Date")

    if "phone" not in d:
        missing.append("Mobile Number")

    if missing:

        if lang == "hinglish":

            return (
                "Bilkul, kar dete hai.\n\n"
                "Bas ye details ek baar me bhej dijiye:\n\n"
                + "\n".join([f"• {x}" for x in missing])
            )

        else:

            return (
                "Please provide:\n\n"
                + "\n".join([f"• {x}" for x in missing])
            )

    # Save Pending Booking
    st.session_state.pending_booking = dict(d)

    st.session_state.booking_data = {}

    # Final Booking Confirmation
    if lang == "hinglish":

        return f"""
✅ Booking Request Ready

Service:
{d.get('type')}
{("Selected Expert: " + d.get("selected_expert")) if d.get("selected_expert") else ""}

Naam:
{d.get('name')}

Date:
{d.get('date')}

Mobile:
{d.get('phone')}

Confirm karne ke liye:

HAAN CONFIRM

Reply kar dijiye.

WhatsApp:
https://wa.me/919311973199
"""

    else:

        return f"""
✅ Booking Request Ready

Service:
{d.get('type')}
{("Selected Expert: " + d.get("selected_expert")) if d.get("selected_expert") else ""}

Name:
{d.get('name')}

Date:
{d.get('date')}

Mobile:
{d.get('phone')}

To confirm, reply:

YES CONFIRM

WhatsApp:
https://wa.me/919311973199
"""

# ---------------------------------------------------
# INITIAL BOT MESSAGE
# ---------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "🙏 Namaste! Welcome to NAMAN DARSHAN\n\n"
                "I'm your AI Sales Assistant.\n"
                "How can I help you plan your spiritual journey today?"
            ),
            "time": fmt_time()
        }
    ]

# ---------------------------------------------------
# BUILD MESSAGES HTML
# ---------------------------------------------------

def build_messages_html(messages):
    parts = []
    for msg in messages:
        t = msg.get("time", fmt_time())
        if msg["role"] == "user":
            content = (
                msg['content']
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('\n', '<br>')
            )
            parts.append(f"""
<div class="user-row">
  <div class="user-col">
    <div class="user-bubble">
      <div class="msg-content">{content}</div>
      <div class="msg-meta">{t} <span class="user-tick">&#10003;&#10003;</span></div>
    </div>
  </div>
</div>""")
        else:
            if msg['content'].strip() == "__TYPING__":
                content = '<div class="typing-dots"><span></span><span></span><span></span></div><div style="font-size:11px;color:#FF6B00;font-weight:600;">Bata raha hu... Analysing...</div>'
            else:
                content = (
                    msg['content'].strip()
                    .replace('&', '&amp;')
                    .replace('<', '&lt;')
                    .replace('>', '&gt;')
                    .replace('\n', '<br>')
                )
            parts.append(f"""
<div class="bot-row">
  <div class="bot-av">
    <svg viewBox="0 0 24 24" width="20" height="20" fill="#FF6B00">
      <path d="M12 2L2 9h20L12 2zm0 3.3L17.2 9H6.8L12 5.3zM4 10v9h16v-9H4zm3 2h2v5H7v-5zm4 0h2v5h-2v-5zm4 0h2v5h-2v-5zM2 20v2h20v-2H2z"/>
    </svg>
  </div>
  <div class="bot-col">
    <div class="bot-bubble">
      <div class="msg-content">{content}</div>
      <div class="msg-meta">{t}</div>
    </div>
  </div>
</div>""")
    return "\n".join(parts)

# ---------------------------------------------------
# CSS — COMPLETE REDESIGN
# The key: we DON'T fight stBottom, we STYLE it.
# stBottom contains stChatInput which we fully restyle.
# ---------------------------------------------------

msgs_html = build_messages_html(st.session_state.messages)

st.markdown(f"""
<style>
/* White flicker band karne ke liye */
[data-testid="stAppViewContainer"] {{ background: #F6F2ED !important; }}
[data-testid="stStatusWidget"] {{ display: none !important; }}
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

/* ══ PAGE BACKGROUND ══ */
html, body {{
  margin: 0; padding: 0;
  overflow: hidden !important;
  height: 100% !important;
  max-height: 100vh !important;
}}
.stApp {{
  background: #F6F2ED !important;
  font-family: 'Inter', sans-serif !important;
  overflow: hidden !important;
  height: 100vh !important;
  max-height: 100vh !important;
}}

.main, [data-testid="stMain"] {{
  overflow: hidden !important;
  height: 100vh !important;
}}

/* ══ HIDE STREAMLIT CHROME ══ */
header, footer, #MainMenu,
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"] {{
  display: none !important;
}}

/* ══ RESET BLOCK CONTAINER ══ */
.block-container {{
  padding: 0 !important;
  max-width: 100% !important;
  margin: 0 !important;
}}

.element-container, .stMarkdown {{
  margin: 0 !important;
  padding: 0 !important;
}}

.stVerticalBlock {{
  gap: 0 !important;
}}

/* ══ NAMAN DARSHAN HEADER — 85px, fixed top ══ */
.nd-header {{
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 85px;
  background: linear-gradient(90deg, #FF6B00 0%, #FF9A3D 100%);
  display: flex;
  align-items: center;
  z-index: 2000;
  overflow: hidden;
  box-shadow: 0 4px 20px rgba(255, 107, 0, 0.12);
}}

.nd-header-inner {{
  display: flex; align-items: center;
  width: 100%; max-width: 1400px;
  padding: 0 48px;
  margin: 0 auto;
  position: relative; z-index: 2;
}}

.nd-logo {{
  display: flex; align-items: center; gap: 14px;
}}

.nd-logo-icon {{
  width: 48px; height: 48px;
  background: rgba(255,255,255,.95);
  border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 4px 12px rgba(0,0,0,.1);
  flex-shrink: 0;
}}

.nd-logo-title {{
  font-size: 24px; font-weight: 800;
  color: #ffffff; letter-spacing: 1.5px;
  text-shadow: 0 1px 4px rgba(0,0,0,.12);
  line-height: 1.1;
  font-family: 'Inter', sans-serif;
}}

.nd-logo-tagline {{
  font-size: 12px; color: rgba(255,255,255,0.92);
  margin-top: 3px;
  font-weight: 500;
  font-family: 'Inter', sans-serif;
}}

.nd-om-wrap {{
  position: absolute; left: 50%; transform: translateX(-50%);
  display: flex; align-items: center; gap: 16px; z-index: 3;
}}

.nd-om-line {{
  width: 55px; height: 1.5px; background: rgba(255,255,255,.45);
}}

.nd-om-badge {{
  width: 46px; height: 46px;
  background: rgba(255,255,255,.95);
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 22px; font-weight: 700; color: #FF6B00;
  box-shadow: 0 4px 12px rgba(0,0,0,.1);
}}

.nd-skyline {{
  position: absolute; right: 0; bottom: 0;
  height: 100%; width: 380px; pointer-events: none;
  opacity: 0.32;
}}

/* ══ STREAMLIT WRAPPER: transparent, no visual styling ══ */
/* The visual card is composed of independently fixed elements */
.block-container div[data-testid="stVerticalBlock"]:first-child > div:has(.nd-card-head) {{
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  position: static !important;
  display: block !important;
  width: auto !important;
  height: auto !important;
}}

.block-container div[data-testid="stVerticalBlock"]:first-child > div:has(.nd-card-head) > div[data-testid="stVerticalBlock"] {{
  display: block !important;
}}

.block-container div[data-testid="stVerticalBlock"]:first-child > div:has(.nd-card-head) > div[data-testid="stVerticalBlock"] > div {{
  display: block !important;
}}

.block-container div[data-testid="stVerticalBlock"]:first-child > div:has(.nd-card-head) > div[data-testid="stVerticalBlock"] > div > div[data-testid="stMarkdown"] {{
  display: block !important;
}}

/* ══ WHITE CARD BACKGROUND — visual card via nd-card-bg ══ */
.nd-card-bg {{
  position: fixed !important;
  top: 95px !important;
  left: 50% !important;
  transform: translateX(-50%) !important;
  width: min(1240px, calc(100vw - 80px)) !important;
  height: 522px !important;
  background: #ffffff !important;
  border-radius: 24px !important;
  box-shadow: 0 8px 32px rgba(0,0,0,0.08), 0 1px 4px rgba(0,0,0,0.03) !important;
  border: 1px solid #EFE7DE !important;
  z-index: 499 !important;
  pointer-events: none !important;
  box-sizing: border-box !important;
}}

/* ══ AI HEADER — fixed directly at card-top position ══ */
.nd-card-head {{
  position: fixed !important;
  top: 95px !important;
  left: 50% !important;
  transform: translateX(-50%) !important;
  width: min(1240px, calc(100vw - 80px)) !important;
  height: 70px !important;
  box-sizing: border-box !important;
  background: linear-gradient(90deg, #FF6B00 0%, #FF9A3D 100%) !important;
  display: flex !important;
  flex-direction: column !important;
  justify-content: center !important;
  padding: 0 28px !important;
  border-radius: 24px 24px 0 0 !important;
  overflow: hidden !important;
  z-index: 600 !important;
  flex-shrink: 0 !important;
}}

.nd-card-head-pattern {{
  position: absolute;
  top: -20px; right: -20px;
  width: 130px; height: 130px;
  opacity: 0.12;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ccircle cx='50' cy='50' r='40' stroke='white' stroke-width='0.5' fill='none'/%3E%3Ccircle cx='50' cy='50' r='30' stroke='white' stroke-width='0.5' fill='none'/%3E%3Ccircle cx='50' cy='50' r='20' stroke='white' stroke-width='0.5' fill='none'/%3E%3Cpath d='M50 0 L50 100 M0 50 L100 50 M15 15 L85 85 M15 85 L85 15' stroke='white' stroke-width='0.3'/%3E%3Cpath d='M50 10 Q60 50 50 90 Q40 50 50 10 M10 50 Q50 60 90 50 Q50 40 10 50' fill='white' opacity='0.5'/%3E%3Cpath d='M25 25 Q50 60 75 75 Q60 50 25 25 M25 75 Q60 50 75 25 Q50 60 25 75' fill='white' opacity='0.5'/%3E%3C/svg%3E");
  background-size: cover;
  pointer-events: none;
}}

.nd-card-head-row {{
  display: flex; align-items: center; gap: 12px;
  position: relative; z-index: 2;
}}

.nd-card-head-star {{ 
  display: flex;
  align-items: center;
  justify-content: center;
  animation: pulse 2s infinite ease-in-out;
}}

@keyframes pulse {{
  0% {{ transform: scale(1); opacity: 0.8; }}
  50% {{ transform: scale(1.1); opacity: 1; }}
  100% {{ transform: scale(1); opacity: 0.8; }}
}}

.nd-card-head-title {{ 
  font-size: 19px; 
  font-weight: 700; 
  color: #ffffff; 
  letter-spacing: .3px;
  line-height: 1.2;
  font-family: 'Inter', sans-serif;
}}

.nd-card-head-sub {{ 
  font-size: 12.5px; 
  color: rgba(255,255,255,0.88); 
  margin-top: 2px;
  font-family: 'Inter', sans-serif;
}}

/* ══ MESSAGES AREA — fixed, starts immediately below AI header ══ */
.nd-msgs {{
  position: fixed !important;
  top: calc(95px + 70px) !important;
  left: 50% !important;
  transform: translateX(-50%) !important;
  width: min(1240px, calc(100vw - 80px)) !important;
  height: 380px !important;
  overflow-y: auto !important;
  padding: 16px 24px !important;
  padding-bottom: 16px !important;
  box-sizing: border-box !important;
  background: #ffffff !important;
  z-index: 600 !important;
}}
/* ══ TYPING DOTS - ChatGPT jaisa ══ */
.typing-dots {{ display: flex; gap: 5px; align-items: center; padding: 4px 0; }}
.typing-dots span {{
  width: 8px; height: 8px; background: #FF6B00;
  border-radius: 50%; display: inline-block;
  animation: typingBlink 1.2s infinite;
}}
.typing-dots span:nth-child(2) {{ animation-delay: 0.2s; }}
.typing-dots span:nth-child(3) {{ animation-delay: 0.4s; }}
@keyframes typingBlink {{
  0%, 80%, 100% {{ opacity: 0.3; transform: translateY(0); }}
  40% {{ opacity: 1; transform: translateY(-4px); }}
}}


.bot-row {{
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 18px;
  margin-top: 0;
}}

.bot-av {{
  width: 38px; height: 38px;
  background: #FFF3E8;
  border: 1px solid #EFE7DE;
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; margin-top: 2px;
}}

.bot-col {{ max-width: 72%; }}

.bot-bubble {{
  background: #ffffff !important;
  border: 1px solid #EFE7DE !important;
  color: #222222 !important;
  padding: 14px 18px !important;
  border-radius: 18px !important;
  font-size: 14px !important;
  line-height: 1.6 !important;
  box-shadow: 0 2px 10px rgba(0,0,0,0.04) !important;
  word-break: break-word !important;
}}

.user-row {{
  display: flex;
  justify-content: flex-end;
  align-items: flex-end;
  margin-bottom: 18px;
  margin-top: 0;
}}

.user-col {{ max-width: 72%; }}

.user-bubble {{
  background: #FFF3E8 !important;
  border: 1px solid #F5D9BC !important;
  color: #222222 !important;
  padding: 14px 18px !important;
  border-radius: 18px !important;
  font-size: 14px !important;
  line-height: 1.6 !important;
  font-weight: 500 !important;
  box-shadow: 0 2px 10px rgba(255, 107, 0, 0.05) !important;
  word-break: break-word !important;
}}

.msg-content {{
  margin-bottom: 5px;
}}

.msg-meta {{
  font-size: 10px;
  color: #BBBBBB;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 2px;
}}

.user-tick {{
  color: #FF6B00;
  font-weight: bold;
  letter-spacing: -1.5px;
}}

.nd-msgs::-webkit-scrollbar {{ width: 4px; }}
.nd-msgs::-webkit-scrollbar-track {{ background: transparent; }}
.nd-msgs::-webkit-scrollbar-thumb {{ background: rgba(255, 107, 0, 0.18); border-radius: 4px; }}

/* ══ INPUT SECTION — positioned below the card as a separate bar ══ */
/* nd-input-marker identifies the input area in the DOM */
.nd-input-marker {{
  display: none !important;
}}

/* Target the input container: nested stVerticalBlock that contains nd-input-marker */
div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlock"]:has(.nd-input-marker) {{
  position: fixed !important;
  top: calc(95px + 70px + 380px) !important;
  left: 50% !important;
  transform: translateX(-50%) !important;
  width: min(1240px, calc(100vw - 80px)) !important;
  background: #FAFAF8 !important;
  border: 1px solid #EFE7DE !important;
  border-top: none !important;
  border-radius: 0 0 24px 24px !important;
  box-shadow: 0 8px 32px rgba(0,0,0,0.06) !important;
  z-index: 600 !important;
  box-sizing: border-box !important;
  padding: 0 !important;
  margin: 0 !important;
}}

/* The actual horizontal block inside the input container */
div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlock"]:has(.nd-input-marker) div[data-testid="stHorizontalBlock"] {{
  width: 100% !important;
  padding: 12px 24px !important;
  margin: 0 !important;
  background: transparent !important;
  box-sizing: border-box !important;
  display: flex !important;
  flex-direction: row !important;
  flex-wrap: nowrap !important;
  align-items: center !important;
  gap: 14px !important;
}}

div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlock"]:has(.nd-input-marker) div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
  background: transparent !important;
  background-color: transparent !important;
  padding: 0 !important;
  margin: 0 !important;
  min-width: 0 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
}}

div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlock"]:has(.nd-input-marker) div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:first-child {{
  flex: 1 1 auto !important;
  width: auto !important;
}}

div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlock"]:has(.nd-input-marker) div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child {{
  flex: 0 0 48px !important;
  width: 48px !important;
  min-width: 48px !important;
  max-width: 48px !important;
}}

div[data-testid="stTextInput"] {{
  width: 100% !important;
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  margin: 0 !important;
}}

div[data-testid="stTextInput"] div {{
  border: none !important;
  background-color: transparent !important;
  background: transparent !important;
  box-shadow: none !important;
  outline: none !important;
}}

div[data-testid="stTextInput"] input {{
  background: #ffffff !important;
  border: 1px solid #EFE7DE !important;
  border-radius: 30px !important;
  color: #333333 !important;
  font-family: 'Inter', sans-serif !important;
  font-size: 14px !important;
  padding: 0 24px !important;
  height: 56px !important;
  min-height: 56px !important;
  max-height: 56px !important;
  outline: none !important;
  line-height: 56px !important;
  transition: all .2s ease !important;
  box-shadow: 0 2px 10px rgba(0,0,0,0.04) !important;
  box-sizing: border-box !important;
  width: 100% !important;
}}

div[data-testid="stTextInput"] input:focus {{
  border-color: #FF6B00 !important;
  box-shadow: 0 0 0 3px rgba(255, 107, 0, 0.07) !important;
}}

div[data-testid="stTextInput"] input::placeholder {{
  color: #C0C0C0 !important;
  white-space: nowrap !important;
  text-overflow: ellipsis !important;
  overflow: hidden !important;
}}

div[data-testid="stButton"] {{
  display: flex !important;
  justify-content: center !important;
  align-items: center !important;
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  margin: 0 !important;
  height: 56px !important;
}}

div[data-testid="stButton"] button {{
  width: 48px !important;
  height: 48px !important;
  min-width: 48px !important;
  max-width: 48px !important;
  border: none !important;
  border-radius: 50% !important;
  cursor: pointer !important;
  background:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='18' height='18' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M2.01 21L23 12 2.01 3 2 10l15 2-15 2z'/%3E%3C/svg%3E") no-repeat center,
    linear-gradient(135deg, #FF6B00, #FF9A3D) !important;
  background-size: 18px, cover !important;
  box-shadow: 0 4px 16px rgba(255, 107, 0, 0.35) !important;
  transition: all .2s ease !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  opacity: 1 !important;
  visibility: visible !important;
  transform: rotate(-30deg) !important;
  color: transparent !important;
  font-size: 0 !important;
  padding: 0 !important;
}}

div[data-testid="stButton"] button:hover {{
  filter: brightness(1.08) !important;
  transform: scale(1.06) rotate(-30deg) !important;
  box-shadow: 0 6px 20px rgba(255, 107, 0, 0.45) !important;
  color: transparent !important;
}}

div[data-testid="stButton"] button:active,
div[data-testid="stButton"] button:focus {{
  background:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='18' height='18' viewBox='0 0 24 24' fill='white'%3E%3Cpath d='M2.01 21L23 12 2.01 3 2 10l15 2-15 2z'/%3E%3C/svg%3E") no-repeat center,
    linear-gradient(135deg, #FF6B00, #FF9A3D) !important;
  background-size: 18px, cover !important;
  color: transparent !important;
  outline: none !important;
  border: none !important;
  box-shadow: 0 4px 16px rgba(255, 107, 0, 0.35) !important;
}}

div[data-testid="stButton"] button p {{
  display: none !important;
}}

/* ══ BOTTOM NAV — below chat card, same width ══ */
.nd-nav {{
  position: fixed !important;
  top: calc(95px + 70px + 380px + 72px + 10px) !important;
  left: 50% !important;
  transform: translateX(-50%) !important;
  width: min(1240px, calc(100vw - 80px)) !important;
  background: #ffffff !important;
  border-radius: 20px !important;
  border: 1px solid #EFE7DE !important;
  display: flex !important;
  align-items: center !important;
  justify-content: space-around !important;
  padding: 12px 12px !important;
  z-index: 1600 !important;
  box-shadow: 0 8px 24px rgba(0,0,0,0.05) !important;
  box-sizing: border-box !important;
}}

.nd-nav-item {{
  display: flex !important;
  flex-direction: column !important;
  align-items: center !important;
  gap: 8px !important;
  flex: 1 !important;
  padding: 4px 4px !important;
  cursor: pointer !important;
  transition: all 0.2s ease !important;
  border-right: 1px solid #EFE7DE !important;
}}

.nd-nav-item:last-child {{
  border-right: none !important;
}}

.nd-nav-item:hover {{
  background: #FFF8F2 !important;
  border-radius: 12px !important;
  transform: translateY(-2px) !important;
}}

.nd-nav-ic {{
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  height: 32px !important;
}}

.nd-nav-ic svg {{
  transition: transform 0.2s ease !important;
}}

.nd-nav-item:hover .nd-nav-ic svg {{
  transform: scale(1.1) !important;
}}

.nd-nav-lbl {{
  font-size: 12px !important;
  font-weight: 600 !important;
  color: #333333 !important;
  text-align: center !important;
  white-space: nowrap !important;
  font-family: 'Inter', sans-serif !important;
}}

/* ══ TABLET (768–1024px) ══ */
@media (max-width: 1024px) and (min-width: 641px) {{
  div[data-testid="stVerticalBlock"] > div:has(.nd-card-head) {{
    width: calc(100vw - 60px) !important;
    height: 680px !important;
  }}
  .nd-nav {{
    width: calc(100vw - 60px) !important;
  }}
  .nd-header-inner {{ padding: 0 30px; }}
}}

/* ══ MOBILE (≤640px) ══ */
@media (max-width: 640px) {{
  .nd-header {{ height: 70px !important; }}
  .nd-header-inner {{ padding: 0 14px; }}
  .nd-logo-title {{ font-size: 16px !important; letter-spacing: 0.8px !important; }}
  .nd-logo-tagline {{ font-size: 10px !important; }}
  .nd-om-line {{ width: 20px !important; }}
  .nd-om-badge {{ width: 34px !important; height: 34px !important; font-size: 14px !important; }}
  .nd-logo-icon {{ width: 36px !important; height: 36px !important; }}
  div[data-testid="stVerticalBlock"] > div:has(.nd-card-head) {{
    left: 0 !important;
    transform: none !important;
    width: 100vw !important;
    top: 78px !important;
    height: calc(100vh - 78px - 120px) !important;
    border-radius: 0 !important;
  }}
  .nd-nav {{
    left: 0 !important;
    transform: none !important;
    width: 100vw !important;
    top: auto !important;
    bottom: 0 !important;
    border-radius: 0 !important;
    padding: 10px 4px !important;
  }}
  .nd-nav-lbl {{ font-size: 10px !important; white-space: normal !important; text-align: center !important; }}
  .nd-card-head {{ height: 72px !important; padding: 0 16px !important; }}
  .nd-msgs {{ padding: 14px 14px !important; }}
  div[data-testid="stVerticalBlock"] > div:has(.nd-card-head) div[data-testid="stHorizontalBlock"] {{ padding: 12px 14px !important; }}
}}

/* ══ STREAMLIT COMPONENTS IFRAME FIX ══ */
div[data-testid="stHtml"] {{
  pointer-events: none !important;
  position: absolute !important;
  height: 0 !important;
  width: 0 !important;
  overflow: hidden !important;
  z-index: -1 !important;
}}
</style>

<!-- ══ NAMAN DARSHAN HEADER ══ -->
<div class="nd-header">
  <svg class="nd-skyline" viewBox="0 0 300 78" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMaxYMax meet">
    <g fill="rgba(255,255,255,0.15)">
      <rect x="130" y="22" width="30" height="56"/>
      <polygon points="130,22 145,3 160,22"/>
      <rect x="135" y="6" width="20" height="8"/>
      <circle cx="145" cy="3" r="3"/>
      <rect x="144" y="0" width="2" height="15" fill="rgba(255,255,255,0.22)"/>
      <rect x="85" y="32" width="24" height="46"/>
      <polygon points="85,32 97,14 109,32"/>
      <circle cx="97" cy="13" r="2"/>
      <rect x="96" y="9" width="2" height="14" fill="rgba(255,255,255,0.22)"/>
      <rect x="178" y="36" width="22" height="42"/>
      <polygon points="178,36 189,20 200,36"/>
      <circle cx="189" cy="19" r="2"/>
      <rect x="188" y="15" width="2" height="13" fill="rgba(255,255,255,0.22)"/>
      <rect x="215" y="44" width="16" height="34"/>
      <polygon points="215,44 223,31 231,44"/>
      <circle cx="223" cy="30" r="1.5"/>
      <rect x="55" y="50" width="14" height="28"/>
      <polygon points="55,50 62,38 69,50"/>
      <circle cx="62" cy="37" r="1.3"/>
      <rect x="243" y="52" width="13" height="26"/>
      <polygon points="243,52 249,42 255,52"/>
      <circle cx="249" cy="41" r="1.2"/>
      <path d="M262 14 Q265 11 268 14" stroke="rgba(255,255,255,0.2)" stroke-width="1.5" fill="none"/>
      <path d="M273 9 Q276 6 279 9" stroke="rgba(255,255,255,0.2)" stroke-width="1.5" fill="none"/>
      <path d="M285 17 Q287 14 289 17" stroke="rgba(255,255,255,0.2)" stroke-width="1.5" fill="none"/>
    </g>
  </svg>
  <div class="nd-header-inner">
    <div class="nd-logo">
      <div class="nd-logo-icon">
        <svg viewBox="0 0 24 24" width="28" height="28" fill="#FF6B00">
          <path d="M12 2.5l-9 6V10h18V8.5l-9-6zm-7 9v8h14v-8H5zm4 2h2v4H9v-4zm4 0h2v4h-2v-4z"/>
        </svg>
      </div>
      <div>
        <div class="nd-logo-title">NAMAN DARSHAN</div>
        <div class="nd-logo-tagline">Your Spiritual Journey, Our Priority</div>
      </div>
    </div>
    <div class="nd-om-wrap">
      <div class="nd-om-line"></div>
      <div class="nd-om-badge">&#2384;</div>
      <div class="nd-om-line"></div>
    </div>
  </div>
</div>

<!-- ══ WHITE CARD BACKGROUND ══ -->
<div class="nd-card-bg"></div>

<!-- ══ BOTTOM NAV ══ -->
<div class="nd-nav">
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M12 2c-.6 0-1.1.4-1.3.9L8.2 9H4v2h3.5l1.6 4.8c.3.9 1.1 1.2 1.9 1.2.3 0 .6-.1.8-.2l3-1.5c.3-.1.5-.4.5-.8v-5.5h3c.6 0 1.1-.4 1.3-.9l2.5-6.1c.3-.6-.2-1.3-.9-1.3h-8.3zm0 2h6.1l-1.6 4H14V6.5c0-.6-.4-1-1-1s-1 .4-1 1V8h-1.6l-1.5-4.5c0-.3.3-.5.7-.5z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Assisted Darshan</div>
  </div>
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M12 2s-3 4-3 6c0 1.66 1.34 3 3 3s3-1.34 3-3c0-2-3-6-3-6zm-8 11c0 3.3 2.7 6 6 6h4c3.3 0 6-2.7 6-6H4z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Puja</div>
  </div>
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M12 3a3 3 0 0 0-3 3 3 3 0 0 0 3 3 3 3 0 0 0 3-3 3 3 0 0 0-3-3zm-4 6a2.5 2.5 0 0 0-2.5 2.5A2.5 2.5 0 0 0 8 14h8a2.5 2.5 0 0 0 2.5-2.5A2.5 2.5 0 0 0 16 9H8zm-6 7c0 2.8 2.2 5 5 5h10c2.8 0 5-2.2 5-5H2z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Prasadam</div>
  </div>
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M12 2a4 4 0 0 0-4 4c0 3 4 8 4 8s4-5 4-4a4 4 0 0 0-4-4zm-8 13c0 2.8 2.2 5 5 5h6c2.8 0 5-2.2 5-5a3 3 0 0 0-3-3h-10a3 3 0 0 0-3 3z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Chadhava</div>
  </div>
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M17 6h-2V4a2 2 0 0 0-2-2h-2a2 2 0 0 0-2 2v2H7a3 3 0 0 0-3 3v10a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3V9a3 3 0 0 0-3-3zm-6-2h2v2h-2V4zm7 15H6v-6h12v6zm0-8H6V9a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v2z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Yatra Packages</div>
  </div>
  <div class="nd-nav-item">
    <div class="nd-nav-ic">
      <svg viewBox="0 0 24 24" width="26" height="26" fill="#FF6B00">
        <path d="M9 2L11 7L16 9L11 11L9 16L7 11L2 9L7 7L9 2zm8 10l1 2.5L21.5 15L19 16L18 18.5L17 16L14.5 15L17 14L18 11.5z"/>
      </svg>
    </div>
    <div class="nd-nav-lbl">Astro Services</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------
# CHAT CONTAINER & INPUT
# ---------------------------------------------------

def handle_submit():
    val = st.session_state.chat_input_val.strip()
    if val:
        st.session_state.submitted_val = val
        st.session_state.chat_input_val = ""

with st.container():
    msgs_html = build_messages_html(st.session_state.messages)
    
    st.markdown(f"""<!-- ══ CHAT CARD HEADER & MESSAGES ══ -->
<div class="nd-card-head">
  <div class="nd-card-head-pattern"></div>
  <div class="nd-card-head-row">
    <span class="nd-card-head-star">
      <svg viewBox="0 0 24 24" width="22" height="22" fill="white">
        <path d="M7 2L9 6.5L13.5 8.5L9 10.5L7 15L5 10.5L0.5 8.5L5 6.5L7 2zM17 12L18.2 14.8L21 16L18.2 17.2L17 20L15.8 17.2L13 16L15.8 14.8L17 12z"/>
      </svg>
    </span>
    <div>
      <div class="nd-card-head-title">AI Sales Assistant</div>
      <div class="nd-card-head-sub">Your personal spiritual journey expert</div>
    </div>
  </div>
</div>
<div class="nd-msgs" id="nd-msgs">
  {msgs_html}
</div>
""", unsafe_allow_html=True)

# Input section — in its own container so CSS can target it via nd-input-marker
with st.container():
    st.markdown('<div class="nd-input-marker"></div>', unsafe_allow_html=True)
    input_col, send_col = st.columns([12, 1])
    
    with input_col:
        st.text_input(
            label="Input",
            placeholder="Ask me anything about NAMAN DARSHAN...",
            label_visibility="collapsed",
            key="chat_input_val",
            on_change=handle_submit
        )
        
    with send_col:
        st.button(
            label="Send",
            key="chat_send_btn",
            on_click=handle_submit
        )


user_input = st.session_state.submitted_val
st.session_state.submitted_val = None

# ---------------------------------------------------
# RESPONSE HANDLING - FINAL - ISKE BAAD KUCH MAT CHEDNA
# ---------------------------------------------------

if user_input:
    st.session_state.messages.append({
        "role": "user",
        "content": user_input,
        "time": fmt_time()
    })

    # 1. Pehle typing wala message dikhao
    st.session_state.messages.append({
        "role": "assistant",
        "content": "__TYPING__",
        "time": fmt_time()
    })
    st.session_state.pending_query = user_input
    st.rerun()

# 2. Ab asli jawab banao - is time pe screen pe typing dikhega, white screen nahi
if st.session_state.get("pending_query"):
    pending_q = st.session_state.pending_query

    history = []
    msgs = st.session_state.messages[-8:-2]
    i = 0
    while i < len(msgs) - 1:
        if msgs[i]["role"] == "user" and msgs[i + 1]["role"] == "assistant":
            history.append({
                "user": msgs[i]["content"],
                "assistant": msgs[i + 1]["content"]
            })
            i += 2
        else:
            i += 1

    # ===== SESSION MEMORY: retain destination/date/people across turns =====
    mem = st.session_state.user_memory
    low = pending_q.lower()
    extracted_details = extract_booking_details(pending_q)
    if extracted_details.get("destination"):
        mem["temple"] = extracted_details["destination"]
        mem["destination"] = extracted_details["destination"]
    if extracted_details.get("date"):
        mem["date"] = extracted_details["date"]
    if extracted_details.get("city"):
        mem["departure_city"] = extracted_details["city"]
    if extracted_details.get("people"):
        mem["people"] = extracted_details["people"]
    st.session_state.user_memory = mem

        # ---------------------------------------------------
    # 2. MEMORY + LANGUAGE - PROFESSIONAL - FINAL
    # ---------------------------------------------------
    # MEMORY: Temple / Date yaad rahega, dobara nahi puchega
    # LANGUAGE: User jis language me puchega, jawab usi me jayega
    # English -> English ONLY, Hinglish -> Hinglish ONLY
    # ---------------------------------------------------
    lang = detect_language(pending_q)
    st.session_state.user_lang = lang
    # Only English and Roman-script Hinglish are used for customer-facing replies.

    if lang == "english":
        lang_instruction = (
            "Reply in ENGLISH ONLY. "
            "Use simple, professional English like a helpful service advisor. "
            "Never mention internal systems, databases, collections, JSON files, or technical implementation. "
            "Do NOT use Hindi words. Do NOT use Devanagari script."
        )
    else:
        lang_instruction = (
            "Reply in HINGLISH ONLY. "
            "Hindi in English letters only. "
            "Use natural, simple, professional Hinglish like a helpful service advisor. "
            "Never mention internal systems, databases, collections, JSON files, or technical implementation. "
            "Do NOT use Devanagari script. Do NOT reply in pure English."
        )

    memory_text = (
        f"[MEMORY: Destination/Temple={mem.get('destination') or mem.get('temple')}, "
        f"Date={mem.get('date')}, Departure city={mem.get('departure_city')}, "
        f"Travellers={mem.get('people')}. "
        f"If destination and date are already known, DO NOT ask them again. "
        f"Ask only for the next missing information.]"
    )
    # === OFFICIAL WEBSITE - namandarshan.com se liya hua - JHOOT NAHI BOLNA ===
    # Website pe jo hai wahi yaha hai. Naya mandir website pe aaye to hi yaha add karna.
    WEBSITE_SERVICES = {
    "uttarakhand": ["Badrinath", "Kedarnath", "Gangotri", "Yamunotri"],
    "uttar pradesh": ["Banke Bihari Vrindavan", "Prem Mandir Vrindavan", "Radha Raman Vrindavan", "Gokul", "Nand Bhavan", "Ayodhya", "Kashi Vishwanath"],
    "maharashtra": ["Shirdi Sai Baba", "Trimbakeshwar", "Siddhivinayak Mumbai", "Grishneshwar", "Shani Shingnapur"],
    "jharkhand": ["Baidyanath Dham Deoghar"],
    "gujarat": ["Somnath"],
    "west bengal": ["Dakshineswar Kali", "Kalighat Kali"],
    "madhya pradesh": ["Omkareshwar"],
    "odisha": ["Puri Jagannath", "Lingaraj"],
    "tamil nadu": ["Meenakshi Amman Madurai", "Adiyogi"],
    "punjab": ["Golden Temple Amritsar"],
    "kerala": ["Padmanabhaswamy"],
    "delhi": ["Swaminarayan Akshardham"],
    "assam": ["Kamakhya"],
    "rajasthan": ["Khatu Shyam Ji", "Govind Dev Ji Jaipur"],
    "himachal": ["Naina Devi"],
    "bihar": ["Mahabodhi Bodh Gaya"], # Website pe Bihar me abhi direct Darshan page nahi hai, Puja me hai - isliye 1 hi rakha hai
    "andhra pradesh": ["Yaganti", "Mahanandi"],
    "telangana": ["Gnana Saraswathi"],
    "karnataka": ["Belur Chennakesava"],
}
# ==========================================
# DYNAMIC TEMPLE SEARCH
# ==========================================

def search_temples_by_location(location):
    db = get_db()
    if db is None or not location:
        return []
    try:
        safe_location = re.escape(str(location).strip())
        return list(db["temples"].find(
            {"$or": [
                {"state": {"$regex": safe_location, "$options": "i"}},
                {"location": {"$regex": safe_location, "$options": "i"}},
                {"city": {"$regex": safe_location, "$options": "i"}},
                {"address": {"$regex": safe_location, "$options": "i"}},
            ]},
            {"name": 1, "templeName": 1, "location": 1, "state": 1, "city": 1, "_id": 0}
        ).limit(150))
    except Exception as exc:
        print(f"[app] Location search failed: {type(exc).__name__}")
        return []


_LOCATION_ALIASES = {
    "uttarakhand": ("uttarakhand", "uttaranchal"),
    "uttar pradesh": ("uttar pradesh", "up"),
    "maharashtra": ("maharashtra",),
    "gujarat": ("gujarat",),
    "rajasthan": ("rajasthan",),
    "madhya pradesh": ("madhya pradesh", "mp"),
    "tamil nadu": ("tamil nadu",),
    "west bengal": ("west bengal",),
    "odisha": ("odisha", "orissa"),
    "punjab": ("punjab",),
    "kerala": ("kerala",),
    "assam": ("assam",),
    "himachal pradesh": ("himachal pradesh", "himachal"),
    "bihar": ("bihar",),
    "andhra pradesh": ("andhra pradesh",),
    "telangana": ("telangana",),
    "karnataka": ("karnataka",),
    "jharkhand": ("jharkhand",),
    "pune": ("pune",), "mumbai": ("mumbai",), "nashik": ("nashik",),
    "nagpur": ("nagpur",), "delhi": ("delhi", "new delhi"),
    "varanasi": ("varanasi",), "ayodhya": ("ayodhya",),
    "mathura": ("mathura",), "vrindavan": ("vrindavan",),
    "ujjain": ("ujjain",), "haridwar": ("haridwar",),
    "rishikesh": ("rishikesh",), "tirupati": ("tirupati",),
    "madurai": ("madurai",), "dwarka": ("dwarka",), "somnath": ("somnath",),
}

def get_location_catalog_answer(user_input, lang):
    """Return verified destinations from the connected temple catalogue for a named state."""
    low = user_input.lower()
    location = None
    for state, aliases in _LOCATION_ALIASES.items():
        if any(re.search(r"\b" + re.escape(alias) + r"\b", low) for alias in aliases):
            location = state
            break
    if not location:
        return None

    cues = ("temple", "mandir", "destination", "yatra", "darshan", "pilgrimage",
            "visit", "where", "which", "list", "options", "available", "konsa",
            "kaunsa", "kaunse", "konse", "batao", "dikhao", "jana", "jaana",
            "kaha", "kahan", "dekhna")
    if not any(cue in low for cue in cues) and low.strip() not in sum((list(v) for v in _LOCATION_ALIASES.values()), []):
        return None

    docs = search_temples_by_location(location)
    if not docs:
        db = get_db()
        if db is not None:
            try:
                docs = list(db["temple"].find(
                    {"$or": [
                        {"state": {"$regex": re.escape(location), "$options": "i"}},
                        {"location": {"$regex": re.escape(location), "$options": "i"}},
                        {"city": {"$regex": re.escape(location), "$options": "i"}},
                    ]},
                    {"name": 1, "templeName": 1, "location": 1, "state": 1, "city": 1, "_id": 0}
                ).limit(150))
            except Exception:
                docs = []
    names = []
    for doc in docs:
        name = doc.get("name") or doc.get("templeName")
        if name:
            loc = doc.get("location") or doc.get("city") or doc.get("state") or location.title()
            item = f"• **{name}** — {_clean_text(loc, 100)}"
            if item not in names:
                names.append(item)

    if not names:
        if lang == "english":
            return (f"I couldn't verify any listed temple destinations for {location.title()} in the current catalogue. "
                    "Please share a nearby city or another destination, and I'll check the available options.")
        return (f"Current catalogue mein {location.title()} ke liye koi listed mandir destination verify nahi ho paya. "
                "Aap nearby city ya koi doosra destination batayein, main available options check karunga.")

    heading = (f"Verified destinations in {location.title()}" if lang == "english"
               else f"{location.title()} mein available destinations")
    ending = ("\n\nWhich destination would you like to explore?" if lang == "english"
              else "\n\nAap kis destination ke baare mein details chahenge?")
    return "🙏 **" + heading + "**\n\n" + "\n".join(names[:60]) + ending


# ==========================================
# TEMPLE SERVICES
# ==========================================

def get_temple_services(temple_name):

    db = get_db()

    data = {
        "pujas": [],
        "prasadams": [],
        "chadhavas": [],
        "aartis": []
    }

    if db is None:
        return data

    try:

        data["pujas"] = list(
            db["pujas"].find(
                {
                    "temple": {
                        "$regex": temple_name,
                        "$options": "i"
                    }
                }
            )
        )

        data["prasadams"] = list(
            db["prasadams"].find(
                {
                    "temple": {
                        "$regex": temple_name,
                        "$options": "i"
                    }
                }
            )
        )

        data["chadhavas"] = list(
            db["chadhavas"].find(
                {
                    "temple": {
                        "$regex": temple_name,
                        "$options": "i"
                    }
                }
            )
        )

        data["aartis"] = list(
            db["aartis"].find(
                {
                    "temple": {
                        "$regex": temple_name,
                        "$options": "i"
                    }
                }
            )
        )

    except:
        pass

    return data

def dynamic_location_response(user_input, lang):

    db = get_db()

    if db is None:
        return None

    words = re.findall(
        r"[a-zA-Z]+",
        user_input.lower()
    )

    for word in words:

        temples = search_temples_by_location(word)

        if temples:

            temple_names = []

            for t in temples:

                name = t.get("name")

                if name:
                    temple_names.append(name)

            temple_names = list(
                dict.fromkeys(temple_names)
            )

            names = "\n".join(
                [f"• {x}" for x in temple_names]
            )

            if lang == "english":

                return f"""
We currently provide services for:

{names}

Which temple would you like to know more about?
"""

            else:

                return f"""
Hum is location me ye mandir services dete hai:

{names}

Aap kis mandir ke baare me janna chahte hai?
"""

    return None

def dynamic_temple_response(user_input, lang):

    db = get_db()

    if db is None:
        return None

    try:

        temples = list(
            db["temples"].find({})
        )

    except:
        return None

    low = user_input.lower()

    for temple in temples:

        temple_name = temple.get("name", "")

        if temple_name.lower() in low:

            services = get_temple_services(
                temple_name
            )

            pujas = [
                x.get("name")
                for x in services["pujas"]
                if x.get("name")
            ]

            prasad = [
                x.get("name")
                for x in services["prasadams"]
                if x.get("name")
            ]

            chadhava = [
                x.get("name")
                for x in services["chadhavas"]
                if x.get("name")
            ]

            out = []

            out.append(f"🙏 {temple_name}")

            if pujas:
                out.append("\nPujas:")
                out.extend(
                    [f"• {x}" for x in pujas[:5]]
                )

            if prasad:
                out.append("\nPrasadam:")
                out.extend(
                    [f"• {x}" for x in prasad[:5]]
                )

            if chadhava:
                out.append("\nChadhava:")
                out.extend(
                    [f"• {x}" for x in chadhava[:5]]
                )

            if lang == "english":

               out.append(
        "\nTo proceed with booking, please share:\n"
        "• Name\n"
        "• Date\n"
        "• Mobile Number"
    )

            else:

             out.append(
        "\nBooking ke liye bhejiye:\n"
        "• Naam\n"
        "• Date\n"
        "• Mobile Number"
    )

            return "\n".join(out)

    return None

if st.session_state.get("pending_query"):

    pending_q = st.session_state.pending_query
    st.session_state.pending_query = None

    low = pending_q.lower()
    lang = detect_language(pending_q)

    history = []
    msgs = st.session_state.messages[-8:-2]

    i = 0
    while i < len(msgs) - 1:

        if msgs[i]["role"] == "user" and msgs[i + 1]["role"] == "assistant":
            history.append({
                "user": msgs[i]["content"],
                "assistant": msgs[i + 1]["content"]
            })
            i += 2
        else:
            i += 1

    if "pending_intent" not in st.session_state:
        st.session_state.pending_intent = ""

    if "last_temple" not in st.session_state:
        st.session_state.last_temple = ""

    has_date = bool(
        re.search(
            r'\d{1,2}\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)',
            low
        )
    )

    has_phone = bool(
        re.search(
            r'\d{10}',
            pending_q
        )
    )
    low = pending_q.lower() if 'pending_q' in locals() else ""
    if low.strip() not in ["1", "2", "english", "hinglish"]:
        st.session_state.awaiting_language_choice = False
    # ============================
    # INTRO
    # ============================

    # ============================
    # GREETING
    # ============================
    if low.strip() in ["hi", "hello", "hey", "hii", "namaste", "namaskar", "pranam"]:
        response = get_intro(lang)
        st.session_state.pending_intent = ""
        st.session_state.awaiting_language_choice = True

    # ============================
    # LANGUAGE CHOICE (1 = English, 2 = Hinglish)
    # ============================
    elif st.session_state.get("awaiting_language_choice") and low.strip() in ["1", "2", "english", "hinglish"]:
        chosen = "english" if low.strip() in ["1", "english"] else "hinglish"
        st.session_state.user_lang = chosen
        st.session_state.awaiting_language_choice = False
        response = ("Language set to English. You can switch anytime by messaging me in Hinglish."
                    if chosen == "english" else
                    "Language Hinglish set ho gayi hai. Aap kabhi bhi English mein message karke switch kar sakte hain.")

    # ============================
    # WHO ARE YOU / SALES AGENT INTRO
    # ============================
    elif any(w in low for w in ["who are you", "your name", "aap kaun", "aap kon", "kon ho", "kaun ho", "intro", "parichay"]):
        if lang == "english":
            response = ("🙏 I am the Naman Darshan AI Sales Assistant. I help you explore verified "
                        "temple information and available Puja, Chadhava, Prasadam, Darshan and Yatra "
                        "services, and guide you through bookings and astrology consultations.\n\n"
                        "Tell me what you are looking for, and I will help you explore our available services.\n"
                        "Website: https://namandarshan.com")
        else:
            response = ( "🙏 Main Naman Darshan ka AI Sales Assistant hoon. Main aapko "
                        "available mandir details, Puja, Chadhava, Prasadam, Darshan aur Yatra services "
                        "samajhne aur booking mein help karta hoon. Astrology consultation ke liye bhi guide karta hoon.\n\n"
                        "Aap jo jankari chahte hain poochhiye.\nWebsite: https://namandarshan.com")
        st.session_state.pending_intent = ""

    # ============================
    # ASTRO EXPERT SELECTION
    # ============================
    elif (st.session_state.get("pending_intent") == "astro_select"
          and not any(term in low for term in
                      ("gruh shanti", "grih shanti", "griha shanti", "grah shanti", "graha shanti", "गृह शांति", "ग्रह शांति"))):
        response = handle_astro_selection(pending_q, lang)

    # ============================
    # KUNDALI / ASTROLOGY: EXPERT HANDOFF ONLY
    # ============================
    elif any(w in low for w in ["kundali", "kundli", "horoscope", "astrology", "astrologer", "astro", "jyotish", "janam patri", "birth chart", "कुंडली", "जन्म पत्री"]):
        response = get_astro_answer(pending_q, lang)

    # ============================
    # RITUAL PANDIT SEARCH (e.g. Gruh/Griha Shanti)
    # ============================
    elif any(role_word in low for role_word in ("pandit", "priest", "purohit", "पंडित", "पुरोहित")) and any(
        term in low for term in ("gruh shanti", "grih shanti", "griha shanti", "grah shanti", "graha shanti", "गृह शांति", "ग्रह शांति")
    ):
        response = _format_ritual_pandit_list(pending_q, lang)
        st.session_state.pending_intent = "astro_select"

    # ============================
    # USER ASKS FOR PANDIT / ASTRO EXPERT LIST
    # ============================
    elif (any(w in low for w in ["pandit list", "list of pandit", "astrologer list", "list of astrologer", "pandit dikhao", "pandit batao", "expert list", "पंडित सूची", "पंडित दिखाओ"])
          or (any(role_word in low for role_word in ("pandit", "पंडित")) and "book" not in low and "booking" not in low)) :
        response = _format_ritual_pandit_list(pending_q, lang)
        st.session_state.pending_intent = "astro_select"

    # ============================
    # BOOKING CONFIRMATION
    # ============================
    elif low.strip() in ["haan", "haan confirm", "confirm", "yes", "yes confirm"]:
        if st.session_state.get("pending_booking"):
            final_d = st.session_state.pending_booking
            try:
                save_lead(get_db(), "booking_leads", {
                    "type": final_d.get("type"),
                    "selected_expert": final_d.get("selected_expert"),
                    "name": final_d.get("name"),
                    "phone": final_d.get("phone"),
                    "date": final_d.get("date"),
                    "time": fmt_time()
                })
            except Exception:
                pass
            st.session_state.pending_booking = {}
            st.session_state.booking_data = {}
            st.session_state.pending_intent = ""
            st.session_state.last_temple = ""
            if lang == "english":
                response = (f"✅ Booking request confirmed\n\nService: {final_d.get('type')}\n"
                            f"Selected expert: {final_d.get('selected_expert', 'N/A')}\n"
                            f"Name: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
                            f"Mobile: {final_d.get('phone')}\n\n"
                            "Our team will coordinate the next steps. For assistance, contact:\n"
                            f"{SALES_WHATSAPP}")
            else:
                response = (f"✅ Booking request confirm ho gayi\n\nService: {final_d.get('type')}\n"
                            f"Chune hue Pandit ji: {final_d.get('selected_expert', 'N/A')}\n"
                            f"Naam: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
                            f"Mobile: {final_d.get('phone')}\n\n"
                            "Hamari team aage ki process ke liye aapse coordinate karegi. Help ke liye:\n"
                            f"{SALES_WHATSAPP}")
        else:
            response = "Please share the service you want to book first." if lang == "english" else "Pehle batayein aap kaunsi service book karna chahte hain."

    # ============================
    # DATABASE-FIRST ANSWERS
    # ============================
    else:
        explicit_booking = any(w in low for w in [
            "book", "booking", "place order", "order now", "proceed with booking",
            "book karna", "booking karni", "book karni", "karwana hai", "karwani hai"
        ])

        # Continue collecting details when a booking flow is already active.
        if st.session_state.get("pending_intent") == "booking":
            try:
                response = booking_reply(pending_q, lang)
            except Exception:
                response = ("Please share your Name, Date and Mobile Number."
                            if lang == "english" else "Apna Naam, Date aur Mobile Number bhejiye.")
        elif explicit_booking:
            st.session_state.pending_intent = "booking"
            try:
                response = booking_reply(pending_q, lang)
            except Exception:
                response = ("Please share your Name, Date and Mobile Number."
                            if lang == "english" else "Booking ke liye Naam, Date aur Mobile Number bhejiye.")
        else:
            response = get_location_catalog_answer(pending_q, lang)
            if response is None:
                response = database_service_answer(pending_q, lang)

        # ============================
        # GENERAL SALES ASSISTANT FALLBACK
        # ============================
        if response is None:
            if lang == "english":
                response = ("I can help you explore our services:\n\n"
                            "• Temple list and temple details\n• Puja services\n• Chadhava offerings\n"
                            "• Prasadam\n• Darshan services\n• Yatra information\n"
                            "• Kundali preparation through our astrology experts\n\n"
                            "Please mention a temple, service name, location or what you want to know.")
            else:
                response = ("Main aapko in services ki jankari de sakta hoon:\n\n"
                            "• Mandir list aur mandir details\n• Puja services\n• Chadhava\n"
                            "• Prasadam\n• Darshan services\n• Yatra information\n"
                            "• Astrology experts ke through Kundali service\n\n"
                            "Mandir, service ka naam, location ya apna sawal batayein.")

# SAVE MEMORY
# ============================

    save_memory(
        user_id,
        pending_q,
        response
    )

    for m in reversed(
        st.session_state.messages
    ):
        if m.get("content") == "__TYPING__":
            m["content"] = response
            m["time"] = fmt_time()
            break

    st.rerun()
# ---------------------------------------------------
# JAVASCRIPT INJECTION VIA SANDBOXED IFRAME
# ---------------------------------------------------
st.components.v1.html("""
<script>
(function() {
  var doc = window.parent.document;
  var win = window.parent;
  
  // Cleanup any leftover debug element
  var existingDiag = doc.getElementById('diag-box');
  if (existingDiag) existingDiag.remove();
  
  // Lock Streamlit containers to prevent page scroll
  function lockScrollContainers() {
    var selectors = [
      '.stApp', '.main',
      '[data-testid="stMain"]',
      '[data-testid="stAppViewContainer"]',
      '.block-container', '.appview-container'
    ];
    selectors.forEach(function(sel) {
      var el = doc.querySelector(sel);
      if (el) {
        el.style.overflow = 'hidden';
        el.style.height = '100vh';
        el.style.maxHeight = '100vh';
        el.scrollTop = 0;
      }
    });
    doc.body.scrollTop = 0;
    doc.documentElement.scrollTop = 0;
    win.scrollTo(0, 0);
  }
  
  // Reorder: put input section at BOTTOM of card
  function reorderCard() {
    // Commented out DOM mutation to prevent React DOM manipulation errors.
    // React loses references/event listeners when raw JS reparents/appends elements,
    // which caused the text input field to become completely non-responsive/un-typeable.
    /*
    var hBlock = doc.querySelector('[data-testid="stHorizontalBlock"]');
    if (!hBlock) return;
    var cardHead = doc.querySelector('.nd-card-head');
    if (!cardHead) return;
    var hBlockAncestor = hBlock;
    var targetParent = null;
    while (hBlockAncestor && hBlockAncestor !== doc.body) {
      var parent = hBlockAncestor.parentElement;
      if (!parent) break;
      if (parent.contains(cardHead) && parent.getAttribute('data-testid') === 'stVerticalBlock') {
        targetParent = parent;
        break;
      }
      hBlockAncestor = parent;
    }
    if (!targetParent) return;
    if (hBlockAncestor.parentElement === targetParent) {
      targetParent.appendChild(hBlockAncestor);
    }
    */
    scrollMsgs();
  }
  
  function scrollMsgs() {
    var msgs = doc.getElementById('nd-msgs');
    if (msgs) msgs.scrollTop = msgs.scrollHeight;
  }

  function init() {
    lockScrollContainers();
    reorderCard();
    scrollMsgs();
  }
  
  init();
  [50, 150, 350, 700, 1200, 2500].forEach(function(t) {
    win.setTimeout(init, t);
  });
  
  var pending = false;
  var observer = new win.MutationObserver(function() {
    lockScrollContainers();
    if (!pending) {
      pending = true;
      win.requestAnimationFrame(function() {
        reorderCard();
        scrollMsgs();
        pending = false;
      });
    }
  });
  observer.observe(doc.body, { childList: true, subtree: true });
  
  ['scroll', 'wheel', 'touchmove'].forEach(function(evt) {
    win.addEventListener(evt, function() {
      win.scrollTo(0, 0);
      doc.body.scrollTop = 0;
      doc.documentElement.scrollTop = 0;
    }, { passive: true });
  });
})();
</script>
""", height=0, width=0)
