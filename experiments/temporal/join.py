"""Joining a split clip's segment descriptions into the one text that goes to decompose (plain text, no model).

Each segment's description follows the baseline prompt's format:
    Speech: "..."
    Face and body: ...
    Rest of the clip: ...

Decompose writes one observation per line and drops headings, so a time given only as a heading ("Middle
(1.1-2.1 s):") is lost and the speech comes out as separate fragments. So the joined text is:

    Speech: "<segment 1's quote> … <segment 2's quote> … <segment 3's quote>"
    Face and body: <every sentence, each starting with its time>
    Rest of the clip: <the same>

- Speech: the segments' quotes in order, joined with " … " (where the cuts were). "none" and a quote that
  exactly repeats an earlier segment's are left out.
- Face and body / Rest of the clip: every sentence gets its time ("At the beginning, ..."), so it survives
  decompose's one-observation-per-line split. A sentence several segments say is written once, with all of
  them ("At the beginning and at the end, ..."), or "Throughout the clip, ..." if every segment says it.
  So raised -> lowered -> raised stays visible, without writing unchanged sentences three times.
"""
import re

TIME_PHRASES = {"Beginning": "at the beginning", "Middle": "in the middle", "End": "at the end",
                "First half": "in the first half", "Second half": "in the second half"}
SLOTS = ("Face and body", "Rest of the clip")

# First words that are lowercased after a time phrase ("At the beginning, the man ..."); anything else (a name,
# "I") keeps its capital.
_LOWER = {"the", "his", "her", "their", "its", "a", "an", "he", "she", "they", "it", "there", "this", "that",
          "these", "those", "both", "each", "one", "another", "someone", "nobody", "no"}
_ABBREV = re.compile(r"\b(Mr|Mrs|Ms|Dr|St|Jr|Sr)\.$")


def split_slots(description):
    """{'Speech': ..., 'Face and body': ..., 'Rest of the clip': ...} from one segment's description.
    Text before or outside the labels (if the model ignored the format) goes into 'Face and body'."""
    out = {"Speech": "", "Face and body": "", "Rest of the clip": ""}
    current = "Face and body"
    for line in description.splitlines():
        m = re.match(r"\s*\**\s*(Speech|Face and body|Rest of the clip)\s*\**\s*:\s*(.*)$", line, re.I)
        if m:
            current = next(k for k in out if k.lower() == m.group(1).lower())
            line = m.group(2)
        out[current] = (out[current] + " " + line.strip()).strip()
    for k in SLOTS:  # "none" / "N/A" in a description slot = nothing there
        if quote_of(out[k]) == "":
            out[k] = ""
    return out


def quote_of(speech):
    """The quoted words of a Speech slot, or '' for none / nothing."""
    text = speech.strip().strip('"“”').strip()
    return "" if re.fullmatch(r"\(?\s*(none|no speech|n/?a)?\s*[.)]?", text, re.I) else text


def sentences(text):
    """Split into sentences on . ! ? followed by a space (not after Mr., Dr., ...)."""
    parts, start = [], 0
    for m in re.finditer(r"[.!?]+[\"”']?\s+", text):
        if _ABBREV.search(text[start:m.start() + 1]):
            continue
        parts.append(text[start:m.end()].strip())
        start = m.end()
    if text[start:].strip():
        parts.append(text[start:].strip())
    return [p for p in parts if p]


def _norm(sentence):
    return re.sub(r"[^a-z0-9' ]", "", sentence.lower()).strip()


def _with_time(phrase, sentence):
    first = sentence.split(" ", 1)[0]
    if first.lower().strip(",") in _LOWER:
        sentence = sentence[0].lower() + sentence[1:]
    return f"{phrase[0].upper()}{phrase[1:]}, {sentence}"


def _time_phrase(labels, where):
    """'Throughout the clip' if `where` is every segment, else e.g. 'at the beginning and at the end'."""
    if len(where) == len(labels):
        return "throughout the clip"
    return " and ".join(TIME_PHRASES[labels[i]] for i in sorted(where))


def join_segments(labels, descriptions):
    """The joined text for one split clip. labels: e.g. ['Beginning', 'Middle', 'End']."""
    slots = [split_slots(d) for d in descriptions]

    quotes, seen = [], set()
    for s in slots:
        q = quote_of(s["Speech"])
        if q and _norm(q) not in seen:
            quotes.append(q)
            seen.add(_norm(q))
    lines = [f'Speech: "{" … ".join(quotes)}"' if quotes else "Speech: none"]

    for slot in SLOTS:
        per_segment = [sentences(s[slot]) for s in slots]
        where = {}  # sentence key -> indices of the segments that say it
        for i, segment in enumerate(per_segment):
            for sentence in segment:
                where.setdefault(_norm(sentence), set()).add(i)
        written, out = set(), []
        for segment in per_segment:
            for sentence in segment:
                key = _norm(sentence)
                if not key or key in written:
                    continue
                written.add(key)
                out.append(_with_time(_time_phrase(labels, where[key]), sentence))
        lines.append(f"{slot}: " + (" ".join(out) if out else "not described"))
    return "\n".join(lines)

