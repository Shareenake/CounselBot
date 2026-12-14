from pathlib import Path


EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION_NAME = "counsel_hybrid"
QDRANT_PATH = Path(__file__).resolve().parents[1] / "data/qdrant_storage"