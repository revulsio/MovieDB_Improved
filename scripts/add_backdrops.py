"""Fill missing movie backdrops from exact TMDB title/year matches."""
import json
import os
import re
import time
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from movie_app.app import run
from neo4j.exceptions import DriverError, Neo4jError


API_URL = "https://api.themoviedb.org/3"
IMAGE_URL = "https://image.tmdb.org/t/p/w1280"


def token():
    value = os.getenv("TMDB_ACCESS_TOKEN", "").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if not value:
        raise SystemExit("TMDB_ACCESS_TOKEN must be set in the project .env file.")
    return value


def api_get(endpoint, params=None):
    headers = {
        "Authorization": f"Bearer {token()}",
        "Accept": "application/json",
    }
    url = API_URL + endpoint
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 401:
                raise SystemExit("TMDB_ACCESS_TOKEN is invalid.")
            if error.code == 429 or error.code >= 500:
                if attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
            raise


def normalize(value):
    return re.sub(r"[\W_]+", "", value.casefold())


def search_movie(title, year):
    query = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", title)
    params = {"query": query, "language": "en-US", "include_adult": "false"}
    if year:
        params["year"] = str(year)
    results = api_get("/search/movie", params).get("results", [])
    if not results and year:
        params.pop("year", None)
        results = api_get("/search/movie", params).get("results", [])

    for movie in results:
        if not movie.get("backdrop_path"):
            continue
        names = (movie.get("title", ""), movie.get("original_title", ""))
        if not any(normalize(title) == normalize(name) for name in names):
            continue
        release_year = movie.get("release_date", "")[:4]
        if year and release_year != str(year):
            continue
        return movie
    return None


def main():
    api_get("/configuration")
    movies = run("""MATCH (m:Movie)
        WHERE m.title IS NOT NULL AND (m.backdrop IS NULL OR trim(m.backdrop) = '')
        RETURN elementId(m) AS id, m.title AS title, m.released AS year
        ORDER BY m.title""")
    updated = skipped = errors = 0
    print(f"Movies missing backdrops: {len(movies)}")
    for index, movie in enumerate(movies, 1):
        print(f"[{index}/{len(movies)}] {movie['title']} ({movie['year']})")
        try:
            result = search_movie(movie["title"], movie["year"])
            if not result:
                skipped += 1
                print("  [SKIP] Exact TMDB backdrop match not found")
                continue
            saved = run("""MATCH (m:Movie)
                WHERE elementId(m) = $id AND (m.backdrop IS NULL OR trim(m.backdrop) = '')
                SET m.backdrop = $backdrop, m.tmdb_id = coalesce(m.tmdb_id, $tmdb_id)
                RETURN m.title AS title""",
                id=movie["id"],
                backdrop=IMAGE_URL + result["backdrop_path"],
                tmdb_id=result["id"],
            )
            if saved:
                updated += 1
                print("  [OK] Backdrop saved")
            else:
                skipped += 1
                print("  [SKIP] Backdrop already populated")
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, Neo4jError, DriverError) as error:
            errors += 1
            print(f"  [ERROR] {error}")
        time.sleep(0.3)
    print(f"Completed: updated={updated}, skipped={skipped}, errors={errors}")


if __name__ == "__main__":
    main()
