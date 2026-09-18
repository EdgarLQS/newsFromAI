from __future__ import annotations

import re
import string
from hashlib import blake2b

_CHINESE_PUNCT = "，。！？；：“”‘’（）【】《》、"
# Unicode hyphen variants (U+2010..U+2015) often replace ASCII "-" in
# distributed titles; mapping them to "-" keeps cross-source dedup stable.
_UNICODE_HYPHENS = "‐‑‒–—―"


def normalize_title(title: str) -> str:
    text = title.lower().strip()
    text = text.translate(str.maketrans(_UNICODE_HYPHENS, "-" * len(_UNICODE_HYPHENS)))
    text = re.sub(r"\bgpt[\s-]?(\d+)\b", r"gpt\1", text, flags=re.IGNORECASE)
    text = text.translate(str.maketrans("", "", string.punctuation + _CHINESE_PUNCT))
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def simhash(normalized_text: str) -> int:
    if not normalized_text:
        return 0
    weights = [0] * 64
    tokens = normalized_text.split() or list(normalized_text)
    for token in tokens:
        value = int.from_bytes(blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")
        for bit in range(64):
            weights[bit] += 1 if value & (1 << bit) else -1
    result = 0
    for bit, weight in enumerate(weights):
        if weight > 0:
            result |= 1 << bit
    return result


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()
