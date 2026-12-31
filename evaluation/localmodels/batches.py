"""Cut parsed page text into the fixed batches the models are timed on."""

from typing import Any

CHUNK_CHARACTERS = 1500  # about 400 tokens, so every model sees the whole chunk
DOCUMENT_BATCHES, BATCH_SIZE, CANDIDATES = 16, 8, 30
QUERIES = [
    "What caused the reactor trip?",
    "Which violations were identified during the inspection?",
    "How was the emergency diesel generator failure corrected?",
    "What did the NRC require for cyber security plans?",
    "Which license amendment changed the technical specifications?",
    "Was the auxiliary feedwater pump operable?",
    "What is the safety significance of the finding?",
    "Which regulation covers reporting of licensee events?",
    "What corrective actions did the licensee take after the leak?",
    "Who approved the relief request for the pressure vessel?",
]


def build(pages: list[str]) -> dict[str, list[Any]]:
    chunks = [
        page[start : start + CHUNK_CHARACTERS]
        for page in pages
        for start in range(0, len(page), CHUNK_CHARACTERS)
    ]
    wanted = DOCUMENT_BATCHES * BATCH_SIZE
    if len(chunks) < wanted:
        raise ValueError(f"not enough text: {len(chunks)} chunks, {wanted} needed")
    step = len(chunks) // wanted
    picked = chunks[::step][:wanted]  # spread over all the documents
    return {
        "documents": [picked[i : i + BATCH_SIZE] for i in range(0, wanted, BATCH_SIZE)],
        "query": [[query] for query in QUERIES],
        "rerank": [
            {"query": query, "documents": [picked[(n * 7 + i) % wanted] for i in range(CANDIDATES)]}
            for n, query in enumerate(QUERIES)
        ],
    }
