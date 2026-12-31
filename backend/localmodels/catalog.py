"""The local models under test: repository and what each one does."""

MODELS = {
    "granite-small": ("ibm-granite/granite-embedding-small-english-r2", "embed"),
    "qwen3-embed": ("Qwen/Qwen3-Embedding-0.6B", "embed"),
    "nemotron-embed": ("nvidia/Nemotron-3-Embed-1B-BF16", "embed"),
    "fermi-512": ("atomic-canyon/fermi-512", "sparse"),
    "ettin-150m": ("cross-encoder/ettin-reranker-150m-v1", "rerank"),
    "ettin-400m": ("cross-encoder/ettin-reranker-400m-v1", "rerank"),
    "qwen3-rerank": ("Qwen/Qwen3-Reranker-0.6B", "rerank"),
}
