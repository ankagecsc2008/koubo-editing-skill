#!/usr/bin/env python3
"""Read-only checks for frame-based cuts and paired bilingual captions."""
import argparse
import json
from fractions import Fraction
from pathlib import Path


def validate(plan):
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def integer(value):
        return isinstance(value, int) and not isinstance(value, bool)

    try:
        fps = Fraction(str(plan.get("fps", "0")))
        require(fps > 0, "fps must be positive")
    except (ValueError, ZeroDivisionError):
        errors.append("fps must be a number or fraction such as 30000/1001")
        fps = Fraction(0)
    total = plan.get("frames")
    require(integer(total) and total > 0, "frames must be a positive integer")
    if not integer(total) or total <= 0:
        return errors
    segments = plan.get("segments", [])
    require(bool(segments), "segments must not be empty")
    cursor = 0
    for i, segment in enumerate(segments):
        source, count = segment.get("sourceStartFrame"), segment.get("frames")
        require(integer(source) and source >= 0, f"segment {i}: invalid sourceStartFrame")
        if not integer(count) or count <= 0:
            errors.append(f"segment {i}: frames must be positive")
            continue
        require(segment.get("outputStartFrame") == cursor, f"segment {i}: gap/overlap in output")
        cursor += count
        require(segment.get("outputEndFrame") == cursor, f"segment {i}: outputEndFrame mismatch")
        for key, expected in (("outputStart", cursor - count), ("outputEnd", cursor)):
            if key in segment and fps > 0:
                try:
                    require(abs(float(segment[key]) - float(Fraction(expected) / fps)) < 1e-5,
                            f"segment {i}: stale {key} seconds")
                except (TypeError, ValueError):
                    errors.append(f"segment {i}: invalid {key}")
    require(cursor == total, "segment frame sum does not match frames")
    languages = plan.get("captionLanguages", ["zh", "en"])
    require(languages in (["zh"], ["zh", "en"]), "captionLanguages must be ['zh'] or ['zh', 'en']")
    bilingual = languages != ["zh"]
    captions = plan.get("captions", [])
    require(bool(captions), "captions must not be empty")
    last_end = 0
    for i, cue in enumerate(captions):
        start, end = cue.get("startFrame"), cue.get("endFrame")
        if not (integer(start) and integer(end) and 0 <= start < end <= total):
            errors.append(f"caption {i}: invalid frame range")
        else:
            require(start >= last_end, f"caption {i}: overlaps previous caption")
            last_end = end
        blocks = cue.get("blocks", [])
        require(bool(blocks), f"caption {i}: requires paired bilingual blocks")
        parts = []
        for j, block in enumerate(blocks):
            zh, en, keyword = block.get("zh"), block.get("en"), block.get("highlight", "")
            require(isinstance(zh, str) and bool(zh.strip()), f"caption {i}/{j}: missing Chinese")
            if bilingual:
                require(isinstance(en, str) and bool(en.strip()), f"caption {i}/{j}: missing paired English")
            if isinstance(zh, str):
                parts.append(zh)
                require(isinstance(keyword, str) and (not keyword or keyword in zh),
                        f"caption {i}/{j}: keyword is not fully inside its block")
        require(isinstance(cue.get("zh"), str) and ''.join(parts) == cue.get("zh"),
                f"caption {i}: blocks change or omit the source Chinese")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        if not isinstance(plan, dict):
            raise ValueError("plan root must be an object")
        errors = validate(plan)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        errors = [str(exc)]
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
