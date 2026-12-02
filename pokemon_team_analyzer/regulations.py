from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
from typing import Iterable

from . import champions_regulation_m_b_data as _m_b
from . import champions_regulation_m_c_data as _m_c
from .champions_m_a_data import (
    ALLOWED_HELD_ITEMS as _M_A_ALLOWED_HELD_ITEMS,
    ALLOWED_MEGA_EVOLUTIONS as _M_A_ALLOWED_MEGA_EVOLUTIONS,
    ELIGIBLE_SPECIES as _M_A_ELIGIBLE_SPECIES,
    MEGA_STONE_TO_BASE_SPECIES as _M_A_MEGA_STONE_TO_BASE_SPECIES,
    MEGA_STONE_TO_MEGA_NAME as _M_A_MEGA_STONE_TO_MEGA_NAME,
)
from .champions_m_a_moves import get_allowed_moves_for_species
from .data import MetadataProvider, normalize_showdown_name
from .models import PokemonSet, SpeciesData, TeamAnalysis
from .showdown import parse_showdown_team
from .stats import stat_point_errors


# The engine's fallback regulation: also the key that gates the live meta feed in
# meta_snapshots.py, so it intentionally stays M-A even though the UI defaults to a newer
# regulation (see CATALOG_DEFAULT_REGULATION_ID).
DEFAULT_REGULATION_ID = "champions_regulation_m_a"
M_B_REGULATION_ID = "champions_regulation_m_b"

M_C_REGULATION_ID = "champions_regulation_m_c"

# Keep omitted Python arguments backwards compatible. The catalog drives web selection.
CATALOG_DEFAULT_REGULATION_ID = M_C_REGULATION_ID

# The newest ruleset includes the full pool of its predecessors.
ALL_ELIGIBLE_SPECIES = _m_c.ELIGIBLE_SPECIES

SHOWDOWN_SPECIES_ALIASES = {
    "farfetchd": "farfetch'd",
    "sirfetchd": "sirfetch'd",
    "mr-mime": "mr. mime",
    "toxtricity": "toxtricity (amped form)",
    "toxtricity-amped": "toxtricity (amped form)",
    "toxtricity-low-key": "toxtricity (low key form)",
    "squawkabilly": "squawkabilly (green plumage)",
    "squawkabilly-green": "squawkabilly (green plumage)",
    "squawkabilly-blue": "squawkabilly (blue plumage)",
    "squawkabilly-yellow": "squawkabilly (yellow plumage)",
    "squawkabilly-white": "squawkabilly (white plumage)",
    "arcanine-hisui": "arcanine (hisuian form)",
    "avalugg-hisui": "avalugg (hisuian form)",
    "basculegion (f)": "basculegion (female)",
    "basculegion (m)": "basculegion (male)",
    "basculegion-f": "basculegion (female)",
    "basculegion-female": "basculegion (female)",
    "basculegion-m": "basculegion (male)",
    "basculegion-male": "basculegion (male)",
    "decidueye-hisui": "decidueye (hisuian form)",
    "eternal flower floette": "eternal flower floette",
    "eternal-flower-floette": "eternal flower floette",
    "floette": "eternal flower floette",
    "floette (eternal flower)": "eternal flower floette",
    "floette-eternal": "eternal flower floette",
    "floette-eternal-flower": "eternal flower floette",
    "goodra-hisui": "goodra (hisuian form)",
    "gourgeist": "gourgeist (medium variety)",
    "gourgeist-average": "gourgeist (medium variety)",
    "gourgeist-large": "gourgeist (large variety)",
    "gourgeist-small": "gourgeist (small variety)",
    "gourgeist-super": "gourgeist (jumbo variety)",
    "lycanroc": "lycanroc (midday form)",
    "lycanroc-dusk": "lycanroc (dusk form)",
    "lycanroc-midday": "lycanroc (midday form)",
    "lycanroc-midnight": "lycanroc (midnight form)",
    "maushold-family-of-three": "maushold",
    "maushold-family-of-four": "maushold",
    "meowstic-f": "meowstic (female)",
    "meowstic-m": "meowstic (male)",
    "mega eternal flower floette": "mega eternal flower floette",
    "mega floette": "mega eternal flower floette",
    "mega floette (eternal flower)": "mega eternal flower floette",
    "mega-eternal-flower-floette": "mega eternal flower floette",
    "mega-floette": "mega eternal flower floette",
    "mega-floette-eternal": "mega eternal flower floette",
    "morpeko-hangry": "morpeko",
    "ninetales-alola": "ninetales (alolan form)",
    "palafin-hero": "palafin",
    "palafin (hero form)": "palafin",
    "palafin-hero-form": "palafin",
    "raichu-alola": "raichu (alolan form)",
    "rotom": "rotom (rotom)",
    "rotom-fan": "rotom (fan rotom)",
    "rotom-frost": "rotom (frost rotom)",
    "rotom-heat": "rotom (heat rotom)",
    "rotom-mow": "rotom (mow rotom)",
    "rotom-wash": "rotom (wash rotom)",
    "samurott-hisui": "samurott (hisuian form)",
    "slowbro-galar": "slowbro (galarian form)",
    "slowking-galar": "slowking (galarian form)",
    "stunfisk-galar": "stunfisk (galarian form)",
    "tauros-paldea-aqua": "tauros (paldean form (aqua breed))",
    "tauros-paldea-blaze": "tauros (paldean form (blaze breed))",
    "tauros-paldea-combat": "tauros (paldean form (combat breed))",
    "typhlosion-hisui": "typhlosion (hisuian form)",
    "zoroark-hisui": "zoroark (hisuian form)",
}

REGIONAL_FORM_SYNONYMS = {
    "alolan": ("alolan", "alola"),
    "galarian": ("galarian", "galar"),
    "hisuian": ("hisuian", "hisui"),
}


def _build_generated_species_aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}

    gender_form_pattern = re.compile(r"^(?P<base>.+) \((?P<gender>Male|Female)\)$", re.IGNORECASE)
    regional_form_pattern = re.compile(r"^(?P<base>.+) \((?P<form>Alolan|Galarian|Hisuian) Form\)$", re.IGNORECASE)
    paldean_form_pattern = re.compile(
        r"^(?P<base>.+) \(Paldean Form \((?P<breed>Combat Breed|Blaze Breed|Aqua Breed)\)\)$",
        re.IGNORECASE,
    )

    for species_name in ALL_ELIGIBLE_SPECIES:
        canonical_name = species_name.lower().replace("’", "'")
        aliases[normalize_showdown_name(species_name, convert_gender_suffix=True)] = canonical_name

        gender_match = gender_form_pattern.match(species_name)
        if gender_match is not None:
            base_name = gender_match.group("base")
            gender_name = gender_match.group("gender").lower()
            short_gender = "m" if gender_name == "male" else "f"
            for alias in (
                f"{base_name} {gender_name}",
                f"{base_name} ({gender_name})",
                f"{base_name} ({short_gender.upper()})",
                f"{base_name}-{short_gender}",
                f"{base_name}-{gender_name}",
            ):
                aliases[normalize_showdown_name(alias, convert_gender_suffix=True)] = canonical_name
            # Showdown and Limitless exports write gender-difference species under
            # their bare genderless name, which defaults to the male form (e.g.
            # bare "Basculegion" is the male Blue-Striped form). Resolve the bare
            # name to that default so genuine legal teams aren't rejected.
            if gender_name == "male":
                aliases.setdefault(
                    normalize_showdown_name(base_name, convert_gender_suffix=True),
                    canonical_name,
                )
            continue

        regional_match = regional_form_pattern.match(species_name)
        if regional_match is not None:
            base_name = regional_match.group("base")
            form_name = regional_match.group("form").lower()
            for synonym in REGIONAL_FORM_SYNONYMS[form_name]:
                aliases[normalize_showdown_name(f"{synonym} {base_name}", convert_gender_suffix=True)] = canonical_name
                aliases[normalize_showdown_name(f"{base_name} {synonym}", convert_gender_suffix=True)] = canonical_name
            continue

        paldean_match = paldean_form_pattern.match(species_name)
        if paldean_match is not None:
            base_name = paldean_match.group("base")
            breed_name = paldean_match.group("breed")
            breed_variants = {breed_name, breed_name.removesuffix(" Breed")}
            for region_name in ("paldean", "paldea"):
                for breed_variant in breed_variants:
                    aliases[normalize_showdown_name(f"{region_name} {base_name} {breed_variant}", convert_gender_suffix=True)] = canonical_name
                    aliases[normalize_showdown_name(f"{base_name} {region_name} {breed_variant}", convert_gender_suffix=True)] = canonical_name

    return aliases


GENERATED_SPECIES_ALIASES = _build_generated_species_aliases()


def _normalized_item_name(item: str | None) -> str:
    return (item or "").strip().lower()


def _base_species_from_gender_suffix(normalized_species_name: str) -> str | None:
    if normalized_species_name.endswith("-male"):
        return normalized_species_name.removesuffix("-male")
    if normalized_species_name.endswith("-female"):
        return normalized_species_name.removesuffix("-female")
    return None


def _strip_trailing_gender_suffix_text(species_name: str) -> str:
    return re.sub(r"\s+\((?:M|F|Male|Female)\)$", "", species_name.strip(), flags=re.IGNORECASE)


def _normalized_species_name(species_name: str) -> str:
    lowered = species_name.strip().lower().replace("’", "'")
    if lowered in SHOWDOWN_SPECIES_ALIASES:
        return SHOWDOWN_SPECIES_ALIASES[lowered]
    normalized = normalize_showdown_name(species_name, convert_gender_suffix=True)
    if normalized in SHOWDOWN_SPECIES_ALIASES:
        return SHOWDOWN_SPECIES_ALIASES[normalized]
    if normalized in GENERATED_SPECIES_ALIASES:
        return GENERATED_SPECIES_ALIASES[normalized]
    base_species_name = _base_species_from_gender_suffix(normalized)
    if base_species_name:
        return SHOWDOWN_SPECIES_ALIASES.get(base_species_name) or GENERATED_SPECIES_ALIASES.get(base_species_name, base_species_name)
    return lowered


def _canonical_mega_name(species_name: str) -> str | None:
    stripped = _strip_trailing_gender_suffix_text(species_name)
    lowered = stripped.lower()
    if lowered.startswith("mega "):
        return stripped.lower()
    if "-mega-" in lowered:
        base_name, suffix = re.split(r"-mega-", stripped, maxsplit=1, flags=re.IGNORECASE)
        return f"Mega {base_name.strip()} {suffix.strip().upper()}".lower()
    if lowered.endswith("-mega"):
        return f"Mega {stripped[:-5].strip()}".lower()
    return None


def _base_species_from_mega_species(species_name: str) -> str | None:
    stripped = _strip_trailing_gender_suffix_text(species_name)
    lowered = stripped.lower()
    if lowered.startswith("mega "):
        base_name = stripped[5:].strip()
        if base_name.lower().endswith((" x", " y", " z")):
            return base_name[:-2].strip()
        return base_name
    if "-mega-" in lowered:
        return re.split(r"-mega-", stripped, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    if lowered.endswith("-mega"):
        return stripped[:-5].strip()
    return None


@dataclass(frozen=True)
class _RegulationLookups:
    """Normalized legality lookups for one regulation, compiled once and cached.

    Legality is decided against the *active* regulation's pool, not a global one, so every
    map here is derived from a specific RegulationEntry. Keys are normalized (lowercased /
    alias-resolved) so Showdown imports match regardless of spelling.
    """

    species_by_key: dict[str, str]
    item_by_key: dict[str, str]
    mega_by_key: dict[str, str]
    stone_to_base_keys: dict[str, tuple[str, ...]]
    stone_to_mega_key: dict[str, str]
    mega_to_required_item_key: dict[str, str]


_REGULATION_LOOKUPS_CACHE: dict[str, _RegulationLookups] = {}


def _regulation_lookups(regulation_id: str) -> _RegulationLookups:
    cached = _REGULATION_LOOKUPS_CACHE.get(regulation_id)
    if cached is not None:
        return cached

    regulation = get_regulation(regulation_id)
    species_by_key = {
        _normalized_species_name(species_name): species_name
        for species_name in regulation.eligible_species
    }
    item_by_key = {
        _normalized_item_name(item_name): item_name
        for item_name in regulation.allowed_held_items
    }
    mega_by_key = {
        mega_name.lower(): mega_name
        for mega_name in regulation.allowed_mega_evolutions
    }
    stone_to_base_keys = {
        _normalized_item_name(stone_name): tuple(
            _normalized_species_name(species_name) for species_name in species_names
        )
        for stone_name, species_names in regulation.mega_stone_to_base_species.items()
    }
    stone_to_mega_key = {
        _normalized_item_name(stone_name): mega_name.lower()
        for stone_name, mega_name in regulation.mega_stone_to_mega_name.items()
    }
    mega_to_required_item_key = {
        mega_key: stone_key for stone_key, mega_key in stone_to_mega_key.items()
    }

    lookups = _RegulationLookups(
        species_by_key=species_by_key,
        item_by_key=item_by_key,
        mega_by_key=mega_by_key,
        stone_to_base_keys=stone_to_base_keys,
        stone_to_mega_key=stone_to_mega_key,
        mega_to_required_item_key=mega_to_required_item_key,
    )
    _REGULATION_LOOKUPS_CACHE[regulation_id] = lookups
    return lookups


@dataclass(frozen=True)
class TeamLegalityIssue:
    code: str
    message: str
    member_name: str | None = None
    team_slot: int | None = None
    value: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "member_name": self.member_name,
            "team_slot": self.team_slot,
            "value": self.value,
        }


@dataclass(frozen=True)
class TeamLegalityResult:
    regulation_id: str
    is_legal: bool
    issues: tuple[TeamLegalityIssue, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "regulation_id": self.regulation_id,
            "is_legal": self.is_legal,
            "issues": [issue.to_dict() for issue in self.issues],
        }


class IllegalTeamError(ValueError):
    def __init__(self, legality: TeamLegalityResult) -> None:
        self.legality = legality
        lines = [f"Team is illegal for regulation '{legality.regulation_id}'."]
        lines.extend(f"- {issue.message}" for issue in legality.issues)
        super().__init__("\n".join(lines))


@dataclass(frozen=True)
class TournamentTeamEntry:
    slug: str
    regulation_id: str
    player_name: str
    placement: str
    event_name: str
    event_date: str
    source_archive_url: str
    source_event_url: str
    export_url: str
    team_text: str

    def to_dict(self, include_team_text: bool = True) -> dict[str, object]:
        payload: dict[str, object] = {
            "slug": self.slug,
            "regulation_id": self.regulation_id,
            "player_name": self.player_name,
            "placement": self.placement,
            "event_name": self.event_name,
            "event_date": self.event_date,
            "source_archive_url": self.source_archive_url,
            "source_event_url": self.source_event_url,
            "export_url": self.export_url,
        }
        if include_team_text:
            payload["team_text"] = self.team_text
        return payload


@dataclass(frozen=True)
class RegulationEntry:
    id: str
    display_name: str
    battle_type: str
    team_size: int
    source_ruleset_name: str
    source_ruleset_url: str
    source_eligible_pokemon_url: str
    source_held_items_url: str
    champions_status: str
    is_official_champions_regulation: bool
    notes: str
    eligible_species: tuple[str, ...]
    allowed_held_items: tuple[str, ...]
    allowed_mega_evolutions: tuple[str, ...]
    duplicate_species_disallowed: bool
    duplicate_held_items_disallowed: bool
    teams: tuple[TournamentTeamEntry, ...] = ()
    # Per-regulation Mega data and base-stat rebalances. Defaulted so a regulation without
    # Megas or stat changes can omit them; legality compiles these into normalized lookups.
    mega_stone_to_base_species: dict[str, tuple[str, ...]] = field(default_factory=dict)
    mega_stone_to_mega_name: dict[str, str] = field(default_factory=dict)
    stat_overrides: dict[str, dict[str, int]] = field(default_factory=dict)

    def to_dict(
        self,
        include_teams: bool = True,
        include_team_text: bool = False,
        include_rules: bool = False,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "id": self.id,
            "display_name": self.display_name,
            "battle_type": self.battle_type,
            "team_size": self.team_size,
            "source_ruleset_name": self.source_ruleset_name,
            "source_ruleset_url": self.source_ruleset_url,
            "source_eligible_pokemon_url": self.source_eligible_pokemon_url,
            "source_held_items_url": self.source_held_items_url,
            "champions_status": self.champions_status,
            "is_official_champions_regulation": self.is_official_champions_regulation,
            "notes": self.notes,
            "eligible_pokemon_count": len(self.eligible_species),
            "allowed_held_item_count": len(self.allowed_held_items),
            "allowed_mega_evolution_count": len(self.allowed_mega_evolutions),
            "duplicate_species_disallowed": self.duplicate_species_disallowed,
            "duplicate_held_items_disallowed": self.duplicate_held_items_disallowed,
            "team_count": len(self.teams),
        }
        if include_rules:
            payload["eligible_species"] = list(self.eligible_species)
            payload["allowed_held_items"] = list(self.allowed_held_items)
            payload["allowed_mega_evolutions"] = list(self.allowed_mega_evolutions)
            lookups = _regulation_lookups(self.id)
            payload["required_items_by_mega_species"] = {
                lookups.mega_by_key[mega_key]: lookups.item_by_key[required_item_key]
                for mega_key, required_item_key in sorted(lookups.mega_to_required_item_key.items())
                if mega_key in lookups.mega_by_key and required_item_key in lookups.item_by_key
            }
        if include_teams:
            payload["teams"] = [team.to_dict(include_team_text=include_team_text) for team in self.teams]
        return payload


_BUILTIN_REGULATIONS = (
    RegulationEntry(
        id=DEFAULT_REGULATION_ID,
        display_name="Pokemon Champions Regulation M-A",
        battle_type="double",
        team_size=6,
        source_ruleset_name="Pokemon Champions Regulation Set M-A",
        source_ruleset_url="https://news.pokemon-home.com/en/page/751.html",
        source_eligible_pokemon_url="https://web-view.app.pokemonchampions.jp/battle/pages/events/rs177501629259kmzbny/en/pokemon.html",
        source_held_items_url="https://www.serebii.net/pokemonchampions/items.shtml",
        champions_status="official",
        is_official_champions_regulation=True,
        notes=(
            "Official Pokemon Champions Regulation M-A. Teams must use only the official M-A eligible Pokemon, "
            "must use only allowed held items, may not duplicate Pokemon that share the same Pokedex number, and may "
            "not duplicate held items. Mega Evolution is allowed once per battle for the listed Mega Evolutions when "
            "the matching Mega Stone is held."
        ),
        eligible_species=_M_A_ELIGIBLE_SPECIES,
        allowed_held_items=_M_A_ALLOWED_HELD_ITEMS,
        allowed_mega_evolutions=_M_A_ALLOWED_MEGA_EVOLUTIONS,
        duplicate_species_disallowed=True,
        duplicate_held_items_disallowed=True,
        mega_stone_to_base_species=_M_A_MEGA_STONE_TO_BASE_SPECIES,
        mega_stone_to_mega_name=_M_A_MEGA_STONE_TO_MEGA_NAME,
    ),
    RegulationEntry(
        id=M_B_REGULATION_ID,
        display_name="Pokemon Champions Regulation M-B",
        battle_type="double",
        team_size=6,
        source_ruleset_name="Pokemon Champions Regulation Set M-B",
        source_ruleset_url="https://news.pokemon-home.com/en/page/776.html",
        source_eligible_pokemon_url="https://web-view.app.pokemonchampions.jp/battle/pages/events/rs178066986988lmoqpm/en/pokemon.html",
        source_held_items_url="https://www.serebii.net/pokemonchampions/items.shtml",
        champions_status="official",
        is_official_champions_regulation=True,
        notes=(
            "Ranked Battles used M-B from 17 June to 9 September 2026. The 2026 World "
            "Championships also used M-B. It extends M-A with additional species, items and "
            "Mega Evolutions. The duplicate species and item clauses still apply."
        ),
        eligible_species=_m_b.ELIGIBLE_SPECIES,
        allowed_held_items=_m_b.ALLOWED_HELD_ITEMS,
        allowed_mega_evolutions=_m_b.ALLOWED_MEGA_EVOLUTIONS,
        duplicate_species_disallowed=True,
        duplicate_held_items_disallowed=True,
        mega_stone_to_base_species=_m_b.MEGA_STONE_TO_BASE_SPECIES,
        mega_stone_to_mega_name=_m_b.MEGA_STONE_TO_MEGA_NAME,
        stat_overrides=_m_b.STAT_OVERRIDES,
    ),
    RegulationEntry(
        id=M_C_REGULATION_ID,
        display_name="Pokemon Champions Regulation M-C",
        battle_type="double",
        team_size=6,
        source_ruleset_name="Pokemon Champions Regulation Set M-C",
        source_ruleset_url="https://news.pokemon-home.com/en/page/816.html",
        source_eligible_pokemon_url="https://web-view.app.pokemonchampions.jp/battle/pages/events/rs178713870219xeaaio/en/pokemon.html",
        source_held_items_url="https://www.serebii.net/pokemonchampions/rankedbattle/regulationm-c.shtml",
        champions_status="official",
        is_official_champions_regulation=True,
        notes=(
            "Ranked Battles use M-C from 9 September 2026 at 02:00 UTC through 2 December "
            "2026 at 01:59 UTC. Teams may use one Mega Evolution per battle, including the "
            "new Z forms. Each Pokédex number and held item may appear only once on a team."
        ),
        eligible_species=_m_c.ELIGIBLE_SPECIES,
        allowed_held_items=_m_c.ALLOWED_HELD_ITEMS,
        allowed_mega_evolutions=_m_c.ALLOWED_MEGA_EVOLUTIONS,
        duplicate_species_disallowed=True,
        duplicate_held_items_disallowed=True,
        mega_stone_to_base_species=_m_c.MEGA_STONE_TO_BASE_SPECIES,
        mega_stone_to_mega_name=_m_c.MEGA_STONE_TO_MEGA_NAME,
    ),
)

_REGULATION_BY_ID = {regulation.id: regulation for regulation in _BUILTIN_REGULATIONS}


def _build_all_mega_stone_to_base_species() -> dict[str, tuple[str, ...]]:
    """Union of every regulation's Mega-stone -> base-species map.

    Regulation-agnostic consumers (e.g. the meta-ingest usage tokenizer) need to recognize a
    held Mega stone from any regulation, not just M-A's, so they read this union rather than a
    single regulation's table.
    """
    merged: dict[str, tuple[str, ...]] = {}
    for regulation in _BUILTIN_REGULATIONS:
        for stone_name, base_species in regulation.mega_stone_to_base_species.items():
            merged.setdefault(stone_name, base_species)
    return merged


ALL_MEGA_STONE_TO_BASE_SPECIES = _build_all_mega_stone_to_base_species()


def list_regulations() -> tuple[RegulationEntry, ...]:
    return _BUILTIN_REGULATIONS


def get_regulation(regulation_id: str) -> RegulationEntry:
    try:
        return _REGULATION_BY_ID[regulation_id]
    except KeyError as error:
        available = ", ".join(regulation.id for regulation in _BUILTIN_REGULATIONS)
        raise KeyError(f"Unknown regulation '{regulation_id}'. Available regulations: {available}") from error


def resolve_regulation_species_name(
    species_name: str,
    regulation_id: str = DEFAULT_REGULATION_ID,
) -> str | None:
    regulation = get_regulation(regulation_id)
    canonical_mega_name = _canonical_mega_name(species_name)
    if canonical_mega_name is not None:
        mega_species_by_key = {
            mega_species_name.lower(): mega_species_name
            for mega_species_name in regulation.allowed_mega_evolutions
        }
        resolved_mega_species = mega_species_by_key.get(canonical_mega_name)
        if resolved_mega_species is None:
            normalized_mega_name = _normalized_species_name(species_name)
            resolved_mega_species = mega_species_by_key.get(normalized_mega_name)
        if resolved_mega_species is not None:
            return resolved_mega_species

    normalized_species = _normalized_species_name(species_name)
    species_by_key = {
        _normalized_species_name(eligible_species_name): eligible_species_name
        for eligible_species_name in regulation.eligible_species
    }
    return species_by_key.get(normalized_species)


def resolve_regulation_pokemon_set(
    pokemon_set: PokemonSet,
    regulation_id: str = DEFAULT_REGULATION_ID,
    normalize_species: bool = True,
) -> PokemonSet:
    if _canonical_mega_name(pokemon_set.species) is not None:
        return pokemon_set

    lookups = _regulation_lookups(regulation_id)
    normalized_item = _normalized_item_name(pokemon_set.item)
    if normalized_item in lookups.stone_to_base_keys:
        allowed_base_species = set(lookups.stone_to_base_keys[normalized_item])
        base_species_name = _base_species_from_mega_species(pokemon_set.species) or pokemon_set.species
        normalized_base_species = _normalized_species_name(base_species_name)
        if normalized_base_species in allowed_base_species:
            expected_mega_name = lookups.mega_by_key.get(lookups.stone_to_mega_key[normalized_item])
            if expected_mega_name is not None and pokemon_set.species != expected_mega_name:
                return replace(pokemon_set, species=expected_mega_name)

    if not normalize_species:
        return pokemon_set

    resolved_species_name = resolve_regulation_species_name(pokemon_set.species, regulation_id=regulation_id)
    if resolved_species_name is None or resolved_species_name == pokemon_set.species:
        return pokemon_set
    return replace(pokemon_set, species=resolved_species_name)


def resolve_builder_option_source_species_name(species_name: str) -> str:
    return _base_species_from_mega_species(species_name) or species_name


_SPECIES_STAT_FIELD_BY_KEY = {
    "hp": "base_hp",
    "attack": "base_attack",
    "defense": "base_defense",
    "special_attack": "base_special_attack",
    "special_defense": "base_special_defense",
    "speed": "base_speed",
}


def apply_regulation_stat_overrides(
    species_data: SpeciesData,
    regulation_id: str | None,
) -> SpeciesData:
    """Apply a regulation's base-stat rebalances on top of the Champions baseline.

    The metadata provider serves the Champions baseline (equal to M-A). Regulations that
    rebalance a species carry a per-regulation ``stat_overrides`` delta,
    applied here at the regulation-aware boundary so the same provider cache serves every
    regulation. A regulation with no override for the species (the common case) is a no-op.
    """
    if regulation_id is None:
        return species_data
    try:
        regulation = get_regulation(regulation_id)
    except KeyError:
        return species_data
    overrides = regulation.stat_overrides.get((species_data.api_name or "").strip().lower())
    if not overrides:
        return species_data
    replacements = {
        _SPECIES_STAT_FIELD_BY_KEY[stat_key]: int(value)
        for stat_key, value in overrides.items()
        if stat_key in _SPECIES_STAT_FIELD_BY_KEY
    }
    if not replacements:
        return species_data
    return replace(species_data, **replacements)


def resolve_required_item_for_species(
    species_name: str,
    regulation_id: str = CATALOG_DEFAULT_REGULATION_ID,
) -> str | None:
    canonical_mega_name = _canonical_mega_name(species_name)
    if canonical_mega_name is None:
        return None

    lookups = _regulation_lookups(regulation_id)
    required_item_key = lookups.mega_to_required_item_key.get(canonical_mega_name)
    if required_item_key is None:
        return None

    return lookups.item_by_key.get(required_item_key, required_item_key)


def regulation_catalog_as_dict(
    include_team_text: bool = False,
    include_rules: bool = False,
) -> list[dict[str, object]]:
    return [
        regulation.to_dict(
            include_teams=True,
            include_team_text=include_team_text,
            include_rules=include_rules,
        )
        for regulation in _BUILTIN_REGULATIONS
    ]


def _species_clause_display_name(species_name: str, regulation_id: str = DEFAULT_REGULATION_ID) -> str:
    resolved_species = resolve_regulation_species_name(species_name, regulation_id=regulation_id) or species_name
    base_species = _base_species_from_mega_species(resolved_species) or resolved_species
    return re.sub(r"\s+\(.*\)$", "", base_species).strip()


def _species_clause_key(species_name: str, regulation_id: str = DEFAULT_REGULATION_ID) -> str:
    return _normalized_species_name(_species_clause_display_name(species_name, regulation_id=regulation_id))


def validate_team_legality(
    team: Iterable[PokemonSet],
    regulation_id: str = DEFAULT_REGULATION_ID,
) -> TeamLegalityResult:
    regulation = get_regulation(regulation_id)
    lookups = _regulation_lookups(regulation.id)
    team_sets = list(team)
    issues: list[TeamLegalityIssue] = []
    allowed_moves_cache: dict[str, frozenset[str]] = {}
    seen_species_clause: dict[str, tuple[str, str]] = {}
    seen_items: dict[str, str] = {}

    if len(team_sets) != regulation.team_size:
        issues.append(
            TeamLegalityIssue(
                code="invalid_team_size",
                message=(
                    f"{regulation.display_name} requires exactly {regulation.team_size} Pokemon, "
                    f"but this team has {len(team_sets)}."
                ),
                value=str(len(team_sets)),
            )
        )

    for index, pokemon_set in enumerate(team_sets, start=1):
        member_name = pokemon_set.display_name
        for message in stat_point_errors(pokemon_set.evs):
            issues.append(TeamLegalityIssue("invalid_stat_points", message, member_name, index))
        if not 1 <= len(pokemon_set.moves) <= 4:
            issues.append(TeamLegalityIssue(
                "invalid_move_count", f"{member_name} must have between one and four moves.", member_name, index
            ))
        seen_moves: set[str] = set()
        for move_name in pokemon_set.moves:
            move_key = normalize_showdown_name(move_name)
            if move_key in seen_moves:
                issues.append(TeamLegalityIssue(
                    "duplicate_move", f"{member_name} lists {move_name} more than once.", member_name, index, move_name
                ))
            seen_moves.add(move_key)
        normalized_species = _normalized_species_name(pokemon_set.species)
        normalized_item = _normalized_item_name(pokemon_set.item)
        declared_mega = _canonical_mega_name(pokemon_set.species)
        base_from_mega = _base_species_from_mega_species(pokemon_set.species)
        move_validation_species_name: str | None = None

        if declared_mega is not None:
            if declared_mega not in lookups.mega_by_key:
                issues.append(
                    TeamLegalityIssue(
                        code="illegal_mega_species",
                        message=f"{pokemon_set.species} is not an allowed Mega Evolution in {regulation.display_name}.",
                        member_name=member_name,
                        team_slot=index,
                        value=pokemon_set.species,
                    )
                )
            if base_from_mega is not None and _normalized_species_name(base_from_mega) not in lookups.species_by_key:
                issues.append(
                    TeamLegalityIssue(
                        code="illegal_species",
                        message=f"{base_from_mega} is not an eligible Pokemon in {regulation.display_name}.",
                        member_name=member_name,
                        team_slot=index,
                        value=base_from_mega,
                    )
                )
            elif base_from_mega is not None:
                move_validation_species_name = lookups.species_by_key[_normalized_species_name(base_from_mega)]
        elif normalized_species not in lookups.species_by_key:
            issues.append(
                TeamLegalityIssue(
                    code="illegal_species",
                    message=f"{pokemon_set.species} is not an eligible Pokemon in {regulation.display_name}.",
                    member_name=member_name,
                    team_slot=index,
                    value=pokemon_set.species,
                )
            )
        else:
            move_validation_species_name = lookups.species_by_key[normalized_species]

        if normalized_item and normalized_item not in lookups.item_by_key:
            issues.append(
                TeamLegalityIssue(
                    code="illegal_item",
                    message=f"{pokemon_set.item} is not an allowed held item in {regulation.display_name}.",
                    member_name=member_name,
                    team_slot=index,
                    value=pokemon_set.item,
                )
            )

        if normalized_item in lookups.stone_to_base_keys:
            allowed_base_species = set(lookups.stone_to_base_keys[normalized_item])
            species_key_for_stone = _normalized_species_name(base_from_mega or pokemon_set.species)
            if species_key_for_stone not in allowed_base_species:
                readable_species = ", ".join(lookups.species_by_key[species_key] for species_key in sorted(allowed_base_species))
                issues.append(
                    TeamLegalityIssue(
                        code="illegal_mega_stone_holder",
                        message=f"{pokemon_set.item} can only be held by {readable_species} in {regulation.display_name}.",
                        member_name=member_name,
                        team_slot=index,
                        value=pokemon_set.item,
                    )
                )
            expected_mega = lookups.stone_to_mega_key[normalized_item]
            if declared_mega is not None and declared_mega != expected_mega:
                issues.append(
                    TeamLegalityIssue(
                        code="mismatched_mega_species",
                        message=(
                            f"{pokemon_set.species} does not match {pokemon_set.item}; the matching Mega Evolution is "
                            f"{lookups.mega_by_key[expected_mega]}."
                        ),
                        member_name=member_name,
                        team_slot=index,
                        value=pokemon_set.species,
                    )
                )
        elif declared_mega is not None:
            issues.append(
                TeamLegalityIssue(
                    code="missing_mega_stone",
                    message=f"{pokemon_set.species} must hold its matching Mega Stone in {regulation.display_name}.",
                    member_name=member_name,
                    team_slot=index,
                    value=pokemon_set.item,
                )
            )

        if move_validation_species_name is not None:
            allowed_moves = allowed_moves_cache.get(move_validation_species_name)
            if allowed_moves is None:
                allowed_moves = frozenset(get_allowed_moves_for_species(move_validation_species_name, regulation.id))
                allowed_moves_cache[move_validation_species_name] = allowed_moves

            for move_name in pokemon_set.moves:
                if normalize_showdown_name(move_name) not in allowed_moves:
                    issues.append(
                        TeamLegalityIssue(
                            code="illegal_move",
                            message=(
                                f"{move_name} is not in {move_validation_species_name}'s Champions move list for "
                                f"{regulation.display_name}."
                            ),
                            member_name=member_name,
                            team_slot=index,
                            value=move_name,
                        )
                    )

        if regulation.duplicate_species_disallowed:
            species_clause_display_name = _species_clause_display_name(pokemon_set.species, regulation_id=regulation_id)
            species_clause_key = _species_clause_key(pokemon_set.species, regulation_id=regulation_id)
            previous_member = seen_species_clause.get(species_clause_key)
            if previous_member is not None:
                previous_holder, previous_species_display_name = previous_member
                issues.append(
                    TeamLegalityIssue(
                        code="duplicate_species",
                        message=(
                            f"{previous_holder} and {member_name} share the same Pokedex number "
                            f"({previous_species_display_name}), but duplicate Pokemon are not allowed in "
                            f"{regulation.display_name}."
                        ),
                        member_name=member_name,
                        team_slot=index,
                        value=species_clause_display_name,
                    )
                )
            else:
                seen_species_clause[species_clause_key] = (member_name, species_clause_display_name)

        if normalized_item and regulation.duplicate_held_items_disallowed:
            previous_holder = seen_items.get(normalized_item)
            item_display_name = lookups.item_by_key.get(normalized_item, pokemon_set.item)
            if previous_holder is not None:
                issues.append(
                    TeamLegalityIssue(
                        code="duplicate_item",
                        message=(
                            f"{item_display_name} appears on both {previous_holder} and {member_name}, "
                            f"but duplicate held items are not allowed in {regulation.display_name}."
                        ),
                        member_name=member_name,
                        team_slot=index,
                        value=item_display_name,
                    )
                )
            else:
                seen_items[normalized_item] = member_name

    return TeamLegalityResult(
        regulation_id=regulation.id,
        is_legal=not issues,
        issues=tuple(issues),
    )


def validate_team_legality_text(
    team_text: str,
    regulation_id: str = DEFAULT_REGULATION_ID,
) -> TeamLegalityResult:
    return validate_team_legality(parse_showdown_team(team_text), regulation_id=regulation_id)


def analyze_tournament_team(
    team_entry: TournamentTeamEntry,
    metadata_provider: MetadataProvider | None = None,
) -> TeamAnalysis:
    from .analyzer import analyze_team_text

    return analyze_team_text(
        team_entry.team_text,
        metadata_provider=metadata_provider,
        regulation_id=team_entry.regulation_id,
    )
