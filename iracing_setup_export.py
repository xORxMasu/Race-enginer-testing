"""Read an iRacing Garage Export .htm file without inventing legal settings.

The export shows garage values, including post-run readouts. It does NOT
prove editability, legal ranges, or click increments. Never feed this output
directly into a numeric optimizer without independent garage validation.
"""
from html import unescape
import re

HEADING = re.compile(r"<h2\b[^>]*>(.*?)</h2\s*>", re.I | re.S)
BREAK = re.compile(r"<br\s*/?>", re.I)
UNDERLINED = re.compile(r"<u\b[^>]*>(.*?)</u\s*>", re.I | re.S)
TAG = re.compile(r"<[^>]*>")

def clean(fragment):
    return re.sub(r"\s+", " ", unescape(TAG.sub("", fragment))).strip()

def field_key(label):
    return "".join(
        part[:1].upper() + part[1:]
        for part in re.findall(r"[A-Za-z0-9]+", label)
    )

def parse_export(source):
    """Parse native iRacing setup HTML into car, track and sectioned values.

    Tires and chassis use duplicate headings; preserve both rather than
    overwriting. All original value text and units are retained.
    """
    if isinstance(source, bytes):
        source = source.decode("utf-8-sig", errors="replace")
    if not isinstance(source, str) or "iRacing.com Simulator" not in source:
        raise ValueError("Not a recognizable iRacing garage HTML export")
    sections = list(HEADING.finditer(source))
    if len(sections) < 4:
        raise ValueError("No recognizable garage sections")
    title = clean(sections[0].group(1))
    header = re.search(
        r"(?is)(.*?)\s+setup:\s*(.*?)\s+track:\s*(.+)$", title
    )
    if not header:
        raise ValueError("Missing car, setup or track metadata")
    car, setup_name, track = (part.strip() for part in header.groups())
    car = re.sub(
        r"(?i)^iRacing\.com Motorsport Simulations\s+", "", car
    ).strip()
    setup = {"Tires": {}, "Chassis": {}}
    phase = "Tires"
    seen = set()
    for index, heading_match in enumerate(sections[1:], start=1):
        heading = clean(heading_match.group(1)).strip(":").upper()
        if heading == "NOTES":
            break
        if heading == "FRONT":
            phase = "Chassis"
        if heading not in {
            "LEFT FRONT", "RIGHT FRONT", "LEFT REAR", "RIGHT REAR",
            "FRONT", "REAR", "TIRE TYPE", "IN-CAR DIALS",
        }:
            continue
        section = "General" if heading == "TIRE TYPE" else field_key(heading.lower())
        identity = (phase, section)
        if identity in seen:
            raise ValueError("Duplicate garage section")
        seen.add(identity)
        values = setup[phase].setdefault(section, {})
        end = (
            sections[index + 1].start()
            if index + 1 < len(sections) else len(source)
        )
        block = source[heading_match.end():end]
        last_key = None
        for chunk in BREAK.split(block):
            readings = [clean(v) for v in UNDERLINED.findall(chunk)]
            label = clean(UNDERLINED.sub("", chunk))
            if readings and label.casefold() == "of" and last_key == "ShockDeflection":
                values["ShockDeflectionLimit"] = readings[0]
                continue
            # Real GR86 exports include labels without ':' (e.g.
            # 'Bump Rubber Length<u>0.984</u>'). That is a NEW field,
            # not another toe or shock readout.
            if readings and label and label.casefold() != "of":
                key = field_key(label.split(":", 1)[0].strip())
                if not key:
                    continue
                last_key = key
                if readings:
                    values[key] = (
                        readings[0] if len(readings) == 1 else readings
                    )
            elif readings and last_key:
                prior = values.get(last_key)
                if prior is not None:
                    values[last_key] = (
                        prior if isinstance(prior, list) else [prior]
                    ) + readings
    if not setup["Tires"] or not setup["Chassis"]:
        raise ValueError("Export missing tire or chassis sections")
    return {
        "car": car, "track": track, "setup_name": setup_name,
        "setup": setup, "legal_values_verified": False,
    }
