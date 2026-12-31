# Contr52 stages 1 and 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (native build, chosen by the user). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A robot that answers the Brill Seat Robot API legally for 1,000 boards, and a simulator of the daily events that can tell whether one version is stronger than another.

**Architecture:** Creole (one bidding network, one belief network, a double-dummy solver) bids, explains and plays for our robot, told that everyone plays GIB as on BBO. In the simulator the three Brill seats are bid by a different engine, Rusty with its Brill card, so our robot is not tested only beside itself. The simulator sends robots the same parameters the real site sends. The gate compares two South robots on identical deals.

**Tech Stack:** Python 3.12, uv, PyTorch (CPU), Flask, gunicorn, endplay 0.5.12, pytest; Rust 1.98, serde_json.

**Spec:** `docs/superpowers/specs/2026-12-31-self-learning-bridge-bot-design.md` (stages 1 and 2, including its amendment). Wire contract: <https://brillchallenge.snippen.dk/seat-api.html>, cited below as "API §n".

**Changed on 2026-12-31 at the user's request:** Creole replaces Rusty as our bidder and Pidgin V4 as our card player. No permission is asked of its author: the Apache-2.0 licence allows the use, and we credit it.

## Global Constraints

- Licence Apache-2.0. `NOTICE` credits Creole and Pidgin (Apache-2.0, Henning Sperr), Rusty (MIT or Apache-2.0), endplay (MIT) and DDS (Apache-2.0).
- The README and the entry text say plainly that the robot is built on Creole. Until our own training changes it, it is Creole, and we do not claim otherwise.
- No BEN code in this repo (GPL-3.0). BEN runs as a separate program, reached over HTTP.
- No network weights, Brill boards or other people's data in the repo.
- Pins: Creole code `c51b1269e6264a999d0132495c5cac72ae8bb544`; Creole weights `hsperr/creole` at `af678e91d43568bf46fd8317af3e54a377360a63`; Rusty `5129370d891228b00793224a51f46ba9c07c1b61`.
- Our robot's system is `GIB-BBO`, which is Creole's `gib_bbo`, for both sides.
- Every call has a truthful `explanation` (one line, at most 300 characters) and a boolean `alert`. An explanation describes the call, never the hand held.
- Each request is answered from its own parameters. Never invent a call or card to hide an error (API §6).
- Memory: at most 4 simulator processes, or 2 while BEN runs.
- Encodings are Creole's everywhere: seats 0–3 = N E S W; cards 0–51 = suit S H D C × 13 + rank index in `AKQJT98765432`; calls 0–34 = (level−1)×5 + strain in C D H S N, 35 pass, 36 double, 37 redouble.
- Anything that takes over a minute is marked `slow` and left out of the default `pytest` run.

## Review Focus

1. **Two requests at the same moment** (two daily events can be open at once): each gets its own answer. Task 2.
2. **The Rust process dies during a simulated board:** restarted once and the request still succeeds; if it dies again, a clear error. Task 4.
3. **North declares and we are asked to play for North** (`seat=N`, API §4 "When your partner declares"): a legal card. Task 2.
4. **An auction longer than 47 calls**, the networks' limit: still a legal call and a legal card. Task 2.
5. **Harmless spelling differences** (`Both`, lower-case `mp`, `_` for `.`, empty `vul`, unknown extra parameters): answered normally. Task 1.

## Files

| File | Responsibility |
|---|---|
| `scripts/get_models.py` | Downloads the two weight files and checks their SHA-256 |
| `src/contr52/position.py` | Request parameters → `Position` |
| `src/contr52/robots.py` | `CreoleRobot` (ours) and `BrillModel` (simulator) |
| `src/contr52/engine.py` | Answers one Seat API request with a robot; checks legality |
| `src/contr52/server.py` | HTTP: routes, CORS, errors, `GET /` |
| `bidder/`, `src/contr52/rusty.py` | Rust program `contr52-bidder` and its Python client |
| `src/contr52/sim/score.py` | IMPs and matchpoints |
| `src/contr52/sim/table.py` | Plays one board by sending Seat API requests |
| `src/contr52/sim/seats.py` | Local and HTTP robots behind one interface |
| `src/contr52/sim/match.py` | Paired boards across processes; JSONL records |
| `src/contr52/gate.py` | Sequential test and verdict |
| `src/contr52/conformance.py` | API §9 checklist against any URL |
| `src/contr52/cli.py` | `contr52` command |

---

### Task 1: Repository, models and request parsing

**Files:**
- Create: `LICENSE`, `NOTICE`, `README.md`, `.gitignore`, `pyproject.toml`, `scripts/get_models.py`, `src/contr52/__init__.py`, `src/contr52/position.py`
- Test: `tests/test_position.py`

**Interfaces:**
- Produces:
  - `BadRequest(ValueError)`
  - `@dataclass(frozen=True) Position(seat: int, dealer: int, vul: tuple[bool, bool], hand: tuple[int, ...], dummy: tuple[int, ...] | None, calls: tuple[int, ...], played: tuple[int, ...], matchtype: str)`
  - `parse(endpoint: str, params: Mapping[str, str]) -> Position`, endpoint in `"bid" | "lead" | "play"`
  - `MODELS: Path` in `contr52/__init__.py` (`models/`, overridden by `CONTR52_MODELS`)

- [ ] **Step 1:** `git init -b main`; commit `docs/` alone; branch `stage-1-2`. `.gitignore`: `target/`, `.venv/`, `models/`, `runs/`, `__pycache__/`, `.superpowers/`.
- [ ] **Step 2:** `pyproject.toml`: package `contr52`, Python 3.12, `creole-bridge` from git at the pinned commit, CPU torch, `endplay==0.5.12`, dev `pytest`, marker `slow` left out by default. Run `uv sync`. Expected: exit 0.
- [ ] **Step 3:** `get_models.py`, standard library only: download from the pinned revision, check, then rename. Run it twice. Expected: two files; the second run downloads nothing.

| File | SHA-256 |
|---|---|
| `creole_bid_rl2_s4500.pt` (112 MB) | `b4fb42d7d302e5d106e205da751d0b4cf7f597ba375b75ecfa115ae443b41c3e` |
| `creole_belief_m2_s61962.pt` (209 MB) | `00e49d20a864abad34563ca8e1e260cef95c698458e11ba12b627a0c2e5f0577` |

- [ ] **Step 4: Write the failing tests:**

```python
B = dict(hand="T73.762.A54.Q985", seat="S", dealer="N", vul="NS", ctx="1S--")

def test_bid_position():
    p = parse("bid", B)
    assert (p.seat, p.dealer, p.vul, p.calls, p.matchtype) == (2, 0, (True, False), (3, 35), "IMP")

@pytest.mark.parametrize("change", [
    {"vul": "Both"}, {"vul": ""}, {"matchtype": "mp"}, {"hand": "T73_762_A54_Q985"},
    {"ctx": "1S-P"}, {"boardTimeLimitMs": "120000"}, {"somethingNew": "x"},
    {"meanings": '["5+ spades",""]'}, {"partnerMeanings": "true"}])
def test_harmless_variants(change):
    assert parse("bid", {**B, **change}).seat == 2

def test_matchpoint_spellings():
    for key, v in [("matchtype", "MP"), ("tournament", "matchpoints"), ("scoring", "pairs")]:
        assert parse("bid", {**B, key: v}).matchtype == "MP"

@pytest.mark.parametrize("change,word", [
    ({"hand": ""}, "hand"), ({"hand": "T73.762.A54.Q98"}, "13"), ({"seat": "W"}, "to call"),
    ({"ctx": "2S1S"}, "legal"), ({"vul": "maybe"}, "vulnerability"), ({"deal": "N:..."}, "deal"),
    ({"ourSystem": "PRECISION"}, "PRECISION")])
def test_bad_requests(change, word):
    with pytest.raises(BadRequest, match=word):
        parse("bid", {**B, **change})
```

Also `test_play_needs_dummy` and `test_bid_after_auction_over`.
- [ ] **Step 5:** Run `uv run pytest tests/test_position.py`. Expected: FAIL, import error.
- [ ] **Step 6: Implement `parse`** over `creole.server`'s parsers, turning `ApiError` into `BadRequest`. Refuse `deal` (API §7). Accepted names, any case: `ourSystem`, `ourCarding` `GIB-BBO`; `theirSystem` `GIB-BBO`, `Brill-21GF`, `21GF`; `theirCarding` those plus `UDCA`, `STANDARD`.
- [ ] **Step 7:** Run the tests. Expected: PASS. **Commit** `feat: models and Seat API request parsing`.

### Task 2: Our robot

**Files:**
- Create: `src/contr52/robots.py`, `src/contr52/engine.py`
- Test: `tests/test_robot.py`

**Interfaces:**
- Consumes: `Position`, `parse`, `BadRequest`, `MODELS`
- Produces:
  - `@dataclass(frozen=True) Bid(call: int, explanation: str, alert: bool)`
  - `EngineUnavailable(RuntimeError)`, `IllegalAnswer(RuntimeError)`
  - `Robot` protocol: `name: str`, `bid(p: Position) -> Bid`, `card(p: Position) -> int`
  - `CreoleRobot(quick: bool = False)`; `quick` plays the card head's choice without the solver
  - `legal_calls(p) -> list[int]`, `legal_cards(p) -> list[int]`
  - `Engine(robot).answer(endpoint, params) -> dict[str, object]`: `bid`, `explanation`, `alert`, `model`; or `card`, `model`; or `{"boardOver": True}`

- [ ] **Step 1: Write the failing tests** (API §8's board 7 where a deal is needed):

```python
def test_1nt_opening_is_explained(robot): ...      # K2.KQ7.AJ983.K64: 1N, "HCP=" in the explanation, no alert
def test_explanation_never_depends_on_the_hand(robot): ...  # two hands, same call, same auction: same text
def test_transfer_is_alerted(robot): ...           # KJT73.76.A54.Q98 over 1N--: 2H, alert
def test_random_auctions_are_legal_and_explained(robot): ... # 40 seeded auctions: one line, 1..300 characters
def test_dummys_card_asked_of_declarer(robot): ... # seat=N, played=HK: one of H7 H6 H2
def test_plays_for_partner_when_north_declares(robot): ...   # seat=N, played=HKH2H3: one of HA HJ H4
def test_whole_board_is_legal(robot): ...
def test_same_question_same_card(robot): ...       # twice, and 8 threads against one by one, bids too
def test_hidden_cards_do_not_matter(robot): ...
def test_long_auction(robot): ...                  # 52 calls: legal call, legal lead
def test_wrong_turn(robot): ...                    # BadRequest
def test_illegal_choice_is_refused(): ...          # a robot that revokes, or bids too low: IllegalAnswer
```

- [ ] **Step 2:** Run. Expected: FAIL, import error.
- [ ] **Step 3: Implement** with `creole.server.Creole`, systems `(gib_bbo, gib_bbo)`, and `creole.disclose.explain`. Creole passes by itself when an auction outgrows its window; for card play, find out what happens past the window and give the solver a shortened auction with the same contract if it fails. `torch.set_num_threads(1)`.
- [ ] **Step 4:** Run. Expected: PASS in under a minute. **Commit** `feat: our robot, built on Creole`.

### Task 3: Seat API server

**Files:**
- Create: `src/contr52/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `Engine`
- Produces: `create_app(engine: Engine) -> flask.Flask`; `make_app()` for gunicorn

- [ ] **Step 1: Write the failing tests:** `test_bid` (200, `bid`, `alert`, `explanation`); `test_root_states_every_flag` (`engine` `Contr52`, `version`, `build`, `playsSystems == ["GIB-BBO"]`, defaults, and `players manualAlerts dummyProgress match cc carding samples readings` all `False`); `test_cors_on_every_answer_errors_too` for `/`, `/bid`, `/lead`, `/play`, `/nowhere`; `test_malformed_is_400_with_error`; `test_board_over` and `test_passed_out_board_over` (`{"boardOver": true}`, no `card`); `test_engine_unavailable_is_503`; `test_unexpected_error_is_500_without_a_card`; `test_illegal_choice_is_500`.
- [ ] **Step 2:** Run. Expected: FAIL. Implement. `build` is the git commit. One JSON log line per request. Run again. Expected: PASS.
- [ ] **Step 3:** Start `uv run gunicorn -w 1 --threads 4 -t 300 -b 127.0.0.1:8090 'contr52.server:make_app()'` and ask it one `/bid`, `/lead` and `/play` with `curl`. Expected: legal answers with the CORS header.
- [ ] **Step 4: Commit** `feat: Seat Robot API server`.

### Task 4: The model of Brill

**Files:**
- Create: `bidder/Cargo.toml`, `bidder/Cargo.lock`, `bidder/src/main.rs`, `src/contr52/rusty.py`; modify `src/contr52/robots.py`
- Test: `bidder/tests/lines.rs`, `tests/test_brill_model.py`

**Interfaces:**
- Produces: `RustyBidder(card="Brill-GIB-BBO", tuning="brill").bid(p) -> Bid`; `BrillModel(robot: CreoleRobot)`, a `Robot` that bids with Rusty and plays cards with Creole's card head (quick)

- [ ] **Step 1: Write the failing Rust test:** after `createEngine`, `bid` with `KJT73.76.A54.Q98` over `1NT Pass` replies `2H`; a line that is not JSON and an unknown `fn` reply `"ok": false`; the next valid line is still answered.
- [ ] **Step 2:** Run `cargo test --release --manifest-path bidder/Cargo.toml`. Expected: FAIL. Implement: each line `{"fn": …, "req": {…}}` calls the matching `rbb_wasm::api` function (`createEngine`, `bid`, `interpret`); start from Rusty's own `Cargo.lock`. Expected: PASS.
- [ ] **Step 3: Write the failing Python tests:** `test_transfer_is_alerted`; `test_explanation_does_not_reveal_the_hand` (`K2.KQ7.AJ983.K64` opens 1NT; text has `15-17`, not `5-3`); `test_random_auctions_are_legal`; `test_parallel_requests_keep_their_own_answers`; `test_restarts_once_after_a_crash`; `test_gives_up_when_it_cannot_start` (`EngineUnavailable` within 5 s).
- [ ] **Step 4:** Implement. Rusty's `explanation` can describe the hand held ("5-4-2-2"), so send only the `announcement` that `interpret` gives for the auction plus the call. Alert = `artificial` or `alert.kind == "alert"`. Cache by position. Run. Expected: PASS.
- [ ] **Step 5: Commit** `feat: Rusty as a model of Brill`.

### Task 5: Table and scoring

**Files:**
- Create: `src/contr52/sim/__init__.py`, `src/contr52/sim/score.py`, `src/contr52/sim/seats.py`, `src/contr52/sim/table.py`
- Test: `tests/test_score.py`, `tests/test_table.py`

**Interfaces:**
- Consumes: `Engine.answer`, `creole.pimc.contract_score`
- Produces:
  - `imps(diff: int) -> int`; `matchpoint(diff: int) -> float` (1, 0.5 or 0)
  - `Seat` protocol: `name: str`, `ask(endpoint: str, params: dict[str, str]) -> dict`
  - `LocalSeat(engine)`, `HttpSeat(name: str, url: str, systems: dict[str, str], timeout_s: float = 300)`
  - `Deal(dealer: int, vul: tuple[bool, bool], hands: tuple[tuple[int, ...], ...])`; `deal(seed: int, board: int) -> Deal`
  - `Result(calls, played, declarer: int | None, tricks: int | None, ns_score: int, role: str)`, role in `"declare" | "defend" | "dummy" | "passed"` as seen by South
  - `play_board(deal, south: Seat, others: Seat, matchtype: str) -> Result`; `SeatFault(Exception)` naming the robot, seat and request

- [ ] **Step 1: Write the failing tests.** IMP steps start at 20, 50, 90, 130, 170, 220, 270, 320, 370, 430, 500, 600, 750, 900, 1100, 1300, 1500, 1750, 2000, 2250, 2500, 3000, 3500, 4000:

```python
def test_imps():
    assert [imps(x) for x in (0, 10, 20, 40, 50, 420, 430, 4000, -620)] == [0, 0, 1, 1, 2, 9, 10, 24, -12]

def test_scores_are_north_souths():                    # scripted seats
    # 4S by S making, NS vul: 620.  3N by E down 2, EW vul: +200.  passed out: 0

def test_only_legal_information_is_sent(spy): ...
    # /bid: that seat's hand only; /lead: no dummy, no played; no request has "deal"
def test_meanings_are_the_opponents_only(spy): ...
    # aligned with ctx, "" for own and partner's calls, "*" prefix when alerted, absent if all empty
def test_dummys_cards_are_asked_of_declarer(spy): ...
def test_south_is_not_asked_when_north_declares(spy): ...   # the daily's default, API §4
def test_board_over_is_sent_to_south(spy): ...
def test_illegal_answer_is_a_fault_naming_the_robot(): ...  # bad call, card not held, revoke
def test_same_seed_same_deal(): ...                   # and board n uses the standard dealer and vulnerability cycle
```

- [ ] **Step 2:** Run both files. Expected: FAIL, import errors.
- [ ] **Step 3: Implement.** `table.py` keeps its own turn, trick and legality rules rather than trusting the robots; it may use Creole's `trick_seats` and `check_auction`. It sends `ourSystem` and `theirSystem` `GIB-BBO` only if the seat lists them. `HttpSeat` retries a `503` or `429` after 1, 2, 4 then 5 s for up to 5 minutes, and retries any other error once.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat: daily table and scoring`.

### Task 6: Conformance and the 1,000-board run (finishes stage 1)

**Files:**
- Create: `src/contr52/conformance.py`, `src/contr52/cli.py`
- Test: `tests/test_conformance.py`

**Interfaces:**
- Consumes: `create_app`, `play_board`, `HttpSeat`
- Produces: `check(url: str) -> list[tuple[str, bool, str]]`; commands `contr52 check URL` and `contr52 soak --boards N --workers W`

- [ ] **Step 1: Write the failing tests:** `check` passes every row on a live server started by a fixture; and on a server with CORS removed, exactly the CORS row fails.
- [ ] **Step 2:** Run `uv run pytest tests/test_conformance.py`. Expected: FAIL.
- [ ] **Step 3: Implement** one row per applicable line of API §9. Rows for features we answer `false` print `not offered`. Include the unusual openings of API §0: over 200 fixed hands, no Pass with 14 or more HCP, and every opening's HCP inside its announced range.
- [ ] **Step 4: Implement `soak`:** `CreoleRobot` in South, `BrillModel` elsewhere, `W` processes with separate board ranges. It stops on the first `SeatFault` and prints the request that caused it.
- [ ] **Step 5:** Run the tests, then `uv run contr52 check http://127.0.0.1:8090`. Expected: PASS, no failed row.
- [ ] **Step 6:** Run `uv run contr52 soak --boards 1000 --workers 4` in the background; I expect 10 to 20 minutes. Expected: `1000 boards, 0 faults`, with the time per South request (median, 99%, slowest). Record the output in `docs/results/stage-1.md`.
- [ ] **Step 7: Commit** `feat: conformance check and 1,000-board run`.

### Task 7: Paired matches

**Files:**
- Create: `src/contr52/sim/match.py`; modify `src/contr52/cli.py`
- Test: `tests/test_match.py`

**Interfaces:**
- Consumes: `play_board`, `deal`, `imps`, `matchpoint`
- Produces:
  - `Pair(board: int, seed: int, a: Result, b: Result, imps: int, mp: float)`, one JSON line each in `runs/<name>.jsonl`
  - `run_match(a: SeatSpec, b: SeatSpec, others: SeatSpec, seed: int, boards: range, workers: int, matchtype: str, out: Path) -> list[Pair]`
  - `SeatSpec(kind: str, options: dict[str, str])`: picklable, kinds `"contr52"`, `"quick"`, `"brill"`, `"http"`
  - `summary(pairs) -> Summary(n, mean_imps, ci95, mp_percent, by_role)`
  - `contr52 match A B --boards N --workers W --seed S`

- [ ] **Step 1: Write the failing tests:**

```python
def test_self_match_is_exactly_zero():                # 12 boards, contr52 v contr52, 2 workers
    assert all(p.imps == 0 and p.a == p.b for p in pairs)

def test_swapping_a_and_b_flips_the_sign(): ...       # quick v scripted always-pass, 20 boards
def test_worker_count_does_not_change_results(): ...  # 1 and 2 workers, same pairs
def test_a_stopped_match_resumes(): ...               # keep 5 lines, rerun: only the missing boards played
def test_a_fault_is_reported_not_scored(): ...        # board left out, fault count in the summary
def test_summary():                                   # imps 0, 2, 4 -> mean 2.0, ci95 = 1.96*2/sqrt(3)
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** Use the `spawn` start method; each worker loads its own engines. Both tables of a pair run in the same worker, so cached answers serve both. A result file records the commit, seed and all three specs in its first line, and `run_match` refuses to resume a file whose first line differs.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Run `uv run contr52 match contr52 contr52 --boards 100 --workers 4 --seed 1`. Expected: mean 0.00, every board 0. This is stage 2's self-match requirement.
- [ ] **Step 6: Commit** `feat: paired matches on identical deals`.

### Task 8: The gate

**Files:**
- Create: `src/contr52/gate.py`; modify `src/contr52/cli.py`
- Test: `tests/test_gate.py`

**Interfaces:**
- Consumes: `run_match`, `Pair`
- Produces: `llr(diffs: Sequence[int], h0: float = 0.0, h1: float = 0.2) -> float`; `verdict(diffs, h0=0.0, h1=0.2) -> Verdict(decision, reason, n, mean, ci95, llr)`, decision in `"accept" | "reject" | "continue"`; `contr52 gate CANDIDATE CHAMPION`, exit code 0 accept, 1 reject, 2 could not decide

- [ ] **Step 1: Write the failing tests:**

```python
def test_llr_formula():                               # n(h1-h0)(2m-h0-h1)/(2v), v = population variance
    assert llr([1, -1, 3, 1], 0.0, 0.2) == pytest.approx(4*0.2*(2*1 - 0.2)/(2*2.0))

def test_no_decision_before_400_boards(): assert verdict([5] * 399 ).decision == "continue"
def test_identical_robots_never_pass():   assert verdict([0] * 10_000).decision == "reject"
def test_cap_rejects(): ...                           # 10,000 undecided boards: reject, reason "cap"

@pytest.mark.slow
def test_error_rates(): ...
    # 400 simulated matches from normal(mu, 4.8), rounded to whole IMPs:
    # mu=0 accepted in at most 8%; mu=0.4 accepted in at least 95%
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3: Implement.** Limits are ±ln(0.95/0.05), as in Vektr64's `ops/src/vektr_ops/stats.py`. Minimum 400 boards, cap 10,000, checked every 100 boards. Zero variance gives an LLR of 0. The command alternates which robot plays first, and any `SeatFault` by the candidate rejects it (reason `"fault"`).
- [ ] **Step 4:** Run `uv run pytest tests/test_gate.py -m "slow or not slow"`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: sequential gate in IMPs a board`.

### Task 9: Sparring robots and baselines (finishes stage 2)

**Files:**
- Create: `docs/results/baselines.md`, `docs/sparring.md`; modify `README.md`, `src/contr52/cli.py`
- Test: `tests/test_http_seat.py`

**Interfaces:**
- Consumes: `HttpSeat`, `run_match`, `verdict`
- Produces: robot names `ben` and `bencb` for `contr52 match` and `contr52 gate`; `contr52 confirm CANDIDATE CHAMPION --against ben --boards 400`

- [ ] **Step 1: Write the failing tests** against a small fake server: a `503` is retried; a `400` surfaces as a `SeatFault` with the server's `error` text; `HttpSeat` refuses to start when `GET /` does not list `GIB-BBO` under `playsSystems`; `confirm` passes when the mean is 0 or higher and fails below 0.
- [ ] **Step 2:** Run. Expected: FAIL. Implement `confirm` (the candidate and champion sit South with the real robot in the other three seats). Run again. Expected: PASS.
- [ ] **Step 3:** Start the user's existing BEN trial copy, unmodified, on this laptop. Never use the mini PC's BEN, which serves ContractPlay's players:

```bash
bash ~/ben-trial/run.sh gib 8085 0-3 --config config/GIB-BBO.conf --record False --nolimit True
curl -s http://127.0.0.1:8085/        # must list GIB-BBO
```

The second robot, `bencb`, uses `config/BENCB.conf` on port 8087. Run one at a time: each may take 4.5 GB. Stop with `systemctl --user stop ben-gib`. If a configuration fails to start, record the error in `docs/sparring.md` and continue with the other.
- [ ] **Step 4: Measure the baselines** in the background, one after another, seed 2027:

| South A v South B, our Brill model in the other seats | Boards | Workers |
|---|---|---|
| contr52 v brill (our model of Brill in South) | 1,000 | 4 |
| contr52 v ben | 400 | 2 |
| contr52 v bencb | 400 | 2 |

- [ ] **Step 5:** Write `baselines.md`: the mean with its 95% interval, matchpoint percentage, results by role, faults, commit and commands. At 400 boards the interval is about ±0.5, so say which differences are not established. State that the Brill seats are **our model of Brill**, not Brill. A loss to BEN is a valid result at this stage: report it as it is.
- [ ] **Step 6:** Update `README.md`: what the robot is, credits, how to install, run, check and measure, and the results table.
- [ ] **Step 7:** Run everything: `uv run pytest -m "slow or not slow"`, `cargo test --release --manifest-path bidder/Cargo.toml`, `uv run contr52 check`. Expected: all pass.
- [ ] **Step 8: Commit** `docs: sparring robots and first baselines`.
- [ ] **Step 9:** Check the history holds no weights, keys, email addresses in files, or Brill boards. Then **ask the user** before creating the public GitHub repo `contr52` and pushing.

## Not in these stages

Deployment on the mini PC, entry and results import (stage 3); training and bidding search (stage 4); matchpoint card play, use of the clock and carding differences between partner and opponents (stage 5). Until stage 5 the card player ignores `matchtype`, and the entry email's API §11 answers must say so.
