"""Render the ``qtype_calculated`` plugin subtree from Canvas inputs.

Both Canvas Classic ``calculated_question`` and Canvas New Quizzes
``formula`` items target the same Moodle output. They differ on the
input side:

* **Classic**: ``QuestionData.extras`` carries ``formulas`` (the answer
  expression in ``a+b`` notation), ``variables`` (wildcards with
  min/max/scale), and ``answer_tolerance`` (default per-variant
  tolerance). Each row in ``QuestionData.answers`` is a pre-computed
  variant: ``answer`` is the expected result, ``answer_data`` holds the
  per-wildcard values used to compute it, and ``answer_tolerance``
  optionally overrides the default.
* **NQ formula**: ``entry.scoring_data.value`` carries ``formula``,
  ``variables`` (wildcards), ``numeric`` (tolerance descriptor), and
  ``generated_solutions`` — Canvas materialises the variants for us.

Both shapes feed through :class:`CalculatedInput` so the actual XML
rendering and ID allocation live in one place.

Moodle 4.5 ``qtype_calculated`` storage (see
``docs/moodle_schema/backup/qtype_calculated.md``):

* Exactly one ``<answer>`` row whose ``answertext`` IS the formula in
  ``{var}`` notation.
* One ``<dataset_definition>`` per wildcard, ``type=1`` (private),
  ``category=0``, carrying every variant as a numbered
  ``<dataset_item>``. Items across datasets line up by ``<number>``
  so attempt N pulls value N from each dataset.
* One ``<calculated_record>`` linking the answer to the tolerance /
  precision / format settings.
* Boilerplate ``<numerical_options>`` and ``<calculated_options>``
  rows.

Formula syntax: Canvas writes variable names bare in formulas (``a+b``)
and uses square brackets in question text (``[a]``). Moodle uses
``{a}`` in both — we convert both sides.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle._render import render

log = logging.getLogger(__name__)


@dataclass
class Variant:
    """One pre-materialised assignment of values to wildcards.

    ``values`` keys must be the variable names declared on the parent
    :class:`CalculatedInput`. ``answer`` is the computed expected result
    for this variant (a number). ``tolerance`` is optional — when None,
    falls back to the input-level default.
    """

    values: dict[str, float]
    answer: float
    tolerance: float | None = None


@dataclass
class CalculatedInput:
    """Shared intermediate produced by both adapters (Classic / NQ formula)."""

    formula: str
    variables: list[str]
    variants: list[Variant]
    default_tolerance: float = 0.01
    tolerance_type: int = 2  # 1=relative, 2=nominal (absolute), 3=geometric
    correct_answer_length: int = 2
    # 1=decimals, 2=significant figures
    correct_answer_format: int = 1
    # Optional per-variable range hints used when emitting the dataset
    # ``<options>`` string (e.g. ``uniform:1.0:10.0:0``). Keys are
    # variable names; missing entries fall back to a generic uniform
    # spec inferred from the variants.
    variable_options: dict[str, str] = field(default_factory=dict)


# Canvas Classic question text uses ``[a]`` for wildcards; convert to
# ``{a}`` for Moodle. The brackets enclose a bare identifier (letters,
# digits, underscores). Be careful not to grab unrelated bracket pairs.
_CANVAS_SQUARE_WILDCARD_RE = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\]")


def canvas_to_moodle_text(text: str, variable_names: set[str]) -> str:
    """Replace ``[name]`` with ``{name}`` for each declared wildcard.

    Bracketed identifiers that aren't wildcards (e.g. ``[blank_1]`` in
    a fill-in-blank stem reused in calculated context) pass through
    unchanged. Only declared variables are rewritten.
    """
    if not text or not variable_names:
        return text

    def _sub(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in variable_names:
            return "{" + name + "}"
        return match.group(0)

    return _CANVAS_SQUARE_WILDCARD_RE.sub(_sub, text)


def formula_to_moodle(formula: str, variable_names: set[str]) -> str:
    """Wrap each variable reference in the formula with ``{}``.

    Both Canvas Classic and NQ ship the answer formula with bare
    variable names (``a+b``, ``2 + y``). Moodle's calculated qtype
    evaluator expects ``{a}+{b}`` / ``2 + {y}`` so it can substitute
    dataset values at attempt time. Word-boundary regex avoids
    capturing variable-named substrings of longer identifiers.
    """
    if not formula or not variable_names:
        return formula
    out = formula
    # Sort by length descending so longer names rewrite first — protects
    # against shadowing when one name is a prefix of another (e.g. ``a``
    # before ``ab``).
    for raw_name in sorted(variable_names, key=len, reverse=True):
        name = str(raw_name)
        out = re.sub(rf"\b{re.escape(name)}\b", "{" + name + "}", out)
    return out


def _dataset_options_for(values: list[float]) -> str:
    """Synthesise a ``uniform:min:max:decimals`` spec from variant values.

    Moodle's dataset_definitions.options describes the distribution used
    by the in-Moodle "generate values" UI. For imported questions where
    variants are pre-materialised, the field is largely cosmetic — but
    restore validates the format. Pick a uniform range that brackets the
    observed values and round decimals to the max observed precision.
    """
    if not values:
        return "uniform:0.0:1.0:1"
    lo = min(values)
    hi = max(values)
    # Detect decimal precision from string repr.
    decimals = 0
    for v in values:
        s = f"{v}"
        if "." in s:
            decimals = max(decimals, len(s.split(".", 1)[1].rstrip("0")))
    return f"uniform:{lo:.{decimals}f}:{hi:.{decimals}f}:{decimals}"


def render_calculated(
    inp: CalculatedInput,
    *,
    canvas_key: str,
    ids: MoodleIdAllocator,
) -> str:
    """Render the ``<plugin_qtype_calculated_question>`` subtree.

    ``canvas_key`` is the stable id-allocator key for the parent
    question (e.g. ``"15101"`` for a Classic question id or
    ``"nq_item:867414"`` for an NQ item). Sub-IDs hang off it so two
    runs over the same input produce byte-identical XML.
    """
    if not inp.variants:
        log.warning(
            "calculated render asked for empty variants on %s; emitting "
            "an empty calculated subtree (Moodle restore may reject)",
            canvas_key,
        )

    variable_set = set(inp.variables)
    formula_text = formula_to_moodle(inp.formula, variable_set)

    answer_id = ids.question_id(f"{canvas_key}:calcans")
    answer = {
        "id": answer_id,
        "text": formula_text,
        "fraction": "1.0000000",
        "feedback": "",
    }

    datasets = []
    for name in inp.variables:
        d_id = ids.calculated_dataset_definition_id(f"{canvas_key}:{name}")
        items: list[dict[str, object]] = []
        values_for_options: list[float] = []
        for i, variant in enumerate(inp.variants, start=1):
            if name not in variant.values:
                continue
            v = variant.values[name]
            values_for_options.append(v)
            items.append(
                {
                    "id": ids.calculated_dataset_item_id(f"{canvas_key}:{name}:{i}"),
                    "number": i,
                    "value": _format_value(v),
                }
            )
        datasets.append(
            {
                "id": d_id,
                "name": name,
                "options": inp.variable_options.get(name)
                or _dataset_options_for(values_for_options),
                # ``values_`` (not ``items``) — Jinja resolves ``d.items``
                # to the dict method, not the key.
                "values_": items,
            }
        )

    # One <calculated_record> per <answer>. Pick the per-variant tolerance
    # from the first variant that supplies one; fall back to the default.
    per_variant_tol = next(
        (v.tolerance for v in inp.variants if v.tolerance is not None),
        None,
    )
    tolerance = per_variant_tol if per_variant_tol is not None else inp.default_tolerance

    calculated_records = [
        {
            "id": ids.calculated_record_id(canvas_key),
            "answer_id": answer_id,
            "tolerance": _format_value(tolerance),
            "tolerance_type": inp.tolerance_type,
            "correct_answer_length": inp.correct_answer_length,
            "correct_answer_format": inp.correct_answer_format,
        }
    ]

    return render(
        "qbank/calculated.xml.j2",
        answers=[answer],
        numerical_options_id=ids.numerical_options_id(canvas_key),
        datasets=datasets,
        calculated_records=calculated_records,
        options_id=ids.calculated_options_id(canvas_key),
    )


def _format_value(v: float) -> str:
    """Stable string repr of a numeric value.

    Strip the trailing ``.0`` on integers, otherwise use the shortest
    round-tripping repr Python produces. Determinism matters because
    these go into byte-compared backup XML.
    """
    if v == int(v):
        return str(int(v))
    return repr(v)
