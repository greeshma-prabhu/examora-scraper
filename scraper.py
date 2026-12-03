import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

load_dotenv(Path(__file__).with_name(".env"))

supabase_url = os.getenv("SUPABASE_URL")
supabase_secret_key = os.getenv("SUPABASE_SECRET_KEY")

if not supabase_url or not supabase_secret_key:
    raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env.")
if supabase_secret_key == "PASTE_SECRET_KEY_HERE":
    raise RuntimeError("Replace the SUPABASE_SECRET_KEY placeholder in .env before running.")

supabase = create_client(supabase_url, supabase_secret_key)
response = supabase.table("jobs").select("*").limit(3).execute()
print(response.data)
