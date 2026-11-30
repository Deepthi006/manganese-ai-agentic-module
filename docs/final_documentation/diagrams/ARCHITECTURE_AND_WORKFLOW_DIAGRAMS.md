# Architecture and Agent Workflow Diagrams

Mermaid diagrams (render on GitHub, VS Code, Obsidian, or https://mermaid.live). They describe the code as
implemented on 30 November 2026.

## 1. Final system architecture

```mermaid
flowchart TB
  subgraph DATA["Data layer (three separate modes)"]
    R[("REAL_BHARVELI<br/>incoming_team_data/…/prospectivity_targets.geojson<br/>15 targets · read-only")]
    S[("SIMULATED<br/>data/simulated · 500 rows · Stage 1")]
    Y[("SYNTHETIC<br/>data/synthetic · 500 rows · Stage 2")]
  end
  subgraph GEN["Generative AI (Stage 2)"]
    GC["zone_hierarchical GaussianCopula<br/>generative_ai/zone_conditional.py"]
    QV["Quality evaluation + independent validation<br/>quality_evaluation.py · validation_report.py"]
  end
  S --> GC --> Y --> QV
  R --> AD["Bharveli adapter<br/>integration/bharveli_adapter.py<br/>validation · provenance (SHA-256)"]
  subgraph AG["Agentic AI (Stage 3–5)"]
    O["Orchestrator<br/>engine/orchestrator.py<br/>modes · dependencies · retries · audit log"]
    A6["Six specialist agents<br/>agents/*.py<br/>_run() simulated · _run_real() real"]
    DE["Decision Engines<br/>Stage 5 (simulated) · real_mode.py (real)"]
  end
  AD --> O
  S --> O
  Y --> O
  O <--> A6
  O --> DE
  DE --> HR[("Human Review<br/>SQLite · append-only<br/>drilling_authorised = 0 enforced")]
  DE --> OUT[("Reports<br/>outputs/reports · outputs/decision_engine<br/>outputs/real_bharveli")]
  subgraph UI["Streamlit dashboard (app.py · dashboard/)"]
    P1["16 pages: Overview · Bharveli Map · Ranking · Target Analysis · Control Centre ·<br/>Execution Trace · Decision Engine · Generative AI · Synthetic Quality · Resource ·<br/>Production Risk · Geological · Dataset · Human Review · Provenance · Reports"]
  end
  OUT --> UI
  HR <--> UI
  QV --> UI
```

## 2. Agent workflow (REAL_BHARVELI mode)

```mermaid
flowchart LR
  IN["Adapter output<br/>15 validated targets + provenance"] --> V
  V["1 · Data Validation Agent<br/>(critical — halts on failure)<br/>quality 90/100 · SUCCESS"]
  V --> G["2 · Geological Analysis<br/>SHAP + sub-scores → explanations<br/>SUCCESS"]
  V --> RS["3 · Resource Assessment<br/>grade/tonnage UNAVAILABLE<br/>PARTIAL"]
  V --> P["4 · Production Risk<br/>target level N/A · official supply context<br/>PARTIAL"]
  G --> D["5 · Exploration Decision<br/>weighted supported evidence<br/>SUCCESS"]
  RS --> D
  P --> D
  D --> REC["6 · Recommendation & Explanation<br/>evidence-based cards<br/>SUCCESS"]
  REC --> E["Real Decision Engine<br/>Monte-Carlo rank stability · sensitivity · gating"]
  E --> H["Human Review (mandatory)<br/>approve / reject / further investigation"]
  style RS fill:#5a4a12,color:#fff
  style P fill:#5a4a12,color:#fff
```

Agents 2–4 run in parallel threads. Agent 5 fails explicitly (no fabricated ranking) if the Geological Analysis
output is missing; Agent 6 fails explicitly if Agent 5's ranking is missing.

## 3. One orchestrated run (sequence)

```mermaid
sequenceDiagram
  participant U as User / Dashboard
  participant O as Orchestrator
  participant AD as Bharveli adapter
  participant A1 as Agent 1
  participant A234 as Agents 2·3·4 (parallel)
  participant A5 as Agent 5
  participant A6 as Agent 6
  participant DE as Real Decision Engine
  participant HR as Human Review DB
  U->>O: run(mode=REAL_BHARVELI)
  O->>AD: load_bharveli()
  AD-->>O: targets + issues + provenance (SHA-256)
  O->>A1: inputs (data_mode=REAL_BHARVELI)
  A1-->>O: validated_targets, quality score
  O->>A234: inputs + validated_target_ids
  A234-->>O: geology / resource / risk outputs (+ status, warnings)
  O->>A5: all upstream outputs
  A5-->>O: ranked_targets (composite + contributions)
  O->>A6: all outputs
  A6-->>O: recommendations (PENDING_HUMAN_REVIEW)
  O-->>U: pipeline_result (+ audit log, dependencies, attempts)
  U->>DE: RealDecisionEngine(pipeline_result).run()
  DE-->>U: ranking + Monte-Carlo + sensitivity + gating
  U->>HR: reviewer decision + comment (drilling_authorised always 0)
```

## 4. Data-mode separation

```mermaid
flowchart LR
  subgraph REAL["REAL BHARVELI DATA (teal)"]
    r1[team targets] --> r2[six agents · _run_real] --> r3[real Decision Engine]
  end
  subgraph SIM["SIMULATED DATA (amber)"]
    s1[simulated CSV] --> s2[six agents · _run] --> s3[Stage 5 Decision Engine]
  end
  subgraph SYN["SYNTHETIC DATA (blue)"]
    y1[GaussianCopula] --> y2[validation report]
    y1 -. optional upload .-> s2
  end
  r3 -. never mixed .- s3
```
