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

"""
Low-level unit string parsing helpers.

This module is intentionally a leaf module: it only depends on
``ansys.units._constants`` and ``ansys.units.base_dimensions``. Both
``ansys.units.unit`` and ``ansys.units.systems`` depend on it, so keeping it free of any
dependency on those two modules avoids a circular import between them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import difflib
import re
from typing import Any

from ansys.units._constants import _aliases, _base_units, _derived_units, _multipliers
from ansys.units.base_dimensions import BaseDimensions

# Characters that turn a unit string into an expression, such as ``m/s`` or ``kg/(m s)``.
# Strings without them are canonical ``term^exponent`` lists and are used as they are.
_EXPRESSION_CHARACTERS = frozenset("/*·()")
_NAME_PATTERN = re.compile(r"[^\s/*·()^]+")
_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")
# An exponent must not run into a unit name, so ``m^2s`` is rejected rather than read as ``m^2 s``.
_EXPONENT_PATTERN = re.compile(r"[+-]?\d+(?:\.\d+)?(?![^\s/*·()^])")

# A token is a (kind, value, position, text) tuple, where position indexes the expression.
_Token = tuple[str, Any, int, str]
_Term = tuple[str, float]


def _multiplier_check(unit_term: str) -> bool:
    """
    Check if a unit term contains a multiplier.

    Parameters
    ----------
    unit_term : str
        Unit term of the unit string.

    Returns
    -------
    bool
        ``True`` if the unit term contains a multiplier, ``False`` otherwise.
    """
    # Check if the unit term is not an existing base or derived unit.
    return bool(
        unit_term
        and not (
            (unit_term in _base_units)
            or (unit_term in _derived_units)
            or (unit_term in _aliases)
        )
    )


def _filter_unit_term(unit_term: str) -> tuple[str, str, float]:
    """
    Separate multiplier, base, and exponent from a unit term.

    Parameters
    ----------
    unit_term : str
        Unit term of the unit string.

    Returns
    -------
    tuple
        Tuple containing the multiplier, base, and exponent of the unit term.
    """
    multiplier = ""
    exponent = 1.0

    # strip exponent from unit term
    if "^" in unit_term:
        exponent = float(unit_term[unit_term.index("^") + 1 :])
        unit_term = unit_term[: unit_term.index("^")]

    base = unit_term

    # Resolve alias to canonical unit name before multiplier detection
    while unit_term in _aliases:
        unit_term = _aliases[unit_term]
    base = unit_term

    # strip multiplier and base from unit term
    has_multiplier = _multiplier_check(unit_term)
    if has_multiplier:
        for mult in _multipliers:
            if unit_term.startswith(mult):
                if not _multiplier_check(unit_term[len(mult) :]):
                    multiplier = mult
                    base = unit_term[len(mult) :]
                    break

    # if we thought it had a multiplier, that's just because the string wasn't
    # a known unit on its own. So if we can't actually find its multiplier then
    # this string is an invalid unit string
    if has_multiplier and not multiplier:
        raise UnconfiguredUnit(unit_term, suggest_units(unit_term))
    return multiplier, base, exponent


def _units_to_dim(
    units: str,
    exponent: float = 1.0,
    dimensions: Mapping[
        BaseDimensions, float
    ] = {},  # pyright: ignore[reportCallInDefaultInitializer]
) -> dict[BaseDimensions, float]:
    """
    Convert a unit string into a Dimensions instance.

    Parameters
    ----------
    units : str
        Unit string.
    Returns
    -------
    dict
        Dimensions dictionary
    """
    dimensions = dict(dimensions)
    # Split unit string into terms and parse data associated with individual terms
    for term in units.split(" "):
        _, unit_term, unit_term_exponent = _filter_unit_term(term)
        unit_term_exponent *= exponent
        # retrieve data associated with base unit
        if unit_term in _base_units:
            idx = _base_units[unit_term]["type"]

            if BaseDimensions[idx] in dimensions:
                dimensions[BaseDimensions[idx]] += unit_term_exponent
            else:
                dimensions[BaseDimensions[idx]] = unit_term_exponent
        # Retrieve derived unit composition unit string and SI factor.
        elif unit_term in _derived_units:
            # Recursively parse composition unit string

            dimensions = _units_to_dim(
                units=_derived_units[unit_term]["composition"],
                exponent=unit_term_exponent,
                dimensions=dimensions,
            )
        elif _:
            raise UnconfiguredUnit(_)

    return dimensions


class UnitExpressionError(ValueError):
    """
    Raised when a unit expression such as ``kg/(m s)`` is malformed.

    Attributes
    ----------
    expression : str
        The expression that could not be parsed.
    position : int
        Zero-based index of the offending token in ``expression``.
    token : str
        The offending token.
    """

    expression: str
    position: int
    token: str

    def __init__(self, message: str, expression: str, position: int, token: str):
        super().__init__(f"{message} at position {position} in {expression!r}.")
        self.expression = expression
        self.position = position
        self.token = token


class UnconfiguredUnit(ValueError):
    """
    Raised when the specified unit is unconfigured.

    Attributes
    ----------
    token : str
        The unit term that was not recognised.
    suggestions : tuple of str
        Known unit names that are similar to ``token``, closest first.
    position : int or None
        Zero-based index of ``token`` in ``expression``, when it came from a unit
        expression. ``None`` otherwise.
    expression : str or None
        The unit expression that contains ``token``, if any.
    """

    token: str
    suggestions: tuple[str, ...]
    position: int | None
    expression: str | None

    def __init__(
        self,
        unit: str,
        suggestions: Iterable[str] = (),
        position: int | None = None,
        expression: str | None = None,
    ):
        self.token = unit
        self.suggestions = tuple(suggestions)
        self.position = position
        self.expression = expression
        message = f"`{unit}` is an unconfigured unit"
        if position is not None:
            message += f" at position {position} in {expression!r}"
        message += "."
        if self.suggestions:
            message += (
                " Did you mean " + ", ".join(f"`{s}`" for s in self.suggestions) + "?"
            )
        super().__init__(message)


def suggest_units(
    token: str, extra: Iterable[str] = (), limit: int = 3
) -> tuple[str, ...]:
    """
    Suggest known unit names that are similar to an unrecognised token.

    Parameters
    ----------
    token : str
        The unrecognised unit term.
    extra : Iterable[str], optional
        Additional names to consider, such as the names in an application registry.
    limit : int, optional
        Maximum number of suggestions to return.

    Returns
    -------
    tuple of str
        Similar unit names, closest first. Empty if nothing is close enough.
    """
    candidates = set(_base_units) | set(_derived_units) | set(_aliases) | set(extra)
    return tuple(
        difflib.get_close_matches(token, sorted(candidates), n=limit, cutoff=0.6)
    )


def _unit_expression_error(
    expression: str, message: str, token: _Token
) -> UnitExpressionError:
    """Build a :class:`UnitExpressionError` located at ``token``."""
    return UnitExpressionError(message, expression, token[2], token[3])


def _tokenize(expression: str) -> list[_Token]:
    """
    Split a unit expression into tokens.

    Whitespace separates names and is otherwise ignored.

    Parameters
    ----------
    expression : str
        Unit expression.

    Returns
    -------
    list of tuple
        Tokens with kinds ``name``, ``number``, ``divide``, ``mul``, ``open``,
        ``close``, and ``power``.
    """
    tokens: list[_Token] = []
    index = 0
    while index < len(expression):
        char = expression[index]
        if char.isspace():
            index += 1
        elif char == "/":
            tokens.append(("divide", "/", index, "/"))
            index += 1
        elif char in "*^":
            # ``**`` and ``^`` are powers and must be followed by an exponent.
            operator = "**" if expression.startswith("**", index) else char
            if operator == "**" or char == "^":
                start = index
                index += len(operator)
                while index < len(expression) and expression[index].isspace():
                    index += 1
                match = _EXPONENT_PATTERN.match(expression, index)
                if match is None:
                    raise UnitExpressionError(
                        f"expected an exponent after '{operator}'",
                        expression,
                        start,
                        operator,
                    )
                tokens.append(("power", float(match.group()), start, operator))
                index = match.end()
            else:
                tokens.append(("mul", "*", index, "*"))
                index += 1
        elif char == "·":
            tokens.append(("mul", "·", index, "·"))
            index += 1
        elif char == "(":
            tokens.append(("open", "(", index, "("))
            index += 1
        elif char == ")":
            tokens.append(("close", ")", index, ")"))
            index += 1
        else:
            match = _NAME_PATTERN.match(expression, index)
            if match is None:
                raise UnitExpressionError(
                    "unexpected character", expression, index, char
                )
            text = match.group()
            if _NUMBER_PATTERN.fullmatch(text):
                tokens.append(("number", float(text), index, text))
            else:
                tokens.append(("name", text, index, text))
            index = match.end()
    return tokens


def _parse_terms(
    expression: str, tokens: list[_Token], index: int
) -> tuple[list[_Term], int]:
    """
    Parse factors until the end of the tokens or a closing parenthesis.

    A ``/`` divides only the factor that follows it, so ``a/b/c`` is ``a b^-1 c^-1``
    and ``a/(b c)`` divides both ``b`` and ``c``. A power applies to the factor
    immediately before it.

    Parameters
    ----------
    expression : str
        Unit expression, used in error messages.
    tokens : list of tuple
        Tokens produced by :func:`_tokenize`.
    index : int
        Index of the first token to parse.

    Returns
    -------
    tuple
        The ``(name, exponent)`` terms and the index of the first unparsed token.
    """
    terms: list[_Term] = []
    factors = 0
    pending: _Token | None = None  # a '/' or '*' waiting for its operand
    last: tuple[int, int] | None = None  # slice of ``terms`` for the last factor

    while index < len(tokens):
        token = tokens[index]
        kind, value, _, _ = token
        if kind == "close":
            break
        index += 1

        if kind in ("mul", "divide"):
            if factors == 0 or pending is not None:
                raise _unit_expression_error(expression, "unexpected operator", token)
            pending = token
            last = None
        elif kind == "power":
            if last is None or pending is not None:
                raise _unit_expression_error(
                    expression, "power must follow a unit or group", token
                )
            start, end = last
            terms[start:end] = [(name, exp * value) for name, exp in terms[start:end]]
            last = None
        else:
            if kind == "number":
                if value != 1:
                    raise _unit_expression_error(
                        expression, "only 1 may be used as a number", token
                    )
                new_terms: list[_Term] = []
            elif kind == "name":
                new_terms = [(value, 1.0)]
            elif kind == "open":
                new_terms, index = _parse_terms(expression, tokens, index)
                if index >= len(tokens) or tokens[index][0] != "close":
                    raise _unit_expression_error(expression, "unmatched '('", token)
                index += 1
                if not new_terms:
                    raise _unit_expression_error(expression, "empty parentheses", token)
            else:
                raise _unit_expression_error(expression, "unexpected token", token)

            if pending is not None and pending[0] == "divide":
                new_terms = [(name, -exp) for name, exp in new_terms]
            start = len(terms)
            terms.extend(new_terms)
            last = (start, len(terms)) if kind != "number" else None
            factors += 1
            pending = None

    if pending is not None:
        raise _unit_expression_error(
            expression, f"missing unit after '{pending[3]}'", pending
        )
    return terms, index


def _render_terms(terms: list[_Term]) -> str:
    """
    Render terms in the canonical ``name^exponent`` form used by :class:`Unit`.

    Parameters
    ----------
    terms : list of tuple
        ``(name, exponent)`` pairs. Repeated names are combined and zero exponents
        are dropped.

    Returns
    -------
    str
        Space-separated canonical unit string.
    """
    exponents: dict[str, float] = {}
    for name, exponent in terms:
        exponents[name] = exponents.get(name, 0.0) + exponent

    parts = []
    for name, exponent in exponents.items():
        if exponent == 0:
            continue
        if exponent == 1:
            parts.append(name)
        else:
            text = str(int(exponent)) if float(exponent).is_integer() else str(exponent)
            parts.append(f"{name}^{text}")
    return " ".join(parts)


def _check_expression_names(expression: str, tokens: list[_Token]) -> None:
    """
    Check that every unit name in an expression is configured.

    Names are checked even when their terms cancel out, so ``m/kelvn kelvn`` reports
    ``kelvn``. This uses the same lookup as :func:`_units_to_dim`.

    Parameters
    ----------
    expression : str
        Unit expression, used in error messages.
    tokens : list of tuple
        Tokens produced by :func:`_tokenize`.

    Raises
    ------
    UnconfiguredUnit
        If a unit name is not configured. The error carries its position.
    """
    for kind, _, position, text in tokens:
        if kind != "name":
            continue
        try:
            _, base, _ = _filter_unit_term(text)
        except UnconfiguredUnit as error:
            raise UnconfiguredUnit(
                text, error.suggestions, position=position, expression=expression
            ) from None
        if base not in _base_units and base not in _derived_units:
            raise UnconfiguredUnit(
                text, suggest_units(text), position=position, expression=expression
            )


def _normalize_unit_expression(units: str) -> str:
    """
    Convert a unit expression into the canonical ``name^exponent`` form.

    Strings without any of the characters ``/ * · ( )`` are canonical already and are
    returned unchanged.

    Parameters
    ----------
    units : str
        Unit string, such as ``m/s``, ``kg/(m s)``, or ``W/m^2/K``.

    Returns
    -------
    str
        Canonical unit string, such as ``m s^-1``.

    Raises
    ------
    UnitExpressionError
        If the expression is malformed.
    UnconfiguredUnit
        If a unit name in the expression is not configured.
    """
    if not _EXPRESSION_CHARACTERS.intersection(units):
        return units

    tokens = _tokenize(units)
    terms, index = _parse_terms(units, tokens, 0)
    if index < len(tokens):
        raise _unit_expression_error(units, "unmatched ')'", tokens[index])
    _check_expression_names(units, tokens)
    return _render_terms(terms)
