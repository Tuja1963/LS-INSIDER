
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

SOURCES = {
    "GTABase": "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
    "GTA BOOM": "https://www.gtaboom.com/gta-online-weekly-updates",
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)"}
TIMEZONE = ZoneInfo("Europe/Berlin")
REQUEST_TIMEOUT = 25
MAX_ITEMS = 10
PREVIEW_CATEGORY = "🔮 Vorab angekündigte Boni"
PREVIEW_HEADINGS = {
    "announced boosts",
    "announced boost",
    "angekündigte boni",
    "vorab angekündigte boni",
}

VEHICLE_SECTIONS = {
    "🏆 Podiumsfahrzeug": ("podium vehicle", "podium car", "casino podium"),
    "🏁 Prize Ride": ("prize ride", "ls car meet prize"),
    "🏎️ Testfahrten": ("test ride", "test track", "test drive", "premium test ride"),
    "🏬 Showrooms": ("showroom", "luxury autos", "premium deluxe motorsport", "vinewood car club"),
    "🚗 Fahrzeugangebote": ("vehicle discounts", "discounted vehicles", "vehicle sale", "fahrzeugrabatte", "free vehicle"),
}

# Eine Meldung wird nur einer Kategorie zugeordnet.
OTHER_CATEGORIES = {
    "🎁 Kostenlose Angebote": (r"\bfree\b", r"kostenlos", r"gratis"),
    "🏷️ Rabatte": (r"discount", r"rabatt", r"\d+\s*%\s*off", r"reduced", r"reduziert"),
    "💰 Boni und GTA$ / RP": (r"\b[2-9]\s*[x×]\b", r"GTA\$", r"\bRP\b", r"bonus", r"boosted payout", r"doppelt", r"dreifach"),
    "🏁 Events und Herausforderungen": (r"challenge", r"event", r"mission", r"heist", r"rennen", r"herausforderung"),
}


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def normalize(value):
    return re.sub(r"[^\w\s]", "", clean(value).lower()).strip()


def heading_matches_preview(headings):
    return any(normalize(heading) in PREVIEW_HEADINGS for heading in headings)


def vehicle_category(headings):
    joined = " ".join(headings).lower()
    for category, terms in VEHICLE_SECTIONS.items():
        if any(term in joined for term in terms):
            return category
    return None


def is_vehicle_section_label(value):
    """Erkennt Abschnittsüberschriften statt Fahrzeugnamen."""
    value = value.lower()
    return any(
        term in value
        for terms in VEHICLE_SECTIONS.values()
        for term in terms
    )


def get_page(name, url):
    print("Quelle wird gelesen:", name)
    try:
        response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        for element in soup.select("script, style, nav, footer, header, aside, noscript, form"):
            element.decompose()

        content = soup.find("main") or soup.find("article") or soup.find(attrs={"role": "main"}) or soup.body or soup
        blocks = []
        heading_stack = []
        active_vehicle = None
        active_vehicle_level = None

        for element in content.find_all(["h1", "h2", "h3", "h4", "h5", "p", "li"]):
            if element.name == "p" and element.find_parent("li"):
                continue
            if element.name == "li" and element.find("li"):
                continue

            value = clean(element.get_text(" ", strip=True))
            if not value:
                continue

            if element.name.startswith("h"):
                level = int(element.name[1])
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()

                parent_headings = [item[1] for item in heading_stack]
                parent_vehicle_category = vehicle_category(parent_headings)
                heading_stack.append((level, value))
                headings = [item[1] for item in heading_stack]
                category = vehicle_category(headings)

                if not category:
                    active_vehicle = None
                    active_vehicle_level = None
                elif parent_vehicle_category and not is_vehicle_section_label(value):
                    # Fahrzeugnamen und Fahrzeugdetails unterscheiden.
                    if active_vehicle_level is None or level <= active_vehicle_level:
                        active_vehicle = value
                        active_vehicle_level = level
                        blocks.append({
                            "kind": "vehicle_name",
                            "text": value,
                            "context": headings,
                            "category": category,
                            "vehicle": value,
                            "preview": heading_matches_preview(headings),
                        })
                    else:
                        blocks.append({
                            "kind": "vehicle_detail",
                            "text": value,
                            "context": headings,
                            "category": category,
                            "vehicle": active_vehicle,
                            "preview": heading_matches_preview(headings),
                        })
                else:
                    # Abschnittsüberschriften sind noch keine Fahrzeuge.
                    active_vehicle = None
                    active_vehicle_level = None
                continue

            headings = [item[1] for item in heading_stack]
            category = vehicle_category(headings)
            is_vehicle_detail = bool(category and active_vehicle)

            blocks.append({
                "kind": "vehicle_detail" if is_vehicle_detail else "general",
                "text": value,
                "context": headings,
                "category": category,
                "vehicle": active_vehicle if is_vehicle_detail else None,
                "preview": heading_matches_preview(headings),
            })

        print("HTTP-Status:", response.status_code, "| Textabschnitte:", len(blocks))
        if not blocks:
            print("Keine Textabschnitte gefunden.")
            return None

        return {"name": name, "blocks": blocks}

    except requests.RequestException as error:
        print("Abruffehler:", error)
    except Exception as error:
        print("Auslesefehler:", error)

    return None


def add_entry(collection, category, text, context, source_name):
    key = normalize(text)
    if not key:
        return

    entries = collection.setdefault(category, {})
    if key not in entries:
        entries[key] = {
            "text": text,
            "context": " > ".join(context),
            "sources": [],
        }

    if source_name not in entries[key]["sources"]:
        entries[key]["sources"].append(source_name)


def classify_general(block):
    # Der Meldungstext hat Vorrang. Die letzten zwei Überschriften
    # helfen nur bei kurzen Einträgen.
    searchable = block["text"] + " " + " ".join(block["context"][-2:])

    for category, patterns in OTHER_CATEGORIES.items():
        if any(re.search(pattern, searchable, re.IGNORECASE) for pattern in patterns):
            return category

    return None


def collect(sources):
    results = {}
    vehicles = {}
    preview_items = {}

    for source in sources:
        source_name = source["name"]

        for block in source["blocks"]:
            text = block["text"]

            if block["preview"]:
                if normalize(text) not in {
                    "announced boosts",
                    "announced boost",
                    "individual dates and payout rates are not confirmed",
                }:
                    add_entry(
                        preview_items,
                        PREVIEW_CATEGORY,
                        text,
                        block["context"],
                        source_name,
                    )
                continue

            category = block["category"]
            vehicle = block["vehicle"]

            if category and vehicle:
                key = (category, normalize(vehicle))
                entry = vehicles.setdefault(key, {
                    "name": vehicle,
                    "category": category,
                    "details": [],
                    "sources": [],
                })

                if (
                    block["kind"] == "vehicle_detail"
                    and normalize(text) != normalize(vehicle)
                    and text not in entry["details"]
                ):
                    entry["details"].append(text)

                if source_name not in entry["sources"]:
                    entry["sources"].append(source_name)
                continue

            general_category = classify_general(block)
            if general_category:
                add_entry(
                    results,
                    general_category,
                    text,
                    block["context"],
                    source_name,
                )

    return results, vehicles, preview_items


def create_report(sources):
    now = datetime.now(TIMEZONE)
    is_wednesday = now.weekday() == 2
    is_thursday = now.weekday() == 3

    if is_wednesday:
        heading = "MITTWOCHSVORSCHAU"
        note = "Nur Meldungen aus dem ausdrücklich gekennzeichneten Vorab-Bereich."
    elif is_thursday:
        heading = "DONNERSTAGSBERICHT"
        note = "Übersicht der veröffentlichten Wochenangebote."
    else:
        heading = "LS-INSIDER QUELLENBERICHT"
        note = "Automatische Auswertung der verfügbaren Quellen."

    lines = [
        "=" * 40,
        "LS-INSIDER",
        heading,
        "=" * 40,
        "",
        "Stand: " + now.strftime("%d.%m.%Y um %H:%M Uhr"),
        "",
        note,
        "",
    ]

    if not sources:
        lines.append("Keine Quelle konnte gelesen werden.")
        return "\n".join(lines)

    results, vehicles, preview_items = collect(sources)

    if is_wednesday:
        entries = preview_items.get(PREVIEW_CATEGORY, {})
        lines.extend(["-" * 40, PREVIEW_CATEGORY, ""])

        if entries:
            for entry in list(entries.values())[:MAX_ITEMS]:
                lines.append("- " + entry["text"])
                lines.append("  Quelle: " + " / ".join(entry["sources"]))
                lines.append("")
        else:
            lines.extend([
                "Keine ausdrücklich angekündigten Vorab-Angebote gefunden.",
                "",
            ])
    else:
        for category in VEHICLE_SECTIONS:
            entries = [
                item for item in vehicles.values()
                if item["category"] == category
            ]
            if not entries:
                continue

            lines.extend(["-" * 40, category, ""])
            for entry in entries[:MAX_ITEMS]:
                lines.append("- " + entry["name"])
                lines.extend("  " + detail for detail in entry["details"])
                lines.append("  Quelle: " + " / ".join(entry["sources"]))
                lines.append("")

        for category in OTHER_CATEGORIES:
            entries = results.get(category, {})
            if not entries:
                continue

            lines.extend(["-" * 40, category, ""])
            for entry in list(entries.values())[:MAX_ITEMS]:
                lines.append("- " + entry["text"])
                if entry["context"]:
                    lines.append("  Bereich: " + entry["context"])
                lines.append("  Quelle: " + " / ".join(entry["sources"]))
                lines.append("")

    lines.extend([
        "-" * 40,
        "HINWEIS",
        "Die automatische Auswertung kann unvollständig sein.",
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
