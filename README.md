# Multi-Domain Support Triage Agent

A terminal-based support triage agent that handles customer support tickets across **HackerRank**, **Claude (Anthropic)**, and **Visa** — built for the HackerRank Orchestrate May 2026 Hackathon.

## What it does

Given a support ticket (issue text + subject + company), the agent:
1. **Classifies** the ticket — detects domain, request type, product area, and escalation risk
2. **Retrieves** the most relevant support documentation using BM25 search
3. **Generates** a grounded response — answered directly or escalated to a human specialist

All responses are sourced strictly from the support corpus. No hallucination.

## Output fields per ticket

| Field | Values |
|-------|--------|
| `status` | `replied` / `escalated` |
| `product_area` | e.g. *Fraud & Unauthorized Transactions* |
| `response` | User-facing answer grounded in corpus docs |
| `justification` | Internal reasoning for the decision |
| `request_type` | `product_issue` / `feature_request` / `bug` / `invalid` |

## Tech stack

- **BM25** (via `rank-bm25`) — keyword retrieval with title boosting and domain-scoped indices
- **Rule-based classification** — regex patterns for escalation, invalid detection, and request typing
- **No LLM in the pipeline** — fully deterministic, no API calls, no hallucination risk
- **Python 3.11+**, pandas, tqdm, beautifulsoup4

## Quick start

```bash
pip install -r requirements.txt

# Run on your CSV
python main.py --input support_issues/support_issues.csv --output output/output.csv

# Interactive terminal mode
python main.py --interactive

# Rebuild corpus from live support sites
python main.py --scrape
```

## Project structure

```
├── main.py              # CLI entry point (batch + interactive)
├── src/
│   ├── agent.py         # Classify → Retrieve → Generate pipeline
│   ├── retriever.py     # BM25 search engine with domain isolation
│   └── scraper.py       # Support site scraper (HackerRank / Claude / Visa)
├── data/
│   ├── hackerrank/      # 18 support articles
│   ├── claude/          # 20 support articles
│   └── visa/            # 10 support articles
├── support_issues/      # Input CSVs
├── output/              # output.csv (predictions)
└── logs/                # log.txt (chat transcript)
```

## Key design decisions

- **No LLM** — traded fluency for grounding guarantees; every sentence in a response comes directly from corpus docs
- **BM25 with title boosting** — title tokens repeated 3× at index time so title-matching docs rank above body-only matches
- **Domain-isolated indices** — each domain has its own BM25 index; cross-domain docs cannot appear in scoped results
- **Compound escalation patterns** — requires 2+ co-occurring signals (e.g. `fraud` + `transaction`) to escalate; single words cannot trigger it alone
- **Iterative corpus** — every output quality bug was traced to a missing doc; 48 articles added across 3 domains

## Escalates when

Fraud, unauthorized transactions, account takeover, identity theft, legal threats, regulatory complaints, permanent bans, extortion, or OTP phishing — anything where a wrong automated response causes serious harm.
