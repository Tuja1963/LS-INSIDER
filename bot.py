

import re
import requests

from bs4 import BeautifulSoup
from datetime import datetime
from zoneinfo import ZoneInfo


SOURCES = {
    "GTABase": "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
    "GTA BOOM": "https://www.gtaboom.com/gta-online-weekly-updates",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)"
}

TIMEZONE = ZoneInfo("Europe/Berlin")
MAX_ITEMS = 8

CATEGORIES = {
    "💰 Boni und GTA$ / RP": [
        r"\b[2-9]\s*[x×]\b",
        r"\bGTA\$",
        r"\bRP\b",
        r"bonus",
        r"boosted payout",
        r"doppelt",
        r"dreifach",
    ],
    "🚗 Fahrzeuge": [
        r"vehicle",
        r"fahrzeug",
        r"\bcar\b",
        r"podium",
        r"showroom",
        r"kuruma",
        r"monstrociti",
        r"automobile",
    ],
    "🏷️ Rabatte": [
        r"discount",
        r"rabatt",
        r"\d+\s*%\s*off",
        r"reduced",
        r"reduziert",
        r"sale",
    ],
    "🎁 Kostenlose Angebote": [
        r"\bfree\b",
        r"kostenlos",
        r"gratis",
        r"claim",
        r"geschenk",
    ],
    "🏁 Events und Herausforderungen": [
        r"challenge",
        r"event",
        r"deathmatch",
        r"shootout",
        r"hunt",
        r"mission",
        r"heist",
        r"rennen",
        r"herausforderung",
    ],
}


def clean_text(text):
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def get_page(name, url):
    print(f"\nQuelle wird gelesen: {name}")

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=25
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        title = (
            soup.title.get_text(" ", strip=True)
            if soup.title else name
        )

        for element in soup.select(
            "script, style, nav, footer, header, "
            "aside, noscript, form"
        ):
            element.decompose()

        content = (
            soup.find("main")
            or soup.find("article")
            or soup.find(attrs={"role": "main"})
            or soup.body
            or soup
        )

        blocks = []

        for element in content.select(
            "h1, h2, h3, h4, p, li"
        ):
            text = clean_text(element.get_text(" ", strip=True))

            if len(text) < 18:
                continue

            if text not in blocks:
                blocks.append(text)

        print("HTTP-Status:", response.status_code)
        print("Seitentitel:", title)
        print("Gefundene Textabschnitte:", len(blocks))

        if not blocks:
            print("WARNUNG: Keine verwertbaren Textabschnitte.")
            return None

        return {
            "name": name,
            "title": title,
            "url": url,
            "blocks": blocks,
        }

    except requests.RequestException as error:
        print("Abruffehler:", error)
        return None

    except Exception as error:
        print("Auslesefehler:", error)
        return None


def classify_text(text):
    categories = []

    for category, patterns in CATEGORIES.items():
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                categories.append(category)
                break

    return categories


def analyse_source(source):
    results = {
        category: []
        for category in CATEGORIES
    }

    seen = set()

    for block in source["blocks"]:
        categories = classify_text(block)

        for category in categories:
            key = (category, block.lower())

            if key in seen:
                continue

            seen.add(key)

            results[category].append(block)

    return results


def create_report(sources):
    now = datetime.now(TIMEZONE)

    if now.weekday() == 2:
        report_type = "MITTWOCHSVORSCHAU"
        note = (
            "Vorabstand: Noch nicht alle Angebote der "
            "neuen Eventwoche müssen veröffentlicht sein."
        )
    elif now.weekday() == 3:
        report_type = "DONNERSTAGSBERICHT"
        note = (
            "Aktualisierter Stand zum wöchentlichen "
            "GTA-Online-Update."
        )
    else:
        report_type = "QUELLEN-AUSWERTUNG"
        note = "Automatischer Testlauf."

    lines = []

    lines.append("=" * 50)
    lines.append("       LS-INSIDER")
    lines.append("       " + report_type)
    lines.append("=" * 50)
    lines.append(
        "Stand: " + now.strftime("%d.%m.%Y um %H:%M Uhr")
    )
    lines.append("")
    lines.append(note)
    lines.append("")

    if not sources:
        lines.append("Keine Quelle konnte gelesen werden.")
        return "\n".join(lines)

    for source in sources:
        lines.append("-" * 50)
        lines.append(source["name"])
        lines.append("Seitentitel: " + source["title"])
        lines.append("")

        results = analyse_source(source)

        found_anything = False

        for category, items in results.items():
            if not items:
                continue

            found_anything = True

            lines.append(category)

            for item in items[:MAX_ITEMS]:
                lines.append("- " + item)

            lines.append("")

        if not found_anything:
            lines.append(
                "Keine passenden Angebote automatisch erkannt."
            )
            lines.append("")

    lines.append("-" * 50)
    lines.append("QUELLENHINWEIS")
    lines.append(
        "Die Angaben stammen aus den oben genannten Webseiten."
    )
    lines.append(
        "Die automatische Zuordnung ist eine erste Auswertung "
        "und muss noch geprüft werden."
    )
    lines.append("")
    lines.append("Es wurde nichts an Discord gesendet.")

    return "\n".join(lines)


def main():
    print("LS-INSIDER startet ...")

    sources = []

    for name, url in SOURCES.items():
        source = get_page(name, url)

        if source:
            sources.append(source)

    report = create_report(sources)

    print("\n")
    print(report)

    print("\nAuswertung abgeschlossen.")


if __name__ == "__main__":
    main()
