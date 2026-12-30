from app.knowledge_base.loader import load_text_file
from app.knowledge_base.chunker import chunk_text
from app.knowledge_base.vector_store import VectorStore


def ingest_document(file_path: str):
    print(f"Loading document: {file_path}")

    text = load_text_file(file_path)

    print("Splitting document into chunks...")

    chunks = chunk_text(text)

    print(f"Generated {len(chunks)} chunks")

    print("Storing embeddings in vector database...")

    vector_store = VectorStore()

    vector_store.add_documents(chunks)

    print("Document ingestion completed successfully!")


if __name__ == "__main__":
    ingest_document("app/knowledge_base/sample.txt")