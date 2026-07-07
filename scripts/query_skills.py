from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


SKILLS_DIR = Path(__file__).resolve().parents[1] / "query_skills"


class QuerySkillStore:
    def __init__(self, skills_dir: str | Path = SKILLS_DIR):
        self.skills_dir = Path(skills_dir)
        self.skills = self._load_skills()

    def _load_skills(self) -> list[dict[str, Any]]:
        if not self.skills_dir.exists():
            return []
        skills: list[dict[str, Any]] = []
        for path in sorted(self.skills_dir.glob("*.yaml")):
            with path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            if isinstance(data, dict):
                data["_path"] = str(path)
                skills.append(data)
        return skills

    @staticmethod
    def _score(skill: dict[str, Any], query: dict[str, Any]) -> int:
        score = 0
        intent = str(query.get("intent") or "").lower()
        task = str(query.get("task") or "").lower()
        text = " ".join([intent, task, " ".join(query.get("topics") or [])]).lower()
        entity_types = set(query.get("entity_types") or [])
        target_types = set(query.get("target_types") or [])
        applies_to = skill.get("applies_to") or {}

        trigger_intents = list(skill.get("trigger_intents") or []) + list(applies_to.get("intents") or [])
        for trigger in trigger_intents:
            trigger_l = str(trigger).lower()
            if trigger_l and (trigger_l in intent or trigger_l in text):
                score += 6
        selector_texts: list[Any] = list(skill.get("keywords") or [])
        selector_texts.append(skill.get("description"))
        selector_texts.extend(skill.get("use_when") or [])
        for keyword in selector_texts:
            keyword_l = str(keyword).lower()
            if keyword_l and keyword_l in text:
                score += 3
        for phrase in skill.get("less_relevant_when") or []:
            phrase_l = str(phrase).lower()
            if phrase_l and phrase_l in text:
                score -= 2
        skill_entity_types = set(skill.get("entity_types") or []) | set(applies_to.get("entity_types") or [])
        entity_overlap = entity_types & skill_entity_types
        score += 2 * len(entity_overlap)
        skill_target_types = set(skill.get("target_types") or []) | set(applies_to.get("target_types") or [])
        score += 2 * len(target_types & skill_target_types)
        if entity_types and skill_entity_types and not entity_overlap:
            score -= 3
        return score

    def retrieve(self, query: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
        ranked = sorted(
            ((self._score(skill, query), skill) for skill in self.skills),
            key=lambda item: item[0],
            reverse=True,
        )
        selected = [skill for score, skill in ranked if score >= 3][:limit]
        if selected:
            return selected
        fallback = [skill for score, skill in ranked if score > 0][:limit]
        return fallback or self.skills[:limit]

    @staticmethod
    def format_skills(skills: list[dict[str, Any]]) -> str:
        blocks: list[str] = []
        for skill in skills:
            blocks.append(f"Skill: {skill.get('id')}")
            if skill.get("description"):
                blocks.append(f"Description: {skill.get('description')}")
            if skill.get("schema_patterns"):
                blocks.append("Schema patterns:")
                for pattern in skill["schema_patterns"]:
                    blocks.append(f"- {pattern}")
            if skill.get("use_when"):
                blocks.append("Use when:")
                for item in skill["use_when"]:
                    blocks.append(f"- {item}")
            if skill.get("less_relevant_when"):
                blocks.append("Less relevant when:")
                for item in skill["less_relevant_when"]:
                    blocks.append(f"- {item}")
            if skill.get("pairs_well_with"):
                blocks.append("Pairs well with:")
                blocks.append(", ".join(str(item) for item in skill["pairs_well_with"]))
            if skill.get("path_strategy"):
                blocks.append("Path strategy:")
                for item in skill["path_strategy"]:
                    blocks.append(f"- {item}")
            if skill.get("cypher_constraints"):
                blocks.append("Cypher constraints:")
                for item in skill["cypher_constraints"]:
                    blocks.append(f"- {item}")
            if skill.get("interpretation_notes"):
                blocks.append("Interpretation notes:")
                for item in skill["interpretation_notes"]:
                    blocks.append(f"- {item}")
            if skill.get("output_columns"):
                blocks.append("Preferred output columns:")
                blocks.append(", ".join(str(item) for item in skill["output_columns"]))
            if skill.get("cypher_examples"):
                blocks.append("Cypher examples:")
                for example in skill["cypher_examples"][:3]:
                    blocks.append(f"Question: {example.get('question')}")
                    blocks.append("Cypher:")
                    blocks.append(str(example.get("cypher") or "").strip())
            blocks.append("")
        return "\n".join(blocks).strip()
