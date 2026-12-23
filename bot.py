
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from zoneinfo import ZoneInfo

SOURCES = {
    "GTABase": "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
    "GTA BOOM": "https://www.gtaboom.com/gta-online-weekly-updates",
}

KEYWORDS = [
    "GTA$",
    "Bonuses",
    "Discounts",
    "Vehicles",
    "Weekly Challenges",
    "Free",
    "Podium",
    "Showrooms",
    "Challenges",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)"
}


def check_source(name, url):
    print(f"\n--- {name} ---")

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=20
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        if soup.title:
            print("Seitentitel:", soup.title.get_text(" ", strip=True))

        text = soup.get_text(" ", strip=True)

        print("HTTP-Status:", response.status_code)
        print("Seiteninhalt:", len(text), "Zeichen")

        found = []

        for keyword in KEYWORDS:
            if keyword.lower() in text.lower():
                found.append(keyword)

        print("Gefundene Themen:", ", ".join(found) if found else "Keine")

        if len(text) < 500:
            print("WARNUNG: Die Seite enthält ungewöhnlich wenig Text.")
            return False

        return True

    except requests.RequestException as error:
        print("FEHLER beim Abrufen:", error)
        return False

    except Exception as error:
        print("FEHLER beim Auslesen:", error)
        return False


def main():
    now = datetime.now(ZoneInfo("Europe/Berlin"))

    print("================================")
    print("       LS-INSIDER")
    print("       QUELLEN-TEST")
    print("================================")
    print("Zeit:", now.strftime("%d.%m.%Y %H:%M"))

    results = {}

    for name, url in SOURCES.items():
        results[name] = check_source(name, url)

    print("\n================================")
    print("ERGEBNIS")
    print("================================")

    for name, success in results.items():
        print(name + ":", "ERREICHBAR" if success else "FEHLER")

    if all(results.values()):
        print("\nBeide Quellen konnten gelesen werden.")
    else:
        print("\nMindestens eine Quelle muss geprüft werden.")

    print("\nEs wurde nichts an Discord gesendet.")


if __name__ == "__main__":
    main()
