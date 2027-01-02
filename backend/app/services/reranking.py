"""Bounded second-stage scoring of already authorized candidates."""
from dataclasses import dataclass, replace
from functools import cached_property
from math import isfinite
from threading import BoundedSemaphore, Timer
from time import monotonic
from typing import Protocol

from app.services import embedding
from app.services.retrieval import Hit, Target

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REV = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
CACHE = embedding.CACHE.parent / "crossencoder"
FILES = {
    "model.onnx": "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}
_gate = BoundedSemaphore(1)


def download():
    embedding.download(CACHE, FILES, MODEL, REV)


class Scorer(Protocol):
    def score(self, question: str, passages: list[str]) -> list[float]: ...


class CrossEncoder:
    def __init__(self, batch=2, timeout=8.0):
        if batch not in (1, 2, 4) or not 0 < timeout <= 30:
            raise ValueError("Invalid inference limits")
        self.batch, self.timeout = batch, timeout

    @cached_property
    def tokenizer(self):
        from tokenizers import Tokenizer
        tok = Tokenizer.from_file(str(embedding.artifact("tokenizer.json", CACHE, FILES)))
        tok.no_truncation()
        tok.no_padding()
        return tok

    @cached_property
    def session(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.use_deterministic_compute = True
        model = ort.InferenceSession(str(embedding.artifact("model.onnx", CACHE, FILES)),
                                     options, providers=["CPUExecutionProvider"])
        if ({x.name: x.type for x in model.get_inputs()} !=
                dict.fromkeys(("input_ids", "attention_mask", "token_type_ids"), "tensor(int64)")
                or [(x.name, x.type, x.shape[-1]) for x in model.get_outputs()] !=
                [("logits", "tensor(float)", 1)]):
            raise RuntimeError("Unsupported model signature")
        return model

    def pairs(self, question, passages):
        import numpy as np
        pairs = [self.tokenizer.encode(question, p) for p in passages]
        width = max(len(pair.ids) for pair in pairs)
        if width > 512 or any(1 not in pair.type_ids for pair in pairs):
            raise ValueError("Invalid or oversized pair")
        data = {name: np.zeros((len(pairs), width), dtype=np.int64)
                for name in ("input_ids", "attention_mask", "token_type_ids")}
        for i, pair in enumerate(pairs):
            end = len(pair.ids)
            data["input_ids"][i, :end] = pair.ids
            data["token_type_ids"][i, :end] = pair.type_ids
            data["attention_mask"][i, :end] = 1
        return data

    def score(self, question, passages):
        import numpy as np
        import onnxruntime as ort
        if not question.strip() or len(question)>1000 or len(passages)>20 or any(
                not p.strip() or len(p)>8000 for p in passages):
            raise ValueError("Invalid pair input")
        if not _gate.acquire(blocking=False):
            raise TimeoutError()
        try:
            deadline = monotonic() + self.timeout
            scores = []
            for i in range(0, len(passages), self.batch):
                batch = passages[i:i+self.batch]
                inputs = self.pairs(question, batch)
                session = self.session
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                options = ort.RunOptions()
                timer = Timer(remaining, setattr, (options, "terminate", True))
                timer.start()
                try:
                    output, = session.run(["logits"], inputs, options)
                except Exception:
                    if monotonic() >= deadline:
                        raise TimeoutError() from None
                    raise
                finally:
                    timer.cancel()
                if monotonic() >= deadline:
                    raise TimeoutError()
                if output.shape != (len(batch), 1) or not np.isfinite(output).all():
                    raise ValueError("Malformed logits")
                scores.extend(output[:, 0].tolist())
            return scores
        finally:
            _gate.release()


@dataclass(frozen=True)
class Ranked:
    hit: Hit
    hybrid_rank: int
    rank: int
    logit: float | None = None
    model: str | None = None
    revision: str | None = None


@dataclass(frozen=True)
class Ranking:
    rows: tuple[Ranked, ...]
    method: str
    reason: str = ""


def rerank(question: str, target: Target, hits: list[Hit], scorer: Scorer | None,
           budget=10, top=5) -> Ranking:
    if not 1 <= top <= budget <= 20 or len(hits)>20:
        raise ValueError("Invalid candidate budget")
    seen = set()
    candidates = []
    for rank, hit in enumerate(hits, 1):
        if hit.target != target or hit.fused is None:
            raise PermissionError("Foreign or non-hybrid candidate")
        key = hit.passage.chunk_key
        if key not in seen and len(candidates)<budget:
            candidates.append(Ranked(hit, rank, len(candidates)+1))
            seen.add(key)
    if not candidates or scorer is None:
        return Ranking(tuple(candidates[:top]), "Hybrid")
    try:
        values = scorer.score(question, [r.hit.passage.retrieval for r in candidates])
        if len(values) != len(candidates) or not all(type(v) in (int, float) and isfinite(v) for v in values):
            raise ValueError()
    except Exception as exc:
        reason = ("Time budget exceeded or model busy" if isinstance(exc, TimeoutError)
                  else "Invalid pair or model output" if isinstance(exc, ValueError)
                  else "Local reranker unavailable")
        return Ranking(tuple(candidates[:top]), "Hybrid fallback", reason)
    scored = [replace(row, logit=score, model=MODEL, revision=REV)
              for row, score in zip(candidates, values, strict=True)]
    scored.sort(key=lambda r: (-r.logit, r.hybrid_rank, r.hit.passage.chunk_key))
    return Ranking(tuple(replace(row, rank=i) for i, row in enumerate(scored[:top], 1)),
                   "Cross-encoder")
