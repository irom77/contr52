# How well our models bid like Brill

The share of positions where a robot makes the call the real Brill made, with GIB-BBO, in the dailies of 18 to 31
December 2026. Nothing is trained or tuned on those days. Both rows use the same 600 random positions.

| Model | All calls | Bids (Brill did not pass) | Opponents silent | Contested |
|---|---|---|---|---|
| `brill`, rusty-bidding-bot | 83.3% | 54.0% of 161 | 80.3% | 84.1% |
| `contr52`, Creole told GIB-BBO | 87.2% | 69.6% of 161 | 81.1% | 88.8% |

On 3,000 positions Creole makes 86.9% of all calls and 72.6% of 811 bids. That is the figure to beat.

Rusty also needs about a third of a second a call, and minutes on a few positions.

```bash
uv run contr52 agree contr52 data/dailies.zip --sample 3000
uv run contr52 agree brill data/dailies.zip --sample 600          # several minutes; four workers at most on 8 GB
```

## Teaching the network Brill's calls

Checked on the dailies of 4 to 17 December: 13,083 distinct positions, 3,697 of them bids. No run trains on those days.

| Learnt from | Hands | All calls | Bids |
|---|---|---|---|
| Nothing (Creole as it is) | | 87.1% | 72.8% |
| A: dailies to 3 December | 10,668 | 90.6% | 73.5% |
| B: 20,000 deals of the large file | 80,000 | 91.8% | 78.3% |
| C: B, then the dailies | 90,668 | 91.6% | 75.1% |

Each row is the network with the lowest loss on the check days, which is the one kept. The dailies alone are too few:
the network learns them by heart.

Where B still misses bids:

| Positions of 4 to 17 December | Bids made |
|---|---|
| Brill in all four seats | 88.3% of 1,889 |
| Auctions that came up only with another player South | 67.9% of 1,808 |

- Brill is steady: of 7,263 positions that came up more than once, he answered 2 in different ways.
- He bids in the dailies as in the large file: B makes 87.4% of bids on deals of that file it has not seen.
- The weak spot is what Brill does after a call that Brill would not have made. Bidding search needs exactly that.
- Each distinct position counts once, however often it came up, so the unusual auctions weigh heavily in these figures.
