# migrations/ — DB 스키마·데이터 변경 스크립트

`skinmatch_db` 는 팀이 같이 쓰는 **라이브** DB다. 서버는 스키마를 만들거나 고치지
않는다(`app/database.py` 가 `create_all()` 을 부르지 않는다). 데이터 구조를 바꿀
일이 생기면 여기에 스크립트를 하나 추가하고, **기존 스크립트는 고치지 않는다** —
누가 무엇을 언제 실행했는지가 기록으로 남아야 하기 때문이다.

## 공통 규칙

- 접속 정보는 `app/config.py`(=서버와 같은 `.env`)를 재사용한다. 스크립트에
  비밀번호를 다시 적지 않는다.
- 기본 동작은 **미리보기**다. 실제로 바꿀 때만 `--apply` 를 붙인다.
- 한 트랜잭션으로 묶고, 중간에 이상하면 롤백한다.
- 여러 번 실행해도 안전해야 한다(멱등성).
- 되돌릴 방법(`--rollback`)을 같이 제공한다.

## 스크립트

| 파일 | 내용 | 실행일 |
|---|---|---|
| `restore_serum_category.py` | `세럼` 카테고리 복원 + 세럼 상품 5개(`p_005`·`p_010`·`p_015`·`p_020`·`p_025`)를 `스킨(토너)` 에서 되돌림 | 2026-08-04 |

```bash
cd skinmatch-backend
python migrations/restore_serum_category.py              # 미리보기
python migrations/restore_serum_category.py --apply      # 적용
python migrations/restore_serum_category.py --rollback   # 되돌리기
```

### restore_serum_category.py 배경

원래 카테고리는 5종이었는데, 클라이언트 홈 화면이 4종만 하드코딩하고 있어서
팀원이 `~/skinmatch_project/fix_categories_to_4.py` 로 세럼을 `스킨(토너)` 에
합치고 카테고리를 삭제했다. 그래서 "스킨" 을 누르면 토너 5개와 세럼 5개가 섞여
나왔다.

이 스크립트가 DB 쪽을 되돌리고, 클라이언트 쪽은 `core/categories.py` 가 세럼을
5번째 카테고리로 노출한다. 원본 `fix_categories_to_4.py` 는 팀원의 실행 기록이라
건드리지 않았다.

**왜 참조 데이터가 깨지지 않나.** `categories.category_id` 를 참조하는 곳은
`products.category_id` 하나뿐이다. `product_ingredients`·`favorites`·
`analysis_results` 는 모두 `products.product_id` 를 참조하고 product_id 는 바뀌지
않는다. 스크립트가 실행 전후로 세 테이블의 참조 건수를 대조해 이를 확인하고,
달라지면 롤백한다.

## 주의

- 다른 팀원이 같은 DB에 붙어 있다. 카테고리 구조를 바꾸면 그 사람들 화면도 즉시
  바뀐다 - 실행 전에 팀 채널에 공유할 것.
- 클라이언트 쪽 카테고리 목록(`core/categories.py`)과 DB 의 `categories` 테이블은
  같이 맞춰야 한다. 한쪽만 바꾸면 홈 화면 버튼을 눌러도 빈 목록이 나온다.
