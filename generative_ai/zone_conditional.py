"""
generative_ai/zone_conditional.py
==================================
Stage 2 — Zone-conditional synthetic data generation.

One SDV GaussianCopulaSynthesizer is fitted per geological zone, so each
zone keeps its own Mn-grade distribution (both clusters), its own coordinate
ranges and its own within-zone correlations. A single copula cannot do this:
it links the (arbitrarily ordered) encoded zone to every other column through
one correlation coefficient.

Algorithm
---------
1. Split the training data by `geological_zone` (processed in sorted order).
2. Per zone: drop the constant zone column, build SDV metadata with the
   project's build_sdv_metadata(), fit a GaussianCopula with a Gaussian-KDE
   marginal for manganese_grade_pct and enforce_min_max_values=False.
3. Allocate the requested rows to zones with the largest-remainder method,
   preserving the original zone proportions (exact counts for 500 rows).
4. Per zone: sample in batches and REJECT rows with any numeric value outside
   the zone's observed [min, max] (no clamping, so no boundary spikes). If the
   quota is not met within `max_rounds`, raise QuotaNotMetError — values are
   never silently clipped.
5. Re-attach the zone, concatenate, shuffle with a numpy Generator seeded by
   `random_seed` (+ sample-call counter), and restore the column order.

Reproducibility: RDT seeds transformers from a SHA-256 hash of each column,
SDV seeds the first sample() after fit() with a fixed constant, zones are
processed in sorted order and the shuffle is seeded. Like SDV synthesizers,
a second sample() call continues the random stream; reset_sampling() restores
the first-sample behaviour.

DISCLAIMER: output is SYNTHETIC data derived from a SIMULATED seed dataset.
"""

from __future__ import annotations

import logging
import math
import pathlib
from typing import Callable, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ZONE_COL = "geological_zone"
DEFAULT_NUMERICAL_DISTRIBUTIONS = {"manganese_grade_pct": "gaussian_kde"}


class QuotaNotMetError(RuntimeError):
    """Rejection sampling could not fill a zone's quota within max_rounds."""


def allocate_quotas(counts: dict, n_rows: int) -> dict:
    """
    Largest-remainder allocation of n_rows to zones in proportion to counts.
    Ties are broken by zone name, so the result is deterministic.
    """
    if n_rows < 0:
        raise ValueError("n_rows must be non-negative.")
    total = sum(counts.values())
    if total <= 0:
        raise ValueError("counts must contain at least one positive value.")
    raw = {z: n_rows * c / total for z, c in counts.items()}
    quotas = {z: int(math.floor(v)) for z, v in raw.items()}
    remainder = n_rows - sum(quotas.values())
    for z in sorted(raw, key=lambda k: (-(raw[k] - quotas[k]), k))[:remainder]:
        quotas[z] += 1
    return {z: quotas[z] for z in sorted(quotas)}


class ZoneConditionalSynthesizer:
    """Per-zone GaussianCopula synthesizer with exact zone quotas and range-rejection sampling."""

    def __init__(
        self,
        metadata_builder: Callable[[pd.DataFrame], object],
        random_seed: int = 42,
        numerical_distributions: Optional[dict] = None,
        oversample_factor: float = 1.5,
        max_rounds: int = 20,
    ):
        if oversample_factor < 1.0:
            raise ValueError("oversample_factor must be >= 1.0.")
        self.metadata_builder = metadata_builder
        self.random_seed = random_seed
        self.numerical_distributions = dict(numerical_distributions or DEFAULT_NUMERICAL_DISTRIBUTIONS)
        self.oversample_factor = oversample_factor
        self.max_rounds = max_rounds
        self.models_: dict = {}
        self.zone_counts_: dict = {}
        self.zone_ranges_: dict = {}
        self.columns_: list = []
        self.last_sampling_stats_: dict = {}
        self._sample_calls = 0
        self._fitted = False

    # ------------------------------------------------------------------
    def fit(self, train_df: pd.DataFrame) -> "ZoneConditionalSynthesizer":
        from sdv.single_table import GaussianCopulaSynthesizer

        if ZONE_COL not in train_df.columns:
            raise ValueError(f"Training data must contain '{ZONE_COL}'.")
        self.columns_ = list(train_df.columns)
        self.models_, self.zone_counts_, self.zone_ranges_ = {}, {}, {}

        for zone in sorted(train_df[ZONE_COL].astype(str).unique()):
            sub = train_df[train_df[ZONE_COL].astype(str) == zone].drop(columns=[ZONE_COL]).reset_index(drop=True)
            metadata = self.metadata_builder(sub)
            dists = {c: d for c, d in self.numerical_distributions.items() if c in sub.columns}
            model = GaussianCopulaSynthesizer(
                metadata,
                enforce_min_max_values=False,      # range handled by rejection, not clamping
                enforce_rounding=True,
                numerical_distributions=dists,
            )
            model.fit(sub)
            numeric = sub.select_dtypes(include="number").columns
            self.models_[zone] = model
            self.zone_counts_[zone] = int(len(sub))
            self.zone_ranges_[zone] = {c: (float(sub[c].min()), float(sub[c].max())) for c in numeric}
            logger.info("Zone '%s': fitted GaussianCopula on %d rows.", zone, len(sub))

        self._sample_calls = 0
        self._fitted = True
        return self

    # ------------------------------------------------------------------
    def _in_range_mask(self, zone: str, batch: pd.DataFrame) -> pd.Series:
        mask = pd.Series(True, index=batch.index)
        for col, (lo, hi) in self.zone_ranges_[zone].items():
            values = pd.to_numeric(batch[col], errors="coerce")
            mask &= values.between(lo, hi)
        return mask

    def _sample_zone(self, zone: str, n: int) -> pd.DataFrame:
        model = self.models_[zone]
        accepted, n_accepted, n_drawn = [], 0, 0
        for _ in range(self.max_rounds):
            need = n - n_accepted
            batch = model.sample(num_rows=max(int(math.ceil(need * self.oversample_factor)), need))
            n_drawn += len(batch)
            ok = batch[self._in_range_mask(zone, batch)]
            accepted.append(ok)
            n_accepted += len(ok)
            if n_accepted >= n:
                break
        if n_accepted < n:
            raise QuotaNotMetError(
                f"Zone '{zone}': only {n_accepted}/{n} in-range rows after {self.max_rounds} rounds."
            )
        self.last_sampling_stats_[zone] = {
            "quota": n, "drawn": n_drawn, "accepted": n_accepted,
            "acceptance_rate": round(n_accepted / n_drawn, 4) if n_drawn else None,
        }
        out = pd.concat(accepted, ignore_index=True).head(n)
        out[ZONE_COL] = zone
        return out

    def sample(self, num_rows: int) -> pd.DataFrame:
        if not self._fitted:
            raise RuntimeError("Call fit() before sample().")
        quotas = allocate_quotas(self.zone_counts_, num_rows)
        self.last_sampling_stats_ = {}
        parts = [self._sample_zone(z, q) for z, q in quotas.items() if q > 0]
        df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=self.columns_)
        rng = np.random.default_rng(self.random_seed + self._sample_calls)
        self._sample_calls += 1
        df = df.iloc[rng.permutation(len(df))].reset_index(drop=True)
        return df[self.columns_]

    def reset_sampling(self) -> None:
        for model in self.models_.values():
            model.reset_sampling()
        self._sample_calls = 0

    # ------------------------------------------------------------------
    def save(self, filepath) -> None:
        """Serialise with cloudpickle (an SDV dependency). Load only files you created."""
        import cloudpickle
        with open(filepath, "wb") as f:
            cloudpickle.dump(self, f)

    @classmethod
    def load(cls, filepath) -> "ZoneConditionalSynthesizer":
        import cloudpickle
        path = pathlib.Path(filepath)
        with open(path, "rb") as f:
            obj = cloudpickle.load(f)
        if not isinstance(obj, cls):
            raise TypeError(f"{path} does not contain a {cls.__name__}.")
        return obj


# ===========================================================================
# zone_hierarchical: per-zone GaussianCopula on pooled, data-driven transforms
# ===========================================================================
GRADE_COL = "manganese_grade_pct"
ROCK_COL = "rock_type"


def detect_grade_clusters(values, min_gap: float = 2.0, min_gap_ratio: float = 5.0) -> Optional[dict]:
    """
    Data-driven split of a bimodal column at its largest gap.
    Returns None unless the largest gap is >= min_gap AND >= min_gap_ratio x the
    second-largest gap (i.e. a clear, isolated gap). Pooled cluster centres
    (means over all rows) are returned with the split.
    """
    v = np.sort(np.asarray(pd.Series(values).dropna(), dtype=float))
    if len(v) < 4:
        return None
    gaps = np.diff(v)
    i = int(gaps.argmax())
    largest = float(gaps[i])
    second = float(np.partition(gaps, -2)[-2]) if len(gaps) > 1 else 0.0
    if largest < min_gap or (second > 0 and largest < min_gap_ratio * second):
        return None
    split = float((v[i] + v[i + 1]) / 2)
    return {
        "split": split, "low_max": float(v[i]), "high_min": float(v[i + 1]),
        "gap": largest, "next_gap": second,
        "centres": {"low": float(v[v <= split].mean()), "high": float(v[v > split].mean())},
    }


def select_rock_effect_columns(df: pd.DataFrame, group_col: str, candidates: list,
                               p_max: float = 0.01, eta2_min: float = 0.05) -> list:
    """Columns whose distribution depends on group_col (Kruskal p < p_max AND eta^2 >= eta2_min)."""
    from scipy import stats

    selected = []
    for c in candidates:
        groups = [g[c].values for _, g in df.groupby(group_col) if len(g) > 0]
        if len(groups) < 2:
            continue
        p = stats.kruskal(*groups).pvalue
        total = ((df[c] - df[c].mean()) ** 2).sum()
        eta2 = 1 - ((df[c] - df.groupby(group_col)[c].transform("mean")) ** 2).sum() / total if total > 0 else 0.0
        if p < p_max and eta2 >= eta2_min:
            selected.append(c)
    return selected


def pooled_group_means(df: pd.DataFrame, group_col: str, col: str) -> dict:
    """
    Empirical-Bayes (partially pooled) group means of `col`, estimated on ALL rows
    (across zones): mean_g = grand + w_g (raw_g - grand), w_g = tau^2 / (tau^2 + sigma^2 / n_g).
    Small groups are shrunk toward the grand mean instead of being estimated alone.
    """
    grand = float(df[col].mean())
    g = df.groupby(group_col)[col]
    raw, n, var = g.mean(), g.size(), g.var().fillna(0.0)
    sigma2 = float(var.mean())
    tau2 = max(float(raw.var()) - float((sigma2 / n).mean()), 1e-9) if len(raw) > 1 else 1e-9
    w = tau2 / (tau2 + sigma2 / n)
    return {str(k): float(grand + w[k] * (raw[k] - grand)) for k in raw.index}


def select_scaled_columns(df: pd.DataFrame, group_col: str, candidates: list, p_max: float = 0.01) -> list:
    """Columns whose spread differs between groups (Brown–Forsythe / Levene, median-centred, p < p_max)."""
    from scipy import stats

    selected = []
    for c in candidates:
        groups = [g[c].values for _, g in df.groupby(group_col) if len(g) > 1]
        if len(groups) >= 2 and stats.levene(*groups, center="median").pvalue < p_max:
            selected.append(c)
    return selected


def _decimals(series: pd.Series, cap: int = 6) -> int:
    s = series.dropna().astype(float)
    for d in range(cap + 1):
        if np.allclose(s, s.round(d), atol=10 ** (-cap - 1), rtol=0):
            return d
    return cap


class ZoneHierarchicalSynthesizer(ZoneConditionalSynthesizer):
    """
    Two-level model:
      Level 1 (pooled across all zones): data-driven grade clusters (largest-gap
        split, pooled cluster centres) and partially pooled rock-type means for
        columns that depend on rock type.
      Level 2 (per zone): GaussianCopula on transformed columns —
        grade -> grade_cluster (categorical) + grade_offset (= grade - pooled centre),
        adjusted columns -> residuals: minus pooled rock mean (rock rule), divided by
        pooled rock SD (spread rule, C3), minus pooled cluster mean (cluster rule, C2).
    Sampling draws exact per-zone cluster quotas (C1: rows of each cluster are kept
    from unconditional draws, i.e. exact conditional sampling), inverts the transforms
    and rejects rows outside each zone's observed ranges (and each zone's observed
    range within each grade cluster). Each part falls back when its data test fails.
    """

    CLUSTER_COL = "grade_cluster"
    OFFSET_COL = "grade_offset"
    RESID_SUFFIX = "__resid"

    def __init__(self, metadata_builder: Callable[[pd.DataFrame], object], random_seed: int = 42,
                 min_gap: float = 2.0, min_gap_ratio: float = 5.0,
                 rock_p_max: float = 0.01, rock_eta2_min: float = 0.05,
                 oversample_factor: float = 1.5, max_rounds: int = 20):
        self.base_metadata_builder = metadata_builder
        super().__init__(metadata_builder=self._metadata_builder, random_seed=random_seed,
                         numerical_distributions={}, oversample_factor=oversample_factor,
                         max_rounds=max_rounds)
        self.min_gap, self.min_gap_ratio = min_gap, min_gap_ratio
        self.rock_p_max, self.rock_eta2_min = rock_p_max, rock_eta2_min
        self.original_columns_: list = []
        self.grade_clusters_: Optional[dict] = None
        self.rock_effect_columns_: list = []
        self.rock_means_: dict = {}
        self.decimals_: dict = {}
        self.orig_zone_ranges_: dict = {}
        self.zone_cluster_ranges_: dict = {}
        self.rock_sds_: dict = {}                 # C3: column -> {rock: pooled SD}
        self.cluster_effect_columns_: list = []   # C2
        self.cluster_means_: dict = {}            # C2: column -> {cluster: pooled mean}
        self.zone_cluster_counts_: dict = {}      # C1: zone -> {cluster: training count}

    def _adjusted_columns(self) -> list:
        cols = set(self.rock_effect_columns_) | set(self.cluster_effect_columns_)
        return [c for c in self.original_columns_ if c in cols]

    def _metadata_builder(self, df: pd.DataFrame):
        metadata = self.base_metadata_builder(df)
        if self.CLUSTER_COL in df.columns:
            metadata.update_column(column_name=self.CLUSTER_COL, sdtype="categorical")
        return metadata

    # ── transforms ─────────────────────────────────────────────────────
    def _forward(self, df: pd.DataFrame) -> pd.DataFrame:
        t = df.copy()
        cl = None
        if self.grade_clusters_:
            cl = np.where(df[GRADE_COL] > self.grade_clusters_["split"], "high", "low")
            centres = pd.Series(cl).map(self.grade_clusters_["centres"]).values
            t.insert(t.columns.get_loc(GRADE_COL), self.OFFSET_COL, df[GRADE_COL].values - centres)
            t = t.drop(columns=[GRADE_COL])
            t[self.CLUSTER_COL] = cl
        rocks = df[ROCK_COL].astype(str) if ROCK_COL in df.columns else None
        for c in self._adjusted_columns():
            v = df[c].values.astype(float)
            if c in self.rock_means_:
                v = v - rocks.map(self.rock_means_[c]).values
            if c in self.rock_sds_:
                v = v / rocks.map(self.rock_sds_[c]).values
            if c in self.cluster_means_:
                v = v - pd.Series(cl).map(self.cluster_means_[c]).values
            t.insert(t.columns.get_loc(c), c + self.RESID_SUFFIX, v)
            t = t.drop(columns=[c])
        return t

    def _inverse(self, t: pd.DataFrame) -> pd.DataFrame:
        df = t.copy()
        if self.grade_clusters_:
            centres = df[self.CLUSTER_COL].astype(str).map(self.grade_clusters_["centres"]).values
            grade = (pd.to_numeric(df[self.OFFSET_COL]).values + centres).round(self.decimals_[GRADE_COL])
            df.insert(df.columns.get_loc(self.OFFSET_COL), GRADE_COL, grade)
            df = df.drop(columns=[self.OFFSET_COL])
        rocks = df[ROCK_COL].astype(str) if ROCK_COL in df.columns else None
        for c in self._adjusted_columns():
            col = c + self.RESID_SUFFIX
            v = pd.to_numeric(df[col]).values.astype(float)
            if c in self.cluster_means_:
                v = v + df[self.CLUSTER_COL].astype(str).map(self.cluster_means_[c]).values
            if c in self.rock_sds_:
                v = v * rocks.map(self.rock_sds_[c]).values
            if c in self.rock_means_:
                v = v + rocks.map(self.rock_means_[c]).values
            df.insert(df.columns.get_loc(col), c, v.round(self.decimals_[c]))
            df = df.drop(columns=[col])
        return df

    # ── fit / sample ───────────────────────────────────────────────────
    def fit(self, train_df: pd.DataFrame) -> "ZoneHierarchicalSynthesizer":
        self.original_columns_ = list(train_df.columns)
        self.grade_clusters_ = detect_grade_clusters(train_df[GRADE_COL], self.min_gap, self.min_gap_ratio)
        if self.grade_clusters_ is None:          # fallback: model grade directly with a KDE
            self.numerical_distributions = dict(DEFAULT_NUMERICAL_DISTRIBUTIONS)
        candidates = [c for c in train_df.select_dtypes(include="number").columns if c != GRADE_COL]
        self.rock_effect_columns_ = (select_rock_effect_columns(train_df, ROCK_COL, candidates,
                                                                self.rock_p_max, self.rock_eta2_min)
                                     if ROCK_COL in train_df.columns else [])
        self.rock_means_ = {c: pooled_group_means(train_df, ROCK_COL, c) for c in self.rock_effect_columns_}
        # C3: rock-specific spread for rock-effect columns whose SD differs by rock (Levene rule)
        self.rock_sds_ = {
            c: {str(k): float(v) for k, v in train_df.groupby(ROCK_COL)[c].std().items()}
            for c in select_scaled_columns(train_df, ROCK_COL, self.rock_effect_columns_, self.rock_p_max)
        }
        # C2 / C1: pooled cluster effects (after rock adjustment) and per-zone cluster counts
        self.cluster_effect_columns_, self.cluster_means_, self.zone_cluster_counts_ = [], {}, {}
        if self.grade_clusters_:
            cl = pd.Series(np.where(train_df[GRADE_COL] > self.grade_clusters_["split"], "high", "low"),
                           index=train_df.index)
            self.cluster_effect_columns_ = select_rock_effect_columns(
                train_df.assign(**{self.CLUSTER_COL: cl}), self.CLUSTER_COL, candidates,
                self.rock_p_max, self.rock_eta2_min)
            rocks = train_df[ROCK_COL].astype(str) if ROCK_COL in train_df.columns else None
            for c in self.cluster_effect_columns_:
                v = train_df[c].astype(float)
                if c in self.rock_means_:
                    v = v - rocks.map(self.rock_means_[c])
                if c in self.rock_sds_:
                    v = v / rocks.map(self.rock_sds_[c])
                self.cluster_means_[c] = pooled_group_means(pd.DataFrame({"g": cl, "v": v}), "g", "v")
            self.zone_cluster_counts_ = {
                str(z): {str(k): int(n) for k, n in g.value_counts().items()}
                for z, g in cl.groupby(train_df[ZONE_COL])
            }
        self.decimals_ = {c: _decimals(train_df[c]) for c in [GRADE_COL, *self.rock_effect_columns_,
                                                               *self.cluster_effect_columns_]}
        numeric = train_df.select_dtypes(include="number").columns
        self.orig_zone_ranges_, self.zone_cluster_ranges_ = {}, {}
        for zone, sub in train_df.groupby(ZONE_COL):
            zone = str(zone)
            self.orig_zone_ranges_[zone] = {c: (float(sub[c].min()), float(sub[c].max())) for c in numeric}
            if self.grade_clusters_:
                low = sub[GRADE_COL] <= self.grade_clusters_["split"]
                self.zone_cluster_ranges_[zone] = {
                    name: (float(sub.loc[m, GRADE_COL].min()), float(sub.loc[m, GRADE_COL].max()))
                    for name, m in (("low", low), ("high", ~low)) if m.any()
                }
        logger.info("zone_hierarchical: clusters=%s | rock-effect=%s | rock-scaled=%s | cluster-effect=%s",
                    None if not self.grade_clusters_ else round(self.grade_clusters_["split"], 3),
                    self.rock_effect_columns_, list(self.rock_sds_), self.cluster_effect_columns_)
        # Transformed columns (grade offset, rock residuals) are approximately bell-shaped.
        # SDV's default Beta marginal is fitted by MLE with free loc/scale and can collapse
        # to a point mass on such data (observed: Chindwara magnetic residual, scale 1.6e-27).
        # The normal marginal has a closed-form fit; range limits are enforced by rejection.
        if self.grade_clusters_:
            self.numerical_distributions[self.OFFSET_COL] = "norm"
        for c in self._adjusted_columns():
            self.numerical_distributions[c + self.RESID_SUFFIX] = "norm"
        super().fit(self._forward(train_df))
        self._check_degenerate_marginals()
        return self

    def _check_degenerate_marginals(self, min_rel_scale: float = 1e-6) -> None:
        """Raise if any fitted marginal has collapsed (scale ~ 0) — never fail silently."""
        problems = []
        for zone, model in self.models_.items():
            for col, info in model.get_learned_distributions().items():
                scale = info.get("learned_parameters", {}).get("scale")
                lo, hi = self.zone_ranges_[zone].get(col, (0.0, 1.0))
                if scale is not None and scale <= min_rel_scale * max(hi - lo, 1e-12):
                    problems.append(f"{zone}.{col} ({info.get('distribution')}, scale={scale:.3g})")
        if problems:
            raise RuntimeError("Degenerate fitted marginals: " + "; ".join(problems))

    def _in_range_mask(self, zone: str, batch: pd.DataFrame) -> pd.Series:
        inv = self._inverse(batch)
        mask = pd.Series(True, index=batch.index)
        for col, (lo, hi) in self.orig_zone_ranges_[zone].items():
            mask &= pd.to_numeric(inv[col], errors="coerce").between(lo, hi)
        if self.grade_clusters_:
            ranges = self.zone_cluster_ranges_[zone]
            cl = batch[self.CLUSTER_COL].astype(str)
            lo = cl.map(lambda k: ranges.get(k, (np.inf, -np.inf))[0]).astype(float)
            hi = cl.map(lambda k: ranges.get(k, (np.inf, -np.inf))[1]).astype(float)
            mask &= inv[GRADE_COL].between(lo, hi)
        return mask

    def _sample_zone(self, zone: str, n: int) -> pd.DataFrame:
        """C1: exact per-zone cluster quotas via exact conditional (cluster-filtered) sampling."""
        if not self.grade_clusters_:
            return super()._sample_zone(zone, n)
        model = self.models_[zone]
        counts = self.zone_cluster_counts_[zone]
        total = sum(counts.values())
        parts, per_cluster, drawn_all, kept_all = [], {}, 0, 0
        for k, q in allocate_quotas(counts, n).items():
            if q == 0:
                continue
            share = counts[k] / total
            accepted, got, drawn = [], 0, 0
            for _ in range(self.max_rounds):
                need = q - got
                batch = model.sample(num_rows=max(int(math.ceil(need * self.oversample_factor / max(share, 0.05))), need))
                drawn += len(batch)
                ok = batch[(batch[self.CLUSTER_COL].astype(str) == k) & self._in_range_mask(zone, batch)]
                accepted.append(ok)
                got += len(ok)
                if got >= q:
                    break
            if got < q:
                raise QuotaNotMetError(
                    f"Zone '{zone}', cluster '{k}': only {got}/{q} rows after {self.max_rounds} rounds.")
            parts.append(pd.concat(accepted, ignore_index=True).head(q))
            per_cluster[k] = {"quota": q, "drawn": drawn, "accepted": got}
            drawn_all, kept_all = drawn_all + drawn, kept_all + got
        self.last_sampling_stats_[zone] = {
            "quota": n, "drawn": drawn_all, "accepted": kept_all,
            "acceptance_rate": round(kept_all / drawn_all, 4) if drawn_all else None,
            "clusters": per_cluster,
        }
        out = pd.concat(parts, ignore_index=True)
        out[ZONE_COL] = zone
        return out

    def sample(self, num_rows: int) -> pd.DataFrame:
        transformed = super().sample(num_rows)
        return self._inverse(transformed)[self.original_columns_]

    def describe(self) -> dict:
        """JSON-serialisable summary of the pooled level-1 estimates."""
        r3 = lambda m: {k: round(v, 3) for k, v in m.items()}
        return {
            "grade_clusters": self.grade_clusters_,
            "rock_effect_columns": self.rock_effect_columns_,
            "rock_means": {c: r3(m) for c, m in self.rock_means_.items()},
            "rock_scaled_columns": list(self.rock_sds_),
            "rock_sds": {c: r3(m) for c, m in self.rock_sds_.items()},
            "cluster_effect_columns": self.cluster_effect_columns_,
            "cluster_means": {c: r3(m) for c, m in self.cluster_means_.items()},
            "zone_cluster_counts": self.zone_cluster_counts_,
        }
