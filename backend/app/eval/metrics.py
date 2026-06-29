"""KPI 측정용 순수 함수 — 정답 대비 채움 정확도."""
import re


def normalize(value: str) -> str:
    """비교용 정규화: 공백·쉼표 제거 + 소문자화.

    '300 만원', '300만원', '300,만원' 을 같게 본다.
    """
    return re.sub(r"[\s,]", "", (value or "").strip()).lower()


# 통째로 '숫자(+만/억)(+단위)' 형태일 때만 수치로 인식 — 사업자번호·주소 등은 제외
_NUM_RE = re.compile(
    r"^([0-9]+(?:\.[0-9]+)?)(억|만)?(원|대|건|개|명|매|장|부|kg|g|set|ea|%)?$",
    re.IGNORECASE,
)


def to_number(value: str):
    """'300만원'→3000000, '3,000,000'→3000000, '2대'→2 등. 숫자가 아니면 None.

    값(수치)의 정확도를 표기 형식과 무관하게 채점하기 위함.
    하이픈·문자가 섞인 값(사업자번호·주소 등)은 None → 문자 비교로 폴백.
    """
    t = re.sub(r"[\s,]", "", (value or "").strip())
    m = _NUM_RE.match(t)
    if not m:
        return None
    n = float(m.group(1))
    if m.group(2) == "만":
        n *= 10_000
    elif m.group(2) == "억":
        n *= 100_000_000
    return n


def field_correct(pred: str, gold: str) -> bool:
    pn, gn = to_number(pred), to_number(gold)
    if pn is not None and gn is not None:  # 둘 다 수치면 값으로 비교(형식 무관)
        return pn == gn
    return normalize(pred) == normalize(gold)


def accuracy(pred: dict[str, str], gold: dict[str, str]) -> tuple[int, int]:
    """(정확 채움 필드 수, 전체 정답 필드 수)."""
    correct = sum(1 for name, g in gold.items() if field_correct(pred.get(name, ""), g))
    return correct, len(gold)
