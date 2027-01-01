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
