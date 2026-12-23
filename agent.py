import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse

from ddgs import DDGS


CACHE_TTL_SECONDS = 2 * 24 * 60 * 60
CACHE_VERSION = "catalog-links-v1"
MAX_CATALOG_LINKS = 6


def _cache_path():
    configured_path = os.getenv("COURSE_CACHE_PATH")
    if configured_path:
        path = Path(configured_path).expanduser()
    else:
        path = Path.home() / ".cache" / "credit_finder" / "catalog.sqlite3"

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _cache_key(school_name, subject):
    parts = (CACHE_VERSION, school_name, subject)
    normalized = json.dumps(
        [part.strip().casefold() for part in parts],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _read_cache(key):
    with sqlite3.connect(_cache_path()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS catalog_link_cache (
                cache_key TEXT PRIMARY KEY,
                cached_at REAL NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        row = connection.execute(
            "SELECT cached_at, result_json FROM catalog_link_cache WHERE cache_key = ?",
            (key,),
        ).fetchone()

        if row is None:
            return None

        cached_at, result_json = row
        if time.time() - cached_at > CACHE_TTL_SECONDS:
            connection.execute(
                "DELETE FROM catalog_link_cache WHERE cache_key = ?", (key,)
            )
            return None

        return json.loads(result_json)


def _write_cache(key, result):
    with sqlite3.connect(_cache_path()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS catalog_link_cache (
                cache_key TEXT PRIMARY KEY,
                cached_at REAL NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "DELETE FROM catalog_link_cache WHERE cached_at < ?",
            (time.time() - CACHE_TTL_SECONDS,),
        )
        connection.execute(
            """
            INSERT OR REPLACE INTO catalog_link_cache (cache_key, cached_at, result_json)
            VALUES (?, ?, ?)
            """,
            (key, time.time(), json.dumps(result, ensure_ascii=False)),
        )


def _search_result_url(result):
    for candidate in (result.get("href"), result.get("url")):
        if not isinstance(candidate, str) or not candidate:
            continue
        parsed_url = urlparse(candidate)
        if parsed_url.scheme in {"http", "https"} and parsed_url.hostname:
            return candidate
    return ""


def _school_acronyms(school_name):
    words = re.findall(r"[a-z0-9]+", school_name.casefold())
    return {
        "".join(words),
        "".join(word[0] for word in words if word not in {"of", "the", "at"}),
    }


def _school_identity_matches(school_name, url, title="", snippet=""):
    words = re.findall(r"[a-z0-9]+", school_name.casefold())
    generic_words = {
        "college",
        "university",
        "community",
        "state",
        "of",
        "the",
        "at",
    }
    distinguishing_words = [
        word for word in words if word not in generic_words and len(word) >= 4
    ]
    host = (urlparse(url).hostname or "").casefold()
    host_labels = host.split(".")
    content = f"{title} {snippet}".casefold()

    if any(acronym in host_labels for acronym in _school_acronyms(school_name)):
        return True
    if any(
        word in label for label in host_labels for word in distinguishing_words
    ):
        return True
    if any(
        re.search(rf"\b{re.escape(word)}\b", content)
        for word in distinguishing_words
    ):
        return True
    return any(
        re.search(rf"\b{re.escape(acronym)}\b", content)
        for acronym in _school_acronyms(school_name)
        if acronym
    )


def _search_priority(result, school_name, subject):
    url = _search_result_url(result)
    parsed_url = urlparse(url)
    host = (parsed_url.hostname or "").casefold()
    title = result.get("title", "").casefold()
    snippet = result.get("body", "").casefold()
    url_text = f"{parsed_url.path} {parsed_url.query}".casefold()
    text = f"{title} {snippet} {url_text}"

    score = 2 if host.endswith(".edu") else 0
    if any(acronym in host.split(".") for acronym in _school_acronyms(school_name)):
        score += 4
    if "catalog" in text or "courses" in text:
        score += 2
    if subject.casefold() in text:
        score += 1
    return score


def find_course_catalogs(school_name, subject):
    key = _cache_key(school_name, subject)
    cached_result = _read_cache(key)
    if cached_result is not None:
        cached_result["cached"] = True
        return cached_result

    query = f'"{school_name.strip()}" "{subject.strip()}" course catalog courses'
    search_results = DDGS(timeout=6).text(query, max_results=12)

    sources = []
    seen_urls = set()
    candidates = sorted(
        search_results,
        key=lambda result: _search_priority(result, school_name, subject),
        reverse=True,
    )

    for result in candidates:
        url = _search_result_url(result)
        if not url or url in seen_urls:
            continue
        if not _school_identity_matches(
            school_name,
            url,
            result.get("title", ""),
            result.get("body", ""),
        ):
            continue

        seen_urls.add(url)
        sources.append(
            {
                "title": result.get("title") or url,
                "url": url,
                "snippet": result.get("body", ""),
                "domain": urlparse(url).hostname or "",
            }
        )
        if len(sources) >= MAX_CATALOG_LINKS:
            break

    result = {"cached": False, "sources": sources}
    if sources:
        _write_cache(key, result)

    return result
