import requests


URL = "https://ssc.gov.in/robots.txt"
HEADERS = {"User-Agent": "ExamoraBot/0.1"}


def main():
    response = requests.get(URL, headers=HEADERS, timeout=30)
    print(f"Status code: {response.status_code}")
    print(response.text[:3000])

    content_type = response.headers.get("Content-Type", "").lower()
    if response.status_code == 404:
        print("robots.txt returned 404; no robots rules were found.")
    elif "text/html" in content_type or "<html" in response.text[:1000].lower():
        print("The response appears to be an HTML page, not robots.txt rules.")


if __name__ == "__main__":
    main()
