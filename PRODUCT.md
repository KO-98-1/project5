# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Note: runtime is a Qt/PySide6 desktop application (custom-drawn widgets styled via `style.qss`), not a browser — but no native OS design language (iOS/Android HIG) applies, so it is recorded as `web` for design-guidance purposes. Confirmed final form is desktop, with a deliberately mobile-proportioned window (420×760), not a mobile OS build.

## Users

Korean consumers choosing skincare products who want to check a product against their own skin profile before buying, rather than researching ingredients themselves. They provide gender, age group, skin type (single-select: 건성/지성/복합성/민감성), skin concerns (multi-select: 모공/여드름/미백/주름/붉어짐), and external factors (계절적요인/스트레스/생활습관).

## Product Purpose

스킨매치 (SkinMatch) analyzes a product's ingredient list against the user's personal skin profile and returns a match score plus specific ingredients that help or warrant caution, so the user can judge fit without manually researching each ingredient. Success is a user trusting the score enough to act on it (buy, favorite, or avoid) instead of falling back to generic reviews or sales rank.

## Positioning

Confirmed differentiator: a personalized, profile-based match score where each flagged ingredient's benefit or caution is backed by a cited scientific source (PMID/DOI), not just an ingredient list or aggregate reviews/sales-rank comparison. Scope not yet decided: whether the citation pipeline covers all products/ingredients at launch or a curated subset (see Evidence on Hand).

## Operating Context

- Core flow: browse categories → sort/filter product list (가격 높은/낮은순, 판매 많은/적은순) → open product detail → see match score, matched positive ingredients with reason + citation, and caution note (if any) → optionally favorite (heart toggle).
- Guest users can browse everything but see a login prompt in place of the match score on product detail.
- Login/signup captures the skin profile (chip-based multi/single select); 내 정보 (My Info) lets a logged-in user review their profile tags, edit them, view favorites, and log out.
- Talks to a FastAPI backend at `127.0.0.1:8000` (not yet built). Every API call falls back transparently to local mock data (`mock_data.py`) on failure/timeout — this is deliberate so the UI needs no code changes once the real backend ships.

## Capabilities and Constraints

- Auth is currently demo-only: login/signup fall back to a fixed mock token when the backend is unreachable. Not a security boundary to design around yet.
- Match score, concern summary, positive-ingredient reasons, and caution notes are only shown to logged-in users.
- Favorites are tracked client-side by product ID and mirrored to the backend when available.
- Undecided: full scope of the evidence-citation pipeline (see Positioning).

## Brand Commitments

Product name: 스킨매치 (SkinMatch). All observed UI copy is Korean; no bilingual/i18n requirement has been confirmed.

## Evidence on Hand

`mock_data.py` contains a small hand-authored product/ingredient catalog (4 products, 4 categories) with one fully worked ingredient analysis (product `p_001`) citing real-looking academic sources (PMID, DOI). This is demo-scale placeholder data, not a real dataset — future work must not assume it generalizes to all products or that citations exist for every ingredient until the real backend/data pipeline lands. No customer testimonials, press, or case studies exist.

## Product Principles

1. Personalization over generic listing — every product view answers "how does this match me," not just a spec sheet.
2. Evidence-backed claims — ingredient benefit/caution claims should be traceable to a citation, not vague marketing language.
3. Graceful backend absence — mock-data fallback must stay invisible to the user; the UI never exposes backend downtime.
4. Low-friction profile capture — collecting the skin profile should feel like a few taps on chips, not filling out a form.
