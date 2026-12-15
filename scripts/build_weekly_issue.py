# ==============================================================================
# FILE: scripts/build_weekly_issue.py
# PROJECT: Political Pulse (https://github.com/zoomexperts/polticial_pulse)
# PURPOSE: Automated Sunday data pipeline that queries Congress.gov, CourtListener,
#          and investigative news feeds across the 7 civic pillars and outputs
#          latest-issue.json + numbered archive snapshots.
# VERSION: 2.3 (Structured infographicData, stage pipeline & dynamic takeaways)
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
        "keywords": ["price gouging", "junk fee", "antitrust", "grocery", "consolidation", "consumer protection"],
        "strictTerms": ["price gouging", "junk fee", "antitrust", "grocery", "merger", "ftc", "consumer", "monopoly"],
        "courtQuery": '"antitrust" OR "price gouging" OR "Federal Trade Commission"',
        "newsQuery": '"price gouging" OR "junk fees" OR antitrust congress',
        "defaultActor": "House Oversight & Commerce",
        "defaultFrictionActor": "OMB & Executive Veto Threat",
        "defaultImpact": "Households remain exposed to elevated corporate surcharges and concentrated consumer pricing.",
        "defaultDocket": "Congress.gov Active Tracker",
        "defaultUrl": "https://www.congress.gov/search?q=%7B%22source%22%3A%22legislation%22%7D",
        "sources": [
            {"label": "Congress.gov", "url": "https://www.congress.gov"},
            {"label": "Clerk.House.gov", "url": "https://clerk.house.gov/Votes"},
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
        "keywords": ["ethics", "subpoena", "conflict of interest", "procurement", "emoluments", "inspector general", "whistleblower"],
        "strictTerms": ["ethics", "subpoena", "conflict of interest", "emoluments", "inspector general", "whistleblower", "oversight", "corruption", "foia"],
        "courtQuery": '"Freedom of Information Act" AND ("White House" OR "Office of Management and Budget" OR "Department of Justice")',
        "newsQuery": '"oversight" ("corruption" OR "conflict of interest" OR "subpoena" OR "pay-to-play") administration',
        "defaultActor": "House Judiciary & Oversight",
        "defaultFrictionActor": "DOJ & Executive Privilege Resistance",
        "defaultImpact": "Sole-source federal contracts, donor-linked regulatory decisions, and ethics waivers face delayed public accountability.",
        "defaultDocket": "House Oversight & FOIA Tracker",
        "defaultUrl": "https://oversightdemocrats.house.gov/news",
        "sources": [
            {"label": "House Oversight", "url": "https://oversightdemocrats.house.gov/news"},
            {"label": "American Oversight", "url": "https://www.americanoversight.org/litigation"},
            {"label": "Congress.gov", "url": "https://www.congress.gov"},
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
        "keywords": ["medicaid", "medicare", "insulin", "drug price", "aca", "healthcare", "prescription"],
        "strictTerms": ["medicaid", "medicare", "insulin", "drug", "aca", "affordable care", "prescription", "health"],
        "courtQuery": '"Medicaid" OR "Centers for Medicare"',
        "newsQuery": 'congress ("Medicaid" OR "Medicare" OR "drug prices" OR "ACA")',
        "defaultActor": "House Energy & Commerce",
        "defaultFrictionActor": "HHS / CMS Administrative Delays",
        "defaultImpact": "Eligible patients face ongoing coverage redetermination hurdles and higher out-of-pocket prescription costs.",
        "defaultDocket": "HHS / CMS Federal Register",
        "defaultUrl": "https://www.federalregister.gov/agencies/centers-for-medicare-medicaid-services",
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
        "keywords": ["voting rights", "ballot", "election", "voter", "redistricting", "poll"],
        "strictTerms": ["voting", "ballot", "election", "voter", "redistricting", "poll", "suffrage"],
        "courtQuery": '"voting rights" OR "mail ballot" OR "redistricting"',
        "newsQuery": '("Supreme Court" OR "federal court") ("voting rights" OR "mail ballot" OR "redistricting")',
        "defaultActor": "House & Senate Judiciary",
        "defaultFrictionActor": "SCOTUS Shadow Docket & State Suits",
        "defaultImpact": "Mail-ballot receipt windows and voter-roll challenge rules remain unsettled across key battleground states.",
        "defaultDocket": "SupremeCourt.gov Emergency Docket",
        "defaultUrl": "https://www.supremecourt.gov/docket/docket.aspx",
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
        "keywords": ["immigration", "ice", "detention", "asylum", "birthright", "dhs", "deportation"],
        "strictTerms": ["immigration", "ice", "detention", "asylum", "birthright", "homeland security", "deportation", "border"],
        "courtQuery": '"Immigration and Customs Enforcement" OR "Department of Homeland Security"',
        "newsQuery": 'federal court ("ICE" OR "immigration enforcement" OR "asylum") injunction OR ruling',
        "defaultActor": "House Appropriations & Oversight",
        "defaultFrictionActor": "DHS Directives & Circuit Appeals",
        "defaultImpact": "Mixed-status families and asylum applicants face rapid enforcement shifts pending federal appellate rulings.",
        "defaultDocket": "CourtListener DHS / ICE Dockets",
        "defaultUrl": "https://www.courtlistener.com/?q=%22Immigration+and+Customs+Enforcement%22&type=d&order_by=dateFiled+desc",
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
        "keywords": ["artificial intelligence", "data center", "grid", "ferc", "electricity", "ratepayer"],
        "strictTerms": ["artificial intelligence", "data center", "grid", "ferc", "electricity", "ratepayer", "energy"],
        "courtQuery": '"Federal Energy Regulatory Commission" OR "data center"',
        "newsQuery": '("AI data center" OR "data centers") ("electric grid" OR "FERC" OR "ratepayers" OR congress)',
        "defaultActor": "House Science & Energy Committees",
        "defaultFrictionActor": "FERC & Executive Preemption Order",
        "defaultImpact": "Residential ratepayers in high-growth data-center corridors face rising utility transmission surcharges.",
        "defaultDocket": "FERC & Congress.gov Tracker",
        "defaultUrl": "https://www.ferc.gov/news-events/news",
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
        "keywords": ["epstein", "maxwell", "epstein files", "child trafficking"],
        "strictTerms": ["epstein", "maxwell"],
        "courtQuery": '"Jeffrey Epstein" OR "Epstein Files" OR "Ghislaine Maxwell"',
        "newsQuery": '"Jeffrey Epstein" ("files" OR "DOJ" OR "Transparency Act" OR "unsealed" OR "House Oversight")',
        "defaultActor": "Congress & House Oversight",
        "defaultFrictionActor": "DOJ Redaction Stays & FOIA Litigation",
        "defaultImpact": "Survivors and the public await release of roughly 2 million withheld pages, unredacted co-conspirator records, and financial ledgers.",
        "defaultDocket": "Justice.gov/epstein & EFTA II",
        "defaultUrl": "https://www.justice.gov/epstein",
        "sources": [
            {"label": "DOJ Epstein Library", "url": "https://www.justice.gov/epstein"},
            {"label": "CourtListener RECAP", "url": "https://www.courtlistener.com/?q=%22Jeffrey+Epstein%22&type=d"},
            {"label": "House Oversight", "url": "https://oversightdemocrats.house.gov"},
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
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "PoliticalPulseBot/2.3"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def matches_strict_terms(text: str, terms: list[str]) -> bool:
    haystack = (text or "").lower()
    return any(term.lower() in haystack for term in terms)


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
        "User-Agent": "PoliticalPulseBot/2.3",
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
        req = urllib.request.Request(url, headers={"User-Agent": "PoliticalPulseBot/2.3"})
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
                "summary": desc if len(desc) > 25 else f"Reported by {source} — click Open Primary Source to read full investigative coverage.",
            })
            if len(items) >= 6:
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


def clean_headline_for_takeaway(headline: str) -> str:
    # Strip trailing " - Outlet Name" from Google News titles
    parts = headline.rsplit(" - ", 1)
    return parts[0].strip() if len(parts) == 2 else headline.strip()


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
        matched_bill = matched_bills[0] if matched_bills else None

        news_items = fetch_google_news_rss(cfg["newsQuery"], cfg["strictTerms"])
        docket_hits = fetch_courtlistener_dockets(cfg["courtQuery"], cfg["strictTerms"])

        if matched_bill:
            bills_count += 1
            bill_type = matched_bill.get("type", "H.R.")
            bill_num = matched_bill.get("number", "")
            latest_action = matched_bill.get("latestAction", {})
            action_text = latest_action.get("text") or matched_bill.get("title", "")
            action_date = format_short_date(latest_action.get("actionDate", ""), short_today)
            congress_summary = f"{bill_type} {bill_num} ({matched_bill.get('title', '')}): {action_text}"
            docket_label = f"{bill_type} {bill_num}"
            docket_date = f"Updated {action_date}"
            docket_url = congress_bill_url(matched_bill)
        else:
            bills_count += 1
            action_date = format_short_date(news_items[0].get("pubDate", ""), short_today) if news_items else short_today
            top_headline = news_items[0]["title"] if news_items else cfg["defaultImpact"]
            congress_summary = f"Committee & oversight tracking: {top_headline}"
            docket_label = cfg["defaultDocket"]
            docket_date = f"Tracked {short_today}"
            docket_url = news_items[0]["url"] if news_items else cfg["defaultUrl"]

        if docket_hits:
            top_case = docket_hits[0]
            case_name = top_case.get("caseName", "Federal Docket")
            docket_no = top_case.get("docketNumber", "")
            court_name = top_case.get("court", "Federal Court")
            filed_date = format_short_date(top_case.get("dateFiled", ""), short_today)
            abs_url = top_case.get("absolute_url", "")
            case_url = f"https://www.courtlistener.com{abs_url}" if abs_url.startswith("/") else cfg["defaultUrl"]
            friction_summary = f"Active litigation in {case_name} ({docket_no}, {court_name}) testing executive compliance and disclosure."
            friction_date = filed_date
            if docket_no:
                docket_label = f"{docket_no} • {case_name[:34]}"
                docket_date = f"Filed {filed_date}"
                docket_url = case_url
        elif len(news_items) > 1:
            friction_summary = f"Latest development ({news_items[1]['source']}): {news_items[1]['title']}"
            friction_date = format_short_date(news_items[1].get("pubDate", ""), short_today)
        else:
            friction_summary = "Executive agency review, redaction disputes, and court stays continue to slow implementation."
            friction_date = short_today

        # Synthesize a dynamic bottom-line takeaway from this week's top signal
        if news_items:
            clean_lead = clean_headline_for_takeaway(news_items[0]["title"])
            dynamic_impact = f"{cfg['defaultImpact']} This week: {clean_lead}."
        else:
            dynamic_impact = cfg["defaultImpact"]

        if cfg["statusCategory"] == "injunction":
            injunctions_count += 1
        elif cfg["statusCategory"] == "scotus":
            scotus_count += 1

        records = []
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
                "summary": f"Nature of suit: {case.get('suitNature') or 'Federal civil/FOIA docket'}. Assigned judge: {case.get('assignedTo') or 'See docket'}.",
                "url": c_url,
            })

        for item in news_items[:5]:
            records.append({
                "kind": "Investigative & News",
                "title": item["title"],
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

        # Build structured infographic data for Swift Charts & Bento stat cards
        bill_stat = str(len(matched_bills)) if matched_bills else "119th"
        bill_sub = "Active Bills" if matched_bills else "Congress Track"
        docket_stat = str(len(docket_hits)) if docket_hits else "Active"
        docket_sub = "Court Dockets" if docket_hits else "Agency Review"
        report_stat = str(len(news_items))
        report_sub = "7-Day Reports"

        infographic_data = {
            "stageIndex": cfg["stageIndex"],
            "stageLabel": cfg["stageLabel"],
            "activityBars": [
                {"category": "Bills & Rules", "count": max(len(matched_bills), 1)},
                {"category": "Court Dockets", "count": len(docket_hits)},
                {"category": "Press & Oversight", "count": len(news_items)},
            ],
            "statTiles": [
                {"value": bill_stat, "label": bill_sub},
                {"value": docket_stat, "label": docket_sub},
                {"value": report_stat, "label": report_sub},
            ],
            "bottomLine": dynamic_impact,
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
            "realWorldImpact": dynamic_impact,
            "keyDocketOrBill": docket_label,
            "docketDate": docket_date,
            "docketUrl": docket_url,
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
        "editorialSummary": "Automated Sunday synthesis of congressional legislation, administration ethics inquiries, Epstein document disclosures, and federal court rulings.",
        "topMetrics": [
            {"label": "Bills & Trackers", "value": str(max(bills_count, 7))},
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
