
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

PREVIEW_CATEGORY = "🔮 Vorab angekündigte Boni"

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
        active_vehicle = None
        active_vehicle_level = None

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
                category_before = vehicle_category(context_before)

                heading_stack.append((level, text))

                context = " ".join(
                    item[1] for item in heading_stack
                )
                category = vehicle_category(context)

                if not category:
                    active_vehicle = None
                    active_vehicle_level = None

                elif category_before:
                    if (
                        active_vehicle is None
                        or active_vehicle_level is None
                        or level <= active_vehicle_level
                    ):
                        active_vehicle = text
                        active_vehicle_level = level

                        blocks.append({
                            "kind": "vehicle_name",
                            "text": text,
                            "context": context,
                            "category": category,
                            "vehicle": active_vehicle,
                        })
                    else:
                        blocks.append({
                            "kind": "vehicle_detail",
                            "text": text,
                            "context": context,
                            "category": category,
                            "vehicle": active_vehicle,
                        })

                else:
                    active_vehicle = None
                    active_vehicle_level = None

                continue

            context = " ".join(
                item[1] for item in heading_stack
            )

            category = vehicle_category(context)

            if category:
                blocks.append({
                    "kind": "vehicle_detail",
                    "text": text,
                    "context": context,
                    "category": category,
                    "vehicle": active_vehicle,
                })
            else:
                blocks.append({
                    "kind": "general",
                    "text": text,
                    "context": context,
                    "category": None,
                    "vehicle": None,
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
    combined = block["text"] + " " + block["context"]

    # Diese Meldungen stammen ausdrücklich aus dem
    # Vorab-Bereich "Announced boosts".
    if re.search(
        r"announced boosts",
        block["context"],
        re.IGNORECASE
    ):
        return [PREVIEW_CATEGORY]

    if block["category"]:
        return [block["category"]]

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
    vehicles = {}

    for source in sources:
        for block in source["blocks"]:

            for category in classify(block):

                if category == PREVIEW_CATEGORY:
                    key = normalize(block["text"])

                    if not key:
                        continue

                    results.setdefault(category, {})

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

                    continue

                if block["category"]:
                    category = block["category"]
                    vehicle = block["vehicle"]

                    if vehicle:
                        key = normalize(vehicle)
                        group_key = (category, key)

                        if group_key not in vehicles:
                            vehicles[group_key] = {
                                "name": vehicle,
                                "category": category,
                                "details": [],
                                "sources": [],
                            }

                        entry = vehicles[group_key]

                        if (
                            block["kind"] == "vehicle_detail"
                            and normalize(block["text"]) != key
                            and block["text"] not in entry["details"]
                        ):
                            entry["details"].append(block["text"])

                        if source["name"] not in entry["sources"]:
                            entry["sources"].append(source["name"])

                    else:
                        key = normalize(block["text"])
                        results.setdefault(category, {})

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

                    continue

                for category in classify(block):
                    if category == PREVIEW_CATEGORY:
                        continue

                    key = normalize(block["text"])

                    if not key:
                        continue

                    results.setdefault(category, {})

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

    return results, vehicles


def create_report(sources):
    now = datetime.now(TIMEZONE)

    is_wednesday = now.weekday() == 2
    is_thursday = now.weekday() == 3

    if is_wednesday:
        heading = "MITTWOCHSVORSCHAU"
        note = (
            "Nur ausdrücklich angekündigte Vorab-Boni. "
            "Termine und Auszahlungsraten können noch offen sein."
        )

    elif is_thursday:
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

    results, vehicles = collect(sources)

    # MITTWOCH: ausschließlich ausdrücklich angekündigte Boni.
    if is_wednesday:
        entries = results.get(PREVIEW_CATEGORY, {})

        lines.extend([
            "----------------------------------------",
            PREVIEW_CATEGORY,
            "",
        ])

        if entries:
            for entry in list(entries.values())[:MAX_ITEMS]:
                lines.append("- " + entry["text"])

                lines.append(
                    "  Quelle: " + " / ".join(entry["sources"])
                )
                lines.append("")
        else:
            lines.append(
                "Aktuell wurden keine ausdrücklich angekündigten "
                "Vorab-Boni gefunden."
            )
            lines.append("")

    # DONNERSTAG UND MANUELLE AUSWERTUNG:
    # vollständiger Bericht mit Fahrzeugen und Kategorien.
    else:
        for category in VEHICLE_SECTIONS:
            entries = [
                entry for entry in vehicles.values()
                if entry["category"] == category
            ]

            if not entries:
                continue

            lines.extend([
                "----------------------------------------",
                category,
                "",
            ])

            for entry in entries[:MAX_ITEMS]:
                lines.append("- " + entry["name"])

                for detail in entry["details"]:
                    lines.append("  " + detail)

                lines.append(
                    "  Quelle: " + " / ".join(entry["sources"])
                )
                lines.append("")

        for category in OTHER_CATEGORIES:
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
                    lines.append(
                        "  Bereich: " + entry["context"]
                    )

                lines.append(
                    "  Quelle: " + " / ".join(entry["sources"])
                )
                lines.append("")

    lines.extend([
        "----------------------------------------",
        "HINWEIS",
        "Die automatische Zuordnung kann unvollständig sein.",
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
