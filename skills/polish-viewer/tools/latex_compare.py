"""Compare two versions of a LaTeX paragraph for the review page.

scan()    splits a paragraph into words, formulas, citations, references, ...
diff()    word-level difference between two versions
compare() says whether formulas, citations, labels, references and numbers
          are the same before and after
"""
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache

MATH_ENVIRONMENTS = {
    "math", "displaymath", "equation", "align", "alignat", "flalign", "gather",
    "multline", "eqnarray", "subequations",
}
COMMAND = re.compile(r"\\(?:[A-Za-z@]+\*?|.)", re.S)
CITE = re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?$", re.I)
REFERENCE = re.compile(r"\\(?:[A-Za-z]*ref|[A-Za-z]*refrange)\*?$", re.I)
# a % inside \url{...} is part of the address, not a comment
COMMENT = re.compile(r"(\\(?:url|path|href)\s*\{[^{}]*\}|\\.)|(%[^\n]*)(?:\n[ \t]*)?", re.S)
WORD = re.compile(r"per\s+cent\b|[^\W\d_]+(?:['’-][^\W\d_]+)*")
NUMBER = re.compile(
    r"(?:\d{1,3}(?:(?:,|\{,\})\d{3})+(?!\d)|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
    r"|\.\d+(?:[eE][-+]?\d+)?"
)
SPACES = r"(?:\s|~|\\[,;:! ]|\\thinspace\b)*"
PERCENT = re.compile(SPACES + r"\\%|" + SPACES + r"-?\s*per\s?cent\b")
FOLD = re.compile(r"-?fold\b")
PUNCTUATION = re.compile(r"-{2,3}|``|''|.", re.S)

CARDINALS = {
    word: str(value)
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
CARDINALS.update(
    thirty="30", forty="40", fifty="50", sixty="60", seventy="70", eighty="80", ninety="90",
    hundred="100", hundreds="100", thousand="1000", thousands="1000",
    million="10^6", millions="10^6", billion="10^9", billions="10^9", dozen="12", dozens="12",
)
OTHER_NUMBER_WORDS = {
    word: word
    for word in (
        "second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
        "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth thirtieth "
        "fortieth fiftieth sixtieth seventieth eightieth ninetieth hundredth thousandth millionth "
        "percent percentage "
        "half halves quarter quarters twice thrice double doubled doubles triple tripled"
    ).split()
}
# Often not a quantity ("a single one", "we first show"): reported, but not as an error.
SIGN_WORDS = {"minus", "plus", "negative", "positive"}  # only counted right before a number
UNCERTAIN_NUMBER_WORDS = {"one", "first", "once", "single"}

LABELS = {
    "math": "公式",
    "cite": "引用",
    "label": "标签",
    "reference": "交叉引用",
    "number": "数字",
}


class Token:
    __slots__ = ("kind", "text", "key", "gap")

    def __init__(self, kind, text, key, gap):
        self.kind = kind  # math cite reference label link command brace number word punctuation broken
        self.text = text  # as written
        self.key = key  # normalized, what comparisons use
        self.gap = gap  # what came before it: "", "space" or "line"

    def as_dict(self):
        return {"kind": self.kind, "text": self.text, "gap": self.gap}


def split_comments(text):
    """Return (text without LaTeX comments, list of comments)."""
    comments = []

    def replace(match):
        if match.group(1) is not None:
            return match.group(1)
        comments.append(match.group(2)[1:].strip())
        return ""

    return COMMENT.sub(replace, text), comments


def group_end(text, start, opening="{", closing="}"):
    """Index just past the group that opens at start, or -1 if it never closes.

    As in TeX, [..] ends at the first ] outside braces.
    """
    if opening != "{":
        return closing_end(text, start + 1, closing, nested_only=True)
    depth, i = 0, start
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def arguments_end(text, start, optional=True, required=1):
    """Index just past `[..]*{..}`; start itself if the arguments are not there."""
    i = start
    while optional:
        j = skip_space(text, i)
        if text[j:j + 1] != "[":
            break
        end = group_end(text, j, "[", "]")
        if end < 0:
            return start
        i = end
    for _ in range(required):
        j = skip_space(text, i)
        if text[j:j + 1] != "{":
            return start
        end = group_end(text, j)
        if end < 0:
            return start
        i = end
    return i


def skip_space(text, i):
    while i < len(text) and text[i].isspace():
        i += 1
    return i


def closing_end(text, start, mark, nested_only=False):
    """Index just past the closing mark ($, $$, \\), \\] or ]), ignoring marks nested in braces.

    If the braces do not match, the first nested mark is used (unless nested_only), else -1.
    """
    fallback, depth, i = -1, 0, start
    while i < len(text):
        if text.startswith(mark, i):
            if depth <= 0:
                return i + len(mark)
            if fallback < 0:
                fallback = i + len(mark)
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        i += 1
    return -1 if nested_only else fallback


def math_key(body):
    """Formula without insignificant spaces. Spaces inside \\text{..} are kept."""
    parts, i = [], 0
    while i < len(body):
        c = body[i]
        if c.isspace():
            i += 1
        elif c == "\\":
            name = COMMAND.match(body, i)
            if not name:
                parts.append(c)
                i += 1
                continue
            parts.append(name.group())
            i = name.end()
            if re.match(r"\\(?:text[a-z]*|mbox|hbox|intertext)$", name.group()):
                j = skip_space(body, i)
                end = group_end(body, j) if body[j:j + 1] == "{" else -1
                if end > 0:
                    parts.append(re.sub(r"\s+", " ", body[j:end]))
                    i = end
        else:
            parts.append(c)
            i += 1
    return " ".join(parts)


def command_key(source, exact=False):
    """Citation with the spaces around keys removed. In \\ref and \\label they matter (exact)."""
    if exact:
        return re.sub(r"\s+", " ", re.sub(r"^(\\[A-Za-z]+\*?)\s+", r"\1", source))
    return re.sub(r"\s*([{}\[\],])\s*", r"\1", re.sub(r"\s+", " ", source))


@lru_cache(maxsize=2048)
def scan(source):
    text, _ = split_comments(source)
    tokens, i, gap = [], 0, ""

    def add(kind, end, key=None):
        nonlocal i, gap
        piece = text[i:end]
        tokens.append(Token(kind, piece, piece if key is None else key, gap))
        i, gap = end, ""

    while i < len(text):
        c = text[i]
        if c.isspace():
            if c == "\n":
                gap = "line"
            elif not gap:
                gap = "space"
            i += 1
        elif c == "\\":
            match = COMMAND.match(text, i)
            if not match:
                add("broken", i + 1)
                continue
            name, end = match.group(), match.end()
            if name in (r"\(", r"\["):
                close = {r"\(": r"\)", r"\[": r"\]"}[name]
                stop = closing_end(text, end, close)
                if stop < 0:
                    add("broken", end)
                else:
                    form = "inline" if name == r"\(" else "display"
                    add("math", stop, form + " " + math_key(text[end:stop - 2]))
            elif name == r"\begin" and environment(text, end).rstrip("*") in MATH_ENVIRONMENTS:
                env = environment(text, end)
                close = r"\end{" + env + "}"
                body = arguments_end(text, end, optional=False)
                stop = text.find(close, body)
                if stop < 0:
                    add("broken", body)
                else:
                    add("math", stop + len(close), env + " " + math_key(text[body:stop]))
            elif name == r"\hyperref":
                stop = arguments_end(text, end, required=0)
                add("reference" if stop > end else "command", stop, command_key(text[i:stop], exact=True))
            elif name == r"\label" or CITE.match(name) or REFERENCE.match(name):
                stop = arguments_end(text, end, required=2 if "range" in name else 1)
                kind = "label" if name == r"\label" else "cite" if CITE.match(name) else "reference"
                add(kind if stop > end else "broken", stop, command_key(text[i:stop], exact=kind != "cite"))
            elif name in (r"\url", r"\href", r"\path"):
                add("link", arguments_end(text, end))
            else:
                add("command", end)
        elif c == "$":
            mark = "$$" if text.startswith("$$", i) else "$"
            stop = closing_end(text, i + len(mark), mark)
            if stop < 0:
                add("broken", i + len(mark))
            else:
                form = "inline" if mark == "$" else "display"
                add("math", stop, form + " " + math_key(text[i + len(mark):stop - len(mark)]))
        elif c in "{}":
            add("brace", i + 1)
        else:
            signed = c in "-−" and not (i and (text[i - 1].isalnum() or text[i - 1] in "-−)$}"))
            number = NUMBER.match(text, i + 1 if signed else i)
            word = WORD.match(text, i)
            if number:
                percent = PERCENT.match(text, number.end())
                fold = FOLD.match(text, number.end())
                digits = number.group().replace("{,}", "").replace(",", "").lower()
                add(
                    "number",
                    (percent or fold or number).end(),
                    ("-" if signed else "") + digits + ("%" if percent else " times" if fold else ""),
                )
            elif word:
                add("word", word.end())
            else:
                add("punctuation", PUNCTUATION.match(text, i).end())
    return tuple(tokens)


def environment(text, i):
    """Name in the {..} that follows \\begin."""
    match = re.compile(r"\s*\{([^{}]*)\}").match(text, i)
    return match.group(1).strip() if match else ""


@lru_cache(maxsize=2048)
def diff(old, new):
    """Word-level difference: a list of {change, kind, text, gap}."""
    a, b = scan(old), scan(new)
    pieces = []

    def emit(change, tokens):
        pieces.extend(dict(token.as_dict(), change=change) for token in tokens)

    matcher = SequenceMatcher(
        None, [(t.kind, t.key) for t in a], [(t.kind, t.key) for t in b], autojunk=False
    )
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "equal":
            emit("same", b[b1:b2])
        else:
            emit("deleted", a[a1:a2])
            emit("added", b[b1:b2])
    return pieces


# ---------------------------------------------------------------- sentence by sentence


@lru_cache(maxsize=2048)
def units(source):
    """The sentences: source lines, kept together where a formula, {...} or environment spans several.

    "\\n".join(units(source)) is source again.
    """
    lines, found, start = source.split("\n"), [], 0
    whole = [(t.kind, t.key) for t in scan(source)]
    for end in range(1, len(lines) + 1):
        piece, rest = "\n".join(lines[start:end]), "\n".join(lines[end:])
        before = [(t.kind, t.key) for unit in found for t in scan(unit)]
        parts = before + [(t.kind, t.key) for t in scan(piece)] + [(t.kind, t.key) for t in scan(rest)]
        if end == len(lines) or parts == whole and not syntax_problems(piece) and scan(piece):
            found.append(piece)
            start = end
    return tuple(found)


@lru_cache(maxsize=512)
def sentences(old, new):
    """Sentences of old and new side by side, in order. Together they cover both texts.

    One entry can hold several sentences of a side (one was split or two were joined)
    or none (added or deleted). "without" has, for each change in the sentence, the new
    text with only that change undone (None if that breaks the LaTeX); pieces of the diff
    name their change in "n".
    """
    a, b = units(old), units(new)
    entries, a_done, b_done = [], 0, 0
    for a1, a2, b1, b2 in aligned(a, b) + [(len(a), len(a), len(b), len(b))]:
        loose_a, loose_b = list(range(a_done, a1)), list(range(b_done, b1))
        if len(loose_a) == len(loose_b):
            entries += [(i, i + 1, j, j + 1) for i, j in zip(loose_a, loose_b)]
        elif loose_a or loose_b:
            entries.append((a_done, a1, b_done, b1))
        if a2 > a1:
            entries.append((a1, a2, b1, b2))
        a_done, b_done = a2, b2
    result = []
    for a1, a2, b1, b2 in entries:
        before, after = "\n".join(a[a1:a2]), "\n".join(b[b1:b2])
        pieces, without = changes(before, after)
        result.append({
            "original": before, "english": after, "original_lines": [a1, a2], "lines": [b1, b2],
            "diff": pieces, "without": without, "changed": any(p["change"] != "same" for p in pieces),
        })
    return tuple(result)


def aligned(a, b):
    """Runs (a1, a2, b1, b2) that belong together: first the units that stayed, then the similar ones between."""
    def keys(some):
        return [tuple((t.kind, t.key) for t in scan(unit)) for unit in some]
    runs, a_done, b_done = [], 0, 0
    for i, j, size in SequenceMatcher(None, keys(a), keys(b), autojunk=False).get_matching_blocks():
        runs += [(a_done + a1, a_done + a2, b_done + b1, b_done + b2)
                 for a1, a2, b1, b2 in linked(a[a_done:i], b[b_done:j])]
        runs += [(i + k, i + k + 1, j + k, j + k + 1) for k in range(size)]
        a_done, b_done = i + size, j + size
    return runs


def linked(a, b):
    """Runs (a1, a2, b1, b2) of units that share at least half of the words of the shorter one."""
    def spread(some):
        tokens = [(t, i) for i, unit in enumerate(some) for t in scan(unit)]
        return tokens, Counter(i for t, i in tokens if t.kind != "punctuation")
    (a_tokens, a_size), (b_tokens, b_size) = spread(a), spread(b)
    matcher = SequenceMatcher(
        None, [(t.kind, t.key) for t, _ in a_tokens], [(t.kind, t.key) for t, _ in b_tokens], autojunk=False)
    shared = Counter()
    for a1, b1, size in matcher.get_matching_blocks():
        for k in range(size):
            if a_tokens[a1 + k][0].kind != "punctuation":
                shared[a_tokens[a1 + k][1], b_tokens[b1 + k][1]] += 1
    runs = []
    for (i, j), count in sorted(shared.items()):
        if 2 * count < min(a_size[i], b_size[j]):
            continue
        if runs and (i < runs[-1][1] or j < runs[-1][3]):
            runs[-1] = (runs[-1][0], max(runs[-1][1], i + 1), runs[-1][2], max(runs[-1][3], j + 1))
        else:
            runs.append((i, i + 1, j, j + 1))
    return runs


def changes(old, new):
    a, b = scan(old), scan(new)
    matcher = SequenceMatcher(
        None, [(t.kind, t.key) for t in a], [(t.kind, t.key) for t in b], autojunk=False)
    steps = matcher.get_opcodes()
    pieces, count = [], 0
    for tag, a1, a2, b1, b2 in steps:
        if tag == "equal":
            pieces += [dict(t.as_dict(), change="same") for t in b[b1:b2]]
            continue
        pieces += [dict(t.as_dict(), change="deleted", n=count) for t in a[a1:a2]]
        pieces += [dict(t.as_dict(), change="added", n=count) for t in b[b1:b2]]
        count += 1
    if split_comments(new)[1] or split_comments(old)[1]:
        return pieces, []  # putting the text together again would lose the comments
    without = []
    for undone in (k for k, step in enumerate(steps) if step[0] != "equal"):
        text = ""
        for k, (tag, a1, a2, b1, b2) in enumerate(steps):
            for position, token in enumerate(a[a1:a2] if k == undone else b[b1:b2]):
                follows = k == undone + 1 and position == 0  # the space here goes with the undone words
                gap = a[a1].gap if follows else token.gap
                text += ({"line": "\n", "space": " "}.get(gap, "") if text else "") + token.text
        # Half of a pair of braces cannot be undone on its own.
        without.append(None if syntax_problems(text) and not syntax_problems(new) else text)
    return pieces, without


def diff_chinese(old, new):
    """Both Chinese texts as pieces; pieces that differ carry change="changed"."""
    a, b = characters(old), characters(new)
    matcher = SequenceMatcher(None, [t.key for t in a], [t.key for t in b], autojunk=False)
    changed_a, changed_b = set(range(len(a))), set(range(len(b)))
    for a1, b1, size in matcher.get_matching_blocks():
        inside = 0 < a1 + b1 and (a1 + size < len(a) or b1 + size < len(b))
        if size > 1 or not inside:  # a single matching character between changes is noise
            changed_a -= set(range(a1, a1 + size))
            changed_b -= set(range(b1, b1 + size))
    return tuple(
        [dict(t.as_dict(), change="changed" if i in changed else "same") for i, t in enumerate(tokens)]
        for tokens, changed in ((a, changed_a), (b, changed_b))
    )


def characters(text):
    """scan(), with Chinese words split into characters."""
    result = []
    for token in scan(text):
        if token.kind == "word" and re.search(r"[\u4e00-\u9fff]", token.text):
            for piece in re.finditer(r"[\u4e00-\u9fff]|[^\u4e00-\u9fff]+", token.text):
                result.append(Token("word", piece.group(), piece.group(), token.gap if not piece.start() else ""))
        else:
            result.append(token)
    return result


def items(source):
    """Everything compare() looks at: {category: [(key, text as written), ...]}."""
    found = {name: [] for name in LABELS}
    found["uncertain_number"] = []
    found["command"] = []
    tokens = scan(source)
    for position, token in enumerate(tokens):
        if token.kind == "math":
            found["math"].append((token.key, token.text))
            for inner in inside_math(token.text):
                found[inner[0]].append(inner[1:])
        elif token.kind in ("cite", "label", "reference", "number"):
            found[token.kind].append((token.key, token.text))
        elif token.text == r"\%":  # "5\%" is one number; this is a percent sign left on its own
            if not is_number_word(tokens, position - 1):
                found["number"].append(("percent", token.text))
        elif token.kind in ("command", "link"):
            found["command"].append((token.key, token.text))
        elif token.kind == "word":
            parts = word_parts(token)
            follower = tokens[position + 1] if position + 1 < len(tokens) else None
            after = word_parts(follower)[0] if follower else ""
            for index, part in enumerate(parts):
                following = parts[index + 1] if index + 1 < len(parts) else after
                if part == "percent" and (
                    index and parts[index - 1] in CARDINALS or not index and is_number_word(tokens, position - 1)
                ):
                    continue
                if part in CARDINALS and following in ("percent", r"\%"):
                    found["number"].append((CARDINALS[part] + "%", f"{part} {following}"))
                elif part.endswith("fold") and part[:-4] in CARDINALS:
                    found["number"].append((CARDINALS[part[:-4]] + " times", part))
                elif part in SIGN_WORDS:
                    if following in CARDINALS or index + 1 == len(parts) and follower and (
                        follower.kind == "number" or follower.kind == "math" and re.match(r"\W*[\d.]", follower.text)
                    ):
                        found["number"].append((part, part))
                elif part in UNCERTAIN_NUMBER_WORDS:
                    found["uncertain_number"].append((part, part))
                elif part in CARDINALS:
                    found["number"].append((CARDINALS[part], part))
                elif part in OTHER_NUMBER_WORDS:
                    found["number"].append((OTHER_NUMBER_WORDS[part], part))
    return found


def is_number_word(tokens, position):
    return position >= 0 and word_parts(tokens[position])[-1] in CARDINALS


def word_parts(token):
    """"Five-percent" -> ["five", "percent"]; "per cent" counts as "percent"."""
    return re.split(r"[-'’]", re.sub(r"\s+", "", token.text.lower()))


def inside_math(text):
    """Labels, references and citations written inside a formula."""
    for match in re.finditer(r"\\[A-Za-z]+\*?", text):
        name = match.group()
        kind = (
            "label" if name == r"\label"
            else "cite" if CITE.match(name)
            else "reference" if REFERENCE.match(name)
            else None
        )
        if kind:
            piece = text[match.start():arguments_end(text, match.end())]
            yield kind, command_key(piece, exact=kind != "cite"), piece


def missing_from(some, others):
    """Texts in some whose keys are not matched one to one in others."""
    left, result = Counter(key for key, _ in others), []
    for key, text in some:
        if left[key]:
            left[key] -= 1
        else:
            result.append(text)
    return result


def syntax_problems(source):
    problems = []
    tokens = scan(source)
    for token in tokens:
        if token.kind == "broken":
            problems.append(f"没有写完整：{token.text}")
    depth = 0
    for token in tokens:
        if token.kind == "brace":
            depth += 1 if token.text == "{" else -1
            if depth < 0:
                break
    if depth:
        problems.append("花括号不配对")
    for token in tokens:
        if token.kind == "math" and unbalanced(token.text):
            problems.append(f"公式里花括号不配对：{token.text}")
    text, _ = split_comments(source)
    begins = Counter(re.findall(r"\\begin\s*\{([^{}]*)\}", text))
    ends = Counter(re.findall(r"\\end\s*\{([^{}]*)\}", text))
    for name in sorted((begins - ends) + (ends - begins)):
        problems.append(f"环境 {name} 的 begin 和 end 不配对")
    return problems


def unbalanced(text):
    bare = re.sub(r"\\.", "", text, flags=re.S)
    return bare.count("{") != bare.count("}")


@lru_cache(maxsize=2048)
def compare(old, new):
    """List of {name, label, status, missing, extra, note}.

    status: "same"; "notice" (worth a look, e.g. only the order changed);
    "different" (shown in red, accepting needs an explicit confirmation).
    """
    before, after = items(old), items(new)
    results = []

    def add(name, label, status, missing=(), extra=(), note=""):
        results.append({
            "name": name, "label": label, "status": status,
            "missing": list(missing), "extra": list(extra), "note": note,
        })

    for name, label in LABELS.items():
        missing = missing_from(before[name], after[name])
        extra = missing_from(after[name], before[name])
        if missing or extra:
            add(name, label, "different", missing, extra)
        elif [key for key, _ in before[name]] != [key for key, _ in after[name]]:
            add(name, label, "notice", note="内容一致，但先后顺序变了，请核对对应关系")
        elif name == "number" and Counter(before["uncertain_number"]) != Counter(after["uncertain_number"]):
            add(
                name, label, "notice",
                missing_from(before["uncertain_number"], after["uncertain_number"]),
                missing_from(after["uncertain_number"], before["uncertain_number"]),
                "one、first 这类词可能不是数量，请确认",
            )
        else:
            add(name, label, "same")

    problems, old_problems = syntax_problems(new), syntax_problems(old)
    if problems != old_problems:
        add("syntax", "LaTeX 写法", "different", note="；".join(problems) or "原文里没写完整的地方，修订稿里没有了")
    elif any(token.kind == "broken" for token in scan(old)):
        # An environment that spans several paragraphs is normal; an unreadable command is not.
        add("syntax", "LaTeX 写法", "notice",
            note="；".join(problems) + "。原文也是这样，这一段的检查可能不全，请人工核对")
    missing = missing_from(before["command"], after["command"])
    extra = missing_from(after["command"], before["command"])
    if missing or extra:
        add("command", "其他命令", "notice", missing, extra)
    if split_comments(old)[1] != split_comments(new)[1]:
        add("comment", "源码注释", "notice", split_comments(old)[1], split_comments(new)[1])
    return results
