
from src.docling_loader import DoclingLoader
from src.embedding import EmbeddingPipeline


chunks = DoclingLoader().load_and_chunk_documents("data")
#print(f"Created {len(chunks)} chunks")
#print(chunks)
embedding_pipeline = EmbeddingPipeline()
try:
    document_ids = embedding_pipeline.index_documents(document=chunks)
finally:
    embedding_pipeline.close()

print(f"Created {len(chunks)} chunks")
print(f"Stored {len(document_ids)} documents in the Qdrant collection")
print(chunks)