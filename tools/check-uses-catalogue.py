#!/usr/bin/env python3
"""Check that content/uses/<lang>.json has exactly the shape of en.json.

    tools/check-uses-catalogue.py da     exit 1 and list every difference

Same keys, same list lengths, the untranslatable fields (slug, ct, shot,
related, slugs) and every number or flag identical, {pro} kept wherever English
has it, and no string left in English by accident where the English is longer
than a few words.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent / "content" / "uses"
FIXED = {"slug", "ct", "shot", "related", "slugs"}


def walk(en, xx, path, errors):
    if isinstance(en, dict):
        if not isinstance(xx, dict):
            errors.append(f"{path}: expected an object")
            return
        if set(en) != set(xx):
            errors.append(f"{path}: keys differ: missing {sorted(set(en) - set(xx))}, extra {sorted(set(xx) - set(en))}")
        for k in en:
            if k in xx and k != "@meta":
                if k in FIXED:
                    if en[k] != xx[k]:
                        errors.append(f"{path}.{k}: must stay {en[k]!r}")
                else:
                    walk(en[k], xx[k], f"{path}.{k}", errors)
    elif isinstance(en, list):
        if not isinstance(xx, list) or len(en) != len(xx):
            errors.append(f"{path}: expected a list of {len(en)}")
            return
        for i, (a, b) in enumerate(zip(en, xx)):
            walk(a, b, f"{path}[{i}]", errors)
    elif isinstance(en, str):
        if not isinstance(xx, str) or not xx.strip():
            errors.append(f"{path}: empty")
        elif ("{pro}" in en) != ("{pro}" in xx):
            errors.append(f"{path}: {{pro}} placeholder must be kept")
        elif en == xx and len(en.split()) > 3:
            errors.append(f"{path}: still in English")
    elif en != xx:  # numbers and flags (template column widths, boxes, row counts) are layout
        errors.append(f"{path}: must stay {en!r}")


def main():
    lang = sys.argv[1]
    en = json.loads((ROOT / "en.json").read_text())
    xx = json.loads((ROOT / f"{lang}.json").read_text())
    errors = []
    walk(en, xx, lang, errors)
    for e in errors:
        print(e)
    print(f"{lang}: {'OK' if not errors else f'{len(errors)} problems'}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
