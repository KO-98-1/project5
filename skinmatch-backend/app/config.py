"""서버 한 곳에서만 읽는 환경설정.

MySQL·Chroma·Ollama 접속 정보를 전부 여기로 모은다. 예전에는 클라이언트
(glue/)와 rag/ 가 각자 .env 를 읽어 각자 세 곳에 붙었는데, 지금은 이 FastAPI
프로세스만 붙는다. 클라이언트는 HTTP 로 이 서버만 부른다.

.env 탐색 순서 - 먼저 찾은 파일의 값이 이긴다(dotenv 는 이미 설정된 값을
덮어쓰지 않는다):

  1) skinmatch-backend/.env   서버 전용 설정
  2) <repo root>/.env         팀 공용 설정
  3) <repo root>/rag/.env     RAG 담당이 쓰던 기존 파일 (하위 호환)

3번을 남겨 둔 이유는 이미 rag/.env 에 DB 접속정보를 채워 둔 팀원이 서버를
바로 띄울 수 있게 하기 위함이다. 새로 세팅하는 사람은 1번만 만들면 된다.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# 예전에 코드에 박혀 있던 JWT 기본값. .env 에 이 값이 그대로 남아 있으면
# 설정되지 않은 것으로 취급한다(아래 load_settings 주석 참고).
_DEV_JWT_SECRET = "skinmatch-dev-only-change-me"

for _candidate in (BACKEND_DIR / ".env", PROJECT_ROOT / ".env", PROJECT_ROOT / "rag" / ".env"):
    if _candidate.is_file():
        load_dotenv(_candidate)


def _env(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


def _env_int(key: str, default: int) -> int:
    raw = _env(key)
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _env_bool(key: str, default: bool = False) -> bool:
    raw = _env(key).lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    # --- MySQL / MariaDB -----------------------------------------------
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    db_echo: bool
    db_pool_size: int
    db_max_overflow: int
    db_pool_timeout: int

    # --- Chroma 벡터 DB ------------------------------------------------
    # chroma_host 가 채워져 있으면 팀 서버(HttpClient), 비어 있으면
    # chroma_path 를 파일로 직접 연다(PersistentClient). 둘 다 못 쓰면
    # RAG 근거 검색만 비활성되고 점수·성분 조회는 정상 동작한다.
    chroma_host: str
    chroma_port: int
    chroma_path: str
    chroma_qa_collection: str

    # --- 로컬 LLM (Ollama) ---------------------------------------------
    ollama_host: str
    embed_model: str
    chat_model: str
    llm_timeout: int

    # --- 인증 ----------------------------------------------------------
    jwt_secret: str
    # .env 에 JWT_SECRET 이 없어서 이번 프로세스용으로 임의 생성한 경우 True.
    # 재시작하면 기존 토큰이 무효가 되므로 시작 로그와 /health 로 알린다.
    jwt_secret_is_ephemeral: bool
    jwt_algorithm: str
    jwt_expire_minutes: int

    # --- 서버 ----------------------------------------------------------
    api_host: str
    api_port: int

    @property
    def database_url(self) -> str:
        """비밀번호에 @ : / 같은 문자가 있어도 깨지지 않게 quote 한다."""
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_password)
        credentials = f"{user}:{password}" if password else user
        return (
            f"mysql+pymysql://{credentials}@{self.db_host}:{self.db_port}"
            f"/{self.db_name}?charset=utf8mb4"
        )

    @property
    def db_summary(self) -> str:
        """로그용 - 비밀번호는 절대 넣지 않는다."""
        return f"{self.db_user}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def chroma_summary(self) -> str:
        if self.chroma_host:
            return f"remote {self.chroma_host}:{self.chroma_port}"
        return f"local {self.chroma_path}"


def load_settings() -> Settings:
    # 기본 서명키를 코드에 박아 두면 안 된다. 이 리포를 본 사람은 누구나 임의
    # user_id 의 토큰을 만들 수 있고(get_current_user 는 서명과 exp 를 확인한 뒤
    # sub 로 유저를 찾을 뿐이다), 그걸로 남의 프로필·분석·즐겨찾기에 접근한다.
    # .env 에 값이 없으면 프로세스마다 임의 키를 만든다 - 서버를 재시작하면
    # 기존 토큰이 무효가 되어 다시 로그인해야 하지만 위조는 불가능하다.
    jwt_secret = _env("JWT_SECRET")
    jwt_secret_is_ephemeral = not jwt_secret or jwt_secret == _DEV_JWT_SECRET
    if jwt_secret_is_ephemeral:
        jwt_secret = secrets.token_urlsafe(48)

    return Settings(
        db_host=_env("DB_HOST", "localhost"),
        db_port=_env_int("DB_PORT", 3306),
        db_user=_env("DB_USER", "skinmatch"),
        db_password=os.getenv("DB_PASSWORD", ""),  # 앞뒤 공백도 비밀번호의 일부일 수 있다
        db_name=_env("DB_NAME", "skinmatch_db"),
        db_echo=_env_bool("DB_ECHO", False),
        db_pool_size=_env_int("DB_POOL_SIZE", 10),
        db_max_overflow=_env_int("DB_MAX_OVERFLOW", 20),
        db_pool_timeout=_env_int("DB_POOL_TIMEOUT", 30),
        chroma_host=_env("CHROMA_HOST"),
        chroma_port=_env_int("CHROMA_PORT", 8000),
        chroma_path=_env("CHROMA_PATH") or str(PROJECT_ROOT / "chroma_db"),
        chroma_qa_collection=_env("CHROMA_QA_COLLECTION", "03_qa"),
        ollama_host=_env("OLLAMA_HOST", "http://localhost:11434").rstrip("/"),
        embed_model=_env("EMBED_MODEL", "bge-m3"),
        chat_model=_env("CHAT_MODEL", "exaone3.5:7.8b"),
        llm_timeout=_env_int("LLM_TIMEOUT", 300),
        jwt_secret=jwt_secret,
        jwt_secret_is_ephemeral=jwt_secret_is_ephemeral,
        jwt_algorithm=_env("JWT_ALGORITHM", "HS256"),
        jwt_expire_minutes=_env_int("JWT_EXPIRE_MINUTES", 60 * 24),
        api_host=_env("API_HOST", "127.0.0.1"),
        api_port=_env_int("API_PORT", 8000),
    )


settings = load_settings()
