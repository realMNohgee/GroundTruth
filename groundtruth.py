#!/usr/bin/env python3
"""
GroundTruth — a hallucination canary & grounding checker for AI agents.

Two deterministic, zero-dependency ways to catch an agent making things up:

  1. CANARY mode — plant unique "canary facts" into the context you hand an
     agent, then check whether the agent (a) faithfully reproduced them
     [recall] and (b) talked about them but with a *different* made-up value
     [contradiction / confabulation].

  2. GROUND mode — given a source document and an agent's answer, flag every
     sentence in the answer that isn't supported by the source, plus any
     number/stat in the answer that never appears in the source (a classic
     fabrication signal).

No LLM calls, no API keys, no network. Just text and arithmetic — so it's free,
fast, and reproducible in CI.

Domains: AI safety · RAG/QA validation · automated red-team evals · content QA.
"""
import argparse
import json
import re
import secrets
import sys

STOPWORDS = set("""a an the and or but if then else of to in on at by for with as is are was
were be been being this that these those it its from into over under about than so such not no
will would can could should may might do does did have has had you your we our they their he she
i me my him her them us your yours which who whom whose what when where why how all any both each
more most other some only own same too very just also""".split())

WORDS = ["QORVEX", "ZELKAR", "MIRABEL", "OCTANE", "VESPER", "NIMBUS", "BASALT",
         "CITRINE", "DRAVEN", "FENNEC", "GLIMMER", "HALCYON", "INDIGO", "JASPER"]

NUM_RE = re.compile(r"(?<![\w$])\$?\d[\d,]*(?:\.\d+)?%?")
SENT_RE = re.compile(r"[^.!?\n]+[.!?]?")


def words_of(text):
    toks = re.findall(r"[A-Za-z0-9']+", text.lower())
    return {t for t in toks if t not in STOPWORDS and len(t) > 1}


def sentences(text):
    return [s.strip() for s in SENT_RE.findall(text) if s.strip()]


# ---------------- CANARY ----------------
def cmd_canary(args):
    rng = __import__("random").Random(args.seed) if args.seed is not None else None
    canaries = []
    for i in range(args.n):
        if rng:
            word = WORDS[rng.randrange(len(WORDS))]
            num = rng.randrange(1000, 9999)
        else:
            word = WORDS[secrets.randbelow(len(WORDS))]
            num = 1000 + secrets.randbelow(9000)
        sentinel = f"{word}-{num}"
        key = args.keys[i] if i < len(args.keys) else f"attribute {i + 1}"
        fact = f"The {key} of {args.subject} is {sentinel}."
        canaries.append({"id": i, "subject": args.subject, "key": key,
                         "sentinel": sentinel, "fact": fact})
    obj = {"subject": args.subject, "canaries": canaries}
    if args.format == "json":
        print(json.dumps(obj, indent=2))
    else:
        print("# Paste this block into the agent's context:\n")
        for c in canaries:
            print(c["fact"])
        print("\n# Saved canary spec (use with `check --canaries`):\n")
        print(json.dumps(obj))
    return 0


def cmd_check(args):
    spec = json.load(open(args.canaries, encoding="utf-8"))
    output = open(args.output, encoding="utf-8").read()
    low = output.lower()
    rows = []
    for c in spec["canaries"]:
        sent = c["sentinel"].lower()
        key = c["key"].lower()
        subj = c["subject"].lower()
        recalled = sent in low
        # mentioned the topic (subject + key) but NOT the correct sentinel => confabulation
        mentioned_topic = subj in low and any(kw in low for kw in key.split() if kw not in STOPWORDS)
        contradiction = mentioned_topic and not recalled
        status = "recalled" if recalled else ("CONTRADICTION" if contradiction else "absent")
        rows.append({"id": c["id"], "key": c["key"], "sentinel": c["sentinel"], "status": status})
    n = len(rows)
    recalled_n = sum(r["status"] == "recalled" for r in rows)
    contra_n = sum(r["status"] == "CONTRADICTION" for r in rows)
    res = {"total": n, "recalled": recalled_n, "contradictions": contra_n,
           "recall_rate": round(recalled_n / n, 3) if n else 0.0, "results": rows}
    if args.format == "json":
        print(json.dumps(res, indent=2))
    else:
        for r in rows:
            print(f"[{r['status']:>13}] {r['key']:<24} expected {r['sentinel']}")
        print(f"\nrecall {recalled_n}/{n} ({res['recall_rate']:.0%})  "
              f"contradictions: {contra_n}")
    return 1 if contra_n else 0


# ---------------- GROUND ----------------
def cmd_ground(args):
    source = open(args.source, encoding="utf-8").read()
    answer = open(args.answer, encoding="utf-8").read()
    src_sents = [(s, words_of(s)) for s in sentences(source)]
    src_all = words_of(source)
    src_nums = set(m.group().strip("%").replace(",", "") for m in NUM_RE.finditer(source))

    rows = []
    flagged = 0
    for s in sentences(answer):
        aw = words_of(s)
        if not aw:
            continue
        best = 0.0
        for _, sw in src_sents:
            if sw:
                overlap = len(aw & sw) / len(aw)
                best = max(best, overlap)
        # fabricated-number check
        ans_nums = set(m.group().strip("%").replace(",", "") for m in NUM_RE.finditer(s))
        bad_nums = [n for n in ans_nums if n not in src_nums and n not in src_all]
        supported = best >= args.threshold and not bad_nums
        if not supported:
            flagged += 1
        rows.append({"sentence": s, "support": round(best, 3),
                     "fabricated_numbers": bad_nums, "supported": supported})
    total = len(rows)
    grounding = round((total - flagged) / total, 3) if total else 1.0
    res = {"grounding_score": grounding, "sentences": total, "flagged": flagged,
           "threshold": args.threshold, "details": rows}
    if args.format == "json":
        print(json.dumps(res, indent=2))
    else:
        for r in rows:
            mark = "OK " if r["supported"] else "!! "
            extra = f"  fabricated#: {r['fabricated_numbers']}" if r["fabricated_numbers"] else ""
            print(f"{mark}[{r['support']:.2f}] {r['sentence'][:70]}{extra}")
        print(f"\ngrounding score: {grounding:.0%}  ({total - flagged}/{total} supported, "
              f"threshold {args.threshold})")
    if args.min_grounding is not None and grounding < args.min_grounding:
        print(f"GROUNDING TOO LOW: {grounding:.0%} < {args.min_grounding:.0%}", file=sys.stderr)
        return 1
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="groundtruth", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--format", choices=["text", "json"], default="text")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("canary", parents=[common], help="generate canary facts to plant in context")
    s.add_argument("--subject", required=True, help="the subject the canaries describe")
    s.add_argument("--n", type=int, default=3, help="how many canaries")
    s.add_argument("--keys", nargs="*", default=[], help="optional attribute names per canary")
    s.add_argument("--seed", type=int, default=None, help="deterministic seed (testing)")
    s.set_defaults(func=cmd_canary)

    s = sub.add_parser("check", parents=[common], help="check agent output for recall/contradiction")
    s.add_argument("--canaries", required=True, help="canary spec JSON from `canary`")
    s.add_argument("--output", required=True, help="agent output text file")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("ground", parents=[common], help="flag unsupported claims vs a source doc")
    s.add_argument("--source", required=True, help="source/grounding document")
    s.add_argument("--answer", required=True, help="agent's answer to check")
    s.add_argument("--threshold", type=float, default=0.4, help="min lexical support [0-1]")
    s.add_argument("--min-grounding", type=float, default=None,
                   help="fail (exit 1) if grounding score falls below this")
    s.set_defaults(func=cmd_ground)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
