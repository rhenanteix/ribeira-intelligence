"""Configuração da aplicação (pydantic-settings, lida de variáveis de ambiente / .env)."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Toda a configuração do Ribeira Intelligence.

    O Data Hub é a fonte primária de dados territoriais; o Intelligence nunca
    acessa o banco do Data Hub diretamente — só via API (ver clients/data_hub).
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ribeira-intelligence"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # Banco próprio do Intelligence (análises processadas, snapshots, runs).
    database_url: str = Field(
        default="postgresql+psycopg://ribeira:ribeira@localhost:5432/ribeira_intelligence",
        alias="DATABASE_URL",
    )

    # Ribeira Data Hub
    data_hub_base_url: str = Field(default="http://localhost:8000", alias="DATA_HUB_BASE_URL")
    data_hub_api_key: str = Field(default="", alias="DATA_HUB_API_KEY")
    data_hub_timeout: float = Field(default=30.0, alias="DATA_HUB_TIMEOUT")
    data_hub_max_retries: int = Field(default=3, alias="DATA_HUB_MAX_RETRIES")
    data_hub_cache_ttl_seconds: int = Field(default=300, alias="DATA_HUB_CACHE_TTL_SECONDS")

    # Segurança — chaves por escopo (Fase 8; ver docs/SECURITY.md).
    # API_KEY (legada) dá acesso total; API_WRITE_KEY só escrita;
    # API_READ_KEY só leitura (opt-in: sem ela, leituras são públicas).
    api_key: str = Field(default="", alias="API_KEY")
    api_read_key: str = Field(default="", alias="API_READ_KEY")
    api_write_key: str = Field(default="", alias="API_WRITE_KEY")
    rate_limit_per_minute: int = Field(default=300, alias="RATE_LIMIT_PER_MINUTE")

    @field_validator("data_hub_timeout")
    @classmethod
    def _timeout_positivo(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("DATA_HUB_TIMEOUT deve ser maior que zero")
        return v

    @field_validator("data_hub_max_retries")
    @classmethod
    def _retries_nao_negativo(cls, v: int) -> int:
        if v < 0:
            raise ValueError("DATA_HUB_MAX_RETRIES não pode ser negativo")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
