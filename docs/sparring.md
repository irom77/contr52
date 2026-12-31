# Sparring against BEN

[BEN](https://github.com/lorserker/ben) is a separate program under GPL-3.0. We do not include it: the
simulator only talks to it over the Seat Robot API. Do not use the BEN that serves ContractPlay's players.

| Name | BEN configuration | Address |
|---|---|---|
| `ben` | `config/GIB-BBO.conf` | `http://127.0.0.1:8085` |
| `bencb` | `config/BENCB.conf` | `http://127.0.0.1:8087` |

Start one at a time; each may use 4.5 GB, so run at most 2 simulator workers beside it.

```bash
bash ~/ben-trial/run.sh gib 8085 0-3 --config config/GIB-BBO.conf --record False --nolimit True
curl -s http://127.0.0.1:8085/                 # must list GIB-BBO under playsSystems
uv run contr52 match contr52 ben --boards 400 --workers 2 --seed 2027
systemctl --user stop ben-gib
```

Any other robot with a Seat Robot API works too: `uv run contr52 match contr52 name=http://address`.
