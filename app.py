import streamlit as st
import uuid
import datetime
import re
import time
import json
import requests
from html.parser import HTMLParser
from urllib.parse import quote_plus, urlparse, urljoin
from memory import save_memory

# Service catalogue + official-site lookup helpers (all kept in app.py).
import threading
from typing import Any

_CACHE_LOCK = threading.Lock()
_MONGO_CACHE = {}
_CACHE_TTL = 1800
CATEGORY_COLLECTIONS = {
    "temples": ("temples", "temple"),
    "pujas": ("pujas", "puja", "puja2"),
    "chadhavas": ("chadhavas", "chadhava"),
    "prasadams": ("prasadams", "prasadam"),
    "darshans": ("darshans", "darshan"),
    "aartis": ("aartis", "aarti"),
    "yatra": ("Yatra_packages", "yatra_packages", "yatraPackages", "yatra_packages_catalog"),
}

CATEGORY_PATHS = {
    "pujas": "pujas", "chadhavas": "chadhavas", "prasadams": "prasadams",
    "darshans": "darshans", "aartis": "aartis", "yatra": "yatra",
}

CATEGORY_ALIASES = {
    "chadhavas": ("chadhava", "chadava", "offering", "offerings"),
    "prasadams": ("prasad", "prasadam", "laddu", "ladoo", "laddoo", "peda", "panchamrit"),
    "pujas": ("puja", "pooja", "ritual", "abhishek", "havan"),
    "aartis": ("aarti", "arti"),
    "darshans": ("darshan",),
    "yatra": ("yatra", "package", "tour", "pilgrimage"),
}

FIELD_GROUPS = {
    "title": ("name", "title", "displayName", "display_name", "packageName",
              "package_name", "serviceName", "service_name", "productName",
              "product_name", "puja_name", "templeName", "temple_name"),
    "destination": ("temple", "templeName", "temple_name", "temple_name_en",
                    "destination", "destinationName", "destination_name",
                    "shrine", "temple_slug", "templeSlug"),
    "location": ("location", "city", "state", "address", "region", "place"),
    "description": ("description", "about", "details", "longDescription",
                    "long_description", "shortDescription", "short_description",
                    "content", "summary", "excerpt", "inclusions", "features",
                    "ingredients", "items_included", "significance", "benefits",
                    "faq", "faqs"),
    "url": ("url", "link", "permalink", "product_url", "service_url", "slug"),
}

STOP_WORDS = {
    "temple", "temples", "mandir", "mandirs", "shri", "sri", "the", "ji",
    "at", "of", "in", "for", "and", "to", "a", "an", "is", "are", "ka",
    "ki", "ke", "mein", "me", "par", "wala", "wali", "please", "show",
    "tell", "me", "about", "details", "detail", "information", "info",
    "what", "which", "where", "when", "how", "need", "want", "give",
    "available", "list", "options", "online", "booking", "book", "service",
    "services", "prasadam", "prasad", "laddu", "ladoo", "laddoo", "puja",
    "pooja", "chadhava", "chadava", "darshan", "aarti", "arti", "yatra",
    "package", "packages", "timing", "timings", "time", "price", "cost", "fee",
    "much", "does", "do", "can", "could", "should", "would", "help", "thanks",
    "thank", "hello", "hi", "i", "we", "you", "your", "my", "our", "it",
    "this", "that", "from", "by", "order", "explain", "more", "was", "were",
    "on", "as", "be", "are", "is", "a", "an", "the", "to", "at", "and", "or",
    "with", "if", "please", "tell", "show", "give", "need", "want", "available",
    "ka", "ki", "ke", "hai", "hain", "mein", "me", "mujhe", "aap", "aapko",
    "batao", "bataiye", "chahiye", "kya", "kahan", "kab", "konsa", "kaunsa",
    "kaunse", "konse", "karna", "karni", "kar", "do",
}

def _plain(value: Any, limit: int = 2500) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            if str(k).lower() in ("_id", "id", "createdat", "updatedat", "__v"):
                continue
            txt = _plain(v, 500)
            if txt:
                parts.append(f"{k}: {txt}")
        return " ".join(parts)[:limit]
    if isinstance(value, (list, tuple, set)):
        return " ".join(_plain(v, 500) for v in list(value)[:20])[:limit]
    value = re.sub(r"<[^>]+>", " ", str(value))
    value = re.sub(r"_id:\s*[a-f0-9]{24};?", "", value, flags=re.I)
    return re.sub(r"\s+", " ", value).strip()[:limit]

def _clean_timing(timing) -> str:
    if not timing:
        return "Timing not available"
    if isinstance(timing, list):
        lines = []
        for item in timing[:5]:
            if isinstance(item, dict):
                label = _plain(item.get("label",""), 120)
                time_val = _plain(item.get("time",""), 160)
                if label and time_val:
                    lines.append(f"- **{label}**: {time_val}")
                elif time_val:
                    lines.append(f"- {time_val}")
        return "\n".join(lines) if lines else "Timing not available"
    if isinstance(timing, dict):
        label = _plain(timing.get("label",""), 120)
        time_val = _plain(timing.get("time",""), 160)
        return f"- **{label}**: {time_val}" if label else time_val or "Timing not available"
    return _plain(timing, 300)

def tokens(value: Any) -> list[str]:
    words = re.findall(r"[a-z0-9]+", _plain(value, 4000).lower())
    return [w for w in words if w not in STOP_WORDS and len(w) > 1]

def detect_category(query: str) -> str | None:
    low = str(query or "").lower()
    for category in ("chadhavas", "prasadams", "pujas", "aartis", "darshans", "yatra"):
        if any(re.search(r"\b" + re.escape(word) + r"\b", low)
               for word in CATEGORY_ALIASES[category]):
            return category
    return None

def _get(doc: dict, *keys: str) -> Any:
    for key in keys:
        value = doc.get(key)
        if value not in (None, "", [], {}):
            return value
    return ""

def title_of(doc: dict) -> str:
    return _plain(_get(doc, *FIELD_GROUPS["title"]), 240)

def destination_of(doc: dict) -> str:
    return _plain(_get(doc, *FIELD_GROUPS["destination"]), 240)

def _is_order_record(doc: dict) -> bool:
    if any(k in doc for k in ("payment", "totalAmount", "payment_status", "razorpay_payment_id")):
        return True
    return "items" in doc and not any(
        k in doc for k in ("packageName", "package_name", "itinerary", "destination",
                           "title", "temple_name", "templeName")
    )

def _load_collection(db, collection_name: str, limit: int = 500) -> list[dict]:
    key = (str(getattr(db, "name", "db")), collection_name)
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _MONGO_CACHE.get(key)
        if cached and now < cached[0]:
            return [dict(d) for d in cached[1]]
    try:
        docs = list(db[collection_name].find({}).limit(limit))
    except Exception:
        docs = []
    docs = [dict(d) for d in docs if isinstance(d, dict)]
    with _CACHE_LOCK:
        _MONGO_CACHE[key] = (now + _CACHE_TTL, docs)
    return [dict(d) for d in docs]

def load_category_records(db, category: str, limit: int = 500) -> list[dict]:
    """Merge every compatible collection alias instead of stopping at the first one."""
    if db is None:
        return []
    merged: list[dict] = []
    seen = set()
    for collection in CATEGORY_COLLECTIONS.get(category, ()):
        for doc in _load_collection(db, collection, limit):
            if category != "temples" and doc.get("isVisible", True) is False:
                continue
            if category == "yatra" and _is_order_record(doc):
                continue
            if not title_of(doc):
                continue
            key = (
                title_of(doc).casefold(),
                destination_of(doc).casefold(),
                _plain(_get(doc, "slug", "temple_slug", "templeSlug"), 200).casefold(),
            )
            if key not in seen:
                seen.add(key)
                merged.append(doc)
    return merged

def _score_overlap(query_tokens: set[str], text: str) -> float:
    if not query_tokens:
        return 0.0
    available = set(tokens(text))
    if not available:
        return 0.0
    matched = query_tokens & available
    return len(matched) / max(1, len(query_tokens))

def _destination_text(doc: dict) -> str:
    values = []
    for group in ("destination", "title"):
        for key in FIELD_GROUPS[group]:
            if doc.get(key) not in (None, "", [], {}):
                values.append(_plain(doc.get(key), 1500))
    for key in ("aliases", "otherNames", "other_names", "synonyms", "localName",
                "local_name", "deity", "temple_slug", "templeSlug"):
        if doc.get(key) not in (None, "", [], {}):
            values.append(_plain(doc.get(key), 1000))
    description = _get(doc, *FIELD_GROUPS["description"])
    if description:
        values.append(_plain(description, 1200))
    return " ".join(values)

def _extract_public_destination(text: str, query_tokens: set[str]) -> str:
    words = re.findall(r"[A-Za-z0-9]+", str(text or ""))
    selected = []
    seen = set()
    for word in words:
        key = word.lower()
        if key in query_tokens and key not in seen:
            seen.add(key)
            selected.append(word)
    return " ".join(selected).title()


def resolve_destination(query: str, db=None) -> dict | None:
    """Resolve a temple/destination using Mongo temple records and service records."""
    query_tokens = set(tokens(query))
    if not query_tokens:
        return None
    candidates: list[tuple[float, dict, str]] = []

    # First search the canonical temple collection.
    for doc in load_category_records(db, "temples"):
        name = title_of(doc)
        text = _destination_text(doc)
        score = _score_overlap(query_tokens, text)
        if score >= 0.50:
            canonical = name or destination_of(doc)
            candidates.append((score + 0.15, doc, canonical))

    # Then search product/service records. Their titles often carry the public
    # temple alias even when temple_name stores the formal deity/temple name.
    for category in CATEGORY_PATHS:
        for doc in load_category_records(db, category):
            text = _destination_text(doc)
            score = _score_overlap(query_tokens, text)
            if score >= 0.50:
                canonical = destination_of(doc) or title_of(doc)
                candidates.append((score, doc, canonical))

    if candidates:
        candidates.sort(key=lambda item: (item[0], len(tokens(item[2]))), reverse=True)
        score, doc, canonical = candidates[0]
        # If the query matched a product title but not its temple field, keep the
        # public destination phrase from the title rather than returning a product name.
        explicit_destination = destination_of(doc)
        if not explicit_destination:
            canonical = _extract_public_destination(title_of(doc), query_tokens) or canonical
        elif canonical and set(tokens(canonical)).isdisjoint(query_tokens):
            canonical = _extract_public_destination(title_of(doc), query_tokens) or canonical
        return {"name": canonical or _extract_public_destination(query, query_tokens),
                "location": _plain(_get(doc, *FIELD_GROUPS["location"]), 240),
                "record": doc, "source": "mongodb"}

    return None




# -------------------- Official Naman Darshan website lookup --------------------
# Service answers are grounded in the relevant official detail page. Search results
# are cached briefly to keep repeat questions fast; no service/product catalogue is
# hardcoded here.
_OFFICIAL_CACHE = {}
_OFFICIAL_CACHE_LOCK = threading.Lock()
_OFFICIAL_CACHE_TTL = 1200
_OFFICIAL_BASE = "https://namandarshan.com"
_OFFICIAL_CATEGORY_PATH = {
    "pujas": ("puja", "pujas"),
    "chadhavas": ("chadhava", "chadhavas"),
    "prasadams": ("prasadam", "prasadams"),
    "darshans": ("darshan", "darshans"),
    "aartis": ("aarti", "aartis"),
    "yatra": ("yatra", "packages"),
}
_OFFICIAL_CATEGORY_TERMS = {
    "pujas": ("puja", "pooja", "ritual", "abhishek", "havan"),
    "chadhavas": ("chadhava", "chadava", "offering"),
    "prasadams": ("prasadam", "prasad", "laddu", "ladoo", "laddoo"),
    "darshans": ("darshan", "guided"),
    "aartis": ("aarti", "arti"),
    "yatra": ("yatra", "package", "pilgrimage", "tour"),
}

class _OfficialHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.meta = {}
        self.text_parts = []
        self.paragraphs = []
        self._anchor_href = ""
        self._anchor_text = []
        self._in_title = False
        self._title_text = []
        self._in_paragraph = False
        self._paragraph_text = []
        self._script_type = ""
        self._script_text = []
        self.jsonld = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            val = attrs.get("content") or ""
            if key and val:
                self.meta[key] = val
        elif tag == "a":
            self._anchor_href = attrs.get("href") or ""
            self._anchor_text = []
        elif tag == "title":
            self._in_title = True
            self._title_text = []
        elif tag == "p":
            self._in_paragraph = True
            self._paragraph_text = []
        elif tag == "script":
            self._script_type = (attrs.get("type") or "").lower()
            self._script_text = []

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor_href:
            self.links.append((self._anchor_href, " ".join(self._anchor_text).strip()))
            self._anchor_href = ""
            self._anchor_text = []
        elif tag == "title":
            self._in_title = False
        elif tag == "p":
            value = " ".join(self._paragraph_text).strip()
            if value:
                self.paragraphs.append(value)
            self._in_paragraph = False
        elif tag == "script":
            if "ld+json" in self._script_type and self._script_text:
                self.jsonld.append("".join(self._script_text))
            self._script_type = ""
            self._script_text = []

    def handle_data(self, data):
        value = " ".join((data or "").split())
        if not value:
            return
        if self._script_type:
            self._script_text.append(data)
            return
        if self._anchor_href:
            self._anchor_text.append(value)
        if self._in_title:
            self._title_text.append(value)
        if self._in_paragraph:
            self._paragraph_text.append(value)
        self.text_parts.append(value)


def _official_clean(value, limit=1800):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def _official_jsonld(parser):
    found = []
    def walk(node):
        if isinstance(node, dict):
            found.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    for raw in parser.jsonld:
        try:
            walk(json.loads(raw))
        except Exception:
            continue
    product = next((x for x in found if any(
        typ.lower() in {"product", "service", "touristtrip", "trip"}
        for typ in ([x.get("@type")] if isinstance(x.get("@type"), str)
                    else x.get("@type", []) if isinstance(x.get("@type"), list) else [])
    )), {})
    offers = product.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    return product, offers


def _official_parse_page(html):
    parser = _OfficialHTMLParser()
    parser.feed(html or "")
    product, offers = _official_jsonld(parser)
    title = _official_clean(
        product.get("name") or parser.meta.get("og:title") or
        parser.meta.get("twitter:title") or " ".join(parser._title_text), 240
    )
    description = _official_clean(
        product.get("description") or parser.meta.get("og:description") or
        parser.meta.get("description") or parser.meta.get("twitter:description"), 1400
    )
    price = offers.get("price") or offers.get("lowPrice") or parser.meta.get("product:price:amount") or ""
    currency = offers.get("priceCurrency") or parser.meta.get("product:price:currency") or ""
    if price:
        price = (str(currency) + " " if currency else "₹ ") + str(price)
    visible = _official_clean(" ".join(parser.text_parts), 15000)
    return {
        "title": title, "description": description, "price": price,
        "links": parser.links, "paragraphs": parser.paragraphs,
        "visible": visible, "product": product,
        "meta": parser.meta,
    }


def _official_fetch(url, timeout=4):
    parsed = urlparse(url)
    if parsed.netloc.lower() not in {"namandarshan.com", "www.namandarshan.com"}:
        return None
    try:
        response = requests.get(
            url, timeout=timeout, headers={"User-Agent": "NamanDarshanServiceAssistant/1.0"}
        )
        if response.status_code != 200 or "text/html" not in response.headers.get("Content-Type", ""):
            return None
        return _official_parse_page(response.text)
    except Exception as exc:
        print(f"[official-site] fetch failed: {type(exc).__name__}")
        return None


def _official_relevant_path(url, category):
    path = urlparse(url).path.strip("/").lower()
    if not path or path in {"puja", "pujas", "prasadam", "prasadams", "chadhava",
                            "chadhavas", "darshan", "darshans", "aarti", "aartis",
                            "yatra", "packages"}:
        return False
    allowed = _OFFICIAL_CATEGORY_PATH.get(category, ())
    return any(path.startswith(prefix + "/") for prefix in allowed)


def _official_site_search(category, query="", destination="", limit=6):
    """Search official WordPress/site archive pages and return matching detail-page docs."""
    key = (str(category), re.sub(r"\s+", " ", str(query or "")).strip().lower(),
           re.sub(r"\s+", " ", str(destination or "")).strip().lower(), int(limit))
    now = time.time()
    with _OFFICIAL_CACHE_LOCK:
        cached = _OFFICIAL_CACHE.get(key)
        if cached and now - cached[0] < _OFFICIAL_CACHE_TTL:
            return [dict(x) for x in cached[1]]

    q_tokens = set(tokens(query))
    d_tokens = set(tokens(destination))
    category_terms = set(_OFFICIAL_CATEGORY_TERMS.get(category, ()))
    # Remove generic category words from product matching, but retain item/destination words.
    item_tokens = q_tokens - category_terms - {"temple", "mandir", "online", "booking", "book",
                                                "please", "details", "info", "information",
                                                "tell", "show", "me", "about", "the", "for"}
    search_text = " ".join(x for x in (destination, query) if x).strip()
    if not search_text:
        search_text = " ".join(_OFFICIAL_CATEGORY_TERMS.get(category, ()))
    category_paths = _OFFICIAL_CATEGORY_PATH.get(category, ())

    candidate_scores = {}
    archive_urls = [_OFFICIAL_BASE + "/" + p for p in category_paths[:1]]
    search_urls = []
    if search_text:
        search_urls.append(_OFFICIAL_BASE + "/?s=" + quote_plus(search_text))
        # A compact query helps WordPress search when a full natural-language question is used.
        compact = " ".join((list(d_tokens)[:4] + list(item_tokens)[:5]))
        if compact and compact.lower() != search_text.lower():
            search_urls.append(_OFFICIAL_BASE + "/?s=" + quote_plus(compact))

    for page_url in search_urls + archive_urls:
        parsed_page = _official_fetch(page_url, timeout=4)
        if not parsed_page:
            continue
        for href, anchor_text in parsed_page["links"]:
            full_url = urljoin(page_url, href)
            if not _official_relevant_path(full_url, category):
                continue
            if urlparse(full_url).netloc.lower() not in {"namandarshan.com", "www.namandarshan.com"}:
                continue
            candidate_text = (anchor_text + " " + urlparse(full_url).path.replace("-", " ")).lower()
            c_tokens = set(tokens(candidate_text))
            if d_tokens:
                d_score = len(d_tokens & c_tokens) / max(1, len(d_tokens))
                if d_score < 0.5:
                    continue
            else:
                d_score = 1.0
            item_score = len(item_tokens & c_tokens) / max(1, len(item_tokens)) if item_tokens else 0.0
            q_score = len(q_tokens & c_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
            score = d_score * 6 + item_score * 8 + q_score * 2
            if score > candidate_scores.get(full_url, 0):
                candidate_scores[full_url] = score

    # If WordPress search didn't yield cards, category archive links may still provide them.
    ranked_urls = [url for url, score in sorted(candidate_scores.items(),
                    key=lambda item: item[1], reverse=True)[:max(limit * 2, 8)]]
    docs = []
    for url in ranked_urls:
        page = _official_fetch(url, timeout=4)
        if not page:
            continue
        title = page["title"] or _official_clean(urlparse(url).path.split("/")[-1].replace("-", " "), 220)
        full_text = page["visible"].lower()
        title_text = title.lower()
        d_score = len(d_tokens & set(tokens(title + " " + url))) / max(1, len(d_tokens)) if d_tokens else 1.0
        if d_tokens and d_score < 0.5:
            continue
        item_score = len(item_tokens & set(tokens(title + " " + page["description"]))) / max(1, len(item_tokens)) if item_tokens else 0.0
        # Keep a specific service/product page, not a general temple page.
        if item_tokens and item_score == 0 and not any(term in title_text for term in category_terms):
            continue

        description = page["description"]
        if not description or len(description) < 45:
            scored_paragraphs = []
            for paragraph in page["paragraphs"]:
                clean = _official_clean(paragraph, 900)
                if len(clean) < 45 or len(clean) > 950:
                    continue
                p_tokens = set(tokens(clean))
                score = len((item_tokens | d_tokens) & p_tokens)
                scored_paragraphs.append((score, clean))
            scored_paragraphs.sort(key=lambda x: x[0], reverse=True)
            description = " ".join(p for _, p in scored_paragraphs[:2]) or page["visible"][:650]

        product = page["product"] or {}
        doc = {
            "name": title, "title": title,
            "temple_name": destination or _official_clean(urlparse(url).path.split("/")[-1].replace("-", " "), 160),
            "location": _official_clean(product.get("areaServed") or "", 200),
            "description": _official_clean(description, 900),
            "price": page["price"],
            "ingredients": _official_clean(product.get("ingredients") or "", 300),
            "url": url, "_official_source": True, "_official_category": category,
        }
        docs.append((candidate_scores.get(url, 0) + item_score * 3, doc))
        if len(docs) >= limit:
            break

    docs.sort(key=lambda x: x[0], reverse=True)
    result = [doc for _, doc in docs]
    with _OFFICIAL_CACHE_LOCK:
        _OFFICIAL_CACHE[key] = (now, [dict(x) for x in result])
    return result

# ---------------------------------------------------------------------------


def search_services(db, category: str, query: str = "", destination: str = "",
                    list_request: bool = False, limit: int = 8) -> list[dict]:
    """Search official Naman Darshan detail pages first, then matching Mongo records."""
    official_docs = []
    try:
        official_docs = _official_site_search(
            category, query=query, destination=destination, limit=min(limit, 8)
        )
    except Exception as exc:
        print(f"[official-site] search failed: {type(exc).__name__}")

    records = load_category_records(db, category)
    d_tokens = set(tokens(destination))
    q_tokens = set(tokens(query))
    ranked = []
    for doc in records:
        dest = destination_of(doc)
        searchable = " ".join(
            _plain(doc.get(k), 2500) for k in
            ("name", "title", "displayName", "display_name", "packageName",
             "package_name", "serviceName", "service_name", "productName",
             "product_name", "temple", "templeName", "temple_name",
             "destination", "destinationName", "destination_name", "temple_slug",
             "templeSlug", "location", "city", "state", "address", "description",
             "about", "details", "longDescription", "content", "ingredients",
             "features", "inclusions", "slug", "url", "permalink")
        ).lower()
        available = set(tokens(searchable))
        destination_score = (len(d_tokens & available) / len(d_tokens)) if d_tokens else 1.0
        if d_tokens and destination_score < 0.50:
            continue
        query_score = len(q_tokens & available) if q_tokens else 0
        if q_tokens and query_score == 0:
            continue
        explicit_dest = set(tokens(dest))
        score = destination_score * 10 + query_score
        if d_tokens and d_tokens.issubset(explicit_dest):
            score += 5
        ranked.append((score, doc))
    ranked.sort(key=lambda item: item[0], reverse=True)
    mongo_docs = [doc for _, doc in ranked[:limit]]

    combined, seen = [], set()
    for doc in official_docs + mongo_docs:
        url = str(doc.get("url") or doc.get("permalink") or "")
        identity = (str(_doc_title(doc) or "").strip().lower(), url.lower())
        if identity in seen:
            continue
        seen.add(identity)
        combined.append(doc)
        if len(combined) >= limit:
            break
    return combined

def find_selected_detail(record: dict, query: str) -> str | None:
    """Find a selected service's answer for timing/price/ingredients/delivery follow-ups."""
    low = str(query or "").lower()
    cues = {
        "timing": ("timing", "time", "hours", "open", "close", "kab", "samay", "schedule"),
        "price": ("price", "cost", "fee", "amount", "rate", "kitna", "keemat"),
        "ingredients": ("ingredient", "contains", "made of", "made from", "samagri", "kis se"),
        "delivery": ("delivery", "shipping", "deliver", "pahunch", "bhej"),
        "location": ("location", "address", "where", "kahan"),
        "duration": ("duration", "how long", "kitna time"),
    }
    kind = next((key for key, words in cues.items() if any(w in low for w in words)), None)
    if not kind:
        return None
    fields = {
        "timing": ("timing", "darshan_timings", "templeTimings", "pujaTiming",
                   "darshan_time", "schedule", "openingHours", "opening_hours"),
        "price": ("price", "amount", "fee", "cost", "priceRange", "price_range"),
        "ingredients": ("ingredients", "samagri", "contents", "items_included"),
        "delivery": ("delivery", "delivery_info", "shipping", "fulfilment", "fulfillment"),
        "location": ("location", "address", "city", "state"),
        "duration": ("duration", "timeRequired", "time_required"),
    }[kind]
    value = _get(record, *fields)
    if value:
        if kind == "timing":
            return f"**Timing:**\n{_clean_timing(value)}"
        return f"**{kind.title()}:** {_plain(value, 1000)}"
    description = _plain(_get(record, "description", "details", "about", "content", "faqs"), 6500)
    sentences = re.split(r"(?<=[.!?])\s+|(?<=\?)\s+", description)
    matches = [sentence.strip() for sentence in sentences
               if any(word in sentence.lower() for word in cues[kind])
               and len(sentence.strip()) > 25]
    if matches:
        return " ".join(matches[:3])[:1000]
    return (
        "The current listing does not specify this detail. Our team can confirm it before you place an order."
        if kind else None
    )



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
# Service conversation context (safe defaults for fresh Streamlit sessions).
for _key, _default in {
    "pending_intent": "", "last_temple": "", "last_temple_match": "",
    "service_context": "", "service_options": [], "selected_service_record": None,
    "pending_service_category": "",
}.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default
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

    # Resolve destination names from the live Mongo catalogue/service records.
    # No static temple-name list is maintained in the application.
    try:
        destination_words = _temple_identity_tokens(pending_q)
        resolved = resolve_destination(pending_q, get_db()) if len(destination_words) >= 2 else None
        if resolved and resolved.get("name"):
            d["destination"] = str(resolved["name"])
    except Exception as exc:
        print(f"[app] Destination resolver skipped: {type(exc).__name__}")

    # Discover any other exact temple name from the connected catalogue once per session.
    try:
        if "temple_name_catalog" not in st.session_state:
            db = get_db()
            catalog = []
            if db is not None:
                for collection_name in ("temples", "temple"):
                    try:
                        for doc in db[collection_name].find(
                            {}, {"name": 1, "templeName": 1, "temple_name": 1, "_id": 0}
                        ).limit(1500):
                            name = doc.get("name") or doc.get("templeName") or doc.get("temple_name")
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
        "specializations": 1, "services": 1, "servicesOffered": 1, "bio": 1,
        "experienceYears": 1, "consultationExperience": 1, "experience": 1,
        "featured": 1, "displayOrder": 1,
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
        services_value = doc.get("servicesOffered") or doc.get("services") or []
        if isinstance(services_value, dict):
            services_text = " ".join(str(v) for v in services_value.values())
        elif isinstance(services_value, (list, tuple, set)):
            services_text = " ".join(map(str, services_value))
        else:
            services_text = str(services_value)
        searchable = (role + " " + expertise_text + " " + services_text + " " + bio_text).lower()

        applying_for = str(doc.get("applyingFor", "") or "").strip().lower()
        is_astro = any(x in searchable for x in
                       ("astrolog", "jyotish", "kundli", "kundali", "horoscope", "numerolog"))
        is_ritual_pandit = any(x in searchable for x in
                               ("pandit", "priest", "purohit", "pujari", "vedic ritual",
                                "puja", "havan", "yagya", "yajna", "shanti", "katha",
                                "griha pravesh", "wedding ritual", "bhoomi pujan"))
        if include_ritual:
            if not is_ritual_pandit:
                continue
            # If the profile explicitly declares its application role, respect
            # that role; do not treat an astrologer-only profile as a Pandit.
            if applying_for and not any(role in applying_for for role in
                                        ("pandit", "purohit", "priest", "both")):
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
            "name": doc.get("displayName") or doc.get("fullName") or doc.get("name") or "Pandit",
            "bio": doc.get("bio", ""),
            "expertise": expertise_value,
            "services_offered": services_value if isinstance(services_value, (list, tuple, set)) else [services_value] if services_value else [],
            "applying_for": doc.get("applyingFor", ""),
            "featured": doc.get("featured", False),
            "display_order": doc.get("displayOrder", 999),
            "experience": next((doc.get(key) for key in ("experienceYears", "consultationExperience", "experience") if doc.get(key) not in (None, "")), ""),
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
            offered = profile.get("services_offered") or []
            if not isinstance(offered, (list, tuple, set)):
                offered = [offered]
            haystack = (str(exp) + " " + " ".join(map(str, offered)) + " " + str(profile.get("bio", ""))).lower()
            if any(term in haystack for term in needles):
                matched.append(profile)
        public_profiles = matched

    public_profiles.sort(key=lambda p: (
        str(p.get("availability", "")).lower() not in ("online", "available"),
        p["name"].lower()
    ))
    return public_profiles

def _top_four_pandit_profiles(profiles):
    """Choose up to four public profiles, prioritizing availability and experience."""
    def experience_score(profile):
        value = str(profile.get("experience") or "")
        match = re.search(r"\d+(?:\.\d+)?", value)
        try:
            return float(match.group()) if match else 0.0
        except (TypeError, ValueError):
            return 0.0

    return sorted(
        profiles,
        key=lambda profile: (
            not bool(profile.get("featured", False)),
            str(profile.get("availability", "")).strip().lower()
            not in ("online", "available"),
            -experience_score(profile),
            int(profile.get("display_order") or 999),
            str(profile.get("name", "")).lower(),
        ),
    )[:4]


def _pandit_list_card_lines(profiles, purpose=None):
    """Compact Pandit display: name, experience and relevant ritual specialization only."""
    lines = []
    for index, profile in enumerate(profiles, 1):
        # Show the profile's actual specialization first. Services offered are
        # only a fallback when the profile has no specialization field.
        expertise = profile.get("expertise") or profile.get("services_offered") or "Vedic rituals"
        if isinstance(expertise, dict):
            expertise = list(expertise.values())
        if isinstance(expertise, (list, tuple, set)):
            expertise_items = [str(value).strip() for value in expertise if str(value).strip()]
            expertise = ", ".join(expertise_items[:4])
        expertise = re.sub(r"\s+", " ", str(expertise)).strip()

        experience = profile.get("experience")
        if experience:
            experience_text = str(experience).strip()
            if not re.search(r"\byears?\b", experience_text, re.I):
                experience_text += " years"
        else:
            experience_text = "Not listed"

        lines.append(f"{index}. **{profile['name']}**")
        lines.append(f"   ✨ Experience: {experience_text}")
        lines.append(f"   🪔 Specialization: {expertise}")
        lines.append("")
    return lines


def _format_astro_pandit_list(lang, purpose=None, limit=4):
    profiles = get_public_astro_pandits(purpose=purpose)
    profiles = _top_four_pandit_profiles(profiles)[:limit]
    st.session_state.astro_pandit_options = profiles
    if not profiles:
        if lang == "english":
            message = (f"🙏 No published expert profile matching {purpose.title()} could be verified right now. "
                       if purpose else "🙏 No published astrology expert profile could be verified right now. ")
            return message + f"Please visit the official page: {ASTRO_OFFICIAL_LINK}"
        message = (f"🙏 {purpose.title()} se matching koi published expert profile verify nahi ho payi. "
                   if purpose else "🙏 Abhi koi published astrology expert profile verify nahi ho payi. ")
        return message + f"Official page dekhiye: {ASTRO_OFFICIAL_LINK}"

    lines = _pandit_list_card_lines(profiles)
    if lang == "english":
        intro = (f"🙏 **Pandits for {purpose.title()}**" if purpose else "🙏 **Our Featured Pandits**")
        ending = (
            "\nView more available Pandits on the official Naman Darshan page: "
            f"{ASTRO_OFFICIAL_LINK}"
            "\n\nReply with the Pandit's number or name to select."
        )
    else:
        intro = (f"🙏 **{purpose.title()} ke liye Pandits**" if purpose else "🙏 **Hamare Featured Pandits**")
        ending = (
            "\nAur Pandits ke liye Naman Darshan ka official page dekhein: "
            f"{ASTRO_OFFICIAL_LINK}"
            "\n\nPandit ji ko select karne ke liye unka number ya naam bhejein."
        )
    return intro + "\n\n" + "\n".join(lines).rstrip() + ending


def _extract_pandit_purpose(user_query):
    low = str(user_query or "").lower()
    known_purposes = (
        "mahamrityunjaya jaap", "satyanarayan katha", "griha pravesh", "grih pravesh",
        "gruh pravesh", "rudrabhishek", "navgraha puja", "navagraha puja",
        "vastu shanti", "bhoomi pujan", "wedding rituals", "marriage rituals",
        "bhagwat katha", "naamkaran", "mundan", "shradh", "shraadh",
        "gruh shanti", "grih shanti", "griha shanti", "grah shanti", "graha shanti",
        "havan", "yagya", "yajna", "puja", "pooja", "ritual"
    )
    for purpose in known_purposes:
        if re.search(r"\b" + re.escape(purpose) + r"\b", low):
            return purpose.title()
    cleaned = re.sub(r"\b(please|i|need|want|book|booking|a|an|the|pandit|ji|for|to|arrange|me|mujhe|mere|meri|mera|chahiye|karna|karni|karo|hai|hain|ke|ki|ka|liye|liya)\b", " ", low)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,!?:-")
    return cleaned.title() if cleaned else None


def _format_ritual_pandit_list(user_query, lang):
    """Show four public, featured ritual Pandits; fill a short purpose match with other eligible profiles."""
    purpose = _extract_pandit_purpose(user_query)
    matched = get_public_astro_pandits(purpose=purpose, include_ritual=True) if purpose else []
    exact_match = bool(matched)
    all_profiles = _top_four_pandit_profiles(matched)
    if len(all_profiles) < 4:
        remaining = _top_four_pandit_profiles(get_public_astro_pandits(include_ritual=True))
        seen = {str(p.get("name", "")).strip().lower() for p in all_profiles}
        for profile in remaining:
            key = str(profile.get("name", "")).strip().lower()
            if key not in seen:
                all_profiles.append(profile)
                seen.add(key)
            if len(all_profiles) == 4:
                break
    all_profiles = all_profiles[:4]
    st.session_state.astro_pandit_options = all_profiles
    st.session_state.pandit_booking_purpose = purpose or str(user_query or "").strip()

    if not all_profiles:
        if lang == "english":
            return ("🙏 No public Pandit profiles are available right now. "
                    f"Please visit the official Naman Darshan page: {ASTRO_OFFICIAL_LINK}")
        return ("🙏 Abhi public Pandit profiles available nahi hain. "
                f"Official Naman Darshan page dekhein: {ASTRO_OFFICIAL_LINK}")

    lines = _pandit_list_card_lines(all_profiles, purpose=purpose)
    if lang == "english":
        intro = f"🙏 **Pandits for {purpose}**" if purpose and exact_match else "🙏 **Featured Pandits**"
        ending = "\n\nSelect a Pandit by sending the number or name."
    else:
        intro = f"🙏 **{purpose} ke liye Pandits**" if purpose and exact_match else "🙏 **Featured Pandits**"
        ending = "\n\nPandit ji ko number ya naam se select karein."
    return intro + "\n\n" + "\n".join(lines).rstrip() + ending

def _format_selected_astro_pandit(profile, lang):
    expertise = profile.get("expertise", "")
    if isinstance(expertise, dict):
        expertise = ", ".join(str(x) for x in expertise.values())
    elif isinstance(expertise, (list, tuple, set)):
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
        if st.session_state.get("pending_intent") == "pandit_select":
            st.session_state.selected_astro_pandit_type = "pandit"
            purpose = st.session_state.get("pandit_booking_purpose") or "Pandit service"
            st.session_state.booking_data = {
                "type": "Pandit Booking",
                "service_category": "Pandit Booking",
                "selected_service": str(purpose),
                "selected_temple": "",
                "service_details": f"Pandit arrangement requested for: {purpose}",
                "selected_expert": selected["name"],
            }
            st.session_state.pending_intent = "pandit_booking_offer"
            exp = selected.get("experience") or "Not listed"
            offered = selected.get("services_offered") or selected.get("expertise") or "Vedic rituals"
            if isinstance(offered, (list, tuple, set)):
                offered = ", ".join(map(str, list(offered)[:4]))
            if lang == "english":
                return (f"🙏 **Selected Pandit: {selected['name']}**\n"
                        f"Experience: {exp}\nSpecialization: {offered}\n\n"
                        "Would you like to book this Pandit? Reply **YES** to continue.")
            return (f"🙏 **Selected Pandit: {selected['name']}**\n"
                    f"Experience: {exp}\nSpecialization: {offered}\n\n"
                    "Kya aap in Pandit ji ko book karna chahenge? Aage badhne ke liye **HAAN** likhein.")
        st.session_state.selected_astro_pandit_type = "astro"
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
    return str(
        doc.get("name") or doc.get("title") or doc.get("displayName") or doc.get("display_name")
        or doc.get("packageName") or doc.get("package_name") or doc.get("serviceName")
        or doc.get("service_name") or doc.get("productName") or doc.get("product_name")
        or doc.get("puja_name") or doc.get("templeName") or doc.get("temple_name") or ""
    )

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

def _is_pandit_booking_request(text):
    low = str(text or "").lower()
    explicit_phrase = bool(re.search(r"\b(pandit booking|book pandit|booking pandit|pandit chahiye|pandit arrange|need a pandit|hire a pandit)\b", low))
    natural_phrase = "pandit" in low and any(term in low for term in ("book", "booking", "chahiye", "karna", "karni", "arrange", "need", "hire"))
    return explicit_phrase or natural_phrase


def _service_category(text):
    """Detect a requested service before the generic word 'temple/mandir'."""
    low = str(text or "").lower()
    if any(w in low for w in ["chadhava", "chadava", "offering"]):
        return "chadhavas"
    if any(w in low for w in ["prasad", "prasadam", "laddu", "ladoo", "laddoo", "peda", "panchamrit", "panchamirtham"]):
        return "prasadams"
    if any(w in low for w in ["puja", "pooja", "ritual", "abhishek", "havan"]):
        return "pujas"
    if any(w in low for w in ["aarti", "arti"]):
        return "aartis"
    if any(w in low for w in ["darshan"]):
        return "darshans"
    if any(w in low for w in ["yatra", "package", "tour", "pilgrimage"]):
        return "yatra"
    if any(w in low for w in ["temple", "temples", "mandir"]):
        return "temples"
    return None

def _is_list_request(text):
    low = text.lower()
    return (any(w in low for w in ["list", "all", "available", "show", "batao", "dikhao", "kaunse", "konse", "what do you have", "options", "anything else", "other", "aur kya", "kya kya"])
            or bool(re.search(r"\b(in|of)\s+[a-z]", low)))


def _service_categories_requested(text):
    low = text.lower()
    patterns = {
        "pujas": r"\b(puja|pujas|pooja|poojas|ritual)\b",
        "chadhavas": r"\b(chadhava|chadhavas|chadava|offering|offerings)\b",
        "prasadams": r"\b(prasad|prasadam|prasadams|laddu|ladoo|laddoo|peda|panchamrit|panchamirtham)\b",
        "darshans": r"\b(darshan|darshans)\b",
        "aartis": r"\b(aarti|aartis|arti)\b",
        "yatra": r"\b(yatra|packages?|tour|pilgrimage)\b",
    }
    return [category for category, pattern in patterns.items() if re.search(pattern, low)]

def _is_order_record(doc):
    # packages.json currently contains order transactions (items/totalAmount/payment), not a Yatra catalogue.
    return any(k in doc for k in ["payment", "totalAmount"]) or (
        "items" in doc and not any(k in doc for k in ["packageName", "itinerary", "destination", "title"])
    )

def _service_field(doc, *keys):
    # Mongo archives contain both camelCase and snake_case variants.
    aliases = {
        "temple": ("temple_name", "templeName", "destination", "destinationName", "destination_name"),
        "templeName": ("temple_name", "temple", "destination"),
        "temple_name": ("templeName", "temple", "destination"),
        "destination": ("destinationName", "destination_name", "temple_name", "templeName", "temple"),
        "description": ("longDescription", "long_description", "content", "summary", "excerpt"),
        "details": ("longDescription", "long_description", "content", "summary"),
        "price": ("amount", "fee", "cost", "priceRange", "price_range"),
        "timing": ("darshan_timings", "templeTimings", "pujaTiming", "darshan_time", "schedule"),
        "duration": ("timeRequired", "time_required"),
        "url": ("permalink", "service_url", "product_url", "link"),
    }
    expanded = []
    for key in keys:
        expanded.append(key)
        expanded.extend(aliases.get(key, ()))
    for key in expanded:
        value = doc.get(key)
        if value not in (None, "", [], {}):
            return value
    return ""


def _format_service_doc(category, doc, lang, include_prompt=True):
    title = _doc_title(doc) or _clean_text(_service_field(doc, "type", "serviceName"), 180) or "Service"
    temple = _service_field(doc, "temple", "templeName", "temple_name", "destination", "destinationName")
    location = _service_field(doc, "location", "state", "city", "address")
    description = _service_field(doc, "description", "about", "details", "longDescription", "content", "summary")
    duration = _service_field(doc, "duration", "timeRequired", "time_required")
    timing = _service_field(doc, "timing", "darshan_timings", "templeTimings", "pujaTiming", "darshan_time")
    price = _service_field(doc, "price", "amount", "fee", "entry_fee", "entryFee", "cost")
    label = {
        "temples": "Temple", "pujas": "Puja", "chadhavas": "Chadhava",
        "prasadams": "Prasadam", "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra package"
    }.get(category, "Service")
    parts = [f"🙏 **{label}: {title}**"]
    if temple and str(temple).strip().lower() != title.strip().lower():
        parts.append(f"Temple/Destination: {_clean_text(temple, 180)}")
    if location:
        parts.append(f"Location: {_clean_text(location, 180)}")
    if duration:
        parts.append(f"Duration: {_clean_text(duration, 180)}")
    if timing:
        parts.append(f"Timing: {_clean_text(timing, 220)}")
    if price != "":
        parts.append(f"Price: {_clean_text(price, 140)}")
    if description:
        parts.append(f"Details: {_clean_text(description, 360)}")
    for field, label_text in (
        ("ingredients", "Ingredients"), ("items_included", "Included"),
        ("inclusions", "Inclusions"), ("delivery_info", "Delivery"),
        ("weight", "Weight"), ("significance", "Significance"),
    ):
        value = _service_field(doc, field)
        if value:
            parts.append(f"{label_text}: {_clean_text(value, 180)}")
    url = _service_field(doc, "url", "permalink", "service_url", "product_url", "link")
    if url and "namandarshan.com" in str(url).lower():
        parts.append(f"Official details: {url}")
    if include_prompt:
        parts.append("\nIf you want to proceed, say 'book this service'." if lang == "english"
                     else "\nAgar aap booking karna chahte hain, 'book this service' likhein.")
    return "\n".join(parts)



def _temple_plain_description(temple_doc, limit=420):
    value = _service_field(temple_doc, "description", "about", "details")
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return _clean_text(value, limit)


def _temple_detail_answer(temple_doc, lang):
    name = _doc_title(temple_doc) or "Temple"
    location = _service_field(temple_doc, "location", "address", "state", "city")
    description = _temple_plain_description(temple_doc, 460)
    schedules = temple_doc.get("darshanSchedule") or []
    if isinstance(schedules, dict):
        schedules = [schedules]
    schedule_lines = []
    for item in schedules[:3]:
        if isinstance(item, dict):
            label = item.get("label") or "Schedule"
            timing = item.get("time") or item.get("timing") or ""
            if timing:
                schedule_lines.append(f"• {label}: {_clean_text(timing, 180)}")
    visitor = temple_doc.get("visitorGuide") or []
    if isinstance(visitor, dict):
        visitor = [visitor]
    guide_lines = []
    for item in visitor[:2]:
        if isinstance(item, dict) and (item.get("title") or item.get("text")):
            guide_lines.append(f"• {item.get('title', 'Visitor information')}: {_clean_text(item.get('text', ''), 160)}")
    if lang == "english":
        parts = [f"🙏 **{name}**"]
        if location:
            parts.append(f"Location: {_clean_text(location, 160)}")
        if description:
            parts.append(f"About: {description}")
        if schedule_lines:
            parts.append("Temple schedule:\n" + "\n".join(schedule_lines))
        if guide_lines:
            parts.append("Visitor information:\n" + "\n".join(guide_lines))
        parts.append("\nWould you like to explore Yatra, Darshan, Puja, Chadhava, Prasadam or Aarti?")
    else:
        parts = [f"🙏 **{name}**"]
        if location:
            parts.append(f"Location: {_clean_text(location, 160)}")
        if description:
            parts.append(f"Jankari: {description}")
        if schedule_lines:
            parts.append("Mandir schedule:\n" + "\n".join(schedule_lines))
        if guide_lines:
            parts.append("Yatri jankari:\n" + "\n".join(guide_lines))
        parts.append("\nAap Yatra, Darshan, Puja, Chadhava, Prasadam ya Aarti mein se kya dekhna chahenge?")
    return "\n\n".join(parts)


def _temple_category_fallback(category, temple_doc, temple_name, lang):
    """Use the selected temple's own description, schedules, FAQs and visitor guide as a helpful fallback."""
    if not temple_doc:
        return None
    name = _doc_title(temple_doc) or temple_name or "this temple"
    schedules = temple_doc.get("darshanSchedule") or []
    if isinstance(schedules, dict):
        schedules = [schedules]
    faqs = temple_doc.get("faqs") or []
    if isinstance(faqs, dict):
        faqs = [faqs]
    visitor = temple_doc.get("visitorGuide") or []
    if isinstance(visitor, dict):
        visitor = [visitor]
    desc = _temple_plain_description(temple_doc, 380)

    terms = {
        "yatra": ("yatra", "pilgrim", "registration", "route", "trek", "distance", "road", "ropeway", "season", "access"),
        "darshans": ("darshan", "timing", "hours", "open", "season", "sanctum"),
        "pujas": ("puja", "pooja", "worship", "ritual", "deity", "shiva", "goddess", "offering", "abhishek"),
        "chadhavas": ("chadhava", "offering", "flag", "dhwaja", "bhog", "flowers", "rice"),
        "prasadams": ("prasad", "prasadam", "rice", "potato", "bhog"),
        "aartis": ("aarti", "arti", "ritual schedule"),
    }.get(category, ())

    snippets = []
    if category in ("darshans", "aartis"):
        for item in schedules:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or "")
            timing = item.get("time") or item.get("timing") or ""
            if timing and any(term in label.lower() for term in terms):
                snippets.append(f"{label}: {_clean_text(timing, 190)}")
    for item in visitor:
        if not isinstance(item, dict):
            continue
        label = str(item.get("title") or "")
        body = str(item.get("text") or "")
        if any(term in (label + " " + body).lower() for term in terms):
            snippets.append(f"{label}: {_clean_text(body, 190)}")
    for item in faqs:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "")
        answer = str(item.get("answer") or "")
        if any(term in (question + " " + answer).lower() for term in terms):
            snippets.append(_clean_text(answer, 220))
        if len(snippets) >= 3:
            break

    # The temple's own description is the safe fallback when the selected category
    # has no dedicated schedule or offering record.
    if not snippets:
        if category == "aartis":
            snippets.append("A separate Aarti time is not listed in the temple information. Please confirm the current schedule with the temple before visiting.")
        elif category == "chadhavas":
            snippets.append("The temple information does not describe a specific Chadhava item. Tell me what you would like to offer, and I can help send a request for confirmation.")
        elif category == "prasadams":
            snippets.append("The temple information does not describe a separate packaged Prasadam item. I can help you enquire about the temple's current Prasadam arrangements.")
        elif desc:
            snippets.append(desc)
        else:
            snippets.append("The temple team can confirm the exact arrangements for this service.")

    label = {"yatra": "Yatra", "darshans": "Darshan", "pujas": "Puja",
             "chadhavas": "Chadhava", "prasadams": "Prasadam", "aartis": "Aarti"}.get(category, "Service")
    if lang == "english":
        body = "\n".join(f"• {item}" for item in snippets[:3])
        prompt = "\n\nWould you like to proceed with booking?"
    else:
        body = "\n".join(f"• {item}" for item in snippets[:3])
        prompt = "\n\nKya aap booking aage badhana chahenge?"

    booking_type = {"yatra": "Yatra Booking", "darshans": "Darshan Booking", "pujas": "Puja Booking",
                    "chadhavas": "Chadhava Booking", "prasadams": "Prasadam Booking", "aartis": "Aarti Booking"}.get(category, "Service Booking")
    st.session_state.booking_data = {
        "type": booking_type,
        "service_category": category,
        "selected_service": f"{label} request",
        "selected_temple": name,
        "service_details": " | ".join(snippets[:3]),
    }
    # Keep the exact temple/service selection active so an affirmative reply
    # starts collecting booking details instead of restarting destination lookup.
    st.session_state.selected_service_record = None
    st.session_state.pending_intent = "await_service_category"
    st.session_state.pending_service_category = ""
    return f"🙏 **{label} at {name}**\n{body}{prompt}"

def _temple_identity_tokens(value):
    """Return distinctive words used to identify a temple without generic suffixes."""
    ignored = {"temple", "temples", "mandir", "mandirs", "shri", "sri", "the", "ji", "at", "of",
               "i", "want", "need", "show", "tell", "me", "about", "please", "which", "what",
               "service", "puja", "pooja", "yatra", "darshan", "chadhava", "chadava",
               "prasad", "prasadam", "laddu", "ladoo", "laddoo", "sweet", "sweets", "famous",
               "other", "any", "do", "have", "like", "or", "something", "aarti", "arti",
               "list", "options", "available", "in", "for", "timing", "timings",
               "time", "price", "cost", "fee", "amount", "details", "detail",
               "information", "info", "schedule", "when", "where", "how", "much",
               "does", "can", "could", "would", "please", "need", "want", "help",
               "book", "booking", "online", "delivery", "order", "from", "with",
               "this", "that", "my", "your", "are", "was", "were"}
    return [token for token in re.findall(r"[a-z0-9]+", str(value or "").lower())
            if token not in ignored]


def _matches_temple_identity(candidate, requested):
    """Require the requested temple's distinctive identity, never a generic word match."""
    wanted = _temple_identity_tokens(requested)
    available = set(_temple_identity_tokens(candidate))
    if not wanted:
        return False
    # A one-word temple name (e.g. Somnath) must match as a complete token.
    # Multi-word names must match every distinctive word to avoid cross-temple leakage.
    return all(token in available for token in wanted)


def _doc_matches_temple(doc, temple_name):
    if not temple_name:
        return False
    fields = []
    for key in (
        "temple", "templeName", "temple_name", "temple_name_en",
        "destination", "destinationName", "destination_name", "temple_slug",
        "templeSlug", "name", "title", "displayName", "packageName",
        "serviceName", "productName", "location", "city", "state", "address",
        "slug", "permalink", "url", "description", "about", "details",
    ):
        value = doc.get(key)
        if value not in (None, "", [], {}):
            fields.append(_clean_text(value, 2500))
    haystack = " ".join(fields)
    wanted = set(_temple_identity_tokens(temple_name))
    available = set(_temple_identity_tokens(haystack))
    if not wanted:
        return False
    return len(wanted & available) / len(wanted) >= 0.5

def _doc_is_general_temple_service(doc):
    explicit = [doc.get(k) for k in ("temple", "templeName", "temple_name",
                                      "destination", "destinationName", "destination_name")]
    if any(value not in (None, "", [], {}) for value in explicit):
        return False
    location = str(doc.get("location") or "").strip().lower()
    state = str(doc.get("state") or "").strip().lower()
    return location in {"any temple", "temple", "all temples"} or (state == "all" and location == "")


def _find_named_temple(user_input, db):
    """Resolve a named destination from Mongo catalogue records or official service pages."""
    result = resolve_destination(user_input, db)
    if not result or not result.get("name"):
        return None
    record = result.get("record") if isinstance(result.get("record"), dict) else {}
    resolved_name = str(result.get("name") or "").strip()
    return {
        "name": resolved_name,
        "location": result.get("location") or _service_field(record, "location", "city", "state"),
        "description": _service_field(record, "description", "about", "details"),
        "_source_record": record,
        "_source": result.get("source", "mongodb"),
    }

def _store_service_options(options, lang, context=""):
    st.session_state.service_options = options
    st.session_state.booking_data = {}
    st.session_state.selected_service_record = None
    st.session_state.selected_astro_pandit = None
    st.session_state.selected_astro_pandit_type = None
    st.session_state.pandit_booking_purpose = ""
    st.session_state.pending_intent = "service_select"
    st.session_state.service_context = context or st.session_state.get("last_temple", "")
    lines = []
    for i, item in enumerate(options[:5], 1):
        doc = item["doc"]
        category = item["category"]
        title = _doc_title(doc) or _clean_text(_service_field(doc, "type", "serviceName"), 120) or "Service"
        duration = _service_field(doc, "duration", "timeRequired", "time_required")
        timing = _service_field(doc, "timing", "darshan_timings", "templeTimings", "pujaTiming", "darshan_time")
        price = _service_field(doc, "price", "amount", "fee", "entry_fee", "entryFee", "cost")
        desc = _service_field(doc, "description", "about", "details", "longDescription", "content", "summary")
        category_label = {"pujas": "Puja", "chadhavas": "Chadhava", "prasadams": "Prasadam",
                          "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra"}.get(category, "Service")
        details = [f"{i}. **{_clean_text(title, 120)}**", category_label]
        if duration:
            details.append(f"Duration: {_clean_text(duration, 45)}")
        if timing:
            details.append(f"Timing: {_clean_text(timing, 55)}")
        if price != "":
            details.append(f"Price: {_clean_text(price, 35)}")
        elif desc:
            details.append(_clean_text(desc, 85))
        lines.append(" — ".join(details))
    heading = "Available options" + (f" for {context}" if context else "")
    if lang == "english":
        ending = "\n\nReply with an option number or name to see its details. Booking starts only when you ask to book."
    else:
        ending = "\n\nDetails ke liye option ka number ya naam bhejein. Booking tabhi shuru hogi jab aap booking kahenge."
    if len(options) > 5:
        ending = ending.replace("\n\n", f"\n\nShowing 5 of {len(options)} matching options. ", 1)
    return "🙏 **" + heading + "**\n\n" + "\n".join(lines) + ending


def _select_service_option(user_input, lang):
    options = st.session_state.get("service_options") or []
    if not options:
        return None
    low = user_input.lower().strip()
    selected = None
    match = re.fullmatch(r"(?:option\s*)?#?\s*(\d{1,2})", low)
    if match:
        idx = int(match.group(1)) - 1
        if 0 <= idx < len(options):
            selected = options[idx]
    if selected is None:
        for item in options:
            doc = item["doc"]
            title = (_doc_title(doc) or _clean_text(_service_field(doc, "type", "serviceName"), 160)).lower()
            if title and (title == low or title in low):
                selected = item
                break
    if selected is None:
        # A fresh category query should go back to the catalogue flow, but exact
        # service/package names (even if they contain "Yatra" or "Darshan")
        # must still be selectable from the displayed options.
        if _service_category(low) and len(low.split()) <= 4 and not re.fullmatch(r"\d+", low):
            return None
        return None
    doc = selected["doc"]
    category = selected["category"]
    title = _doc_title(doc) or _clean_text(_service_field(doc, "type", "serviceName"), 160) or "Service"
    temple = _service_field(doc, "temple", "templeName", "temple_name", "destination", "destinationName")
    booking_data = dict(st.session_state.get("booking_data") or {})
    booking_data.update({
        "service_category": category,
        "selected_service": title,
        "selected_temple": str(temple or st.session_state.get("service_context") or ""),
        "service_details": _clean_text(_service_field(doc, "description", "about", "details"), 500),
        "type": {
            "pujas": "Puja Booking", "chadhavas": "Chadhava Booking", "prasadams": "Prasadam Booking",
            "darshans": "Darshan Booking", "aartis": "Aarti Booking", "yatra": "Yatra Booking",
            "temples": "Temple Service Booking"
        }.get(category, "Service Booking")
    })
    st.session_state.booking_data = booking_data
    st.session_state.selected_service_record = doc
    st.session_state.pending_intent = "await_service_category"
    st.session_state.service_options = []
    detail = _format_service_doc(category, doc, lang, include_prompt=False)
    prompt = ("\n\nWould you like to book this selected service?" if lang == "english"
              else "\n\nKya aap is selected service ki booking karna chahenge?")
    return detail + prompt


def database_service_answer(user_input, lang):
    """
    Context-aware service resolver.
    Official Naman Darshan detail pages are searched first, followed by matching MongoDB records.
    Destination and service can be supplied in either order and are retained between turns.
    """
    db = get_db()
    low = str(user_input or "").strip().lower()
    requested_categories = _service_categories_requested(user_input)
    category = _service_category(user_input)

    # A service-only first message stores the missing service type for the next turn.
    pending_category = st.session_state.get("pending_service_category") or ""
    if category in (None, "temples") and pending_category and st.session_state.get("pending_intent") == "await_destination_for_service":
        # "Tirupati Balaji temple" is the destination answer, not a new request
        # for the generic temple catalogue.
        category = pending_category
        requested_categories = [pending_category]

    # Follow-up questions such as "timing", "price", or "delivery" refer to the
    # service already selected. Never restart the generic service menu.
    selected_record = st.session_state.get("selected_service_record")
    if selected_record and not category:
        detail = find_selected_detail(selected_record, user_input)
        if detail:
            return detail + (
                "\n\nWould you like to book this service?" if lang == "english"
                else "\n\nKya aap is service ki booking karna chahenge?"
            )
        if any(word in low for word in ("detail", "explain", "more", "information", "info", "include", "inclusions", "kya hai", "batao")):
            selected_category = (st.session_state.get("booking_data") or {}).get("service_category") or "prasadams"
            return _format_service_doc(selected_category, selected_record, lang, include_prompt=False) + (
                "\n\nWould you like to book this service?" if lang == "english"
                else "\n\nKya aap is service ki booking karna chahenge?"
            )

    # Detect a city/state filter for category list queries.
    location_filter = None
    for location_name, aliases in _LOCATION_ALIASES.items():
        if any(re.search(r"\b" + re.escape(alias) + r"\b", low) for alias in aliases):
            location_filter = location_name
            break

    # Resolve a named destination in the current message. If the user is answering
    # a destination question, accept a clear name even when the DB has no temple row.
    temple_doc = _find_named_temple(user_input, db)
    context_temple = ""
    if temple_doc:
        context_temple = str(temple_doc.get("name") or "").strip()
    elif st.session_state.get("pending_intent") == "await_destination_for_service":
        possible_name = " ".join(_temple_identity_tokens(user_input)).strip()
        if possible_name and possible_name not in {"yes", "no", "ok", "okay", "sure", "book"}:
            context_temple = possible_name.title()
            temple_doc = {"name": context_temple, "location": location_filter or ""}
    else:
        context_temple = str(
            st.session_state.get("last_temple")
            or st.session_state.get("service_context") or ""
        )
        if context_temple:
            temple_doc = _find_named_temple(context_temple, db) or {"name": context_temple}

    if context_temple:
        previous = str(st.session_state.get("last_temple") or "")
        if previous.casefold() != context_temple.casefold():
            # Preserve the existing Pandit/Kundali selections; only reset a
            # different temple-service selection when the destination changes.
            current_type = str((st.session_state.get("booking_data") or {}).get("type") or "").lower()
            if current_type not in {"pandit booking"} and not any(
                term in current_type for term in ("kundali", "kundli", "astro")
            ):
                st.session_state.service_options = []
                st.session_state.selected_service_record = None
        st.session_state.last_temple = context_temple
        st.session_state.service_context = context_temple
        st.session_state.last_temple_match = context_temple

    # If the visitor supplied a location with a service (rather than a named temple),
    # list the matching records for that location instead of asking the same question.
    location_only_query = bool(location_filter and not context_temple)

    # Destination only: ask for a service once and retain the destination.
    if context_temple and not category:
        details_cues = ("detail", "about", "history", "timing", "schedule",
                        "significance", "information", "info", "jankari", "itihas")
        if any(cue in low for cue in details_cues) and temple_doc:
            record = temple_doc.get("_source_record") or temple_doc
            if record and any(k in record for k in ("description", "darshanSchedule", "faqs", "visitorGuide")):
                st.session_state.pending_intent = "await_service_category"
                return _temple_detail_answer(record, lang)
        st.session_state.pending_intent = "await_service_category"
        st.session_state.pending_service_category = ""
        options_text = "Yatra, Darshan, Puja, Chadhava, Prasadam or Aarti"
        return (
            f"🙏 **{context_temple}**\n\nWhich service would you like to explore: {options_text}?"
            if lang == "english" else
            f"🙏 **{context_temple}**\n\nAap kaunsi service dekhna chahenge: Yatra, Darshan, Puja, Chadhava, Prasadam ya Aarti?"
        )

    # If destination + service were typed together but the destination resolver
    # did not find a canonical temple row, search the selected service catalogue
    # with the complete query before asking for a destination again.
    direct_query_matches = []
    if (category in {"pujas", "chadhavas", "prasadams", "darshans", "aartis", "yatra"}
            and not context_temple and not location_only_query
            and not _is_list_request(user_input)
            and _temple_identity_tokens(user_input)):
        direct_query_matches = search_services(
            db, category, query=user_input, destination="", list_request=False, limit=12
        )

    # Service only: ask for the one missing destination, not a generic service menu.
    if category in {"pujas", "chadhavas", "prasadams", "darshans", "aartis", "yatra"} and not context_temple and not location_only_query:
        if not direct_query_matches and not _is_list_request(user_input):
            st.session_state.pending_service_category = category
            st.session_state.pending_intent = "await_destination_for_service"
            label = {"pujas": "Puja", "chadhavas": "Chadhava", "prasadams": "Prasadam",
                     "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra"}.get(category, "service")
            return (
                f"Which temple or destination do you need {label} for?"
                if lang == "english" else
                f"Aapko {label} kis mandir ya destination ke liye chahiye?"
            )

    # Explicit requests for every service at a selected destination.
    all_services_request = any(phrase in low for phrase in (
        "all services", "all the services", "services available", "available services",
        "what services", "which services", "what do you offer", "sabhi services",
        "saari services", "kaunsi services", "kya kya services"
    ))
    if context_temple and all_services_request:
        combined = []
        for requested_category in ("pujas", "chadhavas", "prasadams", "darshans", "aartis", "yatra"):
            for doc in search_services(db, requested_category, query="", destination=context_temple,
                                       list_request=True, limit=6):
                combined.append({"category": requested_category, "doc": doc})
        if combined:
            return _store_service_options(combined, lang, context=context_temple)
        return (
            f"I couldn't find published service listings for {context_temple}."
            if lang == "english" else
            f"{context_temple} ke liye published service listings nahi mili."
        )

    # General temple catalogue list.
    if category is None and _service_category(user_input) == "temples" and _is_list_request(user_input):
        temple_docs = load_category_records(db, "temples")
        if temple_docs:
            return _store_service_options([{"category": "temples", "doc": doc} for doc in temple_docs],
                                          lang, context="Available destinations")

    if not category:
        return None

    # Search records for the selected category. When a destination is present,
    # the shared resolver checks all Mongo field-name variants and official pages.
    docs = direct_query_matches or search_services(
        db, category, query=user_input,
        destination=context_temple if context_temple else "",
        list_request=_is_list_request(user_input) or location_only_query,
        limit=12,
    )

    # If user asked for several categories, gather each category but keep the same
    # destination constraint. This is a real list request, not an accidental menu.
    if len(requested_categories) > 1:
        combined = []
        for requested_category in requested_categories:
            for doc in search_services(
                db, requested_category, query=user_input,
                destination=context_temple if context_temple else "",
                list_request=True, limit=8
            ):
                combined.append({"category": requested_category, "doc": doc})
        if combined:
            return _store_service_options(combined, lang, context=context_temple or location_filter or "")
        return (
            "I couldn't find matching published listings for those services. Our team can check the current arrangements."
            if lang == "english" else
            "In services ki published listing nahi mili. Hamari team current arrangements check kar sakti hai."
        )

    # If destination-specific search has no exact record, try temple FAQ/visitor data
    # before saying the service listing is unavailable.
    if not docs and context_temple:
        temple_record = temple_doc.get("_source_record") if temple_doc else None
        if not temple_record:
            temple_record = _find_named_temple(context_temple, db)
        if temple_record:
            fallback = _temple_category_fallback(category, temple_record, context_temple, lang)
            if fallback:
                return fallback

    if not docs:
        label = {"pujas": "Puja", "chadhavas": "Chadhava", "prasadams": "Prasadam",
                 "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra"}.get(category, "service")
        if context_temple:
            return (
                f"I couldn't find a published {label} listing for {context_temple}. I won't guess the details; our team can verify the current arrangement."
                if lang == "english" else
                f"{context_temple} ke liye published {label} listing nahi mili. Main details guess nahi karunga; hamari team current arrangement verify kar sakti hai."
            )
        return (
            f"I couldn't find a matching {label} listing. Please share the temple/destination, or ask for the available {label} list."
            if lang == "english" else
            f"Matching {label} listing nahi mili. Mandir/destination batayein ya available {label} ki list maangein."
        )

    # One result: answer immediately with details, store selection for follow-ups/booking.
    if len(docs) == 1:
        doc = docs[0]
        title = _doc_title(doc) or _clean_text(_service_field(doc, "type", "serviceName"), 180) or "Service"
        temple = _service_field(doc, "temple", "templeName", "temple_name",
                                "destination", "destinationName", "destination_name") or context_temple
        booking_data = dict(st.session_state.get("booking_data") or {})
        booking_data.update({
            "service_category": category,
            "selected_service": title,
            "selected_temple": str(temple or context_temple or ""),
            "service_details": _clean_text(_service_field(doc, "description", "about", "details", "content"), 700),
            "type": {"pujas": "Puja Booking", "chadhavas": "Chadhava Booking",
                     "prasadams": "Prasadam Booking", "darshans": "Darshan Booking",
                     "aartis": "Aarti Booking", "yatra": "Yatra Booking"}.get(category, "Service Booking")
        })
        st.session_state.booking_data = booking_data
        st.session_state.selected_service_record = doc
        st.session_state.pending_intent = "await_service_category"
        st.session_state.pending_service_category = ""
        detail = _format_service_doc(category, doc, lang, include_prompt=False)
        return detail + (
            "\n\nWould you like to book this service?" if lang == "english"
            else "\n\nKya aap is service ki booking karna chahenge?"
        )

    options = [{"category": category, "doc": doc} for doc in docs]
    st.session_state.pending_service_category = ""
    return _store_service_options(options, lang, context=context_temple or location_filter or "")


def _rag_information_fallback(query, history, lang):
    """Use the existing RAG knowledge base for questions outside structured flows."""
    try:
        from qa_handler import handle_information_request
        booking_context = {
            "temple": st.session_state.get("last_temple") or "Not specified yet"
        }
        answer = handle_information_request(
            query=query,
            history=history or [],
            booking=booking_context,
            sub_intent="GENERAL",
            pending_question=None,
        )
        if answer and answer.strip():
            return answer.strip()
    except Exception as exc:
        print(f"[app] RAG fallback unavailable: {type(exc).__name__}")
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
            "book", "yes", "haan", "ha", "ok", "okay", "sure", "confirm",
            "book this", "yatra", "puja", "darshan", "kundali", "pandit"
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
    booking_type_now = str(d.get("type") or "").lower()
    is_expert_booking = (
        booking_type_now == "pandit booking"
        or "astro" in booking_type_now
        or "kundali" in booking_type_now
        or "kundli" in booking_type_now
        or (not booking_type_now and bool(selected_expert))
    )
    if selected_expert and is_expert_booking:
        d["selected_expert"] = selected_expert

    # Preserve the exact catalogue selection across the booking conversation.
    if d.get("selected_service") and d.get("selected_temple"):
        d.setdefault("service_category", _service_category(d.get("type", "")) or d.get("service_category"))

    # Booking Type
    if "type" not in d:

        expert_flow_type = st.session_state.get("selected_astro_pandit_type")
        if expert_flow_type == "pandit" or (expert_flow_type is None and "pandit" in low):
            d["type"] = "Pandit Booking"

        elif expert_flow_type == "astro" or d.get("selected_expert") or "expert" in low or "astrologer" in low or "consultation" in low:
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
{("Selected Temple/Destination: " + d.get("selected_temple")) if d.get("selected_temple") else ""}
{("Selected Service: " + d.get("selected_service")) if d.get("selected_service") else ""}
{("Service Details: " + d.get("service_details")) if d.get("service_details") else ""}
{("Selected Expert: " + d.get("selected_expert")) if d.get("selected_expert") and any(term in str(d.get("type") or "").lower() for term in ("astro", "kundali", "kundli", "pandit")) else ""}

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
{("Selected Temple/Destination: " + d.get("selected_temple")) if d.get("selected_temple") else ""}
{("Selected Service: " + d.get("selected_service")) if d.get("selected_service") else ""}
{("Service Details: " + d.get("service_details")) if d.get("service_details") else ""}
{("Selected Expert: " + d.get("selected_expert")) if d.get("selected_expert") and any(term in str(d.get("type") or "").lower() for term in ("astro", "kundali", "kundli", "pandit")) else ""}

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
                # Convert Markdown **bold** markers into real bold HTML in the chat bubble.
                content = re.sub(r'\*\*(.+?)\*\*', r'<strong style="font-weight:800;color:#7A3E12;">\1</strong>', content)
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
    # If this is a specific temple selected from a previous state-wise list,
    # let the temple/service flow handle it instead of treating it as a city search.
    db = get_db()
    location = None
    for state, aliases in _LOCATION_ALIASES.items():
        if any(re.search(r"\b" + re.escape(alias) + r"\b", low) for alias in aliases):
            location = state
            break
    if not location:
        return None
    location_words = set(_temple_identity_tokens(low))
    alias_words = set(_temple_identity_tokens(location))
    # A bare city/state (or city + "temples") should return its catalogue list.
    if location_words and location_words.issubset(alias_words | {"temple", "temples", "mandir", "mandirs"}):
        pass
    elif db is not None and _find_named_temple(user_input, db):
        return None
    # If a service category is explicitly requested, let the service catalogue
    # answer it instead of returning a state-wide temple list.
    if _service_categories_requested(user_input):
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
        # The service catalogue may contain destination names even when the temple
        # profile collection has no matching location field. Reuse those records.
        if db is not None:
            seen = set()
            for collection_names in SERVICE_COLLECTIONS.values():
                for record in _get_collection_docs(db, collection_names, 1000):
                    record_location = " ".join(str(record.get(key, "")) for key in
                                                ("location", "state", "city", "address")).lower()
                    destination_name = _service_field(record, "temple", "templeName", "destination")
                    if destination_name and any(alias in record_location for alias in _LOCATION_ALIASES.get(location, (location,))):
                        key = str(destination_name).strip().lower()
                        if key and key not in seen:
                            seen.add(key)
                            names.append(f"• **{_clean_text(destination_name, 120)}** — {_clean_text(record_location, 100)}")
        if not names:
            # Ask a useful follow-up without telling the visitor that information is missing.
            if lang == "english":
                return (f"I can help you explore temples and services in {location.title()}. "
                        "Which city or temple would you like to start with?")
            return (f"{location.title()} ke temples aur services explore karne mein main help kar sakta hoon. "
                    "Aap kis city ya mandir se shuru karna chahenge?")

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
    if low.strip().isdigit() and st.session_state.get("pending_intent") in ("service_select", "pandit_select", "astro_select"):
        lang = st.session_state.get("user_lang") or lang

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
    # PANDIT BOOKING: ASK PURPOSE FIRST, THEN SHOW FOUR PANDITS
    # ============================
    elif st.session_state.get("pending_intent") == "await_pandit_purpose":
        st.session_state.pandit_booking_purpose = _extract_pandit_purpose(pending_q) or pending_q.strip()
        response = _format_ritual_pandit_list(pending_q, lang)
        st.session_state.pending_intent = "pandit_select"

    elif _is_pandit_booking_request(pending_q):
        st.session_state.selected_astro_pandit = None
        st.session_state.selected_astro_pandit_type = None
        st.session_state.booking_data = {}
        purpose = _extract_pandit_purpose(pending_q)
        if purpose and purpose.lower() not in {"pandit booking", "booking"}:
            st.session_state.pandit_booking_purpose = purpose
            response = _format_ritual_pandit_list(pending_q, lang)
            st.session_state.pending_intent = "pandit_select"
        else:
            st.session_state.pending_intent = "await_pandit_purpose"
            response = ("🙏 What is the purpose for which you need a Pandit?\n\n"
                        "For example: Griha Pravesh, Satyanarayan Katha, Rudrabhishek, Navgraha Puja or Wedding Rituals."
                        if lang == "english" else
                        "🙏 Aapko kis purpose ke liye Pandit ji chahiye?\n\n"
                        "Jaise: Griha Pravesh, Satyanarayan Katha, Rudrabhishek, Navgraha Puja ya Wedding Rituals.")

    # ============================
    # ASTRO EXPERT SELECTION
    # ============================
    elif (st.session_state.get("pending_intent") in ("astro_select", "pandit_select")
          and not any(term in low for term in
                      ("gruh shanti", "grih shanti", "griha shanti", "grah shanti", "graha shanti", "गृह शांति", "ग्रह शांति", "numerology", "numerologist", "ank jyotish", "ank shastra"))):
        response = handle_astro_selection(pending_q, lang)

    # ============================
    # NUMEROLOGY: MATCHED ASTRO EXPERT SHORTLIST
    # ============================
    elif any(w in low for w in ["numerology", "numerologist", "ank jyotish", "ank shastra"]):
        response = _format_astro_pandit_list(lang, purpose="numerology", limit=2)
        st.session_state.pending_intent = "astro_select"

    # ============================
    # KUNDALI / ASTROLOGY: EXPERT HANDOFF ONLY
    # ============================
    elif any(w in low for w in ["kundali", "kundli", "horoscope", "astrology", "astrologer", "astro", "jyotish", "janam patri", "birth chart", "कुंडली", "जन्म पत्री"]):
        response = get_astro_answer(pending_q, lang)

    # ============================
    # RITUAL PANDIT SEARCH (e.g. Gruh/Griha Shanti)
    # ============================
    elif any(role_word in low for role_word in ("pandit", "priest", "purohit", "पंडित", "पुरोहित")) and _extract_pandit_purpose(pending_q):
        response = _format_ritual_pandit_list(pending_q, lang)
        st.session_state.pending_intent = "pandit_select"

    # ============================
    # USER ASKS FOR PANDIT / ASTRO EXPERT LIST
    # ============================
    elif (any(w in low for w in ["pandit list", "list of pandit", "astrologer list", "list of astrologer", "pandit dikhao", "pandit batao", "expert list", "पंडित सूची", "पंडित दिखाओ"])
          or (any(role_word in low for role_word in ("pandit", "पंडित")) and "book" not in low and "booking" not in low)) :
        response = _format_ritual_pandit_list(pending_q, lang)
        st.session_state.pending_intent = "pandit_select"

    # ============================
    # PANDIT BOOKING OFFER -> START THE SEPARATE PANDIT BOOKING FORM
    # ============================
    elif st.session_state.get("pending_intent") == "pandit_booking_offer" and (
        low.strip() in {"yes", "yes please", "haan", "haan ji", "ha", "ok", "okay", "sure", "book", "book this", "book this pandit", "book him"}
        or "book this pandit" in low or "book him" in low
    ):
        st.session_state.pending_intent = "booking"
        response = booking_reply(pending_q, lang)

    # ============================
    # SERVICE FIRST -> DESTINATION SECOND
    # The service category is already known; the next message is the destination.
    # Do not ask the visitor for the service again.
    # ============================
    elif st.session_state.get("pending_intent") == "await_destination_for_service":
        response = database_service_answer(pending_q, lang)

    # ============================
    # TEMPLE -> SERVICE CATEGORY CONTINUATION
    # Handle a category reply directly against the selected temple context.
    # This prevents an earlier Darshan/Yatra response from being reused when
    # the visitor chooses a different category on the next message.
    # ============================
    elif (_service_category(low) in {"pujas", "chadhavas", "prasadams", "darshans", "aartis", "yatra"}
          and (st.session_state.get("pending_intent") == "await_service_category"
               or (st.session_state.get("pending_intent") == "service_select"
                   and low.strip() in {"puja", "pujas", "pooja", "poojas", "yatra", "package", "packages",
                                       "darshan", "darshans", "aarti", "aartis", "arti", "chadhava", "chadhavas",
                                       "chadava", "prasad", "prasadam", "prasadams"}))):
        response = database_service_answer(pending_q, lang)
        if response is None:
            selected_category = _service_category(low)
            selected_temple = st.session_state.get("last_temple") or st.session_state.get("service_context") or "this destination"
            category_label = {"pujas": "Puja", "chadhavas": "Chadhava", "prasadams": "Prasadam",
                              "darshans": "Darshan", "aartis": "Aarti", "yatra": "Yatra"}.get(selected_category, "service")
            response = (f"I can help with {category_label} at {selected_temple}. Tell me what you would like to know or request."
                        if lang == "english" else
                        f"{selected_temple} ke liye {category_label} mein main help kar sakta hoon. Aap apni jankari ya request batayein.")

    # ============================
    # SERVICE OPTION SELECTION
    # ============================
    elif st.session_state.get("pending_intent") == "service_select" and not any(
        term in low for term in ("book", "booking", "confirm")
    ) and (service_selection_response := _select_service_option(pending_q, lang)) is not None:
        response = service_selection_response

    # ============================
    # USER ACCEPTS A SELECTED TEMPLE SERVICE BOOKING OFFER
    # ============================
    elif (st.session_state.get("pending_intent") == "await_service_category"
          and (st.session_state.get("booking_data") or {}).get("selected_service")
          and low.strip() in {"haan", "haan ji", "ha", "yes", "yes please", "ok", "okay", "sure", "book it"}):
        st.session_state.pending_intent = "booking"
        response = booking_reply(pending_q, lang)

    # ============================
    # BOOKING CONFIRMATION
    # ============================
    elif low.strip() in ["haan", "haan confirm", "confirm", "yes", "yes confirm"]:
        if st.session_state.get("pending_booking"):
            final_d = st.session_state.pending_booking
            try:
                booking_type = str(final_d.get("type") or "").lower()
                is_pandit_booking = booking_type == "pandit booking"
                is_astro_booking = any(term in booking_type for term in ("astro", "kundali", "kundli", "pandit"))
                booking_record = {
                    "type": final_d.get("type"),
                    "service_category": final_d.get("service_category"),
                    "selected_service": final_d.get("selected_service"),
                    "service_details": final_d.get("service_details"),
                    "name": final_d.get("name"),
                    "phone": final_d.get("phone"),
                    "date": final_d.get("date")
                }
                if final_d.get("selected_temple"):
                    booking_record["selected_temple"] = final_d.get("selected_temple")
                if is_astro_booking and final_d.get("selected_expert"):
                    booking_record["selected_expert"] = final_d.get("selected_expert")
                save_lead(get_db(), "booking_leads", booking_record)
            except Exception:
                pass
            st.session_state.pending_booking = {}
            st.session_state.booking_data = {}
            st.session_state.pending_intent = ""
            st.session_state.last_temple = ""
            st.session_state.selected_astro_pandit = None
            st.session_state.selected_astro_pandit_type = None
            st.session_state.pandit_booking_purpose = ""
            if lang == "english":
                if is_pandit_booking:
                    response = (f"✅ Pandit booking request confirmed\n\n"
                                f"Service: Pandit Booking\nPurpose: {final_d.get('selected_service', 'Pandit service')}\n"
                                f"Selected Pandit: {final_d.get('selected_expert', 'To be assigned')}\n"
                                f"Name: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
                                f"Mobile: {final_d.get('phone')}\n\n"
                                "Our team will coordinate the next steps. For assistance, contact:\n"
                                f"{SALES_WHATSAPP}")
                else:
                    response = (f"✅ Booking request confirmed\n\nService: {final_d.get('type')}\n"
                                + (f"Temple/Destination: {final_d.get('selected_temple')}\n" if final_d.get("selected_temple") else "")
                                + (f"Selected service: {final_d.get('selected_service')}\n" if final_d.get("selected_service") else "")
                                + (f"Service details: {final_d.get('service_details')}\n" if final_d.get("service_details") else "")
                                + (f"Selected expert: {final_d.get('selected_expert')}\n" if final_d.get("selected_expert") and "astro" in booking_type else "")
                                + f"Name: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
                                f"Mobile: {final_d.get('phone')}\n\n"
                                "Our team will coordinate the next steps. For assistance, contact:\n"
                                f"{SALES_WHATSAPP}")
            else:
                if is_pandit_booking:
                    response = (f"✅ Pandit booking request confirm ho gayi\n\n"
                                f"Service: Pandit Booking\nPurpose: {final_d.get('selected_service', 'Pandit service')}\n"
                                f"Chune hue Pandit ji: {final_d.get('selected_expert', 'Assign kiye jayenge')}\n"
                                f"Naam: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
                                f"Mobile: {final_d.get('phone')}\n\n"
                                "Hamari team aage ki process ke liye aapse coordinate karegi. Help ke liye:\n"
                                f"{SALES_WHATSAPP}")
                else:
                    response = (f"✅ Booking request confirm ho gayi\n\nService: {final_d.get('type')}\n"
                                + (f"Mandir/Destination: {final_d.get('selected_temple')}\n" if final_d.get("selected_temple") else "")
                                + (f"Selected service: {final_d.get('selected_service')}\n" if final_d.get("selected_service") else "")
                                + (f"Service details: {final_d.get('service_details')}\n" if final_d.get("service_details") else "")
                                + f"Naam: {final_d.get('name')}\nDate: {final_d.get('date')}\n"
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
            current_booking = dict(st.session_state.get("booking_data") or {})
            is_astro_booking = bool(st.session_state.get("selected_astro_pandit")) and any(
                term in low for term in ("expert", "pandit", "astrologer", "consultation", "book this")
            )
            if not current_booking.get("selected_service") and not is_astro_booking:
                # Show verified choices first; do not start collecting personal details for an unselected service.
                response = database_service_answer(pending_q, lang)
                if response is None:
                    response = ("Please first tell me which temple and service you want to book. I will show the available options."
                                if lang == "english" else "Booking se pehle mandir aur service batayein. Main available options dikha dunga.")
            else:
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
        # RAG INFORMATION FALLBACK
        # Structured catalogue answers take priority. For other information
        # questions, use the existing Mongo/FAISS knowledge base before falling
        # back to the generic service introduction.
        # ============================
        if response is None:
            response = _rag_information_fallback(pending_q, history, lang)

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
