"""
Saleha Cognitive: Jarvis Perception & Relational Reasoning Bridge.

Connects Saleha to experimental cognitive reasoning modules:
- IntuitivePhysicsEngine (Support, containment, gravity, and mental simulation)
- TheoryOfMindModule (Agent belief tracking, knowledge state, and Sally-Anne false belief test)
- StructureMappingEngine (Gentner relational structure mapping and domain analogy scoring)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from saleha.experimental.jarvis.jarvis_common_sense import (
    IntuitivePhysicsEngine,
    PhysicalObject,
    TheoryOfMindModule,
)
from saleha.experimental.jarvis.jarvis_transfer_learning import (
    StructureMappingEngine,
)


@dataclass
class PhysicsSimulationReport:
    """Outcome of naive physics mental simulation on a physical scene."""
    object_count: int
    unsupported_objects: List[str]
    spilling_containers: List[str]
    simulation_log: List[str]
    is_stable: bool


@dataclass
class BeliefAnalysisReport:
    """Outcome of Theory-of-Mind belief evaluation for an observed agent."""
    agent_name: str
    known_facts: List[str]
    beliefs: List[str]
    reality_anchor: str
    has_false_belief: bool
    diagnostic: str


@dataclass
class StructuralAnalogyReport:
    """Outcome of Gentner relational structure alignment between two domains."""
    source_domain: str
    target_domain: str
    alignment_score: float
    common_relations: List[str]
    is_analogous: bool


@dataclass
class JarvisPerceptionReport:
    """Unified cognitive perception and reasoning report across physical and mental domains."""
    physics: Optional[PhysicsSimulationReport] = None
    theory_of_mind: Optional[BeliefAnalysisReport] = None
    analogy: Optional[StructuralAnalogyReport] = None
    summary: str = ""


class JarvisPerceptionEngine:
    """
    Cognitive perception coordinator binding naive physics, Theory of Mind,
    and relational structure mapping into an active agent perception loop.
    """

    def __init__(self) -> None:
        self.physics_engine = IntuitivePhysicsEngine()
        self.tom_module = TheoryOfMindModule()
        self.structure_engine = StructureMappingEngine()

    def simulate_physics(
        self,
        objects_spec: List[Dict[str, Any]],
        actions: Optional[List[Tuple[str, str]]] = None,
    ) -> PhysicsSimulationReport:
        """
        Populate objects and mentally simulate physical actions (e.g. remove_support).
        """
        engine = IntuitivePhysicsEngine()
        for item in objects_spec:
            obj = PhysicalObject(
                name=item["name"],
                supported_by=item.get("supported_by"),
                contains=item.get("contains", []),
                inside=item.get("inside"),
                is_fragile=item.get("is_fragile", False),
                is_liquid=item.get("is_liquid", False),
            )
            engine.add_object(obj)

        simulation_log: List[str] = []
        if actions:
            for action, target in actions:
                outcome = engine.simulate(action, target)
                simulation_log.append(f"Simulate [{action} -> {target}]: {outcome}")

        unsupported = [
            name for name in engine.objects if engine.will_fall(name)
        ]
        spilling = [
            name for name in engine.objects if engine.will_spill(name)
        ]
        is_stable = len(unsupported) == 0 and len(spilling) == 0

        return PhysicsSimulationReport(
            object_count=len(engine.objects),
            unsupported_objects=unsupported,
            spilling_containers=spilling,
            simulation_log=simulation_log,
            is_stable=is_stable,
        )

    def evaluate_beliefs(
        self,
        agent_name: str,
        knowledge: List[str],
        beliefs: List[str],
        reality: str,
    ) -> BeliefAnalysisReport:
        """
        Runs Sally-Anne test to evaluate whether an agent holds false beliefs
        diverging from objective environment state.
        """
        tom = TheoryOfMindModule()
        tom.register_agent(agent_name)
        if agent_name in tom.agents:
            tom.agents[agent_name].knowledge.update(knowledge)
            tom.agents[agent_name].beliefs.update(beliefs)

        has_false = any(tom.false_belief_check(agent_name, b, reality) for b in beliefs)
        if has_false:
            diagnostic = f"Agent '{agent_name}' holds beliefs incompatible with reality '{reality}'."
        else:
            diagnostic = f"Agent '{agent_name}' beliefs align with reality."

        return BeliefAnalysisReport(
            agent_name=agent_name,
            known_facts=sorted(list(knowledge)),
            beliefs=sorted(list(beliefs)),
            reality_anchor=reality,
            has_false_belief=has_false,
            diagnostic=diagnostic,
        )

    def align_analogy(
        self,
        source_domain: str,
        source_relations: List[Tuple[str, str, str]],
        target_domain: str,
        target_relations: List[Tuple[str, str, str]],
        threshold: float = 0.5,
    ) -> StructuralAnalogyReport:
        """
        Computes Gentner relational structure alignment score between two domain schemas.
        """
        sme = StructureMappingEngine()
        src_schema = sme.extract_schema(source_domain, source_relations)
        tgt_schema = sme.extract_schema(target_domain, target_relations)

        score = sme.structural_match(source_domain, target_domain)
        src_rel_names = {r for _, r, _ in src_schema.relations}
        tgt_rel_names = {r for _, r, _ in tgt_schema.relations}
        common = sorted(list(src_rel_names & tgt_rel_names))

        return StructuralAnalogyReport(
            source_domain=source_domain,
            target_domain=target_domain,
            alignment_score=score,
            common_relations=common,
            is_analogous=score >= threshold,
        )

    def perceive_scene(self, scene_spec: Dict[str, Any]) -> JarvisPerceptionReport:
        """
        Executes unified multimodal perception across physics, theory-of-mind, and analogy.
        """
        physics_report: Optional[PhysicsSimulationReport] = None
        tom_report: Optional[BeliefAnalysisReport] = None
        analogy_report: Optional[StructuralAnalogyReport] = None
        summaries: List[str] = []

        if "physics" in scene_spec:
            p_data = scene_spec["physics"]
            physics_report = self.simulate_physics(
                objects_spec=p_data.get("objects", []),
                actions=p_data.get("actions"),
            )
            summaries.append(
                f"Physics: {physics_report.object_count} objects, "
                f"stable={physics_report.is_stable}, "
                f"unsupported={physics_report.unsupported_objects}"
            )

        if "theory_of_mind" in scene_spec:
            t_data = scene_spec["theory_of_mind"]
            tom_report = self.evaluate_beliefs(
                agent_name=t_data.get("agent", "observed_agent"),
                knowledge=t_data.get("knowledge", []),
                beliefs=t_data.get("beliefs", []),
                reality=t_data.get("reality", ""),
            )
            summaries.append(
                f"ToM: agent='{tom_report.agent_name}', "
                f"false_belief={tom_report.has_false_belief}"
            )

        if "analogy" in scene_spec:
            a_data = scene_spec["analogy"]
            analogy_report = self.align_analogy(
                source_domain=a_data.get("source_domain", "source"),
                source_relations=a_data.get("source_relations", []),
                target_domain=a_data.get("target_domain", "target"),
                target_relations=a_data.get("target_relations", []),
            )
            summaries.append(
                f"Analogy: alignment={analogy_report.alignment_score:.2f}, "
                f"analogous={analogy_report.is_analogous}"
            )

        return JarvisPerceptionReport(
            physics=physics_report,
            theory_of_mind=tom_report,
            analogy=analogy_report,
            summary=" | ".join(summaries) if summaries else "No perception subdomains defined.",
        )


def extract_scene_from_context(user_goal: str) -> Dict[str, Any]:
    """
    Extracts intuitive physics, theory-of-mind, or structural analogy scene specification
    from a user goal or problem context when explicitly described.
    Does not invent synthetic scenes when context contains no perception entities.
    """
    import json
    import re

    goal_trimmed = user_goal.strip()
    scene: Dict[str, Any] = {}

    # Check if context contains explicit JSON payload
    if "{" in goal_trimmed and "}" in goal_trimmed:
        try:
            match = re.search(r"\{.*\}", goal_trimmed, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict) and any(
                    k in parsed for k in ("physics", "theory_of_mind", "analogy")
                ):
                    return parsed
        except Exception:
            pass

    goal_lower = user_goal.lower()

    # 1. Physics extraction: only if physical entities and support relationships are named
    physics_matches = re.findall(r"(\w+)\s+(?:is\s+)?supported\s+by\s+(\w+)", goal_lower)
    on_matches = re.findall(r"(\w+)\s+on\s+(\w+)", goal_lower)
    all_phys_pairs = physics_matches + on_matches
    if all_phys_pairs:
        objects: List[Dict[str, Any]] = []
        seen = set()
        for child, parent in all_phys_pairs:
            if child not in seen:
                objects.append({"name": child, "supported_by": parent})
                seen.add(child)
            if parent not in seen:
                objects.append({"name": parent, "supported_by": "ground"})
                seen.add(parent)
        scene["physics"] = {"objects": objects}

    # 2. Theory of Mind extraction: only if agent beliefs are explicitly stated
    # e.g., "agent sally believes basket but reality is box"
    tom_match = re.search(
        r"agent\s+(\w+).*?believes?\s+(\w+).*?reality\s+(?:is\s+)?(\w+)",
        goal_lower,
    )
    if tom_match:
        agent_name, belief, reality = tom_match.groups()
        scene["theory_of_mind"] = {
            "agent": agent_name,
            "knowledge": [belief],
            "beliefs": [belief],
            "reality": reality,
        }

    # 3. Analogy extraction: only if relation pairs are explicitly provided
    # e.g., "X precedes Y"
    # Only if "analogy" or "isomorphic" is explicitly mentioned
    if any(k in goal_lower for k in ("analogy", "isomorphic", "maps to")):
        precedes_pairs = re.findall(r"(\w+)\s+precedes\s+(\w+)", goal_lower)
        if precedes_pairs:
            scene["analogy"] = {
                "source_domain": "source_context",
                "source_relations": [(a, "precedes", b) for a, b in precedes_pairs],
                "target_domain": "target_context",
                "target_relations": [(a, "precedes", b) for a, b in precedes_pairs],
            }

    return scene

