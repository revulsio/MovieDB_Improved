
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

# Bearer гэж давхар оруулсан бол арилгах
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


def normalize(title):
    return re.sub(r"[\W_]+", "", title.casefold())


def search_movie(title, year):

    # RescueDawn -> Rescue Dawn
    query = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", title)

    params = {
        "query": query,
        "language": "en-US",
        "include_adult": "false"
    }

    if year:
        params["year"] = str(year)

    results = api_get("/search/movie", params)["results"]

    # Оноор хайхад олдохгүй бол дахин хайх
    if not results and year:
        params.pop("year", None)
        results = api_get("/search/movie", params)["results"]

    for movie in results:

        if not movie.get("poster_path"):
            continue

        names = [
            movie.get("title", ""),
            movie.get("original_title", "")
        ]

        title_match = any(
            normalize(title) == normalize(name)
            for name in names
        )

        release_year = movie.get("release_date", "")[:4]

        year_match = (
            not year or release_year == str(year)
        )

        if title_match and year_match:
            return movie

    return None


def main():

    print("=" * 50)
    print("MOVIEDB - TMDB POSTER IMPORT")
    print("=" * 50)

    # API холболт шалгах
    api_get("/configuration")
    print("[OK] TMDB API connected")

    # Зураггүй кинонуудыг авах
    movies = run("""
        MATCH (m:Movie)
        WHERE m.image IS NULL OR trim(m.image) = ''
        RETURN elementId(m) AS id,
               m.title AS title,
               m.released AS year
        ORDER BY m.title
    """)

    total = len(movies)
    updated = 0
    skipped = 0
    errors = 0

    print(f"Movies without posters: {total}\n")

    for index, movie in enumerate(movies, 1):

        title = movie["title"]
        year = movie["year"]

        print(f"[{index}/{total}] {title} ({year})")

        try:
            result = search_movie(title, year)

            if not result:
                skipped += 1
                print("  [SKIP] Poster not found")
                continue

            poster_url = IMAGE_URL + result["poster_path"]

            saved = run("""
                MATCH (m:Movie)
                WHERE elementId(m) = $id
                  AND (m.image IS NULL OR trim(m.image) = '')
                SET m.image = $poster,
                    m.tmdb_id = $tmdb_id
                RETURN m.title AS title
            """,
                id=movie["id"],
                poster=poster_url,
                tmdb_id=result["id"]
            )

            if saved:
                updated += 1
                print("  [OK] Poster saved")
            else:
                skipped += 1
                print("  [SKIP] Movie already updated")

        except Exception as e:
            errors += 1
            print(f"  [ERROR] {e}")

        time.sleep(0.3)

    print("\n" + "=" * 50)
    print("IMPORT COMPLETED")
    print(f"Total:   {total}")
    print(f"Updated: {updated}")
    print(f"Skipped: {skipped}")
    print(f"Errors:  {errors}")
    print("=" * 50)


if __name__ == "__main__":
    main()
