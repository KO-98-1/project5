"""매칭 분석 - Chroma·MySQL·로컬 LLM 을 서버가 대신 부르는 자리.

예전에는 이 엔드포인트가 `"message": "RAG 엔진 준비 중입니다"` 를 돌려주는
플레이스홀더였고, 실제 계산은 클라이언트 프로세스가 rag/retriever.py 를
직접 import 해서 했다. 그래서 팀원 각자의 PC에 MySQL 접속정보·chroma_db 사본·
Ollama 모델이 모두 있어야 앱이 돌았다. 지금은 이 두 엔드포인트가 그 일을 한다.

엔드포인트를 둘로 나눈 이유는 응답 시간이 두 자리 수 배로 다르기 때문이다.

  POST /api/products/{id}/analysis          MySQL 만 - 수십 ms
  POST /api/products/{id}/analysis/explain  Chroma + EXAONE - 수 초

상세 화면은 먼저 /analysis 로 점수를 즉시 그리고, /analysis/explain 은
백그라운드 스레드에서 받아 문구만 나중에 갈아 끼운다
(glue/bootstrap.py 의 attach_async_reason).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import AnalysisResult, Product, SkinProfile, User
from app.services import rag_service

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/products", tags=["analysis"])


def _load(db: Session, product_id: str, user: User) -> tuple[Product, dict]:
    product = db.query(Product).filter(Product.product_id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="제품을 찾을 수 없습니다.")

    profile_row = (
        db.query(SkinProfile)
        .filter(SkinProfile.user_id == user.user_id)
        .order_by(SkinProfile.updated_at.desc())
        .first()
    )
    return product, rag_service.profile_to_dict(profile_row)


@router.post("/{product_id}/analysis")
def analyze_product(
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """점수 + 매칭 성분 + 근거. LLM 을 부르지 않으므로 빠르다."""
    product, profile = _load(db, product_id, user)
    result = rag_service.analyze(db, product, profile)

    # 순서 문서 11번 - 서버가 결과를 analysis_results 에 남긴다.
    # 기록 실패가 분석 응답을 막지는 않게 한다.
    try:
        db.add(
            AnalysisResult(
                user_id=user.user_id,
                product_id=product.product_id,
                score=result["score"],
                # 리스트를 그대로 넘긴다. json.dumps 로 감싸면 JSON 컬럼이 한 번
                # 더 직렬화해서 배열이 아니라 '배열이 담긴 문자열'로 저장된다.
                positive_json=result["positive_ingredients"],
                caution_json=result["caution_ingredients"],
            )
        )
        db.commit()
    except Exception as e:
        db.rollback()
        log.warning("analysis_results 기록 실패(%s / %s): %s", user.user_id, product_id, e)

    return result


@router.post("/{product_id}/analysis/explain")
def explain_product(
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """'왜 이 성분이 도움이 되는지' 자연어 문구.

    Chroma 로 유사 사례를 찾고 EXAONE 으로 문장을 만든다. 둘 중 하나가 없어도
    실패하지 않는다 - Chroma 가 없으면 사례 보강 없이, Ollama 가 없으면 DB
    원문을 그대로 나열한 폴백 문구가 온다.

    **느린 작업 전에 DB 커넥션을 반납한다.** 이 요청은 전체가 수십 초인데 그중
    DB 작업은 수십 ms 뿐이다. 예전에는 Depends(get_db) 가 잡은 세션을 응답까지
    붙들고 있어서, 동시 요청 몇 개만으로 커넥션 풀이 고갈되고
    `QueuePool limit of size 5 overflow 5 reached, connection timed out` 이
    터졌다(빠른 /analysis 와 제품 목록 조회까지 같이 막혔다).
    """
    product, profile = _load(db, product_id, user)
    inputs = rag_service.collect_explain_inputs(db, product, profile)

    # 여기서 커넥션을 풀에 돌려준다. get_db 의 finally 가 다시 close() 해도
    # 무해하다(idempotent). 이후로는 ORM 객체를 만지지 않는다 - inputs 는
    # 순수 dict 다.
    db.close()

    return rag_service.generate_explanation(inputs, profile)
