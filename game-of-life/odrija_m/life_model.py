"""Toroidal Conway's Game of Life model, independent of the GUI."""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, Optional, Set, Tuple

Coordinate = Tuple[int, int]
RuleCounts = FrozenSet[int]

_RULE_PATTERN = re.compile(r"^B([0-8]*)/S([0-8]*)$", re.IGNORECASE)


@dataclass(frozen=True)
class Cell:
    age: int = 1
    owner: int = 1


def parse_rules(text: str) -> Tuple[RuleCounts, RuleCounts]:
    """Parse a rule such as B3/S23 into birth and survival neighbor counts."""
    if not isinstance(text, str):
        raise ValueError("Noteikumiem jābūt tekstam, piemēram, B3/S23.")
    match = _RULE_PATTERN.fullmatch(text.strip())
    if match is None:
        raise ValueError("Nederīgi noteikumi. Izmanto formu B3/S23 ar skaitļiem 0–8.")
    birth_text, survival_text = match.groups()
    if len(set(birth_text)) != len(birth_text) or len(set(survival_text)) != len(survival_text):
        raise ValueError("Kaimiņu skaitu noteikumos nedrīkst atkārtot.")
    return frozenset(map(int, birth_text)), frozenset(map(int, survival_text))


def format_rules(birth: Iterable[int], survival: Iterable[int]) -> str:
    return "B{}/S{}".format(
        "".join(str(value) for value in sorted(birth)),
        "".join(str(value) for value in sorted(survival)),
    )


def named_patterns() -> Dict[str, Tuple[Coordinate, ...]]:
    """Return the three named patterns in their standard orientations."""
    glider = ((1, 0), (2, 1), (0, 2), (1, 2), (2, 2))
    pulsar = {
        (x, y)
        for y in (2, 3, 4, 8, 9, 10)
        for x in (0, 5, 7, 12)
    }
    pulsar.update(
        (x, y)
        for y in (0, 5, 7, 12)
        for x in (2, 3, 4, 8, 9, 10)
    )
    gosper_glider_gun = (
        (24, 0),
        (22, 1), (24, 1),
        (12, 2), (13, 2), (20, 2), (21, 2), (34, 2), (35, 2),
        (11, 3), (15, 3), (20, 3), (21, 3), (34, 3), (35, 3),
        (0, 4), (1, 4), (10, 4), (16, 4), (20, 4), (21, 4),
        (0, 5), (1, 5), (10, 5), (14, 5), (16, 5), (17, 5), (22, 5), (24, 5),
        (10, 6), (16, 6), (24, 6),
        (11, 7), (15, 7),
        (12, 8), (13, 8),
    )
    return {
        "Planieris": glider,
        "Pulsars": tuple(sorted(pulsar)),
        "Gosper planieru lielgabals": gosper_glider_gun,
    }


class LifeModel:
    """Conway simulation on a finite board whose edges wrap around."""

    def __init__(
        self,
        width: int = 100,
        height: int = 100,
        birth: Optional[Iterable[int]] = None,
        survival: Optional[Iterable[int]] = None,
        two_player: bool = False,
        seed: Optional[int] = None,
    ) -> None:
        if not isinstance(width, int) or isinstance(width, bool) or width < 3:
            raise ValueError("Laukuma platumam jābūt veselam skaitlim, vismaz 3.")
        if not isinstance(height, int) or isinstance(height, bool) or height < 3:
            raise ValueError("Laukuma augstumam jābūt veselam skaitlim, vismaz 3.")
        if not isinstance(two_player, bool):
            raise ValueError("Divu spēlētāju režīmam jābūt True vai False.")

        self.width = width
        self.height = height
        self.birth = self._validate_counts({3} if birth is None else birth)
        self.survival = self._validate_counts({2, 3} if survival is None else survival)
        self.two_player = two_player
        self.generation = 0
        self.cells: Dict[Coordinate, Cell] = {}
        self._random = random.Random(seed)

    @staticmethod
    def _validate_counts(values: Iterable[int]) -> RuleCounts:
        result = frozenset(values)
        if any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
            or value > 8
            for value in result
        ):
            raise ValueError("Noteikumu kaimiņu skaitam jābūt veselam skaitlim no 0 līdz 8.")
        return result

    @property
    def rule_text(self) -> str:
        return format_rules(self.birth, self.survival)

    def set_rules(self, text: str) -> None:
        birth, survival = parse_rules(text)
        self.birth = birth
        self.survival = survival

    def set_cell(self, x: int, y: int, alive: bool, owner: int = 1) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Šūna atrodas ārpus laukuma.")
        if not isinstance(alive, bool):
            raise ValueError("Šūnas stāvoklim jābūt True vai False.")
        if owner not in (1, 2):
            raise ValueError("Šūnas īpašniekam jābūt 1 vai 2.")
        coordinate = (x, y)
        if alive:
            self.cells[coordinate] = Cell(1, owner if self.two_player else 1)
        else:
            self.cells.pop(coordinate, None)

    def clear(self) -> None:
        self.cells.clear()
        self.generation = 0

    def randomize(self, density: float, two_player: Optional[bool] = None) -> None:
        if not isinstance(density, (int, float)) or not 0 <= density <= 1:
            raise ValueError("Nejaušā laukuma blīvumam jābūt no 0 līdz 1.")
        if two_player is not None:
            if not isinstance(two_player, bool):
                raise ValueError("Divu spēlētāju režīmam jābūt True vai False.")
            self.two_player = two_player

        self.cells.clear()
        for y in range(self.height):
            for x in range(self.width):
                if self._random.random() < density:
                    owner = self._random.choice((1, 2)) if self.two_player else 1
                    self.cells[(x, y)] = Cell(1, owner)
        self.generation = 0

    def place_pattern(
        self, pattern: Iterable[Coordinate], x: int, y: int, owner: int = 1
    ) -> None:
        if owner not in (1, 2):
            raise ValueError("Šūnas īpašniekam jābūt 1 vai 2.")
        normalized_owner = owner if self.two_player else 1
        for dx, dy in pattern:
            coordinate = ((x + dx) % self.width, (y + dy) % self.height)
            self.cells[coordinate] = Cell(1, normalized_owner)

    def step(self) -> None:
        neighbor_counts: Counter[Coordinate] = Counter()
        owner_counts: Dict[Coordinate, Counter[int]] = defaultdict(Counter)
        for (x, y), cell in self.cells.items():
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    neighbor = ((x + dx) % self.width, (y + dy) % self.height)
                    neighbor_counts[neighbor] += 1
                    if self.two_player:
                        owner_counts[neighbor][cell.owner] += 1

        candidates: Set[Coordinate] = set(neighbor_counts)
        candidates.update(self.cells)
        if 0 in self.birth:
            candidates.update(
                (x, y) for y in range(self.height) for x in range(self.width)
            )

        next_cells: Dict[Coordinate, Cell] = {}
        for coordinate in candidates:
            neighbor_count = neighbor_counts.get(coordinate, 0)
            current = self.cells.get(coordinate)
            if current is not None:
                if neighbor_count in self.survival:
                    next_cells[coordinate] = Cell(current.age + 1, current.owner)
            elif neighbor_count in self.birth:
                owners = owner_counts.get(coordinate, Counter())
                owner = self._majority_owner(owners) if self.two_player else 1
                next_cells[coordinate] = Cell(1, owner)

        self.cells = next_cells
        self.generation += 1

    def _majority_owner(self, counts: Counter[int]) -> int:
        if not counts:
            return self._random.choice((1, 2))
        highest = max(counts.values())
        leaders = sorted(owner for owner, count in counts.items() if count == highest)
        return leaders[0] if len(leaders) == 1 else self._random.choice(leaders)

    def player_counts(self) -> Dict[int, int]:
        counts = Counter(cell.owner for cell in self.cells.values())
        return {1: counts.get(1, 0), 2: counts.get(2, 0)}

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "width": self.width,
            "height": self.height,
            "generation": self.generation,
            "birth": sorted(self.birth),
            "survival": sorted(self.survival),
            "two_player": self.two_player,
            "cells": [
                [x, y, cell.age, cell.owner]
                for (x, y), cell in sorted(self.cells.items(), key=lambda item: (item[0][1], item[0][0]))
            ],
        }

    @classmethod
    def from_dict(cls, data: dict, seed: Optional[int] = None) -> "LifeModel":
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("Fails nav derīgs Game of Life laukums.")
        rule_values = data.get("birth"), data.get("survival")
        model = cls(
            width=data.get("width"),
            height=data.get("height"),
            birth=rule_values[0],
            survival=rule_values[1],
            two_player=data.get("two_player", False),
            seed=seed,
        )
        generation = data.get("generation")
        if not isinstance(generation, int) or isinstance(generation, bool) or generation < 0:
            raise ValueError("Paaudžu skaitam jābūt veselam nenegatīvam skaitlim.")
        cell_data = data.get("cells")
        if not isinstance(cell_data, list):
            raise ValueError("Failā nav derīga šūnu saraksta.")

        for item in cell_data:
            if not isinstance(item, list) or len(item) != 4:
                raise ValueError("Nederīgs šūnas ieraksts.")
            x, y, age, owner = item
            if any(not isinstance(value, int) or isinstance(value, bool) for value in item):
                raise ValueError("Šūnas koordinātām, vecumam un īpašniekam jābūt veseliem skaitļiem.")
            if not (0 <= x < model.width and 0 <= y < model.height):
                raise ValueError("Failā ir šūna ārpus laukuma.")
            if age < 1 or owner not in (1, 2):
                raise ValueError("Šūnas vecumam jābūt pozitīvam un īpašniekam 1 vai 2.")
            coordinate = (x, y)
            if coordinate in model.cells:
                raise ValueError("Failā atkārtotas šūnas koordinātas.")
            model.cells[coordinate] = Cell(age, owner if model.two_player else 1)

        model.generation = generation
        return model
