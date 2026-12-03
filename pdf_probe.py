import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv
from pypdf import PdfReader
from supabase import create_client

HEADERS = {
    "User-Agent": "ExamoraBot/0.1",
    "Referer": "https://ssc.gov.in/",
}


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_secret_key = os.getenv("SUPABASE_SECRET_KEY")
    if not supabase_url or not supabase_secret_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env.")
    if supabase_secret_key == "PASTE_SECRET_KEY_HERE":
        raise RuntimeError("Replace the SUPABASE_SECRET_KEY placeholder in .env before running.")

    supabase = create_client(supabase_url, supabase_secret_key)
    response = (
        supabase.table("notices")
        .select("headline,kind,pdf_url")
        .in_("kind", ["vacancy", "recruitment"])
        .not_.is_("pdf_url", "null")
        .order("published_at", desc=True)
        .limit(5)
        .execute()
    )
    notices = response.data

    samples_dir = Path(__file__).with_name("samples")
    samples_dir.mkdir(exist_ok=True)

    for index, notice in enumerate(notices, start=1):
        if index > 1:
            time.sleep(2)

        pdf_response = requests.get(
            notice["pdf_url"],
            headers=HEADERS,
            timeout=30,
        )
        pdf_response.raise_for_status()

        pdf_path = samples_dir / f"notice_{index}.pdf"
        pdf_path.write_bytes(pdf_response.content)

        reader = PdfReader(str(pdf_path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)

        print(f"Headline: {notice['headline']}")
        print(f"Page count: {len(reader.pages)}")
        print(f"Characters extracted: {len(text)}")
        print(f"Text preview:\n{text[:1500]}")
        if len(text) < 50:
            print("LIKELY SCANNED - needs OCR")


if __name__ == "__main__":
    main()
