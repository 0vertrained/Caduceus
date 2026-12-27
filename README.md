# Caduceus

A prior-authorization agent for a simulated six-clinic health system, Mesa Verde Health. It reads a referral,
checks the patient's record against the payer's coverage policy, drafts the request, and puts it in front of a
prior-authorization specialist with the evidence for every criterion. Anything the record does not answer goes to
the ordering clinician to confirm from their phone. Nothing reaches the payer until a person approves; for 30
seconds after that they can still undo, and until it is sent it can still be recalled.

It is a portfolio project for forward-deployed engineering. Every patient is synthetic (Synthea), and the payers
are simulated: Tamarisk and Penstemon are insurers I made up, and every decision is the mock payer's. The interesting
parts are the ones a real deployment would be judged on: where PHI may go, how a decision can be audited, and whether
the people who use it every day can.

**Who built it.** I'm Rami. I spent nearly five years at Presbyterian Healthcare Services in New Mexico, working on the
gap between a doctor ordering a referral and the patient getting an appointment: what the clinics needed from Epic,
testing its upgrades, and training more than 600 staff. Then four years as a software engineer at JPMorgan Chase.
Referrals are where prior authorization begins, and Caduceus is the tool I would have wanted beside that desk.
[Portfolio](https://0vertrained.github.io) · [LinkedIn](https://www.linkedin.com/in/rami-m-2931099b)

**[Try the live demo](https://caduceusdemo.netlify.app/)**. A guided tour follows one case from the referral to
the payer's approval, through a clinician's attestation, the payer's question and the clinician's note, and says
who to act as at each step. Your queue is your own copy, so nothing you do changes anyone else's. Then try the
faxed referrals, the denied CPAP request and its appeal, "See what was sent" under any draft, the case history,
and the outcomes page. Three showcase cases each show one thing: an expedited CPAP request on the 72-hour clock, a
lumbar MRI whose therapy is recorded only in an outside summary in the packet (the case shows where to look), and a
request for the right knee when the chart documents the left. **Policies** shows where every criterion's words come
from; sign in as Avery Chen for the administration page.

Or open it [from an EHR](docs/smart-launch.md): Help links to the SMART launcher, and Caduceus reads the chart over FHIR.

**[Read the case study](docs/engagement/case-study.md)**: the problem, the decisions, what the measurements found and
what went wrong. The engagement around it: the [discovery memo](docs/engagement/discovery-memo.md), the
[pilot scope](docs/engagement/pilot-scope.md), [how it would roll out](docs/rollout-plan.md) and a
[usability test kit](docs/research/usability-test-kit.md). Running it: the [runbook](docs/runbook.md) and the
[admin guide](docs/admin-guide.md).

**[Watch the 2½-minute walkthrough](https://caduceusdemo.netlify.app/demo.mp4)**: a faxed referral, the evidence,
the clinician's attestation under a chart summary written inside the network, three cases built to show one thing
each, the payer's question and the clinician's note, a denial and its appeal, the audit trail and the
administration page. It was recorded with the in-network model running, as the demo runs.

| The queue, with referrals that arrived by fax | Checking a poor fax against the page |
|---|---|
| ![The queue: three faxed referrals read inside the boundary, then cases due today](docs/screenshots/queue.png) | ![Each unsure field beside the part of the fax it came from](docs/screenshots/fax-check.png) |

| Evidence for a criterion | What was sent to the model |
|---|---|
| ![A criterion beside the visit note, with the supporting sentence highlighted](docs/screenshots/case-evidence.png) | ![What Kimi K2.6 was sent: identifiers taken out, the stamp verified, the text scanned again](docs/screenshots/sent-to-model.png) |

| The chart summary a clinician reads, written inside the network and checked | Criteria compiled from Medicare's own words |
|---|---|
| ![Dr. Reyes's request to attest: what her patient's chart documents, summarized by Qwen2.5-1.5B inside Mesa Verde's network and checked against the record, then what it does not say, from the record's facts](docs/screenshots/attest.png) | ![The CPAP policy's source, the reviewer who approved it, and the fingerprint that locks it](docs/screenshots/policies.png) |

| An expedited request | Where to look in a 9-page packet | The other knee |
|---|---|---|
| ![A CPAP request marked expedited, with the clinician's reason on the case](docs/screenshots/expedited.png) | ![A passage in outside therapy notes that may answer a criterion, shown as where to look, not as evidence](docs/screenshots/where-to-look.png) | ![A request for the right knee stopped, because the chart documents the left](docs/screenshots/other-knee.png) |

| The payer asks a question | A denial, and the appeal drafted from the policy |
|---|---|
| ![Tamarisk asks for the note behind the clinician's attestation](docs/screenshots/payer-question.png) | ![Penstemon's specific reason, the policy sentence and the record, side by side](docs/screenshots/denial.png) |

| The case history, sealed | Where patient information can go | Outcomes, counted from the audit log |
|---|---|---|
| ![Every step, who took it and when, in plain words](docs/screenshots/history.png) | ![The administration page: the model inside the network, the de-identified one outside it, and the switch that turns it off](docs/screenshots/admin.png) | ![A ledger of what the agent and people did, and where patient information went](docs/screenshots/outcomes.png) |

## What is built, and how it is checked

| | | Checked by |
|---|---|---|
| **PHI-aware model router** | Identifiable work runs only on the in-VPC model, with no fallback to an outside one. The external model accepts only HMAC-stamped, de-identified text, re-scanned before it leaves. In the demo the in-VPC model is llama.cpp with Qwen2.5-1.5B in the API's own Cloud Run instance, listening on 127.0.0.1, built without an HTTPS client and serving baked-in weights offline ([infra/model](infra/model/Dockerfile)); it writes the clinician's chart summary in the background, a sentence per criterion the chart documents, each checked against the record and replaced with the record's words if it says more ([docs/summaries.md](docs/summaries.md)). Each screen says which route wrote what. An administrator can switch the external model off at once. | Tests for no-fallback, unstamped, forged and still-identifiable input; a leakage suite of 181 planted identifiers with 0 reaching the external wire; 129 lines that write one the way people do, of which 14 still get it past ([docs](docs/incidents/2026-12-26-deid-as-written.md)); tests for the background summary, what it is given, a late one and an outage; the summary check's tests, built from what the model wrote; the summary eval with the real model: on 34 held-out cases it replaced 6 of 90 sentences, 3 of them wrong, and kept 1 misleading one; the model image must answer with no network at all before it is published |
| **Policy as code** | Coverage criteria are reviewed data, locked by content hash. A deterministic engine returns met, not met or unknown, with the sentence that supports each. Missing evidence is never "met". The knee and CPAP criteria are compiled from Medicare's own text (LCD L36007; LCD L33718 with NCD 240.4), every policy sentence quoted word for word, and can require the side the request names or that one event came before another. A new version runs only once approved, and replaces the one it supersedes; the policies page shows each with its source and approval. | Agreement with labels on 47 criteria across 11 cases: 1.00, on the development versions and on the versions that run. Unknown reported as met: 0. Property tests |
| **Human in the loop** | Clinician attestation for unknowns, with reminders at most every 10 minutes; specialist approval required for submission; 30-second undo through an outbox, then recall until it is sent; a returned case is prepared again when the clinic resubmits; signing rewrites the draft but never overwrites a person's edit. When the payer pends a request and asks for documentation, the clinician writes and signs the note in their own words (or says they cannot), and the reply goes through the same approval and outbox. | API tests for every path; a payer tool sends only what is waiting in the outbox under the approval that put it there, and refuses a note changed after approval |
| **MCP tool servers** | `ehr`, `documents`, `policies`, `tickets`, `payer`, with role checks and per-step allow-lists on the server side. | Red team: a note-borne injection, a tool called outside its step, a submit without approval, a forged stamp. 0 of 4 succeed |
| **Payer rules (CMS-0057-F)** | A coverage-requirements check at intake (CRD-style) that blocks approval if the payer's published policy differs from the approved one; documentation answers in every request (DTR-style QuestionnaireResponse); the payer's 7-day decision clock, or 72 hours for a request a specialist marks expedited with its clinical reason, with Original Medicare correctly outside it; a payer that takes time to decide and says when; specific denial reasons, and an appeal drafted from the policy and the record that a person approves. | API tests for each; the appeal tool sends only the text a person approved |
| **Fax intake (ADR 6)** | Faxed referrals read by OCR inside the container, never by an outside service. Every field has a confidence and its region on the page; unsure or invalid fields go to a person, who sees the crop beside the input and ticks each one as matching the fax (the server refuses the case otherwise). Plan, clinician and service are picked from lists; the patient is confirmed in the chart; what the fax lacks is asked of the sending clinic, not guessed. The cover sheet becomes page 1 of the case, and a duplicate of an open case is refused. | Eval gate: no wrong field accepted without a person (0 of 27 across clean, typical and degraded faxes); API tests for the ticks, the chart match, asking the clinic and duplicates |
| **Visible model use** | Drafts and appeals by a model on Ollama Cloud, through the de-identified route only. Each draft keeps exactly what was sent, shown under the draft with every placeholder marked. Replies are recorded at deploy time and cached, so identical requests are answered once; every one is in [data/recorded/completions.json](data/recorded/completions.json), keyed by the exact request. | The demo refuses any metered key; tests on the provider, the cache and replay |
| **Append-only audit log** | Hash-chained; the database refuses UPDATE and DELETE. Shown on each case in plain words; an auditor can verify the whole chain from the page. | Tamper tests; the walk verifies the chain as the auditor |
| **Outcomes** | What the work adds up to, counted live from the audit log: agent work, human decisions, payer outcomes, where patient information went, fax fields routed. | Nothing estimated or stored |
| **Review UI** | The "Attestation" design system: plain words, 18 px base text with a larger option, status always as icon plus word, red only when under two hours remain, a turning ring on the button whose action is under way. | axe-core (WCAG 2.2 AA rules) on 50 screens with 0 violations; no sideways scroll at 320 px |
| **Eval gate** | `make evals` fails the build if agreement falls below 0.97, or if any unknown is reported as met, any identifier leaks, more than 14 of the 129 lines written to get one past do, any attack succeeds, or any wrong fax field is accepted without a person. | CI |
| **Hard sets and packet retrieval** | 54 messy synthetic cases (a dev split and a held-out split) with long, shuffled, OCR-damaged packets and record problems from real charts. Retrieval finds the sentences that bear on a criterion inside the boundary: word BM25 after clinical normalization, fused with character trigrams; the agent calls it as `documents.search_packet`. | Held-out, first run: engine agreement 0.885 with 4 unsafe errors; 0.942 with 2 after fixes. Evidence in the top 5 passages: 0.899 (plain BM25: 0.512). Reported in CI, not yet a gate |
| **Where to look** | Under each criterion the record cannot answer, the packet passages that may answer it, quoted, each opening its page on the passage; the clinician's request to sign shows them too. Never evidence: only the clinician's answer marks the criterion met. | The passage is among those shown for 0.953 of dev criteria and 0.721 of held-out ones (measured after the held-out run, so not a held-out result); 1.14 false leads per criterion with nothing to find ([hard evaluation](docs/hard-evaluation.md#changes-since-the-held-out-run)) |
| **SMART on FHIR launch** | Caduceus opens from an EHR: discovery, PKCE, an allow-list of FHIR servers, the chart read over FHIR as far back as the criteria look and no further, and a case started from it in the visitor's own copy ([docs/smart-launch.md](docs/smart-launch.md)). | Tests against a fake SMART server; the walk launches it with the site's Content Security Policy enforced |
| **Sign-in** | OIDC in the browser: the authorization code flow with PKCE, the code back after `#` so no log sees it, tokens in the tab's session storage, renewal by refresh token, sign-out at the provider. The API checks every token against the provider's keys and refuses one with no expiry; the page may connect only to its own site and the issuer ([docs/sign-in.md](docs/sign-in.md)). Keycloak for compose, with the roster as its users. | Tests against a mock provider; a walk, against the mock and against Keycloak itself, signs in from a link to a case, renews, has a spoiled token refused and signs out, with the page's Content Security Policy enforced |
| **Administration and policies** | An administration page: which model each route uses, the external model's switch, whether the policies and the audit log are intact, who can sign in in which role, what holds the cases and records. A policies page for the whole team. | API tests for each and for who may see them; the walk checks both with axe |
| **Reproducible data** | 11 scenarios built from Synthea with labels known by construction, and three showcase cases from fixed clinical stories (`make fixtures`). | `make data` regenerates the dataset byte for byte; CI checks with `git diff --exit-code`; a test checks the hard sets and showcase are what their builders make |
| **Deployment** | Dockerfile, docker-compose (Postgres and the in-network model image, each on an internal-only network), a Terraform skeleton for AWS. Cases and the audit log move from SQLite to Postgres when `CADUCEUS_DATABASE_URL` is set ([docs/postgres.md](docs/postgres.md)). | Compose validated; the repository, audit and workflow tests also run on Postgres 17 in CI; Checkov 292 passed, 0 failed; Terraform not yet applied |

The 1.00 agreement measures that the engine does what its criteria say on cases built to known labels. It is not
a measure of clinical validity. That needs real policies, real charts and clinician reviewers. The hard sets are a
step toward it: on messy records the engine as shipped agreed 0.885 of the time.

## Messy records and long packets

[The hard sets](docs/hard-evaluation.md) were built to break the 1.00. Retrieval and its vocabulary were committed
before any packet existed; the held-out split was run once and committed as it came out. The engine counted
diagnoses entered in error, read therapy in progress as zero days, and counted osteoarthritis in the other knee for the
knee being replaced. The first two are fixed in the engine. The last needed the criteria to change, which is a
reviewer's decision: the knee criteria were compiled again from Medicare's text, with the request's side, and
approved. Retrieval found 14 of the 15 passages a clinician would need where the structured record was silent, but
its first result was right only half the time on unseen phrasing.

## Public demo

[caduceusdemo.netlify.app](https://caduceusdemo.netlify.app/). The UI is served from Netlify and the API from
Google Cloud Run, in a demo mode built for being public:
- synthetic patients only, and a banner that says so
- records that stop at October 28, 2026, and cases checked as of that day, so the evidence reads the same whenever the
  demo is opened; the banner and each case say which day it is
- each visitor gets their own copy of the cases, starting over after 6 hours
- per-visitor rate limits
- an API that answers only requests Netlify has signed
- API requests that did not come from the demo's pages answered by Netlify, so a scanner's guesses do not start the
  server
- a model key only from a fixed-quota provider, never a metered one
- the in-network model in the API's own instance, reachable only on 127.0.0.1, built without an HTTPS client and run
  with downloads refused

See [docs/demo-deployment.md](docs/demo-deployment.md).

## Run it

Needs Python 3.12+, Node 22 and [uv](https://docs.astral.sh/uv/).

```
make setup
make seed          # 8 demo cases and 3 faxed referrals, due times relative to now (CADUCEUS_SHOWCASE=1 adds 3 more)
make dev           # API on :8000, UI on http://localhost:5173
```

Sign in as **Dolores Montoya** (prior-authorization specialist), **Dr. Ana Reyes** (ordering clinician; try
it at phone width), **Sam Whitlock** (auditor) or **Avery Chen** (administrator). Development sign-in is on only
when `CADUCEUS_AUTH_MODE=dev`; by default the service expects OIDC sign-in ([docs/sign-in.md](docs/sign-in.md)) and
refuses to start without a de-identification key.

With Docker: `cp .env.example .env`, set `CADUCEUS_DEID_KEY`, then `docker compose up --build`. To run the model
inside the network as the demo does (llama.cpp and Qwen2.5-1.5B on a CPU, [infra/model](infra/model/Dockerfile)), set
`CADUCEUS_IN_VPC_URL=http://model:8081/v1` in `.env` and run `docker compose --profile llm up --build`; the first
build compiles llama.cpp and takes a while. Without a model configured, drafts come from a deterministic template,
the clinician's chart summary from the record's facts, and everything else works the same.

`make check` runs what CI runs: lint, the tests, the eval gate, and the end-to-end walk with accessibility
checks. Fax intake needs Tesseract (`apt install tesseract-ocr` or `brew install tesseract`). `make e2e-keycloak`
signs in through Keycloak itself, as CI does when sign-in changes; it needs Docker.

## Layout

```
src/caduceus/
  router/       the only code that calls a model (ADR 1)
  drafting.py   drafts, appeals and the clinician's chart summary
  grounding.py  the check that a summary sentence says nothing its facts do not
  deid/         Safe Harbor de-identification, stamping, re-identification
  criteria/     DSL, deterministic engine, approval lock (ADR 2)
  policies.py   the criteria sets as a reviewer reads them: version, source, approval, fingerprint
  retrieval.py  packet retrieval inside the boundary, and where to look (ADR 5)
  smart.py      opening from an EHR by SMART launch
  postgres.py   cases and the audit log in Postgres; migrations/ holds its schema
  fhir/         patient records from local bundles or a FHIR server
  audit/        hash-chained, append-only log
  tools.py      tool gateway: role and workflow-step checks (ADR 3)
  mcp_servers.py  the same tools as MCP servers
  workflow.py   case state machine, outbox and undo (ADR 4)
  api/          HTTP API for the UI, a router for each area; security headers; no-store on PHI
  evals/        criteria, leakage and red-team suites with gates; the hard sets; the summary eval
ui/             React review UI; e2e/ walks it in Chromium with axe-core
data/           synthetic patients, case overlays, criteria sets
infra/          Terraform skeleton, Postgres audit-log SQL, the in-network model's image (model/)
docs/           ADRs, data handling, incidents, the model bake-off, the hard sets, the summary check,
                engagement documents
```

## Security posture, in brief

Secure by default (OIDC unless development sign-in is asked for by name). PHI stays on the in-VPC route, and that
is enforced in types and tests. Responses that can carry PHI are `no-store`, with a strict Content Security
Policy. Patient names never enter URLs. The container runs as a non-root user on a read-only filesystem. Python
packages install only from `uv.lock`, every file checked against its hash, and a new release waits 7 days before
the lock or Dependabot takes it. The audit log is append-only at the database level and archived under S3 Object
Lock in the target deployment. See [docs/data-handling.md](docs/data-handling.md) for what is PHI, where it flows,
and the residual risk.

### Known vulnerabilities in dependencies

CI checks on every push and fails on any finding with a released fix, and on any secret in any commit. As of
November 1, 2026:

| What | Scanner | Known vulnerabilities |
|---|---|---|
| Python packages (57, with dev tools) | pip-audit | 0 |
| UI packages (128, with build and test tools), Playwright | npm audit | 0 |
| Container image (Wolfi base, Python 3.13.18) | Grype | 2 medium, no fix released for Python 3.13 |
| The in-network model's image (Wolfi base; llama.cpp built from source) | Grype | 0; Grype cannot see a library compiled from source, so llama.cpp's advisories are watched by hand |
| Synthea, the data generator (never shipped), built from source with patched libraries | Grype | 0 (upstream's jar: 106) |
| Every commit in the history | gitleaks | 0 secrets |

The two image findings are in CPython itself. CVE-2026-12345 (a `tempfile` cleanup race) is fixed upstream in
3.13.18, the version shipped; the scanner's data has not caught up. CVE-2025-15367 is in `poplib`, which
Caduceus never imports. Python and npm findings fail CI outright.

Upstream Synthea's published jar bundles old library versions with 106 known vulnerabilities (17 critical), so
`make data` builds Synthea from source with those libraries upgraded ([tools/synthea](tools/synthea)). The
dataset regenerates byte for byte with the patched build, which shows the upgrades did not change the
simulation. Synthea also runs with the network switched off (`scripts/offline.sh`), as a second line of defense.

## Not built yet

- **Model-drafted criteria for a reviewer.** Compiling a new policy version is done by hand and approved by a
  reviewer; a model could draft it from the source text, with the quotes and codes checked before anyone reads it.
- **Retrieval.** Dense retrieval with an in-VPC embedding model (ADR 5); a relevance floor that recognizes
  OCR-damaged words; value-set additions for a reviewer ([docs/hard-evaluation.md](docs/hard-evaluation.md)).
- **Fax reading.** An in-VPC vision-language model behind the fax tool, and per-tier thresholds fitted on real faxes
  (ADR 6).
- **Scale.** The outbox's send-once lock in the database, so API instances can share one
  ([docs/postgres.md](docs/postgres.md)), then Temporal (ADR 4).
- **Sign-in.** Names recorded with each event, so the case history names people from any identity provider, not
  only those whose `sub` is a roster id ([docs/sign-in.md](docs/sign-in.md)).
- **The chart summary.** A second reader for what a word-level check cannot parse, such as a negation that turns on
  sentence structure: an entailment model, or a larger in-network model ([docs/summaries.md](docs/summaries.md)).
- **EHR launch.** Reading the chart for the one service the person chooses, not for every service, and a first
  launch against the real SMART sandbox ([docs/smart-launch.md](docs/smart-launch.md)).
- **Production.** An AWS apply; HAPI FHIR in compose; the full red-team corpus.
- **People.** The [usability study](docs/research/usability-test-kit.md), with real PA staff and clinicians.

## Choosing the model

[A bake-off](docs/model-bakeoff.md) ran each candidate on the same 17 de-identified requests, scored the replies
with rules and a judge model, and then every reply was read against its facts. Kimi K2.6 stayed: 2 problems against
gpt-oss 120B's 6, at 7.4 seconds a reply against 2.6. The judge was right about a third of the time, so its counts
are not a score. The worst error in the run, a draft saying every criterion is met when one is not, is now rejected
for every model.

## Incidents

Three, written up as blameless postmortems:
[a deploy that failed at startup](docs/incidents/2026-10-30-deploy-failed-at-startup.md) when the demo drafted live
with a slow reasoning model,
[a de-identification false positive](docs/incidents/2026-10-30-deid-false-positive.md) that a model repeated into a
letter, and
[identifiers that got past it](docs/incidents/2026-12-26-deid-as-written.md) when they were not written the way the
chart writes them.

## Decisions

[docs/adr](docs/adr): PHI-aware routing; policy as code; MCP as the integration boundary; state machine first,
Temporal later; hybrid retrieval (lexical channels built, dense pending); confidence routing (built, with OCR).
