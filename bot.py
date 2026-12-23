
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

VEHICLE_SECTIONS = {
    "🏆 Podiumsfahrzeug": [
        "podium vehicle", "podium car", "casino podium"
    ],
    "🏁 Prize Ride": [
        "prize ride", "ls car meet prize"
    ],
    "🏎️ Testfahrten": [
        "test ride", "test track", "test drive",
        "premium test ride", "hsw"
    ],
    "🏬 Showrooms": [
        "showroom", "luxury autos",
        "premium deluxe motorsport"
    ],
    "🚗 Fahrzeugrabatte": [
        "vehicle discounts", "discounted vehicles",
        "vehicle sale", "fahrzeugrabatte"
    ],
}

OTHER_CATEGORIES = {
    "💰 Boni und GTA$ / RP": [
        r"\b[2-9]\s*[x×]\b", r"GTA\$", r"\bRP\b",
        r"bonus", r"boosted payout", r"doppelt", r"dreifach"
    ],
    "🏷️ Rabatte": [
        r"discount", r"rabatt", r"\d+\s*%\s*off",
        r"reduced", r"reduziert"
    ],
    "🎁 Kostenlose Angebote": [
        r"\bfree\b", r"kostenlos", r"gratis"
    ],
    "🏁 Events und Herausforderungen": [
        r"challenge", r"event", r"mission",
        r"heist", r"rennen", r"herausforderung"
    ],
}


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def normalize(text):
    return re.sub(r"[^\w\s]", "", clean(text).lower())


def vehicle_category(context):
    context = context.lower()

    for category, keywords in VEHICLE_SECTIONS.items():
        if any(word in context for word in keywords):
            return category

    return None


def get_page(name, url):
    print("Quelle wird gelesen:", name)

    try:
        response = requests.get(
            url, headers=HEADERS, timeout=25
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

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
        heading_stack = []

        for element in content.find_all(
            ["h1", "h2", "h3", "h4", "p", "li"]
        ):
            text = clean(element.get_text(" ", strip=True))

            if not text:
                continue

            if element.name in ["h1", "h2", "h3", "h4"]:
                level = int(element.name[1])

                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()

                context_before = " ".join(
                    item[1] for item in heading_stack
                )

                heading_stack.append((level, text))

                context = " ".join(
                    item[1] for item in heading_stack
                )

                category = vehicle_category(context_before)

                # Fahrzeugnamen stehen auf manchen Seiten selbst
                # als Überschrift unter einer Fahrzeugrubrik.
                if category and len(text) >= 3:
                    blocks.append({
                        "text": text,
                        "context": context,
                        "category": category,
                    })

                continue

            context = " ".join(
                item[1] for item in heading_stack
            )

            category = vehicle_category(context)

            blocks.append({
                "text": text,
                "context": context,
                "category": category,
            })

        print("HTTP-Status:", response.status_code)
        print("Textabschnitte:", len(blocks))

        if not blocks:
            print("Keine Textabschnitte gefunden.")
            return None

        return {
            "name": name,
            "blocks": blocks,
        }

    except requests.RequestException as error:
        print("Abruffehler:", error)
        return None

    except Exception as error:
        print("Auslesefehler:", error)
        return None


def classify(block):
    if block["category"]:
        return [block["category"]]

    combined = block["text"] + " " + block["context"]
    found = []

    for category, patterns in OTHER_CATEGORIES.items():
        if any(
            re.search(pattern, combined, re.IGNORECASE)
            for pattern in patterns
        ):
            found.append(category)

    return found


def collect(sources):
    results = {}

    for source in sources:
        for block in source["blocks"]:
            for category in classify(block):
                key = normalize(block["text"])

                if not key:
                    continue

                if category not in results:
                    results[category] = {}

                if key not in results[category]:
                    results[category][key] = {
                        "text": block["text"],
                        "context": block["context"],
                        "sources": [],
                    }

                if source["name"] not in results[category][key]["sources"]:
                    results[category][key]["sources"].append(
                        source["name"]
                    )

    return results


def create_report(sources):
    now = datetime.now(TIMEZONE)

    if now.weekday() == 2:
        heading = "MITTWOCHSVORSCHAU"
        note = "Vorabinformationen zur kommenden GTA-Online-Woche."

    elif now.weekday() == 3:
        heading = "DONNERSTAGSBERICHT"
        note = "Übersicht der veröffentlichten Wochenangebote."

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

    results = collect(sources)

    # Fahrzeugrubriken zuerst ausgeben.
    order = list(VEHICLE_SECTIONS.keys()) + list(OTHER_CATEGORIES.keys())

    for category in order:
        entries = results.get(category, {})

        if not entries:
            continue

        lines.extend([
            "----------------------------------------",
            category,
            "",
        ])

        for entry in list(entries.values())[:MAX_ITEMS]:
            lines.append("- " + entry["text"])

            if entry["context"]:
                lines.append("  Bereich: " + entry["context"])

            lines.append(
                "  Quelle: " + " / ".join(entry["sources"])
            )
            lines.append("")

    lines.extend([
        "----------------------------------------",
        "HINWEIS",
        "Die Zuordnung erfolgt automatisch anhand "
        "von Überschriften und Textmerkmalen.",
        "Unterschiedliche Quellen können voneinander abweichen.",
        "",
        "Es wurde nichts an Discord gesendet.",
    ])

    return "\n".join(lines)


def main():
    print("LS-INSIDER startet ...")

    sources = []

    for name, url in SOURCES.items():
        source = get_page(name, url)

        if source:
            sources.append(source)

    print("\nBericht wird erstellt ...\n")
    print(create_report(sources))
    print("\nAuswertung abgeschlossen.")


if __name__ == "__main__":
    main()
