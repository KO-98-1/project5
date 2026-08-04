"""매칭 점수·근거 문구를 서버에서 받아 오는 얇은 클라이언트.

계산 로직은 이 파일에서 서버로 옮겼다.

    이 파일이 하던 일                          지금 있는 곳
    ------------------------------------------------------------------------
    compute_score()  (MySQL 조인 + 점수 공식)   skinmatch-backend/app/services/rag_service.py
    get_context_explanation()  (Chroma 검색)    skinmatch-backend/app/services/vectorstore.py
    generate_*_text()  (Ollama EXAONE 호출)     skinmatch-backend/app/services/llm.py
    get_db_connection()  (pymysql 직접 접속)    skinmatch-backend/app/database.py

왜 옮겼나: 예전에는 이 모듈을 import 한 프로세스마다 MySQL·Chroma·Ollama 에
직접 붙었다. 그래서 앱을 돌리는 팀원 모두가 DB 비밀번호, chroma_db/ 사본
(sqlite 파일이 GitHub 100MB 제한 초과), Ollama 모델을 각자 갖춰야 했다. 지금은
서버 한 대만 갖추면 된다. 자세한 배경은 docs/ARCHITECTURE.md 참고.

점수 공식(기본 50 + 긍정비율×40 − 주의비율×30)과 프롬프트의 근거-제한 규칙은
그대로 옮겨졌다 - 옮기면서 바꾼 것은 rag_service.py 주석에 적어 뒀다.

## 사용법

    from rag import retriever

    token = retriever.login("test01", "비밀번호")
    result = retriever.analyze("p_001", token)
    print(result["score"], result["reason_text"])

## 단독 실행 (RAG 결과 눈으로 확인)

    python rag/retriever.py --product p_001 --login test01 --password ****

`compute_score(product_id, concerns)` 처럼 고민 목록을 임의로 넘기는 함수는
없어졌다. 서버는 점수를 낼 때 고민 목록을 인증된 사용자의 피부 프로필에서
가져온다(임의의 고민으로 남의 점수를 계산할 수 없게). 다른 고민으로 시험해
보려면 프로필을 바꾼 뒤 다시 부르면 된다 - update_profile() 참고.
"""
from __future__ import annotations

import json
import os

from dotenv import load_dotenv

load_dotenv()

API_BASE = os.getenv("SKINMATCH_API_BASE", "http://127.0.0.1:8000").rstrip("/")

# 점수 조회는 빠르고, 문구 생성은 로컬 LLM 이라 수 초~수십 초 걸린다.
TIMEOUT = float(os.getenv("SKINMATCH_API_TIMEOUT", "10"))
LLM_TIMEOUT = float(os.getenv("SKINMATCH_LLM_TIMEOUT", "300"))


class ApiError(RuntimeError):
    """서버가 요청을 거절했거나 접속이 안 될 때."""


def _request(method: str, path: str, token: str | None = None,
             payload: dict | None = None, timeout: float | None = None) -> dict:
    import requests

    try:
        response = requests.request(
            method, f"{API_BASE}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {token}"} if token else {},
            timeout=timeout or TIMEOUT,
        )
    except requests.RequestException as e:
        raise ApiError(
            f"서버({API_BASE})에 접속할 수 없습니다: {e}\n"
            "먼저 서버를 띄우세요: cd skinmatch-backend && python main.py"
        ) from e

    if not response.ok:
        detail = ""
        try:
            detail = response.json().get("detail", "")
        except ValueError:
            detail = (response.text or "")[:200]
        raise ApiError(f"{method} {path} -> {response.status_code} {detail}")

    return response.json()


def login(login_id: str, password: str) -> str:
    """access_token 을 돌려준다. 실패하면 ApiError."""
    data = _request("POST", "/api/auth/login",
                    payload={"login_id": login_id, "password": password})
    return data["access_token"]


def get_profile(token: str) -> dict:
    """서버에 저장된 내 피부 프로필."""
    return _request("GET", "/api/users/me", token=token).get("profile", {})


def update_profile(token: str, profile: dict) -> dict:
    """피부 프로필 저장. 점수는 이 프로필의 concerns 를 기준으로 계산된다."""
    payload = {
        "gender": profile.get("gender"),
        "age_group": profile.get("age_group"),
        "skin_type": profile.get("skin_type"),
        "concerns": profile.get("concerns") or [],
        "external_factors": profile.get("external_factors") or [],
    }
    return _request("PUT", "/api/users/me/profile", token=token, payload=payload)


def get_score(product_id: str, token: str) -> dict:
    """점수 + 매칭 성분. MySQL 만 보므로 빠르다.

    반환: {score, concern_summary, positive_ingredients, caution_ingredients,
           caution_note, total_ingredients, ...}
    """
    return _request("POST", f"/api/products/{product_id}/analysis", token=token)


def get_explanation(product_id: str, token: str) -> dict:
    """Chroma 근거 검색 + LLM 문구 생성. 수 초 걸린다.

    반환: {reason_text, caution_text, extra_context, disclaimer, ...}
    """
    return _request("POST", f"/api/products/{product_id}/analysis/explain",
                    token=token, timeout=LLM_TIMEOUT)


def analyze(product_id: str, token: str) -> dict:
    """점수와 문구를 한 번에 - 예전 analyze() 와 같은 모양의 dict 를 돌려준다."""
    score = get_score(product_id, token)
    explanation = get_explanation(product_id, token)
    return {
        "score": score.get("score"),
        "positive_ingredients": score.get("positive_ingredients", []),
        "caution_ingredients": score.get("caution_ingredients", []),
        "reason_text": explanation.get("reason_text", ""),
        "caution_text": explanation.get("caution_text", ""),
        "extra_context": explanation.get("extra_context", []),
        "disclaimer": explanation.get("disclaimer", ""),
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="서버의 매칭 분석 결과를 확인한다 (RAG 결과 눈으로 보기)")
    parser.add_argument("--product", default="p_001", help="제품 id (기본 p_001)")
    parser.add_argument("--login", required=True, help="로그인 아이디 또는 이메일")
    parser.add_argument("--password", required=True)
    parser.add_argument("--concerns", nargs="*",
                        help="이 고민으로 프로필을 덮어쓰고 채점한다 (예: --concerns 모공 미백)")
    args = parser.parse_args()

    try:
        token = login(args.login, args.password)
        if args.concerns:
            profile = get_profile(token)
            profile["concerns"] = args.concerns
            update_profile(token, profile)
            print(f"프로필의 고민을 {args.concerns} 로 바꿨습니다.\n")
        print(f"프로필: {json.dumps(get_profile(token), ensure_ascii=False)}\n")
        result = analyze(args.product, token)
    except ApiError as e:
        print(e)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
