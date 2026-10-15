import hashlib
import json


LIST_IDENTITY_FIELDS = (
    "name",
    "active_substance",
    "product_type",
    "purpose",
    "validity",
)


def normalize_list_value(value) -> str:
    return " ".join(str(value or "").split()).casefold()


def list_identity(record: dict) -> tuple:
    return tuple(normalize_list_value(record.get(field)) for field in LIST_IDENTITY_FIELDS)


def make_list_variant_key(record: dict, occurrence_index: int) -> str:
    payload = json.dumps(list_identity(record), ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"list:{digest}:{occurrence_index}"
