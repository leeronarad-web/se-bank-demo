PII_FIELDS = ("tax_id", "date_of_birth", "email", "phone", "address")


def _keep_last(v: str, n: int) -> str:
    chars = [c for c in v]
    alnum_idx = [i for i, c in enumerate(chars) if c.isalnum()]
    for i in alnum_idx[:-n] if n else alnum_idx:
        chars[i] = "*"
    return "".join(chars)


def mask_value(field: str, value):
    if value is None:
        return None
    v = str(value)
    if field == "tax_id":
        return _keep_last(v, 4)
    if field == "date_of_birth":
        return v[:4] + "-**-**"
    if field == "email":
        name, _, domain = v.partition("@")
        return f"{name[:1]}***@{domain}"
    if field == "phone":
        return _keep_last(v, 4)
    if field == "address":
        parts = v.split(",", 1)
        return "*** " + parts[1].strip() if len(parts) > 1 else "***"
    return "***"


def apply_masking(row: dict, unmasked: set[str] | None) -> dict:
    """Mask PII fields the caller may not see. `unmasked=None` means everything is visible."""
    out = dict(row)
    masked = []
    for f in PII_FIELDS:
        if f in out and (unmasked is not None and f not in unmasked):
            out[f] = mask_value(f, out[f])
            masked.append(f)
    out["_masked"] = masked
    return out
