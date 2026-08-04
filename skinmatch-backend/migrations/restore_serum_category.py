"""세럼 카테고리 복원 - `fix_categories_to_4.py` 가 합쳐 놓은 것을 되돌린다.

## 배경

원래 DB에는 카테고리가 5종(스킨(토너)/로션/선크림/폼클렌징/세럼)이었다. 그런데
클라이언트 홈 화면이 4종만 하드코딩하고 있어서, 팀원이 `fix_categories_to_4.py`
로 세럼 상품 5개를 `스킨(토너)` 로 옮기고 세럼 카테고리를 삭제했다.

    UPDATE products SET category_id = <스킨> WHERE category_id = <세럼>
    DELETE FROM categories WHERE category_id = <세럼>

그 결과 "스킨" 을 누르면 토너 5개와 세럼 5개가 섞여 나왔다. 이 스크립트가 그걸
되돌리고, 클라이언트 쪽은 `core/categories.py` 에 세럼을 추가해 5종을 노출한다.

원본 `fix_categories_to_4.py` 는 건드리지 않는다 - 팀원이 실행한 기록이므로
그대로 두고, 되돌리는 작업은 이 파일에서 한다.

## 안전성

`categories.category_id` 를 참조하는 곳은 `products.category_id` **하나뿐**이다
(information_schema 확인). `product_ingredients`·`favorites`·`analysis_results`
는 모두 `products.product_id` 를 참조하고 product_id 는 바뀌지 않으므로 깨질 수
없다. 그래도 실행 전후로 세 테이블의 참조 건수를 대조해서 증명한다.

## 사용법

    cd skinmatch-backend
    python migrations/restore_serum_category.py              # 미리보기(기본)
    python migrations/restore_serum_category.py --apply      # 실제 적용
    python migrations/restore_serum_category.py --rollback   # 되돌리기

접속 정보는 서버와 같은 `.env` 를 쓴다(`app/config.py`). 여러 번 실행해도
안전하다 - 이미 적용된 상태면 아무것도 바꾸지 않는다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# migrations/ 를 직접 실행해도 app 패키지를 찾도록 백엔드 루트를 얹는다.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pymysql

from app.config import settings

SERUM_CATEGORY = "세럼"
SKIN_CATEGORY = "스킨(토너)"
SERUM_PRODUCTS = ["p_005", "p_010", "p_015", "p_020", "p_025"]

# 이 상품들을 참조하는 테이블 - 실행 전후 건수가 같아야 한다.
REFERENCING = [
    ("product_ingredients", "product_id"),
    ("favorites", "product_id"),
    ("analysis_results", "product_id"),
]


def connect():
    return pymysql.connect(
        host=settings.db_host, port=settings.db_port,
        user=settings.db_user, password=settings.db_password,
        database=settings.db_name, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,   # 트랜잭션으로 묶는다
    )


def category_id(cur, name: str) -> int | None:
    cur.execute("SELECT category_id FROM categories WHERE name = %s", (name,))
    row = cur.fetchone()
    return row["category_id"] if row else None


def reference_counts(cur) -> dict:
    """세럼 상품 5개를 참조하는 건수. category_id 를 바꿔도 변하지 않아야 한다."""
    ph = ", ".join(["%s"] * len(SERUM_PRODUCTS))
    out = {}
    for table, col in REFERENCING:
        cur.execute(f"SELECT COUNT(*) AS c FROM {table} WHERE {col} IN ({ph})", SERUM_PRODUCTS)
        out[table] = cur.fetchone()["c"]
    return out


def snapshot(cur) -> None:
    cur.execute(
        "SELECT c.category_id, c.name, COUNT(p.product_id) AS cnt "
        "FROM categories c LEFT JOIN products p ON p.category_id = c.category_id "
        "GROUP BY c.category_id, c.name ORDER BY c.category_id"
    )
    print("  카테고리 현황:")
    for r in cur.fetchall():
        print(f"    {r['category_id']:>3}  {r['name']:<12} {r['cnt']}개")

    ph = ", ".join(["%s"] * len(SERUM_PRODUCTS))
    cur.execute(
        f"SELECT p.product_id, p.name, c.name AS cname FROM products p "
        f"LEFT JOIN categories c ON c.category_id = p.category_id "
        f"WHERE p.product_id IN ({ph}) ORDER BY p.product_id",
        SERUM_PRODUCTS,
    )
    print("  세럼 상품 5개 현재 배정:")
    for r in cur.fetchall():
        print(f"    {r['product_id']}  {r['name']:<22} -> {r['cname']}")


def verify_targets(cur) -> bool:
    """대상 상품이 실제로 이름이 '세럼' 으로 끝나는지 확인한다.

    상품 데이터가 바뀌어 엉뚱한 상품을 옮기는 사고를 막는다.
    """
    ph = ", ".join(["%s"] * len(SERUM_PRODUCTS))
    cur.execute(f"SELECT product_id, name FROM products WHERE product_id IN ({ph})",
                SERUM_PRODUCTS)
    rows = cur.fetchall()
    if len(rows) != len(SERUM_PRODUCTS):
        found = {r["product_id"] for r in rows}
        print(f"  [중단] 없는 상품이 있습니다: {sorted(set(SERUM_PRODUCTS) - found)}")
        return False
    bad = [r["product_id"] for r in rows if not r["name"].strip().endswith("세럼")]
    if bad:
        print(f"  [중단] 이름이 '세럼' 으로 끝나지 않는 상품이 대상에 있습니다: {bad}")
        return False
    return True


def apply(cur, dry_run: bool) -> None:
    serum_id = category_id(cur, SERUM_CATEGORY)
    skin_id = category_id(cur, SKIN_CATEGORY)
    if skin_id is None:
        print(f"  [중단] '{SKIN_CATEGORY}' 카테고리를 찾을 수 없습니다.")
        return

    if serum_id is not None:
        print(f"  '{SERUM_CATEGORY}' 카테고리가 이미 있습니다 (category_id={serum_id}). INSERT 생략.")
    elif dry_run:
        print(f"  [예정] INSERT INTO categories (name) VALUES ('{SERUM_CATEGORY}')")
        serum_id = "<새 id>"
    else:
        cur.execute("INSERT INTO categories (name) VALUES (%s)", (SERUM_CATEGORY,))
        serum_id = cur.lastrowid
        print(f"  '{SERUM_CATEGORY}' 카테고리 생성 (category_id={serum_id})")

    ph = ", ".join(["%s"] * len(SERUM_PRODUCTS))
    if dry_run:
        cur.execute(
            f"SELECT COUNT(*) AS c FROM products "
            f"WHERE product_id IN ({ph}) AND category_id = %s",
            (*SERUM_PRODUCTS, skin_id),
        )
        n = cur.fetchone()["c"]
        print(f"  [예정] UPDATE products SET category_id={serum_id} "
              f"WHERE product_id IN (...)  -> {n}개 변경 예정")
        return

    cur.execute(
        f"UPDATE products SET category_id = %s WHERE product_id IN ({ph})",
        (serum_id, *SERUM_PRODUCTS),
    )
    print(f"  상품 {cur.rowcount}개를 '{SERUM_CATEGORY}'(category_id={serum_id}) 로 이동")


def rollback(cur, dry_run: bool) -> None:
    serum_id = category_id(cur, SERUM_CATEGORY)
    skin_id = category_id(cur, SKIN_CATEGORY)
    if serum_id is None:
        print(f"  '{SERUM_CATEGORY}' 카테고리가 없습니다. 이미 되돌려진 상태입니다.")
        return
    if skin_id is None:
        print(f"  [중단] '{SKIN_CATEGORY}' 카테고리를 찾을 수 없습니다.")
        return

    if dry_run:
        cur.execute("SELECT COUNT(*) AS c FROM products WHERE category_id = %s", (serum_id,))
        print(f"  [예정] 상품 {cur.fetchone()['c']}개를 '{SKIN_CATEGORY}' 로 되돌리고 "
              f"'{SERUM_CATEGORY}' 카테고리 삭제")
        return

    cur.execute("UPDATE products SET category_id = %s WHERE category_id = %s",
                (skin_id, serum_id))
    print(f"  상품 {cur.rowcount}개를 '{SKIN_CATEGORY}' 로 되돌림")
    cur.execute("DELETE FROM categories WHERE category_id = %s", (serum_id,))
    print(f"  '{SERUM_CATEGORY}' 카테고리 삭제 ({cur.rowcount}행)")


def main() -> int:
    parser = argparse.ArgumentParser(description="세럼 카테고리 복원/되돌리기")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true", help="실제로 적용한다")
    group.add_argument("--rollback", action="store_true", help="적용을 되돌린다")
    args = parser.parse_args()

    dry_run = not (args.apply or args.rollback)
    mode = "되돌리기" if args.rollback else "적용"
    print(f"대상 DB : {settings.db_summary}")
    print(f"동작    : {mode}{' (미리보기 - 아무것도 바꾸지 않는다)' if dry_run else ''}\n")

    conn = connect()
    try:
        with conn.cursor() as cur:
            print("[실행 전]")
            snapshot(cur)
            before = reference_counts(cur)
            print(f"  참조 건수: {before}\n")

            if not verify_targets(cur):
                conn.rollback()
                return 1

            print(f"[{mode}]")
            if args.rollback:
                rollback(cur, dry_run)
            else:
                apply(cur, dry_run)

            if dry_run:
                conn.rollback()
                print("\n미리보기라서 롤백했습니다. 실제로 바꾸려면 --apply 를 붙이세요.")
                return 0

            after = reference_counts(cur)
            if after != before:
                conn.rollback()
                print(f"\n[중단] 참조 건수가 달라졌습니다. 롤백했습니다.\n"
                      f"  before={before}\n  after ={after}")
                return 1

        conn.commit()
        with conn.cursor() as cur:
            print("\n[실행 후]")
            snapshot(cur)
            print(f"  참조 건수: {reference_counts(cur)}  (실행 전과 동일)")
        print("\n완료.")
        return 0
    except Exception as e:
        conn.rollback()
        print(f"\n[오류] 롤백했습니다: {e}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
