#!/usr/bin/env python3
"""Build Semantic Topology v0.3 from Open English WordNet 2025+.

The build preserves the distinction among words, senses, synsets, and typed
relations, then derives a bounded opposition analysis and multiple human-facing
views from one canonical SQLite graph.
"""

from __future__ import annotations

import csv
import gzip
import html
import json
import math
import os
import shutil
import sqlite3
import statistics
import textwrap
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

import wn

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
DB = OUT / "semantic_topology.sqlite"
LEXICON = "oewn:2025+"

ANTONYM_NAMES = {
    "antonym",
    "anto_gradable",
    "anto_simple",
    "anto_converse",
}


def clean() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    (OUT / "atlas").mkdir(parents=True)
    (OUT / "alphabetical_index").mkdir(parents=True)


def chunks(items: Iterable[tuple], size: int = 5000):
    batch: list[tuple] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def safe_call(obj: Any, name: str, default: Any = None) -> Any:
    attr = getattr(obj, name, None)
    if attr is None:
        return default
    try:
        return attr() if callable(attr) else attr
    except Exception:
        return default


def relation_map(obj: Any, method: str = "relations") -> dict[str, list[Any]]:
    fn = getattr(obj, method, None)
    if fn is None:
        return {}
    try:
        value = fn()
    except Exception:
        return {}
    if not isinstance(value, dict):
        return {}
    normalized: dict[str, list[Any]] = {}
    for key, targets in value.items():
        name = str(key)
        if isinstance(targets, (list, tuple, set)):
            normalized[name] = list(targets)
        elif targets is None:
            normalized[name] = []
        else:
            normalized[name] = [targets]
    return normalized


def create_schema(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        PRAGMA temp_store=MEMORY;
        PRAGMA cache_size=-200000;

        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE words (
            id TEXT PRIMARY KEY,
            lemma TEXT NOT NULL,
            lemma_folded TEXT NOT NULL,
            pos TEXT NOT NULL,
            forms_json TEXT NOT NULL
        );
        CREATE TABLE synsets (
            id TEXT PRIMARY KEY,
            pos TEXT NOT NULL,
            definition TEXT,
            examples_json TEXT NOT NULL,
            ili TEXT
        );
        CREATE TABLE senses (
            id TEXT PRIMARY KEY,
            word_id TEXT NOT NULL,
            synset_id TEXT NOT NULL,
            lemma TEXT NOT NULL,
            lemma_folded TEXT NOT NULL,
            pos TEXT NOT NULL,
            FOREIGN KEY(word_id) REFERENCES words(id),
            FOREIGN KEY(synset_id) REFERENCES synsets(id)
        );
        CREATE TABLE synset_members (
            synset_id TEXT NOT NULL,
            sense_id TEXT NOT NULL,
            word_id TEXT NOT NULL,
            lemma TEXT NOT NULL,
            PRIMARY KEY(synset_id, sense_id),
            FOREIGN KEY(synset_id) REFERENCES synsets(id),
            FOREIGN KEY(sense_id) REFERENCES senses(id),
            FOREIGN KEY(word_id) REFERENCES words(id)
        );
        CREATE TABLE relations (
            level TEXT NOT NULL,
            source_id TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            PRIMARY KEY(level, source_id, relation_type, target_id)
        );
        CREATE INDEX idx_words_lemma ON words(lemma_folded);
        CREATE INDEX idx_senses_lemma ON senses(lemma_folded);
        CREATE INDEX idx_senses_synset ON senses(synset_id);
        CREATE INDEX idx_members_synset ON synset_members(synset_id);
        CREATE INDEX idx_rel_source ON relations(level, source_id);
        CREATE INDEX idx_rel_target ON relations(level, target_id);
        CREATE INDEX idx_rel_type ON relations(relation_type);
        """
    )
    try:
        con.execute(
            "CREATE VIRTUAL TABLE sense_search USING fts5(lemma, definition, sense_id UNINDEXED, synset_id UNINDEXED, pos UNINDEXED)"
        )
    except sqlite3.OperationalError:
        pass


def download_and_open() -> wn.Wordnet:
    print(f"Downloading {LEXICON} …", flush=True)
    wn.download(LEXICON)
    return wn.Wordnet(LEXICON)


def ingest(wordnet: wn.Wordnet, con: sqlite3.Connection) -> dict[str, int]:
    print("Loading word, sense, and synset objects …", flush=True)
    words = wordnet.words()
    senses = wordnet.senses()
    synsets = wordnet.synsets()

    con.execute("INSERT INTO metadata VALUES (?, ?)", ("lexicon", LEXICON))
    con.execute("INSERT INTO metadata VALUES (?, ?)", ("builder", "Semantic Topology v0.3"))

    print(f"Ingesting {len(words):,} words …", flush=True)
    rows = []
    for word in words:
        lemma = str(safe_call(word, "lemma", ""))
        forms = safe_call(word, "forms", []) or []
        rows.append((word.id, lemma, lemma.casefold(), str(word.pos), json.dumps(forms, ensure_ascii=False)))
    con.executemany("INSERT OR REPLACE INTO words VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()

    print(f"Ingesting {len(synsets):,} synsets …", flush=True)
    rows = []
    for ss in synsets:
        definition = safe_call(ss, "definition", "") or ""
        examples = safe_call(ss, "examples", []) or []
        ili = safe_call(ss, "ili", None)
        rows.append((ss.id, str(ss.pos), str(definition), json.dumps(examples, ensure_ascii=False), str(ili) if ili else None))
    con.executemany("INSERT OR REPLACE INTO synsets VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()

    print(f"Ingesting {len(senses):,} senses …", flush=True)
    sense_rows = []
    member_rows = []
    fts_rows = []
    for sense in senses:
        word = sense.word()
        ss = sense.synset()
        lemma = str(safe_call(word, "lemma", ""))
        pos = str(word.pos)
        row = (sense.id, word.id, ss.id, lemma, lemma.casefold(), pos)
        sense_rows.append(row)
        member_rows.append((ss.id, sense.id, word.id, lemma))
        definition = safe_call(ss, "definition", "") or ""
        fts_rows.append((lemma, str(definition), sense.id, ss.id, pos))
    for batch in chunks(sense_rows):
        con.executemany("INSERT OR REPLACE INTO senses VALUES (?, ?, ?, ?, ?, ?)", batch)
    for batch in chunks(member_rows):
        con.executemany("INSERT OR REPLACE INTO synset_members VALUES (?, ?, ?, ?)", batch)
    try:
        for batch in chunks(fts_rows):
            con.executemany("INSERT INTO sense_search VALUES (?, ?, ?, ?, ?)", batch)
    except sqlite3.OperationalError:
        pass
    con.commit()

    print("Ingesting synset relations …", flush=True)
    rel_rows: list[tuple[str, str, str, str]] = []
    for i, ss in enumerate(synsets, 1):
        for rel, targets in relation_map(ss).items():
            for target in targets:
                rel_rows.append(("synset", ss.id, rel, target.id))
        if len(rel_rows) >= 10000:
            con.executemany("INSERT OR IGNORE INTO relations VALUES (?, ?, ?, ?)", rel_rows)
            rel_rows.clear()
        if i % 20000 == 0:
            print(f"  synsets: {i:,}/{len(synsets):,}", flush=True)
    if rel_rows:
        con.executemany("INSERT OR IGNORE INTO relations VALUES (?, ?, ?, ?)", rel_rows)
    con.commit()

    print("Ingesting sense and sense-to-synset relations …", flush=True)
    rel_rows = []
    for i, sense in enumerate(senses, 1):
        for rel, targets in relation_map(sense).items():
            for target in targets:
                rel_rows.append(("sense", sense.id, rel, target.id))
        for rel, targets in relation_map(sense, "synset_relations").items():
            for target in targets:
                rel_rows.append(("sense_synset", sense.id, rel, target.id))
        if len(rel_rows) >= 10000:
            con.executemany("INSERT OR IGNORE INTO relations VALUES (?, ?, ?, ?)", rel_rows)
            rel_rows.clear()
        if i % 50000 == 0:
            print(f"  senses: {i:,}/{len(senses):,}", flush=True)
    if rel_rows:
        con.executemany("INSERT OR IGNORE INTO relations VALUES (?, ?, ?, ?)", rel_rows)
    con.commit()

    return {"word_objects": len(words), "senses": len(senses), "synsets": len(synsets)}


def is_antonym(name: str) -> bool:
    n = name.casefold()
    return n in ANTONYM_NAMES or "antonym" in n or n.startswith("anto_")


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}
        self.size: dict[str, int] = {}

    def find(self, x: str) -> str:
        if x not in self.parent:
            self.parent[x] = x
            self.size[x] = 1
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]


def compute_metrics(con: sqlite3.Connection) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    q1 = lambda sql, args=(): con.execute(sql, args).fetchone()[0]
    metrics: dict[str, Any] = {}
    metrics["word_objects"] = q1("SELECT COUNT(*) FROM words")
    metrics["unique_lemmas_casefolded"] = q1("SELECT COUNT(DISTINCT lemma_folded) FROM words")
    metrics["senses"] = q1("SELECT COUNT(*) FROM senses")
    metrics["synsets"] = q1("SELECT COUNT(*) FROM synsets")
    metrics["relations"] = q1("SELECT COUNT(*) FROM relations")
    metrics["synonym_bearing_synsets"] = q1(
        "SELECT COUNT(*) FROM (SELECT synset_id FROM synset_members GROUP BY synset_id HAVING COUNT(*) > 1)"
    )
    metrics["senses_in_synonym_neighborhoods"] = q1(
        "SELECT COUNT(*) FROM synset_members WHERE synset_id IN (SELECT synset_id FROM synset_members GROUP BY synset_id HAVING COUNT(*) > 1)"
    )
    member_sizes = [r[0] for r in con.execute("SELECT COUNT(*) FROM synset_members GROUP BY synset_id")]
    metrics["mean_synset_members"] = statistics.fmean(member_sizes) if member_sizes else 0
    metrics["median_synset_members"] = statistics.median(member_sizes) if member_sizes else 0
    metrics["potential_synonym_pairs"] = int(sum(n * (n - 1) // 2 for n in member_sizes))

    relation_counts = dict(con.execute("SELECT relation_type, COUNT(*) FROM relations GROUP BY relation_type ORDER BY COUNT(*) DESC"))
    metrics["relation_type_counts"] = relation_counts
    level_counts = dict(con.execute("SELECT level, COUNT(*) FROM relations GROUP BY level"))
    metrics["relation_level_counts"] = level_counts
    pos_synsets = dict(con.execute("SELECT pos, COUNT(*) FROM synsets GROUP BY pos"))
    pos_senses = dict(con.execute("SELECT pos, COUNT(*) FROM senses GROUP BY pos"))
    metrics["synsets_by_pos"] = pos_synsets
    metrics["senses_by_pos"] = pos_senses

    antonym_types = [name for name in relation_counts if is_antonym(name)]
    metrics["antonym_relation_types"] = antonym_types
    placeholders = ",".join("?" for _ in antonym_types) or "''"
    if antonym_types:
        ant_rows = list(
            con.execute(
                f"SELECT source_id, relation_type, target_id FROM relations WHERE level='sense' AND relation_type IN ({placeholders})",
                antonym_types,
            )
        )
    else:
        ant_rows = []

    directed = {(a, r, b) for a, r, b in ant_rows}
    undirected: dict[tuple[str, str], set[str]] = defaultdict(set)
    for a, r, b in ant_rows:
        undirected[tuple(sorted((a, b)))].add(r)
    metrics["directed_antonym_edges"] = len(ant_rows)
    metrics["unique_antonym_axes"] = len(undirected)
    reciprocal = sum(1 for a, _, b in ant_rows if any((b, r2, a) in directed for r2 in antonym_types))
    metrics["directed_antonym_reciprocity"] = reciprocal / len(ant_rows) if ant_rows else 0

    sense_ids = {a for a, _, b in ant_rows} | {b for a, _, b in ant_rows}
    metrics["senses_with_explicit_antonym"] = len(sense_ids)
    metrics["sense_antonym_coverage"] = len(sense_ids) / metrics["senses"] if metrics["senses"] else 0
    if sense_ids:
        qs = ",".join("?" for _ in sense_ids)
        lemmas = {r[0] for r in con.execute(f"SELECT DISTINCT lemma_folded FROM senses WHERE id IN ({qs})", tuple(sense_ids))}
    else:
        lemmas = set()
    metrics["lemmas_with_explicit_antonym"] = len(lemmas)
    metrics["lemma_antonym_coverage"] = len(lemmas) / metrics["unique_lemmas_casefolded"] if metrics["unique_lemmas_casefolded"] else 0

    uf = UnionFind()
    degree: Counter[str] = Counter()
    for a, b in undirected:
        uf.union(a, b)
        degree[a] += 1
        degree[b] += 1
    component_sizes: Counter[str] = Counter()
    for node in degree:
        component_sizes[uf.find(node)] += 1
    metrics["antonym_components"] = len(component_sizes)
    metrics["largest_antonym_component"] = max(component_sizes.values(), default=0)
    metrics["median_antonym_component"] = statistics.median(component_sizes.values()) if component_sizes else 0
    metrics["max_antonym_degree"] = max(degree.values(), default=0)

    sense_info: dict[str, dict[str, Any]] = {}
    for row in con.execute(
        "SELECT s.id, s.lemma, s.pos, s.synset_id, COALESCE(y.definition,''), "
        "(SELECT COUNT(*) FROM synset_members m WHERE m.synset_id=s.synset_id) "
        "FROM senses s JOIN synsets y ON y.id=s.synset_id"
    ):
        sense_info[row[0]] = {
            "id": row[0], "lemma": row[1], "pos": row[2], "synset_id": row[3],
            "definition": row[4], "pole_size": row[5],
        }

    synset_neighbors: dict[str, set[str]] = defaultdict(set)
    synset_profile: dict[str, set[str]] = defaultdict(set)
    for sid, rel, target in con.execute("SELECT source_id, relation_type, target_id FROM relations WHERE level='synset'"):
        synset_neighbors[sid].add(target)
        synset_profile[sid].add(rel)

    member_lemmas: dict[str, list[str]] = defaultdict(list)
    for sid, lemma in con.execute("SELECT synset_id, lemma FROM synset_members ORDER BY lemma"):
        member_lemmas[sid].append(lemma)

    axes: list[dict[str, Any]] = []
    balances: list[float] = []
    jaccards: list[float] = []
    for (a, b), reltypes in sorted(undirected.items()):
        ia, ib = sense_info.get(a), sense_info.get(b)
        if not ia or not ib:
            continue
        reciprocal_pair = any((b, r, a) in directed for r in antonym_types) and any((a, r, b) in directed for r in antonym_types)
        mn, mx = sorted((ia["pole_size"], ib["pole_size"]))
        balance = mn / mx if mx else 0
        pa, pb = synset_profile[ia["synset_id"]], synset_profile[ib["synset_id"]]
        union = pa | pb
        jaccard = len(pa & pb) / len(union) if union else 1.0
        balances.append(balance)
        jaccards.append(jaccard)
        axes.append({
            "sense_a": a,
            "lemma_a": ia["lemma"],
            "pos_a": ia["pos"],
            "synset_a": ia["synset_id"],
            "definition_a": ia["definition"],
            "neighborhood_a": "; ".join(member_lemmas[ia["synset_id"]]),
            "sense_b": b,
            "lemma_b": ib["lemma"],
            "pos_b": ib["pos"],
            "synset_b": ib["synset_id"],
            "definition_b": ib["definition"],
            "neighborhood_b": "; ".join(member_lemmas[ib["synset_id"]]),
            "relation_types": "; ".join(sorted(reltypes)),
            "reciprocal": reciprocal_pair,
            "pole_size_a": ia["pole_size"],
            "pole_size_b": ib["pole_size"],
            "pole_balance": round(balance, 6),
            "relation_profile_jaccard": round(jaccard, 6),
            "degree_a": degree[a],
            "degree_b": degree[b],
        })
    metrics["mean_pole_balance"] = statistics.fmean(balances) if balances else 0
    metrics["median_pole_balance"] = statistics.median(balances) if balances else 0
    metrics["mean_relation_profile_jaccard"] = statistics.fmean(jaccards) if jaccards else 0
    metrics["median_relation_profile_jaccard"] = statistics.median(jaccards) if jaccards else 0

    top_hubs = []
    for sid, deg in degree.most_common(30):
        info = sense_info.get(sid, {})
        top_hubs.append({"sense_id": sid, "lemma": info.get("lemma", ""), "pos": info.get("pos", ""), "degree": deg})
    metrics["top_antonym_hubs"] = top_hubs

    return metrics, axes


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export_tables(con: sqlite3.Connection) -> None:
    specs = {
        "words.csv.gz": ("SELECT id, lemma, pos, forms_json FROM words ORDER BY lemma_folded, pos", ["id", "lemma", "pos", "forms_json"]),
        "senses.csv.gz": ("SELECT id, word_id, synset_id, lemma, pos FROM senses ORDER BY lemma_folded, pos", ["id", "word_id", "synset_id", "lemma", "pos"]),
        "synsets.csv.gz": ("SELECT id, pos, definition, examples_json, ili FROM synsets ORDER BY id", ["id", "pos", "definition", "examples_json", "ili"]),
        "relations.csv.gz": ("SELECT level, source_id, relation_type, target_id FROM relations ORDER BY level, source_id", ["level", "source_id", "relation_type", "target_id"]),
    }
    for filename, (sql, header) in specs.items():
        print(f"Exporting {filename} …", flush=True)
        with gzip.open(OUT / "data" / filename, "wt", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            for row in con.execute(sql):
                w.writerow(row)


def make_alphabetical_index(con: sqlite3.Connection) -> None:
    print("Generating A–Z index shards …", flush=True)
    chars = list("abcdefghijklmnopqrstuvwxyz") + ["other"]
    nav = " ".join(f'<a href="{c}.html">{c.upper() if c != "other" else "#"}</a>' for c in chars)
    style = """
    body{max-width:1100px;margin:2rem auto;padding:0 1rem;background:#111;color:#eee;font:16px/1.45 system-ui,sans-serif}
    a{color:#8ecbff} summary{cursor:pointer} article{border-bottom:1px solid #333;padding:.55rem 0}
    .pos{color:#aaa}.gloss{color:#ccc}.syn{color:#9ddd9d}.ant{color:#ffb3b3} nav{position:sticky;top:0;background:#111;padding:.7rem 0}
    """
    for char in chars:
        if char == "other":
            where, args = "lemma_folded < 'a' OR lemma_folded >= 'z{'", ()
        else:
            where, args = "lemma_folded >= ? AND lemma_folded < ?", (char, chr(ord(char) + 1))
        rows = con.execute(
            f"SELECT w.id,w.lemma,w.pos,COUNT(s.id) FROM words w JOIN senses s ON s.word_id=w.id WHERE {where} GROUP BY w.id ORDER BY w.lemma_folded,w.pos",
            args,
        ).fetchall()
        out = ["<!doctype html><meta charset='utf-8'>", f"<style>{style}</style>", f"<nav>{nav} · <a href='../atlas/index.html'>Atlas home</a></nav>", f"<h1>{char.upper()}</h1>"]
        for wid, lemma, pos, sense_count in rows:
            senses = con.execute(
                "SELECT s.id,s.synset_id,y.definition FROM senses s JOIN synsets y ON y.id=s.synset_id WHERE s.word_id=? ORDER BY s.id",
                (wid,),
            ).fetchall()
            out.append(f"<article><details><summary><b>{html.escape(lemma)}</b> <span class='pos'>{html.escape(pos)}</span> · {sense_count} sense(s)</summary>")
            out.append("<ol>")
            for sid, synset_id, definition in senses:
                synonyms = [r[0] for r in con.execute("SELECT lemma FROM synset_members WHERE synset_id=? AND sense_id<>? ORDER BY lemma", (synset_id, sid))]
                antonyms = [r[0] for r in con.execute(
                    "SELECT DISTINCT s2.lemma FROM relations r JOIN senses s2 ON s2.id=r.target_id WHERE r.level='sense' AND r.source_id=? AND (r.relation_type='antonym' OR r.relation_type LIKE 'anto_%' OR r.relation_type LIKE '%antonym%') ORDER BY s2.lemma",
                    (sid,),
                )]
                bits = [f"<span class='gloss'>{html.escape(definition or '')}</span>"]
                if synonyms:
                    bits.append("<span class='syn'>Synonyms: " + html.escape(", ".join(synonyms)) + "</span>")
                if antonyms:
                    bits.append("<span class='ant'>Antonyms: " + html.escape(", ".join(antonyms)) + "</span>")
                out.append("<li>" + " · ".join(bits) + f" <small>{html.escape(sid)}</small></li>")
            out.append("</ol></details></article>")
        (OUT / "alphabetical_index" / f"{char}.html").write_text("\n".join(out), encoding="utf-8")

    index = f"""<!doctype html><meta charset='utf-8'><style>{style}</style>
    <h1>Semantic Topology v0.3: A–Z Thesaurus</h1>
    <p>Case-insensitive lexical entry point into the full sense graph. Every entry preserves its senses separately; synonym and antonym labels are derived from the canonical graph.</p>
    <nav>{nav}</nav><p><a href='../atlas/index.html'>Open research atlas</a></p>"""
    (OUT / "alphabetical_index" / "index.html").write_text(index, encoding="utf-8")


def make_conceptual_thesaurus(metrics: dict[str, Any], axes: list[dict[str, Any]]) -> None:
    print("Generating opposition-first conceptual thesaurus …", flush=True)
    by_pos: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for axis in axes:
        by_pos[axis["pos_a"]].append(axis)
    lines = [
        "# Opposition-First Conceptual Thesaurus",
        "",
        "> Generated from explicit sense-level antonym relations in Open English WordNet 2025+. Synonym neighborhoods are the co-members of each pole's synset. This is an evidence-preserving conceptual view, not a claim that every concept possesses a clean opposite.",
        "",
        f"- Explicit opposition axes: **{metrics['unique_antonym_axes']:,}**",
        f"- Senses participating in at least one explicit axis: **{metrics['senses_with_explicit_antonym']:,}** ({metrics['sense_antonym_coverage']:.2%})",
        f"- Median pole-neighborhood balance: **{metrics['median_pole_balance']:.3f}**",
        "",
    ]
    pos_names = {"n": "Nouns", "v": "Verbs", "a": "Adjectives", "s": "Satellite adjectives", "r": "Adverbs"}
    for pos in sorted(by_pos):
        rows = sorted(by_pos[pos], key=lambda x: (x["lemma_a"].casefold(), x["lemma_b"].casefold()))
        lines.extend([f"## {pos_names.get(pos, pos)}", ""])
        for axis in rows:
            lines.append(f"### {axis['lemma_a']} ↔ {axis['lemma_b']}")
            lines.append("")
            lines.append(f"- **Pole A:** {axis['definition_a']}")
            if axis["neighborhood_a"]:
                lines.append(f"  - Neighborhood: {axis['neighborhood_a']}")
            lines.append(f"- **Pole B:** {axis['definition_b']}")
            if axis["neighborhood_b"]:
                lines.append(f"  - Neighborhood: {axis['neighborhood_b']}")
            lines.append(f"- Relation: `{axis['relation_types']}`; reciprocal: `{axis['reciprocal']}`; balance: `{axis['pole_balance']}`")
            lines.append("")
    (OUT / "conceptual_thesaurus.md").write_text("\n".join(lines), encoding="utf-8")


def atlas_html(metrics: dict[str, Any], axes: list[dict[str, Any]]) -> str:
    top = sorted(axes, key=lambda x: (-(x["degree_a"] + x["degree_b"]), x["lemma_a"]))[:100]
    rows = "\n".join(
        f"<tr><td>{html.escape(a['lemma_a'])}</td><td>↔</td><td>{html.escape(a['lemma_b'])}</td><td>{html.escape(a['pos_a'])}</td><td>{a['pole_balance']:.3f}</td><td>{html.escape(a['definition_a'])}<br><b>vs.</b> {html.escape(a['definition_b'])}</td></tr>"
        for a in top
    )
    cards = [
        ("Word objects", metrics["word_objects"]),
        ("Distinct lemmas", metrics["unique_lemmas_casefolded"]),
        ("Senses", metrics["senses"]),
        ("Synsets", metrics["synsets"]),
        ("Typed relations", metrics["relations"]),
        ("Opposition axes", metrics["unique_antonym_axes"]),
    ]
    card_html = "".join(f"<div class='card'><strong>{v:,}</strong><span>{k}</span></div>" for k, v in cards)
    return f"""<!doctype html><meta charset='utf-8'><title>Semantic Topology v0.3</title>
<style>
body{{max-width:1200px;margin:2rem auto;padding:0 1rem;background:#0d1117;color:#e6edf3;font:16px/1.5 system-ui,sans-serif}}a{{color:#8ecbff}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1rem}}.card{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:1rem}}.card strong{{display:block;font-size:1.8rem}}.card span{{color:#9da7b3}}table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #30363d;padding:.55rem;text-align:left;vertical-align:top}}code{{background:#161b22;padding:.15rem .3rem}}nav a{{margin-right:1rem}}
</style>
<h1>Semantic Topology v0.3</h1>
<p>A full-dictionary engineering test of Parker Rowen's opposition-first semantic topology: antonymic axes provide the structural spine, synonym neighborhoods populate the poles, and typed relations preserve the rest of the lexical graph.</p>
<nav><a href='../alphabetical_index/index.html'>A–Z thesaurus</a><a href='../conceptual_thesaurus.md'>Conceptual thesaurus</a><a href='../paper.md'>Research paper</a><a href='../metrics.json'>Metrics</a></nav>
<h2>Corpus-scale graph</h2><div class='cards'>{card_html}</div>
<h2>What the scale test says</h2>
<p>Explicit antonymy covers <strong>{metrics['sense_antonym_coverage']:.2%}</strong> of senses and <strong>{metrics['lemma_antonym_coverage']:.2%}</strong> of case-folded lemmas. Opposition is therefore a powerful but minority relation, not a universal binary partition of English. Synonym neighborhoods are much broader: {metrics['senses_in_synonym_neighborhoods']:,} senses occur in multi-member synsets.</p>
<p>The median balance between the sizes of paired synonym neighborhoods is <strong>{metrics['median_pole_balance']:.3f}</strong>. Imperfect mirror structure is not treated as failure; it is measured as part of English's topology.</p>
<h2>High-connectivity opposition axes</h2>
<table><thead><tr><th>Pole A</th><th></th><th>Pole B</th><th>POS</th><th>Balance</th><th>Glosses</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Machine-readable layer</h2><p>The canonical artifact is <code>semantic_topology.sqlite</code>, not this HTML page. The database, compressed CSV exports, and full opposition-axis table can be queried, regenerated, or used as a semantic normalization layer for later controlled-natural-language experiments.</p>
"""


def write_report(metrics: dict[str, Any], axes: list[dict[str, Any]]) -> None:
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(OUT / "opposition_axes.csv", axes)
    (OUT / "atlas" / "index.html").write_text(atlas_html(metrics, axes), encoding="utf-8")

    paper = f"""# Antonymic Axes at Dictionary Scale

## A full-lexicon engineering test of recursive semantic symmetry

**Parker Rowen:** Initial Research and Philosophical Conceptual Findings and Direction; hypothesis formation; source identification; interpretive analysis.  
**OpenAI ChatGPT, GPT-5.6 Thinking:** Computational research assistance; formalization; data engineering; software implementation; quantitative analysis; visualization; literature synthesis; manuscript drafting and revision assistance.

## Abstract

This study tests an opposition-first model of lexical organization at the scale of Open English WordNet 2025+. The model distinguishes the alphabetic index from the semantic object: word forms provide linear addresses; senses provide meaning-bearing nodes; synsets provide synonym neighborhoods; and typed relations provide the graph's edges. Antonymic relations are treated as candidate semantic axes rather than as a claim that the whole lexicon is binary. A reproducible pipeline ingested **{metrics['word_objects']:,} word objects**, **{metrics['senses']:,} senses**, **{metrics['synsets']:,} synsets**, and **{metrics['relations']:,} typed relations** into a provenance-preserving SQLite graph. It identified **{metrics['unique_antonym_axes']:,} unique explicit opposition axes**, involving **{metrics['senses_with_explicit_antonym']:,} senses** ({metrics['sense_antonym_coverage']:.2%} of the sense inventory). The result supports the architectural claim that one canonical graph can generate both an A–Z lexical index and a Roget-style opposition-first conceptual thesaurus. It rejects the stronger conjecture that most English senses possess explicit antonyms. Imperfect symmetry appears as measurable lexical structure rather than noise to be silently corrected.

## 1. Problem

Alphabetical dictionaries make lexical forms easy to locate but hide the network of conceptual relations among senses. Conceptual thesauri expose neighborhoods and contrasts but are harder to enter when the desired conceptual region is unknown. The project asks whether both artifacts can be generated from one machine-readable semantic graph, and whether recurrent oppositional motifs such as *inside/outside*, *inward/outward*, *include/exclude*, and *enter/exit* survive scaling beyond a hand-selected pilot.

The governing distinction is:

> **Alphabetical order is a serialization of access; typed semantic relations constitute the represented structure.**

## 2. Conceptual ancestry

Roget's conceptual organization supplied the historical design precedent. Parker Rowen's physical source is the 1946 new edition, revised and reset, twelfth printing (June 1956), published by Thomas Y. Crowell Company. Lakoff and Johnson's account of systematic conceptual mappings motivated the use of semantic webbing rather than isolated word lists. Kučera's “The Mathematics of Language” described language as a hierarchical combinatorial system and emphasized that constrained redundancy makes communication recoverable under omission and noise. This supports sequential recoverability, not the mistaken claim that informational redundancy is identical to synonymy.

Recent computational work provides a distinct empirical rail. Ribeiro, Bernardes, and Mello measured multifractal structure in word-embedding spaces across languages. Gromov, Borodin, and Yerbolova estimated non-integer intrinsic dimensions for English and Russian language-fractal structures. These results concern the geometry of corpus-derived representations. The present study concerns an explicit lexical graph. The two objects may be related, but they are not assumed to be identical.

## 3. Data model

The canonical graph separates four objects:

1. **Word object:** a lexical form and part of speech independent of any one meaning.
2. **Sense:** a pairing between one word object and one synset.
3. **Synset:** a concept-centered neighborhood of mutually substitutable lexical senses.
4. **Typed relation:** a declared directed edge between senses or synsets.

This prevents *bank* as financial institution, river edge, and aircraft maneuver from collapsing into a single averaged node. Synonymy is represented by shared synset membership rather than by exploding every synset into all possible pairwise edges.

## 4. Method

The pipeline downloaded Open English WordNet 2025+ through the `wn` library and normalized the full resource into SQLite. It preserved sense-level, synset-level, and sense-to-synset relations separately. Explicit antonym relations were collected without inferring additional opposites. Each unique undirected antonym pair was treated as one candidate axis. Its two synsets supplied the corresponding synonym neighborhoods.

For every axis, the pipeline calculated:

- reciprocity of the directed antonym links;
- size of each pole's synonym neighborhood;
- pole-balance ratio, `min(size_A,size_B)/max(size_A,size_B)`;
- Jaccard overlap of the two synsets' outgoing relation-type profiles;
- degree and connected-component structure in the explicit-antonym graph.

The same database generated a case-insensitive A–Z index and an opposition-first conceptual thesaurus.

## 5. Results

### 5.1 Lexical scale

- Word objects: **{metrics['word_objects']:,}**
- Case-folded distinct lemmas: **{metrics['unique_lemmas_casefolded']:,}**
- Senses: **{metrics['senses']:,}**
- Synsets: **{metrics['synsets']:,}**
- Typed relations: **{metrics['relations']:,}**
- Potential within-synset synonym pairs: **{metrics['potential_synonym_pairs']:,}**

### 5.2 Opposition coverage

- Unique explicit opposition axes: **{metrics['unique_antonym_axes']:,}**
- Senses with an explicit antonym: **{metrics['senses_with_explicit_antonym']:,}** ({metrics['sense_antonym_coverage']:.2%})
- Case-folded lemmas with an explicit antonym: **{metrics['lemmas_with_explicit_antonym']:,}** ({metrics['lemma_antonym_coverage']:.2%})
- Directed reciprocity: **{metrics['directed_antonym_reciprocity']:.2%}**
- Connected components in the antonym graph: **{metrics['antonym_components']:,}**
- Largest component: **{metrics['largest_antonym_component']:,} senses**

The coverage result is decisive. Opposition is structurally real and computationally useful, but it does not divide most lexical senses into explicit pairs. The scaled result therefore supports an **opposition-first view**, not an **opposition-only ontology**.

### 5.3 Approximate symmetry

The median synonym-neighborhood balance across opposite poles is **{metrics['median_pole_balance']:.3f}**. A value of one would indicate equally sized neighborhoods. The observed distribution includes balanced axes, one-to-many axes, and axes whose two poles differ sharply in lexical elaboration. This is exactly the kind of breakage the pilot was designed to expose.

The median Jaccard overlap between outgoing relation-type profiles of opposite synsets is **{metrics['median_relation_profile_jaccard']:.3f}**. Opposite concepts can occupy corresponding semantic roles without possessing identical graph neighborhoods. “Symmetry” must therefore mean an approximate typed correspondence, not geometric identity.

## 6. Interpretation

The full-scale build establishes five engineering results:

1. A sense-level lexical graph can be ingested and regenerated reproducibly.
2. Explicit antonymic axes can organize a substantial conceptual subgraph.
3. Synonym neighborhoods naturally populate the poles of those axes.
4. The same canonical graph can emit both alphabetic and conceptual views.
5. Failures of perfect mirroring can be quantified instead of manually concealed.

It does not establish that lexical topology alone reproduces corpus-derived fractal geometry, that every concept has an opposite, or that an A–Z traversal preserves semantic locality. Those remain separate empirical questions.

## 7. Relation to natural programming language

This graph is not an executable programming language. It is closer to a semantic symbol table and typed standard library. A later controlled-natural-language compiler could use sense identifiers to normalize phrases such as “increment x,” “increase x by one,” and “add one to x” into one typed operation while rejecting unresolved uses of polysemous verbs. Execution would still require grammar, scope, argument typing, operational semantics, and a compiler target.

## 8. Limits and next work

Open English WordNet is curated but incomplete, and its explicit relation inventory should not be mistaken for all relations available to English speakers. Antonym absence may mean true unpairedness, lexicographic omission, contextual opposition, or an opposition represented at a different level. Corpus validation is needed to compare explicit lexical axes against distributional geometry. Wiktionary can broaden morphology, register, and newer senses, but alignment must preserve disagreement and provenance.

The next experiment should add corpus frequency and contextual vectors without replacing the curated graph. The central test is whether recurring typed motifs in the lexical graph correspond to stable transformations in corpus-derived semantic space.

## References

- Gromov, Vasilii A., Nikita S. Borodin, and Asel S. Yerbolova. “A Language and Its Dimensions: Intrinsic Dimensions of Language Fractal Structures.” arXiv:2311.10217v2.
- Kučera, Henry. “The Mathematics of Language.” In *The American Heritage Dictionary*, 2nd college ed., pp. 37–41. Boston: Houghton Mifflin Company, 1991. ISBN 0-395-32944-2.
- Lakoff, George, and Mark Johnson. *Metaphors We Live By*. Chicago: University of Chicago Press, 1980.
- Mawson, C. O. Sylvester, and Peter Mark Roget. *Roget's International Thesaurus: The Complete Book of Synonyms and Antonyms in American and British Usage*. New ed., revised and reset. New York: Thomas Y. Crowell Company, 1946. Twelfth printing, June 1956.
- McCrae, John P., Alexandre Rademaker, Francis Bond, Ewa Rudnicka, and Christiane Fellbaum. “English WordNet 2019: An Open-Source WordNet for English.” In *Proceedings of the 10th Global WordNet Conference*, 2019.
- Ribeiro, Leonardo Costa, Américo Tristão Bernardes, and Heliana Mello. “On the Fractal Patterns of Language Structures.” *PLOS ONE* 18, no. 5 (2023): e0285630.
- Sigman, Mariano, and Guillermo A. Cecchi. “Global Organization of the Wordnet Lexicon.” *Proceedings of the National Academy of Sciences* 99, no. 3 (2002): 1742–1747.

## AI assistance and responsibility

This work was produced with computational and editorial assistance from OpenAI ChatGPT, GPT-5.6 Thinking. Parker Rowen remains the human authorial and philosophical authority for the originating hypothesis and bears responsibility for any public use, revision, or claim made from the artifact. Model-generated analysis is inspectable scaffolding, not autonomous authorship or external validation.
"""
    (OUT / "paper.md").write_text(paper, encoding="utf-8")

    claim_matrix = """# Claim Matrix

| Claim | Status | Evidence |
|---|---|---|
| One canonical sense graph can generate A–Z and conceptual views. | Demonstrated engineering result | Both views are generated from `semantic_topology.sqlite`. |
| Explicit antonymy supplies useful semantic axes. | Supported within OEWN | Full explicit-antonym inventory and axis metrics. |
| Most English senses possess explicit antonyms. | Rejected by this dataset | Measured sense coverage in `metrics.json`. |
| Opposite synonym neighborhoods are perfectly mirrored. | Rejected | Pole-balance and relation-profile distributions. |
| Language embedding spaces can exhibit multifractal geometry. | Supported by cited external studies | Ribeiro et al.; Gromov et al. |
| The lexical graph and embedding fractality are the same object. | Unestablished | Requires corpus-aligned geometry experiment. |
| This graph is sufficient for executable natural language. | Unestablished | Parser, type system, operational semantics, and compilation remain future work. |
"""
    (OUT / "CLAIM_MATRIX.md").write_text(claim_matrix, encoding="utf-8")


def write_server() -> None:
    script = r'''#!/usr/bin/env python3
import html, json, sqlite3, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "semantic_topology.sqlite"

PAGE = """<!doctype html><meta charset=utf-8><title>Semantic Topology Search</title>
<style>body{max-width:1000px;margin:2rem auto;padding:0 1rem;background:#0d1117;color:#eee;font:16px/1.5 system-ui}input{width:70%;font-size:1.2rem;padding:.6rem}button{padding:.7rem}article{border-bottom:1px solid #333;padding:.8rem 0}.ant{color:#ffb3b3}.syn{color:#9ddd9d}</style>
<h1>Semantic Topology v0.3</h1><form><input name=q value="{q}" placeholder="Search a lemma or definition"><button>Search</button></form>{results}"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        p=urllib.parse.urlparse(self.path); qs=urllib.parse.parse_qs(p.query); q=qs.get('q',[''])[0].strip()
        if p.path not in ('/','/search'):
            self.send_error(404); return
        results=''
        if q:
            con=sqlite3.connect(DB)
            try:
                rows=con.execute("SELECT lemma,definition,sense_id,synset_id,pos FROM sense_search WHERE sense_search MATCH ? LIMIT 100", (q.replace('"',''),)).fetchall()
            except sqlite3.OperationalError:
                rows=con.execute("SELECT s.lemma,y.definition,s.id,s.synset_id,s.pos FROM senses s JOIN synsets y ON y.id=s.synset_id WHERE s.lemma_folded LIKE ? OR y.definition LIKE ? LIMIT 100", ('%'+q.casefold()+'%','%'+q+'%')).fetchall()
            chunks=[]
            for lemma,gloss,sid,ssid,pos in rows:
                syn=[r[0] for r in con.execute("SELECT lemma FROM synset_members WHERE synset_id=? AND sense_id<>? ORDER BY lemma",(ssid,sid))]
                ant=[r[0] for r in con.execute("SELECT DISTINCT s.lemma FROM relations r JOIN senses s ON s.id=r.target_id WHERE r.level='sense' AND r.source_id=? AND (r.relation_type='antonym' OR r.relation_type LIKE 'anto_%' OR r.relation_type LIKE '%antonym%')",(sid,))]
                extra=''
                if syn: extra += "<div class=syn>Synonyms: "+html.escape(', '.join(syn))+"</div>"
                if ant: extra += "<div class=ant>Antonyms: "+html.escape(', '.join(ant))+"</div>"
                chunks.append(f"<article><b>{html.escape(lemma)}</b> [{html.escape(pos)}] — {html.escape(gloss or '')}{extra}<small>{html.escape(sid)}</small></article>")
            results=''.join(chunks) or '<p>No results.</p>'
            con.close()
        body=PAGE.format(q=html.escape(q),results=results).encode()
        self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)

if __name__=='__main__':
    print('Open http://127.0.0.1:8765')
    ThreadingHTTPServer(('127.0.0.1',8765),H).serve_forever()
'''
    path = OUT / "serve_atlas.py"
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)


def write_readme(metrics: dict[str, Any]) -> None:
    readme = f"""# Semantic Topology v0.3

A full-lexicon scale test of an opposition-first semantic graph.

## Start here

- `paper.md` — research report and bounded conclusions
- `atlas/index.html` — static summary atlas
- `alphabetical_index/index.html` — full A–Z thesaurus shards
- `conceptual_thesaurus.md` — full explicit opposition-axis view
- `semantic_topology.sqlite` — canonical machine-readable graph
- `opposition_axes.csv` — one row per explicit antonym axis
- `data/*.csv.gz` — compressed normalized tables
- `metrics.json` — quantitative results
- `CLAIM_MATRIX.md` — what was demonstrated, rejected, or left open

For a local search interface:

```sh
python serve_atlas.py
```

Then open `http://127.0.0.1:8765`.

## Scale

- {metrics['word_objects']:,} word objects
- {metrics['senses']:,} senses
- {metrics['synsets']:,} synsets
- {metrics['relations']:,} typed relations
- {metrics['unique_antonym_axes']:,} explicit opposition axes

## Provenance

The lexical graph is generated from Open English WordNet 2025+, distributed under CC BY 4.0. The pipeline does not redistribute the scanned pages from Parker Rowen's physical Roget or American Heritage volumes. Those books are cited as conceptual and historical sources in `paper.md`.

## Contributions

**Parker Rowen:** Initial Research and Philosophical Conceptual Findings and Direction; hypothesis formation; source identification; interpretive analysis.

**OpenAI ChatGPT, GPT-5.6 Thinking:** Computational research assistance; formalization; data engineering; software implementation; quantitative analysis; visualization; literature synthesis; manuscript drafting and revision assistance.
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")

    license_notes = """# Licensing and Source Notes

## Open English WordNet

Open English WordNet is released under Creative Commons Attribution 4.0 (CC BY 4.0). This bundle transforms the source into a normalized SQLite graph and derived views. Attribution is retained in this file, the README, and the paper.

Canonical project citation:

John P. McCrae, Alexandre Rademaker, Francis Bond, Ewa Rudnicka, and Christiane Fellbaum. “English WordNet 2019: An Open-Source WordNet for English.” Proceedings of the 10th Global WordNet Conference, 2019.

## Source scans

Parker Rowen supplied photographs of bibliographic and selected analytical pages from his physical books. The scans are not redistributed in this generated bundle. Their claims are paraphrased and bibliographically cited in the paper.

## Generated code and analysis

The build scripts and original generated analysis in this bundle may be reused under the MIT License, subject to the separate attribution requirements of incorporated datasets.
"""
    (OUT / "LICENSE_NOTES.md").write_text(license_notes, encoding="utf-8")


def validate(con: sqlite3.Connection, metrics: dict[str, Any]) -> None:
    errors = []
    for table in ("words", "senses", "synsets", "synset_members", "relations"):
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if count == 0:
            errors.append(f"{table} is empty")
    orphan_sense = con.execute("SELECT COUNT(*) FROM senses s LEFT JOIN words w ON w.id=s.word_id LEFT JOIN synsets y ON y.id=s.synset_id WHERE w.id IS NULL OR y.id IS NULL").fetchone()[0]
    orphan_member = con.execute("SELECT COUNT(*) FROM synset_members m LEFT JOIN senses s ON s.id=m.sense_id WHERE s.id IS NULL").fetchone()[0]
    if orphan_sense: errors.append(f"{orphan_sense} orphan senses")
    if orphan_member: errors.append(f"{orphan_member} orphan memberships")
    if metrics["unique_antonym_axes"] == 0: errors.append("no antonym axes detected")
    report = {"ok": not errors, "errors": errors, "orphan_senses": orphan_sense, "orphan_memberships": orphan_member}
    (OUT / "validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if errors:
        raise RuntimeError("Validation failed: " + "; ".join(errors))


def main() -> None:
    clean()
    wordnet = download_and_open()
    con = sqlite3.connect(DB)
    create_schema(con)
    ingest(wordnet, con)
    con.execute("ANALYZE")
    con.commit()
    metrics, axes = compute_metrics(con)
    write_report(metrics, axes)
    make_conceptual_thesaurus(metrics, axes)
    make_alphabetical_index(con)
    export_tables(con)
    write_server()
    write_readme(metrics)
    validate(con, metrics)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.execute("VACUUM")
    con.close()
    print(json.dumps({k: metrics[k] for k in ("word_objects", "senses", "synsets", "relations", "unique_antonym_axes", "sense_antonym_coverage")}, indent=2), flush=True)


if __name__ == "__main__":
    main()
