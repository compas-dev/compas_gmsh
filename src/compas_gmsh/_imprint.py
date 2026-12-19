# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Partition OCC geometry and resolve complete named constraints."""

from collections.abc import Mapping
from collections.abc import Sequence
from typing import cast

import gmsh

_DimTag = tuple[int, int]


def attached_entities(model: type[gmsh.model], domains: set[_DimTag]) -> set[_DimTag]:
    """Collect domains, their boundaries, and embedded entities recursively."""
    attached = set(domains)
    frontier = set(domains)
    while frontier:
        children: set[_DimTag] = set()
        for entity in frontier:
            if entity[0] > 0:
                children.update(cast(list[_DimTag], model.get_boundary([entity], oriented=False)))
                children.update(cast(list[_DimTag], model.mesh.get_embedded(*entity)))
        frontier = children - attached
        attached.update(frontier)
    return attached


def validate_imprint(model: type[gmsh.model], domains: Sequence[_DimTag], constraints: Mapping[str, Sequence[_DimTag]]) -> list[_DimTag]:
    """Validate and collect the entities needed before fragmenting domains."""
    if not domains or len(set(domains)) != len(domains):
        raise ValueError("Provide distinct OCC surface or volume domains to imprint.")
    dimension = domains[0][0]
    if dimension not in (2, 3) or any(dim != dimension for dim, _ in domains):
        raise ValueError("Imprinted domains must all be surfaces or all be volumes.")

    model.occ.synchronize()
    existing = set(cast(list[_DimTag], model.occ.get_entities()))
    if not set(domains) <= existing:
        raise ValueError("Every domain to imprint must be an existing OCC entity.")
    tools: list[_DimTag] = []
    for name, entities in constraints.items():
        if not name.strip() or "\0" in name:
            raise ValueError("Each constraint needs a nonempty name without null characters.")
        if not entities or not set(entities) <= existing:
            raise ValueError(f"Constraint {name!r} must reference existing OCC entities.")
        dim = entities[0][0]
        if dim > min(dimension, 2) or any(entity[0] != dim for entity in entities):
            raise ValueError(f"Constraint {name!r} must reference entities of one dimension between 0 and 2.")
        tools.extend(entities)

    domain_set = set(domains)
    return list(dict.fromkeys(entity for entity in tools if entity not in domain_set))


def imprint(model: type[gmsh.model], domains: Sequence[_DimTag], constraints: Mapping[str, Sequence[_DimTag]], tools: Sequence[_DimTag]) -> dict[_DimTag, tuple[_DimTag, ...]]:
    """Fragment OCC domains and name the mesh entities belonging to each constraint."""
    dimension = domains[0][0]
    originals = [*domains, *tools]
    if len(originals) > 1:
        _, groups = cast(tuple[list[_DimTag], list[list[_DimTag]]], model.occ.fragment(domains, tools))
        fragments = {entity: tuple(sorted(set(group))) for entity, group in zip(originals, groups, strict=True)}
        model.occ.synchronize()
    else:
        fragments = {domains[0]: (domains[0],)}

    host: set[_DimTag] = set()
    for domain in domains:
        children = set(fragments[domain])
        if not children or any(dim != dimension for dim, _ in children) or host & children:
            raise ValueError("Imprinted domains must keep their dimension and have disjoint interiors.")
        host.update(children)

    attached = attached_entities(model, host)
    groups_to_name: list[tuple[str, int, list[int]]] = []
    for name, entities in constraints.items():
        children = {child for entity in entities for child in fragments[entity]}
        dim = entities[0][0]
        if any(not fragments[entity] for entity in entities) or not children <= attached or any(child[0] != dim for child in children):
            raise ValueError(f"Constraint {name!r} must lie entirely on or in the meshed domains.")
        groups_to_name.append((name, dim, sorted(tag for _, tag in children)))

    for name, dim, tags in groups_to_name:
        model.add_physical_group(dim, tags, name=name)

    return {domain: fragments[domain] for domain in domains}
