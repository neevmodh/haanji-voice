Put the AU Bank UC3 data package here (Customer_Master Excel, KB files, Rates at a Glance, sample recordings).
Everything in this folder except this README is gitignored and must never be committed.

Use AU's customer sheet:

    uv run haanji import-bank data/private/Inbound_Voice_Agent_Dummy_Data.xlsx --out data/private/au_bank.json --as-of 2026-12-14
    # then in .env:
    HAANJI_BANK_DATA=data/private/au_bank.json
    HAANJI_KB=data/private/au_fact_cards.yaml    # AU's knowledge base (see KB_NOTES.md here)
