# common.py
import os
from openai import OpenAI
from chromadb import Documents, EmbeddingFunction, Embeddings

EMBEDDING_MODEL = "nvidia/nemotron-3.5-embed-1b:free"
EMBEDDING_DIM = 2048
COLLECTION_NAME = "funding_opportunities"


class OpenRouterEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model: str = EMBEDDING_MODEL, batch_size: int = 32):
        self.model = model
        self.batch_size = batch_size
        self._client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.environ["OPENROUTER_API_KEY"],
            timeout=60,
        )

    def __call__(self, input: Documents) -> Embeddings:
        out = []
        for i in range(0, len(input), self.batch_size):
            batch = list(input[i : i + self.batch_size])
            resp = self._client.embeddings.create(model=self.model, input=batch)
            data = sorted(resp.data, key=lambda d: d.index)  # conservar el orden
            out.extend(d.embedding for d in data)
        return out

    @staticmethod
    def name() -> str:
        return "openrouter-embedding"

    def get_config(self):
        return {"model": self.model}

    @staticmethod
    def build_from_config(config):
        return OpenRouterEmbeddingFunction(model=config["model"])


embedding_function = OpenRouterEmbeddingFunction()