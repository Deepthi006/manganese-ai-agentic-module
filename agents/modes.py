"""
agents/modes.py
================
Explicit data/execution modes shared by the agents, orchestrator and dashboard.

  SIMULATED      Stage 1 simulated tabular dataset (data_source == "SIMULATED")
  SYNTHETIC      Stage 2 generated tabular dataset (data_source == "SYNTHETIC")
  REAL_BHARVELI  Real team targets (incoming_team_data/.../prospectivity_targets.geojson)

SIMULATED and SYNTHETIC share the original tabular code path of every agent.
REAL_BHARVELI uses the additive `_run_real()` method of every agent.
Modes are never mixed inside one run.
"""

SIMULATED = "SIMULATED"
SYNTHETIC = "SYNTHETIC"
REAL_BHARVELI = "REAL_BHARVELI"
TABULAR_MODES = (SIMULATED, SYNTHETIC)
ALL_MODES = (SIMULATED, SYNTHETIC, REAL_BHARVELI)

MODE_LABELS = {
    SIMULATED: "SIMULATED DATA",
    SYNTHETIC: "SYNTHETIC (GENERATED) DATA",
    REAL_BHARVELI: "REAL BHARVELI DATA",
}


def get_mode(inputs: dict) -> str:
    """Mode of an agent input dict. Absent key -> SIMULATED (backward compatible)."""
    mode = str(inputs.get("data_mode") or SIMULATED).upper()
    if mode not in ALL_MODES:
        raise ValueError(f"Unknown data_mode {mode!r}; expected one of {ALL_MODES}.")
    return mode


def mode_from_dataframe(df) -> str:
    """Infer SIMULATED / SYNTHETIC from the data_source column (defaults to SIMULATED)."""
    try:
        vals = {str(v).upper() for v in df["data_source"].dropna().unique()}
    except Exception:
        return SIMULATED
    if vals == {SYNTHETIC}:
        return SYNTHETIC
    return SIMULATED
