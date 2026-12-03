import os
import re
import time
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path

import requests
from dotenv import load_dotenv
from pypdf import PdfReader
from supabase import create_client

HEADERS = {
    "User-Agent": "ExamoraBot/0.1",
    "Referer": "https://ssc.gov.in/",
}
DATE_RANGE_PATTERN = re.compile(
    r"\b(\d{2})\.(\d{2})\.(\d{4})\s+to\s+(\d{2})\.(\d{2})\.(\d{4})\b",
    re.IGNORECASE,
)
SINGLE_DATE_PATTERN = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
RECEIPT_DATE_PHRASE = re.compile(
    r"last date and time for receipt", re.IGNORECASE
)
MONTH_RANGE_PATTERN = re.compile(
    r"\bFROM\s+(\d{1,2})\s+([A-Z]{3})\b.*?\bTO\s+(\d{1,2})\s+([A-Z]{3})\s+(\d{2})\b",
    re.IGNORECASE,
)


def parse_date_range(text):
    date_ranges = list(DATE_RANGE_PATTERN.finditer(text))
    if date_ranges:
        preferred_ranges = []
        for match in date_ranges:
            preceding = text[max(0, match.start() - 120) : match.start()].lower()
            if (
                "application" in preceding
                and ("submission" in preceding or "dates for" in preceding)
            ):
                preferred_ranges.append(match)
        match = preferred_ranges[0] if preferred_ranges else date_ranges[0]
        try:
            start_date = date(
                int(match.group(3)), int(match.group(2)), int(match.group(1))
            )
            range_last_date = date(
                int(match.group(6)), int(match.group(5)), int(match.group(4))
            )
        except ValueError:
            return None, None, True, "A"

        if range_last_date < start_date:
            return None, None, True, "A"

        last_date = range_last_date
        needs_review = False
        for phrase in RECEIPT_DATE_PHRASE.finditer(text):
            receipt_match = SINGLE_DATE_PATTERN.search(
                text[phrase.end() : phrase.end() + 150]
            )
            if receipt_match:
                try:
                    receipt_date = date(
                        int(receipt_match.group(3)),
                        int(receipt_match.group(2)),
                        int(receipt_match.group(1)),
                    )
                except ValueError:
                    continue
                if receipt_date != range_last_date:
                    last_date = receipt_date
                    needs_review = True
                break

        return start_date.isoformat(), last_date.isoformat(), needs_review, "A"

    match = MONTH_RANGE_PATTERN.search(text)
    if match:
        start_day, start_month, last_day, last_month, short_year = match.groups()
        year = 2000 + int(short_year)
        try:
            last_date = datetime.strptime(
                f"{last_day} {last_month} {year}", "%d %b %Y"
            ).date()
            start_date = datetime.strptime(
                f"{start_day} {start_month} {year}", "%d %b %Y"
            ).date()
            if start_date > last_date:
                start_date = datetime.strptime(
                    f"{start_day} {start_month} {year - 1}", "%d %b %Y"
                ).date()
        except ValueError:
            return None, None, True, "B"
        return start_date.isoformat(), last_date.isoformat(), False, "B"

    return None, None, True, "none"


def job_title(headline):
    title = " ".join(headline.split())
    letters = [character for character in title if character.isalpha()]
    if letters and sum(character.isupper() for character in letters) > len(letters) / 2:
        title = title.title()
    return title


def job_category(headline):
    normalized = headline.lower()
    if "coast guard" in normalized:
        return "Defence"
    if any(term in normalized for term in ("delhi police", "capf", "central armed police")):
        return "Police"
    return "SSC"


def extract_application_text(pdf_url):
    response = requests.get(pdf_url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    reader = PdfReader(BytesIO(response.content))
    text = " ".join(
        " ".join((page.extract_text() or "").split())
        for page in reader.pages[:3]
    )
    return " ".join(text.split())


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_secret_key = os.getenv("SUPABASE_SECRET_KEY")
    if not supabase_url or not supabase_secret_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env.")
    if supabase_secret_key == "PASTE_SECRET_KEY_HERE":
        raise RuntimeError(
            "Replace the SUPABASE_SECRET_KEY placeholder in .env before running."
        )

    supabase = create_client(supabase_url, supabase_secret_key)
    response = (
        supabase.table("notices")
        .select("id,headline,pdf_url,published_at")
        .eq("kind", "recruitment")
        .eq("processed", False)
        .not_.is_("pdf_url", "null")
        .order("published_at", desc=True)
        .execute()
    )
    notices = response.data or []

    results = []
    saved_count = 0
    for index, notice in enumerate(notices):
        if index:
            time.sleep(2)
        headline = notice.get("headline") or ""
        try:
            text = extract_application_text(notice["pdf_url"])
            start_date, last_date, needs_review, matched_pattern = parse_date_range(
                text
            )
            row = {
                "title": job_title(headline),
                "org": "Staff Selection Commission",
                "category": job_category(headline),
                "source": "ssc.gov.in",
                "source_url": notice["pdf_url"],
                "start_date": start_date,
                "last_date": last_date,
                "needs_review": needs_review,
                "last_seen": datetime.now(timezone.utc).isoformat(),
            }
            supabase.table("jobs").upsert(row, on_conflict="source_url").execute()
            supabase.table("notices").update({"processed": True}).eq(
                "id", notice["id"]
            ).execute()
            saved_count += 1
            results.append(
                (row["title"], start_date, last_date, needs_review, matched_pattern)
            )
        except Exception as error:
            print(f"Failed to process notice {headline!r}: {error}")

    print(
        f"{'Title':<60} {'Start date':<12} {'Last date':<12} "
        f"{'Review':<6} {'Pattern':<7} Status"
    )
    print("-" * 110)
    today = date.today()
    for title, start_date, last_date, needs_review, matched_pattern in results:
        if needs_review:
            status = "NEEDS REVIEW"
        else:
            status = "OPEN" if date.fromisoformat(last_date) >= today else "CLOSED"
        review = "YES" if needs_review else ""
        print(
            f"{title:<60.60} {start_date or '-':<12} {last_date or '-':<12} "
            f"{review:<6} {matched_pattern:<7} {status}"
        )
    print(f"\nSummary: {saved_count} jobs upserted; {len(notices) - saved_count} failed.")


if __name__ == "__main__":
    main()
