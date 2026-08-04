"""로컬 LLM(Ollama) 어댑터. 이제 서버만 Ollama 에 붙는다.

예전에는 클라이언트 프로세스가 rag/retriever.py 를 import 해서 직접
localhost:11434 를 불렀다. 그래서 팀원 각자가 자기 PC에 Ollama 와 모델을
받아 둬야 했다. 지금은 서버가 있는 장비에만 있으면 된다.

의존성을 늘리지 않기 위해 urllib(표준 라이브러리)로 호출한다.

Ollama 가 꺼져 있어도 이 모듈은 예외를 밖으로 던지지 않는다 - embed() 는
None, chat() 은 "" 을 돌려주고, 호출부(rag_service)가 DB 원문 폴백으로
내려간다. 데모 중에 Ollama 가 죽어도 점수와 성분 목록은 계속 나와야 한다.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from app.config import settings

log = logging.getLogger(__name__)

EMBED_DIM = 1024  # bge-m3


def _post(path: str, payload: dict, timeout: int) -> dict:
    req = urllib.request.Request(
        f"{settings.ollama_host}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def available() -> bool:
    """서버 시작 로그·/health 용. 실패해도 예외를 올리지 않는다."""
    try:
        with urllib.request.urlopen(f"{settings.ollama_host}/api/version", timeout=3) as resp:
            json.loads(resp.read().decode("utf-8"))
        return True
    except Exception:
        return False


def installed_models() -> list[str]:
    try:
        with urllib.request.urlopen(f"{settings.ollama_host}/api/tags", timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return [m.get("name", "") for m in body.get("models", [])]
    except Exception:
        return []


def embed(text: str) -> list[float] | None:
    """bge-m3 로 임베딩하고 L2 정규화해서 돌려준다.

    정규화하는 이유: Chroma 컬렉션이 cosine 거리로 만들어져 있고 저장된 벡터도
    정규화되어 있다. 질의 벡터도 같은 스케일이어야 distance = 1 - 유사도 가정이
    성립한다.
    """
    if not text:
        return None
    try:
        body = _post("/api/embed", {"model": settings.embed_model, "input": [text]}, timeout=60)
        vec = body["embeddings"][0]
    # JSONDecodeError(ValueError) 와 TypeError 도 잡는다. Ollama 앞에 프록시가
    # 있거나 응답 모양이 다르면 여기서 터져서 /analysis/explain 이 500 이 됐다 -
    # 이 모듈은 예외를 밖으로 던지지 않는다는 약속을 깨는 유일한 경로였다.
    except (urllib.error.URLError, TimeoutError, OSError,
            KeyError, IndexError, TypeError, ValueError) as e:
        log.warning("임베딩 실패(%s): %s - 근거 검색을 건너뜁니다", settings.embed_model, e)
        return None

    if len(vec) != EMBED_DIM:
        # 차원이 어긋나면 검색이 조용히 망가지는 대신 여기서 끊는다.
        log.warning(
            "%s 이 %d차원을 돌려줬습니다(%d차원 기대). 근거 검색을 건너뜁니다",
            settings.embed_model, len(vec), EMBED_DIM,
        )
        return None

    norm = sum(x * x for x in vec) ** 0.5
    return [x / (norm + 1e-9) for x in vec]


def chat(system_prompt: str, user_prompt: str, max_tokens: int = 160) -> str:
    """생성 모델 호출. 실패하면 "" (호출부가 폴백 문구를 쓴다)."""
    try:
        body = _post(
            "/api/chat",
            {
                "model": settings.chat_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                # temperature 를 낮게 잡는다 - 근거 문서 밖의 내용을 지어내지
                # 않게 하는 것이 이 프롬프트의 목적이므로 창의성이 필요 없다.
                "options": {"temperature": 0.2, "num_predict": max_tokens},
            },
            timeout=settings.llm_timeout,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning("LLM 호출 실패(%s): %s - DB 원문으로 폴백합니다", settings.chat_model, e)
        return ""
    except json.JSONDecodeError as e:
        log.warning("LLM 응답 파싱 실패: %s", e)
        return ""

    content = (body.get("message") or {}).get("content", "")
    return " ".join(content.split())
