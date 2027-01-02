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

### The longer run

1.7 million hands in four parts on a laptop, drawn from 1.5 million deals of the large file and the dailies to
3 December, starting from B. Same check days.

| After | All calls | Bids | Loss |
|---|---|---|---|
| Part 1 | 92.6% | 81.1% | 0.2351 |
| Part 2 | 92.9% | 81.9% | 0.2375 |
| Part 3 | 93.2% | 83.0% | 0.2330 |
| Part 4 | 93.3% | 83.4% | 0.2339 |

It has levelled off below the target of 85%. After part 2 it made 90.6% of bids with Brill in all four seats and 72.9%
in the other auctions. The days from 18 December on are kept for one test of the final network.

### Asking Brill himself

With his leave we run our own copy of Brill's image, cut off from his servers. South bids by Creole's network, often in
another system or not its first choice, and Brill's calls after South has left his path are kept: 840,000 calls,
222,000 of them bids. Training went on from part 4 with these and as many normal hands, and the dailies to 3 December.

| | Dailies 4 to 17 December | | Fresh odd auctions, 1 | | Fresh odd auctions, 2 | |
|---|---|---|---|---|---|---|
| | Bids | Loss | Bids of 1,642 | Loss | Bids of 1,367 | Loss |
| Before (part 4) | 83.4% | 0.234 | 79.4% | 0.193 | 83.7% | 0.184 |
| After 178,000 calls | 83.0% | 0.209 | 78.9% | 0.179 | 83.6% | 0.168 |
| **After 840,000 calls** | **83.9%** | **0.210** | **82.2%** | **0.159** | **86.2%** | **0.152** |

## The network we use

Chosen on the figures above, then tested once on the dailies of 18 to 31 December: 13,873 distinct positions, 3,873 bids.

| | All calls | Bids | Loss |
|---|---|---|---|
| Creole as it is | 86.5% | 71.1% | 0.522 |
| **Brill net** | **93.8%** | **83.5%** | **0.188** |

- **The target of 85% is missed by 1.5 points**; the floor of 80% is passed.
- His image of 1 January makes 97.4% of his published calls of 4 to 17 December and 94.8% of the bids (6,000
  positions), so about 95% is the most a copy could reach.
- He answers the same question the same way every time (300 of 300), and the scoring makes no difference.
