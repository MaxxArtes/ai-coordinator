"""Provider token accounting for final response usage snapshots, without API calls."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Usage:
    input_total: int | None
    output: int | None
    cache_read: int | None
    cache_write: int | None
    reasoning: int | None

    @property
    def total(self):
        if self.input_total is None or self.output is None:
            return None
        return self.input_total + self.output


def count(record, field):
    value = record.get(field)
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"Invalid token count: {field}")
    return value


def normalize(provider, record):
    if provider not in ("anthropic-messages", "openai-responses"):
        raise ValueError("Unknown wire contract")
    if record is None:
        return Usage(None, None, None, None, None)

    reported_input = count(record, "input_tokens")
    output = count(record, "output_tokens")
    if provider == "anthropic-messages":
        read = count(record, "cache_read_input_tokens")
        write = count(record, "cache_creation_input_tokens")
        parts = (reported_input, read, write)
        total_input = sum(parts) if all(value is not None for value in parts) else None
        return Usage(total_input, output, read, write, None)

    input_details = record.get("input_tokens_details") or {}
    output_details = record.get("output_tokens_details") or {}
    read = count(input_details, "cached_tokens")
    write = count(input_details, "cache_write_tokens")
    reasoning = count(output_details, "reasoning_tokens")
    if reported_input is not None and any(
            value is not None and value > reported_input for value in (read, write)):
        raise ValueError("Cache count exceeds input total")
    if output is not None and reasoning is not None and reasoning > output:
        raise ValueError("Reasoning exceeds output total")
    claimed = count(record, "total_tokens")
    result = Usage(reported_input, output, read, write, reasoning)
    if claimed is not None and result.total is not None and claimed != result.total:
        raise ValueError("Provider total contradicts component counts")
    return result


def summarize(rows, *, expected):
    """The planned request inventory is independent of completed provider receipts."""
    unique = {}
    for row in rows:
        key = tuple(row[field] for field in ("campaign", "provider", "model", "response_id"))
        if key not in expected:
            raise ValueError("Unexpected receipt identity")
        usage = normalize(row["provider"], row.get("usage"))
        if key in unique and unique[key] != usage:
            raise ValueError("Conflicting final receipt")
        unique[key] = usage
    known = [value.total for value in unique.values() if value.total is not None]
    return dict(expected=len(expected), received=len(unique), totals_known=len(known),
                observed_subtotal=sum(known) if known else None,
                campaign_total=sum(known) if known and len(known) == len(expected) else None,
                receipts=[dict(identity=key, **asdict(usage), total=usage.total)
                          for key, usage in sorted(unique.items())])
