"""Localized rendering through the unitsdb-locale model.

UnitsML terms use UnitsDB identities only — never CLDR or other
source-specific identifiers.  A term is a mapping with a UnitsML or
UnitsDB unit identifier and optional prefix identifier and exact power.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
import json
import os
from pathlib import Path

from unitsdb_locale import (
    Corpus,
    Expression,
    Formatter,
    Identity,
    MissingForm,
    Provider,
)

__all__ = [
    "Localization",
    "MissingForm",
    "identity",
    "expression",
]

_IDENTIFIERS: dict[str, str] | None = None


def _identifier_map() -> dict[str, str]:
    global _IDENTIFIERS
    if _IDENTIFIERS is None:
        data = json.loads(Path(__file__).with_name("_identifiers.json").read_text(encoding="utf-8"))
        _IDENTIFIERS = data["identifiers"]
    return _IDENTIFIERS


def _unitsml_identifier(identifier: str, kind: str) -> str:
    mapped = _identifier_map().get(identifier)
    if mapped is None:
        raise MissingForm(f"unknown UnitsDB {kind} identifier {identifier!r}")
    return mapped


def _power_text(power) -> str:
    if power is None or power == "":
        return "1"
    if isinstance(power, int):
        return str(power)
    text = str(power)
    if "/" in text:
        value = Fraction(text)
        return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"
    return text


def _power_value(power) -> Fraction:
    if power is None or power == "":
        return Fraction(1)
    if isinstance(power, Fraction):
        return power
    return Fraction(str(power))


def identity(term: Mapping) -> Identity:
    """Adapt one parsed UnitsML term to the localization model identity."""
    if not isinstance(term, Mapping) or "unit" not in term:
        raise TypeError("a term must be a mapping with a unit identifier")
    unit = _unitsml_identifier(str(term["unit"]), "unit")
    prefix = term.get("prefix")
    if prefix is not None:
        prefix = _unitsml_identifier(str(prefix), "prefix")
    return Identity(unit=unit, prefix=prefix, power=_power_text(term.get("power")))


def expression(terms) -> Expression:
    """Adapt parsed UnitsML terms to a quotient of localizable identities."""
    numerator = []
    denominator = []
    for term in terms:
        mapped = identity(term)
        if _power_value(term.get("power")) < 0:
            denominator.append(
                Identity(unit=mapped.unit, prefix=mapped.prefix, power=_power_text(-_power_value(term.get("power"))))
            )
        else:
            numerator.append(mapped)
    return Expression(numerator=numerator, denominator=denominator)


class Localization:
    """Localized rendering helpers bound to one conformance corpus."""

    def __init__(self, corpus: Corpus | None = None, corpus_path: str | os.PathLike | None = None):
        if corpus is None:
            path = corpus_path or os.environ.get("UNITSDB_LOCALE_CORPUS")
            if path is None:
                raise MissingForm(
                    "pass a unitsdb-locale corpus or set UNITSDB_LOCALE_CORPUS to conformance/index.json"
                )
            corpus = Corpus.load(path)
        self.corpus = corpus
        self.formatter = Formatter(corpus)

    @classmethod
    def from_path(cls, path: str | os.PathLike) -> "Localization":
        return cls(Corpus.load(path))

    def provider(self, plural_category=None) -> Provider:
        return Provider(self.corpus, plural_category)

    def display_name(self, term: Mapping, locale: str, width: str = "long",
                     features: dict | None = None, symbol: str | None = None) -> str:
        return self.formatter.display_name(identity(term), locale, width, features, symbol)

    def format(self, term: Mapping, number: str, plural_category: str, locale: str,
               width: str = "long", features: dict | None = None,
               symbol: str | None = None) -> str:
        return self.formatter.format(
            identity(term), number, plural_category, locale, width, features, symbol
        )

    def format_expression(self, terms, number: str | None, locale: str,
                          width: str = "long", symbols: dict[str, str] | None = None) -> str:
        return self.formatter.format_expression(
            expression(terms), number, locale, width, symbols
        )
