"""Offline geographic location classifier backed by GeoNames (geonamescache)."""

from dataclasses import dataclass
from enum import Enum
import json
from pathlib import Path
import re
import unicodedata

import geonamescache


class DatasetUnavailableError(Exception):
    """Raised when the geographic dataset cannot be loaded or is invalid."""


class ClassificationOutcome(str, Enum):
    """Internal classification status matching ClassificationStatus proto enum."""

    CLASSIFIED = "CLASSIFIED"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class ClassificationResult:
    """Structured result for a single location string."""

    original: str
    city: str
    country: str
    continent: str
    status: ClassificationOutcome


_CONTINENT_NAMES = {
    "AF": "Africa",
    "AN": "Antarctica",
    "AS": "Asia",
    "EU": "Europe",
    "NA": "North America",
    "OC": "Oceania",
    "SA": "South America",
}



def _normalize(value: str) -> str:
    """Normalize whitespace, accents, and case for matching without mutating original."""
    collapsed = re.sub(r"\s+", " ", value.strip())
    decomposed = unicodedata.normalize("NFKD", collapsed)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return ascii_folded.casefold()


class LocationDataset:
    """In-memory index over the offline GeoNames dataset (~26,000+ cities)."""

    def __init__(self, aliases_path: str) -> None:
        self.aliases_path = aliases_path
        self._continents: dict[str, str] = {}
        self._countries: dict[str, tuple[str, str]] = {}
        self._country_by_iso: dict[str, tuple[str, str]] = {}
        self._cities_by_name: dict[str, list[tuple[str, str, str, str]]] = {}
        # US state name or code (normalised) -> state code, e.g. "wyoming" -> "WY".
        # GeoNames only gives names for US states; other regions are numeric codes.
        self._us_states: dict[str, str] = {}
        self._load()

    def _load_aliases(self) -> dict[str, str]:
        """Read the country aliases file (alias -> GeoNames country name)."""
        try:
            with Path(self.aliases_path).open(encoding="utf-8") as f:
                aliases = json.load(f)["country_aliases"]
        except (OSError, ValueError, KeyError) as exc:
            raise DatasetUnavailableError(
                f"Cannot read country aliases file {self.aliases_path}: {exc}"
            ) from exc
        if not isinstance(aliases, dict):
            raise DatasetUnavailableError("country_aliases must be a JSON object")
        return aliases

    def _load(self) -> None:
        aliases = self._load_aliases()

        try:
            gc = geonamescache.GeonamesCache()
            countries_raw = gc.get_countries()
            cities_raw = gc.get_cities()
            us_states_raw = gc.get_us_states()
        except Exception as exc:
            raise DatasetUnavailableError(
                f"Failed to load geonamescache dataset: {exc}"
            ) from exc

        if not countries_raw or not cities_raw:
            raise DatasetUnavailableError("GeoNames dataset is empty")

        for continent_name in _CONTINENT_NAMES.values():
            self._continents[_normalize(continent_name)] = continent_name

        for iso2, info in countries_raw.items():
            country_name = info["name"]
            continent_name = _CONTINENT_NAMES.get(info.get("continentcode", ""), "")
            entry = (country_name, continent_name)
            self._countries[_normalize(country_name)] = entry
            self._country_by_iso[_normalize(iso2)] = entry
            if info.get("iso3"):
                self._country_by_iso[_normalize(info["iso3"])] = entry

        for alias, canonical in aliases.items():
            match = self._countries.get(_normalize(canonical))
            if match is not None:
                self._countries[_normalize(alias)] = match

        for code, state in us_states_raw.items():
            self._us_states[_normalize(state["name"])] = code
            self._us_states[_normalize(code)] = code

        for city_info in cities_raw.values():
            city_name = city_info["name"]
            iso2 = city_info.get("countrycode", "")
            country_entry = self._country_by_iso.get(_normalize(iso2))
            if country_entry is None:
                continue
            country_name, continent_name = country_entry
            admin1 = city_info.get("admin1code", "")
            self._cities_by_name.setdefault(_normalize(city_name), []).append(
                (city_name, country_name, continent_name, admin1)
            )

    def _resolve_country(self, token: str) -> tuple[str, str] | None:
        norm = _normalize(token)
        return self._countries.get(norm) or self._country_by_iso.get(norm)

    def _classify_in_us_state(
        self, original: str, city_token: str, state_code: str
    ) -> ClassificationResult:
        """Classify "City, State" where State is a US state name or code."""
        us_entry = self._country_by_iso.get("us")
        if us_entry is None:
            return ClassificationResult(original, "", "", "", ClassificationOutcome.UNRESOLVED)
        country, continent = us_entry
        candidates = [
            c
            for c in self._cities_by_name.get(_normalize(city_token), [])
            if c[1] == country and c[3] == state_code
        ]
        if len(candidates) == 1:
            return ClassificationResult(
                original, candidates[0][0], country, continent, ClassificationOutcome.CLASSIFIED
            )
        if len(candidates) > 1:
            return ClassificationResult(original, "", "", "", ClassificationOutcome.AMBIGUOUS)
        # The state is known but the city is not in the dataset: keep what is supported.
        return ClassificationResult(original, "", country, continent, ClassificationOutcome.CLASSIFIED)

    def classify(self, original: str) -> ClassificationResult:
        """Classify a single raw location string."""
        cleaned = re.sub(r"\s+", " ", original.strip())
        if not cleaned:
            return ClassificationResult(
                original=original,
                city="",
                country="",
                continent="",
                status=ClassificationOutcome.UNRESOLVED,
            )

        parts = [p.strip() for p in cleaned.split(",") if p.strip()]

        if len(parts) >= 2:
            country_match = self._resolve_country(parts[-1])
            if country_match is not None:
                canonical_country, continent = country_match
                city_candidates = self._cities_by_name.get(_normalize(parts[0]), [])
                matching_city = [
                    c for c in city_candidates if c[1] == canonical_country
                ]
                if len(matching_city) == 1:
                    city_name, _, _, _ = matching_city[0]
                    return ClassificationResult(
                        original=original,
                        city=city_name,
                        country=canonical_country,
                        continent=continent,
                        status=ClassificationOutcome.CLASSIFIED,
                    )
                if len(matching_city) > 1:
                    if len(parts) >= 3:
                        admin_norm = _normalize(parts[1])
                        admin_code = self._us_states.get(admin_norm, admin_norm)
                        narrowed = [
                            c
                            for c in matching_city
                            if _normalize(c[3]) in (admin_norm, _normalize(admin_code))
                        ]
                        if len(narrowed) == 1:
                            city_name, _, _, _ = narrowed[0]
                            return ClassificationResult(
                                original=original,
                                city=city_name,
                                country=canonical_country,
                                continent=continent,
                                status=ClassificationOutcome.CLASSIFIED,
                            )
                    return ClassificationResult(
                        original=original,
                        city="",
                        country="",
                        continent="",
                        status=ClassificationOutcome.AMBIGUOUS,
                    )
                # "Atlanta, Georgia": Georgia is a country *and* a US state. If the
                # city is not in the country but is in the state, use the state.
                state_code = self._us_states.get(_normalize(parts[-1]))
                if state_code is not None:
                    in_state = self._classify_in_us_state(original, parts[0], state_code)
                    if in_state.city:
                        return in_state
                # Unknown city in a known country -> classify country + continent
                return ClassificationResult(
                    original=original,
                    city="",
                    country=canonical_country,
                    continent=continent,
                    status=ClassificationOutcome.CLASSIFIED,
                )

            # Last part is not a country: it may be a US state ("Sheridan, Wyoming").
            state_code = self._us_states.get(_normalize(parts[-1]))
            if state_code is not None:
                return self._classify_in_us_state(original, parts[0], state_code)

        # Single-token lookup: country -> continent -> city
        country_match = self._resolve_country(cleaned)
        if country_match is not None:
            canonical_country, continent = country_match
            return ClassificationResult(
                original=original,
                city="",
                country=canonical_country,
                continent=continent,
                status=ClassificationOutcome.CLASSIFIED,
            )

        continent_match = self._continents.get(_normalize(cleaned))
        if continent_match is not None:
            return ClassificationResult(
                original=original,
                city="",
                country="",
                continent=continent_match,
                status=ClassificationOutcome.CLASSIFIED,
            )

        city_candidates = self._cities_by_name.get(_normalize(cleaned), [])
        if len(city_candidates) == 1:
            city_name, country_name, continent_name, _ = city_candidates[0]
            return ClassificationResult(
                original=original,
                city=city_name,
                country=country_name,
                continent=continent_name,
                status=ClassificationOutcome.CLASSIFIED,
            )
        if len(city_candidates) > 1:
            return ClassificationResult(
                original=original,
                city="",
                country="",
                continent="",
                status=ClassificationOutcome.AMBIGUOUS,
            )

        return ClassificationResult(
            original=original,
            city="",
            country="",
            continent="",
            status=ClassificationOutcome.UNRESOLVED,
        )
