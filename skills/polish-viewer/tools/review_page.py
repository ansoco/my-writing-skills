#!/usr/bin/env python3
"""Review page: discuss the polishing of a paper paragraph by paragraph.

    python3 tools/review_page.py add COPY --file F --lines A-B --title T   new paragraph (text on stdin)
    python3 tools/review_page.py start COPY                                open the local page
    python3 tools/review_page.py stop COPY                                 close it
    python3 tools/review_page.py wait COPY                                 wait for comments from the page
    python3 tools/review_page.py reply COPY PARAGRAPH --answers m1,m2      answer them (text on stdin)
    python3 tools/review_page.py show COPY PARAGRAPH                       a paragraph as it stands now
    python3 tools/review_page.py update-original COPY PARAGRAPH --lines A-B  the .tex changed: start from it again
    python3 tools/review_page.py status COPY                               where every paragraph stands

COPY is the folder with the .tex files: a copy of the paper or the paper itself.
Everything is kept in COPY/.polish/. Nothing here ever writes a .tex file. The page is served on
127.0.0.1 only. The waiting agent writes the Chinese for English edited on the page.
How an agent uses this: ../SKILL.md
"""
import argparse
import contextlib
import errno
import json
import mimetypes
import os
import re
import secrets
import shlex
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from difflib import SequenceMatcher
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn
from urllib.parse import urlsplit

WINDOWS = os.name == "nt"
if WINDOWS:
    import msvcrt
else:
    import fcntl
    msvcrt = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import latex_compare  # noqa: E402
from chinese_check import problem_with_chinese, reordered_lines  # noqa: E402

ASSETS = Path(__file__).resolve().parent / "review_page_assets"
FOLDER = ".polish"
DEFAULT_PORT = 8765
MAX_REQUEST = 200_000
MAX_TEXT = 20_000
SECTIONS = {
    "original_chinese": "原文的中文语义",
    "english": "英文修订稿",
    "chinese": "修订稿的中文语义",
    "reason": "修改理由",
    "reply": "给用户的回复",
}


class ReviewError(Exception):
    """Something the user or the agent has to fix; the message is shown as is."""


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------- the .tex files


def read_lines(path):
    try:
        return [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()]
    except FileNotFoundError:
        return []


def neighbours(lines, start, end):
    """The lines around lines[start:end], so text added right next to it is noticed."""
    return [lines[start - 1] if start else "", lines[end] if end < len(lines) else ""]


def find_block(lines, text):
    """Start indices at which text stands in lines."""
    wanted = text.split("\n")
    return [
        i for i in range(len(lines) - len(wanted) + 1)
        if lines[i] == wanted[0] and lines[i:i + len(wanted)] == wanted
    ]


def same_places(lines, text, around):
    size = len(text.split("\n"))
    return [i for i in find_block(lines, text) if neighbours(lines, i, i + size) == around]


def nearest_paragraph(lines, text):
    """The paragraph now in the file that looks most like text, or ""."""
    blocks, block = [], []
    for line in lines + [""]:
        if line:
            block.append(line)
        elif block:
            blocks.append("\n".join(block))
            block = []
    words, best, best_ratio = text.split(), "", 0.4
    for candidate in blocks:
        ratio = SequenceMatcher(None, words, candidate.split(), autojunk=False).ratio()
        if ratio > best_ratio:
            best, best_ratio = candidate, ratio
    return best


def source_status(copy, paragraph):
    """Is the original still in the copy? status: unchanged, written, changed or missing."""
    original = paragraph["original"]
    lines = read_lines(copy / paragraph["file"])
    size = len(original["text"].split("\n"))
    places = same_places(lines, original["text"], original["neighbours"])
    # With identical paragraphs in the file, a missing one means this one may have changed.
    if len(places) == original.get("places", 1):
        start = places[original.get("place", 0)]
        return {"status": "unchanged", "lines": [start + 1, start + size]}
    revised = paragraph["revisions"][-1]["english"]
    found = find_block(lines, revised)
    if found and revised != original["text"]:
        return {"status": "written", "lines": [found[0] + 1, found[0] + len(revised.split("\n"))]}
    current = nearest_paragraph(lines, original["text"])
    return {"status": "changed" if current else "missing", "lines": None, "current": current}


def take_lines(copy, file, span):
    path = (copy / file).resolve()
    if copy not in path.parents or not path.is_file():
        raise ReviewError(f"稿件里没有这个文件：{file}")
    match = re.fullmatch(r"(\d+)-(\d+)", span)
    lines = read_lines(path)
    if not match or not 1 <= int(match.group(1)) <= int(match.group(2)) <= len(lines):
        raise ReviewError(f"行号范围不对：{span}（文件共 {len(lines)} 行，写法如 3-5）")
    start, end = int(match.group(1)) - 1, int(match.group(2))
    if not lines[start] or not lines[end - 1]:
        raise ReviewError("选中的第一行和最后一行不能是空行")
    text, around = "\n".join(lines[start:end]), neighbours(lines, start, end)
    places = same_places(lines, text, around)
    return {
        "text": text, "neighbours": around,
        "places": len(places), "place": places.index(start),
        "taken_at": now(),
    }


def find_copy(name):
    copy = Path(name).resolve()
    if not copy.is_dir():
        raise ReviewError(f"找不到稿件文件夹：{name}")
    return copy


def main_document(copy):
    """The .tex with \\documentclass: its preamble has the macros and it names the .bib. None if there is none."""
    found = []
    for path in copy.glob("*.tex"):
        text, _ = latex_compare.split_comments(path.read_text(encoding="utf-8", errors="replace"))
        if r"\documentclass" in text and r"\begin{document}" in text:
            found.append(path)
    return min(found, key=lambda path: (path.stem != "main", len(path.name), path.name), default=None)


def text_macros(copy):
    """Simple \\newcommand definitions from the preamble: {name: definition}."""
    macros = {}
    document = main_document(copy)
    text = document.read_text(encoding="utf-8", errors="replace") if document else ""
    text, _ = latex_compare.split_comments(text.split(r"\begin{document}")[0])
    pattern = re.compile(r"\\(?:re|provide)?newcommand\*?\s*\{?(\\[A-Za-z]+)\}?\s*(\[\d\])?\s*(?=\{)")
    for match in pattern.finditer(text):
        end = latex_compare.group_end(text, match.end())
        if end > 0 and "@" not in text[match.end():end]:
            macros[match.group(1)] = text[match.end() + 1:end - 1].replace(r"\xspace", "")
    return macros


def citation_names(copy):
    """{BibTeX key: "Example et al. 2020"}, to show citations the way the PDF does."""
    document = main_document(copy)
    text = document.read_text(encoding="utf-8", errors="replace") if document else ""
    match = re.search(r"\\(?:bibliography|addbibresource(?:\[[^\]]*\])?)\{([^},]+)", text)
    bib = copy / (match.group(1).strip().removesuffix(".bib") + ".bib") if match else None
    if not bib or not bib.is_file():
        return {}
    names = {}
    for entry in re.split(r"(?m)^\s*@", bib.read_text(encoding="utf-8")):
        key = re.match(r"\w+\s*\{\s*([^,\s]+)\s*,", entry)
        author = re.search(r"(?is)\bauthor\s*=\s*[{\"](.*?)[}\"]\s*,?\s*\n", entry)
        year = re.search(r"(?i)\byear\s*=\s*[{\"]?(\d{4})", entry)
        if not (key and author and year):
            continue
        people = [
            re.sub(r"\\.|[{}]", "", person.split(",")[0] if "," in person else person.split()[-1]).strip()
            for person in re.split(r"\s+and\s+", author.group(1).strip()) if person.strip()
        ]
        if not people:
            continue
        who = people[0] if len(people) == 1 else (
            " & ".join(people) if len(people) == 2 else people[0] + " et al."
        )
        names[key.group(1)] = f"{who} {year.group(1)}"
    return names


# ---------------------------------------------------------------- saved discussion


@contextlib.contextmanager
def file_lock(path, *, blocking=False, probe=False):
    """Lock byte zero on Windows, the whole file on Unix. Probes never create files."""
    with open(path, "rb" if probe else "a+b") as handle:
        if msvcrt is None:
            mode = fcntl.LOCK_SH if probe else fcntl.LOCK_EX
            fcntl.flock(handle, mode if blocking else mode | fcntl.LOCK_NB)
            yield handle
            return

        # Locking beyond EOF works even for an empty file. All handles use offset zero.
        handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                if not blocking:
                    raise BlockingIOError(errno.EAGAIN, "lock busy") from error
                time.sleep(0.05)
        try:
            yield handle
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


class Discussion:
    """COPY/.polish/discussion.json, shared by the page server and the agent's commands."""

    def __init__(self, copy):
        self.copy = copy
        self.folder = copy / FOLDER
        self.path = self.folder / "discussion.json"

    def read(self):
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ReviewError(f"{self.copy.name} 还没有要审阅的段落，先用 add 添加")
        except ValueError as error:
            raise ReviewError(f"讨论记录无法读取，已停止以免覆盖：{self.path}（{error}）")
        return state

    @contextlib.contextmanager
    def changing(self, create=False):
        """Read, let the caller change, save. One process at a time; on an error nothing is saved."""
        if create:
            self.folder.mkdir(exist_ok=True)
            (self.folder / ".gitignore").write_text("*\n", encoding="utf-8")  # never part of the paper's repository
        elif not self.path.is_file():
            self.read()
        with file_lock(self.folder / "discussion.lock", blocking=True):
            if create and not self.path.exists():
                state = {"next_message": 1, "paragraphs": []}
            else:
                state = self.read()
            yield state
            temporary = self.path.with_suffix(".saving")
            with open(temporary, "w", encoding="utf-8") as out:
                json.dump(state, out, ensure_ascii=False, indent=1)
                out.flush()
                os.fsync(out.fileno())
            # On Windows a simultaneous reader can briefly prevent an atomic rename.
            for attempt in range(21):
                try:
                    os.replace(temporary, self.path)
                    break
                except PermissionError:
                    if not WINDOWS or attempt == 20:
                        raise
                    time.sleep(0.05)


def find_paragraph(state, paragraph_id):
    for paragraph in state["paragraphs"]:
        if paragraph["id"] == paragraph_id:
            return paragraph
    raise ReviewError(f"没有段落 {paragraph_id}")


def unanswered(paragraph):
    return [m for m in paragraph["messages"] if m["from"] == "user" and not m["answered_at"]]


def new_message(state, paragraph, sender, text, **extra):
    message = dict(
        id=f"m{state['next_message']}", text=text, at=now(),
        revision=len(paragraph["revisions"]), **{"from": sender}, **extra,
    )
    state["next_message"] += 1
    paragraph["messages"].append(message)
    return message


def checked_text(value, name):
    if not isinstance(value, str):
        raise ReviewError(f"{name}格式不对")
    value = value.replace("\r\n", "\n").strip()
    if len(value) > MAX_TEXT:
        raise ReviewError(f"{name}太长（上限 {MAX_TEXT} 字）")
    return value


def add_comment(discussion, paragraph_id, request_id, text, chinese, revision):
    """Save a comment from the page. Sending the same request again changes nothing."""
    text = checked_text(text, "意见")
    chinese = checked_text(chinese, "中文")
    if not isinstance(request_id, str) or not re.fullmatch(r"[\w-]{8,64}", request_id):
        raise ReviewError("请求编号格式不对")
    with discussion.changing() as state:
        paragraph = find_paragraph(state, paragraph_id)
        if type(revision) is not int or not 1 <= revision <= len(paragraph["revisions"]):
            raise ReviewError("版本号不对，请刷新页面")
        if chinese == paragraph["revisions"][revision - 1]["chinese"]:
            chinese = ""
        if chinese and paragraph["revisions"][revision - 1].get("chinese_pending"):
            raise ReviewError("中文正在更新，等更新完再改")
        if not text and not chinese:
            raise ReviewError("还没有写意见，也没有改中文")
        for earlier in paragraph["messages"]:
            if earlier.get("request_id") == request_id:
                if (earlier["text"], earlier["chinese"], earlier["revision"]) == (text, chinese, revision):
                    return
                raise ReviewError("这个请求编号已经用于另一条意见，请重新发送")
        message = new_message(
            state, paragraph, "user", text,
            chinese=chinese, request_id=request_id, read_at=None, answered_at=None,
        )
        message["revision"] = revision
        paragraph["accepted"] = None


def accept(discussion, paragraph_id, revision, despite_differences):
    """Record the decision. Never touches the .tex."""
    with discussion.changing() as state:
        paragraph = find_paragraph(state, paragraph_id)
        if type(revision) is not int or revision != len(paragraph["revisions"]):
            raise ReviewError("页面显示的不是最新一版，请看过最新修改后再接受")
        if unanswered(paragraph):
            raise ReviewError("这一段还有意见没有回复，先等 agent 处理完")
        if source_status(discussion.copy, paragraph)["status"] != "unchanged":
            raise ReviewError("稿件里的原文已变，请先让 agent 更新这一段")
        english = paragraph["revisions"][-1]["english"]
        checks = latex_compare.compare(paragraph["original"]["text"], english)
        different = [c["label"] for c in checks if c["status"] == "different"]
        if different and despite_differences is not True:
            raise ReviewError("检查有不一致（" + "、".join(different) + "），请先勾选确认")
        paragraph["accepted"] = {"revision": revision, "at": now(), "despite": different}
        # Every sentence with it, so changing one later leaves the others decided.
        paragraph["accepted_sentences"] = [
            [s["original"], s["english"]] for s in latex_compare.sentences(paragraph["original"]["text"], english) if s["changed"]]


def withdraw(discussion, paragraph_id):
    with discussion.changing() as state:
        find_paragraph(state, paragraph_id)["accepted"] = None


def edit_english(discussion, paragraph_id, english, base):
    """Save English the user wrote on the page as a new revision. The agent that runs wait writes its Chinese.

    Returns the number of the revision that now holds this English.
    """
    english = tidy_english(checked_text(english, "英文"))
    if not english:
        raise ReviewError("英文是空的")
    with discussion.changing() as state:
        paragraph = find_paragraph(state, paragraph_id)
        last = paragraph["revisions"][-1]
        if english == last["english"]:
            return len(paragraph["revisions"])
        if type(base) is not int or base != len(paragraph["revisions"]):
            raise ReviewError("你编辑期间出现了更新的一版")
        if source_status(discussion.copy, paragraph)["status"] != "unchanged":
            raise ReviewError("稿件里的原文已变，请先让 agent 更新这一段")
        paragraph.setdefault("agent_saw", len(paragraph["revisions"]))
        chinese = known_chinese(paragraph, english)
        paragraph["revisions"].append({
            "english": english, "chinese": chinese or last["chinese"], "reason": "你直接改了英文。",
            "at": now(), "by": "user", "chinese_pending": not chinese,
        })
        paragraph["accepted"] = None
        new_message(state, paragraph, "edit", "")
        return len(paragraph["revisions"])


def known_chinese(paragraph, english):
    """Chinese put together from earlier versions, when every sentence was in one of them; else "".

    A sentence that was translated in more than one way depends on its context: that is for the agent.
    """
    known, whole = {}, ""
    versions = [paragraph["original"]] + [
        r for r in paragraph["revisions"] if not r.get("chinese_pending")]
    for version in versions:
        text = version.get("text", version.get("english"))
        if text == english:
            whole = version["chinese"]
        source, chinese = latex_compare.units(text), latex_compare.units(version["chinese"])
        if len(source) == len(chinese):
            for unit, meaning in zip(source, chinese):
                known.setdefault(unit, set()).add(meaning.strip())
    found = [known.get(unit, ()) for unit in latex_compare.units(english)]
    return whole or ("\n".join(min(f) for f in found) if all(len(f) == 1 for f in found) else "")


def decide_sentence(discussion, paragraph_id, revision, number, accepted):
    """Record that one sentence is accepted, or no longer. It holds as long as the sentence stays as it is."""
    with discussion.changing() as state:
        paragraph = find_paragraph(state, paragraph_id)
        if type(revision) is not int or revision != len(paragraph["revisions"]):
            raise ReviewError("页面显示的不是最新一版，请看过最新修改后再决定")
        if source_status(discussion.copy, paragraph)["status"] != "unchanged":
            raise ReviewError("稿件里的原文已变，请先让 agent 更新这一段")
        found = latex_compare.sentences(paragraph["original"]["text"], paragraph["revisions"][-1]["english"])
        if type(number) is not int or not 0 <= number < len(found) or not found[number]["changed"]:
            raise ReviewError("没有这一句的修改，请刷新页面")
        pair = [found[number]["original"], found[number]["english"]]
        kept = [d for d in paragraph.get("accepted_sentences", []) if d != pair]
        paragraph["accepted_sentences"] = kept + [pair] if accepted is True else kept


def accepted_sentences(paragraph):
    """English of the accepted sentences that still stand in the newest version."""
    decided = paragraph.get("accepted_sentences", [])
    found = latex_compare.sentences(paragraph["original"]["text"], paragraph["revisions"][-1]["english"])
    return [s["english"] for s in found if s["changed"] and [s["original"], s["english"]] in decided]


def wants_chinese(paragraph):
    return bool(paragraph["revisions"][-1].get("chinese_pending"))


# ---------------------------------------------------------------- what the page shows


def is_locked(path):
    """True while another process holds the lock file (released even if it crashes)."""
    try:
        with file_lock(path, probe=True):
            return False
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True


def tokens(text):
    return [token.as_dict() for token in latex_compare.scan(text)]


def plain_percent(text):
    """In Chinese text, reasons and messages a bare % is a percent sign, not a comment."""
    return re.sub(r"(\\.)|%", lambda m: m.group(1) or r"\%", text, flags=re.S)


def note_tokens(text):
    return tokens(plain_percent(text))


def shown_reason(revisions):
    """The user's own edits bring no reason, so the agent's last one stays: sentences not decided yet need it."""
    number = max(n for n, r in enumerate(revisions, 1) if n == 1 or r.get("by") != "user")
    reason = revisions[number - 1]["reason"]
    return reason if number == len(revisions) else f"{reason}\n（这是第 {number} 版的理由，之后你直接改过英文。）"


def page_state(discussion):
    state, copy = discussion.read(), discussion.copy
    paragraphs = []
    for paragraph in state["paragraphs"]:
        original, revisions = paragraph["original"], paragraph["revisions"]
        latest = revisions[-1]
        source = source_status(copy, paragraph)
        original_chinese, revised_chinese = latex_compare.diff_chinese(
            plain_percent(original["chinese"]), plain_percent(latest["chinese"]))
        if source.get("current"):
            source["diff"] = latex_compare.diff(original["text"], source.pop("current"))
        paragraphs.append({
            "id": paragraph["id"],
            "title": paragraph["title"],
            "file": paragraph["file"],
            "formula_test": paragraph["formula_test"],
            "source": source,
            "original": {"tokens": tokens(original["text"]), "chinese": original_chinese},
            "revision": {
                "number": len(revisions),
                "at": latest["at"],
                "reason": note_tokens(shown_reason(revisions)),
                "tokens": tokens(latest["english"]),
                "chinese": revised_chinese,
                "chinese_text": latest["chinese"],
                "english_text": latest["english"],
                "by": latest.get("by", "agent"),
                "chinese_pending": wants_chinese(paragraph),
                "chinese_read_at": latest.get("chinese_read_at"),
                "diff": latex_compare.diff(original["text"], latest["english"]),
                "diff_from_previous": latex_compare.diff(revisions[-2]["english"], latest["english"])
                if len(revisions) > 1 else None,
                "sentences": [
                    dict(s, accepted=[s["original"], s["english"]] in paragraph.get("accepted_sentences", []))
                    for s in latex_compare.sentences(original["text"], latest["english"])],
                "sentences_from_previous": latex_compare.sentences(revisions[-2]["english"], latest["english"])
                if len(revisions) > 1 else None,
            },
            "checks": latex_compare.compare(original["text"], latest["english"]),
            "messages": [
                dict(m, tokens=note_tokens(m["text"]),
                     chinese_tokens=note_tokens(m.get("chinese", "")))
                for m in paragraph["messages"]
            ],
            "accepted": paragraph["accepted"],
        })
    return {
        "copy": copy.name,
        "agent_waiting": is_locked(discussion.folder / "agent_waiting.lock"),
        "macros": text_macros(copy),
        "citations": citation_names(copy),
        "paragraphs": paragraphs,
    }


# ---------------------------------------------------------------- local server


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True

    def __init__(self, port, discussion, token):
        self.discussion, self.token = discussion, token
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        # HTTPServer looks up the machine's name here, which can hang for seconds
        bind_option = socket.SO_EXCLUSIVEADDRUSE if WINDOWS else socket.SO_REUSEADDR
        self.socket.setsockopt(socket.SOL_SOCKET, bind_option, 1)
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = self.server_address

class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "ReviewPage", ""

    def answer(self, status, body, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; img-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def refuse(self, status, message):
        self.answer(status, {"error": message})

    def from_this_page(self, needs_token):
        """Other web pages must not read or send anything here.

        Host: stops a foreign name that resolves to 127.0.0.1. Origin and the
        token (only readable from this page itself): stop cross-site requests.
        """
        own = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in own or (origin is not None and origin != f"http://{host}"):
            self.refuse(403, "只接受审阅页面自己的请求")
            return False
        sent = self.headers.get("X-Review-Page-Token", "")
        if needs_token and not secrets.compare_digest(sent.encode(), self.server.token.encode()):
            self.refuse(403, "页面已过期，请刷新")
            return False
        return True

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.from_this_page(needs_token=path.startswith("/api/")):
            return
        if path == "/":
            page = (ASSETS / "page.html").read_text(encoding="utf-8")
            self.answer(200, page.replace("{{TOKEN}}", self.server.token).encode("utf-8"),
                        "text/html; charset=utf-8")
        elif path == "/api/state":
            try:
                self.answer(200, page_state(self.server.discussion))
            except ReviewError as error:
                self.refuse(500, str(error))
        elif path.startswith("/assets/"):
            file = (ASSETS / path[len("/assets/"):]).resolve()
            if ASSETS not in file.parents or not file.is_file():
                self.refuse(404, "没有这个文件")
                return
            kind = {".woff2": "font/woff2", ".js": "text/javascript; charset=utf-8"}.get(
                file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self.answer(200, file.read_bytes(), kind)
        else:
            self.refuse(404, "没有这个页面")

    do_HEAD = do_GET

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_REQUEST:
            self.refuse(413, "内容太长或没有写明长度")
            return
        raw = self.rfile.read(int(length))
        if not self.from_this_page(needs_token=True):
            return
        if self.headers.get_content_type() != "application/json":
            self.refuse(415, "只接受 JSON")
            return
        try:
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self.refuse(400, "内容格式不对")
            return
        discussion, paragraph = self.server.discussion, body.get("paragraph")
        saved = {"saved": True}
        try:
            if self.path == "/api/comment":
                add_comment(discussion, paragraph, body.get("request_id"), body.get("text", ""),
                            body.get("chinese", ""), body.get("revision"))
            elif self.path == "/api/accept":
                accept(discussion, paragraph, body.get("revision"), body.get("despite_differences"))
            elif self.path == "/api/edit":
                saved["revision"] = edit_english(
                    discussion, paragraph, body.get("english", ""), body.get("revision"))
            elif self.path == "/api/sentence":
                decide_sentence(discussion, paragraph, body.get("revision"), body.get("sentence"), body.get("accepted"))
            elif self.path == "/api/withdraw":
                withdraw(discussion, paragraph)
            else:
                self.refuse(404, "没有这个操作")
                return
            self.answer(200, saved)
        except ReviewError as error:
            self.refuse(409, str(error))
        except OSError as error:
            self.refuse(500, f"没有保存成功：{error}")

    def log_message(self, form, *arguments):
        if self.command != "GET":
            super().log_message(form, *arguments)


def page_address(folder):
    """Port and token are kept, so a page left open still works after a restart."""
    try:
        saved = json.loads((folder / "page_address.json").read_text(encoding="utf-8"))
        return saved["port"], saved["token"]
    except (OSError, ValueError, KeyError):
        return None, secrets.token_urlsafe(24)


def serve(copy, port):
    discussion = Discussion(copy)
    discussion.read()
    folder = discussion.folder
    lock_path = folder / "server.lock"
    with contextlib.ExitStack() as stack:
        try:
            lock = stack.enter_context(file_lock(lock_path))
        except BlockingIOError:
            raise ReviewError("这份稿件的审阅页面已经开着")
        run_server(discussion, port, lock)


def run_server(discussion, port, lock):
    folder = discussion.folder
    lock_path = folder / "server.lock"
    stop_request = folder / "stop_request"
    if stop_request.exists():
        stop_request.unlink()

    saved_port, token = page_address(folder)
    first = port or saved_port or DEFAULT_PORT
    server = None
    for candidate in [first] if port else range(first, first + 20):
        try:
            server = Server(candidate, discussion, token)
            break
        except OSError:
            continue
    if server is None:
        raise ReviewError(f"端口 {first} 已被占用，请用 --port 换一个")
    address = folder / "page_address.json"
    with open(os.open(address, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
        json.dump({"port": server.server_port, "token": token}, out)

    def stop_when_asked():
        """Also stops when .polish/ was cleaned up, so no server is left behind."""
        mine = os.fstat(lock.fileno()).st_ino
        while True:
            time.sleep(0.5)
            try:
                # Windows holds the file open without delete sharing.
                same_lock = lock_path.exists() if WINDOWS else os.stat(lock_path).st_ino == mine
                if same_lock and not stop_request.exists():
                    continue
            except FileNotFoundError:
                pass
            server.shutdown()
            return

    threading.Thread(target=stop_when_asked, daemon=True).start()
    print(f"审阅页面：http://127.0.0.1:{server.server_port}/", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    server.server_close()
    with contextlib.suppress(FileNotFoundError):
        stop_request.unlink()


def start(copy, port):
    """Run serve() on its own, so it outlives the command that started it."""
    discussion = Discussion(copy)
    discussion.read()
    folder = discussion.folder
    if not is_locked(folder / "server.lock"):
        command = [sys.executable, str(Path(__file__).resolve()), "serve", str(copy)]
        if port:
            command += ["--port", str(port)]
        log_path = folder / "server.log"
        options = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                   if WINDOWS else {"start_new_session": True})
        with open(log_path, "w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options
            )
        deadline = time.time() + 10
        while b"http://" not in log_path.read_bytes():
            if process.poll() is not None or time.time() > deadline:
                raise ReviewError("页面没有启动成功：" + log_path.read_text(encoding="utf-8").strip())
            time.sleep(0.1)
    saved_port, _ = page_address(folder)
    if saved_port is None:
        raise ReviewError("页面已经开着，但查不到地址。先 stop 再 start")
    print(f"审阅页面：http://127.0.0.1:{saved_port}/")


def stop(copy):
    folder = copy / FOLDER
    if not is_locked(folder / "server.lock"):
        print("页面没有在运行")
        return
    (folder / "stop_request").touch()
    deadline = time.time() + 10
    while is_locked(folder / "server.lock"):
        if time.time() > deadline:
            raise ReviewError("页面没有在 10 秒内停下")
        time.sleep(0.1)
    print("页面已关闭，讨论记录还在")


# ---------------------------------------------------------------- the agent's side


def read_sections(required, optional=()):
    """Parse stdin: `=== name ===` lines, each followed by its text."""
    parts = re.split(r"(?m)^=== *(\w+) *===[ \t]*\n", sys.stdin.read())
    names = parts[1::2]
    sections = {name: text.strip() for name, text in zip(names, parts[2::2])}
    known = set(required) | set(optional)
    problems = [f"多出 {n}" for n in names if n not in known]
    problems += [f"{n} 写了两次" for n in set(names) if names.count(n) > 1]
    problems += [f"缺少 {n}（{SECTIONS[n]}）" for n in required if not sections.get(n)]
    problems += [f"{n} 是空的" for n in optional if n in sections and not sections[n]]
    if parts[0].strip():
        problems.append("第一个 === 名称 === 之前有多余内容")
    if problems:
        raise ReviewError("输入有问题：" + "；".join(problems))
    return sections


def tidy_english(text):
    lines = [line.rstrip() for line in text.split("\n")]
    if "" in lines:
        raise ReviewError("english 中间有空行，会变成两段")
    return "\n".join(lines)


def revision_from(sections):
    return {
        "english": tidy_english(sections["english"]),
        "chinese": sections["chinese"],
        "reason": sections["reason"],
        "at": now(),
    }


def add_paragraph(copy, arguments):
    sections = read_sections(["original_chinese", "english", "chinese", "reason"])
    original = take_lines(copy, arguments.file, arguments.lines)
    original["chinese"] = sections["original_chinese"]
    with Discussion(copy).changing(create=True) as state:
        for other in state["paragraphs"]:
            if other["file"] == arguments.file and other["original"]["text"] == original["text"]:
                raise ReviewError(f"这一段已经在页面上：{other['id']}")
        paragraph = {
            "id": f"p{len(state['paragraphs']) + 1}",
            "title": arguments.title,
            "file": arguments.file,
            "formula_test": arguments.formula_test,
            "original": original,
            "revisions": [revision_from(sections)],
            "messages": [],
            "accepted": None,
            "agent_saw": 1,
        }
        state["paragraphs"].append(paragraph)
    print(f"已添加 {paragraph['id']}：{arguments.title}")
    print_checks(paragraph)


def reply(copy, arguments):
    sections = read_sections(["reply"], ["english", "chinese", "reason"])
    given = [name for name in ("english", "chinese", "reason") if name in sections]
    if given and len(given) < 3:
        raise ReviewError("改英文时 english、chinese、reason 三项都要写")
    answers = [a for a in arguments.answers.split(",") if a]
    discussion = Discussion(copy)
    with discussion.changing() as state:
        paragraph = find_paragraph(state, arguments.paragraph)
        waiting = {m["id"]: m for m in unanswered(paragraph)}
        for answer in answers:
            if answer not in waiting:
                raise ReviewError(f"{answer} 不是 {paragraph['id']} 中待回复的意见")
            if not waiting[answer]["read_at"]:
                raise ReviewError(f"{answer} 还没有读过，先运行 wait")
        if given:
            if source_status(copy, paragraph)["status"] != "unchanged":
                raise ReviewError("稿件里的原文已变，先用 update-original 更新这一段")
            check_agent_saw_latest(discussion, paragraph)
            revision = revision_from(sections)
            last = paragraph["revisions"][-1]
            settled = accepted_sentences(paragraph)
            if (revision["english"], revision["chinese"]) == (last["english"], last["chinese"]):
                raise ReviewError("英文和中文都没有变化，只写 reply 即可")
            paragraph["revisions"].append(revision)
            paragraph["agent_saw"] = len(paragraph["revisions"])
            paragraph["accepted"] = None
        new_message(state, paragraph, "agent", sections["reply"], answers=answers, revised=bool(given))
        for answer in answers:
            waiting[answer]["answered_at"] = now()
    print(f"已回复 {paragraph['id']}" + (f"，现在是第 {len(paragraph['revisions'])} 版" if given else ""))
    if given:
        print_checks(paragraph)
        for sentence in settled:
            if sentence not in accepted_sentences(paragraph):
                print(f"  用户已接受的句子变了。不是用户要求的，就立刻再回复一版改回去：\n    {sentence}")


def write_chinese(copy, arguments):
    """Chinese for English the user edited. It joins that revision; the English stays the user's."""
    chinese = read_sections(["chinese"])["chinese"]
    with Discussion(copy).changing() as state:
        paragraph = find_paragraph(state, arguments.paragraph)
        last = paragraph["revisions"][-1]
        if arguments.revision != len(paragraph["revisions"]) or not wants_chinese(paragraph):
            raise ReviewError(f"{paragraph['id']} 第 {arguments.revision} 版现在不需要中文，可能用户又改了。重新运行 wait")
        problem = problem_with_chinese(chinese, last["english"])
        if problem:
            raise ReviewError(problem + "。中文每行对应一行英文，公式和引用照抄")
        last["chinese"], last["chinese_pending"] = chinese, False
    print(f"已更新 {paragraph['id']} 第 {arguments.revision} 版的中文")
    moved = reordered_lines(chinese, last["english"])
    if moved:
        print("请看一眼：第 " + "、".join(map(str, moved)) + " 行的公式或引用顺序和英文不同。中文语序需要就不用改；写反了就用 reply 改正")


def check_agent_saw_latest(discussion, paragraph):
    """The agent must not replace English the user typed after the agent last looked."""
    number = len(paragraph["revisions"])
    if paragraph.get("agent_saw", number) < number:
        raise ReviewError(
            f"用户刚直接改了英文，现在是第 {number} 版。先运行 show {copy_name(discussion.copy)} {paragraph['id']} "
            "看最新文字，在它的基础上改，再回复")


def show(copy, arguments):
    """Print a paragraph as it stands now, and note that the agent has seen it."""
    with Discussion(copy).changing() as state:
        paragraph = find_paragraph(state, arguments.paragraph)
        paragraph["agent_saw"] = len(paragraph["revisions"])
    print_paragraph(copy, paragraph)


def update_original(copy, arguments):
    sections = read_sections(["original_chinese", "english", "chinese", "reason"])
    discussion = Discussion(copy)
    with discussion.changing() as state:
        paragraph = find_paragraph(state, arguments.paragraph)
        check_agent_saw_latest(discussion, paragraph)
        original = take_lines(copy, paragraph["file"], arguments.lines)
        original["chinese"] = sections["original_chinese"]
        paragraph.setdefault("earlier_originals", []).append(paragraph["original"])
        paragraph["original"] = original
        paragraph["revisions"].append(revision_from(sections))
        paragraph["agent_saw"] = len(paragraph["revisions"])
        paragraph["accepted"] = None
        new_message(state, paragraph, "agent", "稿件里的原文变了，已按现在的原文重新给出修订稿。",
                    answers=[], revised=True)
    print(f"{paragraph['id']} 已改用现在的原文，现在是第 {len(paragraph['revisions'])} 版")
    print_checks(paragraph)


def print_checks(paragraph):
    checks = latex_compare.compare(paragraph["original"]["text"], paragraph["revisions"][-1]["english"])
    for check in checks:
        if check["status"] != "same":
            detail = [f"少了 {t}" for t in check["missing"]] + [f"多了 {t}" for t in check["extra"]]
            word = "不一致" if check["status"] == "different" else "请看一眼"
            print(f"  检查 {check['label']}：{word}。" + "；".join(detail + [check["note"]] * bool(check["note"])))
    if all(check["status"] == "same" for check in checks):
        print("  检查：公式、引用、标签、交叉引用和数字都一致")


SOURCE_WORDS = {
    "unchanged": "和稿件一致",
    "written": "稿件里已经是修订稿",
    "changed": "稿件里的原文已变，先用 update-original",
    "missing": "稿件里找不到这一段，先查清楚",
}


def print_paragraph(copy, paragraph):
    latest = paragraph["revisions"][-1]
    print(f"\n######## {paragraph['id']} {paragraph['title']}（{paragraph['file']}）")
    print(f"原文状态：{SOURCE_WORDS[source_status(copy, paragraph)['status']]}")
    print(f"\n--- 原文\n{paragraph['original']['text']}")
    writer = "，用户直接改的" if latest.get("by") == "user" else ""
    print(f"\n--- 当前英文，第 {len(paragraph['revisions'])} 版{writer}\n{latest['english']}")
    settled = accepted_sentences(paragraph)
    if settled and not paragraph["accepted"]:
        print("\n--- 用户已接受的句子，不要再改\n" + "\n".join(settled))
    stale = "（还没跟上英文的改动）" if wants_chinese(paragraph) else ""
    print(f"\n--- 当前中文语义{stale}\n{latest['chinese']}")


def print_comments(copy, paragraph, comments):
    print_paragraph(copy, paragraph)
    for comment in comments:
        print(f"\n--- 用户意见 {comment['id']}（针对第 {comment['revision']} 版，{comment['at']}）")
        if comment["text"]:
            print(comment["text"])
        if comment["chinese"]:
            before = paragraph["revisions"][comment["revision"] - 1]["chinese"]
            print(f"用户把中文语义\n  从：{before}\n  改为：{comment['chinese']}")
    if wants_chinese(paragraph):
        number = len(paragraph["revisions"])
        ready = [r for r in paragraph["revisions"] if not r.get("chinese_pending")][-1]
        print(f"\n用户直接改了英文，请更新中文。上面的中文对应的旧英文是：\n{ready['english']}")
        print(f"\n更新命令：{next_command('chinese', copy)} {paragraph['id']} --revision {number}")
        print("标准输入给 === chinese === 和全文中文：每行对应一行英文，没变的句子照抄上面的中文，公式和引用照抄源码。"
              "不改用户的英文；有语法错误或论断变了，另用 reply 只写 === reply === 提醒。")
    if not comments:
        return
    ids = ",".join(c["id"] for c in comments)
    print(f"\n回复命令：{next_command('reply', copy)} {paragraph['id']} --answers {ids}")


def next_command(action, copy):
    args = [sys.executable, str(Path(__file__).resolve()), action, copy_name(copy)]
    if WINDOWS:
        return "& " + " ".join("'" + arg.replace("'", "''") + "'" for arg in args)
    return shlex.join(args)


def copy_name(copy):
    try:
        return str(copy.relative_to(Path.cwd()))
    except ValueError:
        return str(copy)


def finished(copy, state):
    """The decisions, once every paper paragraph is accepted and still stands; else []."""
    paper = [p for p in state["paragraphs"] if not p["formula_test"]] or state["paragraphs"]
    for paragraph in paper:
        if not paragraph["accepted"] or source_status(copy, paragraph)["status"] in ("changed", "missing"):
            return []
    return [[p["id"], p["accepted"]["revision"], p["accepted"]["at"]] for p in paper]


def wait(copy, minutes):
    """Return when there are unanswered comments or edits without Chinese, or all is accepted.

    Both are given again until they are dealt with. The same set of decisions is reported once.
    """
    discussion = Discussion(copy)
    discussion.read()
    lock_path = discussion.folder / "agent_waiting.lock"
    with contextlib.ExitStack() as stack:
        for attempt in range(20):  # The page briefly takes the lock to probe it.
            try:
                stack.enter_context(file_lock(lock_path))
                break
            except BlockingIOError:
                time.sleep(0.05)
        else:
            raise ReviewError("已经有一个会话在等这份稿件的意见")
        wait_for_comments(discussion, minutes)


def wait_for_comments(discussion, minutes):
    copy = discussion.copy
    deadline = time.time() + minutes * 60
    while True:
        state = discussion.read()
        if any(unanswered(p) or wants_chinese(p) for p in state["paragraphs"]):
            found = []
            with discussion.changing() as state:
                for paragraph in state["paragraphs"]:
                    comments = unanswered(paragraph)
                    for comment in comments:
                        comment["read_at"] = now()
                    if wants_chinese(paragraph):
                        paragraph["revisions"][-1]["chinese_read_at"] = now()
                    if comments or wants_chinese(paragraph):
                        paragraph["agent_saw"] = len(paragraph["revisions"])
                        found.append((paragraph, comments))
            for paragraph, comments in found:
                print_comments(copy, paragraph, comments)
            return
        decisions = finished(copy, state)
        if decisions and decisions != state.get("reported_decisions"):
            with discussion.changing() as state:
                state["reported_decisions"] = decisions
            print("论文段落都已接受：" + "、".join(f"{p} 第 {n} 版" for p, n, _ in decisions))
            print("还没有写入 .tex。告诉用户结果，问要不要写入，并说明会改哪个文件。")
            return
        if time.time() >= deadline:
            print(f"等了 {minutes:g} 分钟，没有新意见。先停下，不要再运行 wait；告诉用户意见会保存，发完后回终端说“继续”。")
            return
        time.sleep(0.5)


def show_status(copy):
    discussion = Discussion(copy)
    for paragraph in discussion.read()["paragraphs"]:
        accepted, left = paragraph["accepted"], unanswered(paragraph)
        decision = f"已接受第 {accepted['revision']} 版" if accepted else "未接受"
        source = source_status(copy, paragraph)["status"]
        if accepted and source in ("changed", "missing"):
            decision += "，但之后原文又变了，需要重看"
        if accepted and accepted["despite"]:
            decision += "（知道" + "、".join(accepted["despite"]) + "不一致）"
        if wants_chinese(paragraph):
            decision += "，中文没有跟上英文"
        print(
            f"{paragraph['id']} {paragraph['title']}：第 {len(paragraph['revisions'])} 版，{decision}，"
            f"待回复 {len(left)} 条，{SOURCE_WORDS[source]}"
        )
    running = is_locked(discussion.folder / "server.lock")
    print("页面：" + (f"http://127.0.0.1:{page_address(discussion.folder)[0]}/" if running else "没有在运行"))


def main():
    if WINDOWS:
        # PowerShell pipes and the background server log must agree on UTF-8.
        if sys.stdin is not None:
            sys.stdin.reconfigure(encoding="utf-8-sig")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name):
        sub = commands.add_parser(name)
        sub.add_argument("copy")
        return sub

    sub = command("add")
    sub.add_argument("--file", required=True)
    sub.add_argument("--lines", required=True)
    sub.add_argument("--title", required=True)
    sub.add_argument("--formula-test", action="store_true", help="a test paragraph, not part of the paper")
    for name in ("start", "serve"):
        sub = command(name)
        sub.add_argument("--port", type=int)
    command("stop")
    command("status")
    command("wait").add_argument("--minutes", type=float, default=110)
    sub = command("reply")
    sub.add_argument("paragraph")
    sub.add_argument("--answers", default="")
    command("show").add_argument("paragraph")
    sub = command("chinese")
    sub.add_argument("paragraph")
    sub.add_argument("--revision", type=int, required=True)
    sub = command("update-original")
    sub.add_argument("paragraph")
    sub.add_argument("--lines", required=True)

    arguments = parser.parse_args()
    try:
        copy = find_copy(arguments.copy)
        {
            "add": lambda: add_paragraph(copy, arguments),
            "start": lambda: start(copy, arguments.port),
            "serve": lambda: serve(copy, arguments.port),
            "stop": lambda: stop(copy),
            "status": lambda: show_status(copy),
            "wait": lambda: wait(copy, arguments.minutes),
            "reply": lambda: reply(copy, arguments),
            "show": lambda: show(copy, arguments),
            "chinese": lambda: write_chinese(copy, arguments),
            "update-original": lambda: update_original(copy, arguments),
        }[arguments.command]()
    except ReviewError as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
