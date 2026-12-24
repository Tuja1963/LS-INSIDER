
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

ROCKSTAR_API = "https://graph.rockstargames.com/"
ROCKSTAR_QUERY = """query NewswireList($locale: String!, $limit: Int) {
    posts(locale: $locale, limit: $limit) {
        results { id: id_hash url title created }
    }
}"""

PRIMARY_SOURCE = (
    "GTA BOOM",
    "https://www.gtaboom.com/gta-online-weekly-updates",
)
FALLBACK_SOURCE = (
    "GTABase",
    "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LS-INSIDER/1.0)"}
TIMEZONE = ZoneInfo("Europe/Berlin")
TIMEOUT = 25
MAX_ITEMS = 12
ROCKSTAR_MAX_POSTS = 250

# Confirmed holiday rotations; the end date is exclusive.
SPECIAL_WEEK_WINDOWS = (
    (date(2026, 12, 23), date(2026, 12, 30)),
    (date(2026, 12, 30), date(2027, 1, 7)),
)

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
    value = re.sub(r"[^\w\s]", " ", clean(value).lower())
    return re.sub(r"\s+", " ", value).strip()


def weekly_window(now=None):
    """Liefert den bestätigten GTA-Online-Zeitraum für das angefragte Datum."""
    now = now or datetime.now(TIMEZONE)
    current_date = now.date()

    for start_date, end_date in SPECIAL_WEEK_WINDOWS:
        if start_date <= current_date < end_date:
            start = datetime.combine(start_date, datetime.min.time(), tzinfo=TIMEZONE)
            end = datetime.combine(end_date, datetime.min.time(), tzinfo=TIMEZONE)
            return start, end

    days_since_thursday = (now.weekday() - 3) % 7
    start = (now - timedelta(days=days_since_thursday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start, start + timedelta(days=7)


def parse_source_window(text, now=None):
    """Liest einen ausdrücklich genannten Datumsbereich aus dem Seitenanfang."""
    now = now or datetime.now(TIMEZONE)
    excerpt = clean(text)[:2500]

    # GTABase kennzeichnet die täglich aktualisierte Übersichtsseite mit
    # einem datierten Titel, z. B. "GTA Online Weekly Update (December 24, 2026)".
    # Nur wenn dieses Datum exakt dem Abrufdatum entspricht, gilt die Seite
    # als aktuell; der gültige Zeitraum kommt weiterhin aus weekly_window().
    current_title = re.search(
        r"\bGTA Online Weekly Update\s*\(\s*([A-Z][a-z]+ \d{1,2}, \d{4})\s*\)",
        excerpt,
        re.IGNORECASE,
    )
    if current_title:
        try:
            title_date = datetime.strptime(
                current_title.group(1), "%B %d, %Y"
            ).date()
        except ValueError:
            title_date = None
        if title_date == now.date():
            return weekly_window(now)

    # Nur Datumsbereiche mit eindeutiger Wochen-Kennzeichnung akzeptieren.
    # Allgemeine Angebotsfristen sind keine Event-Woche.
    pattern = re.compile(
        r"\b(?:weekly update|event week|current event period)\s*[:：-]\s*"
        r"([A-Z][a-z]{2,8})\s+(\d{1,2}),?\s+(\d{4})"
        r"\s*(?:to|–|—|-)\s*"
        r"([A-Z][a-z]{2,8})\s+(\d{1,2}),?\s+(\d{4})\b",
        re.IGNORECASE,
    )

    for match in pattern.finditer(excerpt):
        month1, day1, year1, month2, day2, year2 = match.groups()
        try:
            start_date = datetime.strptime(
                f"{month1} {day1} {year1}", "%B %d %Y"
            ).date()
        except ValueError:
            try:
                start_date = datetime.strptime(
                    f"{month1} {day1} {year1}", "%b %d %Y"
                ).date()
            except ValueError:
                continue
        try:
            end_date = datetime.strptime(
                f"{month2} {day2} {year2}", "%B %d %Y"
            ).date()
        except ValueError:
            try:
                end_date = datetime.strptime(
                    f"{month2} {day2} {year2}", "%b %d %Y"
                ).date()
            except ValueError:
                continue

        # Quellen nennen den letzten aktiven Tag; intern ist das Ende exklusiv.
        end_exclusive = end_date + timedelta(days=1)
        if start_date <= now.date() < end_exclusive:
            return (
                datetime.combine(start_date, datetime.min.time(), tzinfo=TIMEZONE),
                datetime.combine(end_exclusive, datetime.min.time(), tzinfo=TIMEZONE),
            )

    return None

def parse_rockstar_date(value):
    if not value:
        return None
    for pattern in ("%m/%d/%y, %I:%M %p", "%m/%d/%Y, %I:%M %p"):
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(TIMEZONE) if parsed.tzinfo else parsed
    except ValueError:
        return None


def is_gta_online_post(title, url=""):
    """Erkennt GTA-Online-Beiträge, ohne allgemeine GTA+- oder andere Spiel-News."""
    searchable = f"{title} {url}".lower()
    if re.search(r"red dead|grand theft auto\s*vi|\bgta\s*vi\b", searchable, re.I):
        return False
    return bool(re.search(r"grand theft auto online|\bgta(?:\s+|-)online\b", searchable, re.I))


def fetch_rockstar_posts():
    """Lädt einen ausreichend großen Newswire-Ausschnitt in einer Anfrage.

    Die Rockstar-Schnittstelle bietet für diese Abfrage keinen verlässlichen
    Offset-Mechanismus. Deshalb wird die gewünschte Trefferzahl über limit
    angefordert, statt Seitenzahlen zu simulieren.
    """
    response = requests.post(
        ROCKSTAR_API,
        json={
            "query": ROCKSTAR_QUERY,
            "variables": {
                "locale": "en_us",
                "limit": ROCKSTAR_MAX_POSTS,
            },
        },
        headers={**HEADERS, "Content-Type": "application/json"},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("errors"):
        raise RuntimeError(f"Rockstar GraphQL-Fehler: {data['errors']}")
    posts = data.get("data", {}).get("posts", {}).get("results")
    if not isinstance(posts, list):
        raise RuntimeError("Rockstar lieferte keine gültige Beitragsliste.")
    print(f"Rockstar Newswire: {len(posts)} Beiträge geladen (Limit {ROCKSTAR_MAX_POSTS})")
    return posts, response


def get_rockstar(now=None, window=None):
    """Liest Rockstar-Beiträge über die Newswire-API statt über die JS-Webseite."""
    now = now or datetime.now(TIMEZONE)
    start, end = window or weekly_window(now)
    print("Quelle wird gelesen: Rockstar Newswire (offizielle Schnittstelle)")
    try:
        posts, response = fetch_rockstar_posts()

        blocks = []
        relevant = 0
        for post in posts:
            title = clean(post.get("title"))
            url_path = post.get("url") or ""
            published = parse_rockstar_date(post.get("created"))
            if not title or not published or not (start.date() <= published.date() < end.date()):
                continue
            # Nur Beiträge übernehmen, die ausdrücklich GTA Online betreffen.
            # Ein bloßes "GTA+" reicht nicht: Das kann auch andere Meldungen erfassen.
            if not is_gta_online_post(title, url_path):
                continue

            url = url_path if url_path.startswith("http") else "https://www.rockstargames.com" + url_path
            relevant += 1
            blocks.append({
                "text": title,
                "context": ["Rockstar Newswire", title, published.strftime("%d.%m.%Y")],
                "preview": bool(re.search(
                    r"coming soon|coming this week|will be available|arrives next",
                    title, re.I
                )),
                "url": url,
            })

            # Artikeltext laden, damit konkrete Inhalte klassifiziert werden können.
            try:
                article = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
                article.raise_for_status()
                soup = BeautifulSoup(article.text, "html.parser")
                for node in soup.select("script, style, nav, footer, header, aside, noscript, form"):
                    node.decompose()
                root = soup.find("article") or soup.find("main") or soup
                article_headings = []
                for node in root.find_all(["h2", "h3", "p", "li"]):
                    value = clean(node.get_text(" ", strip=True))
                    if node.name in ("h2", "h3"):
                        level = int(node.name[1])
                        while article_headings and article_headings[-1][0] >= level:
                            article_headings.pop()
                        if value:
                            article_headings.append((level, value))
                        continue

                    if len(value) >= 12:
                        heading_context = [heading for _, heading in article_headings]
                        blocks.append({
                            "text": value,
                            "context": ["Rockstar Newswire", title, *heading_context],
                            "preview": False,
                            "url": url,
                        })
            except requests.RequestException as exc:
                print(f"Artikeltext nicht lesbar ({title}): {exc}")

        print(
            f"HTTP {response.status_code} | {len(posts)} Rockstar-Beiträge aus bis zu "
            f"einem begrenzten Abruf geprüft | "
            f"{relevant} GTA-Online-Beiträge im Zeitraum "
            f"{start:%d.%m.}–{(end - timedelta(days=1)):%d.%m.%Y}"
        )
        return {"name": "Rockstar Newswire", "blocks": blocks}
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        print(f"Rockstar-Abruffehler: {exc}")
        return None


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
        page_window = parse_source_window(root.get_text(" ", strip=True)[:2500])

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

        return {"name": name, "blocks": blocks, "window": page_window}

    except requests.RequestException as exc:
        print(f"Abruffehler bei {name}: {exc}")

    except Exception as exc:
        print(f"Auslesefehler bei {name}: {exc}")

    return None


def get_weekly_source(fetch_page=None, now=None):
    """Nutzt nur Quellen, deren ausdrücklich genannter Zeitraum zur aktuellen Woche passt."""
    fetch_page = fetch_page or get_page
    expected_window = weekly_window(now)

    for name, url in (PRIMARY_SOURCE, FALLBACK_SOURCE):
        page = fetch_page(name, url)
        if not page:
            continue

        if page.get("window") == expected_window:
            print(f"{name}: Wochenzeitraum bestätigt.")
            return page

        print(
            f"{name}: Seite erreichbar, aber kein eindeutig passender "
            "Wochenzeitraum – Inhalte werden nicht übernommen."
        )

    print("Keine Quelle mit eindeutig bestätigtem aktuellem Wochenzeitraum gefunden.")
    return None


def is_editorial_noise(text):
    """Filtert Seiteneinleitungen, Navigationsreste und reine Abschnittstitel."""
    value = normalize(text)

    if len(value) < 12:
        return True

    noise_patterns = (
        r"^on this page\b",
        r"^here you can always stay up to date\b",
        r"^here you find the current gta\b",
        r"^this page is updated every week\b",
        r"^main info\b",
        r"^gta online weekly update$",
        r"^gta rp bonuses$",
        r"^in game discounts$",
        r"^showrooms test rides$",
        r"^other bonuses$",
        r"^weekly bonuses$",
        r"^announced boosts$",
        r"^kortz center heist primary targets$",
        r"^salvage yard robberies$",
        r"^premium race trials$",
        r"^gun van primary discounts$",
    )
    return any(re.search(pattern, value, re.IGNORECASE) for pattern in noise_patterns)


def classify(text, context):
    """Ordnet konkrete Angebotszeilen ein; Überschriften dürfen nichts erzwingen."""
    if is_editorial_noise(text):
        return None

    searchable = clean(text)

    for category, patterns in CATEGORIES.items():
        if any(
            re.search(pattern, searchable, re.IGNORECASE)
            for pattern in patterns
        ):
            return category

    return None


def is_preview_content(text):
    """Verhindert, dass redaktionelle Hinweise als Vorabmeldung erscheinen."""
    value = clean(text).lower()
    disclaimer_patterns = (
        r"individual dates? .* not confirmed",
        r"payout rates? .* not confirmed",
        r"dates? and .* not confirmed",
        r"not confirmed by rockstar",
        r"subject to change",
        r"details? .* (?:not|isn't|aren't) confirmed",
        r"keine .* bestätigt",
        r"nicht bestätigt",
    )
    return not any(re.search(pattern, value, re.IGNORECASE) for pattern in disclaimer_patterns)


def collect(sources):
    items = {}
    preview = {}

    for source in sources:
        source_name = source["name"]

        for block in source["blocks"]:
            text = block["text"]
            key = normalize(text)

            if not key or len(key) < 5 or is_editorial_noise(text):
                continue

            if block["preview"] and is_preview_content(text):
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
            label += " | ergänzt durch " + " / ".join(others)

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

    weekly_source = get_weekly_source()
    if weekly_source:
        sources.append(weekly_source)

    # Nur ein ausdrücklich genannter und aktuell gültiger Zeitraum darf
    # die Rockstar-Auswertung steuern. Veraltete Seitenangaben werden ignoriert.
    rockstar = get_rockstar(window=weekly_source.get("window") if weekly_source else None)
    if rockstar:
        sources.append(rockstar)

    print("\nBericht wird erstellt ...\n")
    print(create_report(sources))
    print("\nAuswertung abgeschlossen.")


if __name__ == "__main__":
    main()
