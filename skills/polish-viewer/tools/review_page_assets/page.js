"use strict";

const token = document.querySelector('meta[name="review-page-token"]').content;
const cards = new Map();
let macros = {};
let citations = {};
let copyName = "";

/* ---------- small helpers ---------- */

function make(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

function button(label, className, onClick) {
  const element = make("button", className, label);
  element.type = "button";
  element.addEventListener("click", onClick);
  return element;
}

function clock(iso) {
  const at = new Date(iso);
  const time = at.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
  return at.toDateString() === new Date().toDateString() ? time : `${at.getMonth() + 1}月${at.getDate()}日 ${time}`;
}

async function request(path, body) {
  const options = { headers: { "X-Review-Page-Token": token } };
  if (body) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error);
  return answer;
}

// Tabs share the drafts, so only the one opened last is in use.
let retired = false;
const tabsOfThisPage = new BroadcastChannel("review-page");
tabsOfThisPage.addEventListener("message", () => {
  retired = true;
  document.getElementById("elsewhere").hidden = false;
  document.querySelector("header").inert = true;
  document.querySelector("main").inert = true;
});
tabsOfThisPage.postMessage("opened");
document.getElementById("take-over").addEventListener("click", () => location.reload());

// Drafts survive a reload or a closed tab. Storage can be unavailable; typing still works.
const drafts = {
  key: (id) => `review-page/${copyName}/${id}`,
  read(id) {
    try { return JSON.parse(localStorage.getItem(this.key(id))) || {}; } catch { return {}; }
  },
  write(id, fields) {
    if (retired) return;
    try { localStorage.setItem(this.key(id), JSON.stringify({ ...this.read(id), ...fields })); } catch { /* keep going */ }
  },
};

/* ---------- LaTeX to page ---------- */

function renderMath(source) {
  let body = source;
  let display = true;
  if (source.startsWith("$$")) body = source.slice(2, -2);
  else if (source.startsWith("$")) { body = source.slice(1, -1); display = false; }
  else if (source.startsWith("\\(")) { body = source.slice(2, -2); display = false; }
  else if (source.startsWith("\\[")) body = source.slice(2, -2);
  // The PDF's equation numbers are not known here, so show none rather than wrong ones.
  body = body
    .replace(/\\label\s*\{[^{}]*\}/g, "")
    .replace(/\\(begin|end)\s*\{(equation|align|gather|alignat)\}/g, "\\$1{$2*}")
    .replace(/\\(begin|end)\s*\{(displaymath|math)\}/g, "")
    .replace(/\\(eq)?ref\s*\{([^{}]*)\}/g, "\\text{[$2]}")
    .replace(/\\uppercase\s*\\expandafter\s*\{\s*\\romannumeral\s*([1-9])\s*\}/g,
      (all, n) => ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"][n - 1]);
  const box = make("span", display ? "math display" : "math");
  box.title = source;
  try {
    katex.render(body, box, { displayMode: display, throwOnError: true, strict: "ignore", trust: false, macros: { ...macros } });
  } catch {
    box.replaceChildren(make("code", "command", source));
    box.title = "这个公式无法在页面上渲染，显示的是源码";
  }
  return box;
}

function citationText(source) {
  const command = source.match(/^\\([A-Za-z]+)/)[1].toLowerCase();
  const keys = source.match(/\{([^{}]*)\}\s*$/)[1].split(",").map((key) => key.trim());
  const notes = [...source.matchAll(/\[([^\]]*)\]/g)].map((match) => match[1]).filter(Boolean);
  const names = keys.map((key) => citations[key] || key);
  const text = [...names, ...notes].join("; ");
  return command.includes("citet") ? text : `(${text})`;
}

function renderToken(piece) {
  const { kind, text } = piece;
  if (kind === "math") return renderMath(text);
  if (kind === "cite" || kind === "reference" || kind === "label") {
    const inner = text.replace(/^\\[A-Za-z]+\*?/, "").replace(/^[{[]|[}\]]$/g, "");
    const shown = kind === "cite" ? citationText(text) : kind === "label" ? `[标签 ${inner}]` : `[${inner}]`;
    const chip = make("span", "chip", shown);
    chip.title = text;
    return chip;
  }
  if (kind === "command" && text in macros && !macros[text].includes("#")) {
    const name = make("span", "", macros[text]);
    name.title = text;
    return name;
  }
  if (kind === "number") return document.createTextNode(text.replace("\\%", "%"));
  if (kind === "command" && /^\\[%&$#_{}]$/.test(text)) return document.createTextNode(text.slice(1));
  if (["command", "brace", "link", "broken"].includes(kind)) return make("span", "command", text);
  if (text === "~" && (piece.change || "same") === "same") return document.createTextNode("\u00a0");
  if (/^--+$/.test(text)) return document.createTextNode(text.length === 2 ? "–" : "—");
  if (text === "``") return document.createTextNode("“");
  if (text === "''") return document.createTextNode("”");
  return document.createTextNode(text);
}

const STYLES = { "\\textbf": "bold", "\\emph": "italic", "\\textit": "italic", "\\textnormal": "upright", "\\texttt": "mono" };
const LAYOUT = ["\\noindent", "\\smallskip", "\\medskip", "\\bigskip"];
const ACCENTS = { '\\"': "\u0308", "\\'": "\u0301", "\\`": "\u0300", "\\^": "\u0302" };

// How each piece looks: {hidden, classes, accent}. A command that was itself changed stays as source.
function looks(pieces) {
  const found = pieces.map(() => ({ hidden: false, classes: [], accent: "" }));
  const same = (piece) => (piece.change || "same") === "same";
  // The } of the { at start, reading only one side of the comparison.
  const closing = (start, skipped) => {
    let depth = 0;
    for (let i = start; i < pieces.length; i += 1) {
      if (pieces[i].kind !== "brace" || pieces[i].change === skipped) continue;
      depth += pieces[i].text === "{" ? 1 : -1;
      if (!depth) return i;
    }
    return -1;
  };
  pieces.forEach((piece, i) => {
    const next = pieces[i + 1];
    if (piece.kind !== "command" || !next) return;
    if (ACCENTS[piece.text] && next.kind === "word" && !next.gap && next.change === piece.change) {
      found[i].hidden = true;
      found[i + 1].accent = ACCENTS[piece.text];
    }
    if (!same(piece)) return;
    if (LAYOUT.includes(piece.text)) found[i].hidden = true;
    if (!STYLES[piece.text] || next.text !== "{" || !same(next)) return;
    const end = closing(i + 1, "deleted");
    if (end < 0 || end !== closing(i + 1, "added") || !same(pieces[end])) return;
    [i, i + 1, end].forEach((k) => { found[k].hidden = true; });
    for (let k = i + 2; k < end; k += 1) found[k].classes.push(STYLES[piece.text]);
  });
  return found;
}

// What differs between two versions of a formula, as source: one symbol is easy to miss in a long one.
function formulaChange(before, after) {
  const split = (text) => text.match(/\\[A-Za-z]+|\\.|\S/g) || [];
  const [a, b] = [split(before), split(after)];
  let start = 0;
  while (start < Math.min(a.length, b.length) && a[start] === b[start]) start += 1;
  let end = 0;
  while (end < Math.min(a.length, b.length) - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end += 1;
  const part = (tokens) => tokens.slice(start, tokens.length - end)
    .reduce((text, token) => text + (/\\[A-Za-z]+$/.test(text) && /^[A-Za-z]/.test(token) ? " " : "") + token, "") || "（无）";
  return [part(a), part(b)];
}

// Long displayed formulas get smaller until they fit; past that they scroll sideways.
function fitFormulas(box) {
  const formulas = [...box.querySelectorAll(".katex-display")];
  formulas.forEach((formula) => { formula.style.fontSize = ""; });
  const room = formulas.map((formula) => (formula.scrollWidth ? formula.clientWidth / formula.scrollWidth : 1));
  formulas.forEach((formula, i) => {
    if (room[i] < 1) formula.style.fontSize = `${Math.max(0.55, Math.floor(room[i] * 98) / 100)}em`;
  });
}
const fitting = new ResizeObserver((entries) => entries.forEach((entry) => fitFormulas(entry.target)));
// The formula fonts arrive after the first drawing and change the widths.
document.fonts.addEventListener("loadingdone", () => document.querySelectorAll(".english, .columns").forEach(fitFormulas));

// Consecutive pieces with the same change share one mark, so a changed phrase reads as one.
function renderPieces(pieces) {
  const box = document.createDocumentFragment();
  let mark = null;
  let change = "same";
  let broken = false; // the line break was already made before the deleted words
  const look = looks(pieces);
  pieces.forEach((piece, index) => {
    const next = piece.change || "same";
    let newSentence = piece.gap === "line" && index > 0;
    if (next === "deleted") {
      // Deleted words that open a sentence go on the line of what replaces them.
      const after = pieces.slice(index).find((other) => other.change !== "deleted");
      newSentence = newSentence && change !== "deleted" && (!after || after.gap === "line");
      broken = broken && change === "deleted" || newSentence;
    } else {
      if (next === "added" && change === "deleted" && broken) newSentence = false;
      broken = false;
    }
    if (next !== change || newSentence) mark = null;
    if (newSentence) box.append(make("span", "sentence"));
    else if (piece.gap && index > 0) (mark || box).append(" ");
    const { hidden, classes, accent } = look[index];
    if (hidden) {
      change = next;
      return;
    }
    let drawn = renderToken(accent ? { ...piece, text: (piece.text[0] + accent).normalize("NFC") + piece.text.slice(1) } : piece);
    if (classes.length && !drawn.classList?.contains("display")) drawn = make("span", classes.join(" "), drawn);
    if ((next === "deleted" || next === "added") && drawn.classList?.contains("display")) {
      // A changed displayed formula gets a block of its own.
      const block = make(next === "deleted" ? "del" : "ins", "formula", drawn);
      if (piece.n !== undefined) block.dataset.n = piece.n;
      box.append(block);
      const before = pieces[index - 1];
      if (next === "added" && before?.change === "deleted" && before.kind === "math") {
        const [was, is] = formulaChange(before.text, piece.text);
        if (was.length + is.length <= 160) {
          box.append(make("span", "formula-change", "改动处：", make("code", "", was), " → ", make("code", "", is)));
        }
      }
      mark = null;
      change = next;
      return;
    }
    if (next !== "same" && !mark) {
      mark = next === "changed" ? make("span", "changed") : make(next === "deleted" ? "del" : "ins");
      if (piece.n !== undefined) mark.dataset.n = piece.n;
      box.append(mark);
    }
    change = next;
    (mark || box).append(drawn);
  });
  return box;
}

// The Chinese, one element per sentence, so the one being looked at can be shown.
function renderLines(pieces) {
  const groups = [];
  for (const piece of pieces) {
    if (!groups.length || piece.gap === "line") groups.push([]);
    groups[groups.length - 1].push(piece);
  }
  return groups.flatMap((group, i) => [
    ...(i ? [make("span", "sentence")] : []), make("span", "line", renderPieces(group))]);
}

/* ---------- one sentence ---------- */

const joined = (texts) => texts.filter(Boolean).join("\n");

function sentenceName({ lines: [first, end], original_lines: [old] }) {
  if (first === end) return `原文第 ${old + 1} 句（已删）`;
  return end - first === 1 ? `第 ${end} 句` : `第 ${first + 1}–${end} 句`;
}

// What undoing one change does, in the words of the text.
function undoLabel(row, n) {
  const words = (change) => {
    const text = row.diff.filter((piece) => piece.n === n && piece.change === change)
      .map((piece, i) => (i && piece.gap ? " " : "") + (piece.kind === "math" ? "公式" : piece.text)).join("");
    return text.length > 28 ? `${text.slice(0, 26)}…` : text;
  };
  const [before, after] = [words("deleted"), words("added")];
  if (!before) return `只去掉“${after}”`;
  return after ? `只把“${after}”改回“${before}”` : `只加回“${before}”`;
}

/* ---------- one card per paragraph ---------- */

// An earlier decision only stands while the copy still has the text it was made on.
function stands(source) {
  return source.status === "unchanged" || source.status === "written";
}

const tidy = (english) => english.split("\n").map((line) => line.trimEnd()).join("\n").trim(); // as the server saves it

class Card {
  constructor(id) {
    this.id = id;
    this.shown = "";
    this.view = "diff";
    this.sending = false;
    this.unseenReply = false;
    this.saveAgain = "";
    const draft = drafts.read(id);
    this.sent = draft.sent || null; // a comment the server has not confirmed

    this.head = make("div", "card-head");
    this.sourceNote = make("div", "source-note");
    this.views = make("div", "views");
    this.english = make("div", "english");
    this.english.lang = "en";
    this.originalChinese = make("p");
    this.revisedChinese = make("p");
    this.reason = make("p");
    this.checks = make("ul", "checks");
    this.messages = make("div", "messages");

    this.chineseBox = make("textarea");
    this.chineseBox.rows = 6;
    this.chineseBox.setAttribute("aria-label", "修改后的中文语义");
    this.chineseBox.hidden = true;
    this.chineseNote = make("p", "muted");
    this.sendChinese = button("发送", "primary send-chinese", () => this.send());
    this.editChinese = button("改中文", "edit-chinese", () => this.toggleChinese());
    this.draftRevision = draft.revision || null;
    this.chineseStart = draft.chineseStart ?? null; // what the draft was started from; null once edited past a newer version
    if (draft.chinese) {
      this.chineseBox.value = draft.chinese;
      this.chineseBox.hidden = false;
    }

    // The sentence being looked at: { index, change, editing, before, after, saved }.
    this.sentence = null;
    this.rowButtons = [];
    this.sentenceHint = make("p", "sentence-hint muted");
    this.sentenceNote = make("span", "result");
    this.sentenceBox = make("textarea", "latex one-sentence");
    this.sentenceBox.lang = "en";
    this.sentenceBox.setAttribute("aria-label", "这一句的英文 LaTeX");
    this.sentenceBox.addEventListener("input", () => {
      if (!this.englishBase) this.startEnglish();
      else if (this.englishBase !== this.data.revision.number) this.englishStart = null;
      this.sentence.saved = false;
      this.englishDraft = joined([...this.sentence.before, this.sentenceBox.value.trim(), ...this.sentence.after]);
      this.fitSentenceBox();
      this.keepEnglish();
    });
    this.sentenceBox.addEventListener("keydown", (event) => {
      if ((event.metaKey || event.ctrlKey) && (event.key === "s" || event.key === "Enter")) {
        event.preventDefault();
        this.saveEnglish(true);
      }
    });

    // Editing the English. A draft belongs to the revision it was started from.
    this.englishDraft = draft.english || "";
    this.englishBase = draft.englishBase || null;
    this.englishStart = draft.englishStart ?? null; // the same
    this.englishBox = make("textarea", "latex");
    this.englishBox.spellcheck = true;
    this.englishBox.lang = "en";
    this.englishBox.setAttribute("aria-label", "英文 LaTeX");
    this.englishBox.addEventListener("input", () => {
      this.englishDraft = this.englishBox.value;
      if (!this.englishBase) this.startEnglish();
      else if (this.englishBase !== this.data.revision.number) this.englishStart = null;
      this.fitEnglishBox();
      this.keepEnglish();
    });
    this.englishBox.addEventListener("keydown", (event) => {
      if ((event.metaKey || event.ctrlKey) && (event.key === "s" || event.key === "Enter")) {
        event.preventDefault();
        this.saveEnglish(true);
      }
    });
    this.saveEnglishButton = button("保存并更新中文", "primary", () => this.saveEnglish());
    this.dropEnglishButton = button("放弃改动", "", () => this.dropEnglish());
    this.englishNote = make("span", "result");
    this.liveChinese = make("p");
    this.editor = make("div", "editor",
      make("div", "",
        make("h3", "", "英文 LaTeX，每句一行"), this.englishBox,
        make("div", "actions", this.saveEnglishButton, this.dropEnglishButton, this.englishNote)),
      make("div", "", make("h3", "", "中文语义"), this.liveChinese));
    this.pendingNote = make("div", "pending-note");
    this.pendingNote.setAttribute("role", "status");

    this.commentBox = make("textarea");
    this.commentBox.rows = 3;
    this.commentBox.placeholder = "写意见，例如：第二句太绕，拆成两句；这个词语气太强";
    this.commentBox.setAttribute("aria-label", "意见");
    this.commentBox.value = draft.text || "";
    this.sendButton = button("发送", "primary", () => this.send());
    this.result = make("span", "result");
    this.result.setAttribute("role", "status");
    this.confirmBox = make("input");
    this.confirmBox.type = "checkbox";
    this.confirmBox.addEventListener("change", () => this.updateButtons());
    this.confirm = make("label", "confirm", this.confirmBox, " 我看过不一致的地方，仍要接受");
    this.acceptButton = button("接受", "accept", () => this.decide("/api/accept"));
    this.withdrawButton = button("撤销接受", "", () => this.decide("/api/withdraw"));

    this.commentBox.addEventListener("input", () => this.keepComment());
    this.chineseBox.addEventListener("input", () => {
      if (this.chineseOutdated()) this.chineseStart = null;
      this.keepChinese();
    });
    for (const box of [this.commentBox, this.chineseBox]) {
      box.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) this.send();
      });
    }

    this.columns = make("div", "columns",
        make("div", "", make("h3", "", "原文的中文语义"), this.originalChinese),
        make("div", "",
          make("div", "chinese-head", make("h3", "", "修订稿的中文语义"), this.editChinese),
          this.revisedChinese, this.chineseBox, this.chineseNote, this.sendChinese));
    const text = make("div", "text", this.views, this.sentenceHint, this.english, this.editor, this.pendingNote, this.columns);
    const side = make("div", "side",
      make("div", "reason", make("h3", "", "修改理由"), this.reason),
      this.checks, this.messages,
      make("div", "write", this.commentBox,
        make("div", "actions", this.sendButton, this.result,
          make("span", "accept-group", this.confirm, this.acceptButton, this.withdrawButton))));
    [this.english, this.columns].forEach((box) => fitting.observe(box));
    this.element = make("section", "card", this.head, this.sourceNote, make("div", "parts", text, side));
    this.element.hidden = true;
  }

  update(data) {
    const text = JSON.stringify(data);
    const before = this.data;
    this.data = data;
    this.followNewest();
    if (text === this.shown) return;
    const newRevision = before && before.revision.number !== data.revision.number;
    this.shown = text;
    const replies = (state) => (state ? state.messages.filter((message) => message.from === "agent").length : 0);
    if (before && this.element.hidden && replies(data) > replies(before)) this.unseenReply = true;
    if (newRevision) {
      this.confirmBox.checked = false;
      if (!this.typingSentence()) {
        this.sentence = null;
        if (this.view !== "edit") this.view = "diff";
      }
    }
    this.showHead();
    this.showEnglish();
    this.originalChinese.replaceChildren(...renderLines(data.original.chinese));
    this.revisedChinese.replaceChildren(...renderLines(data.revision.chinese));
    this.pointAtChinese();
    this.liveChinese.replaceChildren(renderPieces(data.revision.chinese));
    this.showPendingNote();
    this.reason.replaceChildren(renderPieces(data.revision.reason));
    this.showChecks();
    this.showMessages();
    this.showNewestMessage();
    this.updateButtons();
  }

  // A box that was opened but holds no change of its own moves on to the newest version.
  followNewest() {
    if (this.sending) return;
    if (this.sent) this.settleSent();
    const { number, english_text: english } = this.data.revision;
    if (!this.chineseBox.hidden && this.chineseBox.value === this.chineseStart && this.chineseOutdated()) {
      this.startChinese();
      this.keepChinese();
    }
    if (this.englishBase && this.englishBase !== number && [this.englishStart, english].includes(tidy(this.englishDraft))) {
      this.dropEnglish();
    }
  }

  // After a failed send the server's own list tells that the comment did arrive, perhaps late.
  settleSent() {
    const { request_id: id, text, chinese } = this.sent;
    if (!this.data.messages.some((message) => message.request_id === id)) return;
    this.sent = null;
    drafts.write(this.id, { sent: null });
    this.clearSent(text, chinese);
    this.result.classList.remove("failed");
    this.result.textContent = "意见已保存";
  }

  // Keeps anything typed after the comment was sent.
  clearSent(text, chinese) {
    if (this.commentBox.value === text) this.commentBox.value = "";
    if (chinese && this.chineseBox.value === chinese) {
      this.chineseBox.value = "";
      this.chineseBox.hidden = true;
      this.draftRevision = null;
      this.keepChinese();
    }
    this.keepComment();
  }

  showHead() {
    const { title, file, source, revision, accepted } = this.data;
    const where = source.lines ? `${file} 第 ${source.lines[0]}–${source.lines[1]} 行` : file;
    this.element.classList.toggle("formula-test", this.data.formula_test);
    this.head.replaceChildren(make("h2", "", title));
    if (this.data.formula_test) this.head.append(make("span", "badge test", "公式测试，不是论文内容"));
    this.head.append(make("span", "badge", `第 ${revision.number} 版${revision.by === "user" ? "，你改的" : ""}`));
    if (accepted && stands(source)) this.head.append(make("span", "badge accepted", `已接受 ${clock(accepted.at)}`));
    else if (accepted) this.head.append(make("span", "badge test", "接受后原文又变了，需要重看"));
    this.head.append(make("span", "muted", where));

    this.sourceNote.hidden = source.status === "unchanged";
    this.sourceNote.classList.toggle("written", source.status === "written");
    if (source.status === "written") {
      this.sourceNote.replaceChildren("稿件里已经是修订稿。");
    } else if (source.status === "missing") {
      this.sourceNote.replaceChildren("原文已变：稿件里找不到这一段了。请回终端让 agent 核对，处理前不能接受。");
    } else if (source.status === "changed") {
      const english = make("div", "english");
      english.append(renderPieces(source.diff));
      this.sourceNote.replaceChildren(
        "原文已变：稿件里的这一段（或紧挨着它的行）和页面上的原文不同。请回终端让 agent 更新，处理前不能接受。稿件现在的改动：", english);
    }
  }

  showEnglish() {
    const { revision, original } = this.data;
    const choices = [
      ["diff", "与原文对照", revision.diff],
      ["previous", `与第 ${revision.number - 1} 版对照`, revision.diff_from_previous],
      ["revised", "只看修订稿", revision.tokens],
      ["original", "只看原文", original.tokens],
      ["edit", "编辑英文", []],
    ].filter((choice) => choice[2]);
    const editing = this.view === "edit";
    this.views.replaceChildren(...choices.map(([name, label]) => {
      const choice = button(label, "", () => this.chooseView(name));
      choice.setAttribute("aria-pressed", String(name === this.view));
      if (name === "edit") this.editChoice = choice;
      return choice;
    }));
    this.drawEnglish(choices.find(([name]) => name === this.view)[2]);
    this.english.hidden = editing;
    this.columns.hidden = editing;
    this.editor.hidden = !editing;
    if (editing) {
      const wanted = this.englishBase ? this.englishDraft : revision.english_text;
      if (this.englishBox.value !== wanted) this.englishBox.value = wanted; // leaves the cursor alone otherwise
      this.fitEnglishBox();
    }
  }

  /* The sentences of the comparison on screen, each with what can be done about it. */

  rows() {
    const { sentences, sentences_from_previous: since } = this.data.revision;
    return (this.view === "diff" ? sentences : this.view === "previous" ? since : null) || null;
  }

  // Right after saving, the sentences on screen are still those of the version before.
  rowsCurrent() {
    const rows = this.rows();
    return Boolean(rows) && joined(rows.map((row) => row.english)) === this.data.revision.english_text;
  }

  typingSentence() {
    return Boolean(this.sentence && this.sentence.editing) && this.englishChanged();
  }

  drawEnglish(pieces) {
    if (this.typingSentence()) return; // keeps the cursor; drawn again once saved or dropped
    if (this.sentence && this.sentence.saved && this.rowsCurrent()) this.sentence = null;
    const rows = this.rows();
    const open = this.data.source.status === "unchanged";
    if (!open || !rows) this.sentence = null;
    const drawn = JSON.stringify([this.view, rows || pieces, open, this.sentence]);
    if (drawn === this.drawn) return;
    this.drawn = drawn;
    this.rowButtons = [];
    if (!rows) this.english.replaceChildren(renderPieces(pieces));
    else this.english.replaceChildren(...rows.map((row, index) => this.drawRow(row, index, open)));
    if (this.sentence && this.sentence.editing) {
      this.fitSentenceBox();
      this.sentenceBox.focus();
    }
    this.pointAtChinese();
  }

  drawRow(row, index, open) {
    const words = make("div", "words", renderPieces(row.diff));
    const element = make("div", "row", words);
    element.classList.toggle("changed-row", row.changed);
    element.classList.toggle("accepted-row", Boolean(row.accepted));
    if (!open) return element;
    element.classList.add("open-row");
    const picked = this.sentence && this.sentence.index === index;
    const marks = [...words.querySelectorAll("[data-n]")];
    const together = (name, n) => marks.forEach((mark) => mark.classList.toggle(name, mark.dataset.n === n));
    words.addEventListener("mouseover", (event) => together("near", event.target.closest("[data-n]")?.dataset.n));
    words.addEventListener("mouseleave", () => together("near", null));
    words.addEventListener("click", (event) => {
      if (String(window.getSelection())) return; // selecting text to copy
      const n = event.target.closest("[data-n]")?.dataset.n;
      this.pick(index, n === undefined ? null : Number(n));
    });
    if (row.changed && this.view === "diff" && !this.data.accepted) {
      const state = button(row.accepted ? "已接受" : "待定", `row-state${row.accepted ? " done" : ""}`, (event) => {
        event.stopPropagation(); // the words around it would close it again
        this.pick(index, null);
      });
      state.setAttribute("aria-expanded", String(Boolean(picked)));
      state.setAttribute("aria-label", `${sentenceName(row)}，${row.accepted ? "已接受" : "待定"}`);
      words.append(" ", state);
    }
    if (picked) {
      element.classList.add("picked");
      if (this.sentence.change !== null) together("picked", String(this.sentence.change));
      element.append(this.sentence.editing ? this.sentenceEditor(row) : this.sentenceTools(row, index));
    }
    return element;
  }

  sentenceTools(row, index) {
    const tools = make("div", "row-tools", make("span", "muted", sentenceName(row)));
    const add = (label, style, onClick, allowed = () => !this.englishChanged()) => {
      const element = button(label, style, onClick);
      this.rowButtons.push([element, allowed]);
      tools.append(element);
    };
    if (row.changed && this.view === "diff" && !this.data.accepted) {
      if (row.accepted) add("撤销接受", "", () => this.decideSentence(index, false), () => true);
      else add("接受这句", "accept", () => this.decideSentence(index, true), () => true);
    }
    if (row.changed) {
      const old = this.view === "diff" ? "原文" : "上一版";
      const others = this.rows().some((other) => other !== row && other.english);
      add(!row.original ? "删掉这句" : !row.english ? "恢复这句" : `整句用${old}`, "",
        () => this.replaceSentence(index, row.original), () => !this.englishChanged() && Boolean(row.original || others));
      const n = this.sentence.change;
      if (n !== null && row.without.length > 1 && row.without[n] !== null) add(undoLabel(row, n), "", () => this.replaceSentence(index, row.without[n]));
    }
    if (row.english) add("修改", "", () => this.editSentence(index));
    add("写意见", "", () => this.commentOnSentence(row), () => true);
    tools.append(this.sentenceNote);
    return tools;
  }

  sentenceEditor(row) {
    const save = button("保存这句", "primary", () => this.saveEnglish(true));
    this.rowButtons.push([save, () => this.englishChanged() && this.englishBase === this.data.revision.number]);
    const cancel = button("取消", "", () => {
      this.sentence = null;
      this.dropEnglish();
    });
    this.rowButtons.push([cancel, () => true]);
    return make("div", "row-tools", make("span", "muted", `修改${sentenceName(row)}，保存后更新中文`),
      this.sentenceBox, save, cancel, this.sentenceNote);
  }

  fitSentenceBox() {
    this.sentenceBox.style.height = "auto";
    this.sentenceBox.style.height = `${this.sentenceBox.scrollHeight + 4}px`;
  }

  pick(index, change) {
    if (this.typingSentence()) {
      this.saveEnglish(true); // finish this one first
      return;
    }
    const now = this.sentence;
    const same = now && !now.editing && now.index === index && (change === null || now.change === change);
    this.sentence = same ? null : { index, change, editing: false };
    this.showEnglish();
    this.updateButtons();
  }

  editSentence(index) {
    if (!this.rowsCurrent() || this.englishChanged()) return;
    const texts = this.rows().map((row) => row.english);
    this.sentenceBox.value = texts[index];
    this.sentence = { index, change: null, editing: true, before: texts.slice(0, index), after: texts.slice(index + 1) };
    this.showEnglish();
    this.updateButtons();
  }

  // Saved as a new version at once, like any other edit of the English.
  replaceSentence(index, text) {
    if (this.sending || !this.rowsCurrent() || this.englishChanged()) return;
    this.startEnglish();
    this.englishDraft = joined(this.rows().map((row, i) => (i === index ? text : row.english)));
    this.keepEnglish();
    this.saveEnglish(true);
  }

  decideSentence(index, accepted) {
    if (!this.rowsCurrent()) return;
    const rows = this.rows();
    const waiting = (i) => i !== index && rows[i].changed && !rows[i].accepted;
    const order = [...rows.keys()].slice(index + 1).concat([...rows.keys()].slice(0, index));
    const next = accepted ? order.find(waiting) : index;
    this.act(async () => {
      await request("/api/sentence", { paragraph: this.id, revision: this.data.revision.number, sentence: index, accepted });
      this.sentence = next === undefined ? null : { index: next, change: null, editing: false };
    }, accepted ? "已记录接受这句" : "已撤销");
  }

  commentOnSentence(row) {
    const start = (row.english || row.original).replace(/\s+/g, " ").slice(0, 30);
    const text = this.commentBox.value.trimEnd();
    this.commentBox.value = `${text}${text ? "\n" : ""}${sentenceName(row)}（${start}…）：`;
    this.keepComment();
    this.commentBox.focus();
  }

  // The Chinese of the sentence being looked at.
  pointAtChinese() {
    const rows = this.rows();
    const row = this.sentence && rows ? rows[this.sentence.index] : null;
    const point = (box, range, total) => {
      const lines = [...box.children].filter((child) => child.className.split(" ").includes("line"));
      lines.forEach((line, i) => line.classList.toggle(
        "picked", Boolean(row) && lines.length === total && i >= range[0] && i < range[1]));
    };
    const last = (key) => (rows && rows.length ? rows[rows.length - 1][key][1] : 0);
    point(this.revisedChinese, row ? row.lines : [], last("lines"));
    point(this.originalChinese, row && this.view === "diff" ? row.original_lines : [], last("original_lines"));
  }

  showSentenceState() {
    const rows = this.rows();
    const { source, accepted } = this.data;
    const changed = rows ? rows.filter((row) => row.changed) : [];
    const current = this.rowsCurrent();
    this.sentenceHint.hidden = !rows || source.status !== "unchanged";
    const done = changed.filter((row) => row.accepted).length;
    this.sentenceHint.textContent = this.view === "previous" ? "点一句可以改回上一版或修改。"
      : !changed.length ? "和原文相同。点一句可以修改或写意见。"
        : accepted ? "点高亮处可以逐句改。改了以后，整段需要重新接受。"
          : done === changed.length ? `${done} 句修改都已接受，点右边的“接受”完成这一段。`
            : `点高亮处逐句处理：${changed.length} 句有修改，已接受 ${done} 句。`;
    for (const [element, allowed] of this.rowButtons) {
      element.disabled = this.sending || !(current || this.typingSentence()) || !allowed();
    }
    const elsewhere = this.englishChanged() && !this.typingSentence();
    this.sentenceNote.textContent = elsewhere ? "“编辑英文”里有没保存的改动，先到那里保存或放弃"
      : this.typingSentence() && this.englishBase < this.data.revision.number
        ? "编辑期间出现了新版，你的改动还在，请到“编辑英文”里处理" : "";
  }

  chooseView(name) {
    if (this.view === "edit" && name !== "edit" || this.sentence && this.sentence.editing) this.saveEnglish();
    this.sentence = null;
    this.view = name;
    this.showEnglish();
    this.updateButtons();
    if (name === "edit") {
      this.englishBox.focus();
    }
  }

  fitEnglishBox() {
    this.englishBox.style.height = "auto";
    this.englishBox.style.height = `${this.englishBox.scrollHeight + 4}px`;
  }

  englishChanged() {
    return Boolean(this.englishBase) && tidy(this.englishDraft) !== this.data.revision.english_text;
  }

  startEnglish() {
    this.englishBase = this.data.revision.number;
    this.englishStart = this.data.revision.english_text;
  }

  keepEnglish() {
    drafts.write(this.id, { english: this.englishDraft, englishBase: this.englishBase, englishStart: this.englishStart });
    this.updateButtons();
  }

  dropEnglish() {
    this.englishDraft = "";
    this.englishBase = null;
    this.keepEnglish();
    this.showEnglish();
  }

  // Called by the button, by leaving the editor and by turning the page.
  saveEnglish(asked = false) {
    if (retired) return;
    if (this.sending) {
      this.saveAgain = asked ? "asked" : this.saveAgain || "left"; // act() comes back to it
      return;
    }
    if (!this.englishChanged() || this.englishBase !== this.data.revision.number) return;
    const english = this.englishDraft;
    this.act(async () => {
      const { revision } = await request("/api/edit", { paragraph: this.id, english, revision: this.englishBase });
      // Typing goes on before the next refresh: it starts from what was just saved.
      Object.assign(this.data.revision, { number: revision, english_text: tidy(english) });
      this.confirmBox.checked = false;
      if (!this.englishBase) return;
      if (this.englishDraft === english) {
        this.englishDraft = "";
        this.englishBase = null;
        if (this.sentence) this.sentence.saved = true; // closed when the new version is drawn; can be typed in until then
      } else {
        this.englishBase = revision; // typed on while saving: that belongs to the version just saved
        this.englishStart = tidy(english);
      }
      this.keepEnglish();
      return this.englishChanged() ? "已存为新一版，但之后输入的还没有保存" : "";
    }, "已存为新一版");
  }

  showPendingNote() {
    const { chinese_pending: pending, chinese_read_at: readAt } = this.data.revision;
    this.pendingNote.hidden = !pending;
    this.pendingNote.textContent = readAt
      ? "agent 正在按新的英文更新中文。现在显示的还是上一版的中文。"
      : "英文已保存，等 agent 更新中文。现在显示的还是上一版的中文。";
  }

  showChecks() {
    this.checks.replaceChildren(...this.data.checks.map((check) => {
      if (check.status === "same") return make("li", "", `${check.label}一致`);
      const item = make("li", check.status, check.status === "different" ? `${check.label}不一致` : `${check.label}：请看一眼`);
      if (check.name === "math") {
        // The formulas themselves are drawn in the comparison above.
        const counts = [["少了", check.missing], ["多了", check.extra]].filter(([, texts]) => texts.length);
        item.append(...counts.map(([word, texts]) => `，${word} ${texts.length} 处`));
        if (counts.length) {
          item.append("，见正文的对照。", make("details", "", make("summary", "", "看源码"),
            ...counts.flatMap(([word, texts]) => texts.map((text) => make("code", "", `${word}：${text}`)))));
        }
      } else {
        const list = (word, texts) => {
          if (!texts.length) return;
          item.append(`，${word} `, ...texts.flatMap((text, i) => {
            const shown = check.name === "cite" ? `${citationText(text)} ` : "";
            return [i ? "、" : "", shown, make("code", "", check.name === "number" ? text.replace("\\%", "%") : text)];
          }));
        };
        list("少了", check.missing);
        list("多了", check.extra);
      }
      if (check.note) item.append(`。${check.note}`);
      return item;
    }));
  }

  showMessages() {
    this.messages.hidden = !this.data.messages.length;
    this.messages.replaceChildren(...this.data.messages.map((message) => {
      if (message.from === "edit") {
        return make("div", "muted own-edit", `你直接改了英文，存为第 ${message.revision} 版，${clock(message.at)}`);
      }
      const mine = message.from === "user";
      const box = make("div", mine ? "message" : "message agent-reply");
      if (message.text) box.append(make("p", "", renderPieces(message.tokens)));
      if (message.chinese) box.append(make("p", "", "把中文改为：", renderPieces(message.chinese_tokens)));
      let state = `agent，${clock(message.at)}`;
      if (!mine && message.revised) state += `，给出第 ${message.revision} 版`;
      if (mine) {
        state = `你，${clock(message.at)}，针对第 ${message.revision} 版，`;
        state += message.answered_at ? "已回复"
          : message.read_at ? `agent 已在 ${clock(message.read_at)} 读到，还没回复` : "已保存，等 agent 读取";
      }
      box.append(make("div", "muted", state));
      return box;
    }));
  }

  showNewestMessage() {
    this.messages.scrollTop = this.messages.scrollHeight;
  }

  startChinese() {
    this.chineseStart = this.data.revision.chinese_text;
    this.chineseBox.value = this.chineseStart;
    this.draftRevision = this.data.revision.number;
  }

  toggleChinese() {
    if (this.chineseBox.hidden) {
      this.startChinese();
      this.chineseBox.hidden = false;
      this.chineseBox.focus();
    } else {
      this.chineseBox.hidden = true;
      this.chineseBox.value = "";
      this.draftRevision = null;
    }
    this.keepChinese();
  }

  // A Chinese draft belongs to the text it was started from, even if newer Chinese arrives.
  chineseOutdated() {
    const { number, chinese_text: chinese } = this.data.revision;
    return this.draftRevision !== number || this.chineseStart !== chinese;
  }

  chineseChanged() {
    const text = this.chineseBox.value.trim();
    return !this.chineseBox.hidden && Boolean(text) && text !== this.data.revision.chinese_text
      && !this.data.revision.chinese_pending;
  }

  keepChinese() {
    drafts.write(this.id, { chinese: this.chineseBox.value, chineseStart: this.chineseStart, revision: this.draftRevision });
    this.updateButtons();
  }

  keepComment() {
    drafts.write(this.id, { text: this.commentBox.value });
    this.updateButtons();
  }

  updateButtons() {
    if (!this.data) return;
    const { accepted, source, messages, checks, revision } = this.data;
    const editing = !this.chineseBox.hidden;
    const pending = messages.some((message) => message.from === "user" && !message.answered_at);
    const different = checks.some((check) => check.status === "different");
    this.editChinese.textContent = editing ? "取消修改" : "改中文";
    this.revisedChinese.hidden = editing && !this.chineseOutdated();
    this.chineseBox.readOnly = revision.chinese_pending;
    this.chineseNote.hidden = !editing;
    this.sendChinese.hidden = !editing;
    this.chineseNote.textContent = revision.chinese_pending ? "中文正在按新的英文更新，更新完再改。你的草稿还在。"
      : !this.chineseOutdated() ? "直接改成你想要的说法，再点“发送”（或按 ⌘ 加回车），agent 会对英文做最小改动。"
      : this.draftRevision === revision.number ? "上面是更新后的中文，输入框里是你在旧中文上改的草稿。"
      : `上面是新的第 ${revision.number} 版，输入框里是你在第 ${this.draftRevision} 版上改的草稿。`;
    this.sendButton.disabled = this.sending || !(this.commentBox.value.trim() || this.chineseChanged());
    this.sendChinese.disabled = this.sendButton.disabled;
    const changed = this.englishChanged();
    const outdated = changed && this.englishBase < revision.number;
    if (this.editChoice) this.editChoice.textContent = changed ? "编辑英文（有未保存的改动）" : "编辑英文";
    this.saveEnglishButton.disabled = this.sending || !changed || this.englishBase !== revision.number || source.status !== "unchanged";
    this.dropEnglishButton.hidden = !changed;
    this.dropEnglishButton.disabled = this.sending;
    this.englishNote.replaceChildren();
    if (outdated) {
      this.englishNote.append(`编辑期间出现了第 ${revision.number} 版，你的草稿来自第 ${this.englishBase} 版，还没有保存。先点“只看修订稿”看新版；用你的草稿会整段替换新版。`,
        button("仍用我的草稿", "", () => { this.startEnglish(); this.keepEnglish(); }));
    } else if (changed) {
      this.englishNote.append("有未保存的改动。翻页或切换视图时会自动保存");
    }
    this.editChinese.disabled = revision.chinese_pending;
    this.showSentenceState();
    this.acceptButton.hidden = Boolean(accepted);
    this.withdrawButton.hidden = !accepted;
    this.confirm.hidden = Boolean(accepted) || !different;
    const reason = source.status === "written" ? "稿件里已经是修订稿，不用再接受" : source.status !== "unchanged" ? "原文已变，处理后才能接受"
      : changed ? "英文有未保存的改动" : pending ? "还有意见没有回复" : different && !this.confirmBox.checked ? "请先看不一致的地方并勾选" : "";
    this.acceptButton.disabled = this.sending || Boolean(reason);
    this.acceptButton.title = reason;
  }

  async act(work, done) {
    if (this.sending) return;
    this.sending = true;
    this.updateButtons();
    this.result.classList.remove("failed");
    this.result.textContent = "正在保存";
    try {
      this.result.textContent = await work() || done;
    } catch (error) {
      this.result.classList.add("failed");
      this.result.textContent = error instanceof TypeError ? "没有保存：连不上本地服务。内容还在输入框里" : `没有保存：${error.message}`;
    }
    this.sending = false;
    this.updateButtons();
    await refresh();
    const wanted = this.saveAgain;
    this.saveAgain = "";
    // Left the editor but came back to it: still typing.
    const typing = !this.element.hidden && (this.view === "edit" || this.typingSentence());
    if (wanted === "asked" || wanted && !typing) this.saveEnglish(wanted === "asked");
  }

  send() {
    if (this.sendButton.disabled) return;
    const editing = this.chineseChanged();
    const text = this.commentBox.value;
    const chinese = editing ? this.chineseBox.value : "";
    const revision = editing ? this.draftRevision : this.data.revision.number;
    // A retry goes out as the same request, so it is saved once.
    if (!this.sent || this.sent.text !== text || this.sent.chinese !== chinese || this.sent.revision !== revision) {
      this.sent = { paragraph: this.id, request_id: crypto.randomUUID(), text, chinese, revision };
      drafts.write(this.id, { sent: this.sent });
    }
    const body = this.sent;
    this.act(async () => {
      await request("/api/comment", body);
      this.sent = null;
      drafts.write(this.id, { sent: null });
      this.clearSent(text, chinese);
    }, "意见已保存");
  }

  decide(path) {
    this.act(() => request(path, {
      paragraph: this.id,
      revision: this.data.revision.number,
      despite_differences: this.confirmBox.checked,
    }), path === "/api/accept" ? "已记录接受，不需要等回复" : "已撤销");
  }
}

/* ---------- one paragraph at a time ---------- */

let current = "";

function showCard(id) {
  const ids = [...cards.keys()];
  const direction = ids.indexOf(id) < ids.indexOf(current) ? "from-left" : "from-right";
  const moved = current && id !== current;
  if (moved) cards.get(current).saveEnglish();
  current = id;
  for (const [key, card] of cards) {
    card.element.hidden = key !== id;
    card.element.classList.remove("from-left", "from-right");
  }
  const card = cards.get(id);
  card.unseenReply = false;
  card.showNewestMessage();
  card.fitEnglishBox(); // has no height while hidden
  if (moved) {
    card.element.classList.add(direction);
    window.scrollTo(0, 0);
  }
  history.replaceState(null, "", `#${id}`); // a reload stays on this paragraph
  showTabs();
}

function turn(step) {
  if (retired) return;
  const ids = [...cards.keys()];
  const id = ids[ids.indexOf(current) + step];
  if (id) showCard(id);
}

function tabState(card) {
  const { source, accepted, messages } = card.data;
  if (!stands(source)) return ["原文已变", "attention"];
  if (card.englishChanged()) return ["有未保存的改动", "attention"];
  if (card.unseenReply) return ["有新回复", "attention"];
  if (card.data.revision.chinese_pending) return ["中文更新中", ""];
  if (messages.some((message) => message.from === "user" && !message.answered_at)) return ["等回复", ""];
  return accepted ? ["已接受", "accepted"] : ["未接受", ""];
}

function showTabs() {
  const ids = [...cards.keys()];
  const shown = ids.map((id) => [id, cards.get(id).data.title, ...tabState(cards.get(id))]);
  const tabs = document.getElementById("tabs");
  const key = JSON.stringify([current, shown]);
  if (tabs.dataset.shown !== key) {
    const focused = tabs.contains(document.activeElement);
    tabs.dataset.shown = key;
    tabs.replaceChildren(...shown.map(([id, title, word, style]) => {
      const tab = button(title, "", () => showCard(id));
      tab.append(make("span", `state ${style}`, word));
      tab.setAttribute("aria-current", String(id === current));
      return tab;
    }));
    const active = tabs.querySelector('[aria-current="true"]');
    active.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (focused) active.focus();
  }
  document.getElementById("previous").disabled = current === ids[0];
  document.getElementById("next").disabled = current === ids[ids.length - 1];
}

document.getElementById("previous").addEventListener("click", () => turn(-1));
document.getElementById("next").addEventListener("click", () => turn(1));
document.addEventListener("keydown", (event) => {
  // Inside a text box the arrows move the cursor; with a modifier they belong to the browser.
  if (event.target.closest("textarea, input") || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.key === "ArrowLeft") turn(-1);
  if (event.key === "ArrowRight") turn(1);
});

/* ---------- whole page ---------- */

function showAgent(state) {
  const mine = state.paragraphs.flatMap((p) => p.messages).filter((m) => m.from === "user" && !m.answered_at);
  const edits = state.paragraphs.map((p) => p.revision).filter((r) => r.chinese_pending);
  const read = [...mine.filter((m) => m.read_at), ...edits.filter((r) => r.chinese_read_at)];
  const agent = document.getElementById("agent");
  agent.className = "agent";
  const paper = state.paragraphs.filter((p) => !p.formula_test);
  if (!mine.length && !edits.length && paper.length && paper.every((p) => p.accepted && stands(p.source))) {
    agent.classList.add("waiting");
    agent.textContent = "全部段落已接受，已记录。请回终端决定是否写入稿件；还想改就接着发意见";
    return;
  }
  if (state.agent_waiting) {
    agent.classList.add("waiting");
    agent.textContent = "agent 在等待，发送意见或保存英文后会处理";
  } else if (read.length) {
    agent.classList.add("working");
    agent.textContent = "agent 已读到，正在处理。久无回复时，回终端说“继续”";
  } else if (mine.length || edits.length) {
    const kept = [mine.length ? `${mine.length} 条意见` : "", edits.length ? `${edits.length} 段英文` : ""];
    agent.textContent = `${kept.filter(Boolean).join("、")}已保存，agent 不在等待。回终端说“继续”`;
  } else {
    agent.textContent = "agent 不在等待。意见照样会保存，发送后回终端说“继续”";
  }
}

let refreshing = null;
let again = false;
// Resolves with data asked for after the call, not with an answer already on its way.
function refresh() {
  if (refreshing) again = true;
  else {
    refreshing = (async () => {
      do {
        again = false;
        await load();
      } while (again);
      refreshing = null;
    })();
  }
  return refreshing;
}

async function load() {
  const problem = document.getElementById("problem");
  try {
    const state = await request("/api/state");
    macros = state.macros;
    citations = state.citations;
    copyName = state.copy;
    document.getElementById("copy").textContent = state.copy;
    const paper = state.paragraphs.filter((p) => !p.formula_test);
    document.getElementById("progress").textContent = `已接受 ${paper.filter((p) => p.accepted && stands(p.source)).length} / ${paper.length} 段`;
    showAgent(state);
    for (const paragraph of state.paragraphs) {
      if (!cards.has(paragraph.id)) {
        cards.set(paragraph.id, new Card(paragraph.id));
        document.getElementById("cards").append(cards.get(paragraph.id).element);
      }
      cards.get(paragraph.id).update(paragraph);
    }
    if (current) showTabs();
    else if (cards.size) showCard(cards.has(location.hash.slice(1)) ? location.hash.slice(1) : cards.keys().next().value);
    problem.hidden = true;
  } catch (error) {
    problem.hidden = false;
    problem.textContent = error instanceof TypeError
      ? "连不上本地服务。已保存的意见还在，请回终端让 agent 重新打开审阅页面。"
      : error.message;
  }
}

refresh();
setInterval(() => { if (!refreshing && !retired) refresh(); }, 1500);
