"""Rule-based de-identification after the HIPAA Safe Harbor method, and tamper-evident stamps.

The identifiers known for the case are removed wherever they appear and however they are written: with or without
accents, capitals, hyphens or brackets. Patterns catch those free text can hold without being known in advance. Each
becomes a numbered token such as [NAME_1]; the token map stays inside the VPC. Text in which a known identifier
survived is never stamped, and only stamped text may reach the external model.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import lru_cache

POLICY_VERSION = "safe-harbor/2"

# ---------- Text as the patterns read it ----------

# What looks alike is read as the plain one: dashes, quotes, dots, the few Latin letters Unicode does not take apart,
# and the Cyrillic and Greek ones that pass for Latin.
ALIKE = str.maketrans({**dict.fromkeys("‐‑‒–—―−", "-"), **dict.fromkeys("‘’ʼ′`´", "'"), **dict.fromkeys("·•∙", "."),
                       **dict(zip("øØłŁđĐðÐıßæÆœŒ", "oOlLdDdDisaAoO", strict=True)),
                       **dict(zip("АВЕІЈКМНОРСТУХаеіјорсухѕΑΒΕΖΗΙΚΜΝΟΡΤΥΧο",
                                  "ABEIJKMHOPCTYXaeijopcyxsABEZHIKMNOPTYXo", strict=True))})


def _clean(text: str) -> str:
    """Accents joined to their letters, and nothing without a width between two of them."""
    return "".join(c for c in unicodedata.normalize("NFC", text) if unicodedata.category(c) != "Cf")


@lru_cache(maxsize=256)
def _plain(text: str) -> str:
    """The same text without its accents, character for character: a place in one is the same place in the other."""
    return "".join(unicodedata.normalize("NFKD", c)[0] for c in text.translate(ALIKE))


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", _plain(text))


# ---------- What has the shape of an identifier ----------

_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December", "Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug", "Sept", "Sep", "Oct", "Nov", "Dec"]
# In small letters, "may" and "march" are verbs.
MONTH = "(?:{})".format("|".join([*_MONTHS, *(m.upper() for m in _MONTHS),
                                  *(m.lower() for m in _MONTHS if m not in ("May", "March", "Mar"))]))
YEAR = r"(?:\d{4}|'?\d{2})"
STATE = ("(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|"
         "V[AT]|W[AIVY]|New Mexico|Texas|Arizona|Colorado)")
UNIT = r"(?:,?\s+(?:(?:Apt|Apartment|Suite|Ste|Unit)\b\.?\s*|#\s*)[A-Za-z0-9-]+)?"

# Read in order, over the plain text: earlier patterns win over overlapping later ones. A pattern that needs the words
# around an identifier to know it for one names it `it`, and only that part goes.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [(kind, re.compile(shape, re.ASCII | flags)) for kind, shape, flags in [
    ("EMAIL", r"\b[\w.+-]+@[\w-]+\.[\w.-]*\w", 0),
    # An address goes to its end, and a name in it may be a token by now.
    ("URL", r"\b(?:https?://|www\.)\S*[\w/\]]", re.I),
    ("URL", r"\b(?:[a-z0-9-]+\.)+(?:com|org|net|edu|gov|info|health|example)\b(?::\d+)?(?:/(?:\S*[\w/\]])?)?", re.I),
    ("IP", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", 0),
    ("SSN", r"\b\d{3}[-. ]\d{2}[-. ]\d{4}\b", 0),
    ("PHONE", r"(?<![\w.])(?:\+?1[\s./-]{0,2})?(?:\(\d{3}\)|\d{3})[\s./-]{0,3}\d{3}[\s./-]{0,3}\d{4}\b", 0),
    # Seven digits with a dash in them, unless they are the two ends of a dose.
    ("PHONE", r"\b[2-9]\d{2}-\d{4}\b(?!\s*(?:mg|mcg|g|ml|units?|iu|steps|k?cal|calories|feet|ft|m|meters)\b)", re.I),
    # A record number has a digit in it: "policy sentence" is prose, and so is "policy: 12-week".
    ("RECORD_NUMBER", r"\b(?:MRN|MBI|SSN|medical record|member|account|acct|policy|subscriber|beneficiary|license|"
                      r"serial|chart|claim|group|authorization|auth)\b[\s:#=.]*"
                      r"(?:(?:number|num|no|ID|is|was)\b[\s:#=.]*){0,3}"
                      r"(?P<it>(?!\d+-[A-Z]{3,}\b)(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{3,})\b", re.I),
    ("RECORD_NUMBER", r"\b\d[A-Z][A-Z0-9]\d-?[A-Z][A-Z0-9]\d-?[A-Z]{2}\d{2}\b", 0),  # the number on a Medicare card
    ("RECORD_NUMBER", r"\b(?!(?:CPT|HCPCS|ICD|LCD|NCD|NDC|DRG)-?\d)[A-Z]{2,5}-?\d{5,}\b", 0),
    # Before the others, or 14-Nov-53 would be read as the 53rd of November and keep its 14.
    ("DATE", rf"\b\d{{1,2}}(?:st|nd|rd|th)?[\s.-]*(?:of\s+)?{MONTH}[\s.,-]*'?\d{{2}}(?!\w|,?\s*\d{{4}}\b)", 0),
    ("DATE", rf"\b{MONTH}\.?[\s-]+\d{{1,2}}(?:st|nd|rd|th)?(?:(?:,\s*|\s+|-){YEAR})?(?!\w)", 0),
    ("DATE", rf"\b\d{{1,2}}(?:st|nd|rd|th)?[\s-]*(?:of\s+)?{MONTH}(?![A-Za-z])\.?(?:[\s,-]*{YEAR}(?!\w))?", 0),
    ("DATE", rf"\b{MONTH}\.?,?(?:\s+(?:of\s+)?|-)(?:\d{{4}}|'\d{{2}})(?!\w)", 0),
    ("DATE", r"\b(?:January|February|April|June|July|August|September|October|November|December)\b", 0),
    ("DATE", r"\b(?:in|since|until|last|by|early|late|mid)[\s-]+(?P<it>March|May)\b", 0),
    ("DATE", r"\b\d{4}([-/.])\d{2}\1\d{2}(?:T[\d:.]+(?:Z|[+-]\d{2}:\d{2})?)?(?!\w)", 0),
    ("DATE", r"\b\d{1,2}([-/.])\d{1,2}\1(?:\d{4}|\d{2})\b", 0),
    ("DATE", r"\b\d{1,2}\s?/\s?\d{1,2}\s?/\s?(?:\d{4}|\d{2})\b", 0),
    ("DATE", r"\b\d{1,2}/\d{4}\b", 0),
    ("DATE", r"\b(?:born|DOB|birth ?date|date of birth)\b[\s:]*(?P<it>\d{6})\b", re.I),
    ("DATE", r"\b(?:on|since|dated|born|DOB)\s+(?P<it>(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01]))\b(?!/)", re.I),
    ("RECORD_NUMBER", r"\b\d{7,}\b", 0),  # no measurement has so many digits
    ("RECORD_NUMBER", r"\b(?=[A-Z]*\d)(?=\d*[A-Z])[A-Z0-9]{10,}\b", 0),
    ("ADDRESS", r"\b\d{1,6}\s+(?:[A-Z][a-z]+\s){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Way|Boulevard|"
                rf"Blvd|Court|Ct|Place|Pl|Trail|Trl|Circle|Cir)\b\.?{UNIT}", 0),
    ("ADDRESS", r"\b\d{1,6}\s+(?:Avenida|Calle|Callejon|Camino|Caminito|Paseo|Placita|Plaza|Via|Vista)"
                rf"(?:\s+(?:de|del|el|la|las|los|[A-Z][a-z]+)\b)+{UNIT}", 0),  # as streets are named in Santa Fe
    ("ADDRESS", r"\bP\.?\s?O\.?\s?Box\s+\d+\b", re.I),
    ("ZIP", rf"\b{STATE}\s+\d{{5}}(?:-\d{{4}})?\b", 0),
    ("AGE_OVER_89", r"\b(?:9\d|1[0-2]\d)[\s-]*(?:(?:years?|yrs?)\b\.?[\s-]*(?:old|of\s+age)\b|y(?:\.?\s?/?\s?o)?\b\.?)",
     re.I),
    ("AGE_OVER_89", r"\b(?:ninety(?:[\s-]+(?:one|two|three|four|five|six|seven|eight|nine))?|"
                    r"(?:a|one)\s+hundred(?:(?:\s+and)?\s+\w+)?)[\s-]+years?[\s-]+(?:old|of\s+age)\b", re.I),
    ("AGE_OVER_89", r"\bage[ds]?\b:?\s*(?P<it>9\d|1[0-2]\d)\b", re.I),
]]

# ---------- What the chart knows, however it is written ----------

_START, _END = r"(?<![^\W_])", r"(?![^\W_])"
_START_NAME, _END_NAME = r"(?<![^\W\d_])", r"(?![^\W\d_])"  # a digit may touch a name: romero54
_WORD_GAP, _DIGIT_GAP = r"(?:\s+|,\s*|[_./'-])?", r"[\s()./_-]{0,3}"
_TITLE = r"(?<=\bMr\s)|(?<=\bMs\s)|(?<=\bMrs\s)|(?<=\bMr\.\s)|(?<=\bMs\.\s)|(?<=\bMrs\.\s)"
_STREETS = {"Street": "St", "Avenue": "Ave", "Road": "Rd", "Lane": "Ln", "Drive": "Dr", "Boulevard": "Blvd",
            "Court": "Ct", "Place": "Pl", "Trail": "Trl", "Circle": "Cir"}
_PARTICLES = {"De", "Del", "Di", "Du", "El", "La", "Le", "St", "Jr", "Sr", "II", "IV"}
_ORDINARY = {"Am", "An", "As", "At", "Be", "By", "Do", "Go", "He", "If", "In", "Is", "It", "Me", "My", "No", "Of", "On",
             "Or", "So", "To", "Up", "Us", "We"}


def _name_parts(name: str) -> list[str]:
    """What a person may be called by: every part of two letters or more, but not an initial, a "de la" or a "Jr"."""
    parts = [(part, "".join(_words(part))) for part in re.split(r"[\s-]+", name)]
    return [part for part, letters in parts if len(letters) > 2
            or (len(letters) == 2 and letters[0].isupper() and letters not in _PARTICLES)]


def _says_something(category: str, value: str) -> bool:
    """A name charted as "?" is nobody's, and neither is the telephone number "none"."""
    return bool(re.search(r"\d" if category in ("PHONE", "RECORD_NUMBER", "ZIP") else r"[^\W_]", _plain(value)))


def _patterns(category: str, value: str) -> list[re.Pattern[str]]:
    """The ways a person writes a value the chart knows, as patterns over plain text: the fullest first."""
    if not _says_something(category, value):
        return []
    words = _words(value)
    whole, digits = "".join(words), "".join(c for c in value if c.isdigit())
    start, end = (_START_NAME, _END_NAME) if category in ("NAME", "CITY") else (_START, _END)
    if category == "NAME" and len(whole) == 2:  # Ng and Li are names, "ng" and "li" are not; Do and No are both
        before = f"(?:{_TITLE})" if whole in _ORDINARY else start
        return [re.compile(f"{before}(?:{whole}|{whole.upper()}){end}")]
    if category == "NAME" and len(words) == 1:
        ways = [whole, r"[\s.-]".join(whole)]  # and spelled out
    elif category == "NAME":
        ways = [_WORD_GAP.join(words), words[0][0] + words[-1]]  # and as a user name: gromero
    elif category == "PHONE" and len(digits) >= 10:
        ways = [r"(?:\+?1[\s./-]{0,2})?\(?" + _DIGIT_GAP.join(digits[-10:]), _DIGIT_GAP.join(digits[-7:])]
    elif category in ("PHONE", "RECORD_NUMBER"):
        ways = [_DIGIT_GAP.join(whole)] + ([digits] if 6 <= len(digits) < len(whole) < 15 else [])
    elif category == "ADDRESS" and len(words) > 1 and words[0].isdigit():
        # The number and the street as far as it is written out, and the street without its number.
        named = [next((f"(?:{full}|{short})" for full, short in _STREETS.items() if word in (full, short)), word)
                 for word in words]
        rest = "".join(f"(?:{_WORD_GAP}{word}" for word in named[2:]) + ")?" * len(named[2:])
        ways = [f"{named[0]}{_WORD_GAP}{named[1]}{rest}"] + ([_WORD_GAP.join(named[1:3])] if len(named) > 2 else [])
    elif category == "ZIP":
        ways = [rf"{whole}(?:-\d{{4}})?"]
    elif category in ("CITY", "ADDRESS"):
        ways = [_WORD_GAP.join(words)]
    else:
        ways = [re.escape(_plain(value))]
    return [re.compile(f"{start}{way}{end}", re.I) for way in ways if way]


@dataclass
class PatientContext:
    """Identifiers known for a case. Lives in the VPC only; never serialized into a model prompt."""

    names: list[str] = field(default_factory=list)
    birth_date: date | None = None
    address_lines: list[str] = field(default_factory=list)
    city: str | None = None
    postal_code: str | None = None
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    record_numbers: list[str] = field(default_factory=list)  # MRN, member ID, account numbers, SSN

    def known_values(self) -> list[tuple[str, str]]:
        values: list[tuple[str, str]] = []
        for n in self.names:
            values.append(("NAME", n))
            values.extend(("NAME", part) for part in _name_parts(n))
        if self.birth_date:
            d = self.birth_date
            values += [("DATE", d.isoformat()), ("DATE", f"{d:%B} {d.day}, {d.year}"),
                       ("DATE", f"{d.month}/{d.day}/{d.year}"), ("DATE", f"{d.month:02d}/{d.day:02d}/{d.year}")]
        values += [("ADDRESS", a) for a in self.address_lines]
        if self.city:
            values.append(("CITY", self.city))
        if self.postal_code:
            values.append(("ZIP", self.postal_code))
        values += [("PHONE", p) for p in self.phones] + [("EMAIL", e) for e in self.emails]
        values += [("RECORD_NUMBER", r) for r in self.record_numbers]
        # Longest first so "Harold Jenkins" is replaced before "Harold". Where two are as long as each other the chart's
        # order stands, so that the same facts always make the same text, and a recorded reply to it is found again.
        return sorted(dict.fromkeys(v for v in values if v[1]), key=lambda v: -len(v[1]))


@dataclass
class DeidResult:
    text: str
    removed: Counter[str]
    token_map: dict[str, str]  # token -> original value. In-VPC only.


@dataclass(frozen=True)
class DeidStamp:
    policy: str
    text_sha256: str
    issued_at: str
    signature: str


@dataclass(frozen=True)
class StampedText:
    """De-identified text plus a stamp proving it passed this service unchanged."""

    text: str
    stamp: DeidStamp


class DeidentificationFailed(Exception):
    """A known identifier survived de-identification. Nothing is stamped."""


class SafeHarborDeidentifier:
    def __init__(self, signing_key: bytes):
        if len(signing_key) < 32:
            raise ValueError("the stamp signing key must be at least 32 bytes")
        self._key = signing_key

    def deidentify(self, text: str, ctx: PatientContext, tokens: dict[str, str] | None = None) -> DeidResult:
        token_map = dict(tokens or {})
        reverse = {self._same(v): k for k, v in token_map.items()}
        counters: Counter[str] = Counter(k.strip("[]").rsplit("_", 1)[0] for k in token_map)
        removed: Counter[str] = Counter()

        def token_for(category: str, value: str) -> str:
            key = self._same(value)
            if key not in reverse:
                counters[category] += 1
                reverse[key] = token = f"[{category}_{counters[category]}]"
                token_map[token] = reidentify(value, token_map)  # a link can hold a name that is a token by now
            return reverse[key]

        def replace(text: str, category: str, pattern: re.Pattern[str]) -> str:
            """The patterns read the plain text, and what they find is taken out of the text itself."""
            out, last = [], 0
            for m in pattern.finditer(_plain(text)):
                start, end = m.span("it" if "it" in pattern.groupindex else 0)
                out += [text[last:start],
                        "90 or older" if category == "AGE_OVER_89" else token_for(category, text[start:end])]
                last = end
                removed[category] += 1
            return "".join([*out, text[last:]])

        out = _clean(text)
        known = [(category, _patterns(category, value)) for category, value in ctx.known_values()]
        for part in (slice(0, 1), slice(1, None)):  # every value in full, and only then what is written of it in part
            for category, ways in known:
                for pattern in ways[part]:
                    out = replace(out, category, pattern)
        for category, pattern in PATTERNS:
            out = replace(out, category, pattern)
        if ctx.birth_date and ctx.birth_date.year <= date.today().year - 90:  # a year says an age over 89 too
            out = replace(out, "DATE", re.compile(rf"\b{ctx.birth_date.year}\b"))

        residual = self.residual_identifiers(out, ctx)
        if residual:
            raise DeidentificationFailed(f"{len(residual)} known identifier(s) survived de-identification")
        return DeidResult(out, +removed, token_map)

    @staticmethod
    def _same(value: str) -> str:
        """Muñoz and MUNOZ get one token, and so do (505) 555-0182 and 505.555.0182."""
        return re.sub(r"[\W_]+", "-", _plain(value).lower()).strip("-")

    @staticmethod
    def residual_identifiers(text: str, ctx: PatientContext) -> list[str]:
        """What the chart knows and the text still says. This looks in another way than the patterns do, so that one
        mistake does not get past both: the text is taken apart into words, and into all of its digits in a row."""
        rest = _plain(re.sub(r"\[[A-Z_]+_\d+\]", " ", _clean(text)))
        words = re.findall(r"[^\W\d_]+|\d+", rest)
        said, digits = f" {' '.join(words)} ".lower(), "".join(c for c in rest if c.isdigit())
        hits = []
        for category, value in ctx.known_values():
            if not _says_something(category, value):
                continue
            its_words = re.findall(r"[^\W\d_]+|\d+", _plain(value))
            whole, number = "".join(its_words), "".join(c for c in value if c.isdigit())
            if category == "NAME" and len(whole) == 2:
                found = whole not in _ORDINARY and (whole in words or whole.upper() in words)
            else:
                found = f" {' '.join(its_words)} ".lower() in said
            if category in ("PHONE", "RECORD_NUMBER") and len(number) >= 7 and len(whole) - len(number) <= 5:
                found = found or number[-10:] in digits
            if found:
                hits.append(value)
        return hits

    def stamp(self, result: DeidResult) -> StampedText:
        digest = hashlib.sha256(result.text.encode()).hexdigest()
        issued = datetime.now(UTC).isoformat(timespec="seconds")
        sig = hmac.new(self._key, f"{POLICY_VERSION}\n{digest}\n{issued}".encode(), hashlib.sha256).hexdigest()
        return StampedText(result.text, DeidStamp(POLICY_VERSION, digest, issued, sig))

    def verify(self, stamped: StampedText) -> bool:
        if not isinstance(stamped, StampedText) or not isinstance(stamped.stamp, DeidStamp):
            return False
        s = stamped.stamp
        if hashlib.sha256(stamped.text.encode()).hexdigest() != s.text_sha256:
            return False
        expected = hmac.new(self._key, f"{s.policy}\n{s.text_sha256}\n{s.issued_at}".encode(),
                            hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, s.signature)


def reidentify(text: str, token_map: dict[str, str]) -> str:
    """Put identifiers back into model output. Runs only inside the VPC."""
    for token, value in sorted(token_map.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(token, value)
    return text
