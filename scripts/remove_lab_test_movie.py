"""Remove only the synthetic Lab Test Movie used in the README lab."""
from movie_app.app import run


TITLE = "Lab Test Movie"


def main():
    matches = run(
        "MATCH (m:Movie {title:$title}) "
        "RETURN elementId(m) AS id, m.released AS year",
        title=TITLE,
    )
    if not matches:
        print(f"No '{TITLE}' records found.")
        return

    print(f"Found {len(matches)} exact-title record(s) for '{TITLE}':")
    for movie in matches:
        print(f"  year={movie['year']}, id={movie['id']}")

    confirmation = input(f"Type DELETE {TITLE} to remove these records: ")
    if confirmation != f"DELETE {TITLE}":
        print("Cancelled; no records were deleted.")
        return

    run(
        "MATCH (m:Movie) WHERE elementId(m) IN $ids "
        "DETACH DELETE m",
        ids=[movie["id"] for movie in matches],
    )
    print(f"Removed the {len(matches)} selected movie record(s).")


if __name__ == "__main__":
    main()
