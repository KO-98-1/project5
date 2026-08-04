"""Chroma 벡터 DB 어댑터. 이제 서버만 Chroma 에 붙는다.

접속 방식은 .env 가 결정한다(app/config.py).

  CHROMA_HOST 채움  ->  팀 서버로 HttpClient
  CHROMA_HOST 비움  ->  CHROMA_PATH 를 파일로 직접 여는 PersistentClient

Chroma 가 없어도 서버는 뜬다. search() 가 빈 리스트를 돌려주고, 추천 문구는
MySQL 의 rag_documents 근거만으로 생성된다(유사 사례 문서 보강만 빠진다).
chroma_db/ 사본이 GitHub 100MB 제한 때문에 git 으로 안 오는 폴더라서,
없는 상태로 돌아가는 것이 정상 경로 중 하나다.

컬렉션은 반드시 embedding_function=None 으로 연다. 이걸 빼면 Chroma 가 기본
ONNX 임베더(384차원)를 붙여서, 저장된 bge-m3(1024차원) 벡터와 차원이 어긋나
검색이 예외 없이 조용히 깨진다.
"""
from __future__ import annotations

import logging
import os
import threading

from app.config import settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_client = None
_state = "unknown"   # unknown | ready | disabled

# MySQL rag_documents.concern_type -> Chroma 03_qa 의 metadata.target_concern.
# 두 데이터의 표기가 달라서(예: "여드름" vs "여드름/뾰루지") 그냥 IN 필터로는
# 한 건도 안 걸린다.
CONCERN_TO_TARGET = {
    "모공": "모공",
    "여드름": "여드름/뾰루지",
    "미백": "미백(색소침착/기미/칙칙함)",
    "주름": "주름",
    "붉어짐": "붉어짐(홍조)",
}


def _connect():
    """실패하면 None. 예외를 밖으로 올리지 않는다."""
    try:
        import chromadb
    except ImportError as e:
        log.warning("chromadb 를 불러오지 못했습니다(%s) - 근거 검색을 끕니다", e)
        return None

    try:
        if settings.chroma_host:
            return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)

        # 인덱스 파일이 실제로 있는지까지 본다. 폴더 존재만 확인하면 안 된다 -
        # PersistentClient 는 빈 폴더를 받으면 조용히 새 빈 DB를 만들어 두고
        # 성공한 척한다(chroma_db/ 에는 README.md 만 커밋되어 있어서 이 상황이
        # 기본값이다). 그러면 검색이 0건인데 상태는 정상으로 보인다.
        index_file = os.path.join(settings.chroma_path, "chroma.sqlite3")
        if not os.path.isfile(index_file):
            log.warning(
                "로컬 Chroma 인덱스가 없습니다(%s) - 근거 검색을 끕니다. "
                ".env 에 CHROMA_HOST 를 넣거나 chroma_db/ 사본을 받아 두세요",
                index_file,
            )
            return None
        return chromadb.PersistentClient(path=settings.chroma_path)
    except Exception as e:
        log.warning("Chroma 접속 실패(%s): %s - 근거 검색을 끕니다", settings.chroma_summary, e)
        return None


def get_client():
    """프로세스당 한 번만 연결한다. 스레드 여러 개가 동시에 불러도 안전하다."""
    global _client, _state
    with _lock:
        if _state == "unknown":
            _client = _connect()
            _state = "ready" if _client is not None else "disabled"
        return _client


def reset() -> None:
    """다음 호출에서 접속을 다시 시도하게 만든다.

    _state 가 프로세스 전역에 캐시되기 때문에, 한 번 disabled 가 되면 나중에
    Chroma 를 켜도 영원히 '없음' 으로 남았다. /health 가 '띄운 뒤에 켠 경우를
    확인하는 용도' 라고 적혀 있는데 Chroma 에는 그게 성립하지 않았다.
    """
    global _client, _state
    with _lock:
        _client = None
        _state = "unknown"


def available() -> bool:
    return get_client() is not None


def status() -> str:
    get_client()
    return _state


def collection(name: str):
    client = get_client()
    if client is None:
        return None
    try:
        return client.get_collection(name, embedding_function=None)
    except Exception as e:
        log.warning("컬렉션 '%s' 을 열 수 없습니다: %s", name, e)
        return None


def search_qa(query_embedding: list[float], concerns: list[str], n_results: int = 3) -> list[str]:
    """03_qa 에서 유사 사례 문서 본문만 뽑아 온다. 실패하면 빈 리스트.

    이 결과는 '보너스'다 - 이 제품에 대한 데이터가 아니라 비슷한 프로필의 다른
    사례이므로, 프롬프트에서도 배경 맥락으로만 쓰라고 못박아 둔다
    (rag_service.REASON_SYSTEM).
    """
    if not query_embedding:
        return []
    col = collection(settings.chroma_qa_collection)
    if col is None:
        return []

    targets = [CONCERN_TO_TARGET[c] for c in concerns if c in CONCERN_TO_TARGET]
    where = {"target_concern": {"$in": targets}} if targets else None

    try:
        results = col.query(
            query_embeddings=[query_embedding],
            n_results=max(1, n_results),
            where=where,
            include=["documents"],
        )
    except Exception as e:
        log.warning("Chroma 검색 실패: %s", e)
        return []

    documents = results.get("documents") or [[]]
    return [d for d in documents[0] if d]


def stats() -> dict | None:
    """/health 용 컬렉션 현황.

    실패하면 None, 성공하면 dict 다(컬렉션이 없으면 빈 dict). 예전에는 실패와
    '접속은 되는데 컬렉션이 0개' 를 똑같이 {} 로 돌려줬다. 그래서 접속 후에
    Chroma 가 죽어도 available() 은 _client 가 None 이 아니라는 이유로 계속
    ok=true 를 보고했다 - 실제로 검색이 안 되는데 상태는 정상으로 보였다.
    """
    client = get_client()
    if client is None:
        return None
    try:
        return {c.name: c.count() for c in client.list_collections()}
    except Exception as e:
        log.warning("Chroma 현황 조회 실패: %s", e)
        return None
