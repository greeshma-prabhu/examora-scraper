import os
import time
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from supabase import create_client

MAX_PAGES = 5
API_URL = "https://ssc.gov.in/api/general-website/portal/notice-boards"
HEADERS = {
    "User-Agent": "ExamoraBot/0.1 (contact: your-email-here)",
    "Referer": "https://ssc.gov.in/",
    "Accept": "application/json",
}
ATTRIBUTES = (
    "id,headline,examId,contentType,redirectUrl,startDate,endDate,language,"
    "createdAt"
)
KIND_RULES = [
    (("limited departmental",), "departmental"),
    (
        ("tender", "request for proposal", "rfp", "engagement of", "consultant", "service provider"),
        "admin",
    ),
    (("tentative vacanc",), "vacancy"),
    (
        (
            "cancellation notice",
            "corrigendum",
            "addendum",
            "advisory",
            "important notice",
            "reschedul",
            "postpone",
        ),
        "advisory",
    ),
    (
        ("admit card", "city of examination", "city intimation", "city live"),
        "admit_card",
    ),
    (("answer key",), "answer_key"),
    (
        ("uploading marks", "result", "declaration of", "score card"),
        "result",
    ),
    (
        (
            "calling options",
            "preference",
            "identity verification",
            "document verification",
        ),
        "candidate_process",
    ),
    (("notification for recruitment", "recruitment of"), "recruitment"),
    (("notice of",), "recruitment"),
]


def notice_kind(headline):
    normalized = headline.strip().lower()
    for keywords, kind in KIND_RULES:
        for keyword in keywords:
            matches = (
                normalized.startswith(keyword)
                if keyword == "notice of"
                else keyword in normalized
            )
            if matches:
                return kind
    return "other"


def fetch_notice_rows():
    rows = []
    for page in range(1, MAX_PAGES + 1):
        response = requests.get(
            API_URL,
            params={
                "page": page,
                "limit": 10,
                "contentType": "notice-boards",
                "key": "createdAt",
                "order": "DESC",
                "isAttachment": "true",
                "language": "english",
                "attributes": ATTRIBUTES,
            },
            headers=HEADERS,
            timeout=30,
        )
        try:
            payload = response.json()
        except requests.exceptions.JSONDecodeError as error:
            raise RuntimeError(
                f"SSC API returned invalid JSON: {response.text}"
            ) from error

        if not isinstance(payload, dict) or payload.get("statusCode") != "200":
            raise RuntimeError(
                f"SSC API returned an unsuccessful response: {response.text}"
            )
        data = payload.get("data")
        if not isinstance(data, list):
            raise RuntimeError(f"SSC API response data is not a list: {response.text}")
        if not data:
            break

        for item in data:
            headline = " ".join(item["headline"].split())
            attachments = item.get("attachments") or []
            attachment = attachments[0] if attachments else {}
            attachment_path = attachment.get("filePath") or attachment.get("path")
            if attachment_path is not None:
                attachment_path = attachment_path.replace("\\", "/")
            pdf_url = (
                "https://ssc.gov.in/api/attachment/"
                + urllib.parse.quote(attachment_path, safe="/")
                if attachment_path
                else None
            )

            rows.append(
                {
                    "source": "ssc.gov.in",
                    "source_id": item["id"],
                    "headline": headline,
                    "kind": notice_kind(headline),
                    "exam_id": item.get("examId") or None,
                    "published_at": item["createdAt"],
                    "attachment_path": attachment_path,
                    "pdf_url": pdf_url,
                    "attachment_name": attachment.get("fileName"),
                    "attachment_size": attachment.get("size"),
                    "last_seen": datetime.now(timezone.utc).isoformat(),
                }
            )

        paginate = payload.get("paginate") or {}
        if paginate.get("nextPage") == 0:
            break
        if page < MAX_PAGES:
            time.sleep(2)

    return rows


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_secret_key = os.getenv("SUPABASE_SECRET_KEY")
    if not supabase_url or not supabase_secret_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env.")
    if supabase_secret_key == "PASTE_SECRET_KEY_HERE":
        raise RuntimeError("Replace the SUPABASE_SECRET_KEY placeholder in .env before running.")

    rows = fetch_notice_rows()
    if rows:
        supabase = create_client(supabase_url, supabase_secret_key)
        supabase.table("notices").upsert(rows, on_conflict="source_id").execute()

    counts = Counter(row["kind"] for row in rows)
    print(f"Rows saved: {len(rows)}")
    for kind in (
        "departmental",
        "admin",
        "vacancy",
        "advisory",
        "admit_card",
        "answer_key",
        "result",
        "candidate_process",
        "recruitment",
        "other",
    ):
        print(f"{kind}: {counts[kind]}")


if __name__ == "__main__":
    main()
