"""
agents package — Specialist AI agents for manganese exploration analysis.

Agents (in execution order):
  1. DataValidationAgent       — schema, range, logic checks (CRITICAL)
  2. GeologicalAnalysisAgent   — zone stats, prospectivity, anomaly detection
  3. ResourceAssessmentAgent   — resource classification, contained metal
  4. ProductionRiskAgent       — supply gap, risk scoring
  5. ExplorationDecisionAgent  — composite ranking, tier classification
  6. RecommendationAgent       — structured text recommendations
"""

from agents.base_agent import BaseAgent, AgentResult, AgentError, ValidationError
from agents.data_validation_agent import DataValidationAgent
from agents.geological_analysis_agent import GeologicalAnalysisAgent
from agents.resource_assessment_agent import ResourceAssessmentAgent
from agents.production_risk_agent import ProductionRiskAgent
from agents.exploration_decision_agent import ExplorationDecisionAgent
from agents.recommendation_agent import RecommendationAgent

__all__ = [
    "BaseAgent",
    "AgentResult",
    "AgentError",
    "ValidationError",
    "DataValidationAgent",
    "GeologicalAnalysisAgent",
    "ResourceAssessmentAgent",
    "ProductionRiskAgent",
    "ExplorationDecisionAgent",
    "RecommendationAgent",
]
