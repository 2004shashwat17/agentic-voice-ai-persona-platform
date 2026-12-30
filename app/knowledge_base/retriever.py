from app.knowledge_base.vector_store import VectorStore


def retrieve_knowledge(query: str, top_k: int = 3) -> list[str]:
    vector_store = VectorStore()

    results = vector_store.search(
        query=query,
        top_k=top_k
    )

    return results


if __name__ == "__main__":
    query = "How does DropProof charge customers?"

    results = retrieve_knowledge(query)

    print("\nRelevant Knowledge:\n")

    for index, result in enumerate(results, start=1):
        print(f"{index}. {result}\n")