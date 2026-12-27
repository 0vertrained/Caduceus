# Identifiers got past the de-identifier when they were not written as the chart writes them

**Date:** December 26, 2026
**Severity:** high in a real deployment. No patient information was exposed: every patient in the demo is synthetic,
and none of the 22 requests it sends holds an identifier written in one of these ways.
**Found by:** putting the de-identifier on a web page, where people are invited to get a name past it, and trying first.

## Summary

The eval gate plants 181 identifiers in the drafting facts and checks that none reaches the external model. None did.
But it plants each one exactly as the record writes it, and that is how the de-identifier looked for them. In a note,
people write `Munoz` for `Muñoz`, `6-12-54`, `5055550182`, or a name in brackets. Most of these went out as they were.

## How many

129 lines, each with one identifier written the way people do ([data/deid/as-written.json](../../data/deid/as-written.json)).
74 were used to find what was wrong and to change it. 55 were written before the change and run once after it.

| | To learn from | Held back |
|---|---|---|
| Lines | 74 | 55 |
| Got one past `safe-harbor/1` | 68 | 39 |
| Get one past `safe-harbor/2` | 6 | 8 |

The lines were chosen to be hard, and most of the 74 because they got through, so these are not rates at which real
notes would leak. Both reports are committed as they came out: [before](../../evals/deid/as-written-before.json),
[after](../../evals/deid/as-written-after.json). The same hand wrote the lines and the change, so the held-back
column says the rules are not fitted to the lines they came from, and no more than that.

## Causes

1. **Known values were looked for letter by letter.** A lost accent, a hyphenated surname used by half, or a phone
   number without its dashes was a different string.
2. **Brackets were a blind spot.** Placeholders look like `[NAME_1]`, so the pattern skipped anything that touched a
   square bracket, to keep off its own work. `[Romero]` was skipped too.
3. **The check behind it had the same rule.** After the replacement, a second look for known values must find none
   before the text is stamped, and the router looks once more before it leaves. All three used the same expression,
   so what got past one got past them all.
4. **Dates were known in three formats, and people have more.** `12-Jun-1954` is how many charts print a birth date.
5. **The test shared the assumption.** 0 of 181 was right, and said less than it seemed to. The criteria engine had
   the same lesson in October, when 100% on clean cases became 88% on messy ones
   ([hard-evaluation.md](../hard-evaluation.md)).

## What changed

- **Known values go however they are written**: without accents, in any capitals, with other or no separators, in
  brackets, spelled out, in letters of another alphabet that look the same, half of a double surname, a two-letter name
  such as Ng, a user name such as `gromero54`, a street without its house number.
- **More shapes**: dates in every order, a month on its own, phone numbers without separators, record numbers without
  a label, web addresses without `www`, New Mexico street names, ages said in other ways, and the birth year of
  somebody over 89.
- **The check looks in its own way.** It takes the text apart into words, and into all its digits in a row, and
  compares those. `test_the_check_does_not_share_a_mistake_with_the_patterns` turns the patterns off and requires it to
  refuse the text by itself.
- **The lines are in the eval gate.** At most 14 may get one past, which is how many do now.
- **Nothing clinical is lost.** 604 pages of synthetic notes give up the same 681 dates as before and nothing else, and
  a test holds phrases such as `4/5 strength`, `500-1000 mg` and `CPT 72148`.

One more thing came out of it: when two of a patient's names were as long as each other, which became `[NAME_1]` was
left to chance, so a recorded reply could be missed after a restart. The chart's order decides now.

## What still gets past

A name, nickname, misspelling or town the chart does not know ("his daughter Maria drove him"), and numbers that only the sentence
makes an identifier ("she is 95", "SSN ends in 4320"). No pattern can know these. Two things stand in for one: the
external model is only given structured facts and quoted evidence, not whole notes, and a clinical named-entity pass
before stamping is next.

## Lessons

- A test that plants its cases the way the code reads them measures the code against itself.
- A second check is only worth its place if it can be wrong in a different way.
- Inviting people to break something is a good reason to try first.
