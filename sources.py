"""Bounded source readers. Each record is a quote, a locator or a computed fact."""
import csv
import hashlib
import html
import io
import math
import re
from collections import Counter
from pathlib import Path
from statistics import fmean

import httpx
from assets import ROOT

SAMPLE = ROOT / "samples" / "portfolio.csv"
MAX_SIZE = 2 * 1024 * 1024


def compact(text):
    return " ".join(text.split())


def csv_facts(raw):
    reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
    headers = [compact(x) for x in next(reader, [])]
    if not 1 <= len(headers) <= 40 or not all(headers) or len(set(headers)) != len(headers):
        raise ValueError("CSV needs 1–40 unique, non-empty column names.")
    if any(len(x) > 80 for x in headers):
        raise ValueError("Keep column names within 80 characters.")
    cols = [[] for _ in headers]
    missing = [0] * len(headers)
    invalid = [0] * len(headers)
    n = 0
    seen = set()
    for row in reader:
        if not row:
            continue
        n += 1
        if len(row) != len(headers) or n > 50000:
            raise ValueError("Check CSV row widths and the 50,000-row limit.")
        seen.add(hashlib.sha256(repr(row).encode()).digest())
        for j, value in enumerate(row):
            if value.strip().lower() in ("", "null", "na", "n/a", "nan"):
                missing[j] += 1
                continue
            try:
                x = float(value)
                if not math.isfinite(x) or abs(x) > 1e100:
                    raise ValueError
                cols[j].append(x)
            except ValueError:
                invalid[j] += 1
    if not n:
        raise ValueError("The CSV has no data rows.")
    facts = [("table", f"{n} rows, {len(headers)} columns, {sum(missing)} missing cells, "
                       f"{n - len(seen)} exact duplicate rows beyond the first occurrence.")]
    notes = ["Descriptive statistics only. Means use available numeric values. Duplicate rows are retained."]
    if n > len(seen) or sum(missing):
        notes.append("Check duplicate rows and missing cells before interpreting the results.")
    for name, values, miss, bad in zip(headers, cols, missing, invalid):
        if bad or not values:
            facts.append((name, f"{name} has {miss} missing and {bad} non-numeric or out-of-range cells. No mean calculated."))
            if values and bad:
                notes.append(f"Mixed values in {name}. Check units, dates and formatting.")
            continue
        facts.append((name, f"{name} has mean {fmean(values):.8g}, minimum {min(values):.8g}, "
                            f"maximum {max(values):.8g}, n = {len(values)}, missing = {miss}."))
    usable = [(k, v) for k, v in zip(headers, cols) if len(v) == n]
    if len(usable) == 2:
        (a, x), (b, y) = usable
        facts.append(("paired rows", f"{b} is lower than {a} in {sum(i < j for i,j in zip(y,x))} "
                      f"of {n} rows. Mean paired difference ({b} minus {a}) = {fmean(i-j for i,j in zip(y,x)):.8g}."))
        notes.append("The two complete numeric columns are compared in file order. Check that their units match.")
    return facts, notes


def read_source(name, data, demo=False):
    if not data or len(data) > MAX_SIZE:
        raise ValueError("Choose a non-empty file up to 2 MiB.")
    ext = Path(name).suffix.lower()
    name = compact(re.split(r"[/\\]", name)[-1])[:120]
    notes, facts = [], []
    if demo:
        name = "Synthetic example · portfolio.csv"
        notes.append("Fictional observations for testing only. No market data or investment decisions.")
    if ext == ".csv":
        facts, more = csv_facts(data.decode("utf-8-sig"))
        notes.extend(more)
    elif ext in (".txt", ".pdf"):
        if ext == ".pdf":
            if b"%PDF-" not in data[:1024]:
                raise ValueError("Invalid PDF.")
            from pypdf import PdfReader
            pdf = PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 60:
                raise ValueError("Use an unencrypted PDF up to 60 pages.")
            pages = ((f"page {i}", page.extract_text()) for i, page in enumerate(pdf.pages, 1))
        else:
            pages = [("text", data.decode("utf-8-sig"))]
        skipped = 0
        for page, content in pages:
            content = compact(content)
            if not content:
                skipped += 1
                continue
            if "\x00" in content:
                raise ValueError("Use a UTF-8 text file.")
            count = 0
            while content:
                count += 1
                end = len(content) if len(content) <= 650 else content.rfind(" ", 320, 651)
                if end < 0:
                    end = 650
                facts.append((f"{page}, passage {count}", content[:end]))
                content = content[end:].lstrip()
                if len(facts) > 400:
                    raise ValueError("Split this document into smaller parts (up to 400 passages).")
        if skipped:
            notes.append(f"{skipped} blank or unreadable pages skipped. No OCR performed.")
        if not facts:
            raise ValueError("No readable text found. For a scan, run OCR first.")
        notes.append("Passages may omit context. Verify quotations and table layout in the original.")
    else:
        raise ValueError("Use a CSV, TXT or PDF file.")
    return {"origin": name, "sha256": hashlib.sha256(data).hexdigest(), "notes": notes,
            "records": [{"id": f"E{i}", "locator": loc, "text": fact} for i, (loc, fact) in enumerate(facts, 1)]}


async def search_crossref(query):
    params = {"query.bibliographic": query, "rows": 5,
              "select": "title,DOI,published,author,abstract,container-title"}
    async with httpx.AsyncClient(timeout=18) as client:
        r = await client.get("https://api.crossref.org/works", params=params,
                             headers={"User-Agent": "LIMBIRD-Research/1.0"})
        r.raise_for_status()
        items = r.json()["message"]["items"]
    rows, seen = [], set()
    for paper in items:
        doi = paper.get("DOI", "").strip().lower()
        title = compact((paper.get("title") or [""])[0])
        if not title or not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or doi in seen:
            continue
        seen.add(doi)
        year = paper.get("published", {}).get("date-parts", [["n.d."]])[0][0]
        authors = [a.get("family") or a.get("name", "") for a in paper.get("author", [])]
        who = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
        venue = (paper.get("container-title") or [""])[0]
        abstract = compact(html.unescape(re.sub("<[^>]+>", " ", paper.get("abstract") or "")))
        rows.append({"id": f"E{len(rows)+1}", "locator": "https://doi.org/" + doi,
                     "text": compact(f"{who} ({year}). {title}. {venue}")[:400] +
                     (" | Abstract excerpt · " + abstract[:550] if abstract else " | Metadata only")})
    if not rows:
        raise ValueError("No usable DOI records found. Try a broader query.")
    return {"origin": "Crossref", "query": query, "records": rows,
            "notes": ["Bibliographic leads and available abstract excerpts only. Read the original studies before citing their conclusions."]}


def rank(question, records):
    """Rank Unicode word overlap with inverse document frequency weighting."""
    def terms(s):
        words = re.findall(r"[a-z0-9]+|[\u0980-\u09ff]+|[^\W\d_]+", s.casefold())
        return set(words) - set("the of and or for is to how a in do are what does this".split())
    q = terms(question)
    sets = [terms(r["text"]) for r in records]
    frequency = Counter(w for group in sets for w in group)
    def score(i):
        return sum(1 + math.log((1 + len(sets))/(1 + frequency[w])) for w in sorted(q & sets[i]))
    order = sorted(range(len(records)), key=lambda i: -score(i))
    return {"matched": sum(score(i) > 0 for i in order),
            "shortlist": [records[i] for i in order[:8]]}
