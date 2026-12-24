"""Détection de la langue de la question (FR / AR / Darija / EN / ES) - exigence 6 du CPS."""

from __future__ import annotations

import re
from dataclasses import dataclass

ARABE = re.compile(r"[\u0600-\u06FF]")
LATIN = re.compile(r"[a-zA-ZÀ-ÿ]")

# Mots très fréquents en darija, absents de l'arabe standard (MSA)
DARIJA_ARABE = {
    "شنو",
    "شنا",
    "واش",
    "شحال",
    "ديال",
    "بغيت",
    "كاين",
    "كاينة",
    "فين",
    "كيفاش",
    "علاش",
    "دابا",
    "بزاف",
    "ماشي",
    "غادي",
    "هاد",
    "هادي",
    "ديالنا",
    "مزيان",
    "دازو",
}
# (on évite les mots ambigus avec le français ou l'anglais, comme "fin" ou "had")
DARIJA_LATIN = {
    "chhal",
    "ch7al",
    "wach",
    "bghit",
    "dyal",
    "dial",
    "kifach",
    "3lach",
    "kayn",
    "kayna",
    "daba",
    "bzaf",
    "machi",
    "ghadi",
    "hadi",
    "mzyan",
    "jaw",
    "chno",
    "chnou",
    "f",
    "mn",
    "3la",
}

# Comment demander au LLM de répondre dans la bonne langue
CONSIGNES = {
    "fr": "Réponds en français.",
    "en": "Answer in English.",
    "es": "Responde en español.",
    "ar": "أجب باللغة العربية الفصحى.",
    "darija": "Réponds en darija marocaine, écrite en caractères arabes.",
    "darija_latin": "Réponds en darija marocaine écrite en lettres latines (arabizi).",
}


@dataclass(frozen=True)
class Langue:
    code: str  # fr, en, es, ar, darija, darija_latin
    nom: str
    consigne: str  # phrase à ajouter au prompt pour imposer la langue de réponse


NOMS = {
    "fr": "français",
    "en": "anglais",
    "es": "espagnol",
    "ar": "arabe",
    "darija": "darija",
    "darija_latin": "darija (arabizi)",
}


def _langue(code: str) -> Langue:
    return Langue(code, NOMS[code], CONSIGNES[code])


def detect_language(text: str) -> Langue:
    """Règles pour l'arabe et la darija (mal gérés par les détecteurs), puis langdetect."""
    mots = set(re.findall(r"\w+", text.lower()))
    if ARABE.search(text):
        return _langue("darija" if mots & DARIJA_ARABE else "ar")
    if len(mots & DARIJA_LATIN) >= 2 or ({"chhal", "ch7al", "wach", "bghit"} & mots):
        return _langue("darija_latin")
    if not LATIN.search(text):
        return _langue("fr")
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0  # résultats reproductibles
        code = detect(text)
    except Exception:
        return _langue("fr")
    return _langue(code if code in {"fr", "en", "es"} else "fr")
