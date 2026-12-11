"""Narrow safety checks for compiled-owner to cached-default DI joining."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from ue_stage2_di_default_join import unique_default


def test_exact_owner_precedes_namespace_fallback():
    entries = [{"name": "Emitter.Size.FloatCurve"},
               {"name": "Actual.Size.FloatCurve"}]
    assert unique_default(entries, "Emitter.Size.FloatCurve") == entries[:1]


def test_emitter_namespace_is_resolved_only_within_selected_stage():
    entries = [{"name": "CLouds.FloatFromCurve.FloatCurve"}]
    assert unique_default(entries, "Emitter.FloatFromCurve.FloatCurve", ("CLouds",)) == entries


def test_ambiguous_or_unrelated_owner_is_not_certified():
    entries = [{"name": "CloudA.Scale.FloatCurve"},
               {"name": "CloudB.Scale.FloatCurve"}]
    assert len(unique_default(entries, "Emitter.Scale.FloatCurve", ("CloudA", "CloudB"))) == 2
    assert unique_default(entries, "Emitter.Scale.FloatCurve", ("CloudC",)) == []
    assert unique_default(entries, "FastPathLibrary") == []
