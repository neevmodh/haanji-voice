# HaanJi

**The bank call that just listens.**

HaanJi is a multilingual inbound voice agent for banking, built for **AUreka by AU Small Finance Bank, Track 3 (Multilingual Inbound Voice Agent)**. Customers speak naturally in English, Hindi or Hinglish. HaanJi answers product questions from the bank's knowledge base, fetches the caller's own details from a simulated core banking system, carries out permitted card actions, and hands over to the right human team with a summary.

> **The AI talks. The Policy Gate decides.**
>
> The language model only understands and phrases. Whether data is revealed or a card is touched is decided by a deterministic Policy Gate written in plain code, and the model cannot bypass it.

## Five moves

Every turn of a call is one of five moves:

| Move | When |
|---|---|
| **Answer** | the question can be answered from approved content or the caller's verified data |
| **Clarify** | something critical is uncertain (which account? which card?) |
| **Confirm** | before any sensitive action, the exact action is read back and an explicit "yes" is required |
| **Act** | the Policy Gate executes the action and the outcome comes from the system, with a reference ID |
| **Transfer** | unsupported, sensitive or complex requests, low confidence or frustration go to the right human desk with context |

## Status

Work in progress for the AUreka prototype phase (Dec 10–20, 2026). See [`docs/requirements.md`](docs/requirements.md) for how each requirement in the problem statement maps to code and evidence.

> **Simulated integration.** All banking data in `data/synthetic/` is synthetic. The core banking interface is a simulation and is labelled `SIMULATED` everywhere it appears. The AU data package, when received, stays in `data/private/` and is never committed.

## Quick start

```bash
uv sync --extra dev
uv run pytest
uv run haanji chat        # text-mode call simulator
```
