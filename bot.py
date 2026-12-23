
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

SOURCES = {
    "Rockstar Newswire": "https://www.rockstargames.com/newswire?tag=702",
    "GTA BOOM": "https://www.gtaboom.com/gta-online-weekly-updates",
    "GTABase": "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)"}
TIMEZONE = ZoneInfo("Europe/Berlin")
TIMEOUT = 25
MAX_ITEMS = 12

PREVIEW_HEADINGS = {
    "announced boosts",
    "announced boost",
    "angekundigte boni",
    "vorab angekundigte boni",
    "upcoming bonuses",
}

CATEGORIES = {
    "💰 Boni und GTA$ / RP": (
        r"\b[2-9]\s*[x×]\b", r"gta\$", r"\brp\b",
        r"bonus", r"boosted payout", r"doppelt", r"dreifach"
    ),
    "🎁 Kostenlose Angebote": (
        r"\bfree\b", r"kostenlos", r"gratis", r"claim for free"
    ),
    "🏷️ Rabatte": (
        r"discount", r"rabatt", r"\d+\s*%\s*off", r"reduziert", r"sale"
    ),
    "🏎️ Fahrzeuge": (
        r"podium vehicle", r"prize ride", r"test ride",
        r"showroom", r"vehicle", r"fahrzeug", r"car meet"
    ),
    "🏁 Events und Herausforderungen": (
        r"challenge", r"event", r"mission", r"heist",
        r"rennen", r"herausforderung", r"rotation"
    ),
}


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def normalize(value):
    return re.sub(r"[^\w\s]", "", clean(value).lower()).strip()


def get_page(name, url):
    print(f"Quelle wird gelesen: {name}")

    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        for node in soup.select(
            "script, style, nav, footer, header, aside, noscript, form"
        ):
            node.decompose()

        root = (
            soup.find("main")
            or soup.find("article")
            or soup.find(attrs={"role": "main"})
            or soup.body
            or soup
        )

        headings = []
        blocks = []

        for node in root.find_all(
            ["h1", "h2", "h3", "h4", "h5", "p", "li"]
        ):
            if node.name == "p" and node.find_parent("li"):
                continue

            if node.name == "li" and node.find("li"):
                continue

            value = clean(node.get_text(" ", strip=True))

            if not value or len(value) < 3:
                continue

            if node.name.startswith("h"):
                level = int(node.name[1])

                while headings and headings[-1][0] >= level:
                    headings.pop()

                headings.append((level, value))
                continue

            context = [item[1] for item in headings]

            blocks.append({
                "text": value,
                "context": context,
                "preview": any(
                    normalize(h) in PREVIEW_HEADINGS
                    for h in context
                ),
            })

        print(
            f"HTTP {response.status_code} | "
            f"{len(blocks)} Textabschnitte"
        )

        if not blocks:
            print("Keine verwertbaren Textabschnitte gefunden.")
            return None

        return {"name": name, "blocks": blocks}

    except requests.RequestException as exc:
        print(f"Abruffehler bei {name}: {exc}")

    except Exception as exc:
        print(f"Auslesefehler bei {name}: {exc}")

    return None


def classify(text, context):
    searchable = f"{text} {' '.join(context[-2:])}"

    for category, patterns in CATEGORIES.items():
        if any(
            re.search(pattern, searchable, re.IGNORECASE)
            for pattern in patterns
        ):
            return category

    return None


def collect(sources):
    items = {}
    preview = {}

    for source in sources:
        source_name = source["name"]

        for block in source["blocks"]:
            text = block["text"]
            key = normalize(text)

            if not key or len(key) < 5:
                continue

            if block["preview"]:
                if key not in preview:
                    preview[key] = {
                        "text": text,
                        "sources": [],
                    }

                if source_name not in preview[key]["sources"]:
                    preview[key]["sources"].append(source_name)

            category = classify(text, block["context"])

            if not category:
                continue

            if key not in items:
                items[key] = {
                    "category": category,
                    "text": text,
                    "context": " > ".join(block["context"][-2:]),
                    "sources": [],
                }

            if source_name not in items[key]["sources"]:
                items[key]["sources"].append(source_name)

    return items, preview


def source_label(names):
    if "Rockstar Newswire" in names:
        others = [
            name for name in names
            if name != "Rockstar Newswire"
        ]

        label = "Rockstar offiziell"

        if others:
            label += " | bestätigt: " + " / ".join(others)

        return label

    return " / ".join(names) + " (nicht direkt von Rockstar bestätigt)"


def create_report(sources, now=None):
    now = now or datetime.now(TIMEZONE)

    wednesday = now.weekday() == 2
    thursday = now.weekday() == 3

    if wednesday:
        title = "MITTWOCHSVORSCHAU"
    elif thursday:
        title = "DONNERSTAGSBERICHT"
    else:
        title = "LS-INSIDER QUELLENBERICHT"

    lines = [
        "=" * 42,
        "LS-INSIDER",
        title,
        "=" * 42,
        "",
        f"Stand: {now:%d.%m.%Y um %H:%M Uhr}",
        "",
    ]

    if not sources:
        lines += [
            "Keine Quelle konnte gelesen werden.",
            "Es wurde nichts an Discord gesendet.",
        ]
        return "\n".join(lines)

    items, preview = collect(sources)

    if wednesday:
        lines += [
            "Nur ausdrücklich gekennzeichnete Vorabmeldungen.",
            "",
        ]

        if preview:
            for entry in list(preview.values())[:MAX_ITEMS]:
                lines += [
                    "- " + entry["text"],
                    "  Quelle: " + source_label(entry["sources"]),
                    "",
                ]
        else:
            lines += [
                "Keine ausdrücklich gekennzeichneten "
                "Vorabmeldungen gefunden.",
                "",
            ]

    else:
        grouped = {category: [] for category in CATEGORIES}

        for entry in items.values():
            grouped[entry["category"]].append(entry)

        for category, entries in grouped.items():
            if not entries:
                continue

            lines += [
                "-" * 42,
                category,
                "",
            ]

            for entry in entries[:MAX_ITEMS]:
                lines.append("- " + entry["text"])

                if entry["context"]:
                    lines.append("  Bereich: " + entry["context"])

                lines += [
                    "  Quelle: " + source_label(entry["sources"]),
                    "",
                ]

    lines += [
        "-" * 42,
        "HINWEIS",
        "Automatische Auswertung: Inhalte können unvollständig sein.",
        "Rockstar-Angaben haben Vorrang. Andere Quellen dienen "
        "zur Ergänzung und Gegenprüfung.",
        "",
        "Es wurde nichts an Discord gesendet.",
    ]

    return "\n".join(lines)


def main():
    print("LS-INSIDER startet ...")

    sources = []

    for name, url in SOURCES.items():
        page = get_page(name, url)

        if page:
            sources.append(page)

    print("\nBericht wird erstellt ...\n")
    print(create_report(sources))
    print("\nAuswertung abgeschlossen.")


if __name__ == "__main__":
    main()
