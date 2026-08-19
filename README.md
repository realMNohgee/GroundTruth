# GroundTruth 🎯
![CI](https://github.com/realMNohgee/GroundTruth/actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg) ![License](https://img.shields.io/badge/license-MIT-blue.svg)

**A hallucination canary & grounding checker for AI agents.** Zero dependencies, pure Python stdlib. No LLM calls, no API keys, no network — just text and arithmetic, so it's free, fast, and reproducible in CI.

Two deterministic ways to catch an agent making things up:

1. **Canary mode** — plant unique "canary facts" into the context you hand an agent, then check whether it (a) faithfully reproduced them [**recall**] and (b) talked about them but with a *different, made-up* value [**contradiction / confabulation**].
2. **Ground mode** — given a source document and an agent's answer, flag every answer sentence that isn't supported by the source, plus any number/stat in the answer that never appears in the source (a classic fabrication tell).

> Part of the **Trust & Reliability Layer for Agentic AI** — provenance, economics, truth, and interop tools for people building on agentic models.

## One tool, many domains

| Domain | What GroundTruth does for you |
|---|---|
| 🛡️ **AI safety** | Detect fabricated facts and confabulated values deterministically. |
| 📚 **RAG / QA validation** | Check that answers are actually grounded in retrieved sources. |
| 🧪 **Red-team evals** | Plant canaries to measure recall and catch invented details at scale. |
| ✅ **Content QA / CI** | Gate on a minimum grounding score; fail the build on hallucination. |

## Install

```bash
git clone git@github.com:realMNohgee/GroundTruth.git
cd groundtruth
python3 groundtruth.py --help        # no pip, no venv
```

## Canary mode

```bash
# 1. Generate canaries and plant the facts in your agent's context
python3 groundtruth.py canary --subject "Project Zephyr" --n 3 \
    --keys "launch date" "budget" "lead engineer" --format json > canaries.json

# 2. After the agent answers, check its output
python3 groundtruth.py check --canaries canaries.json --output agent_output.txt
```

```
[     recalled] launch date              expected GLIMMER-2824
[CONTRADICTION] budget                   expected QORVEX-5506
[       absent] lead engineer            expected OCTANE-4657

recall 1/3 (33%)  contradictions: 1
```

`recalled` = the agent reproduced the planted value. `CONTRADICTION` = it discussed the topic but with a value that *isn't* the one you planted (a hallucination signal). `check` exits non-zero when any contradiction is found.

## Ground mode

```bash
python3 groundtruth.py ground --source source.txt --answer answer.txt --min-grounding 0.9
```

```
OK [0.71] The Eiffel Tower is 330 meters tall and stands in Paris.
!! [0.00] It attracts 7 million visitors every year.  fabricated#: ['7']
!! [0.00] Bananas are an excellent source of potassium.

grounding score: 33%  (1/3 supported, threshold 0.4)
```

- Each answer sentence gets a lexical **support score** against the best-matching source sentence.
- Sentences below `--threshold` (default 0.4) are flagged `!!`.
- Any number in the answer that doesn't appear in the source is flagged as a **fabricated stat**.
- `--min-grounding` exits non-zero when the overall grounding score is too low — drop it straight into CI.

## How it works

Pure lexical heuristics: stopword-filtered word-set containment for support, exact sentinel matching for canary recall, and number extraction for fabricated-stat detection. Deterministic and explainable — no model in the loop to hallucinate *about* hallucinations.

## License

MIT — see [LICENSE](LICENSE).

---

🧰 **[Tool on Hermtica Marketplace](https://hermtica.com/marketplace)** — the open, agent-agnostic marketplace for AI agent tools.
