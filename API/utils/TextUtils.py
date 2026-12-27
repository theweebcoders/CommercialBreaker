"""Shared text normalization helpers implemented with the standard library."""

from __future__ import annotations

import re
import unicodedata


# Characters that Unicode decomposition does not reduce to an ASCII base.
_LATIN_COMPATIBILITY = str.maketrans({
    "Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe",
    "Ø": "O", "ø": "o", "Ł": "L", "ł": "l",
    "Ð": "D", "ð": "d", "Þ": "Th", "þ": "th",
    "ß": "ss", "Đ": "D", "đ": "d", "Ħ": "H", "ħ": "h",
    "ı": "i", "Ŋ": "N", "ŋ": "n", "Ŧ": "T", "ŧ": "t",
})

# Show titles occasionally contain untranslated Greek or Cyrillic names.  Keep
# this intentionally explicit: a small auditable table is safer than silently
# claiming complete linguistic transliteration.
_GREEK = str.maketrans({
    "Α": "A", "Β": "B", "Γ": "G", "Δ": "D", "Ε": "E", "Ζ": "Z",
    "Η": "I", "Θ": "Th", "Ι": "I", "Κ": "K", "Λ": "L", "Μ": "M",
    "Ν": "N", "Ξ": "X", "Ο": "O", "Π": "P", "Ρ": "R", "Σ": "S",
    "Τ": "T", "Υ": "Y", "Φ": "F", "Χ": "Ch", "Ψ": "Ps", "Ω": "O",
    "α": "a", "β": "b", "γ": "g", "δ": "d", "ε": "e", "ζ": "z",
    "η": "i", "θ": "th", "ι": "i", "κ": "k", "λ": "l", "μ": "m",
    "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s",
    "ς": "s", "τ": "t", "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps",
    "ω": "o",
})

_CYRILLIC = str.maketrans({
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E",
    "Ё": "E", "Ж": "Zh", "З": "Z", "И": "I", "Й": "I", "К": "K",
    "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R",
    "С": "S", "Т": "T", "У": "U", "Ф": "F", "Х": "Kh", "Ц": "Ts",
    "Ч": "Ch", "Ш": "Sh", "Щ": "Shch", "Ъ": "", "Ы": "Y", "Ь": "",
    "Э": "E", "Ю": "Iu", "Я": "Ia",
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "iu", "я": "ia",
})

_UNICODE_TOKEN_PREFIX = "zzunicode"

_PUNCTUATION = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "–": "-", "—": "-", "―": "-", "…": "...",
})


def ascii_fold(text: str) -> str:
    """Return a deterministic ASCII approximation suitable for match keys.

    Unicode decomposition handles accents, the compatibility maps cover Latin
    letters that do not decompose, and explicit Greek/Cyrillic tables retain
    common non-Latin show titles. Unsupported characters become stable ASCII
    code-point tokens so distinct titles never collapse to an empty join key.
    """
    decomposed = unicodedata.normalize("NFKD", str(text).translate(_PUNCTUATION))
    translated_parts = []
    previous_base_was_supported = False
    for character in decomposed:
        if unicodedata.combining(character):
            # Drop accents only when the preceding base already has a known
            # ASCII representation. Marks that distinguish unsupported scripts
            # (for example Japanese dakuten) must remain part of the key.
            if not previous_base_was_supported:
                translated_parts.append(character)
            continue
        mapped = character.translate(_LATIN_COMPATIBILITY)
        mapped = mapped.translate(_GREEK)
        mapped = mapped.translate(_CYRILLIC)
        translated_parts.append(mapped)
        previous_base_was_supported = bool(mapped) and all(
            ord(mapped_character) < 128 for mapped_character in mapped
        )
    translated = "".join(translated_parts)
    # Reserve the token prefix by doubling literal occurrences first. Ordinary
    # ASCII titles remain unchanged unless they contain this improbable marker,
    # while a literal token-looking title cannot collide with encoded Unicode.
    translated = re.sub(
        _UNICODE_TOKEN_PREFIX,
        lambda match: match.group(0) * 2,
        translated,
        flags=re.IGNORECASE,
    )
    folded = []
    for character in translated:
        if ord(character) < 128:
            folded.append(character)
        else:
            folded.append(f"{_UNICODE_TOKEN_PREFIX}{ord(character):x}z")
    return "".join(folded)
