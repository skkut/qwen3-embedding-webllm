#!/usr/bin/env python3
"""Measure worst-case tokens-per-char of a HF tokenizer (tokenizer.json).

Feeds the app-side defensive truncation cap: the app must never pass an
input longer than the model's context window, but it has no tokenizer
access (web-llm 0.2.84 exposes none) — so it truncates by CHARACTERS using
a per-model, per-script ratio. This script measures the real ratio on
realistic + adversarial text so the app constant is evidence-based.

Usage (WSL): python measure-tokenizer-density.py <tokenizer.json>
Prints per-category tokens/char; the LAST line is the global max ratio
(JSON: {"max_tokens_per_char": X, "per_category": {...}}).
"""
import json
import sys

from tokenizers import Tokenizer


def main() -> int:
    tok = Tokenizer.from_file(sys.argv[1])

    corpus = {
        # Realistic Japanese — the user's image metadata is CJK-heavy.
        "ja_realistic": (
            "猫が窓辺の日なたで眠っている。庭には満開の桜、ピンクの花びらが風に舞っている。"
            "夕暮れの東京タワー、夜景がきらめく。富士山を背景にした紅葉の山道、"
            "日本の秋の風景。女の子が浴衣を着て祭りで金魚すくいをしている。"
        ) * 4,
        # Kanji-dense text (news-style), full-width punctuation.
        "ja_kanji_dense": (
            "経済産業省は令和七年六月、半導体産業振興策を閣議決定した。"
            "円相場は一ドル百四十円台前半で推移し、輸出企業の業績を押し上げている。"
        ) * 6,
        # Kana-only (hiragana strings are notoriously dense in BPE).
        "ja_kana_only": (
            "すもももももももものうち、わたしはねこがすきです、"
            "あさごはんはおもちとにんじんのいためもの、"
        ) * 8,
        # Emoji + symbols (byte-level BPE: emoji are multi-byte → many tokens).
        "emoji": "🎨🖼️📷✨🌸🌊🏔️🎐🎇🦊🐈⬛🪷🔮⚡🧶🫧🍡🎌🗻" * 5,
        # English realistic.
        "en_realistic": (
            "A lone hiker standing on a mountain ridge at sunrise, golden light "
            "spilling over the valley below. Detailed matte painting, cinematic "
            "composition, soft volumetric fog, ultra detailed."
        ) * 3,
        # Adversarial: repeated single chars / symbols (dense in any BPE).
        "adversarial": ("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" * 3 + "!!!!" * 8 + "～～" * 10),
        # Rare/edge codepoints: CJK ext-B, combining marks, math symbols.
        "nasty_chars": (
            "𠮷𩸽𠃊𡈽𪚲𠀋𤴓"          # CJK ext-B (4-byte codepoints)
            + "àéöñ"  # combining diacritics
            + "∑∏√∈ℵ𝔽𝕏"                # math alphanumeric
            + "㍿㈱㊤㋿"                # CJK compatibility
        ),
    }

    ratios = {}
    for name, sample in corpus.items():
        ids = tok.encode(sample).ids
        ratios[name] = len(ids) / len(sample)
    worst = max(ratios.values())
    worst_cat = max(ratios, key=ratios.get)
    print(json.dumps(
        {"max_tokens_per_char": worst, "worst_category": worst_cat,
         "per_category": {k: round(v, 3) for k, v in ratios.items()}},
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
