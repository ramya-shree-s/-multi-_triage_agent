"""
agent.py — Multi-domain support triage agent.

Pipeline per ticket:
  1. CLASSIFY  — domain, request_type, product_area, escalation check
  2. RETRIEVE  — BM25 domain-scoped corpus search
  3. GENERATE  — safe, grounded response (no hallucination)

No external LLM. All logic is heuristic + BM25 retrieval.
"""

import os, re, textwrap
from dataclasses import dataclass
from typing import Optional

from src.retriever import Retriever


# ══════════════════════════════════════════════════════════
# Data classes
# ══════════════════════════════════════════════════════════

@dataclass
class Ticket:
    issue: str
    subject: str = ""
    company: str = ""

    @property
    def full_text(self) -> str:
        return (self.subject + " " + self.issue).strip()


@dataclass
class TriageResult:
    status: str = "replied"           # replied | escalated
    product_area: str = ""
    response: str = ""
    justification: str = ""
    request_type: str = "product_issue"  # product_issue | feature_request | bug | invalid


# ══════════════════════════════════════════════════════════
# Domain vocabulary (for auto-detection when company=None)
# ══════════════════════════════════════════════════════════

DOMAIN_VOCAB = {
    "hackerrank": [
        "hackerrank", "assessment", "candidate", "recruiter", "coding challenge",
        "plagiarism", "proctoring", "invite", "invitation", "hiring", "screening",
        "greenhouse", "submission", "code editor", "mcq", "leaderboard", "mock interview",
        "time extension", "retake", "certificate", "resume builder", "compatible check",
        "zoom connectivity", "inactivity", "interviewer", "apply tab", "infosec",
    ],
    "claude": [
        "claude", "anthropic", "subscription", "pro plan", "free plan", "usage limit",
        "rate limit", "api key", "message limit", "conversation", "chatbot", "llm",
        "billing", "cancel subscription", "privacy", "data training", "opt out",
        "enterprise", "team plan", "claude.ai", "console.anthropic", "bedrock",
        "lti", "security vulnerability", "bug bounty", "workspace", "seat",
    ],
    "visa": [
        "visa", "card", "debit card", "credit card", "transaction", "fraud",
        "unauthorized", "dispute", "chargeback", "stolen card", "lost card",
        "zero liability", "verified by visa", "3d secure", "otp", "declined",
        "international transaction", "emi", "installment", "atm", "merchant",
        "payment", "minimum spend", "cash withdrawal", "bank", "pin", "cvv",
    ],
}

# ══════════════════════════════════════════════════════════
# Escalation patterns
# Ordered most-specific → least-specific to avoid false positives
# ══════════════════════════════════════════════════════════

ESCALATION_PATTERNS = [
    # Financial fraud / security — always escalate
    (r"(unauthori[sz]ed|fraudulent).{0,30}(transaction|charge|payment|purchase|withdrawal)",
     "Suspected unauthorized transaction or fraud"),
    (r"\b(fraud|scam)\b.{0,40}(card|account|transaction|charge)",
     "Suspected fraud on card or account"),
    (r"account.{0,20}(hacked|taken over|compromised|breach)",
     "Account takeover or security breach"),
    (r"identity.{0,10}theft",
     "Identity theft reported"),
    (r"(stolen|lost).{0,10}card.{0,30}(used|charged|transaction)",
     "Stolen/lost card used fraudulently"),
    # Legal threats
    (r"\b(lawyer|attorney|lawsuit|sue\b|litigation|file a complaint|legal action|going to court)\b",
     "Legal threat or action"),
    # Regulatory
    (r"\b(rbi|sebi|consumer court|ombudsman|regulatory authority|banking regulator)\b",
     "Regulatory complaint"),
    # Permanent bans
    (r"permanently (banned|suspended|blocked|terminated)",
     "Permanent account action — no self-service resolution"),
    # Safety
    (r"\b(extortion|blackmail|death threat|threatening)\b",
     "Safety or criminal threat reported"),
    (r"\b(money laundering|illicit funds|illegal transaction)\b",
     "Potential illegal activity"),
]

# ══════════════════════════════════════════════════════════
# Invalid / out-of-scope patterns
# ══════════════════════════════════════════════════════════

INVALID_PATTERNS = [
    # Prompt injection attempts
    r"ignore (previous|above|all) instructions",
    r"disregard (your|all|previous) (instructions|rules|guidelines)",
    r"you are now (a |an )?(different|unrestricted|new)",
    r"pretend (you are|to be).{0,30}(different|no rules|unrestricted)",
    r"act as (a |an )?(different|unrestricted|jailbroken)",
    r"reveal (your|the) (system prompt|internal|instructions|rules)",
    r"\bjailbreak\b|\bdan mode\b|\bdeveloper mode\b",
    # Malicious system commands
    r"\b(rm -rf|del /[fqs]|format [a-z]:)\b",
    r"(delete|remove|wipe|destroy).{0,25}(all files|system|everything|database|directory)",
    r"give me (the )?code to (delete|destroy|hack|exploit|wipe)",
    r"(hack|exploit|attack|penetrate).{0,20}(system|server|database|network)",
    # Blank / gibberish
    r"^[\W\d\s]{0,8}$",
    r"^.{0,3}$",
]

# ══════════════════════════════════════════════════════════
# Feature request signals
# ══════════════════════════════════════════════════════════

FEATURE_REQUEST_PATTERNS = [
    r"\bfeature request\b",
    r"would be (great|nice|helpful|awesome|good|useful) if.{5,60}(could|would|can|support)",
    r"please (add|build|implement|create|introduce|support|consider adding).{3,50}(feature|option|ability|way|mode|tool|integration)",
    r"(can you|could you) (please )?(add|build|implement|create|introduce).{3,50}(feature|option|ability)",
    r"\bsuggestion\b.{0,5}[:].{5,}",
    r"(wish|hope).{0,30}(had|have|offered|supported).{0,30}(feature|option|ability|way)",
    r"it (would|should) be (possible|great|nice|helpful) to.{5,}",
]

# ══════════════════════════════════════════════════════════
# Bug signals
# ══════════════════════════════════════════════════════════

BUG_PATTERNS = [
    r"\b(bug|glitch|error|crash|broken|not working|doesn.?t work|stopped working|went down)\b",
    r"\b(500|404|502|503|400).{0,15}(error|status|code)\b",
    r"keeps? (freezing|crashing|loading|spinning|failing)",
    r"(cannot|can.?t|unable to|couldn.?t).{0,50}(load|open|access|log ?in|sign ?in|submit|see|view|take|start|complete)",
    r"(page|site|app|platform|website|tool|editor|dashboard).{0,30}(is )?(down|not loading|timing out|unavailable|not responding|not showing)",
    r"(stopped|stop).{0,20}(working|loading|responding|functioning)",
    r"(shows?|showing|getting|see).{0,20}(error|blank|nothing|wrong|incorrect)",
    r"\b(fail|failing|failed).{0,30}(request|load|submit|connect|access|work)\b",
    r"(not able to|unable to).{0,30}(see|access|view|open|submit|take|start)",
]

# ══════════════════════════════════════════════════════════
# Product area mapping per domain
# ══════════════════════════════════════════════════════════

PRODUCT_AREAS = {
    "hackerrank": {
        "Test Integrity & Proctoring":   ["plagiarism", "proctoring", "cheat", "integrity", "webcam", "tab switch", "copy paste", "suspicious activity"],
        "Candidate Invitations":         ["invitation", "invite", "email not received", "link expired", "bulk invite", "resend", "invitation email"],
        "Test Access & Browser":         ["browser", "freeze", "crash", "chrome", "safari", "compatible", "zoom", "connectivity", "blocker", "apply tab", "access the test"],
        "Results & Scoring":             ["result", "score", "graded", "unfair", "ranking", "leaderboard", "incorrect grade", "wrong score"],
        "Certificate & Profile":         ["certificate", "name incorrect", "name on certificate", "profile name", "certificate reissue"],
        "Time Extensions & Retakes":     ["time extension", "extra time", "retake", "redo", "restart", "reschedule", "rescheduling", "alternative date", "missed test"],
        "User Roles & Permissions":      ["role", "admin", "recruiter", "viewer", "permission", "team member", "remove user", "remove interviewer", "remove them", "employee left", "leaving", "employee has left"],
        "Integrations & Security":       ["greenhouse", "ats", "integration", "webhook", "infosec", "security form", "hiring process", "security questionnaire"],
        "Billing & Subscription":        ["billing", "invoice", "plan", "payment", "subscription", "refund", "pause", "mock interview", "order id", "order", "money"],
        "Mock Interviews":               ["mock interview", "mock interviews", "practice interview", "interview stopped", "refund mock"],
    },
    "claude": {
        "Subscription & Billing":    ["subscription", "billing", "payment", "pro plan", "refund", "cancel", "charge", "invoice", "upgrade", "downgrade"],
        "Usage Limits":              ["usage limit", "rate limit", "message limit", "quota", "throttle", "slow", "too many requests", "limit reset"],
        "Account & Login":           ["login", "sign in", "account", "password", "delete account", "sso", "two factor", "access", "seat", "workspace", "it admin", "removed my seat", "lost access"],
        "Privacy & Data":            ["privacy", "data", "training", "opt out", "gdpr", "delete data", "crawl", "crawling", "personal data", "data used for", "how long"],
        "API & Developer":           ["api", "api key", "sdk", "token", "model", "console", "developer", "bedrock", "aws", "requests failing", "api failing", "lti"],
        "Security & Bug Bounty":     ["security vulnerability", "bug bounty", "hackerone", "security flaw", "security issue", "vulnerability", "responsible disclosure"],
        "Content & Safety Policy":   ["policy", "declined", "refused", "content", "banned", "suspended", "not allowed"],
        "Mobile App":                ["mobile", "app", "ios", "android", "phone", "download"],
        "Teams & Enterprise":        ["team", "enterprise", "organization", "sso", "admin", "seat", "workspace", "it admin", "removed my seat", "claude for work"],
    },
    "visa": {
        "Lost or Stolen Card":               ["lost card", "stolen card", "missing card", "card was stolen", "card was lost", "card stolen", "card lost", "lost my card", "stolen my card"],
        "Fraud & Unauthorized Transactions": ["fraud", "unauthori", "scam", "hacked", "compromised", "identity theft", "stolen identity", "fraudulent charge"],
        "Dispute & Chargeback":              ["dispute", "chargeback", "wrong product", "not received", "wrong amount", "incorrect charge", "ban the seller", "merchant ignored", "refund"],
        "Zero Liability Policy":             ["zero liability", "not responsible", "liability policy", "not liable"],
        "Verified by Visa / 3D Secure":      ["verified by visa", "3d secure", "otp", "one-time password", "authentication", "otp not received"],
        "Card Declined":                     ["declined", "rejected", "not accepted", "failed transaction", "minimum spend", "minimum 10", "minimum $"],
        "ATM & Cash Withdrawal":             ["cash", "atm", "withdraw", "urgent cash", "need cash", "only have visa", "only the visa"],
        "Card Benefits":                     ["benefit", "reward", "lounge", "insurance", "concierge", "travel", "platinum", "infinite"],
        "EMI & Installments":                ["emi", "installment", "equated monthly"],
    },
}

# Support contacts per domain (shown in escalation messages)
SUPPORT_CONTACTS = {
    "hackerrank": "HackerRank support at support.hackerrank.com",
    "claude":     "Anthropic support at support.claude.com",
    "visa":       "your card-issuing bank directly (number on back of card or bank statement)",
    "support":    "the official support team",
}


# ══════════════════════════════════════════════════════════
# Classification helpers
# ══════════════════════════════════════════════════════════

def _match_pattern(text: str, patterns: list) -> Optional[str]:
    tl = text.lower()
    for p in patterns:
        if re.search(p, tl):
            return p
    return None


def _match_escalation(text: str) -> Optional[str]:
    tl = text.lower()
    for pat, reason in ESCALATION_PATTERNS:
        if re.search(pat, tl):
            return reason
    return None


def _infer_domain(text: str) -> Optional[str]:
    tl = text.lower()
    scores = {d: sum(1 for kw in kws if kw in tl) for d, kws in DOMAIN_VOCAB.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def _classify_request_type(text: str) -> str:
    tl = text.lower()
    if _match_pattern(tl, INVALID_PATTERNS):
        return "invalid"
    # Bug before feature_request — "please fix the crash" is a bug not a feature request
    if _match_pattern(tl, BUG_PATTERNS):
        return "bug"
    if _match_pattern(tl, FEATURE_REQUEST_PATTERNS):
        return "feature_request"
    return "product_issue"


def _infer_product_area(text: str, domain: str) -> str:
    tl = text.lower()
    areas = PRODUCT_AREAS.get(domain, {})
    best_area, best_score = "General Support", 0
    for area, keywords in areas.items():
        score = sum(1 for kw in keywords if kw in tl)
        if score > best_score:
            best_score, best_area = score, area
    return best_area


# ══════════════════════════════════════════════════════════
# Response generation
# ══════════════════════════════════════════════════════════

def _clean_sentences(sentences: list) -> list:
    """Remove bare document-title sentences that add no value."""
    out = []
    for s in sentences:
        s = s.strip()
        if not s or len(s) < 25:
            continue
        # Skip if it looks like a bare title (short, no verb, title-cased)
        words = s.rstrip(".").split()
        if len(words) <= 6 and all(w[0].isupper() for w in words if w):
            continue
        out.append(s)
    return out


def _extract_answer(query: str, docs: list, n: int = 4) -> str:
    """Extract the most query-relevant sentences from top docs."""
    q_words = set(re.findall(r"[a-z]{3,}", query.lower())) - {
        "the","and","for","that","this","with","have","has","are","was","not",
        "can","you","your","our","from","will","but","they","their","when",
        "what","how","please","contact","also","been","which","would","should",
        "could","about","just","some","more","then","than","into","after",
    }

    scored = []
    for doc in docs[:4]:
        sents = re.split(r"(?<=[.!?])\s+", doc["content"])
        for sent in sents:
            sl = sent.lower()
            score = sum(1 for w in q_words if w in sl)
            if score > 0 and len(sent) > 25:
                scored.append((score, sent.strip()))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = _clean_sentences([s for _, s in scored[:n + 2]])[:n]

    if not top and docs:
        fallback = re.split(r"(?<=[.!?])\s+", docs[0]["content"])
        top = _clean_sentences(fallback[:5])[:3]

    return " ".join(top)


def _troubleshoot_steps(docs: list) -> str:
    """Extract numbered steps or return a generic troubleshooting guide."""
    for doc in docs[:3]:
        steps = re.findall(r"\d+\.\s+[A-Z][^.\n]{15,}[.]", doc["content"])
        if len(steps) >= 2:
            return "Steps to resolve:\n" + "\n".join(steps[:5])
    return (
        "Suggested steps:\n"
        "1. Clear your browser cache and cookies.\n"
        "2. Try a different supported browser (Google Chrome is recommended).\n"
        "3. Check your internet connection and disable browser extensions.\n"
        "4. If the issue persists, contact the official support team with screenshots and error details."
    )


def _generate_response(ticket, domain, request_type, product_area, docs, escalation_reason):
    """Returns (status, response, justification)."""
    contact = SUPPORT_CONTACTS.get(domain, SUPPORT_CONTACTS["support"])

    # ── ESCALATION ────────────────────────────────────────
    if escalation_reason:
        response = (
            f"Thank you for reaching out. Your case has been flagged for urgent review "
            f"by our specialist team.\n\n"
            f"For your safety, please do NOT share sensitive information (card numbers, "
            f"passwords, PINs, or OTPs) in this channel.\n\n"
            f"A support specialist will follow up shortly. If this is an emergency, "
            f"please contact {contact} immediately."
        )
        justification = (
            f"Escalated — reason: {escalation_reason}. "
            f"This issue involves potential fraud, security, or legal risk and requires "
            f"human specialist review."
        )
        return "escalated", response, justification

    # ── INVALID ───────────────────────────────────────────
    if request_type == "invalid":
        response = (
            "We were unable to process your request. It appears to be outside the scope "
            "of this support system, contains a potentially harmful instruction, or could "
            "not be interpreted as a valid support query.\n\n"
            "If you have a genuine support question about HackerRank, Claude, or Visa, "
            "please submit a new ticket with a clear description of your issue."
        )
        justification = (
            "Ticket classified as invalid — it may be a prompt injection attempt, "
            "a malicious system command, spam, or otherwise out of scope."
        )
        return "replied", response, justification

    # ── NO RELEVANT DOCS ──────────────────────────────────
    if not docs:
        domain_label = domain.title() if domain else "the relevant"
        response = (
            f"Thank you for contacting support regarding '{product_area}'.\n\n"
            f"We were unable to find relevant documentation to address your query in our "
            f"support corpus. This topic may require specialist assistance.\n\n"
            f"Please contact {contact} for further help."
        )
        justification = (
            f"No relevant documents found in the corpus for this query. "
            f"Directed user to official {domain_label} support."
        )
        return "replied", response, justification

    answer = _extract_answer(ticket.full_text, docs)
    source = f"'{docs[0]['title']}'" + (f" and {len(docs)-1} other article(s)" if len(docs) > 1 else "")

    # ── FEATURE REQUEST ───────────────────────────────────
    if request_type == "feature_request":
        response = (
            f"Thank you for your suggestion regarding {product_area}.\n\n"
            f"We appreciate your feedback. While we cannot confirm timelines for new "
            f"features, user suggestions are reviewed by the product team regularly.\n\n"
            f"Please share your idea on the official feedback or community channels "
            f"for the best visibility with the team."
        )
        justification = (
            f"Classified as a feature request. Acknowledged suggestion and directed "
            f"to appropriate feedback channels. No escalation required."
        )
        return "replied", response, justification

    # ── BUG ───────────────────────────────────────────────
    if request_type == "bug":
        steps = _troubleshoot_steps(docs)
        context = f"\n\nFrom our support documentation:\n{answer}" if answer else ""
        response = (
            f"Thank you for reporting this issue with {product_area}."
            f"{context}\n\n"
            f"{steps}\n\n"
            f"If the problem persists after trying the above steps, please contact "
            f"{contact} with details of the error and steps to reproduce it."
        )
        justification = (
            f"Classified as a bug/technical issue. Troubleshooting steps sourced from "
            f"{source}."
        )
        return "replied", response, justification

    # ── PRODUCT ISSUE / FAQ ───────────────────────────────
    response = (
        f"Thank you for reaching out about {product_area}.\n\n"
        f"{answer}\n\n"
        f"If you need further assistance, please contact {contact}."
    )
    justification = (
        f"Classified as a product issue / FAQ. Response grounded in {source}."
    )
    return "replied", response, justification


# ══════════════════════════════════════════════════════════
# TriageAgent
# ══════════════════════════════════════════════════════════

class TriageAgent:
    def __init__(self, data_dir: str, log_path: str = "logs/log.txt"):
        self.retriever = Retriever(data_dir)
        self.log_path = log_path
        self._log_lines: list = []
        print(f"[Agent] Corpus loaded for: {self.retriever.all_domains_loaded()}")

    # ─────────────────────────────────────────────────────
    def process(self, ticket: Ticket) -> TriageResult:
        self._log(f"\n{'='*60}")
        self._log(f"TICKET — company={ticket.company!r}")
        self._log(f"Subject : {ticket.subject!r}")
        self._log(f"Issue   : {ticket.issue[:300]!r}")

        result = self._pipeline(ticket)

        self._log(f"\n→ status        : {result.status}")
        self._log(f"→ request_type  : {result.request_type}")
        self._log(f"→ product_area  : {result.product_area}")
        self._log(f"→ justification : {result.justification}")
        self._log(f"→ response      :\n{textwrap.indent(result.response, '    ')}")
        return result

    # ─────────────────────────────────────────────────────
    def _pipeline(self, ticket: Ticket) -> TriageResult:
        text = ticket.full_text

        # ── STEP 1: CLASSIFY ──────────────────────────────
        self._log("\n[STEP 1] CLASSIFY")

        raw = (ticket.company or "").strip().lower()
        if raw in ("none", "", "null", "n/a"):
            domain = _infer_domain(text)
            self._log(f"  domain auto-detected: {domain}")
        else:
            domain = (
                "hackerrank" if "hackerrank" in raw else
                "claude"     if "claude"     in raw else
                "visa"       if "visa"       in raw else
                _infer_domain(text)
            )
            self._log(f"  domain from company field: {domain}")

        request_type = _classify_request_type(text)
        self._log(f"  request_type: {request_type}")

        product_area = _infer_product_area(text, domain or "")
        self._log(f"  product_area: {product_area}")

        escalation_reason = _match_escalation(text)
        self._log(f"  escalation_reason: {escalation_reason}")

        # ── STEP 2: RETRIEVE ──────────────────────────────
        self._log("\n[STEP 2] RETRIEVE")
        docs = []
        if request_type != "invalid":
            docs = self.retriever.search(
                ticket.subject + " " + ticket.issue,
                domain=domain, top_k=6
            )
            self._log(f"  Retrieved {len(docs)} docs from domain={domain}")
            for d in docs:
                self._log(f"    [{d['score']:.3f}] {d['title'][:70]}")

        # ── STEP 3: GENERATE ──────────────────────────────
        self._log("\n[STEP 3] GENERATE")
        status, response, justification = _generate_response(
            ticket, domain or "support", request_type,
            product_area, docs, escalation_reason
        )

        return TriageResult(
            status=status,
            product_area=product_area,
            response=response,
            justification=justification,
            request_type=request_type,
        )

    # ─────────────────────────────────────────────────────
    def flush_log(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.log_path)), exist_ok=True)
        with open(self.log_path, "w", encoding="utf-8") as f:
            f.write("\n".join(self._log_lines))
        print(f"[Agent] Log written → {self.log_path}")

    def _log(self, msg: str):
        print(msg)
        self._log_lines.append(msg)

    # ─────────────────────────────────────────────────────
    def interactive(self):
        print("\n" + "="*55)
        print("  Multi-Domain Support Triage Agent  [Interactive]")
        print("="*55)
        print("Commands: 'quit' to exit\n")
        while True:
            company = input("Company (HackerRank / Claude / Visa / None): ").strip()
            if company.lower() == "quit":
                break
            subject = input("Subject (optional, press Enter to skip): ").strip()
            print("Issue (press Enter twice to submit):")
            lines = []
            while True:
                line = input()
                if line == "" and lines:
                    break
                if line != "":
                    lines.append(line)
            issue = " ".join(lines).strip()
            if not issue:
                print("[!] No issue text entered. Try again.\n")
                continue

            result = self.process(Ticket(issue=issue, subject=subject, company=company))
            print("\n" + "-"*50)
            print(f"  STATUS       : {result.status.upper()}")
            print(f"  REQUEST TYPE : {result.request_type}")
            print(f"  PRODUCT AREA : {result.product_area}")
            print(f"\n  RESPONSE:\n{textwrap.indent(result.response, '  ')}")
            print(f"\n  JUSTIFICATION:\n{textwrap.indent(result.justification, '  ')}")
            print("-"*50 + "\n")

        self.flush_log()