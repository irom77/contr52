# First baselines, 31 December 2026

Each match is 400 boards. Both robots play South on the same deals (seed 2027), with **our model of Brill** in the other
three seats: rusty-bidding-bot's bidding with Creole's card network, without its solver. Nothing here was measured
against Brill itself. ± is the 95% interval. `contr52` is Creole behind our server, with no training of ours.

| contr52 against | IMPs a board | Matchpoints | Faults | Is contr52 ahead? |
|---|---|---|---|---|
| `brill`, our model of Brill | +0.37 ± 0.42 | 52.1% ± 3.0 | 0 | Not established |
| `ben`, BEN with GIB-BBO | +0.52 ± 0.44 | 54.6% ± 3.2 | 0 | Yes, narrowly |
| `bencb`, BEN with BENCB | +0.30 ± 0.41 | 52.5% ± 3.1 | 0 | Not established |

As a check, 100 boards of `contr52` against itself (seed 1) gave 0 on every board.

## By South's role

South is asked for cards when declaring or defending. When South is dummy, only the bidding and what follows from it
differ. The role is the one in contr52's game. One passed-out board per match is left out.

| Role | Boards | v `brill` | v `ben` | v `bencb` |
|---|---|---|---|---|
| Declarer | 122 | +0.93 ± 0.77 | +1.34 ± 0.84 | +1.15 ± 0.77 |
| Defender | 169 | -0.08 ± 0.65 | -0.14 ± 0.62 | -0.60 ± 0.56 |
| Dummy | 108 | +0.43 ± 0.81 | +0.64 ± 0.88 | +0.76 ± 0.86 |

## What to read into it

- The three matches share the same deals and the same contr52 results, so they are not three independent signs of
  strength.
- The roles were looked at after the fact, three in each of three matches. Treat them as hints for where to train.
- The other three seats bid like Rusty and play like Creole. A partner that plays its cards like contr52 may suit
  contr52 better than it suits BEN.
- BEN is commit 52ac053, on the CPU of the same laptop, set up as in [sparring](../sparring.md).
- BEN's result is for these conditions only, not a ranking of the two robots.

## How to repeat it

```bash
uv run contr52 match contr52 contr52 --boards 100 --workers 4 --seed 1
uv run contr52 match contr52 brill --boards 400 --workers 4 --seed 2027
uv run contr52 match contr52 ben   --boards 400 --workers 2 --seed 2027
uv run contr52 match contr52 bencb --boards 400 --workers 2 --seed 2027
```

Run at commit e9051e0. The run files of the first three say 54bada5: the same files, before the commits' author address
was changed.
