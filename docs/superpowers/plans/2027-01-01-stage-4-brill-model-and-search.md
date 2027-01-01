# Stage 4a: a faithful Brill model, and bidding search on top of it

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the first version of Contr52 that is measurably better than Creole, by choosing calls with a partner model that bids like the real Brill.

**Architecture:** Learn Brill's calls from his published deals by fine-tuning a copy of Creole's network. Put that network in the simulator's other three seats. Then, on close decisions, sample hands that fit the auction, play the auction out with it, and choose the call that scores best under the event's own scoring.

**Tech stack:** Python 3.12, PyTorch, the existing simulator; a rented GPU for one training run.

**Spec:** `docs/superpowers/specs/2026-12-31-self-learning-bridge-bot-design.md`, sections 6 to 8 and the amendment of 1 January 2027.

## Global constraints

- Brill's deals, and anything made from them except counts and network weights, stay out of the repo and the image: `data/` is git-ignored.
- Rivals' files are for measuring. We train only on calls made by Brill.
- **Held out:** dailies from 2026-12-18 on. Nothing is trained or tuned on them.
- A seat sees only its own cards, the auction, dummy and the cards played.
- Calls keep their GIB-BBO meaning. Hands must fit the announced points at least as often as now, within 0.5 points: 99.1% for openings, 98.1% later.
- No candidate is released without passing `gate` and then `confirm`.
- **No money is spent without the user's yes.** Proposed cap: $10 for the whole stage.
- The image stays CPU only and within 2 GB.

## Review focus

- Two ways of writing calls (`1NT`/`1N`, `Pass`/`P`/`PASS`), vulnerability as words or JSON, boards without a result: read correctly or counted as skipped, never silently misread.
- Long auctions near the network's window: the search falls back to the plain call.
- A call so odd that no sampled hand fits: the search falls back to the plain call.
- A request close to its time limit: an answer within 20 seconds on two cores.
- The same request twice: the same answer.

## Tasks

### Task 1: Read the archives

**Files:** create `src/contr52/data/pbn.py`, `tests/test_pbn.py`, `tests/data/two-boards.pbn` (made up, not Brill's); add `data/` to `.gitignore`.

**Produces:**
- `Record(kind, date, board, entrant, system, dealer, vul, owner, calls, contract, declarer, tricks, played)`; `read(path: Path) -> Iterator[Record]`; `skipped: Counter` on the reader.
- `brill_calls(records) -> Iterator[tuple[Position, int]]`: every position where Brill was to call, without repeats. South counts only when the entrant is `Brill`.

- [ ] Tests: both spellings give the same calls; both vulnerability forms agree; a board with no result is skipped and counted; an entrant's South calls are never returned; the same position in two records comes back once.
- [ ] Run them, see them fail; write the reader; see them pass.
- [ ] Run it on the real archives. Expected: 87,603 daily records and about 48,000 distinct GIB-BBO positions. Commit.

### Task 2: A results report

**Files:** create `src/contr52/field.py`, `tests/test_field.py`; add the command `field` to `cli.py`; write `docs/results/field-2026-12.md`.

**Produces:** `standings(records, kind, since) -> list[Standing]` and `versus(records, us, them, scoring) -> Versus`, with the same-contract and different-contract parts.

- [ ] Tests on three made-up robots with known scores; the two parts add up to the total.
- [ ] Reproduce the amendment's figures: Creole +0.40 ± 0.29 and 51.3% ± 2.1. Name robots only; people are "a person". Commit.

This is also the "results import" of stage 3: it reads our own results once we play.

### Task 3: Measure agreement with the real Brill

**Files:** create `src/contr52/agree.py`, `tests/test_agree.py`; add the command `agree`.

**Produces:** `agreement(robot, positions) -> Agreement` with all calls, bids only, alone and contested, each with its count.

- [ ] Tests: a robot that copies the answers gets 100%; passes are left out of "bids only".
- [ ] Run Creole and Rusty on the same held-out positions. Expected: near 74% and 59% of bids. Write both in the report. Commit.

### Task 4: The Brill network

**Files:** create `src/contr52/train/net.py` (batched forward), `src/contr52/train/clone.py`, `tests/test_train.py`.

**Consumes:** Task 1's `brill_calls`; `creole.model.JointNet`.
**Produces:** `call_logits(net, batch) -> Tensor`; `python -m contr52.train.clone --data … --steps … --out brill_net.pt`, saving in Creole's own format so that `load_joint` reads it; `BrillNet(path)`, a `Robot` for bidding.

- [ ] Tests: batched logits equal Creole's `policy_at` on 200 positions (1e-4); 50 steps on 64 positions lower the loss; a saved file loads through `load_joint`.
- [ ] Measure speed on the laptop. If 48,000 positions are practical there, train on the dailies alone first: it is free and sets the mark to beat.
- [ ] **Ask the user** before renting a GPU, with the measured price of the run.
- [ ] Train three ways: dailies only, the large files only, the large files then dailies. The archive of 1 January holds two files of Brill bidding GIB-BBO (`BBOGib_training_output.pbn`, `BBOGib_output.pbn`); the other two are his own 2/1 on the same deals and are not used. Choose on 4 to 17 December, held back from training for this, and use the held-out days once.
- [ ] **Target: 85% of bids**, from 74%. If the best is under 80%, stop and report instead of building on it. Commit the code and results.

### Task 5: The new Brill in the simulator

**Files:** modify `sim/specs.py`, `robots.py`, `gate.py`, `cli.py`, their tests, `docs/results/baselines.md`.

**Produces:** the robot `brillnet`, which fills the other seats by default; `brill` stays as the old model. `decide(m, matchtype)` and `confirmed(m, boards, matchtype)`.

- [ ] Tests: a self-match is exactly 0; changing the other seats' robot starts a new run file; at matchpoints the gate decides on matchpoints and keeps its error rates (5% and 5%, by simulation).
- [ ] Matchpoint gate: no gain = 50%, gain worth having = 52%, the same limits and board counts as IMPs.
- [ ] Repeat the three 400-board baselines beside `brillnet`, and time a board. Commit.

### Task 6: Hands that fit the auction

**Files:** create `src/contr52/search/layouts.py`, `tests/test_layouts.py`.

**Produces:** `layouts(p: Position, n: int, rng) -> list[Layout]` with owner and weight. Proposals come from Creole's belief network, weighted by how likely each player's network would have made the calls they made: `brillnet` for the other seats, Creole for our own.

- [ ] Tests: our own cards never move; every hand has 13 cards; after Brill opens 1NT, at least 95% of the weight is on hands of 14 to 18 points; an impossible auction returns an empty list.
- [ ] On held-out boards, compare with the true hands: partner's points and longest suit, against plain belief sampling. If it is no better, stop and report: this is the step where Creole's author failed. Commit.

### Task 7: Bidding search

**Files:** create `src/contr52/search/bidding.py`, `tests/test_bidding_search.py`; add the robot `search`.

**Consumes:** `layouts`, `call_logits`, the solver, `sim/score.py`.
**Produces:** `SearchBidder(policy, brill, samples=64, max_calls=3, min_prob=0.05, margin: dict[str, float])`.

1. Candidates are the policy's calls with at least 5% probability, three at most. One candidate: no search.
2. For each sampled deal, the networks finish the auction after each candidate, and the contract is scored double dummy.
3. IMPs: mean IMPs against the policy's own call. Matchpoints: the share of deals won against it, ties half.
4. Change the call only if the gain is above the margin. Margins are tuned on simulator deals that the gate never uses.

- [ ] Tests: no search for a clear call; the same answer twice; a deal where the policy misses a cold game and the search finds it; IMPs and matchpoints disagree on a built example; fallback on no layouts, on a long auction and when time is short.
- [ ] Meaning check: 2,000 auctions, within the limits above.
- [ ] Time: the slowest `/bid` under 20 seconds on two cores. Commit.

### Task 8: Is it better?

- [ ] `gate search contr52`, once at IMPs and once at matchpoints, on a new seed. The plan takes each answer as it comes, with no reruns.
- [ ] `confirm` beside BEN, which neither network was trained on.
- [ ] With the real Brill image, if we have a machine for it by then: 200 boards beside it. **Useful, not required.**
- [ ] Use the search only for the scoring where it passed. Write `docs/results/stage-4a.md`, whatever the result.
- [ ] On a pass: **ask the user**, then release `0.2.0`, and decide whether the new weights go public.

## What comes after, and why not now

- **A bidder trained by self-play beside `brillnet`:** needs this simulator, and two others' experience says it can fail. The search result tells us how much there is to gain.
- **Beliefs retrained on Brill's auctions, for the card play:** Creole's author saw better beliefs without better results three times.
- **Card play by scoring** (making the contract at IMPs, overtricks at matchpoints): the next candidate, and independent of this one.
