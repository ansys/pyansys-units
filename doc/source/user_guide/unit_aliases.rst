.. _unit_aliases:

============
Unit aliases
============

PyAnsys Units supports **unit aliases**, allowing you to use shorthand or
alternative names for units. For example, you can write ``deg`` instead of
``degree``, ``meter`` instead of ``m``, or ``newton`` instead of ``N``.

Aliases resolve transparently to their canonical unit names during parsing,
so they work everywhere a unit string is accepted: ``Unit()``, ``Quantity()``,
compound unit strings, and conversions.

Built-in aliases
----------------

A set of common aliases is shipped out of the box in the ``cfg.yaml``
configuration file. Some examples:

.. list-table::
   :header-rows: 1
   :widths: 30 30

   * - Alias
     - Canonical unit
   * - ``deg``
     - ``degree``
   * - ``rad``
     - ``radian``
   * - ``sec``
     - ``s``
   * - ``meter`` / ``metre``
     - ``m``
   * - ``kilogram``
     - ``kg``
   * - ``foot`` / ``feet``
     - ``ft``
   * - ``newton``
     - ``N``
   * - ``pascal``
     - ``Pa``
   * - ``watt``
     - ``W``
   * - ``joule``
     - ``J``
   * - ``volt``
     - ``V``
   * - ``hertz``
     - ``Hz``
   * - ``liter`` / ``litre``
     - ``l``
   * - ``degC`` / ``°C`` / ``℃``
     - ``C``
   * - ``degF`` / ``°F`` / ``℉``
     - ``F``
   * - ``hr``
     - ``h``
   * - ``L``
     - ``l``
   * - ``Btu``
     - ``BTU``
   * - ``RPM``
     - ``rpm``
   * - ``kn``
     - ``knot``
   * - ``t`` (metric tonne)
     - ``tonne``
   * - ``poise``
     - ``P``

Engineering units
-----------------

The following units are also built in. Prefixes such as ``c`` work on them
(for example ``cP`` and ``cSt``):

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Unit
     - Definition
     - SI equivalent
   * - ``atm``
     - standard atmosphere
     - 101325 Pa
   * - ``Torr``
     - 1/760 atm
     - 133.322 Pa
   * - ``mmHg``
     - millimetre of mercury
     - 133.322 Pa
   * - ``inHg``
     - inch of mercury
     - 3386.389 Pa
   * - ``P``
     - poise, dynamic viscosity
     - 0.1 Pa s
   * - ``St``
     - stokes, kinematic viscosity
     - 1e-4 m^2 s^-1
   * - ``rpm``
     - revolutions per minute
     - 2π/60 rad s^-1
   * - ``mph``
     - miles per hour
     - 0.44704 m s^-1
   * - ``knot``
     - nautical mile per hour
     - 1852/3600 m s^-1
   * - ``kWh``
     - kilowatt-hour
     - 3.6e6 J
   * - ``kgf``
     - kilogram-force
     - 9.80665 N

Resolution order
----------------

When a term in a unit string is read, PyAnsys Units checks these in order:

1. An alias, which is replaced by its canonical unit name.
2. An exact base or derived unit name, such as ``ft`` (foot) or ``St``
   (stokes).
3. A prefix followed by a unit name, such as ``kPa`` or ``cSt``.

Because explicit names are checked first, existing strings keep their
meaning. For example, ``ft`` is foot and not femto-tonne, and ``St`` is stokes
and not ``S`` times ``t``.

Using aliases
-------------

Aliases can be used anywhere you would normally write a unit name:

.. code-block:: python

    from ansys.units import Unit, Quantity

    # Create a unit from an alias
    angle = Unit("deg")  # resolves to "degree"
    length = Unit("meter")  # resolves to "m"

    # Create quantities with aliases
    q = Quantity(90, "deg")  # 90.0 degree

    # Aliases work inside compound unit strings
    angular_vel = Unit("deg sec^-1")  # "degree s^-1"
    accel = Unit("meter sec^-2")  # "m s^-2"

    # Conversions work normally
    q_rad = Quantity(180, "deg").to("radian")

Alias equality
--------------

A unit created from an alias is identical to the canonical unit. They share
the same dimensions, SI scaling factor, and SI offset:

.. code-block:: python

    from ansys.units import Unit

    assert Unit("deg") == Unit("degree")
    assert Unit("rad") == Unit("radian")
    assert Unit("meter") == Unit("m")

Registering custom aliases
--------------------------

You can register your own aliases at runtime using the
``UnitRegistry.register_alias()`` method:

.. code-block:: python

    from ansys.units import Unit, UnitRegistry

    ureg = UnitRegistry()
    ureg.register_alias("angular_deg", "degree")

    u = Unit("angular_deg")  # resolves to "degree"

The method validates that:

- The alias does not shadow an existing base unit, derived unit, or alias
  (raises ``AliasAlreadyRegistered``).
- The canonical target is a configured unit or an existing alias
  (raises ``ValueError``).
- Neither argument is empty (raises ``ValueError``).

Aliases can also point to other aliases. The resolution follows the chain
transitively until a canonical unit is reached:

.. code-block:: python

    ureg.register_alias("my_angle", "deg")  # "deg" -> "degree"
    Unit("my_angle")  # resolves to "degree"

.. note::
   Aliases registered programmatically via ``register_alias()`` are added to the
   global alias table. They take effect immediately for all subsequent
   ``Unit()`` and ``Quantity()`` calls in the same process. They are not
   persisted across sessions.

Aliases for custom registered units
------------------------------------

The ``aliases`` argument on ``UnitRegistry.register_unit()`` is a different,
more narrowly scoped mechanism: it adds alternative names for a single custom
unit on *that registry instance only*. Unlike ``register_alias()``, it does
not modify the global alias table and has no effect on ``Unit()`` or on other
registries.

.. code-block:: python

    from ansys.units import UnitRegistry
    from ansys.units.common import m

    ur = UnitRegistry()
    ur.register_unit("furlong", 201.168 * m, aliases=["furlongs"])

    ur.furlong is ur.furlongs  # True
    ur.get_unit("furlongs") is ur.furlong  # True
