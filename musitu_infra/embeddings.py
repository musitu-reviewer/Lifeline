class SentenceEncoder:
    def __init__(self, model="sentence-transformers/all-MiniLM-L6-v2", revision=None, device="cpu"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model, revision=revision, device=device, trust_remote_code=False)
        if self.model.get_sentence_embedding_dimension()!=384:
            raise ValueError("expected 384 dimensions; migrate schema before changing model")
        self.model_id = f"{model}@{revision or 'unversioned-development'}"
    def __call__(self,text):
        return self.model.encode(text,normalize_embeddings=True,convert_to_numpy=True)
