import os, re, functools, joblib
import numpy as np
from tokenizers import Tokenizer
import onnxruntime as ort
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from nltk.stem import PorterStemmer
_STEMMER = PorterStemmer()

class Encoder:
    def __init__(self):
        self.tok = Tokenizer.from_file('runtime_model/tokenizer.json')
        self.tok.enable_truncation(max_length=256)
        config = ort.SessionOptions()
        config.intra_op_num_threads = 1
        config.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession('runtime_model/onnx/model_quint8_avx2.onnx',config,providers=['CPUExecutionProvider'])

    def encode(self, texts, **kwargs):
        vectors = []
        for text in texts:
            tokens = self.tok.encode(text)
            inp = dict(input_ids=[tokens.ids], attention_mask=[tokens.attention_mask], token_type_ids=[tokens.type_ids])
            hidden = self.session.run(None,{k:np.asarray(v,dtype=np.int64) for k,v in inp.items()})[0][0]
            vec = np.average(hidden,axis=0,weights=tokens.attention_mask)
            vectors.append(vec / max(np.linalg.norm(vec),1e-12))
        return np.asarray(vectors)

@functools.lru_cache(maxsize=1)
def get_embedder():
    return Encoder()

def clean_text(s: str) -> str:
    """Lowercase, strip URLs, mentions, hashtags, order refs, punctuation, and digits; return space-joined word tokens."""
    if not isinstance(s, str):
        s = str(s)
    text = s.lower()
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"@\w+", " ", text)
    text = re.sub(r"#\w+", " ", text)
    text = re.sub(r"\border\s*#?ord\d+\b", " ", text)
    text = re.sub(r"\bord\d+\b", " ", text)
    text = re.sub(r"[^a-z\s]", " ", text)
    tokens = [tok for tok in text.split() if tok]
    return " ".join(tokens)


def preprocess(s: str) -> str:
    """Clean text, remove English stop words, and apply Porter stemming."""
    cleaned = clean_text(s)
    tokens = [_STEMMER.stem(tok) for tok in cleaned.split() if tok not in ENGLISH_STOP_WORDS]
    return " ".join(tokens)


@functools.lru_cache(maxsize=1)
def _load_tfidf_classifier():
    return joblib.load(os.path.join("models", "ticket_tfidf_v1.pkl"))


def classify_ticket(text: str) -> tuple[str, float]:
    """Classify a ticket string into (category, confidence) using the chosen routing classifier."""
    model = _load_tfidf_classifier()
    proc = preprocess(text)
    probs = model.predict_proba([proc])[0]
    idx = int(np.argmax(probs))
    return str(model.classes_[idx]), float(probs[idx])


