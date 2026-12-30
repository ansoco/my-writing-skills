"""DOI graph for CLI and MCP. Edges run from citing to cited paper."""
import argparse
import json
import os
import re
import sys
from urllib.parse import quote

from academic_api import API_ERRORS, COLS, FIELDS, OA, S2, fetch, normalize, save


def pages(uid, direction, source, doi):
    if source == "s2":
        offset = 0
        while True:
            identifier = "DOI:" + quote(doi) if doi else quote(uid)
            page = fetch(S2 + identifier + "/" + direction, fields=FIELDS, limit=100, offset=offset)
            key = "citingPaper" if direction == "citations" else "citedPaper"
            if page["data"] is None:
                raise ValueError("Records withheld or unavailable. Check OpenAlex or original PDF.")
            yield [r[key] or {} for r in page["data"]]
            if page.get("next") is None:
                return
            if page["next"] <= offset:
                raise ValueError("Non-increasing offset")
            offset = page["next"]
    elif direction == "references":
        ids = fetch(OA + "/" + quote(uid), select="referenced_works")["referenced_works"]
        for i in range(0, len(ids), 40):
            batch = {v.split("/")[-1] for v in ids[i:i+40]}
            rows = fetch(OA, filter="openalex:" + "|".join(sorted(batch)), select=COLS, per_page=100)["results"]
            yield rows
            if {r["id"].split("/")[-1] for r in rows} != batch:
                raise ValueError("Missing reference metadata")
    else:
        # Numbered pages work without a key but end at 10,000 records.
        keyed = bool(os.getenv("OPENALEX_API_KEY"))
        seen, cursor, number, count = set(), "*", 1, 0
        while cursor:
            if cursor in seen:
                raise ValueError("Repeated cursor")
            seen.add(cursor)
            if not keyed and number > 100:
                raise ValueError("More than 10,000 citations need OPENALEX_API_KEY")
            position = dict(cursor=cursor) if keyed else dict(page=number)
            page = fetch(OA, filter="cites:" + uid, select=COLS, per_page=100, **position)
            yield page["results"]
            count += len(page["results"])
            meta = page["meta"]
            if count >= meta.get("count", float("inf")):
                return
            number += 1
            if not keyed:
                if not page["results"]:
                    raise ValueError("OpenAlex pages ended early")
                cursor = str(number)
                continue
            cursor = meta.get("next_cursor")
            if not cursor and count < meta.get("count", count):
                raise ValueError("OpenAlex cursor missing")


def trace(dois, depth=1, width=0, budget=12, direction="citations", source="s2", terms=None):
    if not (1 <= depth <= 6 and 0 <= width <= 500 and 1 <= budget <= 100
            and 1 <= len(dois) <= budget and direction in ("citations", "references")):
        raise ValueError("Use 1–6 levels, width 0–500, 1–100 expansions covering all seeds")
    nodes, edges, scans, warnings, roots = {}, set(), [], [], []
    for doi in dict.fromkeys(dois):
        if not re.fullmatch(r"10\.\d{4,9}/[^\s]+", doi):
            raise ValueError("Supply bare DOI identifiers")
        path = quote(doi)
        record = (fetch(S2 + "DOI:" + path, fields=FIELDS) if source == "s2"
                  else fetch(OA + "/https://doi.org/" + path, select=COLS))
        p = normalize(record, source)
        if not p["id"] or (p["doi"] or "").lower() != doi.lower():
            raise ValueError("Check seed identity " + doi)
        roots.append(p["id"])
        nodes[p["id"]] = dict(p, depth=0)
    terms = sorted({t.strip().casefold() for t in terms or [] if t.strip()})
    if depth > 1 and not terms:
        raise ValueError("Supply topic terms for recursion or review one layer at a time")
    def score(p):
        return sum(t in (p["title"] or "").casefold() for t in terms)
    def rank(p):
        return (-score(p), -(p["citations"] if p["citations"] is not None else -1), p["id"])
    pending = set(roots)
    deferred = set()
    for level in range(depth):
        frontier = sorted((p for p in nodes.values() if p["id"] in pending), key=rank)
        pending = set()
        for parent in frontier:
            if len(scans) >= budget:
                warnings.append("Expansion budget reached")
                break
            uid = parent["id"]
            found, raw, skipped = {}, 0, 0
            try:
                for page in pages(uid, direction, source, parent["doi"]):
                    raw += len(page)
                    for row in page:
                        p = normalize(row, source)
                        if p["id"]:
                            found[p["id"]] = p
                        else:
                            skipped += 1
            except API_ERRORS as exc:
                warnings.append(f"{uid}: partial scan: {exc}")
            if skipped or any(p["citations"] is None for p in found.values()):
                warnings.append(f"{uid}: missing identifiers or counts")
            if direction == "citations" and len(found) != parent["citations"]:
                warnings.append(f"{uid}: count mismatch")
            chosen = sorted(found.values(), key=rank)
            if level + 1 < depth:
                eligible = [p["id"] for p in chosen if score(p) and
                            (p["id"] not in nodes or nodes[p["id"]]["depth"] > level)]
                pending.update(eligible[:width or None])
                deferred.update(set(found) - pending - set(nodes))
            scans.append(dict(id=uid, raw=raw, unique=len(found), selected=len(chosen), skipped=skipped))
            for p in chosen:
                nodes.setdefault(p["id"], dict(p, depth=level+1, term_hits=score(p)))
                edges.add((p["id"], uid) if direction == "citations" else (uid, p["id"]))
        if len(scans) >= budget and level+1 < depth and pending:
            if "Expansion budget reached" not in warnings:
                warnings.append("Expansion budget reached")
            break
    return dict(source=source, roots=roots, direction=direction, depth=depth, width=width,
                budget=budget, nodes=list(nodes.values()), citing_to_cited=sorted(edges),
                scans=scans, warnings=warnings, terms=terms, deferred=sorted(deferred - {s["id"] for s in scans}),
                pruned=bool(deferred - {s["id"] for s in scans}) or "Expansion budget reached" in warnings)


def run_trace(dois, depth=1, width=0, budget=12, direction="citations", terms=None, source="auto"):
    if source != "auto":
        return trace(dois, depth, width, budget, direction, source=source, terms=terms)
    try:
        result = trace(dois, depth, width, budget, direction, terms=terms)
        if not result["warnings"]:
            return result
        reason = result["warnings"]
    except API_ERRORS as exc:
        reason = [str(exc)]
        result = None
    try:
        backup = trace(dois, depth, width, budget, direction, source="openalex", terms=terms)
    except API_ERRORS as exc:
        if result is None:
            raise ValueError(f"Semantic Scholar: {reason}. OpenAlex: {exc}") from exc
        result["warnings"].append(f"OpenAlex also failed: {exc}")
        return result
    backup["semantic_scholar_warnings"] = reason
    if result and backup["warnings"] and len(result["nodes"]) > len(backup["nodes"]):
        result["warnings"].append("OpenAlex fallback also incomplete")
        return result
    return backup


def serve():
    from mcp.server.fastmcp import FastMCP
    server = FastMCP("LitForest citation tree")

    @server.tool()
    def semantic_scholar_citation_tree(dois: list[str], depth: int = 1, width: int = 0,
                                       budget: int = 12, direction: str = "citations", terms: list[str] | None = None) -> dict:
        """Read public DOIs via Semantic Scholar. Use topic terms for recursive expansion. All direct neighbors retained.
        depth=1 for review, width limits expansion only, budget caps expanded nodes. Check warnings and pruned."""
        return run_trace(dois, depth, width, budget, direction, terms)

    server.run()


if __name__ == "__main__":
    if sys.argv[1:] == ["--mcp"]:
        serve()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("dois", nargs="+")
        parser.add_argument("--depth", type=int, default=1)
        parser.add_argument("--width", type=int, default=0)
        parser.add_argument("--terms", nargs="+")
        parser.add_argument("--budget", type=int, default=12)
        parser.add_argument("--direction", choices=["citations", "references"], default="citations")
        parser.add_argument("--source", choices=["auto", "s2", "openalex"], default="auto")
        parser.add_argument("--output", help="Save graph to a new file and print only a summary")
        args = vars(parser.parse_args())
        output = args.pop("output")
        try:
            if output and os.path.exists(output):
                parser.error("Choose a new output file")
            result = run_trace(**args)
            if output:
                save(result, output)
                result = dict(output=output, source=result["source"], nodes=len(result["nodes"]),
                              edges=len(result["citing_to_cited"]), pruned=result["pruned"],
                              warnings=result["warnings"][:3],
                              fallback=result.get("semantic_scholar_warnings", [])[:3])
            print(json.dumps(result, ensure_ascii=False, indent=2))
        except API_ERRORS + (OSError,) as exc:
            parser.error(str(exc))

