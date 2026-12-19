# AU Use Case 3 package: file list only

The files themselves are AU's and are not in this repository, which is public. This page lists their names and where they go, so anyone on the team can check that they have the full set. The team gets the files from Neev privately and puts them in `data/private/au_package/`, which git ignores. Never commit, paste or attach their content anywhere public.

```
data/private/au_package/
├── Case_Study_Multilingual Inbound Voice Agent Hackathon Problem Statement.docx
├── Inbound_Voice_Agent_Dummy_Data.xlsx
├── Test Cases.docx
├── Knowledge Base/
│   ├── Assets_KB.docx
│   ├── CASA+TD KB.docx
│   ├── MF HI LI 3IN1 KB.docx
│   └── rates-at-a-glance_23rdApr'2026 - Copy.pdf
└── Recordings/
    ├── Rec1.m4a
    ├── Rec2_Eng.m4a
    └── Rec3_Eng_Hin.m4a
```

10 files. Checked with `find data/private/au_package -type f | wc -l`.

What the project builds from them, all kept in `data/private/` and gitignored: `au_bank.json` (from the data sheet), `au_fact_cards.yaml` and `KB_NOTES.md` (from the knowledge base documents and the rates sheet), `au_test_cases.yaml` (from the test cases document). The checklist for verifying that all of it is covered is issue #104.

## Second-checker workflow for #104

The public checkout contains the inventory only. Keep the original files unchanged.
Keep working notes, reports, screenshots and console output private. Publish only
coverage status, public evidence and a description of each gap.

### Public evidence at 88753b8

[Requirements](requirements.md) has 26 entries covering T1.1–T6.3, D.1, B.1 and O.1.
Compare these against the original brief before signing off on completeness. For
each requirement, constraint, scoring criterion and deliverable, record a private
source location, row ID and test or benchmark. Flag anything with no match.

| Journey | [Text scripts](../bench/journeys.yaml) | [Whole calls](../bench/calls.yaml) |
|---|---:|---:|
| Informational | 8 | 4 |
| Personalised | 9 | 3 |
| Controlled action | 8 | 5 |
| Transfer | 6 | 4 |

Counts exclude adversarial cases. The [prototype](../backend/haanji/api.py),
[call UI](../frontend/index.html), [text report](../bench/report.md),
[whole-call report](../bench/calls_report.md), [demo link](../README.md)
and [operations guide](ops.md) are present. Check the demo against the brief separately.

### Private checks after receiving the files

1. Compare all ten files against the inventory above. Run this from the repository root
   with the existing private JSON. The comparison exits with status 1 on a mismatch
   and writes neither bank file.

   ```sh
   uv run haanji import-bank data/private/au_package/Inbound_Voice_Agent_Dummy_Data.xlsx \
     --as-of 2026-12-31 --compare data/private/au_bank.json
   ```

   This checks reproducibility, including metadata. Independently count the workbook
   rows and populated account, debit card, FD, loan and credit card fields. Compare
   the totals with the import summary. Inspect unmapped sheet and named column
   positions locally, counting from one. Record why each omission is acceptable
   or what it affects. Check the missing loan type, FD start date, 21 customers
   without debit cards and the fixed reporting date against the source.
2. Select ten customers spread across the workbook, including missing-data cases.
   Compare the spoken balance, last four digits, FD maturity, EMI, credit dues
   and dates to the sheet. Keep identifying values out of the public checklist.
3. Run the private checks locally. Use the same environment for local text calls.

   ```sh
   export HAANJI_BANK_DATA=data/private/au_bank.json HAANJI_KB=data/private/au_fact_cards.yaml
   export HAANJI_NLU=rules HAANJI_KB_SELECT=off HAANJI_PHRASING=template
   uv run haanji kb-check "$HAANJI_KB"
   uv run haanji bench-au --review
   ```

   Compare the original case count and IDs with both YAML sections. Inspect every
   reply and citation in `data/private/au_bench_report.md`, including passing routes.
   Track unsupported cases and turns left unplayed after verification separately.
   A correct route alone does not establish that an answer is accurate.
4. Reconcile the three KB documents and rates PDF with the private cards by topic
   and number. Check the card count against the 46-card baseline and resolve rate
   conflicts using the PDF and private KB notes. Ask 20 source-based questions
   across English, Hindi and Hinglish. Check card choice, answer and citation.
   Also test an unknown product for a clear statement of uncertainty.
5. Listen locally to all three recordings. Compare greeting, recording notice,
   fillers, verification, transfers and closing survey with the prototype and
   [reference tests](../tests/test_reference_call.py). Keep recordings out of
   provider benchmarks unless Neev explicitly approves sending audio to Sarvam.

### Compare private fact-card revisions

Keep the supplied file intact. Place a candidate in a separate ignored directory
under `data/private/`. Run the same tests from the repository root for each revision.

```sh
uv run pytest -q --au-kb=data/private/au_fact_cards.yaml
uv run pytest -q --au-kb=data/private/candidate/au_fact_cards.yaml
```

Only AU integration tests use this option. An explicit missing file is an error.
Without the option these tests use the original path and skip if absent.
If product or rate coverage differs, confirm the revision and corresponding
source notes with the owner before replacing anything. Keep logs private too.
