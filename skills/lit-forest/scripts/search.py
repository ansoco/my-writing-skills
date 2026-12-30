"""Search two academic indexes and save a bounded, auditable candidate list."""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from itertools import zip_longest

from academic_api import API_ERRORS, COLS, FIELDS, OA, S2, fetch, normalize, save


def collect(query, limit, source):
    papers, total, warnings = [], None, []
    try:
        while len(papers) < limit:
            offset = len(papers)
            size = min(100, limit - offset)
            if source == "s2":
                page = fetch(S2 + "search", query=query, fields=FIELDS + ",authors,abstract",
                             offset=offset, limit=size)
                total = page.get("total")
                rows = [] if total == 0 else page["data"]
            else:
                page = fetch(OA, search=query, select=COLS + ",authorships,abstract_inverted_index",
                             page=offset // 100 + 1, per_page=size if not offset else 100)
                total = page["meta"]["count"]
                rows = page["results"]
            for row in rows[:size]:
                item = normalize(row, source)
                if source == "s2":
                    authors = [a.get("name") for a in row.get("authors") or []]
                    abstract = row.get("abstract")
                else:
                    authors = [a["author"].get("display_name") for a in row.get("authorships") or []]
                    words = row.get("abstract_inverted_index") or {}
                    abstract = " ".join(w for _, w in sorted((i, w) for w, indices in words.items() for i in indices))
                papers.append(dict(item, authors=authors, abstract=abstract or None, source=source))
            if total is not None and len(papers) >= total:
                break
            if len(rows) < size:
                if total is not None:
                    warnings.append("Incomplete page")
                break
    except API_ERRORS as exc:
        warnings.append(str(exc))
    return papers, dict(total=total, fetched=len(papers), warnings=warnings,
                        truncated=bool(warnings) or total is None or len(papers) < total)


def search(query, limit=50, source="both"):
    if not query.strip() or not 1 <= limit <= 500:
        raise ValueError("Supply a query and limit 1–500 per source")
    sources = ["s2", "openalex"] if source == "both" else [source]
    batches = {s: collect(query.strip(), limit, s) for s in sources}
    papers, by_doi, titles = [], {}, {}
    for pair in zip_longest(*(rows for rows, _ in batches.values())):
        for item in pair:
            if item is None:
                continue
            doi = (item["doi"] or "").strip().casefold()
            provenance = {k: item[k] for k in ("source", "id", "citations")}
            if doi and doi in by_doi:
                match = by_doi[doi]
                match["sources"].append(provenance)
                if not match["abstract"]:
                    match["abstract"] = item["abstract"]
                continue
            if doi:
                by_doi[doi] = item
            item["sources"] = [provenance]
            # Same titles can be different editions. Leave those decisions to the reader.
            title = re.sub(r"\W+", " ", (item["title"] or "").casefold()).strip()
            if title:
                titles.setdefault(title, []).append(len(papers) + 1)
            papers.append(item)
    return dict(query=query, date=datetime.now(timezone.utc).isoformat(), limit_per_source=limit,
                coverage={s: meta for s, (_, meta) in batches.items()}, papers=papers,
                review_same_title=[ids for ids in titles.values() if len(ids) > 1])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--query", required=True)
    cli.add_argument("--source", choices=["s2", "openalex", "both"], default="both")
    cli.add_argument("--limit", type=int, default=50, help="Per source, up to 500")
    cli.add_argument("--output", default="candidates.json")
    args = cli.parse_args()
    try:
        if os.path.exists(args.output):
            cli.error("Choose a new output file")
        data = search(args.query, args.limit, args.source)
        save(data, args.output)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    papers = data["papers"]
    print(json.dumps(dict(output=args.output, coverage=data["coverage"], candidates=len(papers),
                          preview=[(p["title"] or "")[:140] for p in papers[:5]]), ensure_ascii=False))
    if not papers and all(m["warnings"] for m in data["coverage"].values()):
        raise SystemExit(1)
