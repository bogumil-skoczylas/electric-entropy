from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = (
        "postgresql+psycopg2://catalog:catalog@localhost:5432/catalog"
    )
    embedding_model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dim: int = 384
    # Cosine similarity below this, an empty/unmapped category is left as "Uncategorized"
    # instead of forcing a low-confidence guess.
    category_confidence_threshold: float = 0.35


settings = Settings()
