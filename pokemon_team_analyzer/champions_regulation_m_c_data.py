"""Pokémon Champions Regulation M-C, effective September 9, 2026.

Rules and Mega Evolutions: https://news.pokemon-home.com/en/page/816.html
Roster additions: https://news.pokemon-home.com/en/page/821.html
Items: https://www.serebii.net/pokemonchampions/rankedbattle/regulationm-c.shtml
"""
from . import champions_regulation_m_b_data as previous

NEW_SPECIES = (
    "Wigglytuff", "Persian", "Persian (Alolan Form)", "Farfetch'd", "Mr. Mime",
    "Swalot", "Salamence", "Gogoat", "Golisopod", "Rillaboom", "Cinderace",
    "Inteleon", "Thievul", "Toxtricity (Amped Form)", "Toxtricity (Low Key Form)",
    "Grapploct", "Perrserker", "Sirfetch'd", "Pincurchin", "Indeedee (Male)",
    "Indeedee (Female)", "Pawmot", "Arboliva", "Squawkabilly (Green Plumage)",
    "Squawkabilly (Blue Plumage)", "Squawkabilly (Yellow Plumage)",
    "Squawkabilly (White Plumage)", "Mabosstiff", "Baxcalibur",
)
NEW_GENERAL_ITEMS = (
    "Leek", "Rocky Helmet", "Air Balloon", "Red Card", "Binding Band", "Eject Button",
    "Normal Gem", "Terrain Extender", "Electric Seed", "Psychic Seed", "Misty Seed", "Grassy Seed",
)
NEW_MEGAS = (
    ("Mega Absol Z", "Absolite Z", ("Absol",)),
    ("Mega Salamence", "Salamencite", ("Salamence",)),
    ("Mega Garchomp Z", "Garchompite Z", ("Garchomp",)),
    ("Mega Lucario Z", "Lucarionite Z", ("Lucario",)),
    ("Mega Golisopod", "Golisopite", ("Golisopod",)),
    ("Mega Baxcalibur", "Baxcalibrite", ("Baxcalibur",)),
)

ELIGIBLE_SPECIES = (*previous.ELIGIBLE_SPECIES, *NEW_SPECIES)
ALLOWED_MEGA_EVOLUTIONS = (*previous.ALLOWED_MEGA_EVOLUTIONS, *(name for name, _, _ in NEW_MEGAS))
ALLOWED_HELD_ITEMS = (*previous.ALLOWED_HELD_ITEMS, *NEW_GENERAL_ITEMS, *(stone for _, stone, _ in NEW_MEGAS))
MEGA_STONE_TO_BASE_SPECIES = {**previous.MEGA_STONE_TO_BASE_SPECIES, **{stone: bases for _, stone, bases in NEW_MEGAS}}
MEGA_STONE_TO_MEGA_NAME = {**previous.MEGA_STONE_TO_MEGA_NAME, **{stone: name for name, stone, _ in NEW_MEGAS}}
