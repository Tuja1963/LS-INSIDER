import requests

URL = "https://graph.rockstargames.com/"
REQUESTED_LIMIT = 250

QUERY = """query NewswireList($locale: String!, $limit: Int) {
    posts(locale: $locale, limit: $limit) {
        results { id: id_hash url title created }
    }
}"""


def main():
    print("LS-INSIDER: Rockstar-Schnittstellentest")
    print(f"Angefordertes Limit: {REQUESTED_LIMIT}")
    response = requests.post(
        URL,
        json={
            "query": QUERY,
            "variables": {"locale": "en_us", "limit": REQUESTED_LIMIT},
        },
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)",
            "Content-Type": "application/json",
        },
        timeout=25,
    )
    print(f"HTTP {response.status_code}")
    response.raise_for_status()

    data = response.json()
    if data.get("errors"):
        raise RuntimeError(f"GraphQL-Fehler: {data['errors']}")

    posts = data.get("data", {}).get("posts", {}).get("results")
    if not isinstance(posts, list):
        raise RuntimeError("Keine Artikelliste in der Rockstar-Antwort gefunden.")

    print(f"Ergebnis: {len(posts)} Rockstar-Beiträge bei Limit {REQUESTED_LIMIT}")
    for post in posts[:10]:
        print(f"- {post.get('created', 'Datum unbekannt')} | {post.get('title', 'Ohne Titel')}")
        print(f"  https://www.rockstargames.com{post.get('url', '')}")

    if not posts:
        raise RuntimeError("Rockstar hat eine leere Artikelliste geliefert.")

    print("ROCKSTAR-TEST ERFOLGREICH")


if __name__ == "__main__":
    main()
