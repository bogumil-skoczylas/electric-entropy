from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # No working default on purpose: real credentials must come from a local .env file
    # (see .env.example) or the docker-compose environment, never from source control.
    database_url: str = (
        "postgresql+psycopg2://changeme:changeme@localhost:5432/changeme"
    )
    embedding_model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dim: int = 384
    # Cosine similarity below this, an empty/unmapped category is left as "Uncategorized"
    # instead of forcing a low-confidence guess.
    category_confidence_threshold: float = 0.35


settings = Settings()
