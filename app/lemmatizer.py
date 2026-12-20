"""Hybrid offline + optional context-AI lemmatization for Reading word saving.

Replaces naive surface-form saving (e.g. saving ``went`` or ``kinderen``) with
conservative, evidence-backed base/citation form suggestions:

1. Curated unambiguous high-frequency irregular tables (verbs, plurals,
   comparatives) per supported study language (``nl``, ``en``, ``de``, ``fr``,
   ``es``, ``it``, ``pt``).
2. Language-specific morphological candidate generation strictly verified
   against an offline dictionary headword oracle (``headword_exists``):
   - A verified dictionary headword surface is never overridden by suffix rules.
   - Unverified suffix heuristics never fire when no dictionary pack is present.
   - Existing learner vocabulary is never used as proof of semantic equivalence.
   - Ambiguous multi-candidate dictionary hits retain the cleaned surface form
     conservatively rather than picking an arbitrary candidate.
   - Meaningful capitalization (e.g. German nouns) and accents are preserved.
3. Optional contextual AI resolver hook (``ai_resolver``) validated through the
   strict ``sanitize_lemmatize_ai_payload`` contract; invalid or failing AI
   output never overwrites a valid offline suggestion.

Never mutates ``VocabStore``, ``Progress``, ``AttemptHistory``, or sync state.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

import languages
from text_utils import entry_word, normalize, strip_tags, without_elision

_PUNCT_EDGE = ".,;:!?\"'“”‘’«»()[]{}…—–-"
_MAX_LEMMA_LEN = 80
_VOWELS = frozenset("aeiouyäöüéèêëáàâíìîïóòôúùû")


@dataclass(frozen=True)
class LemmaSuggestion:
    """Suggested base/citation form for a clicked word in Reading."""

    surface: str
    lemma: str
    language_code: str
    source: str  # irregular | dictionary | ai_context | surface
    changed: bool
    meaning_hint: str = ""
    part_of_speech: str = ""
    note: str = ""


@dataclass(frozen=True)
class DuplicateCheckResult:
    """Article-aware duplicate inspection outcome against a VocabStore.

    ``status`` values:
    - ``"none"``: no duplicate (including when existing entries only have
      conflicting explicit articles, e.g. ``de pad`` vs ``het pad``).
    - ``"exact"``: exact normalized citation-form match.
    - ``"equivalent"``: unique bare/articled match (e.g. ``fiets`` vs ``de fiets``).
    - ``"ambiguous"``: bare target matches multiple existing entries with
      different articles (e.g. both ``de pad`` and ``het pad`` exist); callers
      must not silently pick one existing entry.
    """

    status: str  # none | exact | equivalent | ambiguous
    entry: Optional[dict] = None
    candidates: tuple[dict, ...] = ()


# Curated high-frequency UNAMBIGUOUS irregular forms (past, participle,
# irregular present/plural/comparative). Homographs that collide with common
# distinct base words (e.g. en "saw"/"rose"/"lives"/"leaves", nl "reizen"/
# "wegen"/"prijzen"/"golven"/"baden"/"meer") are intentionally omitted so
# offline mode stays conservative and leaves disambiguation to context/editing.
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
        "reed": "rijden", "gereden": "rijden",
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
        # unambiguous irregular / voicing-shift plurals
        "kinderen": "kind", "steden": "stad", "leden": "lid", "schepen": "schip",
        "dagen": "dag", "glazen": "glas", "daken": "dak",
        "gaten": "gat", "paden": "pad", "eieren": "ei",
        "bladeren": "blad", "huizen": "huis", "brieven": "brief", "duiven": "duif",
        "wolven": "wolf", "dieven": "dief", "laarzen": "laars",
        "muizen": "muis", "bomen": "boom",
        "mannen": "man", "vrouwen": "vrouw", "mensen": "mens", "jongens": "jongen",
        "meisjes": "meisje",
        # irregular comparatives / superlatives
        "beter": "goed", "betere": "goed", "beste": "goed",
        "meest": "veel", "meeste": "veel",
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
        "told": "tell", "became": "become",
        "brought": "bring", "began": "begin", "begun": "begin",
        "kept": "keep", "held": "hold", "wrote": "write", "written": "write",
        "stood": "stand", "heard": "hear", "meant": "mean", "met": "meet",
        "ran": "run", "paid": "pay", "sat": "sit", "spoke": "speak", "spoken": "speak",
        "grew": "grow", "grown": "grow", "lost": "lose",
        "fell": "fall", "fallen": "fall", "sent": "send", "built": "build",
        "understood": "understand", "drew": "draw", "drawn": "draw",
        "broke": "break", "broken": "break", "spent": "spend",
        "risen": "rise", "drove": "drive", "driven": "drive",
        "bought": "buy", "wore": "wear", "worn": "wear", "chose": "choose", "chosen": "choose",
        "ate": "eat", "eaten": "eat", "drank": "drink", "drunk": "drink",
        "slept": "sleep", "taught": "teach", "caught": "catch",
        "flew": "fly", "flown": "fly", "forgot": "forget", "forgotten": "forget",
        "sang": "sing", "sung": "sing", "swam": "swim", "swum": "swim",
        "won": "win", "sold": "sell", "got": "get", "gotten": "get",
        # unambiguous irregular plurals
        "children": "child", "men": "man", "women": "woman", "people": "person",
        "mice": "mouse", "feet": "foot", "teeth": "tooth", "geese": "goose",
        "knives": "knife", "wives": "wife",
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
        "sprach": "sprechen", "sprachen": "sprechen", "gesprochen": "sprechen",
        "schrieb": "schreiben", "schrieben": "schreiben", "geschrieben": "schreiben",
        "las": "lesen", "lasen": "lesen", "gelesen": "lesen",
        "aß": "essen", "aßen": "essen", "gegessen": "essen",
        "trank": "trinken", "tranken": "trinken", "getrunken": "trinken",
        "fand": "finden", "fanden": "finden", "gefunden": "finden",
        "blieb": "bleiben", "blieben": "bleiben", "geblieben": "bleiben",
        "brachte": "bringen", "brachten": "bringen", "gebracht": "bringen",
        "dachte": "denken", "dachten": "denken", "gedacht": "denken",
        # German noun citation forms preserve noun capitalization
        "kinder": "Kind", "häuser": "Haus", "bücher": "Buch", "männer": "Mann",
        "besser": "gut", "beste": "gut", "mehr": "viel",
    },
    "fr": {
        "suis": "être", "es": "être", "est": "être", "sommes": "être", "êtes": "être", "sont": "être",
        "étais": "être", "était": "être", "étaient": "être", "été": "être",
        "ai": "avoir", "as": "avoir", "avons": "avoir", "avez": "avoir", "ont": "avoir",
        "avais": "avoir", "avait": "avoir", "avaient": "avoir", "eu": "avoir",
        "vais": "aller", "vas": "aller", "va": "aller", "allons": "aller", "allez": "aller",
        "vont": "aller", "allé": "aller", "allée": "aller", "allés": "aller", "allées": "aller",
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

# Base words that should never produce stripped candidates even if a minimal
# dictionary omits the surface headword itself.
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
        "gisteren", "vandaag", "groente", "kosten", "eten", "drinken", "slapen",
        "lopen", "fietsen", "werken", "leren", "lezen", "schrijven", "spreken",
        "praten", "wonen", "spelen", "maken", "kopen", "geven", "nemen", "zien",
        "komen", "gaan", "zijn", "hebben", "doen", "staan", "zitten", "liggen",
        "blijven", "gebeuren", "gebruiken", "geloven", "genieten", "gewoon",
        "gezellig", "gelukkig", "gezond", "geduld", "gezin", "gevoel", "geluid",
        "gevaar", "gesprek", "gebouw", "gebied", "geheim", "geheugen",
    }),
    "es": frozenset({"cuando"}),
    "pt": frozenset({"quando"}),
    "it": frozenset({"quando"}),
}


def clean_surface(word: str, language_code: str) -> str:
    """Trim edge punctuation and leading elisions (e.g. French l'homme -> homme)."""
    raw = str(word or "").strip().strip(_PUNCT_EDGE)
    if not raw:
        return ""
    lang = languages.resolve_language(language_code)
    cleaned = without_elision(raw, lang.elisions).strip(_PUNCT_EDGE)
    return cleaned or raw


def split_leading_article(word: str, language_code: str) -> tuple[str, str]:
    """Split a normalized word into ``(explicit_article_or_elision, bare_form)``.

    Preserves explicit article distinctions so ``de pad`` -> ``("de", "pad")``
    and ``het pad`` -> ``("het", "pad")`` are never conflated as duplicates,
    while bare ``pad`` -> ``("", "pad")``.
    """
    norm = normalize(word)
    if not norm:
        return "", ""
    lang = languages.resolve_language(language_code)
    articles = tuple(lang.articles or ())
    elisions = tuple(lang.elisions or ())

    parts = norm.split(" ", 1)
    if len(parts) == 2 and parts[0] in articles and parts[1].strip():
        return parts[0], parts[1].strip()

    for prefix in elisions:
        if norm.startswith(prefix) and len(norm) > len(prefix):
            bare = norm[len(prefix) :].strip()
            if bare:
                return prefix, bare
    return "", norm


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
    """Return ``[(candidate_lemma, "dict_only")]`` for Dutch."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, "dict_only"))

    if word in _BASE_STOPWORDS["nl"]:
        return out

    # 1. Past participle: ge + stem + t/d (gewerkt -> werken, gemaakt -> maken, gereisd -> reizen)
    if word.startswith("ge") and len(word) >= 6 and word[-1] in ("t", "d"):
        inner = word[2:-1]
        voiced = word[-1] == "d"
        for inf in _nl_stem_to_infinitives(inner, voiced_suffix=voiced):
            add(inf)
        # Stem already ends in t/d (gepraat -> praten, geantwoord -> antwoorden)
        for inf in _nl_stem_to_infinitives(word[2:], voiced_suffix=voiced):
            add(inf)

    # 2. Weak past tense: -ten / -den / -te / -de (fietsten -> fietsen, maakte -> maken, leefde -> leven)
    for suffix in ("ten", "den", "te", "de"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            stem = word[: -len(suffix)]
            voiced = suffix in ("den", "de")
            for inf in _nl_stem_to_infinitives(stem, voiced_suffix=voiced):
                add(inf)

    # 3. Diminutives: -etje / -tje / -pje / -je (huisje -> huis, boompje -> boom, tafeltje -> tafel)
    for dim in ("etjes", "etje", "tjes", "tje", "pjes", "pje", "jes", "je"):
        if word.endswith(dim) and len(word) - len(dim) >= 3:
            base = word[: -len(dim)]
            add(base)
            if len(base) >= 3 and base[-1] == base[-2]:
                add(base[:-1])

    # 4. Present tense 2nd/3rd person -t (werkt -> werken, maakt -> maken, fietst -> fietsen)
    if word.endswith("t") and len(word) >= 4:
        for inf in _nl_stem_to_infinitives(word[:-1]):
            add(inf)

    # 5. Plurals & inflected adjectives: -en / -s / -e
    if word.endswith("en") and len(word) >= 5:
        stem = word[:-2]
        add(stem)
        # Doubled consonant: katten -> kat, koppen -> kop
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])
        # Open-syllable vowel doubling: bomen -> boom, dagen -> dag, ramen -> raam, straten -> straat
        if len(stem) >= 3 and not _is_vowel(stem[-1]) and _is_vowel(stem[-2]) and not _is_vowel(stem[-3]):
            add(stem[:-1] + stem[-2] + stem[-1])
        if stem.endswith("v"):
            add(stem[:-1] + "f")
            if len(stem) >= 3 and _is_vowel(stem[-2]):
                add(stem[:-2] + stem[-2] + stem[-2] + "f")
        if stem.endswith("z"):
            add(stem[:-1] + "s")
            if len(stem) >= 3 and _is_vowel(stem[-2]):
                add(stem[:-2] + stem[-2] + stem[-2] + "s")

    if word.endswith("s") and len(word) >= 4 and not word.endswith(("is", "us", "ss")):
        add(word[:-1])

    if word.endswith("e") and len(word) >= 4:
        stem = word[:-1]
        add(stem)
        if len(stem) >= 3 and not _is_vowel(stem[-1]) and _is_vowel(stem[-2]) and not _is_vowel(stem[-3]):
            add(stem[:-1] + stem[-2] + stem[-1])
        if len(stem) >= 3 and stem[-1] == stem[-2]:
            add(stem[:-1])

    return out


def _en_candidates(word: str) -> list[tuple[str, str]]:
    """Return ``[(candidate_lemma, "dict_only")]`` for English."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, "dict_only"))

    if word in _BASE_STOPWORDS["en"]:
        return out

    # -ies -> -y (studies -> study, cities -> city) OR -ie (movies -> movie)
    if word.endswith("ies") and len(word) >= 5:
        add(word[:-3] + "y")
        add(word[:-1])

    # -ied -> -y (studied -> study) OR -ie (untied -> untie)
    if word.endswith("ied") and len(word) >= 5:
        add(word[:-3] + "y")
        add(word[:-1])

    # -ier / -iest -> -y (happier/happiest -> happy)
    if word.endswith("iest") and len(word) >= 6:
        add(word[:-4] + "y")
    if word.endswith("ier") and len(word) >= 5:
        add(word[:-3] + "y")

    # -ing (running -> run, making -> make, studying -> study, calling -> call)
    if word.endswith("ing") and len(word) >= 5:
        stem = word[:-3]
        if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
            add(stem[:-1])
        add(stem)
        add(stem + "e")

    # -ed (stopped -> stop, liked -> like, worked -> work, called -> call)
    if word.endswith("ed") and len(word) >= 4:
        stem = word[:-2]
        if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
            add(stem[:-1])
        add(stem)
        add(stem + "e")

    # -es / -s (watches -> watch, boxes -> box, aches -> ache, axes -> axe/axis, books -> book)
    if word.endswith(("ches", "shes", "xes", "zes", "sses")) and len(word) >= 4:
        add(word[:-2])
        add(word[:-1])
        if word.endswith("xes") and len(word) >= 4:
            add(word[:-2] + "is")
    elif word.endswith("es") and len(word) >= 4:
        add(word[:-2])
        add(word[:-1])
        if word.endswith("ses") and len(word) >= 5:
            add(word[:-2] + "is")
    elif word.endswith("s") and len(word) >= 4 and not word.endswith(("ss", "us", "is")):
        add(word[:-1])

    # -er / -est
    for suf in ("est", "er"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            stem = word[: -len(suf)]
            if len(stem) >= 3 and stem[-1] == stem[-2] and not _is_vowel(stem[-1]):
                add(stem[:-1])
            add(stem)
            add(stem + "e")

    return out


def _de_candidates(word: str, *, capitalized: bool = False) -> list[tuple[str, str]]:
    """Return ``[(candidate_lemma, "dict_only")]`` for German.

    Preserves German noun capitalization when ``capitalized=True`` and never
    treats capitalized German nouns (e.g. ``Gebiet``) as ``ge-...-t`` verbs.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str, *, cap: bool = False):
        c = normalize(cand)
        if len(c) < 2 or c == word:
            return
        display = (c[0].upper() + c[1:]) if cap else c
        key = display.lower()
        if key in seen:
            return
        seen.add(key)
        out.append((display, "dict_only"))

    if capitalized:
        # Noun plural / case endings only; keep German noun capitalization.
        for suf in ("ern", "en", "er", "es", "e", "n", "s"):
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                add(word[: -len(suf)], cap=True)
        return out

    # Lowercase German verbs / participles / adjectives
    if word.startswith("ge") and word.endswith("t") and len(word) >= 6:
        inner = word[2:-1]
        if len(inner) >= 3:
            add(inner + "en")
            if inner.endswith("e") and len(inner) >= 4:
                add(inner[:-1] + "en")
    for suf in ("test", "ten", "tet", "te"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "en")
    for suf in ("st", "t"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "en")
    for suf in ("ern", "en", "er", "es", "e", "n", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)])
    return out


def _fr_candidates(word: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, "dict_only"))

    if word.endswith("aux") and len(word) >= 5:
        add(word[:-3] + "al")
    for suf in ("aient", "ions", "iez", "ais", "ait", "ons", "ez", "ent", "ées", "ée", "és", "é"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)] + "er")
    for suf in ("es", "s", "x", "e"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            add(word[: -len(suf)])
    return out


def _es_it_pt_candidates(word: str, code: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(cand: str):
        c = normalize(cand)
        if len(c) < 2 or c == word or c in seen:
            return
        seen.add(c)
        out.append((c, "dict_only"))

    if word in _BASE_STOPWORDS.get(code, ()):
        return out

    if code in ("es", "pt"):
        # Require stem >= 3 so function words like "cuando"/"quando" never generate "cuar"/"quar".
        if word.endswith("ando") and len(word) - 4 >= 3:
            add(word[:-4] + "ar")
        if word.endswith("iendo") and len(word) - 5 >= 3:
            add(word[:-5] + "er")
            add(word[:-5] + "ir")
        if word.endswith("endo") and code == "pt" and len(word) - 4 >= 3:
            add(word[:-4] + "er")
        if word.endswith("indo") and code == "pt" and len(word) - 4 >= 3:
            add(word[:-4] + "ir")
        if word.endswith(("ados", "adas", "ado", "ada")) and len(word) >= 6:
            stem = re.sub(r"ad[oa]s?$", "", word)
            if len(stem) >= 3:
                add(stem + "ar")
        if word.endswith("ces") and len(word) >= 5:
            add(word[:-3] + "z")
        for suf in ("es", "s"):
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                add(word[: -len(suf)])
    elif code == "it":
        if word.endswith("ando") and len(word) - 4 >= 3:
            add(word[:-4] + "are")
        if word.endswith("endo") and len(word) - 4 >= 3:
            add(word[:-4] + "ere")
            add(word[:-4] + "ire")
        for suf in ("ato", "ata", "ati", "ate"):
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                add(word[: -len(suf)] + "are")
        if word.endswith(("i", "e")) and len(word) >= 4:
            add(word[:-1] + "o")
            add(word[:-1] + "a")
    return out


def generate_lemma_candidates(word: str, language_code: str) -> list[tuple[str, str]]:
    """Generate ordered ``(candidate_lemma, "dict_only")`` pairs for ``word``."""
    code = str(language_code or "").strip().lower()
    cleaned = clean_surface(word, code)
    norm = normalize(cleaned)
    if len(norm) < 2:
        return []
    if code == "nl":
        return _nl_candidates(norm)
    if code == "en":
        return _en_candidates(norm)
    if code == "de":
        capitalized = bool(cleaned and cleaned[0].isupper())
        return _de_candidates(norm, capitalized=capitalized)
    if code == "fr":
        return _fr_candidates(norm)
    if code in ("es", "it", "pt"):
        return _es_it_pt_candidates(norm, code)
    return []


def lemma_lookup_keys(word: str, language_code: str) -> list[str]:
    """Ordered candidate headwords to assist dictionary lookup (irregular-first)."""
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
    for cand, _conf in generate_lemma_candidates(cleaned, code):
        add(cand)
    add(norm)
    return keys


def inspect_existing_vocab_entry(
    store, word: str, language_code: str
) -> DuplicateCheckResult:
    """Article-aware duplicate check against ``store``.

    Rules:
    - Exact normalized citation-form match -> ``"exact"``.
    - Explicit conflicting articles (e.g. ``de pad`` vs ``het pad``,
      ``der Band`` vs ``die Band`` vs ``das Band``, ``le tour`` vs ``la tour``)
      are distinct lexical senses -> NOT treated as duplicates.
    - One bare form + one articled form with the same bare word (e.g.
      ``fiets`` vs ``de fiets``) -> ``"equivalent"`` when unique.
    - A bare target matching multiple existing entries with different articles
      (e.g. both ``de pad`` and ``het pad`` exist and target is bare ``pad``) ->
      ``"ambiguous"`` with ``entry=None`` so callers never pick the wrong sense.
    """
    if store is None or not word:
        return DuplicateCheckResult("none")
    target_norm = normalize(word)
    target_art, target_bare = split_leading_article(word, language_code)
    if not target_bare:
        return DuplicateCheckResult("none")

    exact_match: Optional[dict] = None
    compatible: list[dict] = []

    for entry in store.all():
        existing_text = strip_tags(entry_word(entry))
        existing_norm = normalize(existing_text)
        if not existing_norm:
            continue
        if existing_norm == target_norm:
            exact_match = entry
            break
        existing_art, existing_bare = split_leading_article(existing_text, language_code)
        if existing_bare != target_bare:
            continue
        if target_art:
            # Target carries an explicit article: reject only when an existing
            # entry is bare or has the same explicit article; conflicting
            # explicit articles (de pad vs het pad) are distinct senses.
            if not existing_art or existing_art == target_art:
                compatible.append(entry)
        else:
            # Bare target: collect all same-bare entries so ambiguity is visible.
            compatible.append(entry)

    if exact_match is not None:
        return DuplicateCheckResult("exact", entry=exact_match, candidates=(exact_match,))
    if not compatible:
        return DuplicateCheckResult("none")
    if len(compatible) == 1:
        return DuplicateCheckResult("equivalent", entry=compatible[0], candidates=(compatible[0],))
    return DuplicateCheckResult("ambiguous", entry=None, candidates=tuple(compatible))


def find_existing_vocab_entry(store, word: str, language_code: str) -> Optional[dict]:
    """Find a unique existing VocabStore entry matching ``word`` with article safety.

    Returns ``None`` when no match exists, when existing entries have
    conflicting explicit articles (e.g. ``de pad`` vs ``het pad``), or when a
    bare lookup is ambiguous across multiple existing articled senses.
    """
    return inspect_existing_vocab_entry(store, word, language_code).entry


def _sanitize_ai_suggestion(
    payload: object,
    *,
    surface: str,
    language_code: str,
) -> Optional[LemmaSuggestion]:
    """Validate optional contextual AI lemma output before trusting it.

    Delegates to ``ai.base.sanitize_lemmatize_ai_payload`` so malformed
    non-string lemmas or corrupted metadata are strictly rejected instead of
    silently mixing a fallback word with invalid AI meaning/notes.
    """
    from ai.base import AIError, sanitize_lemmatize_ai_payload

    try:
        validated = sanitize_lemmatize_ai_payload(payload)
    except AIError:
        return None
    changed = normalize(validated.lemma) != normalize(surface)
    return LemmaSuggestion(
        surface=surface,
        lemma=validated.lemma,
        language_code=language_code,
        source="ai_context",
        changed=changed,
        meaning_hint=validated.meaning,
        part_of_speech=validated.part_of_speech,
        note=validated.note,
    )


def resolve_lemma(
    surface: str,
    language_code: str,
    *,
    sentence: str = "",
    native_code: str = "vi",
    headword_exists: Optional[Callable[[str, str], bool]] = None,
    existing_words: Optional[Iterable[str]] = None,  # Deprecated/ignored for semantic safety
    ai_resolver: Optional[Callable[[str, str, str, str], Optional[dict]]] = None,
) -> LemmaSuggestion:
    """Resolve a clicked surface word to its conservative base/citation form.

    Resolution order:
    1. Optional contextual ``ai_resolver(surface, sentence, language_code, native_code)``
       (validated strictly; malformed output or errors fall back safely offline).
    2. Curated unambiguous irregular table for ``language_code``.
    3. Offline dictionary headword check: if the surface itself is a valid
       dictionary headword, retain it unchanged (never overridden by suffix rules).
    4. Dictionary-verified morphological candidates: only adopt a candidate when
       the dictionary oracle confirms a **unique** candidate headword. Multiple
       plausible dictionary hits are ambiguous and retain the surface form.
    5. Cleaned surface form (unchanged, preserving meaningful capitalization
       and accents).

    ``existing_words`` is accepted only for backward call-signature
    compatibility; existing learner vocabulary is never treated as proof of
    semantic equivalence.
    """
    _ = existing_words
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

    # 1. Optional contextual AI resolver (strict validation; safe offline fallback).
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

    # 2. Curated unambiguous irregular table.
    irreg = _IRREGULARS.get(code, {}).get(norm)
    if irreg:
        return LemmaSuggestion(
            surface=cleaned,
            lemma=irreg,
            language_code=code,
            source="irregular",
            changed=normalize(irreg) != norm,
        )

    # 3. Offline dictionary oracle setup.
    oracle = headword_exists
    if oracle is None:
        try:
            import dictionary

            oracle = dictionary.has_headword
        except Exception:
            oracle = None

    def _in_dict(word_cand: str) -> bool:
        if not callable(oracle) or not word_cand:
            return False
        try:
            if oracle(word_cand, code):
                return True
            lowered = normalize(word_cand)
            if lowered and lowered != word_cand:
                return bool(oracle(lowered, code))
            return False
        except Exception:
            return False

    # Never let morphological suffix heuristics override a valid dictionary headword.
    if _in_dict(cleaned):
        return LemmaSuggestion(
            surface=cleaned,
            lemma=cleaned,
            language_code=code,
            source="surface",
            changed=False,
        )

    # 4. Morphological candidates strictly verified against the dictionary oracle.
    # Only accept when the dictionary confirms a SINGLE unique candidate;
    # multiple plausible hits are ambiguous and retain the surface form.
    candidates = generate_lemma_candidates(cleaned, code)
    if candidates and callable(oracle):
        verified: list[str] = []
        verified_norms: set[str] = set()
        for cand, _conf in candidates:
            cn = normalize(cand)
            if not cn or cn == norm or cn in verified_norms:
                continue
            if _in_dict(cand):
                verified.append(cand)
                verified_norms.add(cn)
                if len(verified) > 1:
                    break
        if len(verified) == 1:
            chosen = verified[0]
            return LemmaSuggestion(
                surface=cleaned,
                lemma=chosen,
                language_code=code,
                source="dictionary",
                changed=normalize(chosen) != norm,
            )

    # 5. Conservative default: retain cleaned surface form (preserving capitalization & accents).
    return LemmaSuggestion(
        surface=cleaned,
        lemma=cleaned,
        language_code=code,
        source="surface",
        changed=False,
    )
