"""Pack the editable sources in design/ into the released T3 theme.

design/desk.css is the sidebar and chrome, design/newsroom.css and forecast-panel.css the
header rundown and forecasts, design/images.json every embedded picture. Run this after
editing any of them; themes/bfd-agora.json is generated.
"""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
design = root / "design"
theme = root / "themes/bfd-agora.json"
marker = "/* BFD newsroom */"

PEOPLE = ("Bobby", "Eli", "Kali", "Keith", "Mary", "Matias", "Nelson", "Pascal", "Reggie")
SPELLINGS = {"Matias": ("Matias", "Mat\\ED as")}
# Title or project text that identifies a client, and the mark it shows.
CAMP = "Camp Southern Ground"
CAMP_WORDS = ("Warrior Week", CAMP)
CLIENTS = (
    ("PA", ("PowerAdvice", "power-advice")),
    ("HSW", ("Healthspan", "longevity-strategist")),
    ("NCEE", ("NCEE",)),
    ("CSG", CAMP_WORDS),
    ("Trabian", ("Trabian",)),
)
ASK = '[aria-label*=", Approval"],[aria-label*=", Input"],[aria-label*=", Request"]'
RUN = '[aria-label*=", Working"],[aria-label*=", Goal"],[aria-label*=", Setting up"],[aria-label*=", Waiting"]'
MOVING = RUN + ',[aria-label*=", Failed"],[aria-label*=", Limited"]'
# A verb ends at a space, or at the comma before the row's state when it is the whole title.
SOFT = ",".join(
    f'[aria-label*=": {verb}{end}" i]'
    for verb in ("Review", "Brief", "Read", "Look at", "Watch", "See")
    for end in (" ", ",")
)
FRAGMENTS = {
    # A NEEDS title that only asks someone to look is news, not a task.
    "SOFT": SOFT,
    "ONLY": ASK + ',[aria-label^="NEEDS "][aria-label*=": "]:not(' + SOFT + ")",
    "RUN": MOVING,
    "LIVE": MOVING + "," + ASK,
    "FACTORY": '[data-thread-item*=":mcp:launch:"],[data-thread-item*=":thread:delegated-task:"],[data-thread-item*=":thread:subagent:"]',
    "NEWS": '[aria-label^="UPDATE: "],[aria-label^="NEEDS "][aria-label*=": "]:is(' + SOFT + ")",
    "SORTED": ASK + ',[aria-label^="NEEDS "][aria-label*=": "],[aria-label^="UPDATE: "]',
}


def faces() -> str:
    rules = []
    for person in PEOPLE:
        ends = ",".join(
            f'[aria-label$=" \\B7  {name}" i],[aria-label*=" \\B7  {name}, " i]'
            for name in SPELLINGS.get(person, (person,))
        )
        rules.append(
            f'li[data-thread-item]:has([data-sidebar-row]:is({ends}))'
            f'{{--bfd-who-on:"";--bfd-who:var(--bfd-av-{person.lower()})}}'
        )
    return "".join(rules)


def clients() -> str:
    rules = []
    for code, names in CLIENTS:
        match = ",".join(f'[aria-label*="{name}" i]' for name in names)
        rules.append(
            f'[data-testid=sidebar-row-card]:is({match})'
            f'{{--bfd-client-icon:var(--mark-{code});--bfd-client-mark:""}}'
        )
    return "".join(rules)


# Sections for a person's own work, named after the work. A thread sits under the first
# subject its title or project matches; the last one takes whatever is left.
SUBJECTS = (
    ("Healthspan Wealth", ("Healthspan", "longevity-strategist")),
    ("PowerAdvice", ("PowerAdvice", "power-advice")),
    ("NCEE", ("NCEE",)),
    (CAMP, CAMP_WORDS),
    ("Trabian", ("Trabian",)),
    ("The blog and site", ("blog", "bfd-front-door", "bfd-cms")),
    ("Everything else you started", ()),
)
DONE = '[aria-label*=", Done"]'


def subjects() -> str:
    """One section per subject. A row is in play unless only the person can act on it
    (that has its own section) or it is an update they already opened. The shared test
    is written once and the subjects nest inside it, which keeps the theme small."""
    mine = f":not({FRAGMENTS['ONLY']}):not(:is({FRAGMENTS['NEWS']}):not({FRAGMENTS['LIVE']},{DONE}))"
    rules, earlier = [], []
    for index, (title, names) in enumerate(SUBJECTS):
        match = ",".join(f'[aria-label*="{name}" i]' for name in names)
        row = "[data-sidebar-row]" + (f":is({match})" if match else "")
        if earlier:
            row += f":not({','.join(earlier)})"
        rules.append(
            f'&:has({row}){{order:{index - 19};&:nth-child(1 of &){{--bfd-h:"{title}";--bfd-hcol:var(--bfd-ink)}}}}'
        )
        if match:
            earlier.append(match)
    return (
        f"&:not({FRAGMENTS['FACTORY']}):has([data-sidebar-row]{mine}){{--bfd-plain:none;"
        f'& [data-sidebar-row]{DONE}{{--bfd-say:"Ready";--bfd-saycol:var(--bfd-blue)}}'
        f'& [data-sidebar-row]:is({RUN}){{--bfd-say:"Still going";--bfd-saycol:var(--bfd-mint)}}'
        '& [data-sidebar-row]:is([aria-label*=", Failed"],[aria-label*=", Limited"]){--bfd-say:"Being fixed";--bfd-saycol:var(--bfd-stuck)}'
        + "".join(rules) + "}"
    )


def pack(source: str) -> str:
    """Drop comments and layout whitespace. Quoted strings and url() bodies are kept whole."""
    source = source.replace("/*FACES*/", faces()).replace("/*CLIENTS*/", clients()).replace("/*SUBJECTS*/", subjects())
    for name, text in FRAGMENTS.items():
        source = source.replace(f"/*{name}*/", text)
    parts = re.split(r'("(?:[^"\\]|\\.)*")', source)
    for index in range(0, len(parts), 2):
        text = re.sub(r"/\*.*?\*/", "", parts[index], flags=re.DOTALL)
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r" ?([{};,>]) ?", r"\1", text)
        parts[index] = text.replace(";}", "}")
    return "".join(parts).strip()


def pack_newsroom() -> str:
    source = "\n".join((design / name).read_text() for name in ("newsroom.css", "forecast-panel.css"))
    # Leave standalone author notes in the source so server-local stories have room.
    lines = [line for line in source.splitlines() if not re.fullmatch(r"\s*/\*[^*]*\*/\s*", line)]
    packed = "\n".join(lines)
    # These delimiters already separate CSS tokens. Preserve escaped line breaks in strings.
    if "\\\n" not in packed:
        packed = "\n".join(line.lstrip(" \t") for line in lines)
        # With multiline strings excluded, a brace at the end of a source line is a delimiter.
        packed = re.sub(r" (?=[{}]$)", "", packed, flags=re.MULTILINE)
        packed = re.sub(r"(?<!\\)([{};])\n", r"\1", packed)
    return packed


def main() -> None:
    document = json.loads(theme.read_text())
    images = json.loads((design / "images.json").read_text())
    pictures = ":root{" + ";".join(f"{name}:{value}" for name, value in images.items()) + "}"
    document["css"] = "\n".join([pictures + pack((design / "desk.css").read_text()), marker, pack_newsroom(), ""])
    theme.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    print(f"{theme.name}: {len(document['css']):,} of 50,000 characters")


if __name__ == "__main__":
    main()
