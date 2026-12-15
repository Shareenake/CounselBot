from collections.abc import Sequence

from qdrant_client.models import FieldCondition, Filter, MatchAny

from configs.configurations import ROLE_COLLECTIONS


def access_filter_for(
    role: str,
    matters: Sequence[str],
) -> Filter:
    allowed_collections = ROLE_COLLECTIONS.get(role)
    if allowed_collections is None:
        raise ValueError(f"Unknown role: {role}")

    conditions = [
        FieldCondition(
            key="metadata.collection",
            match=MatchAny(any=list(allowed_collections)),
        ),
        FieldCondition(
            key="metadata.access_roles",
            match=MatchAny(any=[role]),
        ),
    ]
    if "*" not in matters:
        conditions.append(
            FieldCondition(
                key="metadata.matter_id",
                match=MatchAny(any=["NONE", *matters]),
            )
        )
    return Filter(must=conditions)
