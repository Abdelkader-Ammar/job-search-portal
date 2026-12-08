"""Shared text preprocessing and sklearn transformers for training and inference."""

import re
from functools import lru_cache

import nltk
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin


# Remove generic job-board apply footers while preserving tech tokens (C++, C#, .NET, UI/UX, AI, IA).
_FOOTER_PATTERNS = (
    re.compile(r"\b(?:comment|pour)\s+postuler\s*:.*$", re.IGNORECASE),
    re.compile(r"\bville\s*›\s*.*?\bentreprise\s*›\s*.*$", re.IGNORECASE),
    re.compile(r"\benvoyez\s+votre\s+cv\b.*$", re.IGNORECASE),
)
_SPACE_RE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Strip generic job-board apply footers while keeping technical symbols intact."""
    s = (text or "").strip()
    for rx in _FOOTER_PATTERNS:
        s = rx.sub(" ", s)
    return _SPACE_RE.sub(" ", s).strip()


def clean_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with cleaned title and description strings."""
    out = pd.DataFrame(index=df.index)
    out["title"] = df["title"].fillna("").astype(str).map(clean_text)
    out["description"] = df["description"].fillna("").astype(str).map(clean_text)
    return out


def raw_concat(df: pd.DataFrame) -> pd.Series:
    """Plain title + ' ' + description concatenation for Iteration 1 baseline."""
    return df["title"].fillna("").astype(str) + " " + df["description"].fillna("").astype(str)


@lru_cache(maxsize=1)
def load_fr_en_stopwords() -> list[str]:
    """Return sorted combined French + English NLTK stopword list."""
    try:
        from nltk.corpus import stopwords
        fr = stopwords.words("french")
        en = stopwords.words("english")
    except LookupError:
        nltk.download("stopwords", quiet=True)
        from nltk.corpus import stopwords
        fr = stopwords.words("french")
        en = stopwords.words("english")
    return sorted(set(fr) | set(en))


class SentenceEmbedder(BaseEstimator, TransformerMixin):
    """Sklearn-compatible multilingual sentence-transformer encoder."""

    def __init__(self, model_name: str = "intfloat/multilingual-e5-small", batch_size: int = 32):
        self.model_name = model_name
        self.batch_size = batch_size

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        from sentence_transformers import SentenceTransformer

        if not hasattr(self, "_encoder") or self._encoder_name != self.model_name:
            self._encoder = SentenceTransformer(self.model_name, device="cpu")
            self._encoder_name = self.model_name

        if isinstance(X, pd.DataFrame):
            titles = X["title"].fillna("").astype(str)
            descs = X["description"].fillna("").astype(str)
            texts = [f"Titre: {t} | Description: {d}" for t, d in zip(titles, descs)]
        else:
            texts = [str(item) for item in X]

        if "e5" in self.model_name.lower():
            texts = [f"passage: {t}" for t in texts]

        emb = self._encoder.encode(
            texts,
            batch_size=self.batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return np.asarray(emb, dtype=np.float32)

    def __getstate__(self):
        state = self.__dict__.copy()
        state.pop("_encoder", None)
        state.pop("_encoder_name", None)
        return state
