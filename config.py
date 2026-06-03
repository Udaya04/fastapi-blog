from pydantic import SecretStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict # <-- Ab yeh sahi jagah se import hoga



class Settings(BaseSettings):
    model_config=SettingsConfigDict(env_file=".env",env_file_encoding="utf-8")
    secret_key:SecretStr=Field(...,env="SECRET_KEY")
    algorithm:str=Field("HS256",env="ALGORITHM")
    access_token_expire_minutes:int=Field(30,env="ACCESS_TOKEN_EXPIRE_MINUTES")

    max_upload_size_bytes:int=Field(5*1024*1024,env="MAX_UPLOAD_SIZE_BYTES") 

    post_per_page:int=Field(10,env="POSTS_PER_PAGE")

    reset_token_expire_minutes:int=60

    mail_server:str="localhost"
    mail_port:int=587
    mail_username:str=""
    mail_password:SecretStr=SecretStr("")
    mail_from:str="noreply@example.com"
    mail_use_tls:bool=True

    frontend_url:str="http://localhost:8000"

    DATABASE_URL:str=Field(...,env="DATABASE_URL")

    





settings=Settings() ### Loaded settings from .env file and environment variables, with defaults where applicable





