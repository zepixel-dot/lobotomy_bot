import json
import random
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

BASE_URL = "https://namu.wiki"
ROOT_URL = "https://namu.wiki/w/Lobotomy%20Corporation/%ED%99%98%EC%83%81%EC%B2%B4"
GRADES = ["ZAYIN", "TETH", "HE", "WAW", "ALEPH"]
RISKS = ["RED", "WHITE", "BLACK", "PALE"]
WORK_TYPES = ["본능", "통찰", "애착", "억압"]
TOOL_TYPES = ["단발형", "장착형", "지속형"]
MISSING_VALUE = "정보 없음"

UNRELEASED_KEYWORDS = [
    "미등장",
    "미출시",
    "미구현",
    "더미",
    "dummy",
    "unreleased",
    "삭제된 환상체",
    "미사용",
]

ROMAN_TO_NUM = {
    "Ⅰ": "1", "Ⅱ": "2", "Ⅲ": "3", "Ⅳ": "4", "Ⅴ": "5",
    "I": "1", "II": "2", "III": "3", "IV": "4", "V": "5",
}

RESISTANCE_PATTERN = re.compile(
    r"(?:[가-힣]+\s*)?\(\s*x?\s*-?[0-9.]+\s*\)|직원\s*스탯을\s*따름",
    re.IGNORECASE,
)

EFFICIENCY_VALUE_PATTERN = re.compile(
    r"(?:매우\s*높음|높음|보통|낮음|매우\s*낮음)\s*(?:\(\s*[0-9]+(?:\.[0-9]+)?%\s*\))?|[0-9]+(?:\.[0-9]+)?%",
)

SECTION_OR_LABEL_WORDS = {
    "환상체 이름", "식별 코드", "작업 중 피해량", "탈출 여부",
    "클리포트 카운터", "최대 E-Box", "획득 확률", "흭득 확률",
    "착용 효과", "착용 부위", "착용 모습", "공격 유형", "무기 등급",
    "방어구 등급", "피해량", "공격 속도", "사거리", "제조 비용",
    "최대 제조 가능 수량", "장착 요구 조건", "추가 효과", "속성 방어",
    "작업 효율", "탈출 시 방어 유형", "이름", "세부설명", "장비",
    "E.G.O GIFT", "무기 (E.G.O Weapon)", "방어구 (E.G.O Suit)",
    "위험 등급", "기분 구간", "유형", "도구 유형", "사용 방법",
}


def empty_work_levels() -> dict[str, str]:
    return {f"{i}단계": MISSING_VALUE for i in range(1, 6)}


def empty_abnormality_schema(grade: str = "", source_url: str = "") -> dict:
    return {
        "분류": "일반",
        "등급": grade or MISSING_VALUE,
        "출처_URL": source_url or MISSING_VALUE,
        "환상체 이름": MISSING_VALUE,
        "식별 코드": MISSING_VALUE,
        "이미지_URL": MISSING_VALUE,
        "이미지_경로": MISSING_VALUE,
        "작업 중 피해량": MISSING_VALUE,
        "탈출 여부": MISSING_VALUE,
        "클리포트 카운터": MISSING_VALUE,
        "최대 E-Box": MISSING_VALUE,
        "작업 효율": {
            "본능": empty_work_levels(),
            "통찰": empty_work_levels(),
            "애착": empty_work_levels(),
            "억압": empty_work_levels(),
        },
        "탈출 시 방어 유형": {
            "RED": MISSING_VALUE,
            "WHITE": MISSING_VALUE,
            "BLACK": MISSING_VALUE,
            "PALE": MISSING_VALUE,
        },
        "환상체 관리 방법": {},
        "장비": {
            "E.G.O GIFT": {
                "획득 확률": MISSING_VALUE,
                "착용 효과": MISSING_VALUE,
                "착용 모습": MISSING_VALUE,
                "이미지_URL": MISSING_VALUE,
                "이미지_경로": MISSING_VALUE,
            },
            "무기 (E.G.O Weapon)": {
                "이름": MISSING_VALUE,
                "공격 유형": MISSING_VALUE,
                "무기 등급": MISSING_VALUE,
                "피해량": MISSING_VALUE,
                "공격 속도": MISSING_VALUE,
                "사거리": MISSING_VALUE,
                "제조 비용": MISSING_VALUE,
                "장착 요구 조건": MISSING_VALUE,
                "추가 효과": MISSING_VALUE,
                "이미지_URL": MISSING_VALUE,
                "이미지_경로": MISSING_VALUE,
            },
            "방어구 (E.G.O Suit)": {
                "이름": MISSING_VALUE,
                "방어구 등급": MISSING_VALUE,
                "제조 비용": MISSING_VALUE,
                "장착 요구 조건": MISSING_VALUE,
                "추가 효과": MISSING_VALUE,
                "속성 방어": {
                    "RED": MISSING_VALUE,
                    "WHITE": MISSING_VALUE,
                    "BLACK": MISSING_VALUE,
                    "PALE": MISSING_VALUE,
                },
                "이미지_URL": MISSING_VALUE,
                "이미지_경로": MISSING_VALUE,
            },
        },
    }


def empty_tool_abnormality_schema(grade: str = "", source_url: str = "") -> dict:
    return {
        "분류": "도구형",
        "등급": grade or MISSING_VALUE,
        "출처_URL": source_url or MISSING_VALUE,
        "환상체 이름": MISSING_VALUE,
        "식별 코드": MISSING_VALUE,
        "도구 유형": MISSING_VALUE,
        "이미지_URL": MISSING_VALUE,
        "이미지_경로": MISSING_VALUE,
        "사용 방법 및 효과": [],
    }


def has_value(val: str) -> bool:
    return bool(val and str(val).strip() and str(val).strip() != MISSING_VALUE)


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<([^>\n]+)=None>", r"<\1>", text)
    text = re.sub(r"\s*=\s*None\b", "", text)
    text = re.sub(r"\[[0-9a-zA-Z가-힣\s]+\]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]', "_", name).strip()
    cleaned = cleaned.rstrip(". ")
    return cleaned or "unknown"


def normalize_image_url(src: str) -> str:
    if not src:
        return ""
    src = src.strip()
    if src.startswith("data:"):
        return ""
    if src.startswith("//"):
        return "https:" + src
    if src.startswith("/"):
        return urljoin(BASE_URL, src)
    return src


def _parse_int(val: str | None) -> int | None:
    if not val:
        return None
    m = re.search(r"(\d+)", str(val))
    return int(m.group(1)) if m else None


def get_valid_img_url(img, min_size: int = 35) -> tuple[str, int]:
    """실제 로드된 이미지 URL과 면적(w*h)을 반환합니다. 작은 아이콘/SVG/더미는 제외합니다."""
    raw_src = (
        img.get("data-real-src")
        or img.get("data-src")
        or img.get("src")
        or ""
    )
    url = normalize_image_url(raw_src)
    if not url:
        return "", 0

    lower = url.lower()
    if lower.endswith(".svg") or "namu.wiki/w/" in lower:
        return "", 0

    w = _parse_int(img.get("data-real-w")) or _parse_int(img.get("width"))
    h = _parse_int(img.get("data-real-h")) or _parse_int(img.get("height"))

    if (w is not None and w < min_size) or (h is not None and h < min_size):
        return "", 0

    area = (w or 100) * (h or 100)
    return url, area


def extract_best_image_from_rows(
    rows: list,
    exclude_urls: set[str] | None = None,
    min_size: int = 35,
) -> str:
    """행 목록의 직접 셀에서 아이콘과 중복 URL을 제외하고 가장 큰 본체 이미지 URL을 반환합니다."""
    exclude = exclude_urls or set()
    primary: list[tuple[int, str]] = []
    fallback: list[tuple[int, str]] = []

    for tr in rows:
        for cell in tr.find_all(["th", "td"], recursive=False):
            if cell.find("table") is not None:
                continue
            cell_text = clean_text(cell.get_text(" ", strip=True))
            for img in cell.find_all("img"):
                url, area = get_valid_img_url(img, min_size=min_size)
                if not url or url in exclude:
                    continue
                if not cell_text or cell.get("rowspan"):
                    primary.append((area, url))
                else:
                    fallback.append((area, url))

    if primary:
        primary.sort(key=lambda x: x[0], reverse=True)
        return primary[0][1]
    if fallback:
        fallback.sort(key=lambda x: x[0], reverse=True)
        return fallback[0][1]
    return ""


def extract_abnormality_image_url(table) -> str:
    return extract_best_image_from_rows(get_direct_rows(table), min_size=50)


def download_image(
    context,
    img_url: str,
    save_dir: Path,
    filename_stem: str,
    overwrite: bool = True,
) -> str:
    if not has_value(img_url):
        return MISSING_VALUE

    save_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = sanitize_filename(filename_stem)

    path_ext = Path(urlparse(img_url).path).suffix.lower()
    if path_ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        path_ext = ".webp"

    target_path = save_dir / f"{safe_stem}{path_ext}"
    if not overwrite and target_path.exists() and target_path.stat().st_size > 0:
        return str(target_path)

    try:
        resp = context.request.get(
            img_url,
            headers={"Referer": "https://namu.wiki/"},
            timeout=30000,
        )
        if resp.ok:
            content_type = resp.headers.get("content-type", "").lower()
            if "png" in content_type:
                ext = ".png"
            elif "jpeg" in content_type or "jpg" in content_type:
                ext = ".jpg"
            elif "gif" in content_type:
                ext = ".gif"
            elif "webp" in content_type:
                ext = ".webp"
            else:
                ext = path_ext

            target_path = save_dir / f"{safe_stem}{ext}"
            target_path.write_bytes(resp.body())
            return str(target_path)
        else:
            print(f"[WARN] 이미지 다운로드 실패 ({resp.status}): {img_url}")
    except Exception as e:
        print(f"[WARN] 이미지 다운로드 예외 ({safe_stem}): {e}")

    return MISSING_VALUE


def get_cell_text_with_img_alt(cell) -> str:
    txt = clean_text(cell.get_text(" ", strip=True))
    if txt:
        return txt
    alts = [clean_text(img.get("alt", "")) for img in cell.find_all("img") if img.get("alt")]
    return " ".join(a for a in alts if a)


def is_label_or_section(val: str) -> bool:
    s = clean_text(val)
    if not s:
        return True
    if s in SECTION_OR_LABEL_WORDS or s.upper() in RISKS or s in WORK_TYPES:
        return True
    if any(tag in s for tag in ["E.G.O Suit", "E.G.O Weapon", "E.G.O GIFT"]):
        return True
    return False


def is_unreleased_abnormality(*texts: str) -> bool:
    combined = " ".join(t for t in texts if t).lower()
    if not combined.strip():
        return False
    return any(kw.lower() in combined for kw in UNRELEASED_KEYWORDS)


def extract_resistance_value(text: str) -> str:
    m = RESISTANCE_PATTERN.search(clean_text(text))
    return clean_text(m.group(0)) if m else ""


def normalize_level_number(token: str) -> str | None:
    t = clean_text(token).upper()
    if t in ROMAN_TO_NUM:
        return ROMAN_TO_NUM[t]
    m = re.fullmatch(r"([1-5])\s*(?:등급|단계)?", t)
    if m:
        return m.group(1)
    m2 = re.fullmatch(r"(Ⅰ|Ⅱ|Ⅲ|Ⅳ|Ⅴ|I|II|III|IV|V)\s*(?:등급|단계)?", t)
    if m2:
        return ROMAN_TO_NUM.get(m2.group(1))
    return None


def get_direct_rows(table) -> list:
    return [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]


def build_table_grid(table) -> list[list[str]]:
    grid: dict[tuple[int, int], str] = {}
    max_r = -1
    max_c = -1

    for r_idx, tr in enumerate(get_direct_rows(table)):
        c_idx = 0
        for cell in tr.find_all(["th", "td"], recursive=False):
            while (r_idx, c_idx) in grid:
                c_idx += 1

            text = get_cell_text_with_img_alt(cell)
            try:
                rowspan = max(1, int(cell.get("rowspan", 1)))
            except (ValueError, TypeError):
                rowspan = 1
            try:
                colspan = max(1, int(cell.get("colspan", 1)))
            except (ValueError, TypeError):
                colspan = 1

            for dr in range(rowspan):
                for dc in range(colspan):
                    rr, cc = r_idx + dr, c_idx + dc
                    grid[(rr, cc)] = text
                    max_r = max(max_r, rr)
                    max_c = max(max_c, cc)

            c_idx += colspan

    if max_r < 0 or max_c < 0:
        return []
    return [[grid.get((r, c), "") for c in range(max_c + 1)] for r in range(max_r + 1)]


def extract_level_and_eff_from_segment(segment: list[str], w_type: str) -> tuple[str | None, str | None]:
    found_lvl = None
    found_eff = None
    for cell_text in segment:
        if not cell_text or cell_text == w_type:
            continue
        if found_lvl is None:
            lvl_cand = normalize_level_number(cell_text)
            if lvl_cand:
                found_lvl = lvl_cand
                continue
        if found_eff is None:
            m_eff = EFFICIENCY_VALUE_PATTERN.search(cell_text)
            if m_eff:
                found_eff = clean_text(m_eff.group(0))
    return found_lvl, found_eff


def parse_work_efficiency(table, work_eff_dict: dict) -> None:
    grid = build_table_grid(table)
    if not grid:
        return

    flat = " ".join(" ".join(row) for row in grid)
    if not EFFICIENCY_VALUE_PATTERN.search(flat):
        return
    if "E.G.O GIFT" in flat or "착용 효과" in flat or "환상체 관리 방법" in flat:
        return

    for r_idx, row in enumerate(grid):
        work_positions: list[tuple[int, str]] = []
        for c_idx, cell_text in enumerate(row):
            for w in WORK_TYPES:
                if cell_text == w or re.fullmatch(rf"{w}\s*작업?", cell_text):
                    if not work_positions or work_positions[-1][1] != w:
                        work_positions.append((c_idx, w))
                    break

        if not work_positions:
            continue

        for idx_pos, (start_c, w_type) in enumerate(work_positions):
            end_c = work_positions[idx_pos + 1][0] if idx_pos + 1 < len(work_positions) else len(row)
            lvl_dict = work_eff_dict[w_type]

            anchor_lvl, anchor_eff = extract_level_and_eff_from_segment(row[start_c + 1 : end_c], w_type)
            if anchor_lvl and anchor_eff and not has_value(lvl_dict[f"{anchor_lvl}단계"]):
                lvl_dict[f"{anchor_lvl}단계"] = anchor_eff

            offsets = [-1, -2, -3, -4] if anchor_lvl == "5" else [1, 2, 3, 4]

            for dr in offsets:
                rr = r_idx + dr
                if rr < 0 or rr >= len(grid):
                    break
                cur_row = grid[rr]

                if start_c < len(cur_row):
                    cur_head = cur_row[start_c]
                    if cur_head in WORK_TYPES and cur_head != w_type:
                        break

                found_lvl, found_eff = extract_level_and_eff_from_segment(cur_row[start_c + 1 : end_c], w_type)
                if not found_lvl or not found_eff:
                    found_lvl, found_eff = extract_level_and_eff_from_segment(cur_row[start_c:end_c], w_type)

                if found_lvl and found_eff and not has_value(lvl_dict[f"{found_lvl}단계"]):
                    lvl_dict[f"{found_lvl}단계"] = found_eff


def parse_escape_defense(table, target_dict: dict) -> None:
    rows = get_direct_rows(table)
    if not rows:
        return

    header_idx = None
    for idx, tr in enumerate(rows):
        row_txt = clean_text(tr.get_text(" ", strip=True))
        if "탈출 시 방어" in row_txt or "방어 유형" in row_txt:
            header_idx = idx
            break

    if header_idx is None:
        return

    ordered_vals: list[str] = []
    for tr in rows[header_idx : header_idx + 5]:
        row_txt = clean_text(tr.get_text(" ", strip=True))
        if tr is not rows[header_idx] and any(
            stop in row_txt for stop in ["작업 효율", "장비", "E.G.O", "환상체 기록", "환상체 관리 방법"]
        ):
            break

        for cell in tr.find_all(["th", "td"], recursive=False):
            cell_txt = clean_text(cell.get_text(" ", strip=True))
            matches = RESISTANCE_PATTERN.findall(cell_txt)
            for m in matches:
                val = clean_text(m)
                if val:
                    ordered_vals.append(val)

        if len(ordered_vals) >= 4:
            break

    if len(ordered_vals) >= 4:
        for risk, val in zip(RISKS, ordered_vals[:4]):
            if not has_value(target_dict[risk]):
                target_dict[risk] = val
        return

    if len(ordered_vals) == 1:
        for risk in RISKS:
            if not has_value(target_dict[risk]):
                target_dict[risk] = ordered_vals[0]
        return

    parse_resistances_from_table(table, target_dict)


def parse_resistances_from_table(table, target_dict: dict) -> None:
    grid = build_table_grid(table)
    if not grid:
        return

    for r_idx, row in enumerate(grid):
        for c_idx, cell_text in enumerate(row):
            upper = cell_text.upper()
            for risk in RISKS:
                if not re.search(rf"(?<![A-Z]){risk}(?![A-Z])", upper):
                    continue
                if has_value(target_dict[risk]):
                    continue

                same_cell_val = extract_resistance_value(cell_text)
                if same_cell_val:
                    target_dict[risk] = same_cell_val
                    continue

                for dc in range(1, 5):
                    if c_idx + dc < len(row):
                        nxt = row[c_idx + dc]
                        if any(re.search(rf"(?<![A-Z]){r}(?![A-Z])", nxt.upper()) for r in RISKS if r != risk):
                            break
                        right_val = extract_resistance_value(nxt)
                        if right_val:
                            target_dict[risk] = right_val
                            break
                if has_value(target_dict[risk]):
                    continue

                for dr in range(1, 5):
                    if r_idx + dr < len(grid) and c_idx < len(grid[r_idx + dr]):
                        below_val = extract_resistance_value(grid[r_idx + dr][c_idx])
                        if below_val:
                            target_dict[risk] = below_val
                            break


def is_header_table(table) -> tuple[bool, str, str]:
    t_text = clean_text(table.get_text(" ", strip=True))
    if not t_text:
        return False, "", ""

    if any(
        bad in t_text
        for bad in ["환상체 관리 방법", "환상체 기록", "환상체 작업 로그", "보기 · 닫기"]
    ):
        return False, "", ""

    cell_texts = {
        clean_text(c.get_text(" ", strip=True))
        for tr in get_direct_rows(table)
        for c in tr.find_all(["th", "td"], recursive=False)
    }
    if "식별 코드" not in cell_texts:
        return False, "", ""
    if not ({"최대 E-Box", "작업 중 피해량", "탈출 여부", "클리포트 카운터"} & cell_texts):
        return False, "", ""

    code_m = re.search(
        r"식별\s*코드\s*([A-Za-z0-9_\-!.?\s]+?)(?=\s+작업\s*중\s*피해량|\s+탈출\s*여부|\s+클리포트|\s+최대\s*E-Box|$)",
        t_text,
    )
    code = clean_text(code_m.group(1)) if code_m else ""
    head = clean_text(re.split(r"기분\s*구간|위험\s*등급|식별\s*코드", t_text)[0])
    name = re.sub(r"\s*\([^)]*\)\s*$", "", head).strip() if head and len(head) <= 80 else ""
    return True, name, code


def is_tool_header_table(table) -> tuple[bool, str, str, str]:
    """도구형 환상체 기본 정보 표인지 판별하고 (여부, 이름, 식별코드, 도구유형)을 반환합니다."""
    t_text = clean_text(table.get_text(" ", strip=True))
    if not t_text:
        return False, "", "", ""

    if any(
        bad in t_text
        for bad in ["환상체 관리 방법", "환상체 기록", "환상체 작업 로그", "보기 · 닫기"]
    ):
        return False, "", "", ""

    cell_texts = {
        clean_text(c.get_text(" ", strip=True))
        for tr in get_direct_rows(table)
        for c in tr.find_all(["th", "td"], recursive=False)
    }
    if "식별 코드" not in cell_texts:
        return False, "", "", ""

    if {"최대 E-Box", "작업 중 피해량", "탈출 여부", "클리포트 카운터"} & cell_texts:
        return False, "", "", ""

    code_m = re.search(
        r"식별\s*코드\s*([A-Za-z0-9_\-!.?\s]+?)(?=\s+유형|\s+도구\s*유형|\s+위험\s*등급|\s+단발형|\s+장착형|\s+지속형|$)",
        t_text,
    )
    code = clean_text(code_m.group(1)) if code_m else ""

    head = clean_text(re.split(r"위험\s*등급|식별\s*코드|도구\s*유형|유형", t_text)[0])
    name = re.sub(r"\s*\([^)]*\)\s*$", "", head).strip() if head and len(head) <= 80 else ""

    tool_type = ""
    for tt in TOOL_TYPES:
        if tt in t_text:
            tool_type = tt
            break

    return True, name, code, tool_type


def parse_tool_table_into_record(
    table,
    record: dict,
    usage_list: list[str],
) -> None:
    """도구형 환상체의 기본 정보 및 사용법만 추출합니다 (기록 제외)."""
    if table.find("table") is not None:
        return

    rows = get_direct_rows(table)
    if not rows:
        return

    t_text = clean_text(table.get_text(" ", strip=True))
    is_log_table = "환상체 기록" in t_text or "관찰 기록" in t_text
    is_usage_table = any(
        kw in t_text for kw in ["사용 방법", "사용법", "도구 사용", "관리 방법", "효과"]
    )

    # 기록만 있는 표는 건너뜀
    if is_log_table and not is_usage_table:
        return

    mode: str | None = "usage" if is_usage_table else None
    level_col: int | None = None
    usage_col: int | None = None

    for tr in rows:
        raw_cells = [
            get_cell_text_with_img_alt(c)
            for c in tr.find_all(["th", "td"], recursive=False)
        ]
        cells = [c for c in raw_cells if c]
        if not cells:
            continue

        # 1) [관찰 레벨 | 기록 | 사용법] 헤더 행 감지
        has_log_hdr = any("기록" in c for c in raw_cells)
        has_usage_hdr = any("사용법" in c or "사용 방법" in c for c in raw_cells)
        if has_log_hdr and has_usage_hdr and len(raw_cells) >= 3:
            for idx, c in enumerate(raw_cells):
                if "관찰" in c or "레벨" in c:
                    level_col = idx
                elif "사용법" in c or "사용 방법" in c:
                    usage_col = idx
            continue

        # 2) 3열 구조에서 '사용법' 열만 추출
        if usage_col is not None:
            lvl = raw_cells[level_col] if (level_col is not None and level_col < len(raw_cells)) else ""
            usage_txt = raw_cells[usage_col] if usage_col < len(raw_cells) else ""

            if usage_txt and not is_label_or_section(usage_txt):
                usage_entry = f"{lvl}: {usage_txt}" if lvl else usage_txt
                if usage_entry not in usage_list:
                    usage_list.append(usage_entry)
            continue

        row_joined = clean_text(" ".join(cells))

        # 3) 1열 구조 처리 (기록 섹션은 무시)
        if len(cells) == 1:
            if any(kw in row_joined for kw in ["도구형 환상체 기록", "환상체 기록", "관찰 기록"]):
                mode = "skip"
                continue
            if any(kw in row_joined for kw in ["사용 방법", "사용법", "도구 사용", "환상체 관리 방법"]):
                mode = "usage"
                continue

            if mode == "usage" and not is_label_or_section(row_joined) and len(row_joined) >= 4:
                if row_joined not in usage_list:
                    usage_list.append(row_joined)
            continue

        # 4) 기본 정보(식별 코드, 이름, 도구 유형) 추출
        for i in range(len(cells) - 1):
            label = cells[i]
            val = cells[i + 1]
            if is_label_or_section(val):
                continue

            if label == "식별 코드" and not has_value(record["식별 코드"]):
                record["식별 코드"] = val
            elif label in ("환상체 이름", "이름") and not has_value(record["환상체 이름"]):
                record["환상체 이름"] = re.sub(r"\s*\([^)]*\)\s*$", "", val).strip()
            elif label in ("유형", "도구 유형") and not has_value(record["도구 유형"]):
                record["도구 유형"] = val

        # 5) 2열 구조 사용법 행 처리
        if mode == "skip":
            continue

        head, body = cells[0], clean_text(" ".join(cells[1:]))
        if head in ("식별 코드", "환상체 이름", "이름", "유형", "도구 유형", "위험 등급"):
            continue
        if not body or is_label_or_section(body):
            continue

        if mode == "usage" or re.match(r"^(?:관리법|사용법|사용\s*방법|효과)", head):
            entry = f"{head}: {body}" if head else body
            if entry not in usage_list:
                usage_list.append(entry)

def parse_equipment_images(table, record: dict) -> None:
    """장비 표의 직접 셀만 대상으로 GIFT / 무기 / 방어구 이미지를 구간별로 분리 추출합니다."""
    rows = get_direct_rows(table)
    if not rows:
        return

    t_text = clean_text(table.get_text(" ", strip=True))
    has_gift = "E.G.O GIFT" in t_text or "착용 모습" in t_text
    has_weapon = "무기 (E.G.O Weapon)" in t_text or "무기 등급" in t_text or "공격 속도" in t_text
    has_suit = "방어구 (E.G.O Suit)" in t_text or "방어구 등급" in t_text or "속성 방어" in t_text

    if not (has_gift or has_weapon or has_suit):
        return

    section_rows: dict[str, list] = {"gift": [], "weapon": [], "suit": []}

    active_count = sum([has_gift, has_weapon, has_suit])
    current_sec: str | None = None
    if active_count == 1:
        if has_gift:
            current_sec = "gift"
        elif has_weapon:
            current_sec = "weapon"
        elif has_suit:
            current_sec = "suit"

    for tr in rows:
        row_txt = clean_text(tr.get_text(" ", strip=True))
        if "E.G.O GIFT" in row_txt:
            current_sec = "gift"
        elif "무기 (E.G.O Weapon)" in row_txt or "E.G.O Weapon" in row_txt:
            current_sec = "weapon"
        elif "방어구 (E.G.O Suit)" in row_txt or "E.G.O Suit" in row_txt:
            current_sec = "suit"
        elif current_sec is None:
            if "착용 모습" in row_txt or "획득 확률" in row_txt or "흭득 확률" in row_txt:
                current_sec = "gift"
            elif "무기 등급" in row_txt or "공격 속도" in row_txt or "사거리" in row_txt:
                current_sec = "weapon"
            elif "방어구 등급" in row_txt or "속성 방어" in row_txt:
                current_sec = "suit"

        if current_sec:
            section_rows[current_sec].append(tr)

    gift = record["장비"]["E.G.O GIFT"]
    weapon = record["장비"]["무기 (E.G.O Weapon)"]
    suit = record["장비"]["방어구 (E.G.O Suit)"]

    used_urls = {
        u
        for u in [
            record.get("이미지_URL", ""),
            gift.get("이미지_URL", ""),
            weapon.get("이미지_URL", ""),
            suit.get("이미지_URL", ""),
        ]
        if has_value(u)
    }

    if section_rows["gift"] and not has_value(gift["이미지_URL"]):
        url = extract_best_image_from_rows(section_rows["gift"], exclude_urls=used_urls, min_size=25)
        if url:
            gift["이미지_URL"] = url
            used_urls.add(url)

    if section_rows["weapon"] and not has_value(weapon["이미지_URL"]):
        url = extract_best_image_from_rows(section_rows["weapon"], exclude_urls=used_urls, min_size=35)
        if url:
            weapon["이미지_URL"] = url
            used_urls.add(url)

    if section_rows["suit"] and not has_value(suit["이미지_URL"]):
        url = extract_best_image_from_rows(section_rows["suit"], exclude_urls=used_urls, min_size=35)
        if url:
            suit["이미지_URL"] = url
            used_urls.add(url)


def parse_table_into_record(table, record: dict) -> None:
    t_text = clean_text(table.get_text(" ", strip=True))
    if not t_text:
        return

    weapon = record["장비"]["무기 (E.G.O Weapon)"]
    suit = record["장비"]["방어구 (E.G.O Suit)"]
    gift = record["장비"]["E.G.O GIFT"]

    has_weapon = "무기 (E.G.O Weapon)" in t_text or "공격 속도" in t_text or "사거리" in t_text
    has_suit = "방어구 (E.G.O Suit)" in t_text or "방어구 등급" in t_text or "속성 방어" in t_text
    has_gift = "E.G.O GIFT" in t_text or "착용 모습" in t_text

    parse_work_efficiency(table, record["작업 효율"])

    if "탈출 시 방어" in t_text or "방어 유형" in t_text:
        parse_escape_defense(table, record["탈출 시 방어 유형"])

    if has_suit:
        parse_resistances_from_table(table, suit["속성 방어"])

    parse_equipment_images(table, record)

    for tr in get_direct_rows(table):
        cells = [
            get_cell_text_with_img_alt(c)
            for c in tr.find_all(["th", "td"], recursive=False)
        ]
        cells = [c for c in cells if c]
        if len(cells) < 2:
            continue

        for i in range(len(cells) - 1):
            label = cells[i]
            val = cells[i + 1]

            if label == "공격 유형" and not has_value(weapon["공격 유형"]):
                if val.upper() in RISKS or "&" in val:
                    weapon["공격 유형"] = val.upper() if val.upper() in RISKS else val
                    continue

            if is_label_or_section(val):
                continue

            if label == "식별 코드" and not has_value(record["식별 코드"]):
                record["식별 코드"] = val
            elif label == "환상체 이름" and not has_value(record["환상체 이름"]):
                record["환상체 이름"] = re.sub(r"\s*\([^)]*\)\s*$", "", val).strip()
            elif label == "작업 중 피해량" and not has_value(record["작업 중 피해량"]):
                record["작업 중 피해량"] = val
            elif label == "탈출 여부" and not has_value(record["탈출 여부"]):
                record["탈출 여부"] = val
            elif label == "클리포트 카운터" and not has_value(record["클리포트 카운터"]):
                record["클리포트 카운터"] = val
            elif label == "최대 E-Box" and not has_value(record["최대 E-Box"]):
                record["최대 E-Box"] = val

            elif label in ("획득 확률", "흭득 확률") and not has_value(gift["획득 확률"]):
                gift["획득 확률"] = val
            elif label == "착용 효과" and not has_value(gift["착용 효과"]):
                gift["착용 효과"] = val
            elif label == "착용 모습" and not has_value(gift["착용 모습"]):
                gift["착용 모습"] = val

            elif label == "무기 등급" and not has_value(weapon["무기 등급"]):
                weapon["무기 등급"] = val
            elif label == "피해량" and has_weapon and not has_value(weapon["피해량"]):
                weapon["피해량"] = val
            elif label == "공격 속도" and not has_value(weapon["공격 속도"]):
                weapon["공격 속도"] = val
            elif label == "사거리" and not has_value(weapon["사거리"]):
                weapon["사거리"] = val

            elif label == "방어구 등급" and not has_value(suit["방어구 등급"]):
                suit["방어구 등급"] = val

            elif label == "제조 비용":
                if has_weapon and not has_value(weapon["제조 비용"]):
                    weapon["제조 비용"] = val
                elif has_suit and not has_value(suit["제조 비용"]):
                    suit["제조 비용"] = val
            elif label == "장착 요구 조건":
                if has_weapon and not has_value(weapon["장착 요구 조건"]):
                    weapon["장착 요구 조건"] = val
                elif has_suit and not has_value(suit["장착 요구 조건"]):
                    suit["장착 요구 조건"] = val
            elif label == "추가 효과":
                if has_weapon and not has_value(weapon["추가 효과"]):
                    weapon["추가 효과"] = val
                elif has_suit and not has_value(suit["추가 효과"]):
                    suit["추가 효과"] = val
            elif label == "이름":
                if has_weapon and not has_value(weapon["이름"]):
                    weapon["이름"] = val
                elif has_suit and not has_value(suit["이름"]):
                    suit["이름"] = val
                elif not has_gift and not has_value(record["환상체 이름"]):
                    record["환상체 이름"] = re.sub(r"\s*\([^)]*\)\s*$", "", val).strip()


def extract_management_guide(table) -> dict[str, str]:
    guides: dict[str, str] = {}
    for tr in get_direct_rows(table):
        cells = [clean_text(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"], recursive=False)]
        cells = [c for c in cells if c]
        if len(cells) >= 2 and re.match(r"^(?:관리법|사용법|사용\s*방법)\s*\d*", cells[0]):
            key = re.sub(r"\s+", " ", cells[0]).strip()
            val = clean_text(" ".join(cells[1:]))
            if val and key not in guides:
                guides[key] = val

    if guides:
        return guides

    t_text = clean_text(table.get_text(" ", strip=True))
    for m in re.finditer(r"((?:관리법|사용법)\s*\d+)\s*[:：]?\s*(.+?)(?=(?:(?:관리법|사용법)\s*\d+)|$)", t_text):
        key = re.sub(r"\s+", " ", m.group(1)).strip()
        val = clean_text(m.group(2))
        if val and key not in guides:
            guides[key] = val

    return guides


def parse_grade_page(html: str, grade: str, url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict] = []
    current_record: dict | None = None
    skip_section = False
    in_tool_section = False
    guide_dict: dict[str, str] = {}
    tool_usage_list: list[str] = []

    def finalize():
        nonlocal current_record, skip_section, guide_dict, tool_usage_list
        if current_record is not None and not skip_section:
            if has_value(current_record.get("환상체 이름", "")) and not is_unreleased_abnormality(
                current_record.get("환상체 이름", ""),
                current_record.get("식별 코드", ""),
                current_record.get("탈출 여부", ""),
            ):
                if current_record.get("분류") == "도구형":
                    current_record["사용 방법 및 효과"] = tool_usage_list if tool_usage_list else MISSING_VALUE
                else:
                    current_record["환상체 관리 방법"] = guide_dict if guide_dict else MISSING_VALUE
                records.append(current_record)
        current_record = None
        skip_section = False
        guide_dict = {}
        tool_usage_list = []

    root = soup.find("article") or soup.body or soup
    for el in root.find_all(["h1", "h2", "h3", "h4", "table"]):
        if el.name in ("h1", "h2", "h3", "h4"):
            h_text = clean_text(el.get_text(" ", strip=True))
            if is_unreleased_abnormality(h_text):
                finalize()
                skip_section = True
            elif "도구형" in h_text:
                finalize()
                in_tool_section = True
                skip_section = False
            continue

        if el.name == "table":
            t_text = clean_text(el.get_text(" ", strip=True))
            if not t_text:
                continue

            # 1) 일반 환상체 헤더 테이블 확인
            is_hdr, p_name, p_code = is_header_table(el)
            if is_hdr:
                finalize()
                in_tool_section = False
                if is_unreleased_abnormality(p_name, p_code, t_text[:150]):
                    skip_section = True
                    continue

                current_record = empty_abnormality_schema(grade=grade, source_url=url)
                if p_name:
                    current_record["환상체 이름"] = p_name
                if p_code:
                    current_record["식별 코드"] = p_code

                img_url = extract_abnormality_image_url(el)
                if img_url:
                    current_record["이미지_URL"] = img_url

                parse_table_into_record(el, current_record)

                if is_unreleased_abnormality(
                    current_record.get("환상체 이름", ""),
                    current_record.get("식별 코드", ""),
                    current_record.get("탈출 여부", ""),
                ):
                    current_record = None
                    skip_section = True
                continue

            # 2) 도구형 환상체 헤더 테이블 확인
            is_tool_hdr, t_name, t_code, t_type = is_tool_header_table(el)
            if is_tool_hdr:
                finalize()
                in_tool_section = True
                if is_unreleased_abnormality(t_name, t_code, t_text[:150]):
                    skip_section = True
                    continue

                current_record = empty_tool_abnormality_schema(grade=grade, source_url=url)
                if t_name:
                    current_record["환상체 이름"] = t_name
                if t_code:
                    current_record["식별 코드"] = t_code
                if t_type:
                    current_record["도구 유형"] = t_type

                img_url = extract_abnormality_image_url(el)
                if img_url:
                    current_record["이미지_URL"] = img_url

                parse_tool_table_into_record(el, current_record, tool_usage_list)
                continue

            if skip_section or current_record is None:
                continue

            # 3) 본문 테이블 처리 (도구형 vs 일반)
            if current_record.get("분류") == "도구형" or in_tool_section:
                if "환상체 작업 로그" in t_text:
                    continue
                parse_tool_table_into_record(el, current_record, tool_usage_list)
            else:
                if "환상체 관리 방법" in t_text or re.search(r"관리법\s*1\b", t_text):
                    if el.find("table") is not None:
                        continue
                    extracted = extract_management_guide(el)
                    for k, v in extracted.items():
                        if k not in guide_dict:
                            guide_dict[k] = v
                elif "환상체 기록" in t_text or "관찰 레벨" in t_text or "환상체 작업 로그" in t_text:
                    continue
                else:
                    parse_table_into_record(el, current_record)

    finalize()
    return records


def launch_browser(p):
    for channel in ("chrome", "msedge"):
        try:
            print(f"[INFO] {channel} 브라우저 실행 시도 중...")
            return p.chromium.launch(channel=channel, headless=False)
        except Exception:
            continue
    print("[INFO] 기본 Playwright Chromium 실행 시도 중...")
    return p.chromium.launch(headless=False)


def fetch_rendered_html(page, url: str) -> str:
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)

    # 지연 로딩 이미지를 모두 로드하기 위해 끝까지 스크롤
    page.evaluate(
        """
        async () => {
            for (let y = 0; y < document.body.scrollHeight; y += 800) {
                window.scrollTo(0, y);
                await new Promise(r => setTimeout(r, 120));
            }
        }
        """
    )
    page.wait_for_timeout(1500)

    # 브라우저에서 실제 로드된 이미지 URL과 원본 크기를 DOM 속성에 기록
    page.evaluate(
        """
        () => {
            document.querySelectorAll('img').forEach(img => {
                const realSrc = img.currentSrc || img.getAttribute('data-src') || img.getAttribute('src') || '';
                if (realSrc) img.setAttribute('data-real-src', realSrc);
                if (img.naturalWidth) img.setAttribute('data-real-w', String(img.naturalWidth));
                if (img.naturalHeight) img.setAttribute('data-real-h', String(img.naturalHeight));
            });
        }
        """
    )
    return page.content()


def save_json(path: Path, data: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def crawl_lobotomy_abnormalities(
    grades: list[str] | None = None,
    output_path: str = "data/lobotomy_abnormalities.json",
    skip_existing: bool = False,
    download_images: bool = True,
    overwrite_images: bool = True,
) -> list[dict]:
    target_grades = grades or GRADES
    out_file = Path(output_path)
    grade_dir = out_file.parent / "by_grade"
    image_root_dir = out_file.parent / "images"
    all_data: list[dict] = []
    to_fetch: list[str] = []

    for grade in target_grades:
        g_path = grade_dir / f"{grade}.json"
        if skip_existing and g_path.exists():
            with open(g_path, "r", encoding="utf-8") as f:
                cached = json.load(f)
            all_data.extend(cached)
        else:
            to_fetch.append(grade)

    if to_fetch:
        with sync_playwright() as p:
            browser = launch_browser(p)
            context = browser.new_context(viewport={"width": 1366, "height": 900}, locale="ko-KR")
            page = context.new_page()

            _ = fetch_rendered_html(page, ROOT_URL)
            time.sleep(random.uniform(1.5, 2.5))

            for idx, grade in enumerate(to_fetch, start=1):
                grade_url = urljoin(
                    BASE_URL,
                    f"/w/Lobotomy%20Corporation/%ED%99%98%EC%83%81%EC%B2%B4/{grade}%20%EB%93%B1%EA%B8%89",
                )
                print(f"[INFO] ({idx}/{len(to_fetch)}) {grade} 등급 수집 중: {grade_url}")
                html = fetch_rendered_html(page, grade_url)
                grade_records = parse_grade_page(html, grade=grade, url=grade_url)
                tool_cnt = sum(1 for r in grade_records if r.get("분류") == "도구형")
                print(f"[INFO] {grade} 등급에서 총 {len(grade_records)}건 추출 (도구형 {tool_cnt}건 포함)")

                if download_images:
                    grade_img_dir = image_root_dir / grade
                    for rec in grade_records:
                        name = rec["환상체 이름"]

                        if has_value(rec.get("이미지_URL", "")):
                            rec["이미지_경로"] = download_image(
                                context, rec["이미지_URL"], grade_img_dir, name, overwrite=overwrite_images
                            )
                            time.sleep(random.uniform(0.15, 0.3))

                        # 일반 환상체만 E.G.O 장비 이미지 다운로드
                        if rec.get("분류") != "도구형" and isinstance(rec.get("장비"), dict):
                            equip_targets = [
                                (rec["장비"]["E.G.O GIFT"], f"{name}_gift"),
                                (rec["장비"]["무기 (E.G.O Weapon)"], f"{name}_weapon"),
                                (rec["장비"]["방어구 (E.G.O Suit)"], f"{name}_suit"),
                            ]
                            for part_dict, stem in equip_targets:
                                if has_value(part_dict.get("이미지_URL", "")):
                                    part_dict["이미지_경로"] = download_image(
                                        context, part_dict["이미지_URL"], grade_img_dir, stem, overwrite=overwrite_images
                                    )
                                    time.sleep(random.uniform(0.15, 0.3))

                save_json(grade_dir / f"{grade}.json", grade_records)
                all_data.extend(grade_records)
                save_json(out_file, all_data)
                time.sleep(random.uniform(2.5, 4.0))

            browser.close()

    order_idx = {g: i for i, g in enumerate(target_grades)}
    all_data.sort(key=lambda item: order_idx.get(item.get("등급", ""), 999))
    save_json(out_file, all_data)
    print(f"[DONE] 전체 {len(all_data)}건 저장 완료 -> {out_file}")
    return all_data


if __name__ == "__main__":
    crawl_lobotomy_abnormalities(grades=GRADES, skip_existing=False, download_images=True, overwrite_images=True)