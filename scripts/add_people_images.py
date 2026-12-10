
import json
import os
import re
import time

from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from movie_app.app import run


TOKEN = os.getenv("TMDB_ACCESS_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("TMDB_ACCESS_TOKEN must be set in the project .env file.")

if TOKEN.lower().startswith("bearer "):
    TOKEN = TOKEN[7:].strip()

API_URL = "https://api.themoviedb.org/3"
IMAGE_URL = "https://image.tmdb.org/t/p/w500"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json"
}


def api_get(endpoint, params=None):

    url = API_URL + endpoint

    if params:
        url += "?" + urlencode(params)

    request = Request(url, headers=HEADERS)

    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return json.load(response)

        except HTTPError as e:

            if e.code == 401:
                raise SystemExit("ERROR: Invalid TMDB Token")

            if e.code == 429 or e.code >= 500:
                if attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue

            raise


def normalize(name):
    return re.sub(r"[\W_]+", "", name.casefold())


def search_person(name, born):

    results = api_get("/search/person", {
        "query": name,
        "language": "en-US",
        "include_adult": "false"
    }).get("results", [])

    matches = []

    for person in results:

        if not person.get("profile_path"):
            continue

        if person.get("adult"):
            continue

        names = [
            person.get("name", ""),
            person.get("original_name", "")
        ]

        if not any(
            normalize(name) == normalize(n)
            for n in names
        ):
            continue

        details = api_get(f"/person/{person['id']}")

        birthday = details.get("birthday")

        if born:
            if not birthday:
                continue

            if birthday[:4] != str(born)[:4]:
                continue

        matches.append(person)

    # Ижил нэртэй олон хүн байвал алгасах
    if len(matches) == 1:
        return matches[0]

    return None


def main():

    print("=" * 55)
    print("MOVIEDB - PEOPLE IMAGE IMPORT")
    print("=" * 55)

    api_get("/configuration")

    print("[OK] TMDB API connected")

    people = run("""
        MATCH (p:Person)
        WHERE p.name IS NOT NULL
          AND (p.image IS NULL OR trim(p.image) = '')
        RETURN elementId(p) AS id,
               p.name AS name,
               p.born AS born
        ORDER BY p.name
    """)

    total = len(people)
    updated = 0
    skipped = 0
    errors = 0

    print(f"People without images: {total}\n")

    for index, person in enumerate(people, 1):

        name = person["name"]
        born = person["born"]

        print(f"[{index}/{total}] {name} ({born})")

        try:

            result = search_person(name, born)

            if not result:
                skipped += 1
                print("  [SKIP] Matching profile not found")
                continue

            image_url = (
                IMAGE_URL + result["profile_path"]
            )

            saved = run("""
                MATCH (p:Person)
                WHERE elementId(p) = $id
                  AND (p.image IS NULL OR trim(p.image) = '')
                SET p.image = $image,
                    p.tmdb_id = $tmdb_id
                RETURN p.name AS name
            """,
                id=person["id"],
                image=image_url,
                tmdb_id=result["id"]
            )

            if saved:
                updated += 1
                print("  [OK] Image saved")
            else:
                skipped += 1

        except Exception as e:
            errors += 1
            print(f"  [ERROR] {e}")

        time.sleep(0.3)

    print("\n" + "=" * 55)
    print("IMPORT COMPLETED")
    print(f"Total:   {total}")
    print(f"Updated: {updated}")
    print(f"Skipped: {skipped}")
    print(f"Errors:  {errors}")
    print("=" * 55)


if __name__ == "__main__":
    main()
