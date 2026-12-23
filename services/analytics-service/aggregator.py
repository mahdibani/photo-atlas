"""Stateless geographic statistics aggregation."""

from collections import defaultdict
from typing import Literal

from clients import ClassifiedLocation

GroupBy = Literal["city", "country", "continent"]


def aggregate_global_statistics(
    records: list[tuple[str, ClassifiedLocation]],
    group_by: GroupBy,
    limit: int,
    offset: int,
) -> dict:
    """Aggregate classified photo locations across all photographers."""
    total_photos = len(records)
    classified_photos = 0
    unclassified_photos = 0

    counts: dict[tuple[str, ...], int] = defaultdict(int)
    photographers_per_group: dict[tuple[str, ...], set[str]] = defaultdict(set)

    for display_name, loc in records:
        key = _extract_group_key(loc, group_by)
        if key is None:
            unclassified_photos += 1
            continue
        classified_photos += 1
        counts[key] += 1
        photographers_per_group[key].add(display_name)

    sorted_keys = sorted(counts.keys(), key=lambda k: (-counts[k], k))
    total_groups = len(sorted_keys)
    page_keys = sorted_keys[offset : offset + limit]

    groups = []
    for key in page_keys:
        entry: dict = {
            "name": key[0],
            "photo_count": counts[key],
            "unique_photographers": len(photographers_per_group[key]),
        }
        if group_by == "city":
            entry["country"] = key[1]
        groups.append(entry)

    return {
        "group_by": group_by,
        "total_photos": total_photos,
        "classified_photos": classified_photos,
        "unclassified_photos": unclassified_photos,
        "total_groups": total_groups,
        "limit": limit,
        "offset": offset,
        "groups": groups,
    }


def aggregate_photographer_statistics(
    photographer_id: str,
    records: list[ClassifiedLocation],
    group_by: GroupBy,
    limit: int,
    offset: int,
) -> dict:
    """Aggregate classified photo locations for a single photographer."""
    total_photos = len(records)
    classified_photos = 0
    unclassified_photos = 0

    counts: dict[tuple[str, ...], int] = defaultdict(int)

    for loc in records:
        key = _extract_group_key(loc, group_by)
        if key is None:
            unclassified_photos += 1
            continue
        classified_photos += 1
        counts[key] += 1

    sorted_keys = sorted(counts.keys(), key=lambda k: (-counts[k], k))
    total_groups = len(sorted_keys)
    page_keys = sorted_keys[offset : offset + limit] if classified_photos > 0 else []

    groups = []
    for key in page_keys:
        count = counts[key]
        entry: dict = {
            "name": key[0],
            "photo_count": count,
            "percentage": round((count / classified_photos) * 100, 2),
        }
        if group_by == "city":
            entry["country"] = key[1]
        groups.append(entry)

    return {
        "photographer_id": photographer_id,
        "group_by": group_by,
        "total_photos": total_photos,
        "classified_photos": classified_photos,
        "unclassified_photos": unclassified_photos,
        "total_groups": total_groups,
        "limit": limit,
        "offset": offset,
        "groups": groups,
    }


def _extract_group_key(loc: ClassifiedLocation, group_by: GroupBy) -> tuple[str, ...] | None:
    if not loc.classified:
        return None
    if group_by == "city":
        if not loc.city or not loc.country:
            return None
        return (loc.city, loc.country)
    if group_by == "country":
        if not loc.country:
            return None
        return (loc.country,)
    if group_by == "continent":
        if not loc.continent:
            return None
        return (loc.continent,)
    return None
