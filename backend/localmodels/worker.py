"""Load one model (LOCAL_MODEL) on the GPU and time it on batches.

Uses the parser workers' protocol: each "page" is one batch from the JSON file
named by the job.
"""

import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "parsers"))
from catalog import MODELS as CATALOG  # noqa: E402
from protocol import MODELS, serve  # noqa: E402

os.environ.setdefault("HF_HOME", str(MODELS / "huggingface"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")


def setup() -> Any:
    import torch
    from sentence_transformers import CrossEncoder, SentenceTransformer
    from transformers import AutoModelForMaskedLM, AutoTokenizer

    repo, kind = CATALOG[os.environ["LOCAL_MODEL"]]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    options = {"dtype": torch.bfloat16}

    if kind == "embed":
        embedder = SentenceTransformer(repo, device=device, model_kwargs=options)
        embedder.max_seq_length = 8192

        def run(batch: Any, group: str) -> Any:
            encode = embedder.encode_query if group == "query" else embedder.encode_document
            vectors = encode(batch, batch_size=len(batch), normalize_embeddings=True)
            return {"items": len(batch), "dimensions": int(vectors.shape[1])}

    elif kind == "sparse":
        tokenizer = AutoTokenizer.from_pretrained(repo)
        encoder = AutoModelForMaskedLM.from_pretrained(repo).to(device).eval()

        def run(batch: Any, group: str) -> Any:
            inputs = tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
                return_token_type_ids=False,
            ).to(device)
            with torch.inference_mode():
                logits = encoder(**inputs).logits * inputs.attention_mask.unsqueeze(-1)
                weights = torch.log1p(torch.relu(logits.max(1).values))
                weights[:, tokenizer.all_special_ids] = 0
            return {"items": len(batch), "terms": int((weights > 0).sum()) // len(batch)}

    else:
        reranker = CrossEncoder(repo, device=device, model_kwargs=options)

        def run(batch: Any, group: str) -> Any:
            pairs = [(batch["query"], document) for document in batch["documents"]]
            scores = reranker.predict(pairs, batch_size=8)
            return {"items": len(scores)}

    def parse(path: str, number: int) -> Any:
        file = Path(path)
        result = run(json.loads(file.read_text(encoding="utf-8"))[number - 1], file.stem)
        if device == "cuda":
            torch.cuda.synchronize()
        return result

    versions = {name: version(name) for name in ("torch", "transformers", "sentence-transformers")}
    return parse, device, versions


if __name__ == "__main__":
    serve(setup)
