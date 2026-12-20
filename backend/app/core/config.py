from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven configuration (see .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_model: str = "mimo-v2.6-flash"
    openrouter_base_url: str = "https://token-plan-sgp.xiaomimimo.com/v1"
    kubeconfig_path: str = ""
    insforge_url: str = "http://localhost:7130"
    insforge_api_key: str = ""


settings = Settings()
