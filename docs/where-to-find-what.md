# Where to find what

Navigační mapa projektu: co se rozhodlo, proč, kde je to popsané a kde to žije v kódu a testech.
Cesty jsou relativní k repu. Nic zde není nové tvrzení, vše odkazuje na existující dokumenty a kód.

## 1. Kde začít (podle toho, co hledáš)

| Chci vědět… | Otevři |
|---|---|
| co systém je, kdo je za ním, jak ho spustit, CP1 | `README.md` |
| doménu, Project Frame, future pressure (Q), C01 review smyčku | `docs/intent-and-change.md` |
| přesné chování operací, pravidla BR-01..BR-04 (baseline v0.4) | `docs/operations-specification.md` |
| use-case, state a activity diagramy | `docs/diagrams.md` |
| proč se v0.2 změnilo (schvalování) | `docs/c02-change-impact.md` |
| C08 Change Card CR-C08 (limit 30 min na schválení, v0.4): požadavek, AC, impact, varianty, rozhodnutí | `docs/intent-and-change.md`, sekce "C08 / CR-C08" |
| všechna architektonická rozhodnutí (ADR-001..009) + AS-IS trace | `docs/architecture-and-decisions.md` |
| drivery, alternativy, pohledy, TO-BE, delta | `docs/c03-architecture.md` |
| důkazy (spike, C02 běh, C03 ověření, proč chybí C04, C05, před C06, C07/C08 rizika, C08 testy, C09 release record, commity/tagy) | `docs/evidence-and-evolution.md` |

## 2. Rozhodnutí (ADR) → kde jsou v kódu

Text všech ADR: `docs/architecture-and-decisions.md` (hledej `## ADR-00x`).

| ADR | Rozhodnutí | Kde to žije |
|---|---|---|
| 001 | Rezervuje se **místo (Seat)** na představení, ne sál | `src/cinema/schema.sql` (`seats`, `reservation_seats`) |
| 002 | Python 3.11 + FastAPI + SQLite | `src/cinema/main.py`, `db.py`, `requirements*.txt` |
| 003 | Expirace holdu se vyhodnocuje **líně**, bez background jobu | `lifecycle.py`: `effective_state` (v jakém stavu rezervace je); `availability.py`: `OCCUPIED_SEATS_SQL` (která místa jsou obsazená) |
| 004 | Dvojí rezervaci brání **DB constraint**, ne aplikační kód | `schema.sql`: index `uq_confirmed_seat_per_screening`; `reservations.py`: `_guard_br02`; testy `test_double_booking_spike.py` |
| 005 | `reservation_seats` duplikuje `screening_id` a `state` | `schema.sql`; synchronizace v `reservations.py`: `_change_state` |
| 006 | No-orphan pravidlo se hodnotí při create; okraje řady se počítají jako obsazené | `availability.py`: `has_isolated_free_seat`, `orphaned_row`; volá `reservations.create` |
| 007 | Žádný frontend v CP1 (frontend vznikl později, není v baseline) | `src/frontend/` |
| 008 | **Reservation Management** je jediný, kdo mění stav rezervace | `reservations.py`; hlídá `tests/test_architecture.py` |
| 009 | Čekající schválení **líně vyprší** v uloženém termínu `pending_until` (confirm + 30 min), CR-C08 | `reservations.py`: `APPROVAL_LIMIT`, `_change_state`; `lifecycle.effective_state`; `availability.OCCUPIED_SEATS_SQL`; `db.add_pending_until`; testy `tests/test_c09_pending_limit.py` |

## 3. Drivery (C03) → kde se řeší

Definice: `docs/c03-architecture.md`, sekce B.

| Driver | O co jde | Řešení v kódu | Test |
|---|---|---|---|
| D1 | souběžné potvrzení nesmí porušit BR-02 | unikátní index + `_guard_br02` překládá chybu na 409 | `test_c02_operations.py::TestConfirm` (souběh), `test_double_booking_spike.py` |
| D2 | jeden vlastník stavu a transakce, obě tabulky ve shodě | `reservations._change_state` (odmítne běžet mimo transakci), `db.write_tx` | `test_architecture.py`, `test_a_state_change_outside_a_transaction_is_refused` |
| D3 | `PENDING_APPROVAL` přežije request | stav v DB; `reservations.decide`, `needs_approval`, `effective_state` | `TestConfirmNeedingApproval`, `TestApprove` |
| D4 | selhání notifikace nesmí změnit výsledek | `notifications.notify` polyká chyby, volá se z API po commitu | `test_notifications.py::test_failed_notification_never_fails_the_reservation` |

Známé mezery (zapsané, neřešené): role existují (`roles.py`, hlavička `X-User-Id`, `403` z OP-05 v `lifecycle.plan`), ale bez hesel a bez kontroly vlastníka (divák může potvrdit/zrušit cizí rezervaci); ztracená notifikace při pádu mezi `COMMIT` a `notify`.

## 4. Operace / use-casy → endpoint → kód → testy

Spec: `docs/operations-specification.md` (sekce `## OP-0x`). Diagramy: `docs/diagrams.md`.

| Operace | Endpoint (`main.py`) | Logika | Testy (`tests/test_c02_operations.py`) |
|---|---|---|---|
| OP-01 Create → DRAFT | `POST /reservations` | `reservations.create` + `availability` | `TestCreate`; `test_api.py::test_walking_skeleton` |
| OP-02 Check Availability | `GET /screenings/{id}/availability` | `availability.occupied_seat_ids` | `TestAvailability` |
| OP-03 Confirm → CONFIRMED / PENDING_APPROVAL | `POST /reservations/{id}/confirm` | `reservations.confirm` → `transition` + `lifecycle.plan` | `TestConfirm`, `TestConfirmNeedingApproval` |
| OP-04 Cancel | `POST /reservations/{id}/cancel` | `reservations.cancel` → `transition` + `lifecycle.plan` | `TestCancel`, `TestCancelPending` |
| OP-05 Approve / Reject (v0.2; v0.4 limit 30 min) | `POST /reservations/{id}/decision` | `reservations.decide` → `transition` + `lifecycle.plan` | `TestApprove`; `tests/test_c09_pending_limit.py` |
| (vedlejší) notifikace | `POST /users/{id}/notifications/deliver` | `notifications.deliver` | `test_notifications.py` |

Pomocné endpointy mimo životní cyklus: `/auth/login`, `/movies`, `/screenings`, `/users/{id}/reservations`, `/health`.

## 5. Pravidla

| Pravidlo | Spec | Vynuceno v |
|---|---|---|
| BR-01 intervaly `[start, end)` | `operations-specification.md` `### BR-01` | `lifecycle.plan` (start guard všech příkazů, od v0.3 i confirm), `reservations.create`, `availability.py` |
| BR-02 žádné dvě CONFIRMED na stejné místo | `### BR-02` | `schema.sql` index (poslední linie) + `_guard_br02` |
| BR-03 politika rušení | `### BR-03` | `lifecycle.TRANSITIONS` + `plan`, volá `reservations.cancel` |
| BR-04 žádné osamocené místo (no-orphan) | `### BR-04` | `availability.orphaned_row` (volá `create`) |

## 6. Moduly (`src/cinema/`)

| Soubor | Role | Smí |
|---|---|---|
| `main.py` | pouze HTTP: routy, mapování `ReservationError` → status kód | nesmí zapisovat stav rezervace |
| `reservations.py` | **Reservation Management**: create, `transition` (confirm / cancel / decide), BR-02 guard | jediný zapisuje `reservations` a `reservation_seats` |
| `lifecycle.py` | **C05** lifecycle policy: tabulka `TRANSITIONS`, `effective_state`, `plan` (čistá, bez DB) | jen rozhoduje, nic nezapisuje |
| `availability.py` | co je obsazené, no-orphan | jen čte |
| `db.py` | připojení, `write_tx`, `now`, `reset_db`, upgrady starší DB (`add_roles`, `add_pending_until`) | infrastruktura |
| `notifications.py` | `NotificationService` (Protocol), `BrowserNotifications` (outbox v DB), `notify`, `deliver` | volá se z API po commitu |
| `schema.sql`, `seed.sql`, `seed.py` | schéma a demo data; `seed.py` generuje náhodná promítání a obsazená místa od dneška do konce příštího měsíce (`seed.py` je jediná deklarovaná výjimka z pravidla vlastnictví) | |

## 7. Pohledy C03 (kde je který diagram)

Vše v `docs/c03-architecture.md`: doménový model C1, odpovědnosti C2, otázka D, alternativy E1–E3, rozhodnutí F, kontext G1, statická architektura G2, vlastnictví přechodů G3, runtime G4, sekvence H1, třídy H2, cross-view kontrola I, delta AS-IS → TO-BE J.
AS-IS stav před refaktoringem: `docs/architecture-and-decisions.md`, Část A (A1–A8), reprodukovatelný trace `docs/trace_confirm.py` (běží na dočasné DB, vývojovou nechá být).

## 8. Ověření a evidence

| Co | Kde |
|---|---|
| celý test suite (108 testů) | `python -m pytest -q` |
| celá automatická kontrola (závislosti, testy, build frontendu) — lokálně i v CI | `./scripts/check.sh`, `.github/workflows/ci.yml` |
| architektonické pravidlo (jen `reservations.py` zapisuje stav) | `tests/test_architecture.py` |
| C01 spike (persistence / dvojí prodej) | `evidence-and-evolution.md` (C01), `tests/test_double_booking_spike.py` |
| C02: spec → běžící app, nalezené nesoulady | `evidence-and-evolution.md`, "Evidence C02" |
| C03: ověření, konformita, rizika, commit | `evidence-and-evolution.md`, "C03 — Architecture Evidence" |
| C05: Detailed Design (jednotka Reservation lifecycle) | `architecture-and-decisions.md`, "C05 — Detailed Design" |
| C05: testy odvozené z DD, nesoulady návrh ↔ kód, rizika | `evidence-and-evolution.md`, "C05 DD Verification Evidence"; `tests/test_lifecycle.py`, `tests/test_c05_transition.py` |
| opravy po C03 (PR #11, větev `pre-c04-fixes`: trace skript, login na starší SQLite, confirm nezapisuje `EXPIRED`) | `evidence-and-evolution.md`, "Follow-up after the C03 tag" |
| C04 (Quality & Measurement): nebylo zadáno, proto v repu není; větve `CV4`/`c04*` jsou pojmenované podle čísla cvičení a obsahují C03 | `evidence-and-evolution.md`, "C04 — no artifact" |
| před C06: vlastní pre-assessment, Specification Baseline v0.3 (confirm po začátku promítání → 409), další opravy | `evidence-and-evolution.md`, "Before C06" |
| C08: before baseline `3b8f4bf`, TC-C08-01/02 | `evidence-and-evolution.md`, "C08 - Before baseline and TC-C08-01/02" |
| C09: implementace CR-C08, testy, CI, clean checkout, release kandidát (CONDITIONAL) | `evidence-and-evolution.md`, "C09 - Integration, CI and Release Record"; logy v `docs/evidence/c09/` |
| C10: provozní situace (potvrzení, kolize, výpadek DB, restart) a logování; co se loguje a proč | `evidence-and-evolution.md`, "C10 - Operations and logs record"; `src/cinema/applog.py`; `tests/test_c10_logging.py`; záznamy v `docs/evidence/c10/` |
| C11: plán validace A–D (Výsledky `NOT RUN`) | `evidence-and-evolution.md`, "C11 - Plán validace"; příprava dat a readback `docs/evidence/c11/` |
| C12: provedená validace s účastníkem P1 (úloha A1 + pět otázek B), zjištění P1–P10, rozhodnutí, omezení | `docs/evidence/c12/C12_P1.md`; přeneseno do C11 formulářů A a B |
| C07/C08 B: Risk Assessment (R-01, R-02, R-04, R-07, issues I-01, I-02, I-04); A a C jako PPTX | `evidence-and-evolution.md`, "C07/C08 - B. Risk Assessment"; `docs/evidence/c08/` |
| Tagy: `c02-v0.2` = `36b7571`, `c03-architecture` = `817fdd2`, `c05-dd` = `44967dd` (stejný strom jako `0c810ce` na `main`) | `git tag` |
