.. _pressure:

==================================
Gauge and absolute pressure
==================================

Pressure can be measured from a perfect vacuum (*absolute* pressure) or from the
ambient pressure (*gauge* pressure). PyAnsys Units provides separate units for
each, along with units for pressure differences.

- Absolute pressure units, such as ``Pa``, ``bar``, and ``psi``, are measured
  from a perfect vacuum. The explicit forms ``Pa_a``, ``bar_a``, and ``psi_a`` are
  also absolute.
- Gauge pressure units, such as ``Pa_g``, ``bar_g``, and ``psi_g``, are measured
  relative to ambient pressure. Prefixed forms, such as ``kPa_g``, are also gauge
  pressures.
- Pressure difference units, such as ``delta_Pa``, ``delta_bar``, and
  ``delta_psi``, are the difference between two pressures.

Gauge and absolute units are told apart by their names. The unit's
``pressure_reference`` property reports which kind a unit is:

.. code:: python

    from ansys.units import Quantity, Unit

    Unit("psi_g").pressure_reference  # "gauge"
    Unit("psi_a").pressure_reference  # None (absolute)
    Unit("delta_psi").pressure_reference  # "difference"

Writing the suffix as a separate term, such as ``Pa g`` or ``psi a``, is rejected by
``Unit``, ``Quantity``, and ``Quantity.from_string``. Use ``Pa_g`` or ``psi_g`` instead.

Convert gauge and absolute pressures
------------------------------------

Converting between a gauge pressure and an absolute pressure requires the
ambient pressure as a ``reference``. The reference must be an absolute pressure
with the same dimensions. Pass it as a keyword argument:

.. code:: python

    from ansys.units import Quantity

    gauge = Quantity(10, "psi_g")
    gauge.to("psi_a", reference=Quantity(14.7, "psi_a"))  # approximately 24.7 psi_a

    Quantity(200000, "Pa").to(
        "bar_g", reference=Quantity(1, "bar")
    )  # Quantity(1.0, "bar_g")

Conversions between units with the same reference, such as ``bar_g`` to ``kPa_g``,
do not need a reference:

.. code:: python

    Quantity(1, "bar_g").to("kPa_g")  # Quantity(100.0, "kPa_g")

A gauge pressure can't be converted to a pressure difference, which raises
``PressureReferenceError``. To get the difference unit with the same scale, use
``to_pressure_difference()``:

.. code:: python

    Unit("psi_g").to_pressure_difference()  # Unit("delta_psi")
    Unit("kPa_g").to_pressure_difference()  # Unit("delta_Pa")

Arithmetic with gauge pressures
-------------------------------

The result of addition and subtraction depends on the references of the operands:

- Subtracting one gauge pressure from another gives a pressure difference.
- Adding a pressure difference to a gauge pressure, or subtracting one from it,
  gives a gauge pressure in the units of the gauge operand.

.. code:: python

    from ansys.units import Quantity

    Quantity(20, "psi_g") - Quantity(10, "psi_g")  # Quantity(10.0, "delta_psi")
    Quantity(10, "psi_g") + Quantity(5, "delta_psi")  # Quantity(15.0, "psi_g")
    Quantity(5, "delta_psi") + Quantity(10, "psi_g")  # Quantity(15.0, "psi_g")

Other combinations of gauge and absolute pressures raise a
``ProhibitedPressureReferenceOperation`` error. For example, adding two gauge
pressures or adding a gauge pressure to an absolute pressure is not allowed:

.. code:: python

    Quantity(10, "psi_g") + Quantity(
        10, "psi_g"
    )  # raises ProhibitedPressureReferenceOperation
    Quantity(10, "psi_g") + Quantity(
        10, "psi_a"
    )  # raises ProhibitedPressureReferenceOperation

Comparisons follow the same rule. Gauge pressures can be compared with other gauge
pressures, but comparing a gauge pressure with an absolute pressure or with a
pressure difference raises ``ProhibitedPressureReferenceOperation``. Convert the
absolute pressure to gauge first, using ``reference``.

Errors
------

- ``PressureReferenceError`` is raised when a required ``reference`` is missing or
  is not an absolute pressure, or when a gauge pressure is converted to a pressure
  difference.
- ``ProhibitedPressureReferenceOperation`` is raised when an arithmetic operation
  or comparison mixes gauge pressure with an incompatible pressure.
- ``UnitExpressionError`` is raised when a gauge or absolute suffix is written as a
  separate term, such as ``Pa g``.
