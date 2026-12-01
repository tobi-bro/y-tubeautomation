"""Metadata generation for Shorts: titles, descriptions, hashtags."""

from typing import List


class MetadataGenerator:
    """Generates YouTube Shorts metadata for each clip part."""

    def __init__(self, default_hashtags: str = "") -> None:
        self.default_hashtags = default_hashtags

    def generate_title(self, source_title: str, part_number: int, total_parts: int) -> str:
        base = source_title.strip() or "Video"
        return f"{base} — Part {part_number} of {total_parts} (#Shorts)"

    def generate_description(
        self,
        source_title: str,
        part_number: int,
        total_parts: int,
        start_time: int,
        end_time: int,
    ) -> str:
        minutes_start, seconds_start = divmod(int(start_time), 60)
        minutes_end, seconds_end = divmod(int(end_time), 60)
        return (
            f"{source_title} — Part {part_number} of {total_parts}\n"
            f"\n"
            f"Clip {part_number} of {total_parts} from the full video \"{source_title}\".\n"
            f"Segment: {minutes_start:02d}:{seconds_start:02d} – {minutes_end:02d}:{seconds_end:02d}\n"
            f"\n"
            f"Generated automatically with TOBI SHORTS STUDIO.\n"
            f"Long Videos. Endless Shorts. Fully Automated."
        )

    def generate_hashtags(self, part_number: int, extra: List[str] | None = None) -> str:
        tags = [tag.strip() for tag in self.default_hashtags.split(",") if tag.strip()]
        tags.append(f"#part{part_number}")
        tags.append("#shorts")
        if extra:
            tags.extend([t.strip() for t in extra if t.strip()])
        # de-duplicate while preserving order
        seen = set()
        unique = []
        for tag in tags:
            if tag not in seen:
                seen.add(tag)
                unique.append(tag)
        return " ".join(unique)
