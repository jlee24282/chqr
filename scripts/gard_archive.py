"""
Parse archived GARD Information Center response pages.

The GARD benchmark used in this work is not redistributed. This script rebuilds its raw
material from a local copy of the public archive (the Internet-in-a-Box module
``en-nih_rarediseases``): for every archived case page it extracts the consumer's question,
the list of reformulated questions the information specialist wrote, and the answer section
written under each of them.

The archived case pages have a fixed shape:

    Question
    <the consumer's question>
    Answer
    The following information may help to address your question:
    <reformulated question 1>
    <reformulated question 2>
    ...
    <reformulated question 1>            <- each is then repeated as a section heading
    <its answer>                            with the specialist's answer underneath
    ...
    We hope this information is helpful. ...  Warm regards, GARD Information Specialist

Parsing works on the page's text, anchored on that boilerplate, rather than on tag names or
CSS classes, because the archived markup varies between pages and the boilerplate does not.
A page counts as a reformulation case only if it lists at least two questions; pages on which
the specialist answered the consumer's question directly are skipped.

Usage
  python scripts/gard_archive.py probe   <file.html>                 structure of one page
  python scripts/gard_archive.py extract <archive_dir> --out data/gard_cases.jsonl

Getting the archive is a separate step. The host disallows automated access in robots.txt,
so download the module and point ``extract`` at the unpacked folder rather than crawling.
The output contains GARD text and is written under ``data/``, which is git-ignored.

Requires: beautifulsoup4, lxml.
"""
import argparse, json, os, re


OPEN_Q   = re.compile(r"following information may help", re.I)
# Anchored at the start of a line, and without a bare "GARD Information Specialist":
# the referral answer ends by telling the reader to contact one, which otherwise cuts
# the last answer of every case that lists a referral question.
CLOSE    = re.compile(r"^\s*(we hope this information is helpful|warm regards|"
                      r"please see our disclaimer|references\s*$)", re.I)
Q_HEAD   = re.compile(r"^\s*question\s*:?\s*$", re.I)
WRAP     = 3          # a listed question may wrap over this many block elements
LASTUPD  = re.compile(r"\s*Last updated:\s*[\d/]+\s*$", re.I)
A_HEAD   = re.compile(r"^\s*answer\s*:?\s*$", re.I)

def norm(s):
    s = re.sub(r"\s+", " ", str(s).lower().strip())
    return re.sub(r"[^a-z0-9 ?]", "", s).strip()

BLOCK = ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "tr", "section", "article"]

def page_lines(html):
    """Page text as a list of non-empty lines, one per block element.

    Line breaks are inserted at block tags only, so that inline markup - these pages link
    almost every clinical term - does not shatter a sentence into one line per <a>.
    """
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    for t in soup.find_all(BLOCK):
        t.insert_before("\n"); t.insert_after("\n")
    out = []
    for l in soup.get_text().split("\n"):
        l = re.sub(r"\s+", " ", l).strip()
        l = re.sub(r"\s+([,.;:!?)\]])", r"\1", l)      # inline tags leave a space before punctuation
        l = re.sub(r"([(\[])\s+", r"\1", l)
        if l:
            out.append(l)
    return out

def parse_case(html):
    """-> dict(chq, questions[], answers{question: text}) or None if the page is not a case."""
    L = page_lines(html)
    i_open = next((i for i, l in enumerate(L) if OPEN_Q.search(l)), None)
    if i_open is None:
        return None

    # consumer question: between a "Question" heading and an "Answer" heading, else the
    # longest non-question line before the boilerplate
    qs_ = [i for i, l in enumerate(L[:i_open]) if Q_HEAD.match(l)]
    as_ = [i for i, l in enumerate(L[:i_open]) if A_HEAD.match(l)]
    i_q = qs_[-1] if qs_ else None                   # the label is repeated; take the last
    i_a = next((i for i in as_ if i_q is None or i > i_q), None)
    if i_q is not None:
        end = i_a if i_a is not None else i_open
        chq = " ".join(l for l in L[i_q + 1:end]
                       if not Q_HEAD.match(l) and not A_HEAD.match(l)).strip()
    else:
        cand = [l for l in L[:i_open] if len(l) > 60]
        chq = max(cand, key=len) if cand else ""

    i_close = next((i for i, l in enumerate(L) if i > i_open and CLOSE.search(l)), len(L))
    body = L[i_open + 1:i_close]

    # The listed reformulations are the leading run of question lines after the boilerplate.
    # The list ends where the first question reappears as a section heading, which on these
    # pages follows the list immediately with no text in between, so a repeat - not a
    # non-question line - is the reliable terminator.
    # A question may wrap across block tags, so join up to WRAP lines until one ends in "?".
    questions, seen, k = [], set(), 0
    while k < len(body):
        joined, used = None, 0
        for n in range(1, WRAP + 1):
            if k + n > len(body):
                break
            cand = " ".join(body[k:k + n])
            if cand.endswith("?") and len(cand) > 8:
                joined, used = cand, n
                break
        if joined is not None:
            if norm(joined) in seen:
                break
            questions.append(joined); seen.add(norm(joined)); k += used
        elif not questions:
            k += 1                                   # skip stray lines before the list
        else:
            break
    if len(questions) < 2:
        return None

    # each question reappears below as a heading; take the text up to the next one
    pos, span = {}, {}
    for q in questions:
        nq = norm(q)
        for j in range(k, len(body)):
            hit = next((n for n in range(1, WRAP + 1)
                        if norm(" ".join(body[j:j + n])) == nq), None)
            if hit:
                pos[q], span[q] = j, hit
                break
    answers, ordered = {}, sorted(pos.items(), key=lambda kv: kv[1])
    for n, (q, start) in enumerate(ordered):
        start = start + span[q] - 1
        stop = ordered[n + 1][1] if n + 1 < len(ordered) else len(body)
        a = " ".join(l for l in body[start + 1:stop] if not LASTUPD.match(l)).strip()
        a = LASTUPD.sub("", a).strip()
        if a:
            answers[q] = a
    return dict(chq=chq, questions=questions, answers=answers)

def cmd_probe(a):
    html = open(a.path, encoding="utf-8", errors="replace").read()
    L = page_lines(html)
    print(f"{len(L)} text lines\n" + "-" * 70)
    for i, l in enumerate(L[:a.limit]):
        mark = ("  <<OPEN"  if OPEN_Q.search(l) else
                "  <<CLOSE" if CLOSE.search(l)  else
                "  <<Q"     if Q_HEAD.match(l)  else
                "  <<A"     if A_HEAD.match(l)  else
                "  <<?"     if l.endswith("?")  else "")
        print(f"{i:4d} | {l[:110]}{mark}")
    print("-" * 70)
    r = parse_case(html)
    if not r:
        print("parse_case: FAILED - this page is not a reformulation case, or its layout differs")
        return
    print(f"parse_case: OK\n  CHQ ({len(r['chq'])} chars): {r['chq'][:160]}")
    print(f"  {len(r['questions'])} questions, {len(r['answers'])} with answers")
    for q in r["questions"]:
        a_ = r["answers"].get(q, "")
        print(f"    - {q}\n        -> {len(a_)} chars: {a_[:90]}")

def case_pages(root):
    """diseases/<id>/<slug>/cases/<case_id>/index.html, without walking the whole archive."""
    dis = os.path.join(root, "diseases")
    base = dis if os.path.isdir(dis) else root
    for d in os.scandir(base):
        if not d.is_dir():
            continue
        for slug in os.scandir(d.path):
            if not slug.is_dir():
                continue
            cdir = os.path.join(slug.path, "cases")
            if not os.path.isdir(cdir):
                continue
            for c in os.scandir(cdir):
                f = os.path.join(c.path, "index.html")
                if c.is_dir() and os.path.isfile(f):
                    yield f

def cmd_extract(a):
    files = sorted(case_pages(a.archive))
    print(f"{len(files)} case pages under {a.archive}")
    n_ok = n_skip = 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as out:
        for p in files:
            try:
                r = parse_case(open(p, encoding="utf-8", errors="replace").read())
            except Exception as e:
                print(f"  error {p}: {e}"); r = None
            if not r:
                n_skip += 1; continue
            r["path"] = os.path.relpath(p, a.archive)
            out.write(json.dumps(r, ensure_ascii=False) + "\n"); n_ok += 1
            if n_ok % 200 == 0:
                print(f"  {n_ok} cases...")
    print(f"parsed {n_ok} case pages, skipped {n_skip} non-case pages -> {a.out}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe");   p.add_argument("path"); p.add_argument("--limit", type=int, default=80)
    p = sub.add_parser("extract"); p.add_argument("archive")
    p.add_argument("--out", default=os.path.join("data", "gard_cases.jsonl"))
    a = ap.parse_args()
    {"probe": cmd_probe, "extract": cmd_extract}[a.cmd](a)
