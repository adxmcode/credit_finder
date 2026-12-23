import hashlib
import json
import os
import re
import sqlite3
import time
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS


CACHE_TTL_SECONDS = 14 * 24 * 60 * 60
MAX_SEARCH_RESULTS = 4
REQUEST_TIMEOUT = (3, 6)

CREDIT_PATTERNS = (
    re.compile(
        r"\b(?:credit\s+hours?|credits?|semester\s+hours?|units?)"
        r"\s*(?::|=)?\s*\(?\s*(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)\s*"
        r"(?:semester\s+)?(?:credit\s+hours?|credits?|units?)\b",
        re.IGNORECASE,
    ),
)
CATALOG_COURSE_CODE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]{2,8}[\s-]*\d{2,4}[A-Za-z]?(?![A-Za-z0-9])"
)


def _cache_path():
    configured_path = os.getenv("COURSE_CACHE_PATH")
    if configured_path:
        path = Path(configured_path).expanduser()
    else:
        path = Path.home() / ".cache" / "credit_finder" / "catalog.sqlite3"

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _cache_key(school_name, course_title, course_number, catalog_year):
    parts = (school_name, course_title, course_number, catalog_year)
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
            CREATE TABLE IF NOT EXISTS course_lookup_cache (
                cache_key TEXT PRIMARY KEY,
                cached_at REAL NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        row = connection.execute(
            "SELECT cached_at, result_json FROM course_lookup_cache WHERE cache_key = ?",
            (key,),
        ).fetchone()

        if row is None:
            return None

        cached_at, result_json = row
        if time.time() - cached_at > CACHE_TTL_SECONDS:
            connection.execute(
                "DELETE FROM course_lookup_cache WHERE cache_key = ?", (key,)
            )
            return None

        return json.loads(result_json)


def _write_cache(key, result):
    with sqlite3.connect(_cache_path()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS course_lookup_cache (
                cache_key TEXT PRIMARY KEY,
                cached_at REAL NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "DELETE FROM course_lookup_cache WHERE cached_at < ?",
            (time.time() - CACHE_TTL_SECONDS,),
        )
        connection.execute(
            """
            INSERT OR REPLACE INTO course_lookup_cache (cache_key, cached_at, result_json)
            VALUES (?, ?, ?)
            """,
            (key, time.time(), json.dumps(result, ensure_ascii=False)),
        )


def _search_priority(result, school_name):
    host = (urlparse(result.get("href", "")).hostname or "").casefold()
    school_words = re.findall(r"[a-z0-9]+", school_name.casefold())
    generic_words = {"college", "university", "community", "of", "the", "at"}
    school_words = [word for word in school_words if word not in generic_words]

    score = 2 if host.endswith(".edu") else 0
    score += sum(1 for word in school_words if word in host)
    return score


def _course_code_pattern(course_title, course_number):
    number = re.escape(course_number.strip())
    title = course_title.strip()
    if re.fullmatch(r"[A-Za-z]{2,8}", title):
        prefix = re.escape(title)
        return re.compile(
            rf"(?<![A-Za-z0-9]){prefix}[\s-]*{number}(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
    return re.compile(
        rf"(?<![A-Za-z0-9]){number}(?![A-Za-z0-9])",
        re.IGNORECASE,
    )


def _extract_credits_near_course(text, course_title, course_number):
    pattern = _course_code_pattern(course_title, course_number)
    all_course_codes = list(CATALOG_COURSE_CODE_PATTERN.finditer(text))
    values = []

    for match in pattern.finditer(text):
        start = max(0, match.start() - 450)
        end = min(len(text), match.end() + 700)
        preceding_codes = [
            code
            for code in all_course_codes
            if start <= code.start() < match.start()
        ]
        following_codes = [
            code
            for code in all_course_codes
            if match.end() <= code.start() < end
        ]
        if preceding_codes:
            start = preceding_codes[-1].end()
        if following_codes:
            end = following_codes[0].start()

        excerpt = text[start:end]
        for credit_pattern in CREDIT_PATTERNS:
            for credit_match in credit_pattern.finditer(excerpt):
                value = re.sub(r"\s+", "", credit_match.group(1)).replace("–", "-")
                if value not in values:
                    values.append(value)

    return values


def _extract_credits_from_tables(soup, course_title, course_number):
    course_pattern = _course_code_pattern(course_title, course_number)
    numeric_credit_pattern = re.compile(
        r"\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?"
    )
    values = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        credit_columns = set()
        for row in rows:
            cells = row.find_all(["th", "td"], recursive=False)
            for index, cell in enumerate(cells):
                if re.search(
                    r"\b(?:credits?|credit\s+hours?|units?)\b",
                    cell.get_text(" ", strip=True),
                    re.IGNORECASE,
                ):
                    credit_columns.add(index)

        if not credit_columns:
            continue

        for row in rows:
            cells = row.find_all(["th", "td"], recursive=False)
            if not course_pattern.search(row.get_text(" ", strip=True)):
                continue
            for index in credit_columns:
                if index >= len(cells):
                    continue
                value = cells[index].get_text(" ", strip=True)
                if numeric_credit_pattern.fullmatch(value):
                    normalized = re.sub(r"\s+", "", value).replace("–", "-")
                    if normalized not in values:
                        values.append(normalized)

    return values


def _normalize_credit_value(value):
    normalized_parts = []
    for part in re.split(r"[-–]", value):
        number = Decimal(part)
        normalized_parts.append(format(number.normalize(), "f"))
    return "-".join(normalized_parts)


def summarize_credit_values(sources):
    support_by_value = {}

    for source in sources:
        if source["fetch_error"]:
            continue
        values_in_source = {
            _normalize_credit_value(value) for value in source["credits"]
        }
        for value in values_in_source:
            support_by_value[value] = support_by_value.get(value, 0) + 1

    return support_by_value


def _detect_catalog_year(title, url, text):
    for source in (title, url, text[:4000]):
        labeled_match = re.search(
            r"(?:catalog|academic\s+year|catalog\s+year)[^\d]{0,50}"
            r"(20\d{2}(?:\s*[-–/]\s*20\d{2})?)",
            source,
            re.IGNORECASE,
        )
        if labeled_match:
            return (
                re.sub(r"\s+", "", labeled_match.group(1))
                .replace("–", "-")
                .replace("/", "-")
            )

        range_match = re.search(r"\b(20\d{2})\s*[-–/]\s*(20\d{2})\b", source)
        if range_match:
            return f"{range_match.group(1)}-{range_match.group(2)}"

    return None


def _fetch_source(search_result, course_title, course_number):
    url = search_result.get("href", "")
    parsed_url = urlparse(url)
    source = {
        "title": search_result.get("title") or url,
        "url": url,
        "catalog_year": None,
        "credits": [],
        "credit_source": "catalog page",
        "fetch_error": None,
    }

    if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
        source["fetch_error"] = "Search result did not contain a valid web URL."
        return source

    try:
        response = requests.get(
            url,
            headers={"User-Agent": "CourseCreditFinder/1.0"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        source["fetch_error"] = f"Could not fetch page: {error}"
        return source

    content_type = response.headers.get("content-type", "").casefold()
    if content_type and "html" not in content_type:
        source["fetch_error"] = "Search result is not an HTML page."
        return source

    soup = BeautifulSoup(response.text, "html.parser")
    page_title = soup.title.get_text(" ", strip=True) if soup.title else source["title"]
    text = soup.get_text(" ", strip=True)
    source["catalog_year"] = _detect_catalog_year(page_title, url, text)
    source["credits"] = _extract_credits_near_course(
        text, course_title, course_number
    )
    for credit in _extract_credits_from_tables(soup, course_title, course_number):
        if credit not in source["credits"]:
            source["credits"].append(credit)

    snippet = search_result.get("body", "")
    if not source["credits"] and _course_code_pattern(
        course_title, course_number
    ).search(snippet):
        source["credits"] = _extract_credits_near_course(
            snippet, course_title, course_number
        )
        if source["credits"]:
            source["credit_source"] = "search-result snippet"

    return source


def fetch_course_credits(
    school_name, course_title, course_number, catalog_year=""
):
    key = _cache_key(school_name, course_title, course_number, catalog_year)
    cached_result = _read_cache(key)
    if cached_result is not None:
        cached_result["cached"] = True
        return cached_result

    query_parts = [
        f'"{school_name.strip()}"',
        f'"{course_title.strip()}"',
        f'"{course_number.strip()}"',
        "course catalog credits",
    ]
    if catalog_year.strip():
        query_parts.append(f'"{catalog_year.strip()}"')
    query = " ".join(query_parts)

    search_results = DDGS(timeout=6).text(query, max_results=8)
    ranked_results = sorted(
        search_results,
        key=lambda result: _search_priority(result, school_name),
        reverse=True,
    )

    sources = []
    seen_urls = set()
    for search_result in ranked_results:
        url = search_result.get("href", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        sources.append(_fetch_source(search_result, course_title, course_number))
        if len(sources) >= MAX_SEARCH_RESULTS:
            break

    result = {
        "cached": False,
        "requested_catalog_year": catalog_year.strip() or None,
        "sources": sources,
    }
    if any(source["fetch_error"] is None for source in sources):
        _write_cache(key, result)

    return result
