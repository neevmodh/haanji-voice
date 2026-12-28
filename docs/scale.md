# From demo to bank scale

The live site runs on one server with one encrypted SQLite file. That is right for a demo and wrong for a bank. This page describes the next step. It is built and tested on one computer, and **off by default**: without the settings below, HaanJi works exactly as before.

## What it is

`ops/scale/compose.yaml` starts Caddy, two HaanJi servers, two PostgreSQL databases and Valkey (open-source Redis), with made-up customers only.

| Part | What it holds | Who may do what |
|---|---|---|
| `records` database | audit record and call list | HaanJi's login can read audit rows and add them through one function that keeps the hash chain. It cannot insert a row of its own, change, delete or empty them |
| `bank` database | stand-in for the bank's core system | a login that can only read. A card blocked in a demo call stays in that call's own copy |
| Valkey | calls in progress, wrong-code counts, request counts | everything sealed with AES-256-GCM or named by one-way codes, and expiring by itself. Nothing on disk |
| Two HaanJi servers | nothing | no root, read-only disk, no extra Linux rights |

All connections to the databases and Valkey use TLS with checked certificates. The two databases are on separate networks. The owners' logins exist only in a set-up container that ends.

```bash
cd ops/scale && ./up.sh          # http://127.0.0.1:8480
uv run python ops/scale/prove.py # breaks it on purpose, about 45 seconds
```

## What happens when something stops

| Stops | What the caller notices |
|---|---|
| One HaanJi server | A typed or web call goes on at the other one, still verified. The sentence being spoken is lost |
| Valkey | Nothing. Each server goes on with its own memory; the log raises an alarm and `/api/health` says `"shared": "down"` |
| Records database | Questions are still answered. **No card is changed**, because the change could not be recorded. The caller is told that nothing has changed and is offered a person |

## Settings

| Setting | Effect |
|---|---|
| `HAANJI_DATABASE_URL` | audit record and call list in PostgreSQL |
| `HAANJI_DB_READY=1` | the tables were made by `haanji db-setup`; the app does not try to create them, and does not start without the database |
| `HAANJI_BANK_DATABASE_URL` | the simulated bank is read from its own database |
| `HAANJI_SHARED_URL` | Valkey, `valkeys://...` (package extra `scale`) |
| `HAANJI_SERVER_NAME` | shown in the `X-HaanJi-Server` header, to see which server answered |

## Measured on 28 December 2026

- Stopping a server between "shall I block it?" and "yes": the other server answered in 8 to 120 ms, the caller was still verified, and the audit chain was unbroken.
- 50 calls at once, 400 requests, three runs each: 95% of replies within 464 ms on average, against 449 ms for one plain server on the same computer. No errors.
- AU's 184 test turns in rules mode: 184 on both storages, with the same replies.

## What it does not show

- Two servers on one computer prove the software, not the hardware. A bank needs two AWS zones and a managed database with a standby (RDS, ElastiCache, a load balancer).
- Phone calls do not move between servers. That needs a Twilio change.
- A bank will not hand over a copy of its database. HaanJi would call the bank's own API; `bank_sim/database.py` is where that goes.
- The voice companies' limits are reached before the database's: buy larger plans first.

## Checks on code and container

Run on 28 December 2026: `pip-audit` found no known fault in our packages; `gitleaks` found no key in 282 commits; Trivy found no fault with an available fix in the container after Python's installer was removed, and 53 high-severity findings in Debian's own packages for which Debian has no fix yet; Syft lists the parts.
