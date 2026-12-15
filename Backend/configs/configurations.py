from pathlib import Path


EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION_NAME = "counselbot_docling"
QDRANT_PATH = Path(__file__).resolve().parents[1] / "data/qdrant_storage"

ROLE_COLLECTIONS = {
    "corporate_counsel": ("contracts", "ip", "general"),
    "litigation_counsel": ("litigation", "ip", "general"),
    "compliance_officer": ("compliance", "general"),
    "paralegal": ("contracts", "general"),
    "general_counsel": ("contracts", "ip", "general", "litigation", "compliance"),
}
DOCUMENT_COLLECTIONS = frozenset(
    collection
    for collections in ROLE_COLLECTIONS.values()
    for collection in collections
)
DEFAULT_DOCUMENT_ACCESS_MAP = {
    "Anti_Bribery_and_Corruption_Policy.pdf": {
        "collection": "compliance",
        "access_roles": ["compliance_officer", "general_counsel"],
        "matter_id": "NONE",
    },
    "Data_Protection_DPDP_Compliance_Guide.pdf": {
        "collection": "compliance",
        "access_roles": ["compliance_officer", "general_counsel"],
        "matter_id": "NONE",
    },
    "Insider_Trading_Code.pdf": {
        "collection": "compliance",
        "access_roles": ["compliance_officer", "general_counsel"],
        "matter_id": "NONE",
    },
    "Project_Harbor_Investigation_Interim_Report.pdf": {
        "collection": "compliance",
        "access_roles": ["compliance_officer", "general_counsel"],
        "matter_id": "MTR-023",
    },
}