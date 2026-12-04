"""The gender-word filter: gender and age nouns become "person" or "people".

Used on every free text that reaches the agent, the screen or a report: perception sentences (the adapter)
and the facts the report writer gets (agentlab/report_writer.py). Pronouns are left to the report checker.
"""
from __future__ import annotations

import re

GENDER_AGE_WORDS = (
    "man", "men", "woman", "women", "male", "males", "female", "females", "boy", "boys", "girl", "girls",
    "lady", "ladies", "gentleman", "gentlemen", "guy", "guys", "he", "she", "him", "her", "his", "hers",
    "elderly", "young", "teenager", "teenagers", "child", "children", "kid", "kids",
)

# What neutral() replaces. Pronouns are left to the checker.
ONE_PERSON = ("man", "woman", "male", "female", "boy", "girl", "lady", "gentleman", "guy", "teenager", "child", "kid")
PEOPLE = ("men", "women", "males", "females", "boys", "girls", "ladies", "gentlemen", "guys", "teenagers",
          "children", "kids")
PERSON_NOUN = re.compile(rf"\b(?:{'|'.join(ONE_PERSON + PEOPLE)})\b", re.I)
PERSON_ADJECTIVE = re.compile(
    rf"\b(?:young|elderly|male|female)\s+(?=(?:{'|'.join(ONE_PERSON + PEOPLE)}|person|people)\b)", re.I)


def neutral(text: str) -> str:
    """Gender and age nouns become "person" or "people"."""
    def replace(found: re.Match) -> str:
        word = "people" if found[0].lower() in PEOPLE else "person"
        return word.capitalize() if found[0][0].isupper() else word

    text = re.sub(r"\b([Aa])n (?=elderly\b)", r"\1 ", text)
    return PERSON_NOUN.sub(replace, PERSON_ADJECTIVE.sub("", text))
