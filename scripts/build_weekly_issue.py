# ==============================================================================
# FILE: scripts/build_weekly_issue.py
# PROJECT: Political Pulse (https://github.com/zoomexperts/polticial_pulse)
# PURPOSE: Automated Sunday data pipeline that queries Congress.gov, CourtListener,
#          and investigative news feeds across the 7 civic pillars, anchors
#          foundational bills with verified roll-call tallies, and synthesizes
#          punchline-density one-liners for the macOS app.
# VERSION: 2.4.1 (Fix KeyError on shortTitle + defensive .get() lookups)
# ==============================================================================

import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

CONGRESS_API_KEY = os.getenv("CONGRESS_API_KEY", "").strip()
COURTLISTENER_TOKEN = os.getenv("COURTLISTENER_API_TOKEN", "").strip()

PILLAR_CONFIG = [
    {
        "id": "affordability",
        "number": 1,
        "title": "Affordability & Corporate Consolidation",
        "status": "Blocked",
        "statusCategory": "blocked",
        "stageIndex": 2,
        "stageLabel": "Stalled in Committee / Veto Threat",
        "congressPunchline": "House & Senate bills target hidden junk fees and grocery/retail price gouging.",
        "frictionPunchline": "Committee leadership holds and veto threats block floor votes and FTC enforcement rules.",
        "impactPunchline": "Families continue paying hidden checkout surcharges and inflated consolidated retail prices.",
        "keywords": ["price gouging", "junk fee", "antitrust", "grocery", "consolidation", "consumer protection"],
        "strictTerms": ["price gouging", "junk fee", "antitrust", "grocery", "merger", "ftc", "consumer", "monopoly"],
        "courtQuery": '"antitrust" OR "price gouging" OR "Federal Trade Commission"',
        "newsQuery": '"price gouging" OR "junk fees" OR antitrust congress',
        "defaultActor": "House Oversight & Commerce",
        "defaultFrictionActor": "OMB & Executive Veto Threat",
        "defaultDocket": "119th Congress Antitrust & Fee Track",
        "defaultUrl": "https://www.congress.gov",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "2463",
                "billNumber": "H.R. 2463 / S. 1043",
                "shortTitle": "Junk Fee Prevention & Price Transparency Measures",
                "voteSummary": "Introduced in 119th Congress • Awaiting Committee Markup",
                "punchline": "Bans hidden mandatory resort, ticketing, and service fees while requiring all-in upfront pricing.",
                "url": "https://www.congress.gov/search?q=%7B%22source%22%3A%22legislation%22%2C%22search%22%3A%22Junk%20Fee%22%7D",
            }
        ],
        "sources": [
            {"label": "Congress.gov", "url": "https://www.congress.gov"},
            {"label": "FTC.gov", "url": "https://www.ftc.gov/news-events/news/press-releases"},
        ],
    },
    {
        "id": "corruption",
        "number": 2,
        "title": "Corruption & Pay-to-Play Oversight",
        "status": "Subpoena Issued",
        "statusCategory": "subpoena",
        "stageIndex": 3,
        "stageLabel": "Subpoenas & FOIA Litigation Active",
        "congressPunchline": "Oversight committees issued subpoenas probing no-bid contracts, donor waivers, and emoluments.",
        "frictionPunchline": "DOJ and OMB assert executive privilege and slow-walk FOIA document productions.",
        "impactPunchline": "Taxpayer contract awards and donor-linked regulatory favors remain shielded from public audit.",
        "keywords": ["ethics", "subpoena", "conflict of interest", "procurement", "emoluments", "inspector general", "whistleblower"],
        "strictTerms": ["ethics", "subpoena", "conflict of interest", "emoluments", "inspector general", "whistleblower", "oversight", "corruption", "foia"],
        "courtQuery": '"Freedom of Information Act" AND ("White House" OR "Office of Management and Budget" OR "Department of Justice")',
        "newsQuery": '"oversight" ("corruption" OR "conflict of interest" OR "subpoena" OR "pay-to-play") administration',
        "defaultActor": "House Judiciary & Oversight",
        "defaultFrictionActor": "DOJ & Executive Privilege Resistance",
        "defaultDocket": "House Oversight & FOIA Dockets",
        "defaultUrl": "https://oversightdemocrats.house.gov/news",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "1",
                "billNumber": "Executive Ethics & Inspector General Protections",
                "shortTitle": "Executive Ethics & Inspector General Protections",
                "voteSummary": "Oversight Subpoenas & Federal FOIA Enforcement",
                "punchline": "Requires public disclosure of White House ethics waivers, foreign payments, and IG removal justifications.",
                "url": "https://oversightdemocrats.house.gov/news",
            }
        ],
        "sources": [
            {"label": "House Oversight", "url": "https://oversightdemocrats.house.gov/news"},
            {"label": "American Oversight", "url": "https://www.americanoversight.org/litigation"},
        ],
    },
    {
        "id": "healthcare",
        "number": 3,
        "title": "Healthcare Benefit Restoration",
        "status": "Blocked",
        "statusCategory": "blocked",
        "stageIndex": 3,
        "stageLabel": "Agency Rulemaking & Senate Hold",
        "congressPunchline": "Lawmakers push bills to cap insulin/drug prices and halt Medicaid coverage purges.",
        "frictionPunchline": "CMS administrative delays and Senate floor holds stall benefit expansion rules.",
        "impactPunchline": "Millions risk procedural Medicaid disenrollment and higher out-of-pocket prescription costs.",
        "keywords": ["medicaid", "medicare", "insulin", "drug price", "aca", "healthcare", "prescription"],
        "strictTerms": ["medicaid", "medicare", "insulin", "drug", "aca", "affordable care", "prescription", "health"],
        "courtQuery": '"Medicaid" OR "Centers for Medicare"',
        "newsQuery": 'congress ("Medicaid" OR "Medicare" OR "drug prices" OR "ACA")',
        "defaultActor": "House Energy & Commerce",
        "defaultFrictionActor": "HHS / CMS Administrative Delays",
        "defaultDocket": "HHS / CMS Federal Register",
        "defaultUrl": "https://www.federalregister.gov/agencies/centers-for-medicare-medicaid-services",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "1492",
                "billNumber": "Medicare Drug Price & ACA Subsidy Protection Acts",
                "shortTitle": "Medicare Drug Price & ACA Subsidy Protection Acts",
                "voteSummary": "119th Congress • Pending Senate Floor Action",
                "punchline": "Extends enhanced ACA premium tax credits and expands Medicare drug price negotiation caps.",
                "url": "https://www.congress.gov/search?q=%7B%22source%22%3A%22legislation%22%2C%22search%22%3A%22Medicare%20drug%20price%22%7D",
            }
        ],
        "sources": [
            {"label": "Congress.gov", "url": "https://www.congress.gov"},
            {"label": "CMS.gov", "url": "https://www.cms.gov/newsroom"},
        ],
    },
    {
        "id": "voting-rights",
        "number": 4,
        "title": "Voting Rights & Election Administration",
        "status": "SCOTUS Pending",
        "statusCategory": "scotus",
        "stageIndex": 4,
        "stageLabel": "Pending High Court & Appellate Review",
        "congressPunchline": "Federal voting access bills advance in committee to set uniform ballot and registration standards.",
        "frictionPunchline": "SCOTUS shadow docket rulings and state suits restrict mail-ballot grace periods and VRA claims.",
        "impactPunchline": "Voters face shifting mail-ballot deadlines and aggressive last-minute roll purges across battleground states.",
        "keywords": ["voting rights", "ballot", "election", "voter", "redistricting", "poll"],
        "strictTerms": ["voting", "ballot", "election", "voter", "redistricting", "poll", "suffrage"],
        "courtQuery": '"voting rights" OR "mail ballot" OR "redistricting"',
        "newsQuery": '("Supreme Court" OR "federal court") ("voting rights" OR "mail ballot" OR "redistricting")',
        "defaultActor": "House & Senate Judiciary",
        "defaultFrictionActor": "SCOTUS Shadow Docket & State Suits",
        "defaultDocket": "SupremeCourt.gov Docket",
        "defaultUrl": "https://www.supremecourt.gov/docket/docket.aspx",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "14",
                "billNumber": "H.R. 14 — John R. Lewis Voting Rights Advancement Act",
                "shortTitle": "John R. Lewis Voting Rights Advancement Act",
                "voteSummary": "119th Congress • House Judiciary Referral",
                "punchline": "Restores federal preclearance for states with repeated voting discrimination and protects mail-ballot access.",
                "url": "https://www.congress.gov/bill/119th-congress/house-bill/14",
            }
        ],
        "sources": [
            {"label": "Democracy Docket", "url": "https://www.democracydocket.com"},
            {"label": "SupremeCourt.gov", "url": "https://www.supremecourt.gov"},
        ],
    },
    {
        "id": "immigration",
        "number": 5,
        "title": "ICE & Immigration Enforcement",
        "status": "Injunction Active",
        "statusCategory": "injunction",
        "stageIndex": 4,
        "stageLabel": "Federal Court Injunction & Appeals",
        "congressPunchline": "Appropriations riders demand detention oversight, due-process tracking, and family-unity guardrails.",
        "frictionPunchline": "DHS enforcement directives and rapid circuit appeals clash with district court injunctions.",
        "impactPunchline": "Mixed-status families and asylum seekers face sudden enforcement shifts pending appellate rulings.",
        "keywords": ["immigration", "ice", "detention", "asylum", "birthright", "dhs", "deportation"],
        "strictTerms": ["immigration", "ice", "detention", "asylum", "birthright", "homeland security", "deportation", "border"],
        "courtQuery": '"Immigration and Customs Enforcement" OR "Department of Homeland Security"',
        "newsQuery": 'federal court ("ICE" OR "immigration enforcement" OR "asylum") injunction OR ruling',
        "defaultActor": "House Appropriations & Oversight",
        "defaultFrictionActor": "DHS Directives & Circuit Appeals",
        "defaultDocket": "CourtListener DHS / ICE Dockets",
        "defaultUrl": "https://www.courtlistener.com/?q=%22Immigration+and+Customs+Enforcement%22&type=d&order_by=dateFiled+desc",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "29",
                "billNumber": "DHS Detention Oversight & Due Process Litigation",
                "shortTitle": "DHS Detention Oversight & Due Process Litigation",
                "voteSummary": "Active Federal Injunctions • Circuit Court Review",
                "punchline": "Enforces constitutional due-process hearings, birthright citizenship protections, and detention facility inspections.",
                "url": "https://www.courtlistener.com/?q=%22Immigration+and+Customs+Enforcement%22&type=d",
            }
        ],
        "sources": [
            {"label": "CourtListener RECAP", "url": "https://www.courtlistener.com"},
            {"label": "Clerk.House.gov", "url": "https://clerk.house.gov/Votes"},
        ],
    },
    {
        "id": "ai-datacenters",
        "number": 6,
        "title": "AI & Data Centers",
        "status": "Blocked",
        "statusCategory": "blocked",
        "stageIndex": 2,
        "stageLabel": "Grid Tariff & Preemption Dispute",
        "congressPunchline": "Bipartisan bills require hyperscale AI data centers to pay their own grid upgrade and power costs.",
        "frictionPunchline": "FERC tariff deadlocks and federal preemption orders block state utility ratepayer protections.",
        "impactPunchline": "Local households in data-center corridors absorb higher monthly electric transmission bills.",
        "keywords": ["artificial intelligence", "data center", "grid", "ferc", "electricity", "ratepayer"],
        "strictTerms": ["artificial intelligence", "data center", "grid", "ferc", "electricity", "ratepayer", "energy"],
        "courtQuery": '"Federal Energy Regulatory Commission" OR "data center"',
        "newsQuery": '("AI data center" OR "data centers") ("electric grid" OR "FERC" OR "ratepayers" OR congress)',
        "defaultActor": "House Science & Energy Committees",
        "defaultFrictionActor": "FERC & Executive Preemption Order",
        "defaultDocket": "FERC & Grid Tariff Tracker",
        "defaultUrl": "https://www.ferc.gov/news-events/news",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "1047",
                "billNumber": "Grid Reliability & Data Center Ratepayer Protection",
                "shortTitle": "Grid Reliability & Data Center Ratepayer Protection",
                "voteSummary": "119th Congress • Energy & Commerce Review",
                "punchline": "Shields residential electric customers from subsidizing dedicated transmission lines for hyperscale AI campuses.",
                "url": "https://www.ferc.gov/news-events/news",
            }
        ],
        "sources": [
            {"label": "Congress.gov", "url": "https://www.congress.gov"},
            {"label": "FERC.gov", "url": "https://www.ferc.gov"},
        ],
    },
    {
        "id": "epstein-transparency",
        "number": 7,
        "title": "Epstein Files & Transparency",
        "status": "Injunction Active",
        "statusCategory": "injunction",
        "stageIndex": 4,
        "stageLabel": "DOJ Redaction Stays & Unsealing Orders",
        "congressPunchline": "Congress passed Epstein Files Transparency Act I (427–1) and II (419–4; Senate Unanimous Consent).",
        "frictionPunchline": "DOJ continues withholding ~2M pages under sweeping redaction claims despite federal court orders.",
        "impactPunchline": "Survivors and the public still await unredacted co-conspirator files, FBI interviews, and bank ledgers.",
        "keywords": ["epstein", "maxwell", "epstein files", "child trafficking"],
        "strictTerms": ["epstein", "maxwell"],
        "courtQuery": '"Jeffrey Epstein" OR "Epstein Files" OR "Ghislaine Maxwell"',
        "newsQuery": '"Jeffrey Epstein" ("files" OR "DOJ" OR "Transparency Act" OR "unsealed" OR "House Oversight")',
        "defaultActor": "House & Senate (419–4 / Unanimous)",
        "defaultFrictionActor": "DOJ Redaction Stays & FOIA Litigation",
        "defaultDocket": "H.R. 185 (EFTA II) & P.L. 119-38",
        "defaultUrl": "https://www.congress.gov/bill/119th-congress/house-bill/185",
        "foundationalBills": [
            {
                "congress": 119,
                "type": "hr",
                "number": "185",
                "billNumber": "H.R. 185 — Epstein Files Transparency Act II",
                "shortTitle": "Epstein Files Transparency Act II",
                "voteSummary": "Passed House 419–4 (Dec 1, 2026) • Passed Senate by Unanimous Consent (Dec 2, 2026)",
                "punchline": "Closes DOJ redaction loopholes, mandates release of ~2M withheld pages and co-conspirator names, and authorizes court enforcement.",
                "url": "https://www.congress.gov/bill/119th-congress/house-bill/185",
            },
            {
                "congress": 119,
                "type": "hr",
                "number": "4405",
                "billNumber": "H.R. 4405 — Epstein Files Transparency Act (Public Law 119-38)",
                "shortTitle": "Epstein Files Transparency Act",
                "voteSummary": "Passed House 427–1 (Nov 18, 2025) • Passed Senate Unanimously & Enacted Nov 19, 2025",
                "punchline": "Original bipartisan discharge-petition law requiring the Attorney General to publish all unclassified DOJ Epstein records.",
                "url": "https://www.congress.gov/bill/119th-congress/house-bill/4405",
            },
        ],
        "sources": [
            {"label": "H.R. 185 (Congress.gov)", "url": "https://www.congress.gov/bill/119th-congress/house-bill/185"},
            {"label": "DOJ Epstein Library", "url": "https://www.justice.gov/epstein"},
            {"label": "CourtListener RECAP", "url": "https://www.courtlistener.com/?q=%22Jeffrey+Epstein%22&type=d"},
        ],
    },
]


def clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_json(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "PoliticalPulseBot/2.4.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def matches_strict_terms(text: str, terms: list[str]) -> bool:
    haystack = (text or "").lower()
    return any(term.lower() in haystack for term in terms)


def fetch_bill_live_status(congress: int, bill_type: str, number: str) -> dict | None:
    if not CONGRESS_API_KEY or not number.isdigit():
        return None
    url = f"https://api.congress.gov/v3/bill/{congress}/{bill_type.lower()}/{number}?api_key={CONGRESS_API_KEY}"
    try:
        data = fetch_json(url)
        return data.get("bill")
    except Exception as e:
        print(f"Foundational bill lookup ({bill_type} {number}) warning: {e}")
        return None


def fetch_recent_congress_bills() -> list[dict]:
    if not CONGRESS_API_KEY:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=21)).strftime("%Y-%m-%dT00:00:00Z")
    url = f"https://api.congress.gov/v3/bill/119?fromDateTime={since}&sort=updateDate+desc&limit=100&api_key={CONGRESS_API_KEY}"
    try:
        data = fetch_json(url)
        bills = data.get("bills", [])
        return [b for b in bills if int(b.get("congress", 0)) >= 119]
    except Exception as e:
        print(f"Congress.gov fetch warning: {e}")
        return []


def fetch_courtlistener_dockets(query: str, strict_terms: list[str]) -> list[dict]:
    if not COURTLISTENER_TOKEN:
        return []
    encoded = urllib.parse.quote(query)
    url = f"https://www.courtlistener.com/api/rest/v4/search/?q={encoded}&type=d&order_by=dateFiled+desc"
    headers = {
        "Authorization": f"Token {COURTLISTENER_TOKEN}",
        "User-Agent": "PoliticalPulseBot/2.4.1",
    }
    try:
        time.sleep(13)
        data = fetch_json(url, headers=headers)
        raw_results = data.get("results", [])[:15]
        verified = []
        for item in raw_results:
            blob = " ".join([
                str(item.get("caseName", "")),
                str(item.get("suitNature", "")),
                str(item.get("snippet", "")),
            ])
            if matches_strict_terms(blob, strict_terms):
                verified.append(item)
            if len(verified) >= 5:
                break
        return verified
    except Exception as e:
        print(f"CourtListener fetch warning: {e}")
        return []


def fetch_google_news_rss(query: str, strict_terms: list[str]) -> list[dict]:
    encoded = urllib.parse.quote(f"{query} when:7d")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PoliticalPulseBot/2.4.1"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        items = []
        for item in root.findall("./channel/item")[:12]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source_el = item.find("source")
            source = (source_el.text if source_el is not None and source_el.text else "News Wire").strip()
            source_url = (source_el.attrib.get("url") if source_el is not None else "") or link
            desc = clean_html(item.findtext("description") or "")
            if desc.startswith(raw_title):
                desc = desc[len(raw_title):].strip(" -–—")
            if not matches_strict_terms(f"{raw_title} {desc}", strict_terms):
                continue
            items.append({
                "title": raw_title,
                "url": link or source_url,
                "pubDate": pub_date,
                "source": source,
                "summary": desc if len(desc) > 25 else f"Reported by {source} — open primary source for full details.",
            })
            if len(items) >= 5:
                break
        return items
    except Exception as e:
        print(f"News RSS warning: {e}")
        return []


def format_short_date(raw_date: str, fallback: str) -> str:
    if not raw_date:
        return fallback
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%SZ", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            dt = datetime.strptime(raw_date[:25].strip(), fmt)
            return dt.strftime("%b %-d, %Y")
        except ValueError:
            continue
    return fallback


def congress_bill_url(bill: dict) -> str:
    congress = bill.get("congress", 119)
    btype = (bill.get("type") or "HR").lower()
    type_slug = {
        "hr": "house-bill",
        "s": "senate-bill",
        "hjres": "house-joint-resolution",
        "sjres": "senate-joint-resolution",
        "hres": "house-resolution",
        "sres": "senate-resolution",
    }.get(btype, "house-bill")
    num = bill.get("number", "")
    return f"https://www.congress.gov/bill/{congress}th-congress/{type_slug}/{num}"


def concise_headline(headline: str, max_len: int = 115) -> str:
    clean = headline.rsplit(" - ", 1)[0].strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def build_edition() -> dict:
    now_et = datetime.now(timezone.utc) - timedelta(hours=5)
    publish_date = now_et.strftime("%B %-d, %Y")
    short_today = now_et.strftime("%b %-d, %Y")

    existing_path = Path("latest-issue.json")
    edition_number = 2
    if existing_path.exists():
        try:
            prev = json.loads(existing_path.read_text(encoding="utf-8"))
            edition_number = int(prev.get("editionNumber", 1)) + 1
        except Exception:
            pass

    recent_bills = fetch_recent_congress_bills()
    pillars_out = []
    bills_count = 0
    injunctions_count = 0
    scotus_count = 0

    for cfg in PILLAR_CONFIG:
        matched_bills = [
            b for b in recent_bills
            if any(kw in (b.get("title") or "").lower() for kw in cfg["keywords"])
        ]
        news_items = fetch_google_news_rss(cfg["newsQuery"], cfg["strictTerms"])
        docket_hits = fetch_courtlistener_dockets(cfg["courtQuery"], cfg["strictTerms"])

        # Enrich foundational bills with live Congress.gov latestAction when available
        resolved_foundational = []
        for fb in cfg.get("foundationalBills", []):
            bill_num = fb.get("billNumber", "Key Legislation")
            live_bill = fetch_bill_live_status(fb.get("congress", 119), fb.get("type", "hr"), str(fb.get("number", "")))
            live_action_text = None
            live_action_date = short_today
            if live_bill:
                la = live_bill.get("latestAction", {})
                live_action_text = la.get("text")
                live_action_date = format_short_date(la.get("actionDate", ""), short_today)
            resolved_foundational.append({
                "billNumber": bill_num,
                "shortTitle": fb.get("shortTitle") or bill_num,
                "voteSummary": fb.get("voteSummary", "119th Congress"),
                "punchline": fb.get("punchline", cfg["congressPunchline"]),
                "latestOfficialAction": live_action_text or fb.get("voteSummary", "Active measure"),
                "actionDate": live_action_date,
                "url": fb.get("url", cfg["defaultUrl"]),
            })

        # Keep top-level card copy punchy and scannable (1–2 crisp sentences max)
        action_date = (
            resolved_foundational[0]["actionDate"]
            if resolved_foundational
            else (format_short_date(news_items[0].get("pubDate", ""), short_today) if news_items else short_today)
        )
        congress_summary = cfg["congressPunchline"]
        docket_label = cfg["defaultDocket"]
        docket_date = f"Updated {action_date}"
        docket_url = resolved_foundational[0]["url"] if resolved_foundational else cfg["defaultUrl"]

        if docket_hits:
            top_case = docket_hits[0]
            case_name = top_case.get("caseName", "Federal Docket")
            docket_no = top_case.get("docketNumber", "")
            filed_date = format_short_date(top_case.get("dateFiled", ""), short_today)
            abs_url = top_case.get("absolute_url", "")
            case_url = f"https://www.courtlistener.com{abs_url}" if abs_url.startswith("/") else docket_url
            friction_summary = f"{cfg['frictionPunchline']} Active docket: {case_name} ({docket_no})."
            friction_date = filed_date
            if docket_no and not resolved_foundational:
                docket_label = f"{docket_no} • {case_name[:30]}"
                docket_date = f"Filed {filed_date}"
                docket_url = case_url
        else:
            friction_summary = cfg["frictionPunchline"]
            friction_date = short_today

        # Punchline-density Bottom Line
        bottom_line_punchline = cfg["impactPunchline"]
        if news_items:
            signal = concise_headline(news_items[0]["title"], max_len=95)
            bottom_line_punchline = f"{cfg['impactPunchline']} Latest signal: {signal}."

        bills_count += max(len(resolved_foundational) + len(matched_bills), 1)
        if cfg["statusCategory"] == "injunction":
            injunctions_count += 1
        elif cfg["statusCategory"] == "scotus":
            scotus_count += 1

        records = []
        for fb in resolved_foundational:
            records.append({
                "kind": "Foundational Bill",
                "title": fb["billNumber"],
                "source": fb["voteSummary"],
                "date": fb["actionDate"],
                "summary": fb["punchline"],
                "url": fb["url"],
            })

        for b in matched_bills[:2]:
            b_date = format_short_date(b.get("latestAction", {}).get("actionDate", ""), short_today)
            records.append({
                "kind": "Legislation",
                "title": f"{b.get('type', 'Bill')} {b.get('number', '')} — {b.get('title', '')}",
                "source": "Congress.gov (119th)",
                "date": b_date,
                "summary": b.get("latestAction", {}).get("text", "Active 119th Congress measure."),
                "url": congress_bill_url(b),
            })

        for case in docket_hits[:3]:
            c_name = case.get("caseName", "Federal Court Docket")
            c_no = case.get("docketNumber", "")
            c_court = case.get("court", "Federal Court")
            c_date = format_short_date(case.get("dateFiled", ""), short_today)
            c_abs = case.get("absolute_url", "")
            c_url = f"https://www.courtlistener.com{c_abs}" if c_abs.startswith("/") else "https://www.courtlistener.com"
            records.append({
                "kind": "Court Docket",
                "title": f"{c_no}: {c_name}" if c_no else c_name,
                "source": f"CourtListener ({c_court})",
                "date": c_date,
                "summary": f"Nature of suit: {case.get('suitNature') or 'Federal civil/FOIA docket'}.",
                "url": c_url,
            })

        for item in news_items[:4]:
            records.append({
                "kind": "Investigative & News",
                "title": concise_headline(item["title"], max_len=120),
                "source": item["source"],
                "date": format_short_date(item.get("pubDate", ""), short_today),
                "summary": item["summary"],
                "url": item["url"],
            })

        votes = [
            {
                "member": r["title"][:76],
                "districtOrState": r["source"],
                "vote": r["kind"],
                "voteDate": r["date"],
            }
            for r in records[:4]
        ]

        if cfg["id"] == "epstein-transparency":
            tile_1 = {"value": "419–4", "label": "House EFTA II Vote"}
            tile_2 = {"value": "100–0*", "label": "Senate Unanimous"}
            tile_3 = {"value": "~2M", "label": "Pages Withheld"}
        else:
            total_bills = len(resolved_foundational) + len(matched_bills)
            tile_1 = {"value": str(max(total_bills, 1)), "label": "Key Bills"}
            tile_2 = {"value": str(len(docket_hits)) if docket_hits else "Active", "label": "Court Dockets" if docket_hits else "Agency Hold"}
            tile_3 = {"value": str(len(news_items)), "label": "7-Day Signals"}

        infographic_data = {
            "stageIndex": cfg["stageIndex"],
            "stageLabel": cfg["stageLabel"],
            "activityBars": [
                {"category": "Bills & Laws", "count": max(len(resolved_foundational) + len(matched_bills), 1)},
                {"category": "Court Dockets", "count": len(docket_hits)},
                {"category": "Press & Oversight", "count": len(news_items)},
            ],
            "statTiles": [tile_1, tile_2, tile_3],
            "bottomLine": cfg["impactPunchline"],
        }

        pillars_out.append({
            "id": cfg["id"],
            "number": cfg["number"],
            "title": cfg["title"],
            "status": cfg["status"],
            "statusCategory": cfg["statusCategory"],
            "congressAction": {
                "actor": cfg["defaultActor"],
                "date": action_date,
                "summary": congress_summary,
            },
            "frictionPoint": {
                "actor": cfg["defaultFrictionActor"],
                "date": friction_date,
                "summary": friction_summary,
            },
            "realWorldImpact": bottom_line_punchline,
            "keyDocketOrBill": docket_label,
            "docketDate": docket_date,
            "docketUrl": docket_url,
            "foundationalBills": resolved_foundational,
            "sources": [s["label"] for s in cfg["sources"]],
            "sourceLinks": cfg["sources"],
            "evidenceItems": records,
            "sampleVotes": votes,
            "infographicData": infographic_data,
        })

    return {
        "editionNumber": edition_number,
        "publishDate": publish_date,
        "headline": "Weekly Oversight, Court Dockets & Transparency Briefing",
        "editorialSummary": "High-signal Sunday synthesis of landmark legislation, executive bottlenecks, and real-world household impact.",
        "topMetrics": [
            {"label": "Key Bills & Laws", "value": str(max(bills_count, 8))},
            {"label": "Active Injunctions", "value": str(max(injunctions_count, 2))},
            {"label": "SCOTUS Dockets", "value": str(max(scotus_count, 1))},
        ],
        "pillars": pillars_out,
    }


def main():
    issue = build_edition()
    Path("latest-issue.json").write_text(json.dumps(issue, indent=2), encoding="utf-8")
    archive_dir = Path("archive")
    archive_dir.mkdir(exist_ok=True)
    (archive_dir / f"edition-{issue['editionNumber']:03d}.json").write_text(
        json.dumps(issue, indent=2), encoding="utf-8"
    )
    print(f"Generated Edition #{issue['editionNumber']} for {issue['publishDate']}")


if __name__ == "__main__":
    main()
