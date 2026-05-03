"""
main.py — CLI entry point for the Multi-Domain Support Triage Agent.

Usage:
  python main.py --input support_issues/support_issues.csv --output output/output.csv
  python main.py --interactive
  python main.py --scrape
"""

import argparse, os, sys, json
import pandas as pd
from tqdm import tqdm
from src.agent import TriageAgent, Ticket

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LOG_PATH  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "log.txt")

# ── Column name aliases (case-insensitive) ──────────────────
ISSUE_ALIASES   = ["issue", "body", "description", "text", "message", "question",
                   "ticket", "ticket_body", "content", "details", "query", "problem"]
SUBJECT_ALIASES = ["subject", "title", "summary", "topic", "heading", "issue_title"]
COMPANY_ALIASES = ["company", "domain", "brand", "product", "source",
                   "platform", "service", "category", "organization"]


def _ensure_init():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src", "__init__.py")
    if not os.path.exists(p):
        open(p, "w").close()


def _bootstrap_corpus():
    """Ensure all three domain corpora exist and are valid JSON."""
    from src.scraper import _hackerrank_fallback, _claude_fallback, _visa_fallback, save_articles
    fallbacks = {
        "hackerrank": _hackerrank_fallback,
        "claude":     _claude_fallback,
        "visa":       _visa_fallback,
    }
    for domain, fn in fallbacks.items():
        path = os.path.join(DATA_DIR, domain, "articles.json")
        needs_rebuild = True
        if os.path.exists(path):
            try:
                raw = open(path, encoding="utf-8").read().strip()
                data = json.loads(raw)
                if isinstance(data, list) and len(data) > 0:
                    needs_rebuild = False
            except Exception:
                pass
        if needs_rebuild:
            print(f"[Bootstrap] Building corpus for '{domain}' ...")
            save_articles(fn(), domain, DATA_DIR)
        else:
            print(f"[Bootstrap] Corpus OK for '{domain}'.")


def _get_col(df: pd.DataFrame, aliases: list):
    col_map = {c.lower().strip(): c for c in df.columns}
    for name in aliases:
        if name.lower() in col_map:
            return col_map[name.lower()]
    return None


def run_batch(input_path: str, output_path: str, agent: TriageAgent):
    if not os.path.exists(input_path):
        print(f"[ERROR] Input file not found: {input_path}")
        sys.exit(1)

    # Try multiple encodings (handles Windows-saved CSVs)
    df = None
    for enc in ["utf-8", "utf-8-sig", "cp1252", "latin-1"]:
        try:
            df = pd.read_csv(input_path, dtype=str, encoding=enc).fillna("")
            print(f"[Batch] Loaded CSV  encoding={enc}  shape={df.shape}")
            break
        except Exception:
            continue
    if df is None:
        print("[ERROR] Could not read the CSV file.")
        sys.exit(1)

    df.columns = [c.strip() for c in df.columns]
    print(f"[Batch] Columns detected: {list(df.columns)}")

    issue_col   = _get_col(df, ISSUE_ALIASES)
    subject_col = _get_col(df, SUBJECT_ALIASES)
    company_col = _get_col(df, COMPANY_ALIASES)

    print(f"[Batch] Column mapping → issue={issue_col!r}  subject={subject_col!r}  company={company_col!r}")

    if issue_col is None:
        print(f"[ERROR] Cannot find the issue column. Tried: {ISSUE_ALIASES}")
        print(f"        Actual columns: {list(df.columns)}")
        print("        Rename the column to 'issue' or add its name to ISSUE_ALIASES in main.py")
        sys.exit(1)

    # Drop blank-issue rows
    before = len(df)
    df = df[df[issue_col].str.strip() != ""].reset_index(drop=True)
    dropped = before - len(df)
    if dropped:
        print(f"[Batch] Dropped {dropped} blank-issue rows.")

    if len(df) == 0:
        print("[ERROR] No non-empty rows to process.")
        sys.exit(1)

    print(f"[Batch] Processing {len(df)} tickets ...")

    out_cols = {"status": [], "product_area": [], "response": [], "justification": [], "request_type": []}

    for _, row in tqdm(df.iterrows(), total=len(df), desc="Triaging"):
        issue   = str(row.get(issue_col,   "")).strip() if issue_col   else ""
        subject = str(row.get(subject_col, "")).strip() if subject_col else ""
        company = str(row.get(company_col, "")).strip() if company_col else ""

        result = agent.process(Ticket(issue=issue, subject=subject, company=company))

        out_cols["status"].append(result.status)
        out_cols["product_area"].append(result.product_area)
        out_cols["response"].append(result.response)
        out_cols["justification"].append(result.justification)
        out_cols["request_type"].append(result.request_type)

    out_df = df.copy()
    for col, vals in out_cols.items():
        out_df[col] = vals

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    out_df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"\n[Batch] Output saved → {output_path}  ({len(out_df)} rows)")
    agent.flush_log()


def main():
    _ensure_init()

    parser = argparse.ArgumentParser(description="Multi-Domain Support Triage Agent")
    parser.add_argument("--input",       help="Path to input CSV")
    parser.add_argument("--output",      help="Path to output CSV")
    parser.add_argument("--scrape",      action="store_true", help="Scrape live support sites to refresh corpus")
    parser.add_argument("--interactive", action="store_true", help="Interactive terminal mode")
    args = parser.parse_args()

    if args.scrape:
        from src.scraper import scrape_all
        scrape_all(DATA_DIR)
        return

    _bootstrap_corpus()
    agent = TriageAgent(data_dir=DATA_DIR, log_path=LOG_PATH)

    if args.interactive:
        agent.interactive()
        return

    if args.input and args.output:
        run_batch(args.input, args.output, agent)
        return

    print("\nNo mode specified. Examples:")
    print("  python main.py --input support_issues/support_issues.csv --output output/output.csv")
    print("  python main.py --interactive")
    print("  python main.py --scrape")
    parser.print_help()


if __name__ == "__main__":
    main()