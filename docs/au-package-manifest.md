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
