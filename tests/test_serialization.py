# Copyright (C) 2023 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Tests for dict, JSON (via pydantic), string and pickle serialization."""

from collections.abc import Iterator
import copy
import json
import math
import pickle
from typing import Any

import numpy as np
import pytest

from ansys.units import (
    Quantity,
    Unit,
    UnitRegistry,
    get_application_registry,
    set_application_registry,
)
from ansys.units.serialization import (
    ConflictingUnitDefinition,
    UnresolvableUnit,
    resolve_unit,
)


@pytest.fixture(autouse=True)
def reset_application_registry() -> Iterator[None]:
    yield
    set_application_registry(None)


@pytest.fixture
def micron_registry() -> UnitRegistry:
    registry = UnitRegistry()
    registry.register_unit(unit="micron", composition="m", factor=1e-6)
    return registry


def _assert_same(restored: Quantity, original: Quantity) -> None:
    assert restored.units == original.units
    assert restored.units.name == original.units.name
    assert np.array_equal(restored.value, original.value, equal_nan=True)
    assert restored.extra_fields == original.extra_fields


QUANTITIES = [
    Quantity(5, "m s^-1"),
    Quantity(-1.5e-7, "kg m^-3"),
    Quantity(20.0, "C"),
    Quantity(-300.0, "C"),  # stored as delta_C
    Quantity(3.0, ""),
    Quantity(90.0, "degree"),
    Quantity([1.0, 2.0, 3.0], "Pa"),
    Quantity([[1.0, float("nan")], [float("inf"), -4.0]], "W m^-1 K^-1"),
    Quantity([], "m"),
    Quantity(2.0, "N", source="sensor", calibrated=True),
]


# ---------------------------------------------------------------------------
# Dictionaries
# ---------------------------------------------------------------------------


def test_to_dict_uses_builtin_types():
    assert Quantity(5, "m s^-1").to_dict() == {"value": 5.0, "units": "m s^-1"}
    data = Quantity([[1, 2], [3, 4]], "kg", source="test").to_dict()
    assert data == {"value": [[1, 2], [3, 4]], "units": "kg", "source": "test"}
    assert type(data["value"][0][0]) is int
    assert Unit("kg m^-3").to_dict() == {"units": "kg m^-3"}


@pytest.mark.parametrize("quantity", QUANTITIES, ids=str)
def test_dict_round_trip(quantity: Quantity):
    _assert_same(Quantity.from_dict(quantity.to_dict()), quantity)


def test_unit_dict_round_trip():
    for name in ("kg m^-3", "C", "delta_F", "", "kelvin"):
        assert Unit.from_dict(Unit(name).to_dict()) == Unit(name)


def test_unit_from_dict_validates_input():
    with pytest.raises(TypeError, match="mapping"):
        Unit.from_dict(["kg"])
    with pytest.raises(TypeError, match="string"):
        Unit.from_dict({"units": 5})


def test_from_dict_validates_input():
    with pytest.raises(TypeError):
        Quantity.from_dict([1.0, "m"])
    with pytest.raises(ValueError, match="value"):
        Quantity.from_dict({"units": "m"})
    with pytest.raises(TypeError):
        Quantity.from_dict({"value": 1.0, "units": 5})
    with pytest.raises(TypeError):
        Quantity.from_dict({"value": "1.0", "units": "m"})
    with pytest.raises(ValueError):
        Quantity.from_dict({"value": 1.0, "units": "not_a_unit"})
    # Missing units means dimensionless.
    assert Quantity.from_dict({"value": 2.0}).is_dimensionless


def test_reserved_extra_field_names_are_rejected():
    quantity = Quantity(1.0, "m", unit_definition="oops")
    with pytest.raises(ValueError, match="reserved"):
        quantity.to_dict()


# ---------------------------------------------------------------------------
# Custom units, registries and the application registry
# ---------------------------------------------------------------------------


def test_custom_unit_is_stored_with_its_definition(micron_registry: UnitRegistry):
    data = micron_registry.Quantity(3.0, "micron").to_dict()
    assert data == {
        "value": 3.0,
        "units": "micron",
        "unit_definition": {"composition": "m", "factor": 1e-6},
    }


def test_custom_unit_restored_without_registry(micron_registry: UnitRegistry):
    original = micron_registry.Quantity(3.0, "micron")
    restored = Quantity.from_dict(original.to_dict())
    assert restored.units.name == "micron"
    assert restored.units == micron_registry.micron
    assert restored.to("m").value == pytest.approx(3e-6)


def test_custom_unit_resolved_from_registry(micron_registry: UnitRegistry):
    restored = Quantity.from_dict(
        {"value": 3.0, "units": "micron"}, registry=micron_registry
    )
    assert restored.units == micron_registry.micron

    set_application_registry(micron_registry)
    assert get_application_registry() is micron_registry
    assert Quantity.from_dict({"value": 3.0, "units": "micron"}).units.name == "micron"
    assert Quantity.from_string("3.0 micron").to("m").value == pytest.approx(3e-6)


def test_unknown_unit_without_definition_is_unresolvable():
    with pytest.raises(UnresolvableUnit, match="set_application_registry"):
        Quantity.from_dict({"value": 3.0, "units": "micron"})
    with pytest.raises(UnresolvableUnit):
        resolve_unit("micron")


def test_definition_used_when_registry_does_not_know_the_unit(
    micron_registry: UnitRegistry,
):
    data = micron_registry.Quantity(3.0, "micron").to_dict()
    restored = Quantity.from_dict(data, registry=UnitRegistry())
    assert restored.units == micron_registry.micron


def test_conflicting_definition_is_rejected(micron_registry: UnitRegistry):
    other = UnitRegistry()
    other.register_unit(unit="micron", composition="m", factor=2e-6)
    data = micron_registry.Quantity(3.0, "micron").to_dict()
    with pytest.raises(ConflictingUnitDefinition):
        Quantity.from_dict(data, registry=other)


@pytest.mark.parametrize(
    "definition, error",
    [
        ("m", TypeError),
        ({"composition": 1, "factor": 1.0}, TypeError),
        ({"composition": "m", "factor": "1"}, ValueError),
        ({"composition": "m", "factor": True}, ValueError),
        ({"composition": "m", "factor": 0}, ValueError),
        ({"composition": "m", "factor": math.inf}, ValueError),
        ({"composition": "not_a_unit", "factor": 1.0}, ValueError),
    ],
)
def test_invalid_unit_definitions_are_rejected(
    definition: object, error: type[Exception]
):
    with pytest.raises(error):
        Quantity.from_dict(
            {"value": 1.0, "units": "custom", "unit_definition": definition}
        )


def test_set_application_registry_validates_type():
    with pytest.raises(TypeError):
        set_application_registry("not a registry")


# ---------------------------------------------------------------------------
# JSON (through pydantic, or json + to_dict without pydantic)
# ---------------------------------------------------------------------------


@pytest.fixture
def quantity_adapter() -> Any:
    pydantic = pytest.importorskip("pydantic")
    # Keep NaN and infinity, which pydantic writes as null by default.
    return pydantic.TypeAdapter(
        Quantity, config=pydantic.ConfigDict(ser_json_inf_nan="constants")
    )


@pytest.mark.parametrize("quantity", QUANTITIES, ids=str)
def test_pydantic_json_round_trip(quantity: Quantity, quantity_adapter: Any):
    text = quantity_adapter.dump_json(quantity)
    _assert_same(quantity_adapter.validate_json(text), quantity)


@pytest.mark.parametrize("quantity", QUANTITIES, ids=str)
def test_json_round_trip_without_pydantic(quantity: Quantity):
    text = json.dumps(quantity.to_dict())
    _assert_same(Quantity.from_dict(json.loads(text)), quantity)


def test_pydantic_default_json_mode_nan_gives_clear_error():
    pydantic = pytest.importorskip("pydantic")
    adapter = pydantic.TypeAdapter(Quantity)
    text = adapter.dump_json(Quantity([1.0, float("nan")], "m"))
    assert b"null" in text
    with pytest.raises(pydantic.ValidationError, match="ser_json_inf_nan"):
        adapter.validate_json(text)
    with pytest.raises(ValueError, match="ser_json_inf_nan"):
        Quantity.from_dict({"value": [[1.0], [None]], "units": "m"})
    with pytest.raises(ValueError, match="ser_json_inf_nan"):
        Quantity.from_dict({"value": None, "units": "m"})


def test_pydantic_model_with_nested_quantities(micron_registry: UnitRegistry):
    pydantic = pytest.importorskip("pydantic")

    class Measurement(pydantic.BaseModel):
        length: Quantity
        samples: list[Quantity]
        size: Quantity

    model = Measurement(
        length=Quantity(2.0, "m"),
        samples=[Quantity([1.0, 2.0], "s"), {"value": 3.0, "units": "kg"}],
        size=micron_registry.Quantity(4.0, "micron"),
    )
    restored = Measurement.model_validate_json(model.model_dump_json())
    assert restored.length == Quantity(2.0, "m")
    assert restored.samples[0].value.tolist() == [1.0, 2.0]
    assert restored.samples[1] == Quantity(3.0, "kg")
    assert restored.size.units == micron_registry.micron

    with pytest.raises(pydantic.ValidationError):
        Measurement.model_validate(
            {"length": "2 m", "samples": [], "size": {"value": 1, "units": "m"}}
        )
    with pytest.raises(pydantic.ValidationError):
        Measurement.model_validate(
            {
                "length": {"value": "2", "units": "m"},
                "samples": [],
                "size": {"value": 1, "units": "m"},
            }
        )


# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("quantity", QUANTITIES[:-1], ids=str)
def test_string_round_trip(quantity: Quantity):
    restored = Quantity.from_string(str(quantity))
    assert restored.units == quantity.units
    assert np.array_equal(restored.value, quantity.value, equal_nan=True)


@pytest.mark.parametrize(
    "text, value, units",
    [
        ("5 m", 5.0, "m"),
        ("  -2.5e-3   kg m^-3 ", -2.5e-3, "kg m^-3"),
        ("4", 4.0, ""),
        ("[1, 2, 3] s", [1.0, 2.0, 3.0], "s"),
        ("[[1 2]\n [3 4]] Pa", [[1.0, 2.0], [3.0, 4.0]], "Pa"),
    ],
)
def test_from_string_formats(text: str, value: float | list[Any], units: str):
    restored = Quantity.from_string(text)
    assert restored.units == Unit(units)
    assert np.array_equal(restored.value, value)


@pytest.mark.parametrize(
    "text, error",
    [
        (5, TypeError),
        ("", ValueError),
        ("five m", ValueError),
        ("[1, 2 m", ValueError),
        ("[1, 2]] m", ValueError),
        ("[1 x] m", ValueError),
        ("[1 ... 9] m", ValueError),
        ("[1] [2] m", ValueError),
        ("[[1] m", ValueError),
        ("5 not_a_unit", ValueError),
        ("2*x [m]", ValueError),
        ("5 [m", ValueError),
    ],
)
def test_from_string_errors(text: object, error: type[Exception]):
    with pytest.raises(error):
        Quantity.from_string(text)


@pytest.mark.parametrize("text", ["1 Pa g", "30 psi a", "2 bar g"])
def test_from_string_rejects_separate_pressure_reference(text: str):
    # Regression: "1 Pa g" used to parse silently as pascal x gram.
    with pytest.raises(UnresolvableUnit, match="separate term"):
        Quantity.from_string(text)


def test_from_string_accepts_attached_pressure_reference():
    assert Quantity.from_string("1 Pa_g").units == Unit("Pa_g")


def test_from_string_rejects_summarized_arrays():
    large = Quantity(np.arange(2000.0), "m")
    with pytest.raises(ValueError, match="summarized"):
        Quantity.from_string(str(large))


@pytest.mark.parametrize(
    ("text", "value", "units"),
    [
        ("5 [m s^-1]", 5.0, "m s^-1"),
        ("5[m s^-1]", 5.0, "m s^-1"),
        ("5 [ m s^-1 ]", 5.0, "m s^-1"),
        ("0 [K]", 0.0, "K"),
        ("1.2e-5 [kg m^-1 s^-1]", 1.2e-5, "kg m^-1 s^-1"),
        ("0.5", 0.5, ""),
        ("0.5 []", 0.5, ""),
    ],
)
def test_from_string_accepts_bracketed_units(text: str, value: float, units: str):
    quantity = Quantity.from_string(text)
    assert quantity.units == Unit(units)
    assert quantity.value == pytest.approx(value)


@pytest.mark.parametrize(
    ("quantity", "text"),
    [
        (Quantity(5.0, "m s^-1"), "5.0 [m s^-1]"),
        (Quantity(0.0, "K"), "0.0 [K]"),
        (Quantity(0.5, ""), "0.5 []"),
        (Quantity(1.2e-5, "kg m^-1 s^-1"), "1.2e-05 [kg m^-1 s^-1]"),
    ],
)
def test_format_bracket(quantity: Quantity, text: str):
    assert format(quantity, "bracket") == text


def test_format_bracket_applies_value_format():
    assert format(Quantity(5.123456, "m"), "bracket.3") == "5.12 [m]"


@pytest.mark.parametrize(
    "quantity",
    [Quantity(5.0, "m s^-1"), Quantity(1.2e-5, "kg m^-1 s^-1"), Quantity(0.5, "")],
    ids=str,
)
def test_bracket_format_round_trip(quantity: Quantity):
    assert Quantity.from_string(format(quantity, "bracket")) == quantity


def test_format_bracket_rejects_arrays():
    with pytest.raises(ValueError, match="scalar"):
        format(Quantity([1.0, 2.0], "kg"), "bracket")


def test_format_rejects_unknown_format_spec():
    with pytest.raises(TypeError):
        format(Quantity(1.0, "m"), "unknown")


@pytest.mark.parametrize(
    ("text", "value", "units"),
    [
        ("3 m/s", 3.0, "m s^-1"),
        ("[1 2] kg/(m s)", [1.0, 2.0], "kg m^-1 s^-1"),
        ("4 W/m^2/K", 4.0, "W m^-2 K^-1"),
    ],
)
def test_from_string_accepts_unit_expressions(
    text: str, value: float | list[float], units: str
):
    quantity = Quantity.from_string(text)
    assert quantity.units.name == units
    assert str(quantity) == str(Quantity(value, units))


def test_unresolvable_unit_reports_token_position_and_suggestions():
    with pytest.raises(UnresolvableUnit) as error:
        resolve_unit("m/kelvn")
    assert error.value.token == "kelvn"
    assert error.value.position == 2
    assert "kelvin" in error.value.suggestions
    assert "Did you mean" in str(error.value)


def test_unresolvable_unit_reports_malformed_expression():
    with pytest.raises(UnresolvableUnit) as error:
        resolve_unit("m/(s")
    assert error.value.token == "("
    assert error.value.position == 2
    assert "unmatched '('" in str(error.value)


def test_unresolvable_position_is_first_occurrence_of_token():
    # A repeated unknown token is located at its first occurrence only.
    with pytest.raises(UnresolvableUnit) as error:
        resolve_unit("m kelvn kelvn")
    assert error.value.token == "kelvn"
    assert error.value.position == 2


@pytest.mark.parametrize(
    ("text", "value", "units"),
    [
        ("5 m/s", 5.0, "m s^-1"),
        ("-5 m/s", -5.0, "m s^-1"),
        ("1.5e3 m/s", 1500.0, "m s^-1"),
        ("5 m*s^-1", 5.0, "m s^-1"),
        ("5 m·s^-1", 5.0, "m s^-1"),
        ("5 (m s^-1)", 5.0, "m s^-1"),
        ("1 m**2", 1.0, "m^2"),
        ("1 kg/(m s)", 1.0, "kg m^-1 s^-1"),
        ("1 W/m^2/K", 1.0, "W m^-2 K^-1"),
        ("2 m^0.5/s", 2.0, "m^0.5 s^-1"),
        ("1 m/(s/K)", 1.0, "m s^-1 K"),
    ],
)
def test_from_string_accepts_more_unit_expressions(text: str, value: float, units: str):
    quantity = Quantity.from_string(text)
    assert quantity.value == pytest.approx(value)
    assert quantity.units.name == units


@pytest.mark.parametrize(
    "expression",
    ["m/s", "kg/(m s)", "W/m^2/K", "m/(s/K)", "kg·m/s^2", "(m/s)^-1", "m**2", "1/s"],
)
def test_quantity_with_unit_expression_round_trips_through_string(expression: str):
    quantity = Quantity(5.0, expression)
    assert str(quantity) == str(Quantity.from_string(str(quantity)))
    assert Quantity.from_string(str(quantity)).units == quantity.units


@pytest.mark.parametrize(
    ("text", "token", "position"),
    [
        ("5 m/", "/", 1),
        ("5 m*/s", "/", 2),
        ("5 m/s)", ")", 3),
        ("5 m/kelvn", "kelvn", 2),
    ],
)
def test_from_string_reports_location_of_malformed_expression(
    text: str, token: str, position: int
):
    with pytest.raises(UnresolvableUnit) as error:
        Quantity.from_string(text)
    assert error.value.token == token
    assert error.value.position == position


def test_unit_expression_arithmetic_uses_canonical_units():
    product = Quantity(2.0, "m/s") * Quantity(3.0, "s")
    assert product.units == Unit("m")
    assert product.value == pytest.approx(6.0)


# ---------------------------------------------------------------------------
# Pickle and copies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("quantity", QUANTITIES, ids=str)
def test_pickle_round_trip(quantity: Quantity):
    _assert_same(pickle.loads(pickle.dumps(quantity)), quantity)


def test_units_are_pickled_by_name():
    assert Unit("kg m^-3").__getstate__() == {"units": "kg m^-3"}


def test_pickle_custom_units(micron_registry: UnitRegistry):
    original = micron_registry.Quantity(3.0, "micron")
    # Without a registry, the stored definition is used.
    restored = pickle.loads(pickle.dumps(original))
    assert restored.units.name == "micron"
    assert restored.to("m").value == pytest.approx(3e-6)

    # With an application registry, the unit is resolved by name.
    set_application_registry(micron_registry)
    assert pickle.loads(pickle.dumps(original)).units == micron_registry.micron

    registry = pickle.loads(pickle.dumps(micron_registry))
    assert registry.micron == micron_registry.micron


def test_products_with_bare_gram_round_trip():
    product = Quantity(2.0, "Pa") * Quantity(1.0, "g")
    _assert_same(pickle.loads(pickle.dumps(product)), product)
    assert Unit.from_dict(product.units.to_dict()).name == "Pa g"


def test_unpickling_legacy_unit_state():
    legacy = Unit.__new__(Unit)
    legacy.__setstate__(dict(Unit("kg").__dict__))
    assert legacy == Unit("kg")
    assert legacy.name == "kg"


def test_copies_do_not_depend_on_registries(micron_registry: UnitRegistry):
    unit = micron_registry.micron
    for duplicate in (copy.copy(unit), copy.deepcopy(unit)):
        assert duplicate is not unit
        assert duplicate.name == "micron"
        assert duplicate == unit

    quantity = micron_registry.Quantity(np.array([1.0, 2.0]), "micron")
    duplicate = copy.deepcopy(quantity)
    assert duplicate.value is not quantity.value
    assert duplicate.units == quantity.units


# ---------------------------------------------------------------------------
# Pydantic
# ---------------------------------------------------------------------------


def test_pydantic_uses_dict_format(micron_registry: UnitRegistry):
    pydantic = pytest.importorskip("pydantic")

    class Model(pydantic.BaseModel):
        quantity: Quantity

    model = Model(quantity=micron_registry.Quantity([1.0, 2.0], "micron"))
    dumped = model.model_dump()
    assert dumped["quantity"] == {
        "value": [1.0, 2.0],
        "units": "micron",
        "unit_definition": {"composition": "m", "factor": 1e-6},
    }
    restored = Model.model_validate_json(model.model_dump_json())
    assert restored.quantity.units == micron_registry.micron
    assert restored.quantity.value.tolist() == [1.0, 2.0]
