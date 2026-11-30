"""
decision_engine/config.py
==========================
Stage 5 — Decision Engine configuration.

!! INITIAL EXPERIMENTAL WEIGHTS !!
All weights, sub-weights, normalisation bounds and thresholds in this file
are INITIAL EXPERIMENTAL VALUES chosen for an academic demonstration.
They are NOT scientifically validated, NOT calibrated against real
exploration outcomes, and must be reviewed by qualified geologists before
any real-world use. Every value can be overridden via DecisionConfig.

Scoring structure
-----------------
Two separate scores are produced for every location:

1. geological_prospectivity_score (0–100)
   Pure geological evidence only (prospectivity, zone geology, host rock).
   Production / supply risk NEVER enters this score.

2. strategic_priority_score (0–100)
   Weighted combination of four criteria:
       geological_potential   0.30   (= geological prospectivity / 100)
       resource_quality       0.30
       resource_confidence    0.15
       production_supply_risk 0.25
   This is the score used for ranking and tiering.

Production risk interpretation
------------------------------
The Production Risk Agent's `risk_score` (Stage 3/4) is a BLEND:
    risk_score = 100 × (0.40·gap_score + 0.30·uncertainty/100 + 0.30·stage_risk)
  - gap_score            → SUPPLY SHORTAGE severity (demand > production)
  - uncertainty + stage  → OPERATIONAL / DATA risk
The engine decomposes the score into those two parts (using the agent's
own constants) and treats them differently:
  - Operational/data risk ALWAYS lowers strategic priority.
  - Supply shortage effect is configurable via `supply_shortage_effect`:
      "increase" (default) — a local shortage means new supply from this
                             location has higher strategic value, so a larger
                             shortage RAISES strategic priority.
      "decrease"           — shortage treated as risk (reproduces the Stage 4
                             Exploration Decision Agent behaviour exactly).
      "neutral"            — shortage ignored for priority; reported only.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, asdict

WEIGHTS_STATUS_LABEL = (
    "INITIAL EXPERIMENTAL WEIGHTS — not scientifically validated; "
    "for academic demonstration only; require expert calibration."
)

CRITERIA = (
    "geological_potential",
    "resource_quality",
    "resource_confidence",
    "production_supply_risk",
)

SUPPLY_SHORTAGE_EFFECTS = ("increase", "decrease", "neutral")


def _default_criterion_weights() -> dict:
    return {
        "geological_potential":   0.30,
        "resource_quality":       0.30,
        "resource_confidence":    0.15,
        "production_supply_risk": 0.25,
    }


def _default_geology_subweights() -> dict:
    # Within geological prospectivity (sums to 1).
    return {
        "prospectivity_score":   0.60,   # dataset column, 0–100
        "zone_geological_score": 0.25,   # Geological Analysis Agent zone_ranking
        "rock_mn_potential":     0.15,   # Geological Analysis Agent rock_type_summary rank
    }


def _default_resource_subweights() -> dict:
    return {
        "grade":        0.60,   # manganese_grade_pct
        "contained_mn": 0.40,   # Resource Assessment Agent contained_mn_Mt
    }


def _default_confidence_subweights() -> dict:
    return {
        "certainty":         0.50,   # 1 - resource_uncertainty_pct/100
        "stage_confidence":  0.50,   # Resource Assessment Agent confidence_factor
    }


def _default_bounds() -> dict:
    # FIXED normalisation bounds (not dataset-relative) so a location scores
    # identically regardless of how many other rows are in the run.
    return {
        "prospectivity_score":   (0.0, 100.0),
        "zone_geological_score": (0.0, 100.0),
        # Grade scale: 0 at 10 % Mn, 1 at 46 % Mn (experimental; ~46 % is a
        # commonly cited high-grade ore level). Values are clipped to [0, 1].
        "manganese_grade_pct":   (10.0, 46.0),
        # Contained Mn uses log1p scaling, capped at this value (Mt).
        "contained_mn_cap_Mt":   25.0,
        # Rock potential ranks from GeologicalAnalysisAgent.ROCK_MN_POTENTIAL (1 best … 7 worst).
        "rock_rank":             (1, 7),
    }


@dataclass
class DecisionConfig:
    """All tunable parameters of the Decision Engine (experimental values)."""

    criterion_weights:     dict = field(default_factory=_default_criterion_weights)
    geology_subweights:    dict = field(default_factory=_default_geology_subweights)
    resource_subweights:   dict = field(default_factory=_default_resource_subweights)
    confidence_subweights: dict = field(default_factory=_default_confidence_subweights)
    bounds:                dict = field(default_factory=_default_bounds)

    supply_shortage_effect: str = "increase"

    # Tier thresholds on strategic_priority_score (0–100)
    priority_threshold:  float = 65.0
    promising_threshold: float = 40.0

    # Gating rule: an Inferred resource above this uncertainty cannot be PRIORITY
    gating_max_uncertainty_for_priority: float = 60.0

    # Number of targets that receive an individual recommendation card
    top_n_recommendations: int = 10

    # Sensitivity analysis: relative perturbation applied to each criterion weight
    sensitivity_perturbation: float = 0.20

    scenario_name: str = "baseline"
    weights_status: str = WEIGHTS_STATUS_LABEL

    # ------------------------------------------------------------------
    def validate(self) -> "DecisionConfig":
        """Raise ValueError if the configuration is inconsistent."""
        if set(self.criterion_weights) != set(CRITERIA):
            raise ValueError(
                f"criterion_weights must have exactly the keys {CRITERIA}; "
                f"got {sorted(self.criterion_weights)}"
            )
        for name, group in (
            ("criterion_weights", self.criterion_weights),
            ("geology_subweights", self.geology_subweights),
            ("resource_subweights", self.resource_subweights),
            ("confidence_subweights", self.confidence_subweights),
        ):
            if any((not isinstance(v, (int, float))) or v < 0 for v in group.values()):
                raise ValueError(f"{name} must contain non-negative numbers.")
            total = sum(group.values())
            if abs(total - 1.0) > 1e-6:
                raise ValueError(f"{name} must sum to 1.0 (got {total:.6f}).")
        if self.supply_shortage_effect not in SUPPLY_SHORTAGE_EFFECTS:
            raise ValueError(
                f"supply_shortage_effect must be one of {SUPPLY_SHORTAGE_EFFECTS}."
            )
        if not (0 <= self.promising_threshold < self.priority_threshold <= 100):
            raise ValueError("Require 0 <= promising_threshold < priority_threshold <= 100.")
        lo, hi = self.bounds["manganese_grade_pct"]
        if hi <= lo:
            raise ValueError("manganese_grade_pct bounds must have upper > lower.")
        if self.bounds["contained_mn_cap_Mt"] <= 0:
            raise ValueError("contained_mn_cap_Mt must be positive.")
        if not (0 < self.sensitivity_perturbation < 1):
            raise ValueError("sensitivity_perturbation must be between 0 and 1.")
        if self.top_n_recommendations < 1:
            raise ValueError("top_n_recommendations must be >= 1.")
        return self

    def with_criterion_weights(self, weights: dict) -> "DecisionConfig":
        new = copy.deepcopy(self)
        new.criterion_weights = dict(weights)
        return new.validate()

    def to_dict(self) -> dict:
        d = asdict(self)
        d["bounds"] = {k: list(v) if isinstance(v, tuple) else v for k, v in d["bounds"].items()}
        return d


# ---------------------------------------------------------------------------
# Scenario presets (all experimental)
# ---------------------------------------------------------------------------
SCENARIOS = {
    "baseline": {},
    "geology_focus": {
        "criterion_weights": {
            "geological_potential": 0.45, "resource_quality": 0.25,
            "resource_confidence": 0.10, "production_supply_risk": 0.20,
        },
    },
    "risk_averse": {
        "criterion_weights": {
            "geological_potential": 0.25, "resource_quality": 0.25,
            "resource_confidence": 0.20, "production_supply_risk": 0.30,
        },
        "supply_shortage_effect": "decrease",
    },
    "stage4_equivalent_risk": {
        # Same weights as baseline but treat shortage as risk, like Stage 4.
        "supply_shortage_effect": "decrease",
    },
}


def get_config(scenario: str = "baseline", **overrides) -> DecisionConfig:
    """Build a validated DecisionConfig for a named scenario plus overrides."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}'. Options: {sorted(SCENARIOS)}")
    cfg = DecisionConfig(scenario_name=scenario)
    for key, val in {**SCENARIOS[scenario], **overrides}.items():
        if not hasattr(cfg, key):
            raise ValueError(f"Unknown config field '{key}'.")
        setattr(cfg, key, copy.deepcopy(val))
    return cfg.validate()
