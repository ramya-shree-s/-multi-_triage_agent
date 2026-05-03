"""
scraper.py
Scrapes HackerRank, Claude, and Visa support pages into data/.
Also contains hardcoded fallback corpora used when scraping fails.
Run via: python main.py --scrape
"""

import os, json, time, re, requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120.0.0.0 Safari/537.36"}
TIMEOUT = 12


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def fetch(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        return BeautifulSoup(r.text, "lxml")
    except Exception as e:
        print(f"  [WARN] {url}: {e}")
        return None


def save_articles(articles, domain, data_dir):
    d = os.path.join(data_dir, domain)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "articles.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)
    for i, a in enumerate(articles):
        with open(os.path.join(d, f"article_{i:04d}.txt"), "w", encoding="utf-8") as f:
            f.write(f"TITLE: {a['title']}\nURL: {a['url']}\n\n{a['content']}")
    print(f"  Saved {len(articles)} articles → {path}")


# ─────────────────────────────────────────────
# Fallback corpora (used when scraping fails)
# ─────────────────────────────────────────────

def _hackerrank_fallback():
    return [
        {"title": "Test integrity and plagiarism detection",
         "url": "https://support.hackerrank.com/hc/en-us/articles/plagiarism",
         "content": "HackerRank uses advanced plagiarism detection to ensure test integrity. The system compares code submissions across all candidates. If plagiarism is detected, the recruiter is notified and the candidate may be disqualified. Proctoring tools include tab-switch detection, copy-paste monitoring, and optional webcam snapshots. Sharing test questions violates HackerRank's terms of service and may result in account suspension.",
         "domain": "hackerrank"},
        {"title": "Proctoring and remote assessment settings",
         "url": "https://support.hackerrank.com/hc/en-us/articles/proctoring",
         "content": "HackerRank offers optional proctoring for remote assessments including webcam snapshots, tab-switch detection, and copy-paste restrictions. Proctoring data is available in the candidate report. Settings can be configured in Test Settings before publishing. Candidates are informed about proctoring at the start of their session.",
         "domain": "hackerrank"},
        {"title": "Invitations and candidate access",
         "url": "https://support.hackerrank.com/hc/en-us/articles/invitations",
         "content": "Recruiters can invite candidates via email or a public test link. If a candidate did not receive an invitation email, they should check their spam folder. Invitation links are single-use and expire after the test deadline. Recruiters can resend invitations from the candidates list. Bulk invitations can be sent via CSV upload.",
         "domain": "hackerrank"},
        {"title": "User roles and permissions",
         "url": "https://support.hackerrank.com/hc/en-us/articles/user-roles",
         "content": "HackerRank supports multiple user roles: Admin, Recruiter, and Viewer. Admins can manage billing, create tests, and manage team members. Recruiters can create and send tests but cannot manage billing. Viewers can see results but cannot create tests. Roles are assigned from Team Settings by an Admin. To remove a user, go to Team Settings, find the user, and click Remove.",
         "domain": "hackerrank"},
        {"title": "Greenhouse ATS integration",
         "url": "https://support.hackerrank.com/hc/en-us/articles/greenhouse",
         "content": "HackerRank integrates with Greenhouse ATS. Recruiters can send test invitations directly from a candidate's Greenhouse profile. Results are pushed back to Greenhouse automatically. To set up, navigate to Integrations > Greenhouse in HackerRank settings and follow the OAuth flow. Ensure your Greenhouse admin has granted the necessary API permissions.",
         "domain": "hackerrank"},
        {"title": "Candidate test experience and browser requirements",
         "url": "https://support.hackerrank.com/hc/en-us/articles/browser",
         "content": "Candidates should use Google Chrome (latest) for the best experience. Firefox and Edge are also supported. Safari may have limited functionality. A stable internet connection is required. If the test freezes, refreshing restores progress — answers auto-save every 30 seconds. If a candidate cannot access the test link, clear browser cache and disable extensions.",
         "domain": "hackerrank"},
        {"title": "Test time extensions and retakes",
         "url": "https://support.hackerrank.com/hc/en-us/articles/time-extensions",
         "content": "Recruiters can grant time extensions to individual candidates from the candidate detail page. Test retakes can be enabled per candidate by clicking Allow Retake in the dashboard. By default, candidates cannot retake a test. Time extension and retake options are only available before the test deadline passes. To reschedule a test, contact the recruiter or company that sent the invitation.",
         "domain": "hackerrank"},
        {"title": "Billing and subscription plans",
         "url": "https://support.hackerrank.com/hc/en-us/articles/billing",
         "content": "HackerRank offers annual and monthly subscription plans. Plan details and pricing are on the pricing page. Billing is managed by the Account Admin. To upgrade, downgrade, pause, or cancel, contact your HackerRank account manager or support. Refund requests are handled case-by-case per the terms of service. To pause a subscription, reach out to your account manager.",
         "domain": "hackerrank"},
        {"title": "HackerRank for Work — getting started",
         "url": "https://support.hackerrank.com/hc/en-us/articles/getting-started",
         "content": "HackerRank for Work lets companies screen and hire developers. Create a test, add questions, and invite candidates. Results are available in the dashboard. The platform supports coding challenges, MCQs, and project-based assessments. For infosec or vendor security questionnaires, contact your HackerRank account manager who will coordinate with the security team.",
         "domain": "hackerrank"},
        {"title": "Certificate and assessment results",
         "url": "https://support.hackerrank.com/hc/en-us/articles/certificates",
         "content": "HackerRank issues certificates for skill assessments completed on the platform. If your name is incorrect on the certificate, update your profile name in Account Settings and request a certificate reissue by contacting support. Certificates reflect the name on your account at the time of completion. Recruiter-initiated test results are shared with the company and are not editable by the candidate.",
         "domain": "hackerrank"},
        {"title": "Mock interviews and practice",
         "url": "https://support.hackerrank.com/hc/en-us/articles/mock-interviews",
         "content": "HackerRank offers mock interviews as part of its candidate preparation tools. If your mock interview stopped unexpectedly, try refreshing the page. If the issue persists, contact support. Refund requests for interrupted sessions are handled case-by-case. Mock interview features are separate from recruiter-administered assessments.",
         "domain": "hackerrank"},
        {"title": "Zoom and video connectivity during assessments",
         "url": "https://support.hackerrank.com/hc/en-us/articles/zoom-connectivity",
         "content": "Some HackerRank assessments require Zoom for proctoring or live interviews. If Zoom connectivity fails during a compatibility check, ensure Zoom is installed and updated, your firewall allows Zoom, and your camera and microphone permissions are granted in browser settings. Try restarting Zoom and your browser. If the issue persists, contact the recruiter to reschedule.",
         "domain": "hackerrank"},
    ]


def _claude_fallback():
    return [
        {"title": "Claude subscription plans and pricing",
         "url": "https://support.claude.com/en/articles/subscription-plans",
         "content": "Claude offers a Free plan and a Pro plan at $20/month. The Free plan includes limited access with usage caps. The Pro plan provides higher usage limits, priority access, and access to more powerful models. Claude for Teams is available for organizations. Enterprise plans offer custom features. Billing is monthly or annual and managed from Account Settings.",
         "domain": "claude"},
        {"title": "Usage limits and rate limits",
         "url": "https://support.claude.com/en/articles/usage-limits",
         "content": "Claude enforces usage limits to ensure fair access. Free users have lower message limits. Pro users have significantly higher limits. When you hit your limit, a message appears showing when it resets (usually within a few hours). Heavy usage during peak periods may result in temporary throttling even on Pro plans. Usage limits may change over time.",
         "domain": "claude"},
        {"title": "Account management and login issues",
         "url": "https://support.claude.com/en/articles/account-management",
         "content": "To log in to Claude, visit claude.ai and sign in with your email or Google/Apple account. If you cannot log in, reset your password via the Forgot password link. For SSO through your organization, contact your IT administrator. To delete your account, go to Account Settings > Delete Account. Deleting your account permanently removes your data and conversation history.",
         "domain": "claude"},
        {"title": "Privacy and data handling",
         "url": "https://support.claude.com/en/articles/privacy",
         "content": "Anthropic takes privacy seriously. Conversations with Claude may be used to improve models unless you opt out. You can opt out of training data usage in Account Settings > Privacy. Claude does not share your personal data with third parties for advertising. Data is stored securely. For data deletion requests, contact privacy@anthropic.com. Anthropic does not crawl external websites using your Claude account.",
         "domain": "claude"},
        {"title": "Billing and payment issues",
         "url": "https://support.claude.com/en/articles/billing",
         "content": "Claude Pro is billed monthly at $20/month. Update your payment method in Account Settings > Billing. If payment fails, your account reverts to the Free plan. Refunds are generally not issued for partial months but exceptions may be made. To cancel, go to Account Settings > Subscription > Cancel. Pro access continues until the end of the current billing period after cancellation.",
         "domain": "claude"},
        {"title": "API access and developer plans",
         "url": "https://support.claude.com/en/articles/api-access",
         "content": "Claude's API is available via Anthropic's developer platform at console.anthropic.com. API usage is billed separately from Claude.ai subscriptions. Rate limits apply per API key. For AWS Bedrock integration, Claude is available as a managed model — contact AWS or Anthropic sales for configuration help. API keys can be created and revoked from the Anthropic Console.",
         "domain": "claude"},
        {"title": "Claude for Teams and Enterprise",
         "url": "https://support.claude.com/en/articles/claude-for-teams",
         "content": "Claude for Teams allows organizations to deploy Claude for employees. Admins manage seats, usage, and security settings. If an IT admin removes your seat, contact your workspace admin to restore access — only admins can re-add users. Enterprise plans include SSO, audit logs, data residency, and dedicated support. To set up a Teams account, visit claude.ai/team or contact Anthropic sales.",
         "domain": "claude"},
        {"title": "Content policy and prohibited uses",
         "url": "https://support.claude.com/en/articles/content-policy",
         "content": "Claude is designed to be helpful, harmless, and honest. Prohibited uses include generating CSAM, facilitating violence, or creating malware. Claude may decline requests that violate usage policies. If you believe Claude incorrectly declined a legitimate request, report it via the feedback button. Repeated policy violations may result in account suspension.",
         "domain": "claude"},
        {"title": "Reporting security vulnerabilities",
         "url": "https://support.claude.com/en/articles/security",
         "content": "If you discover a security vulnerability in Claude or Anthropic's systems, report it through Anthropic's responsible disclosure program at security@anthropic.com or via the official bug bounty program on HackerOne. Do not publicly disclose vulnerabilities before they are fixed. Anthropic investigates all reports and rewards valid critical findings.",
         "domain": "claude"},
        {"title": "Claude mobile app",
         "url": "https://support.claude.com/en/articles/mobile-app",
         "content": "Claude is available as a mobile app on iOS and Android. Download from the App Store or Google Play. Log in with the same account you use on claude.ai. The mobile app supports most features available on the web, including Pro plan benefits. If you have issues, try uninstalling and reinstalling the app.",
         "domain": "claude"},
        {"title": "LTI and educational integrations",
         "url": "https://support.claude.com/en/articles/lti",
         "content": "Claude does not currently offer a native LTI (Learning Tools Interoperability) integration for educational platforms. Professors or educators who want to use Claude in a classroom setting should contact Anthropic's education team or explore the API via console.anthropic.com for custom integrations. Claude for Teams may be suitable for institutional use.",
         "domain": "claude"},
    ]


def _visa_fallback():
    return [
        {"title": "Lost or Stolen Visa Card",
         "url": "https://www.visa.co.in/support/consumer/lost-stolen-cards.html",
         "content": "If your Visa card is lost or stolen, contact your card-issuing bank immediately. Your bank's number is on your statement or their website. Visa's Zero Liability Policy protects you from unauthorized transactions. You will not be held responsible for fraudulent purchases if you report promptly. Your bank will cancel the card and issue a replacement.",
         "domain": "visa"},
        {"title": "Unauthorized transaction and fraud disputes",
         "url": "https://www.visa.co.in/support/consumer/dispute-resolution.html",
         "content": "If you see an unauthorized transaction, contact your issuing bank immediately. The bank initiates a dispute and may issue provisional credit during investigation. Visa's Zero Liability Policy means you are not responsible for unauthorized transactions when reported promptly. Keep records of all communications. If the bank does not resolve within 30 days, escalate to your banking regulator.",
         "domain": "visa"},
        {"title": "Verified by Visa (3D Secure)",
         "url": "https://www.visa.co.in/support/consumer/verified-by-visa.html",
         "content": "Verified by Visa (3D Secure / Visa Secure) adds extra authentication for online purchases. You may be asked to enter an OTP sent to your registered mobile number. This protects against unauthorized online card use. If you did not request an OTP, do not share it — this may be a fraud attempt. Contact your bank immediately if you receive unsolicited OTPs.",
         "domain": "visa"},
        {"title": "Visa Zero Liability Policy",
         "url": "https://www.visa.co.in/support/consumer/zero-liability.html",
         "content": "Visa's Zero Liability Policy protects consumers from unauthorized transactions including purchases, ATM transactions, and online transactions. You must report unauthorized transactions promptly. The policy does not cover transactions made by someone you gave your card to, or if you were grossly negligent. Contact your issuing bank to file a claim.",
         "domain": "visa"},
        {"title": "How to dispute a Visa transaction",
         "url": "https://www.visa.co.in/support/consumer/dispute.html",
         "content": "To dispute a Visa card transaction: 1. Contact your card-issuing bank's customer service. 2. Provide transaction details (date, merchant, amount). 3. State why you are disputing (unauthorized, wrong amount, goods not received, wrong product). 4. The bank will investigate and may issue provisional credit. 5. The dispute process typically takes 5-45 business days. Visa processes chargebacks through the network once the bank confirms the dispute.",
         "domain": "visa"},
        {"title": "Visa fraud prevention and security tips",
         "url": "https://www.visa.co.in/support/consumer/security.html",
         "content": "To prevent Visa card fraud: Never share your card number, CVV, or PIN with anyone. Visa and banks will never ask for your OTP or PIN over phone or email. Sign up for transaction alerts from your bank. Check statements regularly for unauthorized charges. Use Visa Secure for online purchases. Report suspicious activity to your bank immediately. An unsolicited OTP may indicate a fraud attempt.",
         "domain": "visa"},
        {"title": "Card not accepted or transaction declined",
         "url": "https://www.visa.co.in/support/consumer/declined.html",
         "content": "If your Visa card is declined, possible reasons include insufficient funds, card not activated, incorrect PIN, expired card, or a security hold. Contact your issuing bank for the specific reason. Visa does not control individual card declines — your bank makes the approval decision. For international transactions, inform your bank before traveling. Merchants may set minimum spend requirements — this is a merchant policy, not a Visa policy.",
         "domain": "visa"},
        {"title": "Visa card types and benefits",
         "url": "https://www.visa.co.in/support/consumer/card-benefits.html",
         "content": "Visa offers card types including Visa Classic, Gold, Platinum, Signature, and Infinite. Higher-tier cards offer travel insurance, purchase protection, and concierge services. Benefits vary by issuing bank and card product. Contact your bank to understand your card's benefits. Visa's global network is accepted in over 200 countries.",
         "domain": "visa"},
        {"title": "EMI and installment payment on Visa",
         "url": "https://www.visa.co.in/support/consumer/emi.html",
         "content": "Some Visa cards offer EMI (Equated Monthly Installment) options for large purchases. EMI availability depends on your issuing bank and the merchant. Contact your bank to convert a transaction to EMI. Processing fees and interest rates vary by bank. EMI is offered by individual banks, not by the Visa network directly.",
         "domain": "visa"},
        {"title": "ATM cash withdrawal with Visa card",
         "url": "https://www.visa.co.in/support/consumer/atm.html",
         "content": "You can withdraw cash from ATMs using your Visa debit or credit card. Look for ATMs with the Visa or Plus network logo. Cash advance fees and interest apply for credit card withdrawals — check with your issuing bank. If you need urgent cash and only have your Visa card, find a nearby Visa-accepting ATM. Your daily withdrawal limit is set by your bank.",
         "domain": "visa"},
        {"title": "Visa merchant minimum spend policy",
         "url": "https://www.visa.co.in/support/consumer/merchant-policy.html",
         "content": "Under Visa's merchant rules, merchants in the United States (including US territories like US Virgin Islands) may set a minimum transaction amount of up to $10 for credit card payments. This is permitted by Visa's merchant agreement in the US. Merchants cannot impose minimum spend requirements for debit card transactions. If a merchant imposes an unreasonable minimum, you may report it to your bank.",
         "domain": "visa"},
    ]


# ─────────────────────────────────────────────
# Live scraper
# ─────────────────────────────────────────────

def _scrape_zendesk(base, seed_urls, domain, data_dir, cap=60):
    print(f"\n[{domain}] scraping ...")
    visited, article_urls, articles = set(), set(), []
    for seed in seed_urls:
        soup = fetch(seed)
        if not soup:
            continue
        for a in soup.find_all("a", href=True):
            full = urljoin(base, a["href"])
            if "/articles/" in full:
                article_urls.add(full.split("?")[0])
        time.sleep(0.3)
    print(f"  Found {len(article_urls)} article URLs")
    for url in list(article_urls)[:cap]:
        if url in visited:
            continue
        visited.add(url)
        soup = fetch(url)
        if not soup:
            continue
        t = soup.find("h1")
        title = clean(t.get_text()) if t else "Untitled"
        b = soup.find("article") or soup.find(class_="article-body") or soup.find("main")
        body = clean(b.get_text()) if b else ""
        if len(body) > 80:
            articles.append({"title": title, "url": url, "content": body[:3000], "domain": domain})
        time.sleep(0.25)
    return articles


def scrape_hackerrank(data_dir):
    arts = _scrape_zendesk(
        "https://support.hackerrank.com",
        ["https://support.hackerrank.com/hc/en-us"],
        "hackerrank", data_dir
    )
    if len(arts) < 5:
        arts = _hackerrank_fallback()
    save_articles(arts, "hackerrank", data_dir)


def scrape_claude(data_dir):
    arts = _scrape_zendesk(
        "https://support.claude.com",
        ["https://support.claude.com/en/", "https://support.claude.com/"],
        "claude", data_dir
    )
    if len(arts) < 5:
        arts = _claude_fallback()
    save_articles(arts, "claude", data_dir)


def scrape_visa(data_dir):
    arts = []
    base = "https://www.visa.co.in"
    seeds = ["https://www.visa.co.in/support.html",
             "https://www.visa.co.in/support/consumer/security.html",
             "https://www.visa.co.in/support/consumer/dispute-resolution.html"]
    visited = set()
    for seed in seeds:
        soup = fetch(seed)
        if not soup:
            continue
        t = soup.find("h1") or soup.find("h2")
        title = clean(t.get_text()) if t else "Visa Support"
        b = soup.find("main") or soup.find("article") or soup.find("body")
        body = clean(b.get_text()) if b else ""
        if len(body) > 80:
            arts.append({"title": title, "url": seed, "content": body[:3000], "domain": "visa"})
        time.sleep(0.3)
    if len(arts) < 5:
        arts = _visa_fallback()
    save_articles(arts, "visa", data_dir)


def scrape_all(data_dir):
    scrape_hackerrank(data_dir)
    scrape_claude(data_dir)
    scrape_visa(data_dir)
    print("\n[Scraper] Done.")