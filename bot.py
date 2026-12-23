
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
        r"boosted payout",
        r"bonus",
        r"doppelt",
        r"dreifach",
        r"GTA\$.*RP",
        r"RP.*GTA\$",
    ],
    "🚗 Fahrzeuge": [
        r"vehicle",
        r"fahrzeug",
        r"\bcar\b",
        r"podium",
        r"showroom",
        r"automobile",
        r"HSW",
    ],
    "🏷️ Rabatte": [
        r"discount",
        r"rabatt",
        r"\d+\s*%\s*off",
        r"reduced",
        r"reduziert",
    ],
    "🎁 Kostenlose Angebote": [
        r"\bfree\b",
        r"kostenlos",
        r"gratis",
        r"geschenk",
    ],
    "🏁 Events und Herausforderungen": [
        r"challenge",
        r"event",
        r"deathmatch",
        r"mission",
        r"heist",
        r"rennen",
        r"herausforderung",
        r"hunt",
        r"shootout",
    ],
}


def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()


def normalize_text(text):
    text = clean_text(text).lower()
    return re.sub(r"[^\w\s]", "", text)


def get_page(name, url):
    print("Quelle wird gelesen:", name)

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
        current_section = "Allgemein"

        for element in content.find_all(
            ["h1", "h2", "h3", "h4", "p", "li"]
        ):
            text = clean_text(
                element.get_text(" ", strip=True)
            )

            if element.name in ["h1", "h2", "h3", "h4"]:
                if text:
                    current_section = text
                continue

            if len(text) < 12:
                continue

            entry = {
                "text": text,
                "section": current_section,
            }

            if entry not in blocks:
                blocks.append(entry)

        print("HTTP-Status:", response.status_code)
        print("Textabschnitte:", len(blocks))

        if not blocks:
            print("Keine verwertbaren Abschnitte gefunden.")
            return None

        return {
            "name": name,
            "title": title,
            "blocks": blocks,
        }

    except requests.RequestException as error:
        print("Abruffehler:", error)
        return None

    except Exception as error:
        print("Auslesefehler:", error)
        return None


def is_preview_item(block):
    section = block["section"].lower()

    preview_words = [
        "announced",
        "upcoming",
        "preview",
        "vorab",
        "vorschau",
        "next week",
        "coming soon",
    ]

    return any(word in section for word in preview_words)


def classify_text(block):
    text = block["text"]
    section = block["section"]
    combined = text + " " + section

    found = []

    for category, patterns in CATEGORIES.items():
        for pattern in patterns:
            if re.search(pattern, combined, re.IGNORECASE):
                found.append(category)
                break

    return found


def collect_offers(sources, preview_only=False):
    collected = {
        category: {}
        for category in CATEGORIES
    }

    for source in sources:
        for block in source["blocks"]:

            if preview_only and not is_preview_item(block):
                continue

            categories = classify_text(block)

            for category in categories:
                key = normalize_text(block["text"])

                if key not in collected[category]:
                    collected[category][key] = {
                        "text": block["text"],
                        "section": block["section"],
                        "sources": [],
                    }

                if source["name"] not in collected[category][key]["sources"]:
                    collected[category][key]["sources"].append(
                        source["name"]
                    )

    return collected


def create_report(sources):
    now = datetime.now(TIMEZONE)

    preview_only = now.weekday() == 2

    if preview_only:
        heading = "MITTWOCHSVORSCHAU"
        note = (
            "Nur ausdrücklich angekündigte Vorabinformationen. "
            "Noch nicht bestätigte Angebote werden nicht als "
            "feststehende Wochenangebote dargestellt."
        )

    elif now.weekday() == 3:
        heading = "DONNERSTAGSBERICHT"
        note = (
            "Übersicht der veröffentlichten GTA-Online-Angebote "
            "und Wochenaktionen."
        )

    else:
        heading = "LS-INSIDER QUELLENBERICHT"
        note = "Automatische Auswertung der verfügbaren Quellen."

    lines = [
        "========================================",
        "              LS-INSIDER",
        "        " + heading,
        "========================================",
        "",
        "Stand: " + now.strftime("%d.%m.%Y um %H:%M Uhr"),
        "",
        note,
        "",
    ]

    if not sources:
        lines.append("Keine Quelle konnte gelesen werden.")
        return "\n".join(lines)

    lines.append("AUSGEWERTETE QUELLEN")

    for source in sources:
        lines.append("- " + source["name"])

    lines.append("")

    offers = collect_offers(
        sources,
        preview_only=preview_only
    )

    found_anything = False

    for category, entries in offers.items():
        if not entries:
            continue

        found_anything = True

        lines.append("----------------------------------------")
        lines.append(category)
        lines.append("")

        ordered_entries = sorted(
            entries.values(),
            key=lambda item: item["text"].lower()
        )

        for entry in ordered_entries[:MAX_ITEMS]:
            lines.append("- " + entry["text"])
            lines.append("  Bereich: " + entry["section"])
            lines.append(
                "  Quelle: " + " / ".join(entry["sources"])
            )
            lines.append("")

    if not found_anything:
        if preview_only:
            lines.append(
                "Noch keine eindeutig angekündigten "
                "Vorabinformationen gefunden."
            )
        else:
            lines.append(
                "Keine passenden Wochenangebote erkannt."
            )

    lines.append("----------------------------------------")
    lines.append("HINWEIS")
    lines.append(
        "Die automatische Zuordnung erfolgt anhand von "
        "Textmerkmalen und Überschriften."
    )
    lines.append(
        "Die Inhalte sind eine Quellenauswertung, "
        "keine offizielle Rockstar-Bestätigung."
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

    print("\nBericht wird erstellt ...\n")

    report = create_report(sources)

    print(report)
    print("\nAuswertung abgeschlossen.")


if __name__ == "__main__":
    main()
