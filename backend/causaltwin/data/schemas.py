"""Column schema of the telemetry datasets."""

from __future__ import annotations

from dataclasses import dataclass

from causaltwin.simulator.digital_twin import ID_COLUMNS
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.simulator.variables import VARIABLE_NAMES

TELEMETRY_COLUMNS: tuple[str, ...] = ID_COLUMNS + VARIABLE_NAMES
SCENARIO_LABELS: tuple[str, ...] = tuple(s.value for s in ScenarioName)


@dataclass(frozen=True)
class ColumnSchema:
    """Expected dtype family of a telemetry column."""

    name: str
    kind: str  # "string", "integer", "float"


def telemetry_schema() -> tuple[ColumnSchema, ...]:
    """Ordered schema of a telemetry CSV."""
    schema = [
        ColumnSchema("episode_id", "string"),
        ColumnSchema("scenario", "string"),
        ColumnSchema("timestep", "integer"),
        ColumnSchema("time_minutes", "float"),
    ]
    for name in VARIABLE_NAMES:
        schema.append(ColumnSchema(name, "integer" if name == "failure_event" else "float"))
    return tuple(schema)
