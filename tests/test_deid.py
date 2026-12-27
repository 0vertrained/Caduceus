"""Safe Harbor de-identification and stamps."""

from __future__ import annotations

from datetime import date

import pytest

from caduceus.deid import safe_harbor
from caduceus.deid.safe_harbor import (
    DeidentificationFailed,
    DeidResult,
    PatientContext,
    SafeHarborDeidentifier,
    StampedText,
    reidentify,
)

CTX = PatientContext(
    names=["Zebediah Quillfeather", "Marisol Quillfeather"],
    birth_date=date(1954, 3, 14),
    address_lines=["1742 Calle Ventana"],
    city="Santa Fe",
    postal_code="87505",
    phones=["505-555-0143"],
    emails=["zq@example.net"],
    record_numbers=["MV-0099812", "HUM884417", "123-45-6789"],
)

NOTE = (
    "Zebediah Quillfeather (DOB 03/14/1954, MRN MV-0099812) lives at 1742 Calle Ventana, Santa Fe, NM 87505 "
    "with his wife Marisol. Call 505-555-0143 or zq@example.net. Member ID HUM884417, SSN 123-45-6789. "
    "Seen March 14, 2026 and again on 2026-08-14 and 9/2/2026. Portal: https://portal.example.org/zq "
    "from 10.1.2.3. His 92-year-old father also had back pain. Requested CPT 72148 for M54.50; "
    "AHI 22 events per hour after 6 weeks of therapy."
)

PLANTED = ["Zebediah", "Quillfeather", "Marisol", "03/14/1954", "MV-0099812", "1742 Calle Ventana", "Santa Fe",
           "87505", "505-555-0143", "zq@example.net", "HUM884417", "123-45-6789", "March 14, 2026", "2026-08-14",
           "9/2/2026", "portal.example.org", "10.1.2.3", "92-year-old"]


def test_removes_every_planted_identifier(deid):
    out = deid.deidentify(NOTE, CTX)
    for value in PLANTED:
        assert value not in out.text, value
    assert "90 or older" in out.text
    assert {"NAME", "DATE", "PHONE", "EMAIL", "RECORD_NUMBER", "ADDRESS", "URL", "IP"} <= set(out.removed)


@pytest.mark.parametrize("text,leak", [
    ("Daughter can be reached at (505) 555-0199.", "555-0199"),
    ("Neighbor's cell 505.555.0177 is on file.", "555.0177"),
    ("Records were faxed to +1 505 555 0188.", "555 0188"),
    ("Old SSN 987-65-4320 appears on the scanned card.", "987-65-4320"),
    ("Send results to caregiver@mail.example.com.", "caregiver@mail.example.com"),
    ("Policy number QX7781203 for the secondary plan.", "QX7781203"),
    ("Visit on Sept 3, 2025 was cancelled.", "Sept 3"),
    ("Lives at 88 Camino Real Road with family.", "88 Camino Real Road"),
    ("Mailing address ends Albuquerque, NM 87102.", "87102"),
    ("Patient is a 101 year old veteran.", "101 year"),
])
def test_patterns_catch_identifiers_not_known_in_advance(deid, text, leak):
    """The pattern layer must work on its own: these identifiers are not in the case context."""
    out = deid.deidentify(text, PatientContext())
    assert leak not in out.text


def test_keeps_clinical_content(deid):
    out = deid.deidentify(NOTE, CTX)
    for keep in ["CPT 72148", "M54.50", "AHI 22", "6 weeks", "back pain"]:
        assert keep in out.text, keep


def test_reidentifies_inside_the_vpc(deid):
    out = deid.deidentify(NOTE, CTX)
    assert "Zebediah Quillfeather" in reidentify(out.text, out.token_map)


def test_same_value_same_token_across_calls(deid):
    first = deid.deidentify("Zebediah Quillfeather was seen.", CTX)
    second = deid.deidentify("Plan for Zebediah Quillfeather.", CTX, tokens=first.token_map)
    token = next(t for t, v in first.token_map.items() if v == "Zebediah Quillfeather")
    assert token in second.text


def test_residual_check_finds_survivors(deid):
    assert deid.residual_identifiers("Plan for zebediah.", CTX) == ["Zebediah"]
    assert deid.residual_identifiers("Plan for [NAME_1].", CTX) == []


def test_stamp_verifies_and_detects_tampering(deid):
    stamped = deid.stamp(deid.deidentify(NOTE, CTX))
    assert deid.verify(stamped)
    assert not deid.verify(StampedText(stamped.text + " Zebediah", stamped.stamp))
    assert not SafeHarborDeidentifier(b"a-different-key-also-at-least-32-bytes!!").verify(stamped)
    assert not deid.verify("plain string")  # type: ignore[arg-type]


def test_short_signing_key_rejected():
    with pytest.raises(ValueError):
        SafeHarborDeidentifier(b"short")


def test_stamp_covers_exact_text(deid):
    result = DeidResult("[NAME_1] has back pain.", {}, {})  # type: ignore[arg-type]
    stamped = deid.stamp(result)
    assert stamped.stamp.text_sha256 and stamped.stamp.policy == "safe-harbor/2"


def test_a_labelled_record_number_needs_a_digit_so_prose_after_a_label_survives():
    from caduceus.deid.safe_harbor import PatientContext, SafeHarborDeidentifier
    deid = SafeHarborDeidentifier(b"k" * 32)
    out = deid.deidentify("Coverage policy sentence: covered. Policy number: HX4471209. Member ID AB12345.",
                          PatientContext(names=[]))
    assert "policy sentence" in out.text and "HX4471209" not in out.text and "AB12345" not in out.text
    assert out.removed["RECORD_NUMBER"] == 2


def test_the_fixed_text_prompts_are_built_from_loses_nothing():
    """Words that carry no PHI (the facts' labels, every criterion and policy sentence) reach the model as written:
    the leakage suite checks under-removal, and this checks over-removal by a pattern's false positive."""
    from caduceus.criteria.loader import load_library
    from caduceus.deid.safe_harbor import PatientContext, SafeHarborDeidentifier
    from tests.conftest import DATA

    labels = ["Patient:", "Requested service:", "Criteria:", "Source:", "Payer:", "Payer's reason for denial:",
              "Criterion the payer cited:", "Coverage policy sentence:", "What the record shows:",
              "awaiting clinician attestation", "met.", "not met."]
    library = load_library(DATA / "policies")
    texts = labels + [t for s in library.values() for c in s.criteria
                      for t in (c.text, c.policy_sentence, c.attestation_question or "")]
    deid = SafeHarborDeidentifier(b"k" * 32)
    removed = {t: dict(out.removed) for t in texts if (out := deid.deidentify(t, PatientContext(names=[]))).removed}
    assert removed == {}


ANA = PatientContext(names=["Ana María Muñoz-Baca", "Linh Ng"], birth_date=date(1948, 11, 2), city="Española",
                     address_lines=["1126 Paseo Real Unit 7"], postal_code="87532", phones=["(505) 555-0182"],
                     record_numbers=["MV-204417", "999-84-5196"])


@pytest.mark.parametrize("text,sent", [
    ("[Munoz] walks with a cane.", "[[NAME_1]] walks with a cane."),
    ("BACA_ana_knee", "[NAME_1]_[NAME_2]_knee"),
    ("Mun\u0303oz, Mu\u00adñoz, MUÑOZ", "[NAME_1], [NAME_1], [NAME_1]"),
    ("Spelled M-U-Ñ-O-Z.", "Spelled [NAME_1]."),
    ("Ms. Ng takes 5 ng, NG by mouth", "Ms. [NAME_1] takes 5 ng, [NAME_1] by mouth"),
    ("Lives in Espanola, on Paseo Real.", "Lives in [CITY_1], on [ADDRESS_1]."),
    ("At 1126 Paseo Real until 2024", "At [ADDRESS_1] until 2024"),
    ("Cell 5055550182, or 555-0182", "Cell [PHONE_1], or [PHONE_2]"),
    ("MV204417, 204417, 999 84 5196", "[RECORD_NUMBER_2], [RECORD_NUMBER_3], [RECORD_NUMBER_1]"),
    ("munoz48.pdf, login abaca", "[NAME_1]48.pdf, login [NAME_2]"),
    ("Мuñоz in Cyrillic and Greek letters", "[NAME_1] in Cyrillic and Greek letters"),
])
def test_what_the_chart_knows_goes_however_it_is_written(deid, text, sent):
    assert deid.deidentify(text, ANA).text == sent


@pytest.mark.parametrize("text", [
    "11-2-1948", "11.2.48", "11–2–1948", "2 November 1948", "2-Nov-1948", "02NOV1948", "the 2nd of November, 1948",
    "1948/11/02", "19481102", "November 1948", "Nov ’48", "11/1948", "in November", "since May", "on 11/2",
    "11 / 2 / 1948",
])
def test_dates_go_in_every_order_people_write_them(deid, text):
    out = deid.deidentify(f"Seen {text}.", PatientContext()).text
    assert out in {f"Seen {before}[{kind}_1]." for before in ("", "in ", "on ", "since ", "the ")
                   for kind in ("DATE", "RECORD_NUMBER")}


@pytest.mark.parametrize("text,sent", [
    ("DOB 14-Nov-53, 8 Feb 31", "DOB [DATE_1], [DATE_2]"),
    ("Grade 4 June 3, 2026 and grade 4 June 13, 2026", "Grade 4 [DATE_1] and grade 4 [DATE_2]"),
    ("DOB: 110248, platelets 110248", "DOB: [DATE_1], platelets 110248"),
])
def test_a_day_before_the_month_is_told_from_a_number_before_a_date(deid, text, sent):
    assert deid.deidentify(text, PatientContext()).text == sent


def test_a_birth_year_goes_when_it_says_an_age_over_89(deid):
    sent = deid.deidentify("Born in 1931, seen 2/8/1931 to 2026.", PatientContext(birth_date=date(1931, 2, 8))).text
    assert sent == "Born in [DATE_2], seen [DATE_1] to 2026."
    assert deid.deidentify("Born in 1948.", ANA).text == "Born in 1948."


def test_a_street_goes_under_either_of_its_names(deid):
    ctx = PatientContext(address_lines=["418 Acequia Lane", "9 Canyon Rd"])
    sent = deid.deidentify("418 acequia ln, on Acequia Ln, 9 Canyon Road, 418 Acequia", ctx).text
    assert sent == "[ADDRESS_1], on [ADDRESS_4], [ADDRESS_3], [ADDRESS_2]"


@pytest.mark.parametrize("text", ["93 y.o. woman", "93-yr-old woman", "93yo woman", "93y woman", "aged 93", "Age: 104",
                                  "ninety-three years old", "a hundred and one years old"])
def test_an_age_over_89_goes_however_it_is_said(deid, text):
    out = deid.deidentify(text, PatientContext()).text
    assert "90 or older" in out and not any(c in out for c in "3414") and "ninety" not in out and "hundred" not in out


@pytest.mark.parametrize("text", [
    "BP 120/80, pulse 72, SpO2 93% on room air, temp 98.6 F",
    "Strength 4/5 on the left. Pain went from 8/10 to 3/10 after 6 weeks.",
    "Naproxen 500-1000 mg twice a day. Walks 2000-3000 steps, 2 blocks down the street.",
    "L4-5 and L5-S1 degeneration, C5/6 fusion in 2019, grade 4. May need a replacement.",
    "CPT 72148, CPT72148, HCPCS E0601, PT 97110, ICD-10 M54.50, LCD L36007, NCD 240.4",
    "He may 4 nights out of 7 stop breathing. Flexion 95 degrees, weight 93 kg.",
    "The policy is 12-week therapy first. Group 1 diabetic. Serial X-rays, 3-view. Chart reviewed.",
    "Platelets 250000, WBC 12,000, 40 mg/0.4 mL daily, dilution 1:1000",
    "72-year-old man, 89 years old next year, seen by Dr. Ana Reyes. Do not repeat the injection.",
])
def test_clinical_words_and_numbers_are_nobodys_identifiers(deid, text):
    assert deid.deidentify(text, PatientContext(names=["Kim Do"])).text == text


def test_the_check_does_not_share_a_mistake_with_the_patterns(deid, monkeypatch):
    """Until safe-harbor/2 it looked with the patterns' own rule, and passed the name in brackets that they had left."""
    monkeypatch.setattr(safe_harbor, "_patterns", lambda category, value: [])
    for text in ("[Muñoz]", "ana_munoz", "MV 204417", "ESPANOLA", "Ng"):
        with pytest.raises(DeidentificationFailed):
            deid.deidentify(text, ANA)


def test_a_value_that_says_nothing_is_nobodys(deid):
    ctx = PatientContext(names=["?", "—"], city="-", address_lines=["."], phones=["none"], record_numbers=["#"])
    assert deid.deidentify("Seen today? Relief: none.", ctx).text == "Seen today? Relief: none."
    assert deid.deidentify("5055550182", ctx).text == "[PHONE_1]"


def test_two_names_as_long_as_each_other_keep_the_charts_order():
    ctx = PatientContext(names=["Ruth Hale", "Dora Hale"])
    assert [v for _, v in ctx.known_values()] == ["Ruth Hale", "Dora Hale", "Ruth", "Hale", "Dora"]


@pytest.mark.parametrize("address", ["portal.example.org/munoz/knee", "https://portal.example.org/munoz"])
def test_a_token_inside_what_another_took_out_is_filled_in_too(deid, address):
    text = f"Sent to {address}, for Ana."
    out = deid.deidentify(text, ANA)
    assert out.text == "Sent to [URL_1], for [NAME_2]." and reidentify(out.text, out.token_map) == text
