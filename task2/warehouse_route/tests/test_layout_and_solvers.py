"""Tests verifying WarehouseRoute primary NetworkX solver matches independent NumPy wavefront solver across all 5 skills."""

import pytest

from gen.layout import generate_task_family_bundle
from gen.schema import SKILLS
from gen.solver import solve_independent


@pytest.mark.parametrize("skill", SKILLS)
def test_all_skills_solve_primary_equals_independent(skill: str) -> None:
    for tier in (1, 2, 3):
        bundles = generate_task_family_bundle(seed=100 + tier * 17, tier=tier, skill=skill, include_twin=True)
        assert len(bundles) == 2
        b_a, b_b = bundles[0], bundles[1]
        assert b_a.question == b_b.question
        assert b_a.ref_answer != b_b.ref_answer
        assert solve_independent(b_a.scene.to_dict(), b_a.skill, b_a.params) == b_a.ref_answer
        assert solve_independent(b_b.scene.to_dict(), b_b.skill, b_b.params) == b_b.ref_answer
