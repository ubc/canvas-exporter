"""Stable integer ID allocator for Moodle backup IDs.

Moodle's database uses 64-bit ints for cmid, contextid, instanceid, etc.
We need deterministic ints that are unique across kinds within one course
so two exports produce byte-identical .mbz files.

Strategy: reuse :func:`canvas_export.emitters.identifiers.cc_identifier` (a
stable 32-char MD5 hex), salt by allocation kind, take the first 14 hex
chars as a 56-bit positive int. Avoids 0 (Moodle treats 0 as null).

56 bits sits well under Moodle's signed bigint max (2^63 − 1) while making
birthday collisions effectively impossible at realistic course sizes — a
prior 32-bit width hit a UNIQUE-key collision in question_versions.id on a
~6k-question course.
"""

from __future__ import annotations

from canvas_export.emitters.identifiers import cc_identifier


def _int_id(kind: str, canvas_id: int | str) -> int:
    digest = cc_identifier(kind, canvas_id)
    n = int(digest[:14], 16)
    return n or 1


class MoodleIdAllocator:
    """Pure functions, but grouped on a class for self-documenting call sites."""

    def cmid(self, modname: str, canvas_id: int | str) -> int:
        return _int_id(f"cmid:{modname}", canvas_id)

    def instance_id(self, modname: str, canvas_id: int | str) -> int:
        return _int_id(f"instance:{modname}", canvas_id)

    def context_id(self, level: str, owner_id: int | str) -> int:
        return _int_id(f"ctx:{level}", owner_id)

    def section_id(self, canvas_module_id: int | str) -> int:
        return _int_id("section", canvas_module_id)

    def quiz_section_id(self, canvas_quiz_id: int | str) -> int:
        """ID for a mod_quiz internal section (mdl_quiz_sections.id).

        Distinct from course sections (mdl_course_sections.id) handled by
        :meth:`section_id` — kept in a separate namespace so the two ID
        spaces can't collide.
        """
        return _int_id("quiz_section", canvas_quiz_id)

    def question_id(self, canvas_question_id: int | str) -> int:
        return _int_id("question", canvas_question_id)

    def question_bank_entry_id(self, canvas_question_id: int | str) -> int:
        return _int_id("qbe", canvas_question_id)

    def question_version_id(self, canvas_question_id: int | str) -> int:
        return _int_id("qver", canvas_question_id)

    def question_category_id(self, owner: str) -> int:
        return _int_id("qcat", owner)

    def ordering_options_id(self, owner: str) -> int:
        """ID for a qtype_ordering_options row (one per ordering question)."""
        return _int_id("ordopt", owner)

    def calculated_dataset_definition_id(self, owner: str) -> int:
        """ID for a question_dataset_definitions row (one per wildcard)."""
        return _int_id("calcdd", owner)

    def calculated_dataset_item_id(self, owner: str) -> int:
        """ID for a question_dataset_items row (one per variant per wildcard)."""
        return _int_id("calcdi", owner)

    def calculated_record_id(self, owner: str) -> int:
        """ID for a question_calculated row (linking the formula answer)."""
        return _int_id("calcrec", owner)

    def calculated_options_id(self, owner: str) -> int:
        """ID for a question_calculated_options row."""
        return _int_id("calcopt", owner)

    def numerical_options_id(self, owner: str) -> int:
        """ID for a question_numerical_options row (used by calculated)."""
        return _int_id("numopt", owner)

    def grading_area_id(self, canvas_assignment_id: int | str) -> int:
        return _int_id("garea", canvas_assignment_id)

    def grading_definition_id(self, canvas_rubric_id: int | str) -> int:
        return _int_id("gdef", canvas_rubric_id)

    def rubric_criterion_id(self, canvas_criterion_key: str) -> int:
        return _int_id("rcrit", canvas_criterion_key)

    def rubric_level_id(self, canvas_level_key: str) -> int:
        return _int_id("rlevel", canvas_level_key)

    def grade_item_id(self, owner: str) -> int:
        return _int_id("gitem", owner)

    def grade_category_id(self, owner: str) -> int:
        return _int_id("gcat", owner)

    def grade_letter_id(self, owner: str) -> int:
        return _int_id("gletter", owner)

    def scale_id(self, owner: str) -> int:
        return _int_id("scale", owner)

    def file_id(self, owner: str) -> int:
        return _int_id("file", owner)

    def detail_backup_id(self, canvas_course_id: int | str) -> str:
        return cc_identifier("detail", canvas_course_id)
