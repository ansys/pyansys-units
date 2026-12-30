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

"""Provides the ``Quantity`` class."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from numbers import Real
import operator
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Generic,
    Literal,
    TypeAlias,
    TypeVar,
    overload,
)

from typing_extensions import override

from ansys.units.base_dimensions import BaseDimensions
from ansys.units.dimensions import Dimensions
from ansys.units.preferred_units import PreferredUnitInput, PreferredUnits
from ansys.units.quantity_tables.keys import QuantityKey, UnitKey
from ansys.units.systems import UnitSystem
from ansys.units.unit import (
    PressureReferenceError,
    ProhibitedOffsetUnitOperation,
    ProhibitedPressureReferenceOperation,
    Unit,
)

try:
    import numpy as np

    _array = np
except ImportError:
    _array = None

try:
    from pydantic_core import core_schema

    _core_schema = core_schema
except ImportError:
    _core_schema = None

import importlib
from typing import cast

_ci: type = object
_ai: type | None = None
_registry: dict[object, object] = {}

try:
    _mpl_units = importlib.import_module("matplotlib.units")

    _ci = cast(type, getattr(_mpl_units, "ConversionInterface", object))
    _ai = cast(type, getattr(_mpl_units, "AxisInfo", object))
    _registry = cast(dict[object, object], getattr(_mpl_units, "registry", {}))
except Exception:
    _ci, _ai, _registry = object, None, {}


DTypeT = TypeVar("DTypeT", bound="np.dtype", covariant=True)
Vector: TypeAlias = "npt.NDArray[np.floating]"
# Array values accepted by ``Quantity``: 1-D or 2-D sequences of numbers, or arrays.
_ArrayInput: TypeAlias = (
    "Sequence[float] | Sequence[Sequence[float]] | Vector | npt.NDArray[np.integer]"
)

if TYPE_CHECKING:
    import numpy.typing as npt
    from typing_extensions import TypeVar

    from ansys.units.unit_registry import UnitRegistry

    ValT = TypeVar(
        "ValT",
        bound=float | Vector,
        default=float | Vector,
        covariant=True,
    )
else:
    ValT = TypeVar("ValT")


class Quantity(Generic[ValT]):
    """
    A class representing a physical quantity's value and associated units.

    A Quantity object can be instantiated from a NumPy array or list only if the
    ``NumPy`` package is installed.

    The value argument is not required when using ``copy_from``. A value can be given
    to override the value from the copy.

    Implicit conversion from Quantity to float is only allowed if the operand is
    of quantity type angle or dimensionless.

    Parameters
    ----------
    value : int, float, list, np.array
        Real value of the quantity.
    units : str, Unit, optional
        Initializes the quantity's units using a string or ``Unit`` instance.
    quantity_table : dict[str, int], optional
        Initializes the quantity's units using the quantity table.
    dimensions : Dimensions, optional
        Initializes the quantity's units in SI using a ``Dimensions`` instance.
    copy_from : Quantity, optional
        An existing ``Quantity`` instance.

    Attributes
    ----------
    value
    units
    dimensions
    is_dimensionless
    """

    _chosen_units: ClassVar[list[Unit]] = []

    if TYPE_CHECKING:

        @overload
        def __new__(
            cls,
            value: _ArrayInput,
            units: Unit | UnitKey | str | None = None,
        ) -> Quantity[Vector]: ...

        @overload
        def __new__(
            cls,
            value: float,
            units: Unit | UnitKey | str | None = None,
        ) -> Quantity[float]: ...

        @overload
        def __new__(
            cls,
            value: _ArrayInput,
            *,
            dimensions: Dimensions,
        ) -> Quantity[Vector]: ...

        @overload
        def __new__(
            cls,
            value: float,
            *,
            dimensions: Dimensions,
        ) -> Quantity[float]: ...

        @overload
        def __new__(
            cls,
            value: _ArrayInput,
            *,
            quantity_table: Mapping[QuantityKey, float],
        ) -> Quantity[Vector]: ...

        @overload
        def __new__(
            cls,
            value: float,
            *,
            quantity_table: Mapping[QuantityKey, float],
        ) -> Quantity[float]: ...

        @overload
        def __new__(
            cls,
            *,
            copy_from: "Quantity[ValT]",
        ) -> Quantity[ValT]: ...

        @overload
        def __new__(
            cls,
            value: _ArrayInput,
            *,
            copy_from: "Quantity",
        ) -> Quantity[Vector]: ...

        @overload
        def __new__(
            cls,
            value: float,
            *,
            copy_from: "Quantity",
        ) -> Quantity[float]: ...

        # Extra keyword arguments are stored in ``extra_fields``.
        @overload
        def __new__(
            cls,
            value: _ArrayInput,
            units: Unit | UnitKey | str | None = None,
            **extra_fields: Any,
        ) -> Quantity[Vector]: ...

        @overload
        def __new__(
            cls,
            value: float,
            units: Unit | UnitKey | str | None = None,
            **extra_fields: Any,
        ) -> Quantity[float]: ...

    # types here are intentionally broad because we need __new__ to handle the overloads
    def __init__(
        self,
        value: float | _ArrayInput | None = None,
        units: Unit | str | None = None,
        *,
        quantity_table: Mapping[QuantityKey, float] | None = None,
        dimensions: Dimensions | None = None,
        copy_from: Quantity | None = None,
        **kwargs: Any,
    ):
        if (
            (units and quantity_table)
            or (units and dimensions)
            or (quantity_table and dimensions)
        ):
            raise ExcessiveParameters()

        self._value: float | Vector | npt.NDArray[np.integer]
        self.unit = units

        if copy_from:
            if value:
                units = copy_from.units
            else:
                units = copy_from.units
                value = copy_from.value
        elif value is None:
            raise InsufficientArguments()

        if not isinstance(value, (float, int)):
            if isinstance(value, str):
                raise TypeError("value should be either float, int or [float, int].")
            if _array:
                if isinstance(value, _array.ndarray):
                    self._value = value
                else:
                    self._value = _array.array(value)
            elif not _array:
                raise NumPyRequired()
        else:
            self._value = float(value)

        if quantity_table:
            units = Unit(table=quantity_table)

        if dimensions:
            units = Unit(dimensions=dimensions)

        if not isinstance(units, Unit):
            units = Unit(units)

        min_value: float | np.floating[Any]
        if isinstance(value, (int, float)):
            min_value = value
        else:
            # Non-scalar values were converted to an array above.
            values = cast("Vector", self._value)
            if values.size == 0:
                # An empty array has no values below absolute zero.
                min_value = 0.0
            elif values.ndim != 1:
                # Multidimensional arrays (and 0-d values) cannot use the builtin min().
                min_value = values.min()
            else:
                min_value = min(values)
        # Convert min_value to float for comparison to avoid type checker issues
        # Skip conversion for complex numbers to avoid warnings
        min_val_float: float = 0.0
        try:
            if not isinstance(min_value, complex):
                min_val_float = float(min_value)
        except (TypeError, ValueError):
            pass

        # Values below absolute zero are only meaningful as temperature differences.
        min_allowed = units.min_absolute_value
        if min_allowed is not None and min_val_float < min_allowed:
            units = units.to_temperature_difference()

        self._unit = units

        for unit in self._chosen_units:
            if unit.name != units.name and self.dimensions == unit.dimensions:
                self._value = self.to(unit).value
                self._unit = unit

        self.extra_fields = kwargs

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize the quantity to a dictionary of built-in Python types.

        The dictionary contains ``"value"`` (a float, or nested lists for arrays),
        ``"units"`` (the unit name), and any extra fields given to the
        constructor. Custom units that are only defined in a
        :class:`~ansys.units.UnitRegistry` also include a ``"unit_definition"``.

        This is the format used by the pydantic integration. For JSON, use a
        pydantic model (or ``pydantic.TypeAdapter(Quantity)``), or
        ``json.dumps(quantity.to_dict())`` without pydantic. Pydantic writes NaN
        and infinity as ``null`` by default; set
        ``model_config = ConfigDict(ser_json_inf_nan="constants")`` to keep them.

        Examples
        --------
        >>> Quantity(5, "m s^-1").to_dict()
        {'value': 5.0, 'units': 'm s^-1'}
        """
        from ansys.units import serialization

        return serialization.quantity_to_dict(self)

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], registry: UnitRegistry | None = None
    ) -> Quantity:
        """
        Create a quantity from a dictionary written by :meth:`to_dict`.

        Parameters
        ----------
        data : dict
            Serialized quantity. Keys other than ``"value"``, ``"units"`` and
            ``"unit_definition"`` become extra fields.
        registry : UnitRegistry, optional
            Registry used to resolve the unit name. Defaults to the application
            registry (see :func:`~ansys.units.set_application_registry`).
        """
        from ansys.units import serialization

        return serialization.quantity_from_dict(data, registry)

    @classmethod
    def from_string(cls, text: str, registry: UnitRegistry | None = None) -> Quantity:
        """
        Parse a quantity from its string representation.

        Accepts the output of ``str(quantity)``, such as ``"5.0 m s^-1"`` or
        ``"[1. 2. 3.] kg"``. Unit expressions such as ``"3 m/s"`` or
        ``"4 kg/(m s)"`` are also accepted, as is bracketed notation such as
        ``"5 [m s^-1]"`` (see ``format(quantity, "bracket")``). Summarized NumPy
        output (containing ``...``) cannot be parsed.

        Parameters
        ----------
        text : str
            String representation.
        registry : UnitRegistry, optional
            Registry used to resolve the unit name.

        Examples
        --------
        >>> Quantity.from_string("5.0 m s^-1")
        Quantity(5.0, "m s^-1")
        """
        from ansys.units import serialization

        return serialization.quantity_from_string(text, registry)

    @classmethod
    def preferred_units(
        cls, units: Sequence[Unit | UnitKey], remove: bool = False
    ) -> None:
        """
        Add or remove preferred units.

        Quantities are automatically converted to preferred units when the
        quantity is initialized. Conversion is always carried out if the base
        units are consistent with the preferred units.

        Each preferred unit must have unique dimensions. To override units with
        the same dimensions, the original must first be removed.

        Parameters
        ----------
        units : list
            A list of units to be added or removed.
        remove : bool
            Specify if the units should be removed.
        """
        for unit in units:
            if isinstance(unit, str):
                unit = Unit(units=unit)
            if remove and unit in cls._chosen_units:
                cls._chosen_units.remove(unit)
            elif not remove:
                for chosen_unit in cls._chosen_units:
                    if chosen_unit.dimensions == unit.dimensions:
                        raise RequiresUniqueDimensions(unit, chosen_unit)
                cls._chosen_units.append(unit)

    @property
    def value(self) -> ValT:
        """Value in contained units."""
        return cast("ValT", self._value)

    @property
    def units(self) -> Unit:
        """The quantity's units."""
        return self._unit

    @property
    def dimensions(self) -> Dimensions:
        """The quantity's dimensions."""
        return self._unit.dimensions

    @property
    def is_dimensionless(self) -> bool:
        """True if the quantity is dimensionless."""
        return not bool(self.dimensions)

    @property
    def shape(self) -> tuple[int, ...]:
        """Shape of the quantity's value (``()`` for a scalar)."""
        return tuple(getattr(self._value, "shape", ()))

    @property
    def ndim(self) -> int:
        """Number of dimensions of the quantity's value."""
        return len(self.shape)

    @property
    def size(self) -> int:
        """Number of elements in the quantity's value."""
        return int(getattr(self._value, "size", 1))

    def to(
        self,
        to_units: Unit | str,
        *,
        reference: Quantity | None = None,
    ) -> "Quantity[ValT]":
        """
        Perform quantity conversions.

        Parameters
        ----------
        to_units : Unit or str
            Desired unit to convert to.
        reference : Quantity, optional
            Absolute pressure at ambient conditions, such as ``Quantity(101325, "Pa")``.
            Required only when converting between a gauge pressure and an absolute
            pressure. It is ignored for all other conversions.

        Returns
        -------
        Quantity
            Quantity instance in the desired units.

        Raises
        ------
        PressureReferenceError
            If a gauge pressure conversion has no valid ``reference``, or if the
            conversion is between a gauge pressure and a pressure difference.
        TypeError
            If ``reference`` is not a ``Quantity``.

        Examples
        --------
        >>> speed_si = Quantity(value=5, units="m s^-1")
        >>> speed_bt = speed_si.to("ft s^-1")
        >>> gauge = Quantity(10, "psi_g")
        >>> absolute = gauge.to("psi_a", reference=Quantity(14.7, "psi_a"))
        """

        if not isinstance(to_units, Unit):
            to_units = Unit(units=to_units)

        if self.dimensions != to_units.dimensions:
            raise IncompatibleDimensions(from_unit=self.units, to_unit=to_units)

        si_value = self._pressure_reference_si_value(to_units, reference)

        # Retrieve all SI required SI data and perform conversion
        new_value = (si_value / to_units.si_scaling_factor) - to_units.si_offset

        return cast(Quantity[ValT], Quantity(value=new_value, units=to_units))

    def _pressure_reference_si_value(
        self, to_units: Unit, reference: Quantity | None
    ) -> ValT:
        """
        Get this quantity's SI value shifted to the reference of ``to_units``.

        Gauge pressures are shifted by the absolute ``reference`` pressure, so ``gauge +
        reference`` gives absolute pressure. Other conversions are unshifted.
        """
        si_value = get_si_value(self)
        source_ref = self.units.pressure_reference
        target_ref = to_units.pressure_reference
        if source_ref == target_ref or "gauge" not in (source_ref, target_ref):
            return si_value
        if "difference" in (source_ref, target_ref):
            raise PressureReferenceError(
                f"Cannot convert between gauge pressure '{self.units.name}' and "
                + f"pressure difference '{to_units.name}'."
            )
        if reference is None:
            raise PressureReferenceError(
                f"Converting between '{self.units.name}' and '{to_units.name}' "
                + "requires a reference. Pass an absolute pressure with "
                + "`reference=`, for example `reference=Quantity(101325, 'Pa')`."
            )
        reference = _require_quantity_reference(reference)
        if reference.units.pressure_reference is not None or (
            reference.dimensions != self.dimensions
        ):
            raise PressureReferenceError(
                f"Reference '{reference.units.name}' must be an absolute pressure."
            )
        reference_si = get_si_value(reference)
        if source_ref == "gauge":
            return cast("ValT", si_value + reference_si)
        return cast("ValT", si_value - reference_si)

    def compatible_units(self) -> set[str]:
        """
        Get all units with the same dimensions.

        Returns
        -------
        set
            A set of unit objects.
        """
        return self.units.compatible_units()

    def convert(
        self,
        system: UnitSystem,
        preferred_units: PreferredUnits | PreferredUnitInput = None,
    ) -> Quantity:
        """
        Convert a quantity into the unit system.

        Parameters
        ----------
        system : UnitSystem
            Unit system to convert to.
        preferred_units : PreferredUnits, optional
            Conversion policy deciding which named derived unit to emit for
            matching dimensions, instead of the expanded base-unit expression.
            A plain unit or sequence of units is wrapped in a
            :class:`~ansys.units.preferred_units.PreferredUnits`
            automatically.

        Returns
        -------
        Quantity
            Quantity object converted into the unit system.

        Examples
        --------
        >>> ur = UnitRegistry()
        >>> speed_si = Quantity(value=5, units= ur.m / ur.s)
        >>> bt = UnitSystem(system="BT")
        >>> speed_bt = speed_si.convert(bt)
        """
        new_unit = self.units.convert(system, preferred_units=preferred_units)

        return self.to(to_units=new_unit)

    def _relative_unit_check(
        self,
        _other: Quantity[ValT] | float,
        r_add_sub: bool,
        op: Callable[[Any, Any], Any] = operator.add,
    ) -> Quantity[ValT]:
        """
        Checks relative units for temperature differences.

        Parameters
        ----------
        other : float, int, Quantity
            The value to be added or subtracted to self.
        r_add_sub : bool
            Whether called in __radd__ or __rsub__.
        op : operator, optional
            The operation being performed. Default is addition.

        Returns
        -------
        Quantity
            Quantity instance changed to or from relative units.
        """
        other = _other if isinstance(_other, Quantity) else Quantity(_other)

        lhs, rhs = (other, self) if r_add_sub else (self, other)
        pressure_result = _pressure_reference_arithmetic(
            lhs, rhs, subtract=op is not operator.add
        )
        if pressure_result is not None:
            return cast(Quantity[ValT], pressure_result)

        # Checks the temperatures at the unit level.
        new_units, other_units = op(self.units, other.units) or (
            self.units,
            other.units,
        )

        # If value does not equal relative units, use the corrected absolute units.
        if other.units.dimensions != other_units.dimensions:
            value = other.to(new_units).value
        # If both values are temperatures, use the corrected relative units.
        elif other.units.dimensions != self.units.dimensions:
            value = other.to(other_units).value
        else:
            value = (
                other.to(other_units).value if r_add_sub else other.to(self.units).value
            )

        new_value = op(self.value, value)
        return cast(
            Quantity[ValT],
            Quantity(value=new_value, units=other_units if r_add_sub else new_units),
        )

    def __float__(self: Quantity[float]) -> float:
        base_dims = BaseDimensions
        dims = Dimensions
        if self.dimensions in [
            dims(),
            dims(dimensions={base_dims.ANGLE: 1.0}),
            dims(dimensions={base_dims.SOLID_ANGLE: 1.0}),
        ]:
            return get_si_value(self)
        raise ValueError(
            "Cannot convert to a float as the Quantity is not dimensionless or a (solid) angle"
        )

    if TYPE_CHECKING:

        def __iter__(self: Quantity[Vector]) -> Iterator[Quantity[float]]: ...

    def __bool__(self) -> Literal[True]:
        return True

    def __len__(self: Quantity[Vector]) -> int:
        return len(self.value)

    def __getitem__(self: Quantity[Vector], idx: Any) -> Quantity[Any]:
        raw: Any = self.value
        item: Any = raw[idx]
        if getattr(item, "ndim", 0) == 0:
            item = float(item)
        return Quantity(value=item, units=self.units)

    def __array_ufunc__(
        self, ufunc: np.ufunc, method: str, *inputs: Any, **kwargs: Any
    ) -> Any:
        """
        Support NumPy ufuncs with automatic unit handling.

        Unit-preserving functions (for example ``np.maximum``) convert all operands
        to the units of the first one. Trigonometric functions require an angle or
        dimensionless argument, ``np.exp``/``np.log`` require a dimensionless
        argument, and ``np.sqrt``/``np.square``/``np.multiply``/``np.divide`` combine
        units. Unsupported ufuncs raise a ``TypeError``.
        """
        from ansys.units import _numpy_protocols

        return _numpy_protocols.array_ufunc(ufunc, method, inputs, kwargs)

    def __array_function__(
        self,
        func: Callable[..., Any],
        types: Collection[type],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> Any:
        """
        Support NumPy functions such as ``np.mean`` and ``np.concatenate``.

        Unsupported functions raise a ``TypeError``.
        """
        from ansys.units import _numpy_protocols

        return _numpy_protocols.array_function(func, args, kwargs)

    def __str__(self) -> str:
        return f"{self.value} {self.units.name}"

    @override
    def __format__(self, format_spec: str) -> str:
        """
        Format the quantity.

        ``format(quantity, "bracket")`` returns bracketed notation such as ``"5.0 [m
        s^-1]"``, which :meth:`from_string` parses. A value format can follow
        ``bracket``, for example ``"bracket.3"``. Only scalar values are supported.
        """
        if not format_spec:
            return str(self)
        if not format_spec.startswith("bracket"):
            return super().__format__(format_spec)
        if not isinstance(self.value, Real):
            raise ValueError("Bracket notation supports only scalar values.")
        value_spec = format_spec[len("bracket") :]
        return f"{format(self.value, value_spec)} [{self.units.name}]"

    def __repr__(self) -> str:
        return f'Quantity({self.value}, "{self.units.name}")'

    def __pow__(self, other: float) -> Quantity["ValT"]:
        new_value = self.value**other
        new_units = self.units**other
        return cast("Quantity[ValT]", Quantity(value=new_value, units=new_units))

    @overload
    def __mul__(
        self: Quantity[float], other: "Quantity[float] | Unit | float"
    ) -> "Quantity[float]": ...

    @overload
    def __mul__(
        self: Quantity[float], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    @overload
    def __mul__(
        self: Quantity[Vector], other: "Quantity[Vector] | Unit | float"
    ) -> "Quantity[Vector]": ...

    @overload
    def __mul__(
        self: Quantity[Vector], other: "Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    def __mul__(
        self, other: "Quantity | Unit | float | Sequence[float] | Vector"
    ) -> "Quantity":
        if isinstance(other, Quantity):
            new_value = self.value * other.value
            new_units = self._unit * other._unit
            return Quantity(
                value=new_value,
                units=new_units,
            )
        if isinstance(other, Unit):
            base_quantity = Quantity(1, other)
            return self * base_quantity

        if isinstance(other, (float, int)):
            if self.units.has_offset:
                raise ProhibitedOffsetUnitOperation(self.units, "*")
            return Quantity(value=self.value * other, units=self.units)
        if _array and isinstance(other, (Sequence, _array.ndarray)):
            if self.units.has_offset:
                raise ProhibitedOffsetUnitOperation(self.units, "*")
            return Quantity(value=self.value * _array.array(other), units=self.units)
        return NotImplemented

    __rmul__ = __mul__

    def __matmul__(
        self: Quantity[Vector], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity":
        if _array is None or not self._is_matmul_operand(other):
            return NotImplemented
        # Use the np.matmul handler so units and offset checks match __array_ufunc__.
        from ansys.units import _numpy_protocols

        return _numpy_protocols.array_ufunc(
            _array.matmul, "__call__", (self, other), {}
        )

    def __rmatmul__(
        self: Quantity[Vector], other: "Sequence[float] | Vector"
    ) -> "Quantity":
        if _array is None or not self._is_matmul_operand(other):
            return NotImplemented
        from ansys.units import _numpy_protocols

        return _numpy_protocols.array_ufunc(
            _array.matmul, "__call__", (other, self), {}
        )

    @staticmethod
    def _is_matmul_operand(other: object) -> bool:
        return bool(_array) and (
            isinstance(other, (Quantity, _array.ndarray))
            or (isinstance(other, Sequence) and not isinstance(other, str))
        )

    @overload
    def __truediv__(
        self: Quantity[float], other: "Quantity[float] | Unit | float"
    ) -> "Quantity[float]": ...

    @overload
    def __truediv__(
        self: Quantity[float], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    @overload
    def __truediv__(
        self: Quantity[Vector], other: "Quantity[float] | Unit | float"
    ) -> "Quantity[Vector]": ...

    @overload
    def __truediv__(
        self: Quantity[Vector], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    def __truediv__(
        self, other: "Quantity | Unit | float | Sequence[float] | Vector"
    ) -> "Quantity":
        if isinstance(other, Quantity):
            new_value = self.value / other.value
            new_units = self._unit / other._unit
            return Quantity(
                value=new_value,
                units=new_units,
            )

        if isinstance(other, Unit):
            base_quantity = Quantity(1, other)
            return self / base_quantity

        if isinstance(other, (float, int)):
            if self.units.has_offset:
                raise ProhibitedOffsetUnitOperation(self.units, "/")
            return Quantity(value=self.value / other, units=self._unit)
        if _array and isinstance(other, (Sequence, _array.ndarray)):
            if self.units.has_offset:
                raise ProhibitedOffsetUnitOperation(self.units, "/")
            return Quantity(value=self.value / other, units=self._unit)
        return NotImplemented

    @overload
    def __rtruediv__(
        self: Quantity[float], other: "Quantity[float] | Unit | float"
    ) -> "Quantity[float]": ...

    @overload
    def __rtruediv__(
        self: Quantity[float], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    @overload
    def __rtruediv__(
        self: Quantity[Vector], other: "Quantity[float] | Unit | float"
    ) -> "Quantity[Vector]": ...

    @overload
    def __rtruediv__(
        self: Quantity[Vector], other: "Quantity[Vector] | Sequence[float] | Vector"
    ) -> "Quantity[Vector]": ...

    def __rtruediv__(
        self, other: "Quantity | Unit | float | Sequence[float] | Vector"
    ) -> "Quantity":
        return Quantity(other, "") / self

    @overload
    def __add__(
        self: "Quantity[float]", other: "Quantity[float]"
    ) -> "Quantity[float]": ...

    @overload
    def __add__(
        self: "Quantity[Vector]", other: "Quantity[Vector]"
    ) -> "Quantity[Vector]": ...

    def __add__(self, other: "Quantity[ValT]") -> "Quantity[ValT]":
        return self._relative_unit_check(other, r_add_sub=False)

    @overload
    def __radd__(
        self: "Quantity[float]", other: "Quantity[float]"
    ) -> "Quantity[float]": ...

    @overload
    def __radd__(
        self: "Quantity[Vector]", other: "Quantity[Vector]"
    ) -> "Quantity[Vector]": ...

    def __radd__(self, other: "Quantity[ValT]") -> "Quantity[ValT]":
        return self._relative_unit_check(other, r_add_sub=True)

    @overload
    def __sub__(
        self: "Quantity[float]", other: "Quantity[float]"
    ) -> "Quantity[float]": ...

    @overload
    def __sub__(
        self: "Quantity[Vector]", other: "Quantity[Vector]"
    ) -> "Quantity[Vector]": ...

    def __sub__(self, other: "Quantity[ValT]") -> "Quantity[ValT]":
        return self._relative_unit_check(other, r_add_sub=False, op=operator.sub)

    @overload
    def __rsub__(
        self: "Quantity[float]", other: "Quantity[float]"
    ) -> "Quantity[float]": ...

    @overload
    def __rsub__(
        self: "Quantity[Vector]", other: "Quantity[Vector]"
    ) -> "Quantity[Vector]": ...

    def __rsub__(self, other: "Quantity[ValT]") -> "Quantity[ValT]":
        return self._relative_unit_check(
            other, r_add_sub=True, op=lambda a, b: b - a
        )  # op.rsub doesn't exist

    def __neg__(self) -> Quantity[ValT]:
        return cast("Quantity[ValT]", Quantity(-self.value, self._unit))

    def __abs__(self) -> Quantity[ValT]:
        return cast("Quantity[ValT]", Quantity(abs(self.value), self._unit))

    def validate_matching_dimensions(self, other: object) -> None:
        """Validates dimensions of quantities."""
        if isinstance(other, Quantity) and (self.dimensions != other.dimensions):
            raise IncompatibleDimensions(from_unit=self.units, to_unit=other.units)
        if (
            isinstance(other, Quantity)
            and self.units.pressure_reference != other.units.pressure_reference
            and "gauge"
            in (self.units.pressure_reference, other.units.pressure_reference)
        ):
            raise ProhibitedPressureReferenceOperation(
                self.units, other.units, "compared with"
            )
        elif (
            (not self.is_dimensionless)
            and (not isinstance(other, Quantity))
            and isinstance(other, (float, int))
        ):
            raise IncompatibleQuantities(self, other)

    def _compute_single_value_comparison(
        self, other: object, op: Callable[[Any, Any], bool]
    ) -> bool:
        """Compares quantity values."""
        if self.is_dimensionless:
            return op(get_si_value(self), other)
        return op(get_si_value(self), get_si_value(cast("Quantity", other)))

    def __gt__(self, other: Quantity) -> bool:
        self.validate_matching_dimensions(other)
        return self._compute_single_value_comparison(other, op=operator.gt)

    def __ge__(self, other: Quantity) -> bool:
        self.validate_matching_dimensions(other)
        return self._compute_single_value_comparison(other, op=operator.ge)

    def __lt__(self, other: Quantity) -> bool:
        self.validate_matching_dimensions(other)
        return self._compute_single_value_comparison(other, op=operator.lt)

    def __le__(self, other: Quantity) -> bool:
        self.validate_matching_dimensions(other)
        return self._compute_single_value_comparison(other, op=operator.le)

    def __eq__(self, other: object) -> bool:
        self.validate_matching_dimensions(other)
        if all(
            (
                isinstance(self.value, float),
                any(
                    (
                        isinstance(x, float)
                        for x in (other, getattr(other, "value", None))
                    )
                ),
            )
        ):
            return self._compute_single_value_comparison(other, op=operator.eq)
        # array-based equality: guard types and cast for numpy.typing
        if _array and isinstance(other, Quantity):
            if isinstance(self.value, _array.ndarray) and isinstance(
                other.value, _array.ndarray
            ):
                self_arr = cast("Quantity[Vector]", self)
                other_arr = cast("Quantity[Vector]", other)
                a1 = get_si_value(self_arr)
                a2 = get_si_value(other_arr)
                return bool(_array.array_equal(a1, a2))
        return False

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source_type: Any, handler: Any
    ) -> core_schema.CoreSchema:
        """Define the pydantic core schema for QuantityPydanticAdapter."""

        def validate_quantity_type(obj: object) -> Quantity:
            if isinstance(obj, cls):
                return obj
            # Pydantic reports ValueError (not TypeError) as a ValidationError.
            if not isinstance(obj, dict):
                raise ValueError("Expected a dict or Quantity instance.")
            try:
                return cls.from_dict(cast("dict[str, Any]", obj))
            except TypeError as error:
                raise ValueError(str(error)) from error

        def serialize(instance: Quantity) -> dict[str, Any]:
            return instance.to_dict()

        if _core_schema is None:
            raise PydanticRequired()

        return _core_schema.no_info_plain_validator_function(
            validate_quantity_type,
            json_schema_input_schema=_core_schema.model_fields_schema(
                {
                    "value": _core_schema.list_schema(
                        items_schema=_core_schema.float_schema()
                    ),
                    "units": _core_schema.str_schema(),
                },
                extras_schema=_core_schema.any_schema(),
            ),
            serialization=_core_schema.plain_serializer_function_ser_schema(
                serialize, return_schema=_core_schema.dict_schema()
            ),
        )


def get_si_value(quantity: Quantity[ValT]) -> ValT:
    """Returns a quantity's value in SI units."""

    def _convert(value: float, offset: float, factor: float) -> float:
        return float((value + offset) * factor)

    if isinstance(quantity.value, float):
        return _convert(
            quantity.value, quantity.units.si_offset, quantity.units.si_scaling_factor
        )
    if _array and isinstance(quantity.value, _array.ndarray):
        offset = quantity.units.si_offset
        factor = quantity.units.si_scaling_factor
        return cast(
            "ValT", _array.asarray((quantity.value + offset) * factor, dtype=float)
        )
    raise ValueError(
        (
            "quantity cannot be converted to a meaningful SI representation. "
            "Perhaps you didn't install numpy"
        )
    )


def _require_quantity_reference(reference: object) -> Quantity:
    """Return ``reference`` as a Quantity, rejecting other types at runtime."""
    if not isinstance(reference, Quantity):
        raise TypeError(
            "`reference` must be a Quantity, for example "
            + f"`reference=Quantity(101325, 'Pa')`, not {type(reference).__name__}."
        )
    return reference


def _pressure_reference_arithmetic(
    lhs: Quantity, rhs: Quantity, subtract: bool
) -> Quantity | None:
    """
    Apply the gauge and absolute pressure rules to ``lhs`` +/- ``rhs``.

    Returns ``None`` when neither operand is a gauge pressure with matching
    dimensions, so the caller uses the standard arithmetic path.

    Rules:
    - gauge - gauge gives a pressure difference.
    - gauge +/- difference gives a gauge pressure in the gauge operand's units.
      Subtracting a gauge from a difference is not allowed.
    - gauge + gauge and any gauge combined with an absolute pressure are not allowed.
    """
    lhs_ref = lhs.units.pressure_reference
    rhs_ref = rhs.units.pressure_reference
    if "gauge" not in (lhs_ref, rhs_ref) or lhs.dimensions != rhs.dimensions:
        return None

    lhs_si = get_si_value(lhs)
    rhs_si = get_si_value(rhs)
    if lhs_ref == "gauge" and rhs_ref == "gauge" and subtract:
        difference = lhs.units.to_pressure_difference()
        return Quantity(
            value=(lhs_si - rhs_si) / difference.si_scaling_factor, units=difference
        )

    if {lhs_ref, rhs_ref} == {"gauge", "difference"} and (
        lhs_ref == "gauge" or not subtract
    ):
        result_units = lhs.units if lhs_ref == "gauge" else rhs.units
        si_value = lhs_si - rhs_si if subtract else lhs_si + rhs_si
        return Quantity(
            value=si_value / result_units.si_scaling_factor, units=result_units
        )

    raise ProhibitedPressureReferenceOperation(
        lhs.units, rhs.units, "-" if subtract else "+"
    )


class ExcessiveParameters(ValueError):
    """Raised when excessive parameters are provided."""

    def __init__(self):
        super().__init__("Quantity only accepts one of the following parameters: \
            (units) or (quantity_table) or (dimensions).")


class InsufficientArguments(ValueError):
    """Raised when insufficient arguments are provided."""

    def __init__(self):
        super().__init__("Requires at least one 'value' or 'copy_from' argument.")


class IncompatibleDimensions(ValueError):
    """Raised when dimensions are incompatible."""

    def __init__(self, from_unit: Unit, to_unit: Unit):
        super().__init__(
            f"`{from_unit.name}` and `{to_unit.name}` have incompatible dimensions."
        )


class IncompatibleValue(ValueError):
    """Raised when an incompatible value is provided."""

    def __init__(self, value: object):
        super().__init__(f"`{value}` is incompatible with the current quantity object.")


class IncompatibleQuantities(ValueError):
    """Raised when quantities are incompatible."""

    def __init__(self, q1: object, q2: object):
        super().__init__(f"'{q1}' and '{q2}' are incompatible.")


class NumPyRequired(ModuleNotFoundError):
    """Raised when NumPy is unavailable."""

    def __init__(self):
        super().__init__("To use NumPy arrays and lists install NumPy.")


class DimensionlessArgumentRequired(ValueError):
    """Raised when a NumPy function requires a dimensionless (or angle) argument."""

    def __init__(self, function_name: str, units: Unit, angle: bool = False):
        expected = "dimensionless or angle" if angle else "dimensionless"
        super().__init__(
            f"'{function_name}' requires a {expected} argument, but got '{units.name}'."
        )


class PydanticRequired(ModuleNotFoundError):
    """Raised when pydantic or pydantic_core is unavailable."""

    def __init__(self):
        super().__init__(
            "To use pydantic features, install it using 'pip install ansys-units[additional]'."
        )


class InvalidFloatUsage(FloatingPointError):
    """Raised when float is unsupported for given type of quantity."""

    def __init__(self):
        super().__init__(
            "Only dimensionless quantities and angles can be used as a float."
        )


class RequiresUniqueDimensions(ValueError):
    """Raised when two units with the same dimensions are added to the chosen units."""

    def __init__(self, unit: Unit, other_unit: Unit):
        super().__init__(
            f"For '{unit.name}' to be added '{other_unit.name}' must be removed."
        )


if TYPE_CHECKING:
    # matplotlib's converter interface has no type information.
    _ConverterBase = object
else:
    _ConverterBase = _ci


class QuantityConverter(_ConverterBase):
    """Convert quantities for plotting with matplotlib."""

    @staticmethod
    def convert(
        value: Quantity | Sequence[Quantity], _unit: object, _axis: object
    ) -> object:
        if isinstance(value, Quantity):
            return value._value
        else:
            return [quantity._value for quantity in value]

    @staticmethod
    def axisinfo(unit: object, _axis: object) -> object:
        return _ai(label=unit) if _ai else None

    @staticmethod
    def default_units(x: Quantity | Sequence[Quantity], _axis: object) -> object:
        "Return the default unit for x or None"
        if isinstance(x, Quantity):
            attr = getattr(x, "unit", None)
        else:
            attr = getattr(x[0], "unit", None)
        return cast(object, attr.name if isinstance(attr, Unit) else attr)


_registry[Quantity] = QuantityConverter()
