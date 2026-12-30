"""Shared, standard-library clients for public research metadata."""
import json
import os
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

S2 = "https://api.semanticscholar.org/graph/v1/paper/"
OA = "https://api.openalex.org/works"
FIELDS = "title,citationCount,externalIds,year"
COLS = "id,title,cited_by_count,doi,publication_year"
API_ERRORS = (ValueError, KeyError, TypeError, AttributeError)


def fetch(url, **params):
    request = Request(url + "?" + urlencode(params), headers={"User-Agent": "LitForest/1.1"})
    if url.startswith(S2) and os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
        request.add_unredirected_header("x-api-key", os.environ["SEMANTIC_SCHOLAR_API_KEY"])
    if url.startswith(OA) and os.getenv("OPENALEX_API_KEY"):
        request.add_unredirected_header("Authorization", "Bearer " + os.environ["OPENALEX_API_KEY"])
    for value in request.unredirected_hdrs.values():
        if not value.isascii() or not value.isprintable():
            raise ValueError("Invalid API credential format")
    for attempt in range(2):
        try:
            with urlopen(request, timeout=18) as response:
                data = json.load(response)
            if not isinstance(data, dict) or data.get("error"):
                raise ValueError("API did not return a result object")
            return data
        except HTTPError as exc:
            status = exc.code
            delay = exc.headers.get("Retry-After", "2") if exc.headers else "2"
            exc.close()
            if attempt or status not in (429, 500, 502, 503, 504) or not delay.isdigit() or int(delay) > 10:
                raise ValueError(f"HTTP {status}") from None
            time.sleep(max(1, int(delay)))
        except (OSError, HTTPException) as exc:
            if attempt:
                raise ValueError("Network error: " + type(exc).__name__) from None
            time.sleep(1)


def save(data, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def normalize(p, source):
    if source == "s2":
        uid = p.get("paperId")
        doi = (p.get("externalIds") or {}).get("DOI")
        year, count = p.get("year"), p.get("citationCount")
    else:
        uid = (p.get("id") or "").split("/")[-1]
        doi = (p.get("doi") or "").removeprefix("https://doi.org/")
        year, count = p.get("publication_year"), p.get("cited_by_count")
    return dict(id=uid, title=p.get("title"), doi=doi, year=year, citations=count)
