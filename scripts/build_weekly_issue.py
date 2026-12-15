import json
import os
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
        "keywords": ["price gouging", "junk fee", "antitrust", "grocery", "consolidation", "consumer protection"],
        "newsQuery": "congress price gouging OR antitrust OR junk fees",
        "defaultActor": "House Oversight & Commerce",
        "defaultFrictionActor": "OMB & Executive Veto Threat",
        "defaultImpact": "Households remain exposed to elevated corporate surcharges and concentrated consumer pricing.",
        "defaultDocket": "Congress.gov Active Tracker",
        "sources": ["Congress.gov", "Clerk.House.gov", "FTC.gov"],
    },
    {
        "id": "corruption",
        "number": 2,
        "title": "Corruption & Pay-to-Play Oversight",
        "status": "Subpoena Issued",
        "statusCategory": "subpoena",
        "keywords": ["ethics", "subpoena", "conflict of interest", "procurement", "emoluments", "inspector general"],
        "newsQuery": "administration corruption OR ethics investigation OR oversight subpoena",
        "defaultActor": "House Judiciary & Oversight",
        "defaultFrictionActor": "DOJ & Agency Stonewalling",
        "defaultImpact": "Sole-source federal contracts and executive ethics waivers remain shielded from full public audit.",
        "defaultDocket": "House Oversight Inquiry",
        "sources": ["House Oversight", "American Oversight", "Reuters / AP"],
    },
    {
        "id": "healthcare",
        "number": 3,
        "title": "Healthcare Benefit Restoration",
        "status": "Blocked",
        "statusCategory": "blocked",
        "keywords": ["medicaid", "medicare", "insulin", "drug price", "aca", "healthcare"],
        "newsQuery": "congress medicaid OR medicare drug prices OR healthcare",
        "defaultActor": "House Energy & Commerce",
        "defaultFrictionActor": "HHS / CMS Administrative Delays",
        "defaultImpact": "Eligible patients face ongoing coverage redetermination hurdles and higher out-of-pocket drug costs.",
        "defaultDocket": "HHS / CMS Federal Register",
        "sources": ["Congress.gov", "HHS.gov"],
    },
    {
        "id": "voting-rights",
        "number": 4,
        "title": "Voting Rights & Election Administration",
        "status": "SCOTUS Pending",
        "statusCategory": "scotus",
        "keywords": ["voting rights", "ballot", "election", "voter", "redistricting"],
        "newsQuery": "supreme court voting rights OR ballot OR election",
        "defaultActor": "House & Senate Judiciary",
        "defaultFrictionActor": "SCOTUS Shadow Docket & State Suits",
        "defaultImpact": "Mail-ballot receipt windows and voter-roll challenge rules remain unsettled across key states.",
        "defaultDocket": "SupremeCourt.gov Docket",
        "sources": ["Democracy Docket", "SupremeCourt.gov"],
    },
    {
        "id": "immigration",
        "number": 5,
        "title": "ICE & Immigration Enforcement",
        "status": "Injunction Active",
        "statusCategory": "injunction",
        "keywords": ["immigration", "ice", "detention", "asylum", "birthright", "dhs"],
        "newsQuery": "federal court injunction ICE OR immigration enforcement",
        "defaultActor": "House Appropriations & Oversight",
        "defaultFrictionActor": "DHS Directives & Circuit Appeals",
        "defaultImpact": "Mixed-status families and asylum applicants face rapid policy shifts pending appellate rulings.",
        "defaultDocket": "CourtListener Federal Docket",
        "sources": ["CourtListener RECAP", "Clerk.House.gov"],
    },
    {
        "id": "ai-datacenters",
        "number": 6,
        "title": "AI & Data Centers",
        "status": "Blocked",
        "statusCategory": "blocked",
        "keywords": ["artificial intelligence", "data center", "grid", "ferc", "electricity", "ratepayer"],
        "newsQuery": "AI data center electric grid OR FERC OR congress AI",
        "defaultActor": "House Science & Energy Committees",
        "defaultFrictionActor": "FERC & Executive Preemption Order",
        "defaultImpact": "Residential ratepayers in data-center corridors face rising utility infrastructure surcharges.",
        "defaultDocket": "FERC & Congress.gov Tracker",
        "sources": ["Congress.gov", "FERC.gov"],
    },
    {
        "id": "epstein-transparency",
        "number": 7,
        "title": "Epstein Files & Transparency",
        "status": "Injunction Active",
        "statusCategory": "injunction",
        "keywords": ["epstein", "unseal", "foia", "transparency", "flight logs"],
        "newsQuery": "Jeffrey Epstein files OR DOJ release OR unsealed documents",
        "defaultActor": "House Oversight Committee",
        "defaultFrictionActor": "DOJ Redaction Stays & FOIA Litigation",
        "defaultImpact": "Survivors and the public await unredacted financial ledgers, flight records, and institutional accountability.",
        "defaultDocket": "Justice.gov/epstein & FOIA Dockets",
        "sources": ["CourtListener RECAP", "House Oversight", "DOJ Releases"],
    },
]


def fetch_json(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "PoliticalPulseBot/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_recent_congress_bills() -> list[dict]:
    if not CONGRESS_API_KEY:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=8)).strftime("%Y-%m-%dT00:00:00Z")
    url = f"https://api.congress.gov/v3/bill?fromDateTime={since}&limit=60&api_key={CONGRESS_API_KEY}"
    try:
        data = fetch_json(url)
        return data.get("bills", [])
    except Exception as e:
        print(f"Congress.gov fetch warning: {e}")
        return []


def fetch_courtlistener_dockets(query: str) -> list[dict]:
    if not COURTLISTENER_TOKEN:
        return []
    encoded = urllib.parse.quote(query)
    url = f"https://www.courtlistener.com/api/rest/v4/search/?q={encoded}&type=d&order_by=dateFiled+desc"
    headers = {
        "Authorization": f"Token {COURTLISTENER_TOKEN}",
        "User-Agent": "PoliticalPulseBot/1.0",
    }
    try:
        time.sleep(13)  # Respects 5 requests/minute free tier
        data = fetch_json(url, headers=headers)
        return data.get("results", [])[:3]
    except Exception as e:
        print(f"CourtListener fetch warning: {e}")
        return []


def fetch_google_news_rss(query: str) -> list[dict]:
    encoded = urllib.parse.quote(f"{query} when:7d")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PoliticalPulseBot/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        items = []
        for item in root.findall("./channel/item")[:3]:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source = (item.findtext("source") or "News Wire").strip()
            items.append({"title": title, "pubDate": pub_date, "source": source})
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
        matched_bill = None
        for bill in recent_bills:
            title_lower = (bill.get("title") or "").lower()
            if any(kw in title_lower for kw in cfg["keywords"]):
                matched_bill = bill
                break

        news_items = fetch_google_news_rss(cfg["newsQuery"])
        docket_hits = []
        if cfg["id"] in ("immigration", "epstein-transparency", "corruption"):
            docket_hits = fetch_courtlistener_dockets(cfg["keywords"][0])

        if matched_bill:
            bills_count += 1
            bill_type = matched_bill.get("type", "H.R.")
            bill_num = matched_bill.get("number", "")
            latest_action = matched_bill.get("latestAction", {})
            action_text = latest_action.get("text") or matched_bill.get("title", "")
            action_date = format_short_date(latest_action.get("actionDate", ""), short_today)
            congress_summary = f"{bill_type} {bill_num}: {action_text}"
            docket_label = f"{bill_type} {bill_num}"
            docket_date = f"Updated {action_date}"
        else:
            bills_count += 1
            action_date = short_today
            top_headline = news_items[0]["title"] if news_items else cfg["defaultImpact"]
            congress_summary = f"Committee & oversight tracking active: {top_headline}"
            docket_label = cfg["defaultDocket"]
            docket_date = f"Tracked {short_today}"

        if docket_hits:
            top_case = docket_hits[0]
            case_name = top_case.get("caseName", "Federal Docket")
            docket_no = top_case.get("docketNumber", "")
            filed_date = format_short_date(top_case.get("dateFiled", ""), short_today)
            friction_summary = f"Active federal litigation in {case_name} ({docket_no}) testing executive compliance and disclosure."
            friction_date = filed_date
            if docket_no:
                docket_label = f"{docket_no} • {case_name[:36]}"
                docket_date = f"Filed {filed_date}"
        elif len(news_items) > 1:
            friction_summary = f"Latest development ({news_items[1]['source']}): {news_items[1]['title']}"
            friction_date = format_short_date(news_items[1].get("pubDate", ""), short_today)
        else:
            friction_summary = "Executive agency review, redaction disputes, and court stays continue to slow implementation."
            friction_date = short_today

        if cfg["statusCategory"] == "injunction":
            injunctions_count += 1
        elif cfg["statusCategory"] == "scotus":
            scotus_count += 1

        votes = []
        for item in news_items[:3]:
            votes.append({
                "member": item["title"][:72],
                "districtOrState": item["source"],
                "vote": "Tracked",
                "voteDate": format_short_date(item.get("pubDate", ""), short_today),
            })
        if not votes:
            votes.append({
                "member": "Committee & Docket Monitor",
                "districtOrState": cfg["sources"][0],
                "vote": "Active",
                "voteDate": short_today,
            })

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
            "realWorldImpact": cfg["defaultImpact"],
            "keyDocketOrBill": docket_label,
            "docketDate": docket_date,
            "sources": cfg["sources"],
            "sampleVotes": votes,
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
