# -*- coding: utf-8 -*-
"""本地 embedding：bge-small-zh-v1.5 ONNX 版，512 维，CPU 推理。

只对外暴露三个函数：
- available()：模型与依赖是否就绪，供检索链路判断降级。
- encode(texts)：把文本列表编码成 L2 归一化的向量列表。
- model_version()：模型版本标识，写入向量表做一致性校验。

模型路径由 EMBEDDING_MODEL_DIR 指定，目录内需含 onnx_model.onnx 与 tokenizer.json。
缺依赖、缺模型、加载失败时 available() 返回 False，不抛异常到调用方。
"""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_MODEL_DIR = BASE / "models"
MODEL_DIR = Path(os.environ.get("EMBEDDING_MODEL_DIR", str(DEFAULT_MODEL_DIR)))
MODEL_FILE = MODEL_DIR / "onnx_model.onnx"
TOKENIZER_FILE = MODEL_DIR / "tokenizer.json"
MODEL_VERSION = "bge-small-zh-v1.5-onnx-512"
MAX_LEN = 512

_session = None
_tokenizer = None
_failed = False


def _load():
    """惰性加载模型与分词器，进程内单例。失败置 _failed 避免反复重试。"""
    global _session, _tokenizer, _failed
    if _session is not None and _tokenizer is not None:
        return True
    if _failed:
        return False
    if not MODEL_FILE.exists() or not TOKENIZER_FILE.exists():
        _failed = True
        return False
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer
        _session = ort.InferenceSession(str(MODEL_FILE), providers=["CPUExecutionProvider"])
        _tokenizer = Tokenizer.from_file(str(TOKENIZER_FILE))
        _tokenizer.enable_truncation(max_length=MAX_LEN)
        _tokenizer.enable_padding()
        return True
    except Exception:
        _failed = True
        return False


def available():
    return _load()


def model_version():
    return MODEL_VERSION


def encode(texts):
    """把文本列表编码成归一化向量列表。不可用返回空列表。

    取 CLS 位（last_hidden_state[:,0,:]）作句向量，L2 归一化后返回，
    使点积等于余弦相似度。
    """
    if not _load():
        return []
    if isinstance(texts, str):
        texts = [texts]
    if not texts:
        return []
    import numpy as np
    try:
        enc = _tokenizer.encode_batch([str(t) for t in texts])
        input_ids = np.array([e.ids for e in enc], dtype=np.int64)
        attention = np.array([e.attention_mask for e in enc], dtype=np.int64)
        token_type = np.zeros_like(input_ids)
        out = _session.run(
            ["last_hidden_state"],
            {"input_ids": input_ids, "attention_mask": attention, "token_type_ids": token_type},
        )[0]
        vecs = out[:, 0, :].astype(np.float32)
        norm = np.linalg.norm(vecs, axis=1, keepdims=True)
        norm = np.where(norm == 0, 1, norm)
        return (vecs / norm).tolist()
    except Exception:
        return []


if __name__ == "__main__":
    print("model dir:", MODEL_DIR)
    print("available:", available())
    print("version:", model_version())
    if available():
        pairs = [
            ("营业时间 9:00-21:00", "你们几点关门"),
            ("营业时间 9:00-21:00", "今天天气怎么样"),
            ("支持七天无理由退货", "买错了能退吗"),
        ]
        for a, b in pairs:
            vecs = encode([a, b])
            if len(vecs) == 2:
                import numpy as np
                sim = float(np.dot(vecs[0], vecs[1]))
                print("sim %.4f  %s | %s" % (sim, a, b))
