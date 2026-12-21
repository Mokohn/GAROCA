from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[2]   # src/garoca/config.py -> repo root

class ProjectSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env")
    name: str = "GAROCA"
    anthropic_api_key: SecretStr
    claude_model_id: str

# lru_cache caches the return values of a function and returns them 
# immediately when the function is called again
@lru_cache
def get_settings():
    return ProjectSettings()
