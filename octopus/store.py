"""Visibility-routed storage.

Every artifact is written under one of two roots, chosen only by visibility:

- public root (default ``out/public``): pushed to the ``data`` branch of
  octopus-brain and used to build the public site.
- vault root (default ``out/vault``): pushed to the private ``octopus-vault`` repo.

Nothing else decides where a file goes. ``octopus.publish.assert_public_tree_clean``
re-checks the public tree before anything is pushed.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from octopus.schema import Visibility


class Store:
    def __init__(
        self, public_root: Path | str = "out/public", vault_root: Path | str = "out/vault"
    ):
        self.public_root = Path(public_root)
        self.vault_root = Path(vault_root)
        if self.public_root.resolve() == self.vault_root.resolve():
            raise ValueError("public and vault roots must differ")

    def root(self, visibility: Visibility | str) -> Path:
        v = Visibility(visibility)
        return self.public_root if v == Visibility.public else self.vault_root

    def path(self, visibility: Visibility | str, *parts: str) -> Path:
        p = self.root(visibility).joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def series_path(self, ind) -> Path:
        return self.path(ind.visibility, "series", f"{ind.id}.csv")

    def read_series(self, ind) -> pd.Series | None:
        p = self.root(ind.visibility) / "series" / f"{ind.id}.csv"
        if not p.exists():
            return None
        df = pd.read_csv(p, parse_dates=["date"], float_precision="round_trip")
        return pd.Series(df["value"].astype(float).to_numpy(), index=pd.DatetimeIndex(df["date"]))

    def write_series(self, ind, s: pd.Series) -> Path:
        p = self.series_path(ind)
        df = pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "value": s.to_numpy()})
        # No float_format: pandas writes the shortest repr that round-trips exactly,
        # so a value read back equals the value computed from (idempotent reruns).
        df.to_csv(p, index=False)
        return p
