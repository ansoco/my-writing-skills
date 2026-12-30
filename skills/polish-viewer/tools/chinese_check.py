"""Checks that the Chinese of a paragraph has the same formulas and citations as its English, line by line.

Formulas, citations, references and commands are compared as numbered placeholders.
"""
import re
from collections import Counter

import latex_compare

PROTECTED = {"math", "cite", "reference", "label", "link", "command", "broken"}
# Only spacing: Chinese does without them, so they are neither protected nor required.
SPACING = {"\\" + c for c in ",;:!@/ \n\t"} | {r"\thinspace", r"\quad", r"\qquad", r"\noindent"}
PLACEHOLDER = re.compile(r"⟦\s*(\d+)\s*⟧")
GONE = "⟦gone⟧"  # in the Chinese: something the English does not have


def without_comments(source):
    """The scanner joins the lines around a comment, as LaTeX does. Here each line keeps its own Chinese."""
    def cut(match):
        if match.group(1):
            return match.group()
        return "\n" if "\n" in match.group() else ""
    return latex_compare.COMMENT.sub(cut, source)


def protected(token):
    return token.kind in PROTECTED and token.text not in SPACING


class Placeholders:
    """Swap everything that must stay the same in Chinese for ⟦n⟧."""

    def __init__(self):
        self.numbers = {}

    def hide(self, source, known_only=False):
        parts = []
        for token in latex_compare.scan(without_comments(source)):
            parts.append({"line": "\n", "space": " "}.get(token.gap, "") if parts else "")
            key = (token.kind, token.key)
            if not protected(token):
                parts.append(" " if token.text in SPACING else token.text)
                continue
            if known_only and key not in self.numbers:
                parts.append(GONE)
                continue
            if key not in self.numbers:
                self.numbers[key] = len(self.numbers)
            parts.append(f"⟦{self.numbers[key]}⟧")
        return "".join(parts)


def with_escaped_percent(chinese):
    """A bare % would hide the rest of the line from the scanner."""
    kept = r"(\\(?:url|path|href)\s*\{[^{}]*\}|\\.)|%"
    return re.sub(kept, lambda match: match.group(1) or r"\%", chinese, flags=re.S)


def braces_match(text):
    depth = 0
    for brace in re.findall(r"(?<!\\)[{}]", text):
        depth += 1 if brace == "{" else -1
        if depth < 0:
            return False
    return depth == 0


def counts(text):
    return Counter(int(number) for number in PLACEHOLDER.findall(text))


def problem_with(answer, hidden):
    if not answer:
        return "中文是空的"
    pairs = list(zip(answer.split("\n"), hidden.split("\n")))
    if len(answer.split("\n")) != len(hidden.split("\n")):
        return "中文的行数和英文对不上"
    if any(counts(chinese) != counts(english) for chinese, english in pairs):
        return "中文里的公式或引用和英文对不上"
    if not braces_match(answer):
        return "中文里的花括号不配对"
    added = latex_compare.scan(with_escaped_percent(answer))
    if any(protected(token) for token in added) or re.search("[⟦⟧]", PLACEHOLDER.sub("", answer)):
        return "中文里多出了英文没有的公式、引用或命令"
    for chinese, english in pairs:
        words = re.search(r"[A-Za-z]{2}", PLACEHOLDER.sub("", english))  # a line may be a formula alone
        if words and not re.search(r"[\u4e00-\u9fff]", chinese):
            return "有一行没有写成中文"
    return ""


def problem_with_chinese(chinese, english):
    """What is wrong with the Chinese, or ""."""
    if re.search("[⟦⟧]", chinese):
        return "中文里有占位符 ⟦⟧，应写成真正的公式或引用"
    places = Placeholders()
    hidden = places.hide(english)
    return problem_with(places.hide(with_escaped_percent(chinese), known_only=True), hidden)


def reordered_lines(chinese, english):
    """Lines whose formulas or citations come in another order: often right in Chinese, sometimes a mix-up."""
    places = Placeholders()
    order = [PLACEHOLDER.findall(line) for line in places.hide(english).split("\n")]
    found = [PLACEHOLDER.findall(line)
             for line in places.hide(with_escaped_percent(chinese), known_only=True).split("\n")]
    return [number for number, (a, b) in enumerate(zip(order, found), 1) if a != b]
