.. _strings:

==================
Unit string format
==================

PyAnsys Units supports specifying units as strings for many input parameters and
can also provide string representations of units. The basic form of a unit
string follows this convention:

.. code::

    <multiplier prefix>[unit]<^exponent>

where

- ``multiplier prefix`` is optional and must be one of the prefixes defined on
  package initialization such as ``k``, ``M`` or ``c``.
- ``unit`` must be one of the base or derived units as defined in the
  ``UnitRegistry``.
- ``exponent`` is optional and must be preceded by the caret ``^`` symbol followed
  by the numerical exponent.

More complex unit strings can be built up by concatenation of these basic strings
with spaces in between. Spaces between the substrings indicate that the units
are multiplied together. Some examples are as follows:

.. code:: python

    accel_mps = "m s^-2.0"
    density = "kg m^-3.0"
    proportional_const = "ft s^-2.5 psi^-1.0"

Unit expressions
----------------

Units can also be written as expressions with ``/`` for division, ``*`` or ``·``
for multiplication, ``**`` or ``^`` for powers, and parentheses for grouping.
Expressions are converted to the canonical ``term^exponent`` form, so
``Quantity(2.0, "W/(m^2 K)")`` has the units ``W m^-2 K^-1``.

.. code:: python

    from ansys.units import Quantity

    Quantity(3.0, "m/s").units.name  # "m s^-1"
    Quantity(3.0, "kg/(m s)").units.name  # "kg m^-1 s^-1"
    Quantity(3.0, "W/m^2/K").units.name  # "W m^-2 K^-1"
    Quantity(3.0, "(m s^-1)^2").units.name  # "m^2 s^-2"
    Quantity(3.0, "1/s").units.name  # "s^-1"

The following precedence rules apply:

- A ``/`` divides only the factor that follows it. ``a/b/c`` means
  ``a b^-1 c^-1``, and ``a/b c`` means ``a b^-1 c``.
- A group in parentheses is divided as a whole, so ``a/(b c)`` means
  ``a b^-1 c^-1``.
- A power applies to the unit or group immediately before it, so ``m/s^2``
  means ``m s^-2``.
- Spaces, ``*`` and ``·`` all mean multiplication.
- A bare number can be used only as ``1``, for example ``1/s``.

Strings that contain none of the characters ``/ * · ( )`` are read exactly as
before.

Malformed expressions raise ``UnitExpressionError``, a ``ValueError``. Its
``position`` and ``token`` attributes locate the problem, for example:

.. code:: python

    Quantity(1.0, "m/(s")  # UnitExpressionError: unmatched '(' at position 2

Unknown unit names raise ``UnconfiguredUnit``. Its ``token`` attribute is the
unknown name, and ``suggestions`` lists similar known names, for example
``("kelvin",)`` for ``"kelvn"``. Inside an expression, ``position`` and
``expression`` also locate the name:

.. code:: python

    Quantity(
        1.0, "m/kelvn"
    )  # UnconfiguredUnit: `kelvn` is an unconfigured unit at position 2 in 'm/kelvn'. Did you mean `kelvin`?

You can inspect the unit tests and documentation examples to see more usage of
unit strings.