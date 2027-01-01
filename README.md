# Contr52

A bridge robot for the [Brill daily events](https://brillchallenge.snippen.dk/). It answers the Seat Robot API:
given a position, it returns a call with its meaning, an opening lead or a card.

**Bidding, card play and explanations are Creole's.** [Creole](https://github.com/hsperr/creole) is Henning Sperr's
robot, and we use it unmodified, so for now expect about Creole's level. What this repo adds is the way to improve on
it: a simulator of the event's format, our model of Brill for the other three seats, a checklist for the API, and a
gate that lets a new version replace the current one only when it wins on the same deals. Training comes next; see the
[design](docs/superpowers/specs/2026-12-31-self-learning-bridge-bot-design.md).

It plays the GIB-BBO system and announces only that.

## Run it with Docker

```bash
docker run --rm -p 8080:8080 ghcr.io/irom77/contr52            # linux/amd64, about 30 seconds to load
curl -s http://127.0.0.1:8080/                                 # what it plays and supports
```

Creole's networks are inside, so it needs no internet, no GPU and no files. Each release is built by
[a workflow](.github/workflows/image.yml) that runs the API checklist in the image, with 2 GB of memory, before
publishing it.

## Install

To work on it, you need Linux, [uv](https://docs.astral.sh/uv/), and Rust for the simulator and most tests.

```bash
uv sync
uv run python scripts/get_models.py                            # Creole's networks, into models/
cargo build --release --manifest-path bidder/Cargo.toml        # bids for our model of Brill
```

## Run

```bash
uv run gunicorn -w 1 --threads 4 -t 300 --limit-request-line 8190 -b 127.0.0.1:8090 'contr52.server:make_app()'
curl -s 'http://127.0.0.1:8090/'                               # what it plays and supports
uv run contr52 check http://127.0.0.1:8090                     # the API checklist
```

## Measure

Two robots play South on the same deals with the same robots in the other seats. The difference between the two
results is scored in IMPs, or as matchpoints with `--matchtype MP`.

```bash
uv run contr52 match contr52 brill --boards 400                # a result with its 95% interval
uv run contr52 gate CANDIDATE CHAMPION                         # play until it is clear who is better
uv run contr52 confirm CANDIDATE CHAMPION --against ben        # the same beside a real robot
uv run contr52 soak --boards 1000                              # many boards, stop at the first fault
```

A robot is `contr52`, `brill` (our model), `ben`, `bencb` or `name=http://address`. An interrupted match continues if you
repeat the command with the same versions of both robots and no uncommitted code. How to start BEN: [docs/sparring.md](docs/sparring.md).

## Results

400 boards each, on the same deals, with our model of Brill in the other three seats. ± is the 95% interval.

| contr52 against | IMPs a board | Matchpoints |
|---|---|---|
| Our model of Brill | +0.37 ± 0.42 | 52.1% |
| BEN, GIB-BBO | +0.52 ± 0.44 | 54.6% |
| BEN, BENCB | +0.30 ± 0.41 | 52.5% |

Only the second lead is established, and narrowly.

"Brill" here is **our model of Brill**: rusty-bidding-bot's bidding with Creole's card network, without its solver.
Nothing in this table was measured against Brill itself. More: [baselines](docs/results/baselines.md), [API and soak](docs/results/stage-1.md).

## Tests

```bash
uv run pytest                                                  # add -m "slow or not slow" for all of them
cargo test --release --manifest-path bidder/Cargo.toml
```

## Credits

[Creole](https://github.com/hsperr/creole) and Pidgin by Henning Sperr,
[rusty-bidding-bot](https://github.com/bridge-craftwork/rusty-bidding-bot) by bridge-craftwork, endplay, and DDS by Bo
Haglund and Soren Hein. [BEN](https://github.com/lorserker/ben) is a sparring partner over HTTP and is not included.
Details in [NOTICE](NOTICE). Our own code is under [Apache-2.0](LICENSE).
