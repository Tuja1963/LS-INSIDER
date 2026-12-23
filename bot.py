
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
MAX_ITEMS = 10

CATEGORIES = {
    "💰 Boni und GTA$ / RP": [
        r"\b[2-9]\s*[x×]\b",
        r"GTA\$",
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
        r"automobile",
        r"fahrzeuge",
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
    ],
}


def clean_text(text):
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_text(text):
    text = clean_text(text).lower()
    text = re.sub(r"[^\w\s]", "", text)
    return text


def get_page(name, url):
    print(f"Quelle wird gelesen: {name}")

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
            text = clean_text(
                element.get_text(" ", strip=True)
            )

            if len(text) < 18:
                continue

            if text not in blocks:
                blocks.append(text)

        print("HTTP-Status:", response.status_code)
        print("Textabschnitte:", len(blocks))

        if not blocks:
            print("Keine verwertbaren Textabschnitte gefunden.")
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
    found = []

    for category, patterns in CATEGORIES.items():
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                found.append(category)
                break

    return found


def collect_offers(sources):
    collected = {
        category: {}
        for category in CATEGORIES
    }

    for source in sources:
        for block in source["blocks"]:
            categories = classify_text(block)

            for category in categories:
                key = normalize_text(block)

                if key not in collected[category]:
                    collected[category][key] = {
                        "text": block,
                        "sources": [],
                    }

                if source["name"] not in collected[category][key]["sources"]:
                    collected[category][key]["sources"].append(
                        source["name"]
                    )

    return collected


def create_report(sources):
    now = datetime.now(TIMEZONE)

    if now.weekday() == 2:
        heading = "MITTWOCHSVORSCHAU"
        note = (
            "Vorabinformationen zur kommenden GTA-Online-Woche. "
            "Noch nicht veröffentlichte Angebote werden nicht erfunden."
        )

    elif now.weekday() == 3:
        heading = "DONNERSTAGSBERICHT"
        note = (
            "Aktualisierte Übersicht der veröffentlichten "
            "GTA-Online-Wochenangebote."
        )

    else:
        heading = "LS-INSIDER QUELLENBERICHT"
        note = "Automatische Auswertung der verfügbaren Quellen."

    lines = [
        "========================================",
        "             LS-INSIDER",
        "       " + heading,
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

    offers = collect_offers(sources)

    for category, entries in offers.items():
        if not entries:
            continue

        lines.append("----------------------------------------")
        lines.append(category)
        lines.append("")

        ordered_entries = sorted(
            entries.values(),
            key=lambda item: item["text"].lower()
        )

        for entry in ordered_entries[:MAX_ITEMS]:
            lines.append("- " + entry["text"])
            lines.append(
                "  Quelle: " + " / ".join(entry["sources"])
            )
            lines.append("")

    lines.append("----------------------------------------")
    lines.append("HINWEIS")
    lines.append(
        "Gleichlautende Meldungen wurden zusammengeführt."
    )
    lines.append(
        "Unterschiedliche Formulierungen bleiben getrennt."
    )
    lines.append(
        "Die automatische Zuordnung muss redaktionell "
        "weiterentwickelt werden."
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
