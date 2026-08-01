def format_digest(important_items, urgent_recap) -> tuple[str, str]:
    if not important_items and not urgent_recap:
        inline = "No important mail or urgent items today — nothing to review."
        full = "Nothing was flagged today. This digest is just confirming the check ran."
        return inline, full

    important_count = len(important_items)
    urgent_count = len(urgent_recap)
    inline_parts = []
    if important_count:
        noun = "item" if important_count == 1 else "items"
        inline_parts.append(f"{important_count} important mail {noun}")
    if urgent_count:
        noun = "item" if urgent_count == 1 else "items"
        inline_parts.append(f"{urgent_count} urgent {noun} today")
    inline = "Patrice's daily digest: " + " and ".join(inline_parts) + ". See attached for details."

    full_lines = ["Patrice's daily digest.", ""]

    if urgent_recap:
        full_lines.append("Urgent items flagged today:")
        for item in urgent_recap:
            full_lines.append(
                f"- {item['subject']}, from {item['sender']} "
                f"({item['category'].replace('_', ' ')}). {item['reasoning']}"
            )
        full_lines.append("")

    if important_items:
        full_lines.append("Important mail received:")
        for item in important_items:
            full_lines.append(
                f"- {item['subject']}, from {item['sender']}. {item['excerpt']}"
            )

    full = "\n".join(full_lines)
    return inline, full
