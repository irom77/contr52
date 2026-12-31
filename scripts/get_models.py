"""Download Creole's network weights into models/ and check them."""

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

URL = "https://huggingface.co/hsperr/creole/resolve/af678e91d43568bf46fd8317af3e54a377360a63/"
FILES = {
    "creole_bid_rl2_s4500.pt": "b4fb42d7d302e5d106e205da751d0b4cf7f597ba375b75ecfa115ae443b41c3e",
    "creole_belief_m2_s61962.pt": "00e49d20a864abad34563ca8e1e260cef95c698458e11ba12b627a0c2e5f0577",
}


def sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def main() -> int:
    folder = Path(os.environ.get("CONTR52_MODELS", Path(__file__).resolve().parents[1] / "models"))
    folder.mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        path = folder / name
        if path.exists() and sha256(path) == want:
            print(f"{name}: already here")
            continue
        part = path.with_suffix(".part")
        urllib.request.urlretrieve(URL + name, part)
        if (got := sha256(part)) != want:
            part.unlink()
            print(f"{name}: wrong checksum {got}", file=sys.stderr)
            return 1
        part.replace(path)
        print(f"{name}: downloaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
