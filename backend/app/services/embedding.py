"""Pinned local CPU model. Importing this module does not initialize inference."""
from functools import cached_property
import hashlib
from pathlib import Path
from typing import Protocol

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REV = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
CACHE = Path(__file__).resolve().parents[3] / "tmp/minilm"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
}
LIMIT = 256
DIM = 384


class Provider(Protocol):
    model: str
    revision: str

    def count(self, text: str) -> int: ...
    def encode(self, texts: list[str]) -> list[list[float]]: ...


def artifact(name: str, cache=None, files=None) -> Path:
    files = files or FILES
    path = (cache or CACHE) / name
    if path.is_file():
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == files[name]:
                return path
    raise RuntimeError("Missing or invalid MiniLM artifact. Run the explicit download command.")


def download(cache=CACHE, files=FILES, model=MODEL, revision=REV):
    from urllib.request import urlopen
    from tempfile import NamedTemporaryFile

    cache.mkdir(parents=True, exist_ok=True)
    for name in files:
        if (cache / name).exists():
            artifact(name, cache, files)
            continue
        resource = "onnx/model.onnx" if name == "model.onnx" else name
        with NamedTemporaryFile(dir=cache, delete=False) as out:
            temp = Path(out.name)
        try:
            with urlopen(f"https://huggingface.co/{model}/resolve/{revision}/{resource}", timeout=90) as src:
                with temp.open("wb") as out:
                    while block := src.read(1024 * 1024):
                        out.write(block)
                        if out.tell() > 92_000_000:
                            raise ValueError("Unexpected artifact size")
            with temp.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != files[name]:
                    raise ValueError("Artifact checksum mismatch")
            temp.replace(cache / name)
        finally:
            temp.unlink(missing_ok=True)


def validate(vectors, size):
    import numpy as np
    values = np.asarray(vectors, dtype=np.float32)
    if (values.shape != (size, DIM) or not np.isfinite(values).all()
            or not np.allclose(np.linalg.norm(values, axis=1), 1, atol=1e-5)):
        raise ValueError("Invalid embeddings")


class MiniLM:
    model = MODEL
    revision = REV

    @cached_property
    def tokenizer(self):
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(artifact("tokenizer.json")))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        return tokenizer

    @cached_property
    def session(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.use_deterministic_compute = True
        return ort.InferenceSession(str(artifact("model.onnx")), options,
                                    providers=["CPUExecutionProvider"])

    def count(self, text):
        return len(self.tokenizer.encode(text).ids)

    def encode(self, texts):
        import numpy as np
        result = []
        for start in range(0, len(texts), 4):
            batch = texts[start:start + 4]
            ids = [self.tokenizer.encode(text).ids for text in batch]
            width = max(map(len, ids))
            if width > LIMIT or any(not text.strip() for text in batch):
                raise ValueError("Empty or oversized input")
            tokens = np.zeros((len(ids), width), dtype=np.int64)
            mask = np.zeros_like(tokens)
            for i, row in enumerate(ids):
                tokens[i, :len(row)] = row
                mask[i, :len(row)] = 1
            hidden = self.session.run(None, dict(input_ids=tokens, attention_mask=mask,
                                                  token_type_ids=np.zeros_like(tokens)))[0]
            pooled = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            result.extend(pooled.tolist())
        validate(result, len(texts))
        return result
