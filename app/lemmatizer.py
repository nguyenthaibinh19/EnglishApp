"""Hybrid offline + optional context-AI lemmatization for Reading word saving.

Replaces naive surface-form saving (e.g. saving ``fietsten`` or ``went``) with
linguistically grounded base/citation form suggestions (``fietsen``, ``go``):

1. Curated high-frequency irregular tables (verbs, plurals, comparatives) per
   supported study language (``nl``, ``en``, ``de``, ``fr``, ``es``, ``it``, ``pt``).
2. Language-specific morphological candidate generation paired with offline
   dictionary/vocabulary headword verification (``high`` confidence rules work
   offline even without a dictionary pack; ``dict_only`` candidates require
   headword confirmation so valid base words like ``huis`` or ``morning`` are
   never corrupted).
3. Optional contextual AI resolver hook (``ai_resolver``) for ambiguous/context-
   dependent forms when available; fails safely back to the offline suggestion.

Never mutates ``VocabStore``, ``Progress``, ``AttemptHistory``, or sync state.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

import languages
from text_utils import entry_word, fold_accents, normalize, strip_tags, without_article, without_elision

_PUNCT_EDGE = ".,;:!?\"'“”‘’«»()[]{}…—–-"
_MAX_LEMMA_LEN = 80
_VOWELS = frozenset("aeiouyäöüéèêëáàâíìîïóòôúùû")


@dataclass(frozen=True)
class LemmaSuggestion:
    """Suggested base/citation form for a clicked word in Reading."""

    surface: str
    lemma: str
    language_code: str
    source: str  # irregular | dictionary | morphology | ai_context | surface
    changed: bool
    meaning_hint: str = ""
    part_of_speech: str = ""
    note: str = ""


# High-frequency irregular forms (past, participle, irregular present/plural/comparative).
_IRREGULARS: dict[str, dict[str, str]] = {
    "nl": {
        # zijn / hebben / gaan / doen / staan / zien / komen / modals
        "ben": "zijn", "bent": "zijn", "is": "zijn", "was": "zijn", "waren": "zijn", "geweest": "zijn",
        "heb": "hebben", "hebt": "hebben", "heeft": "hebben", "had": "hebben", "hadden": "hebben", "gehad": "hebben",
        "ga": "gaan", "gaat": "gaan", "ging": "gaan", "gingen": "gaan", "gegaan": "gaan",
        "doe": "doen", "doet": "doen", "deed": "doen", "deden": "doen", "gedaan": "doen",
        "sta": "staan", "staat": "staan", "stond": "staan", "stonden": "staan", "gestaan": "staan",
        "zie": "zien", "ziet": "zien", "zag": "zien", "zagen": "zien", "gezien": "zien",
        "kom": "komen", "komt": "komen", "kwam": "komen", "kwamen": "komen", "gekomen": "komen",
        "kan": "kunnen", "kunt": "kunnen", "kon": "kunnen", "konden": "kunnen", "gekund": "kunnen",
        "mag": "mogen", "mocht": "mogen", "mochten": "mogen", "gemogen": "mogen",
        "moet": "moeten", "moest": "moeten", "moesten": "moeten", "gemoeten": "moeten",
        "wil": "willen", "wilt": "willen", "wilde": "willen", "wilden": "willen", "gewild": "willen",
        "zal": "zullen", "zult": "zullen", "zou": "zullen", "zouden": "zullen",
        "weet": "weten", "wist": "weten", "wisten": "weten", "geweten": "weten",
        # strong / irregular verbs
        "zei": "zeggen", "zeiden": "zeggen", "gezegd": "zeggen",
        "gaf": "geven", "gaven": "geven", "gegeven": "geven",
        "nam": "nemen", "namen": "nemen", "genomen": "nemen",
        "liep": "lopen", "liepen": "lopen", "gelopen": "lopen",
        "schreef": "schrijven", "schreven": "schrijven", "geschreven": "schrijven",
        "las": "lezen", "lazen": "lezen", "gelezen": "lezen",
        "sprak": "spreken", "spraken": "spreken", "gesproken": "spreken",
        "at": "eten", "aten": "eten", "gegeten": "eten",
        "dronk": "drinken", "dronken": "drinken", "gedronken": "drinken",
        "sliep": "slapen", "sliepen": "slapen", "geslapen": "slapen",
        "kocht": "kopen", "kochten": "kopen", "gekocht": "kopen",
        "bracht": "brengen", "brachten": "brengen", "gebracht": "brengen",
        "dacht": "denken", "dachten": "denken", "gedacht": "denken",
        "zat": "zitten", "zaten": "zitten", "gezeten": "zitten",
        "lag": "liggen", "lagen": "liggen", "gelegen": "liggen",
        "bleef": "blijven", "bleven": "blijven", "gebleven": "blijven",
        "kreeg": "krijgen", "kregen": "krijgen", "gekregen": "krijgen",
        "vond": "vinden", "vonden": "vinden", "gevonden": "vinden",
        "hield": "houden", "hielden": "houden", "gehouden": "houden",
        "begon": "beginnen", "begonnen": "beginnen",
        "verloor": "verliezen", "verloren": "verliezen",
        "koos": "kiezen", "kozen": "kiezen", "gekozen": "kiezen",
        "vroeg": "vragen", "vroegen": "vragen", "gevraagd": "vragen",
        "droeg": "dragen", "droegen": "dragen", "gedragen": "dragen",
        "reed": "rijden", "reden": "rijden", "gereden": "rijden",
        "vloog": "vliegen", "vlogen": "vliegen", "gevlogen": "vliegen",
        "zwom": "zwemmen", "zwommen": "zwemmen", "gezwommen": "zwemmen",
        "zong": "zingen", "zongen": "zingen", "gezongen": "zingen",
        "viel": "vallen", "vielen": "vallen", "gevallen": "vallen",
        "stierf": "sterven", "stierven": "sterven", "gestorven": "sterven",
        "brak": "breken", "braken": "breken", "gebroken": "breken",
        "trok": "trekken", "trokken": "trekken", "getrokken": "trekken",
        "sloot": "sluiten", "sloten": "sluiten", "gesloten": "sluiten",
        "schoot": "schieten", "schoten": "schieten", "geschoten": "schieten",
        "bood": "bieden", "boden": "bieden", "geboden": "bieden",
        "hielp": "helpen", "hielpen": "helpen", "geholpen": "helpen",
        "werd": "worden", "werden": "worden", "geworden": "worden",
        "liet": "laten", "lieten": "laten", "gelaten": "laten",
        "keek": "kijken", "keken": "kijken", "gekeken": "kijken",
        "leek": "lijken", "leken": "lijken", "geleken": "lijken",
        "scheen": "schijnen", "schenen": "schijnen", "geschenen": "schijnen",
        "stak": "steken", "staken": "steken", "gestoken": "steken",
        "sprong": "springen", "sprongen": "springen", "gesprongen": "springen",
        "won": "winnen", "wonnen": "winnen", "gewonnen": "winnen",
        "zocht": "zoeken", "zochten": "zoeken", "gezocht": "zoeken",
        "sloeg": "slaan", "sloegen": "slaan", "geslagen": "slaan",
        "vergat": "vergeten", "vergaten": "vergeten",
        "begreep": "begrijpen", "begrepen": "begrijpen",
        # irregular / voicing-shift plurals
        "kinderen": "kind", "steden": "stad", "leden": "lid", "schepen": "schip",
        "wegen": "weg", "dagen": "dag", "glazen": "glas", "daken": "dak",
        "baden": "bad", "gaten": "gat", "paden": "pad", "eieren": "ei",
        "bladeren": "blad", "huizen": "huis", "brieven": "brief", "duiven": "duif",
        "wolven": "wolf", "dieven": "dief", "golven": "golf", "laarzen": "laars",
        "prijzen": "prijs", "reizen": "reis", "muizen": "muis", "bomen": "boom",
        "mannen": "man", "vrouwen": "vrouw", "mensen": "mens", "jongens": "jongen",
        "meisjes": "meisje",
        # irregular comparatives / superlatives
        "beter": "goed", "betere": "goed", "beste": "goed",
        "meer": "veel", "meest": "veel", "meeste": "veel",
        "minder": "weinig", "minst": "weinig", "minste": "weinig",
        "liever": "graag", "liefst": "graag", "liefste": "graag",
    },
    "en": {
        "am": "be", "is": "be", "are": "be", "was": "be", "were": "be", "been": "be", "being": "be",
        "has": "have", "had": "have", "having": "have",
        "does": "do", "did": "do", "done": "do", "doing": "do",
        "went": "go", "gone": "go", "goes": "go", "going": "go",
        "said": "say", "made": "make", "knew": "know", "known": "know",
        "thought": "think", "took": "take", "taken": "take",
        "seen": "see", "came": "come", "gave": "give", "given": "give",
        "found": "find", "told": "tell", "became": "become",
        "felt": "feel", "brought": "bring", "began": "begin", "begun": "begin",
        "kept": "keep", "held": "hold", "wrote": "write", "written": "write",
        "stood": "stand", "heard": "hear", "meant": "mean", "met": "meet",
        "ran": "run", "paid": "pay", "sat": "sit", "spoke": "speak", "spoken": "speak",
        "led": "lead", "grew": "grow", "grown": "grow", "lost": "lose",
        "fell": "fall", "fallen": "fall", "sent": "send", "built": "build",
        "understood": "understand", "drew": "draw", "drawn": "draw",
        "broke": "break", "broken": "break", "spent": "spend",
        "rose": "rise", "risen": "rise", "drove": "drive", "driven": "drive",
        "bought": "buy", "wore": "wear", "worn": "wear", "chose": "choose", "chosen": "choose",
        "ate": "eat", "eaten": "eat", "drank": "drink", "drunk": "drink",
        "slept": "sleep", "taught": "teach", "caught": "catch",
        "flew": "fly", "flown": "fly", "forgot": "forget", "forgotten": "forget",
        "sang": "sing", "sung": "sing", "swam": "swim", "swum": "swim",
        "won": "win", "sold": "sell", "got": "get", "gotten": "get",
        # irregular plurals
        "children": "child", "men": "man", "women": "woman", "people": "person",
        "mice": "mouse", "feet": "foot", "teeth": "tooth", "geese": "goose",
        "lives": "life", "knives": "knife", "wives": "wife", "leaves": "leaf",
        "wolves": "wolf", "shelves": "shelf", "halves": "half", "thieves": "thief",
        "loaves": "loaf",
        # irregular comparatives
        "better": "good", "best": "good", "worse": "bad", "worst": "bad",
        "further": "far", "furthest": "far", "farther": "far", "farthest": "far",
        "less": "little", "least": "little", "more": "much", "most": "much",
    },
    "de": {
        "bin": "sein", "bist": "sein", "ist": "sein", "sind": "sein", "seid": "sein",
        "war": "sein", "waren": "sein", "gewesen": "sein",
        "habe": "haben", "hast": "haben", "hat": "haben", "hatte": "haben", "hatten": "haben", "gehabt": "haben",
        "ging": "gehen", "gingen": "gehen", "gegangen": "gehen",
        "kam": "kommen", "kamen": "kommen", "gekommen": "kommen",
        "sah": "sehen", "sahen": "sehen", "gesehen": "sehen",
        "gab": "geben", "gaben": "geben", "gegeben": "geben",
        "nahm": "nehmen", "nahmen": "nehmen", "genommen": "nehmen",
        "sprach": "spreken", "gesprochen": "sprechen",
        "schrieb": "schreiben", "geschrieben": "schreiben",
        "las": "lesen", "gelesen": "lesen",
        "aß": "essen", "gegessen": "essen", "trank": "trinken", "getrunken": "trinken",
        "kinder": "kind", "häuser": "haus", "bücher": "buch", "männer": "mann",
        "besser": "gut", "beste": "gut", "mehr": "viel",
    },
    "fr": {
        "suis": "être", "es": "être", "est": "être", "sommes": "être", "êtes": "être", "sont": "être",
        "étais": "être", "était": "être", "étaient": "être", "été": "être",
        "ai": "avoir", "as": "avoir", "avons": "avoir", "avez": "avoir", "ont": "avoir",
        "avais": "avoir", "avait": "avoir", "avaient": "avoir", "eu": "avoir",
        "vais": "aller", "vas": "aller", "va": "aller", "allons": "aller", "allez": "aller",
        "vont": "aller", "allé": "aller", "allée": "aller", "allés": "aller",
        "fais": "faire", "fait": "faire", "faisons": "faire", "faites": "faire", "font": "faire",
        "dis": "dire", "dit": "dire", "disons": "dire", "dites": "dire", "disent": "dire",
        "peux": "pouvoir", "peut": "pouvoir", "pouvons": "pouvoir", "peuvent": "pouvoir", "pu": "pouvoir",
        "veux": "vouloir", "veut": "vouloir", "voulons": "vouloir", "veulent": "vouloir", "voulu": "vouloir",
        "sais": "savoir", "sait": "savoir", "savons": "savoir", "savent": "savoir", "su": "savoir",
        "viens": "venir", "vient": "venir", "venons": "venir", "viennent": "venir", "venu": "venir",
        "pris": "prendre", "vu": "voir", "lu": "lire", "écrit": "écrire", "bu": "boire",
        "chevaux": "cheval", "journaux": "journal", "yeux": "œil", "travaux": "travail",
        "meilleur": "bon", "meilleure": "bon", "mieux": "bien",
    },
    "es": {
        "soy": "ser", "eres": "ser", "somos": "ser", "son": "ser", "fui": "ser", "fue": "ser", "fueron": "ser", "sido": "ser",
        "estoy": "estar", "estás": "estar", "está": "estar", "están": "estar", "estuve": "estar", "estuvo": "estar",
        "tengo": "tener", "tienes": "tener", "tiene": "tener", "tienen": "tener", "tuve": "tener", "tuvo": "tener",
        "hago": "hacer", "haces": "hacer", "hace": "hacer", "hice": "hacer", "hizo": "hacer", "hecho": "hacer",
        "voy": "ir", "vas": "ir", "va": "ir", "vamos": "ir", "van": "ir",
        "digo": "decir", "dice": "decir", "dijo": "decir", "dicho": "decir",
        "puedo": "poder", "puede": "poder", "pudo": "poder", "podido": "poder",
        "quiero": "querer", "quiere": "querer", "quiso": "querer",
        "visto": "ver", "escrito": "escribir", "abierto": "abrir", "vuelto": "volver",
        "mejor": "bueno", "peor": "malo",
    },
    "it": {
        "sono": "essere", "sei": "essere", "siamo": "essere", "stato": "essere", "stata": "essere",
        "ho": "avere", "hai": "avere", "ha": "avere", "abbiamo": "avere", "hanno": "avere", "avuto": "avere",
        "vado": "andare", "vai": "andare", "andiamo": "andare", "vanno": "andare",
        "faccio": "fare", "fai": "fare", "fatto": "fare",
        "dico": "dire", "detto": "dire", "visto": "vedere", "scritto": "scrivere",
        "uomini": "uomo", "migliore": "buono", "peggiore": "cattivo",
    },
    "pt": {
        "sou": "ser", "és": "ser", "somos": "ser", "são": "ser", "fui": "ser", "foi": "ser", "foram": "ser", "sido": "ser",
        "estou": "estar", "está": "estar", "estão": "estar", "estive": "estar", "esteve": "estar",
        "tenho": "ter", "tem": "ter", "têm": "ter", "tive": "ter", "teve": "ter",
        "faço": "fazer", "faz": "fazer", "fiz": "fazer", "fez": "fazer", "feito": "fazer",
        "vou": "ir", "vai": "ir", "vamos": "ir", "vão": "ir",
        "digo": "dizer", "disse": "dizer", "dito": "dizer",
        "melhor": "bom", "pior": "mau",
    },
}
# Fix German typo in table above ("sprach": "sprechen").
_IRREGULARS["de"]["sprach"] = "sprechen"

# Words that look like inflections (e.g. end in -ing/-ed/-s) but are base words.
_BASE_STOPWORDS: dict[str, frozenset[str]] = {
    "en": frozenset({
        "bring", "king", "ring", "sing", "spring", "string", "swing", "thing",
        "wing", "morning", "evening", "nothing", "something", "anything",
        "everything", "during", "building", "feeling", "meaning", "wedding",
        "bed", "red", "fed", "led", "shed", "sled", "speed", "need", "seed",
        "feed", "weed", "bleed", "breed", "hundred", "indeed", "instead",
        "bus", "gas", "yes", "this", "his", "thus", "plus", "focus", "campus",
        "glass", "class", "grass", "pass", "mass", "less", "mess", "dress",
        "press", "stress", "across", "always", "sometimes", "perhaps",
        "series", "species",
    }),
    "nl": frozenset({
        "huis", "fiets", "mens", "prijs", "reis", "muis", "glas", "gras",
        "klas", "jas", "tas", "kas", "les", "fles", "mes", "zes", "bus",
        "kus", "zus", "ons", "eens", "soms", "vaak", "alles", "iets", "niets",
        "beide", "buiten", "binnen", "boven", "beneden", "tussen", "tegen",
        "zonder", "onder", "achter", "over", "samen", "alleen", "morgen",
        "gisteren", "vandaag", "eten", "drinken", "slapen", "lopen", "fietsen",
        "werken", "leren", "lezen", "schrijven", "spreken", "praten", "wonen",
        "spelen", "maken", "kopen", "geven", "nemen", "zien", "komen", "gaan",
        "zijn", "hebben", "doen", "staan", "zitten", "liggen", "blijven",
        "gebeuren", "gebruiken", "geloven", "genieten", "gewoon", "gezellig",
        "gelukkig", "gezond", "geduld", "gezin", "gevoel", "geluid", "gevaar",
        "gesprek", "gebouw", "gebied", "geheim", "geheugen",
    }),
}


def clean_surface(word: str, language_code: str) -> str:
    """Trim edge punctuation and leading elisions (e.g. French l'homme -> homme)."""
    raw = str(word or "").strip().strip(_PUNCT_EDGE)
    if not raw:
        return ""
    lang = languages.resolve_language(language_code)
    cleaned = without_elision(raw, lang.elisions).strip(_PUNCT_EDGE)
    return cleaned or raw


def _is_vowel(ch: str) -> bool:
    return ch.lower() in _VOWELS


def _nl_stem_to_infinitives(stem: str, *, voiced_suffix: bool = False) -> list[str]:
    """Expand a Dutch verb stem (from -te/-de/ge-...-t/-d) into plausible infinitives.

    Respects Dutch 't kofschip phonology: voicing restoration (f->v, s->z) only
    applies when the inflection used a voiced suffix (-de/-den/-d, e.g. leefde ->
    leven, gereisd -> reizen), never for voiceless -te/-ten/-t (fietsten -> fietsen).
    """
    out: list[str] = []

    def add(value: str):
        if len(value) >= 3 and value not in out:
            out.append(value)

    if len(stem) < 2:
        return out
    # Open-syllable long vowel reduction: maak -> maken, speel -> spelen, woon -> wonen
    if (
        len(stem) >= 4
        and not _is_vowel(stem[-1])
        and _is_vowel(stem[-2])
        and stem[-2] == stem[-3]
    ):
        reduced = stem[:-3] + stem[-2] + stem[-1]
        if voiced_suffix and reduced.endswith("f"):
            add(reduced[:-1] + "ven")
        elif voiced_suffix and reduced.endswith("s"):
            add(reduced[:-1] + "zen")
        add(reduced + "en")

    # Voicing restoration for voiced suffixes: leef -> leven, reis -> reizen, geloof -> geloven
    if voiced_suffix and stem.endswith("f") and len(stem) >= 3:
        add(stem[:-1] + "ven")
    if voiced_suffix and stem.endswith("s") and len(stem) >= 3:
        add(stem[:-1] + "zen")

    # Short vowel doubling in closed syllable: pak -> pakken, zet -> zetten, stop -> stoppen
    if (
        len(stem) >= 3
        and not _is_vowel(stem[-1])
        and _is_vowel(stem[-2])
        and not _is_vowel(stem[-3])
        and stem[-1] not in ("w", "j", "h", "v", "z")
    ):
        add(stem + stem[-1] + "en")

    # Default regular infinitive: werk -> werken, fiets -> fietsen
    add(stem + "en")
    return out


def _nl_candidates(word: str) -> list[tuple[str, str]]:
    """Return [(candidate_lemma, confidence)] for Dutch."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, conf: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, conf))

    if word in _BASE_STOPWORDS["nl"]:
        return out

    # 1. Past participle: ge + stem + t/d (gewerkt -> werken, gemaakt -> maken, gereisd -> reizen)
    if word.startswith("ge") and len(word) >= 6 and word[-1] in ("t", "d"):
        inner = word[2:-1]
        voiced = word[-1] == "d"
        for idx, inf in enumerate(_nl_stem_to_infinitives(inner, voiced_suffix=voiced)):
            add(inf, "high" if idx == 0 else "dict_only")
        # Stem already ends in t/d (gepraat -> praten, geantwoord -> antwoorden)
        for inf in _nl_stem_to_infinitives(word[2:], voiced_suffix=voiced):
            add(inf, "dict_only")

    # 2. Weak past tense: -ten / -den / -te / -de (fietsten -> fietsen, maakte -> maken, leefde -> leven)
    for suffix in ("ten", "den", "te", "de"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            stem = word[: -len(suffix)]
            voiced = suffix in ("den", "de")
            is_plural_past = suffix in ("ten", "den")
            infs = _nl_stem_to_infinitives(stem, voiced_suffix=voiced)
            for idx, inf in enumerate(infs):
                conf = "high" if (idx == 0 and (is_plural_past or not stem.endswith(("g", "m", "k", "r", "l")))) else "dict_only"
                # Common verb stems ending in k/l/r/m/n with -te/-de (maakte, werkte, speelde, woonde, leerde, hoorde)
                if idx == 0 and suffix in ("te", "de") and (
                    (len(stem) >= 4 and _is_vowel(stem[-2]) and stem[-2] == stem[-3])
                    or stem.endswith(("rk", "ts", "ch", "sp", "nt", "nd", "rd"))
                ):
                    conf = "high"
                add(inf, conf)

    # 3. Diminutives: -etje / -tje / -pje / -je (huisje -> huis, boompje -> boom, tafeltje -> tafel)
    for dim in ("etjes", "etje", "tjes", "tje", "pjes", "pje", "jes", "je"):
        if word.endswith(dim) and len(word) - len(dim) >= 3:
            base = word[: -len(dim)]
            add(base, "dict_only")
            if len(base) >= 3 and base[-1] == base[-2]:
                add(base[:-1], "dict_only")

    # 4. Present tense 2nd/3rd person -t (werkt -> werken, maakt -> maken, fietst -> fietsen)
    if word.endswith("t") and len(word) >= 4 and not word.endswith(("cht", "st", "kt", "pt", "ft")):
        for inf in _nl_stem_to_infinitives(word[:-1]):
            add(inf, "dict_only")
    elif word.endswith("t") and len(word) >= 5:
        for inf in _nl_stem_to_infinitives(word[:-1]):
            add(inf, "dict_only")

    # 5. Plurals & inflected adjectives: -en / -s / -e
    if word.endswith("en") and len(word) >= 5:
        stem = word[:-2]
        add(stem, "dict_only")
        # Doubled consonant: katten -> kat, koppen -> kop
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1], "dict_only")
        # Open-syllable vowel doubling: bomen -> boom, dagen -> dag, ramen -> raam
        if len(stem) >= 3 and not _is_vowel(stem[-1]) and _is_vowel(stem[-2]) and not _is_vowel(stem[-3]):
            add(stem[:-1] + stem[-2] + stem[-1], "dict_only")
        if stem.endswith("v"):
            add(stem[:-1] + "f", "dict_only")
            if len(stem) >= 3 and _is_vowel(stem[-2]):
                add(stem[:-2] + stem[-2] + stem[-2] + "f", "dict_only")
        if stem.endswith("z"):
            add(stem[:-1] + "s", "dict_only")
            if len(stem) >= 3 and _is_vowel(stem[-2]):
                add(stem[:-2] + stem[-2] + stem[-2] + "s", "dict_only")

    if word.endswith("s") and len(word) >= 4 and not word.endswith(("is", "us", "ss")):
        add(word[:-1], "dict_only")

    if word.endswith("e") and len(word) >= 4:
        stem = word[:-1]
        add(stem, "dict_only")
        if len(stem) >= 3 and not _is_vowel(stem[-1]) and _is_vowel(stem[-2]) and not _is_vowel(stem[-3]):
            add(stem[:-1] + stem[-2] + stem[-1], "dict_only")
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1], "dict_only")

    return out


def _en_candidates(word: str) -> list[tuple[str, str]]:
    """Return [(candidate_lemma, confidence)] for English."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, conf: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, conf))

    if word in _BASE_STOPWORDS["en"]:
        return out

    # -ies -> -y (studies -> study, cities -> city)
    if word.endswith("ies") and len(word) >= 5:
        add(word[:-3] + "y", "high")

    # -ied -> -y (studied -> study, carried -> carry)
    if word.endswith("ied") and len(word) >= 5:
        add(word[:-3] + "y", "high")

    # -ier / -iest -> -y (happier/happiest -> happy)
    if word.endswith("iest") and len(word) >= 6:
        add(word[:-4] + "y", "high")
    if word.endswith("ier") and len(word) >= 5:
        add(word[:-3] + "y", "dict_only")

    # -ing (running -> run, making -> make, studying -> study, working -> work)
    if word.endswith("ing") and len(word) >= 5:
        stem = word[:-3]
        if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
            add(stem[:-1], "high")
        add(stem, "dict_only")
        add(stem + "e", "dict_only")
        if stem.endswith("y") and len(stem) >= 3:
            add(stem, "high")

    # -ed (stopped -> stop, liked -> like, worked -> work)
    if word.endswith("ed") and len(word) >= 4:
        stem = word[:-2]
        if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
            add(stem[:-1], "high")
        add(stem, "dict_only")
        add(stem + "e", "dict_only")

    # -es / -s (watches -> watch, boxes -> box, books -> book)
    if word.endswith(("ches", "shes", "xes", "zes", "sses")) and len(word) >= 5:
        add(word[:-2], "high")
    elif word.endswith("es") and len(word) >= 4:
        add(word[:-2], "dict_only")
        add(word[:-1], "dict_only")
    elif word.endswith("s") and len(word) >= 4 and not word.endswith(("ss", "us", "is")):
        add(word[:-1], "dict_only")

    # -er / -est
    for suf in ("est", "er"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            stem = word[: -len(suf)]
            if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
                add(stem[:-1], "dict_only")
            add(stem, "dict_only")
            add(stem + "e", "dict_only")

    return out


def _de_candidates(word: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, conf: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, conf))

    if word.startswith("ge") and word.endswith("t") and len(word) >= 6:
        add(word[2:-1] + "en", "high")
    for suf in ("test", "ten", "tet", "te"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "en", "dict_only")
    for suf in ("st", "t"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "en", "dict_only")
    for suf in ("ern", "en", "er", "es", "e", "n", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)], "dict_only")
    return out


def _fr_candidates(word: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, conf: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, conf))

    if word.endswith("aux") and len(word) >= 5:
        add(word[:-3] + "al", "dict_only")
    for suf in ("aient", "ions", "iez", "ais", "ait", "ons", "ez", "ent", "ées", "ée", "és", "é"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "er", "dict_only")
    for suf in ("es", "s", "x", "e"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)], "dict_only")
    return out


def _es_it_pt_candidates(word: str, code: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, conf: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, conf))

    if code in ("es", "pt"):
        if word.endswith("ando") and len(word) >= 6:
            add(word[:-4] + "ar", "high")
        if word.endswith("iendo") and len(word) >= 7:
            add(word[:-5] + "er", "dict_only")
            add(word[:-5] + "ir", "dict_only")
        if word.endswith(("ados", "adas", "ado", "ada")) and len(word) >= 6:
            stem = re.sub(r"ad[oa]s?$", "", word)
            if len(stem) >= 3:
                add(stem + "ar", "dict_only")
        if word.endswith("ces") and len(word) >= 5:
            add(word[:-3] + "z", "dict_only")
        for suf in ("es", "s"):
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                add(word[: -len(suf)], "dict_only")
    elif code == "it":
        if word.endswith("ando") and len(word) >= 6:
            add(word[:-4] + "are", "high")
        for suf in ("ato", "ata", "ati", "ate"):
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                add(word[: -len(suf)] + "are", "dict_only")
        if word.endswith(("i", "e")) and len(word) >= 4:
            add(word[:-1] + "o", "dict_only")
            add(word[:-1] + "a", "dict_only")
    return out


def generate_lemma_candidates(word: str, language_code: str) -> list[tuple[str, str]]:
    """Generate ordered ``(candidate_lemma, confidence)`` pairs for ``word``."""
    code = str(language_code or "").strip().lower()
    norm = normalize(clean_surface(word, code))
    if len(norm) < 2:
        return []
    if code == "nl":
        return _nl_candidates(norm)
    if code == "en":
        return _en_candidates(norm)
    if code == "de":
        return _de_candidates(norm)
    if code == "fr":
        return _fr_candidates(norm)
    if code in ("es", "it", "pt"):
        return _es_it_pt_candidates(norm, code)
    return []


def lemma_lookup_keys(word: str, language_code: str) -> list[str]:
    """Ordered candidate headwords to assist dictionary lookup (lemma-first when irregular)."""
    code = str(language_code or "").strip().lower()
    cleaned = clean_surface(word, code)
    norm = normalize(cleaned)
    if len(norm) < 2:
        return []
    keys: list[str] = []

    def add(v: str):
        v = normalize(v)
        if len(v) >= 2 and v not in keys:
            keys.append(v)

    irreg = _IRREGULARS.get(code, {}).get(norm)
    if irreg:
        add(irreg)
    for cand, _conf in generate_lemma_candidates(norm, code):
        add(cand)
    add(norm)
    return keys


def find_existing_vocab_entry(store, word: str, language_code: str) -> Optional[dict]:
    """Find an existing VocabStore entry matching ``word`` directly or without article."""
    if store is None or not word:
        return None
    idx = store.index_of(word)
    if idx is not None:
        return store.get(idx)
    lang = languages.resolve_language(language_code)
    target_bare = without_elision(
        without_article(normalize(word), lang.articles), lang.elisions
    )
    if not target_bare:
        return None
    for entry in store.all():
        existing_bare = without_elision(
            without_article(normalize(strip_tags(entry_word(entry))), lang.articles),
            lang.elisions,
        )
        if existing_bare == target_bare:
            return entry
    return None


def _sanitize_ai_suggestion(
    payload: object,
    *,
    surface: str,
    language_code: str,
) -> Optional[LemmaSuggestion]:
    """Validate optional contextual AI lemma output before trusting it."""
    if not isinstance(payload, dict):
        return None
    raw_value = str(payload.get("lemma") or payload.get("citation_form") or "").strip()
    if not raw_value or "\n" in raw_value or "\r" in raw_value:
        return None
    raw_lemma = " ".join(raw_value.split())
    if not raw_lemma or len(raw_lemma) > _MAX_LEMMA_LEN:
        return None
    # Reject malformed multi-sentence or punctuation-only AI responses.
    if len(raw_lemma.split()) > 4:
        return None
    if not re.search(r"[^\W\d_]", raw_lemma, re.UNICODE):
        return None
    meaning = " ".join(str(payload.get("meaning") or payload.get("meaning_hint") or "").split())[:160]
    pos = " ".join(str(payload.get("part_of_speech") or payload.get("pos") or "").split())[:32]
    note = " ".join(str(payload.get("note") or "").split())[:120]
    changed = normalize(raw_lemma) != normalize(surface)
    return LemmaSuggestion(
        surface=surface,
        lemma=raw_lemma,
        language_code=language_code,
        source="ai_context",
        changed=changed,
        meaning_hint=meaning,
        part_of_speech=pos,
        note=note,
    )


def resolve_lemma(
    surface: str,
    language_code: str,
    *,
    sentence: str = "",
    native_code: str = "vi",
    headword_exists: Optional[Callable[[str, str], bool]] = None,
    existing_words: Optional[Iterable[str]] = None,
    ai_resolver: Optional[Callable[[str, str, str, str], Optional[dict]]] = None,
) -> LemmaSuggestion:
    """Resolve a clicked surface word to its suggested canonical base/citation form.

    Resolution order:
    1. Optional contextual ``ai_resolver(surface, sentence, language_code, native_code)``
       (only when caller explicitly passes one; errors fall back safely offline).
    2. Curated irregular table for ``language_code``.
    3. Morphological candidates verified against ``existing_words`` or offline
       ``headword_exists(candidate, language_code)`` (dictionary oracle).
    4. High-confidence morphological candidate when no dictionary pack is installed.
    5. Cleaned surface form (unchanged).
    """
    code = str(language_code or "").strip().lower()
    cleaned = clean_surface(surface, code)
    norm = normalize(cleaned)
    if not cleaned:
        return LemmaSuggestion(
            surface=str(surface or "").strip(),
            lemma=str(surface or "").strip(),
            language_code=code,
            source="surface",
            changed=False,
        )

    # 1. Optional contextual AI resolver (safe fallback on any failure).
    if callable(ai_resolver):
        try:
            ai_payload = ai_resolver(cleaned, sentence or "", code, native_code or "vi")
        except Exception:
            ai_payload = None
        validated = _sanitize_ai_suggestion(
            ai_payload, surface=cleaned, language_code=code
        )
        if validated is not None:
            return validated

    # Prepare normalized set of learner's existing words (bare + full) as an instant local oracle.
    lang = languages.resolve_language(code)
    vocab_bare: dict[str, str] = {}
    if existing_words is not None:
        for item in existing_words:
            text = strip_tags(str(item or "")).strip()
            if not text:
                continue
            bare = without_elision(
                without_article(normalize(text), lang.articles), lang.elisions
            )
            if bare and bare not in vocab_bare:
                vocab_bare[bare] = text

    # 2. Curated irregular table.
    irreg = _IRREGULARS.get(code, {}).get(norm)
    if irreg:
        # Preserve learner's existing citation form (e.g. "het kind") if already in list.
        chosen = vocab_bare.get(normalize(irreg), irreg)
        return LemmaSuggestion(
            surface=cleaned,
            lemma=chosen,
            language_code=code,
            source="irregular",
            changed=normalize(chosen) != norm,
        )

    # 3. Morphological candidates verified against existing vocab or offline dictionary oracle.
    candidates = generate_lemma_candidates(norm, code)
    # First: if learner already has an exact bare match for a candidate, surface that citation form.
    for cand, _conf in candidates:
        if cand in vocab_bare:
            chosen = vocab_bare[cand]
            return LemmaSuggestion(
                surface=cleaned,
                lemma=chosen,
                language_code=code,
                source="dictionary",
                changed=normalize(chosen) != norm,
            )

    # Next: if surface itself is already a dictionary headword AND has no high-confidence inflection,
    # keep surface (prevents over-stemming valid words like "tafel" or "werk").
    oracle = headword_exists
    if oracle is None:
        try:
            import dictionary

            oracle = dictionary.has_headword
        except Exception:
            oracle = None

    def _in_dict(word_cand: str) -> bool:
        if not callable(oracle):
            return False
        try:
            return bool(oracle(word_cand, code))
        except Exception:
            return False

    surface_is_headword = _in_dict(norm)
    if candidates and callable(oracle):
        for cand, conf in candidates:
            if surface_is_headword and conf != "high":
                continue
            if _in_dict(cand):
                return LemmaSuggestion(
                    surface=cleaned,
                    lemma=cand,
                    language_code=code,
                    source="dictionary",
                    changed=normalize(cand) != norm,
                )

    # 4. High-confidence morphological fallback when no offline dictionary pack verified a hit.
    for cand, conf in candidates:
        if conf == "high":
            return LemmaSuggestion(
                surface=cleaned,
                lemma=cand,
                language_code=code,
                source="morphology",
                changed=normalize(cand) != norm,
            )

    # 5. Keep cleaned surface form (normalized lowercase except preserving existing vocab match).
    chosen_surface = vocab_bare.get(norm, cleaned)
    return LemmaSuggestion(
        surface=cleaned,
        lemma=chosen_surface,
        language_code=code,
        source="surface",
        changed=normalize(chosen_surface) != normalize(surface),
    )
