# Self-learning bridge bot: draft plan, version 2

Date: 2026-12-31. Status: **approved 2026-12-31** (approach B, early entry). Nothing is built yet.

Working name: **Contr52**. Lines marked **(call)** are my choices, and you can overturn them.

**Changed in version 2:** a high finish now comes first, so the plan starts from open-source parts instead of writing everything new. CodeClash and other venues are covered. The host and a public repo are settled.

## Amendment, 2026-12-31: found while planning stages 1 and 2

- **We build on [Creole](https://huggingface.co/hsperr/creole)**, chosen by the user. One network bids 33 systems, including GIB as on BBO; a belief network and solver play the cards. Code, weights and, since today, explanations of its own calls are public under Apache-2.0. It replaces bridge-bot, Pidgin and Rusty in section 5 as our starting point.
- **What that costs:** Creole is already in the field. Until our own training changes it, our robot is Creole, and the entry must say it is built on it. The gain has to come from stage 4.
- **Rusty stands in for Brill in the simulator**, using its `Brill-GIB-BBO` card, so our robot is not tested only beside itself.
- **bridge-bot is dropped:** its repo and weights are gone, and the user will not pursue them.

## Amendment, 1 January 2027: what the dailies show

The organiser allows training on his deals. Measured on his archive of daily results, 23 August to 31 December 2026.

**Creole in the full events of December** (the three-seats-Brill format, 496 boards of each kind):

| | Creole | Best robot | Creole's place, people included |
|---|---|---|---|
| IMPs a board against the field | +0.40 ± 0.29 | BBOBen +0.64 ± 0.33 | 10 of 42 |
| Matchpoints | 51.3% ± 2.1 | MortyAINovel 55.5% ± 2.3 | 22 of 41 |

- **The lead is small.** Head to head on the same boards, only BBOBen (0.36 ± 0.24 IMPs a board) and MortyAI (0.29 ± 0.25) are clearly ahead of Creole among the robots.
- **More of it comes from the auction than the play.** Where both reach the same contract, Creole loses 0.11 ± 0.14 to BBOBen; where they differ, 0.25 ± 0.19.
- **No single kind of call explains it.** None of 21 kinds of auction decision shows a loss clear of zero.
- **Matchpoints are the weaker half.** Creole bids the same whatever the scoring.
- **Our model of Brill is poor.** Rusty finds the real Brill's bid (passes left out) 59% of the time, on 135 bids. Creole's own network, told GIB-BBO, finds 74%, on 897.
- **BrilliaNN is a warning.** It was trained as Brill's partner on double-dummy scores and is no better than Brill here. Creole's author also found that double-dummy training gained nothing in real play, and that search in the bidding failed because the sampled hands did not fit the auction.

So stage 4 starts with a faithful model of Brill, then uses it for what those attempts lacked: sampled hands that fit the auction, and a partner that answers like Brill. Training our own bidder by self-play waits until this is measured.

We also host differently now: we publish a Docker image, and the mini PC is optional.

## 1. Goal

Finish as high as possible in the Brill Bridge Challenge daily events, then in its robot matches, with a bot that keeps improving itself.

| Milestone | Test |
|---|---|
| 1. Reliable | 7 days entered, every board played, no illegal action |
| 2. Upper field | Beats BEN and BENCB in our daily simulator, 95% interval above zero |
| 3. Contender | Top 5 of the robots over 30 days of dailies |
| 4. Win | Above CardBot over 30 days |

Milestone 4 may not be reachable. CardBot is strong and still being improved.

**Settled by you:** high finish first; the mini PC that runs BEN is the host; the repo is public.

**Would count as failure:** entering someone else's robot under a new name, explaining calls untruthfully, letting one seat's cards influence another, or promoting a version that did not pass the gate.

## 2. Who we have to beat

I rated the field from the 595 matches of 8 or more boards published on the [past matches page](https://brill-live.aalborgdata.dk/past/), 18 November to 31 December 2026. Figures are IMPs a board against the average robot, adjusted for opponents.

| Robot | IMPs/board | Boards | Open source? |
|---|---|---|---|
| **CardBot** | **+1.97** | 2,244 | Framework and an earlier card player |
| DownTwo | +1.31 | 1,824 | No |
| Pidgin | +1.24 | 808 | Yes, with weights |
| Lia | +0.89 | 2,832 | No |
| Micro Bridge | +0.86 | 2,360 | Yes |
| BENCB | +0.83 | 512 | Yes |
| WBridge5 | +0.72 | 4,948 | No, free to run |
| BrilliaNN | +0.36 | 1,896 | Training recipe described, weights not in the public download |
| BEN | +0.10 | 1,032 | Yes |
| Brill | +0.08 | 4,372 | No |
| Rusty | −1.01 | 392 | Yes |

**How far to trust this.** Intervals are roughly ±0.2 to ±0.5, so ranks 3 to 10 are not separated. These are *team* matches, where many robots play their own system. **The dailies are a different game**, with one seat and Brill as partner, and I could not see their standings without an account. Not every robot has played in these matches, Jack for example.

ContractPlay's best bot lost to BEN by 2.32 IMPs a board in your own test. That puts it far below the top, so it is a sparring partner, not a base.

## 3. What the dailies require

Source: [Seat Robot API](https://brillchallenge.snippen.dk/seat-api.html).

- Six 8-board events a day: four full, one declare-only, one defend-only. Cross-IMPs or matchpoints, given per request.
- **We sit South. Brill plays the other three seats, and everyone bids GIB's 2/1** (`GIB-BBO`).
- Stateless HTTPS service with a CORS header. Every call needs a truthful `explanation` and `alert`.
- North-South shares 2 minutes a board, Brill's time included. That is advisory today, with a hard limit of 5 minutes a request.
- Entry is by email. The daily results mail includes the whole field's PBN.

So the task is narrow: **be the best partner for Brill, against Brill.** A specialist can beat stronger all-round robots here.

## 4. Approaches

| | A. All new in Rust (version 1) | **B. Open parts, then specialise** | C. Run an existing robot with changes |
|---|---|---|---|
| How | Write engine, networks and training | Permissively licensed card player and trainers, plus our own Brill specialist and learning loop | Fork BEN or a CardBot image |
| Time to a competitive entry | Longest | Middle | Shortest |
| Ceiling | High, late | **High, sooner** | Close to the robot it copies |
| Problem | Rebuilds what others already published | C++ and Python, so less reuse of Vektr64's Rust | A near-duplicate of a robot already in the field; BEN is GPL-3.0 |

**Recommendation: B.** It reverses version 1's "no other engine's code" rule, which made sense only when building it yourself came first. Every borrowed part is credited in the repo and on the robots page.

## 5. The parts

| Part | Start from | Licence | What we add |
|---|---|---|---|
| Card play and search | [bridge-bot](https://github.com/ThorvaldAagaard/bridge-bot), CardBot's published card player | Apache-2.0 | Section 6 |
| Double-dummy solver | [dds](https://github.com/dds-bridge/dds) | Apache-2.0 | Nothing |
| Reading hidden cards | [Pidgin V4 belief network](https://huggingface.co/hsperr/pidgin), weights downloadable | Apache-2.0 | Retrain on Brill's auctions |
| Bidding network and trainer | [Pidgin](https://github.com/hsperr/pidgin) | Apache-2.0 | Train as Brill's partner |
| Rules and explanations | [Rusty](https://github.com/bridge-craftwork/rusty-bidding-bot) with the [GIB-BBO card](https://brill.aalborgdata.dk/cc/GIB-BBO.bbsa) | Apache-2.0 or MIT | Fallback calls and explanation text |
| Loop, gate, storage, GPU bursts | Vektr64 `ops` | Yours | IMP-based gate |
| Test method | ContractPlay `bot-bench` | MIT, yours | Daily simulator |

**Two gaps I checked:**

- **bridge-bot's trained weights:** its download link returns 404, as does the original repo. We ask the author, or train our own with its scripts. Until then we use plain sampling plus the solver, guided by Pidgin's belief network.
- **BrilliaNN's weights:** described publicly, but the file is not in the published download.

**BEN stays outside.** Its GIB-BBO networks are useful as a sparring partner and for generating auctions, but only as a separate program, so our repo is not bound by GPL-3.0.

## 6. Where we can gain on the leaders

In the order I would try them **(call)**:

1. **A bidder trained as Brill's partner.** Copy Brill's calls first, then improve by playing South beside a Brill model. BrilliaNN's description follows this recipe, so it is known to work in outline. We add search on close decisions.
2. **Simulated bidding that replays the auction.** ContractPlay measured +0.42 IMPs a board for this in contested auctions.
3. **Use the clock.** bridge-bot reports about 0.65 s a card at 200 samples on one core. We are allowed about 2 minutes a board, so opening leads, trick 1 and close calls can get far more.
4. **Play to the scoring.** Separate objectives for IMPs and matchpoints. Matchpoints reward overtricks that IMPs barely notice.
5. **Defend as Brill's partner.** Brill reads our signals by the card we publish, and publishes its own. Most of a defender's information is there.
6. **Model real opponents.** The solver assumes perfect defence. Brill's actual habits can be learned from its boards.
7. **[αμ search](https://arxiv.org/abs/1911.07960)** for declarer play, last, because it is the costliest.

Each is a separate candidate and must pass the gate alone.

## 7. The learning loop

1. Champion and candidates play simulated dailies; lost boards from real dailies are over-sampled.
2. Where search finds a better call or card than the network, that becomes a training target.
3. A rented GPU trains a candidate, uploads it and deletes itself, as in Vektr64.
4. The gate decides. A pass is promoted, and rollback is one command.

**Two guards from your own experience:**

- ContractPlay's simulation learned a false gain by doubling cue-bids that its modelled partner passed. So every candidate also faces robots it never trained on.
- Calls must keep their GIB meaning. At least 99% must fit their stated ranges; your `sim` bot reached 99.1%.

## 8. How we know it is better

**Daily simulator:** champion and candidate each sit South on the same deals with the same three robots.

- **Fast tier:** our Brill model fills the other seats, over thousands of boards, with a sequential test.
- **Confirm tier:** real robots, hundreds of boards, no loss allowed.

| Precision wanted | Boards, at a spread of 4.8 IMPs |
|---|---|
| ±0.30 | about 1,000 |
| ±0.20 | about 2,200 |
| ±0.10 | about 8,900 |

One day of dailies (48 boards) gives about ±1.4, and 30 days about ±0.25. So real results are the scoreboard, never the gate, and **a few good or bad days mean nothing**.

## 9. Where the bot can compete

| Venue | Open to our bot? | Fit | Plan |
|---|---|---|---|
| [Brill dailies](https://brillchallenge.snippen.dk/) | **Yes**, by email | Every day, 35 robots | **Main target** |
| Brill robot round robin and team knockouts | **Yes**, for robots in the field | Both seats, own system allowed | **Second target**, stage 6 |
| [Match requests](https://brill-live.aalborgdata.dk/request) on the public arena | **Yes**, for listed robots; free, reviewed by hand | Head-to-head against leaders | Use from entry onwards |
| [Robot Elo](https://brill-elo.7nt.info/) (unofficial) | Appears to follow from playing; I could not load the page | Public rating | Track it |
| [CodeClash Bridge](https://codeclash.ai/arenas/bridge/) | **No entry route found** | Different game, see below | Small side project |
| Lia Invitational 2026 | Unknown. Listed on [computerbridge.se](https://www.computerbridge.se/); I found no details | Robot event | Ask the organisers |
| [Unofficial computer championships](https://robot-bridge.co.uk) | Unknown. Site was down today | Annual robot event since 2022 | Check again |
| [World Computer-Bridge Championship](https://bridgebotchampionship.com/) | **No.** The site says official championships have ended; the last was 2019 | | None |
| Kaggle, Botzone, IEEE CoG | One search found no bridge event | | None |
| BBO and other sites for people | Not for bots | | Do not enter without permission |

You can also run your own league with [ABRA](https://github.com/ThorvaldAagaard/bridge-robot-arena), which is how the confirm tier would play.

### CodeClash in detail

CodeClash is a benchmark where **language models** write and revise bots over several rounds. Its public leaderboard ranks models, and Bridge is not among the games listed there. From its [arena code](https://github.com/CodeClash-ai/CodeClash/blob/main/codeclash/arenas/bridge/bridge.py) and [game server](https://github.com/CodeClash-ai/Bridge):

- **Dummy is never shown.** Each player sees only its own hand, and dummy's owner plays dummy's cards alone.
- Card play receives no auction and no earlier tricks. A bot must remember what it saw.
- One Python file, no extra libraries installed, and 60 seconds for a whole game of four bots.
- Never vulnerable, 10 deals a round by default, and no replay with seats swapped, so luck dominates.
- Deals come from seeds 0, 1, 2 and so on, so they are predictable. **We would not exploit that**, and should report it.

Our main engine would not fit there. The realistic route is its "CC:Ladder", where human-written bots are ranked and models try to climb past them. Four other games have such ladders set up; the Bridge repo has no human bots yet. We could **offer to help start a Bridge ladder** with a compact single-file bot. That gives visibility rather than a strong contest, so I would do it after stage 3 **(call)**.

## 10. Build order

| Stage | Build | Done when |
|---|---|---|
| **0. Ask and look** | Ask the organiser for permissions. Open a Challenge account and record 30 days of standings | Permissions known; daily leaders known |
| **1. It plays** | Creole bidding, explanations and card play; Seat API | Passes the conformance checklist; 1,000 boards with no illegal action |
| **2. It is measured** | Daily simulator, gate, sparring robots | Self-match scores exactly 0; baselines published |
| **3. It enters** | Public Docker image, results import | Milestone 1 |
| **4. Brill specialist** | Trained bidder and beliefs, bidding search | Milestone 2 |
| **5. The loop and stronger play** | Automatic rounds, section 6 items 3 to 7 | Milestones 3, then 4 |
| **6. Team bot** | Both seats, own system by self-play | Enters the round robin |
| *Side* | CodeClash bot and ladder proposal | Accepted or declined |

Entering at stage 3 will probably place us low, because Rusty is the weakest part. It still pays: every day brings real Brill boards to train on. If you would rather debut strong, move stage 3 after stage 4.

## 11. Risks

| Risk | Response |
|---|---|
| No access to Brill for practice | Ask now. Otherwise learn from published match PBNs and daily files, if permitted, with Rusty, BEN and Micro Bridge set to GIB-BBO |
| CardBot improves faster than we do | Specialise in the dailies; aim for top 5 before first |
| The learner exploits flaws in its Brill model | Confirm tier with unseen robots; refresh the model daily |
| Mini PC too slow (4 cores, 7 GB, shared with BEN) | Load-test first. BEN peaked at 2.4 GB in your trial. If short of CPU, stop BEN during our turn or rent a small CPU server |
| Rivals copy us from a public repo | Publish code; release each network only after it is replaced **(call)** |
| Entrants can later choose their partner | Stage 6 becomes the main line |

**Licence (call): Apache-2.0**, matching the parts we build on. No Brill boards or other people's data go in the repo without permission.

**Cost:** Vektr64's training rounds cost about $1 to $1.50 each. Bridge training is unmeasured, so I propose the same $10 monthly cap until stage 4 shows what it needs.

## 12. Decisions

All settled on 2026-12-31: approach B approved; we enter early.

Task plan for stages 1 and 2: `docs/superpowers/plans/2026-12-31-stage-1-2-plays-and-measured.md`.
