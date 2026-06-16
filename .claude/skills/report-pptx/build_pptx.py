# -*- coding: utf-8 -*-
"""
report-pptx : reports/{종목명}.md -> reports/pptx/{종목명}.pptx
정통 IB 리서치 리포트 톤(한화투자증권 디자인 핸드오프 기반).
세리프 헤드라인(Noto Serif KR) + 룰드 테이블 + paper 배경 + 절제된 오렌지 액센트.
가드레일: 매수/매도/목표가 표현 없음 · 모든 수치 출처/기준일 · 학습용 명시.
실행: py .claude/skills/report-pptx/build_pptx.py "<종목명 또는 .md 경로>"
환경: Windows + py 런처(python/python3 스텁 금지), python-pptx 필요.
"""
import sys, os, re, datetime

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE

# ── 디자인 토큰 (한화 IB 디자인 시스템) ─────────────────────────
INK    = RGBColor(0x0E, 0x1B, 0x2A)   # 헤드라인·표 본문
NAVY   = RGBColor(0x16, 0x26, 0x3B)   # 패널·표 헤더선·페이지번호
SLATE  = RGBColor(0x4A, 0x55, 0x64)   # 본문
SLATE2 = RGBColor(0x73, 0x7E, 0x8C)   # 캡션·라벨
HAIR   = RGBColor(0xE4, 0xE7, 0xEC)   # 헤어라인
TINT   = RGBColor(0xF6, 0xF8, 0xFA)   # 보조 패널 배경
PAPER  = RGBColor(0xFA, 0xFA, 0xF8)   # 슬라이드 배경(웜 오프화이트)
ACCENT = RGBColor(0xE4, 0x5A, 0x1B)   # 한화 오렌지(절제)
ATINT  = RGBColor(0xFB, 0xF1, 0xEA)   # 오렌지 틴트
POS    = RGBColor(0x1F, 0x8A, 0x5B)   # 증가(절제)
NEG    = RGBColor(0xC0, 0x39, 0x2B)   # 감소(절제)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
WHITE6 = RGBColor(0x9A, 0xA6, 0xB4)   # 네이비 패널 위 보조 텍스트

SERIF  = "Noto Serif KR"   # 헤드라인·대형 숫자(설치 확인됨)
SANS   = "맑은 고딕"        # 본문(Pretendard 폴백, 깨짐 방지)

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
LEFT    = 0.72
CW      = 11.9            # 콘텐츠 폭
BODY_TOP = 1.72
BODY_BOT = 6.82
TOTAL_PAGES = 7
DISCLAIMER = "본 자료는 학습용 분석이며, 매수·매도 판단과 최종 결정의 책임은 독자에게 있습니다."

# ── 폰트/도형 헬퍼 ────────────────────────────────────────────
def font(run, size=13, bold=False, color=SLATE, name=SANS, italic=False, spacing=None):
    f = run.font
    f.name = name; f.size = Pt(size); f.bold = bold; f.italic = italic
    f.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {}); rPr.append(el)
        el.set("typeface", name)
    if spacing is not None:
        rPr.set("spc", str(int(spacing)))

def tb(slide, l, t, w, h, anchor=None):
    box = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.0)
    tf.margin_top = tf.margin_bottom = Inches(0.0)
    if anchor is not None: tf.vertical_anchor = anchor
    return tf

def line(slide, l, t, w, h, text, size, color, bold=False, name=SANS,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, italic=False):
    tf = tb(slide, l, t, w, h, anchor=anchor)
    p = tf.paragraphs[0]; p.alignment = align
    r = p.add_run(); r.text = text
    font(r, size=size, bold=bold, color=color, name=name, spacing=spacing, italic=italic)
    return tf

def box(slide, l, t, w, h, color, line_color=None, line_w=0.75):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    if color is None:
        sh.fill.background()
    else:
        sh.fill.solid(); sh.fill.fore_color.rgb = color
    if line_color is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line_color; sh.line.width = Pt(line_w)
    sh.shadow.inherit = False
    return sh

def hrule(slide, l, t, w, color=HAIR, pt=0.75):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Pt(pt))
    sh.fill.solid(); sh.fill.fore_color.rgb = color
    sh.line.fill.background(); sh.shadow.inherit = False
    return sh

def vrule(slide, l, t, h, color=HAIR, pt=0.75):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Pt(pt), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = color
    sh.line.fill.background(); sh.shadow.inherit = False
    return sh

def paper_bg(slide):
    box(slide, 0, 0, 13.333, 7.5, PAPER)

# ── 헤더(이브로우 닷 + 헤어라인) / 푸터 ─────────────────────────
def eyebrow(slide, text, l=LEFT, t=0.46):
    box(slide, l, t + 0.03, 0.1, 0.1, ACCENT)               # 오렌지 사각 닷
    line(slide, l + 0.2, t - 0.04, 7.5, 0.3, text, 10.5, ACCENT, bold=True, spacing=120)

def header(slide, eye, right_text):
    eyebrow(slide, eye)
    line(slide, LEFT, 0.46, CW, 0.3, right_text, 10.5, SLATE, bold=True,
         align=PP_ALIGN.RIGHT, spacing=60)
    hrule(slide, LEFT, 0.84, CW, HAIR, pt=0.9)

def title(slide, text):
    line(slide, LEFT, 0.98, CW, 0.6, text, 27, INK, bold=True, name=SERIF)

def footer(slide, page):
    hrule(slide, LEFT, 6.92, CW, HAIR, pt=0.9)
    line(slide, LEFT, 6.99, 6.0, 0.3, "EQUITY RESEARCH · 학습용 분석 자료", 9, SLATE2)
    line(slide, LEFT + 3.0, 6.99, CW - 6.0, 0.3, "매수·매도 의견이 아닙니다",
         9, SLATE2, align=PP_ALIGN.CENTER)
    line(slide, LEFT, 6.97, CW, 0.32, "%02d" % page, 12, NAVY, bold=True, name=SERIF,
         align=PP_ALIGN.RIGHT)

def content_slide(prs, eye, ttl, right_text, page):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    paper_bg(s); header(s, eye, right_text); title(s, ttl); footer(s, page)
    return s

def sources(slide, y, items, l=LEFT, w=CW):
    if not items: return
    tf = tb(slide, l, y, w, 0.5)
    for i, sline in enumerate(items[:2]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        txt = sline if (sline.startswith("(") or "출처" in sline) else "(출처: " + sline + ")"
        r = p.add_run(); r.text = txt
        font(r, size=8.5, color=SLATE2, italic=True)

# ── 불릿(IB: 오렌지 세로바 + 네이비 리드 + 슬레이트 본문) ───────
def bullets(slide, items, top=BODY_TOP, l=LEFT, w=CW, size=13.5, gap=11,
            placeholder="확인 불가"):
    items = items or [placeholder]
    y = top
    line_h = size * 0.020 + 0.02   # 대략 줄 높이
    for it in items:
        # 텍스트 박스
        tf = tb(slide, l + 0.26, y, w - 0.26, 1.2)
        p = tf.paragraphs[0]; p.line_spacing = 1.32
        m = re.match(r"^(①|②|③|④|⑤|[0-9]+[\).])?\s*([^—:·]{2,18})([—:·].*)$", it)
        if m and m.group(3):
            lead = ((m.group(1) or "") + m.group(2)).strip()
            r1 = p.add_run(); r1.text = lead
            font(r1, size=size, bold=True, color=INK, name=SANS)
            r2 = p.add_run(); r2.text = m.group(3)
            font(r2, size=size, color=SLATE)
        else:
            r = p.add_run(); r.text = it
            font(r, size=size, color=SLATE)
        # 줄 수 추정 → 박스 높이/세로바 높이
        approx_per_line = int((w - 0.26) / (size * 0.0125))
        nlines = max(1, (len(it) // max(1, approx_per_line)) + 1)
        h = 0.30 * nlines
        box(slide, l, y + 0.04, 0.07, max(0.22, h - 0.12), ACCENT)   # 세로 액센트 바
        y += h + gap * 0.012
    return y

# ── 메트릭 콜아웃 (IB 3셀: 라벨/세리프 대형숫자/델타, 세로 헤어라인) ─
def metric_row(slide, items, top, l=LEFT, w=CW, h=1.0):
    n = len(items)
    if n == 0: return top
    cw = w / n
    for i, (label, value, delta) in enumerate(items):
        x = l + i * cw
        if i > 0:
            vrule(slide, x, top + 0.06, h - 0.12, HAIR, pt=0.9)
        px = x + (0.0 if i == 0 else 0.34)
        line(slide, px, top + 0.04, cw - 0.4, 0.3, label, 11, SLATE2)
        line(slide, px - 0.02, top + 0.34, cw - 0.4, 0.55, value, 27, INK, bold=True, name=SERIF)
        if delta is not None:
            sign = "+" if delta >= 0 else ""
            dcol = POS if delta >= 0 else NEG
            line(slide, px, top + 0.80, cw - 0.4, 0.26,
                 "YoY %s%.1f%%" % (sign, delta), 11, dcol, bold=True)
    return top + h

# ── 룰드 테이블 (IB: 헤더 하단 네이비 2pt · 행 헤어라인 · 무배경) ──
def _set_borders(cell, top=None, bottom=None, left=None, right=None):
    """각 변: None → 선 없음(noFill), (color,w) → 실선. L,R,T,B 순서로 명시 → 기본 격자 제거."""
    tcPr = cell._tc.get_or_add_tcPr()
    order = [("a:lnL", left), ("a:lnR", right), ("a:lnT", top), ("a:lnB", bottom)]
    for tag, _ in order:
        for e in tcPr.findall(qn(tag)): tcPr.remove(e)
    for tag, spec in order:
        if spec is None:
            ln = tcPr.makeelement(qn(tag), {"w": "0", "cap": "flat", "cmpd": "sng", "algn": "ctr"})
            ln.append(ln.makeelement(qn("a:noFill"), {}))
        else:
            color, w = spec
            ln = tcPr.makeelement(qn(tag), {"w": str(w), "cap": "flat", "cmpd": "sng", "algn": "ctr"})
            fill = ln.makeelement(qn("a:solidFill"), {})
            clr = fill.makeelement(qn("a:srgbClr"), {"val": color})
            fill.append(clr); ln.append(fill)
        tcPr.append(ln)

_NOGRID = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # 빌트인 'No Style, No Grid'

def _strip(tbl):
    p = tbl.tblPr
    p.set("firstRow", "0"); p.set("bandRow", "0")
    sid = p.find(qn("a:tableStyleId"))
    if sid is None:
        sid = p.makeelement(qn("a:tableStyleId"), {}); p.append(sid)
    sid.text = _NOGRID   # 기본 격자 제거 → 직접 그린 가로선만 표시

def table(slide, rows, top=BODY_TOP, l=LEFT, w=CW):
    if not rows:
        bullets(slide, ["표 데이터 확인 불가"], top=top); return top + 0.5
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]
    avail = BODY_BOT - top - 0.45
    base_h = 0.5
    max_rows = max(2, int(avail / base_h))
    truncated = 0
    if len(rows) > max_rows:
        truncated = len(rows) - max_rows; rows = rows[:max_rows]
    nrows = len(rows)
    fsize = 13 if nrows <= 7 else (11.5 if nrows <= 10 else 10)
    row_h = min(base_h, avail / nrows)

    g = slide.shapes.add_table(nrows, ncols, Inches(l), Inches(top),
                               Inches(w), Inches(row_h * nrows))
    t = g.table; _strip(t._tbl)
    if ncols >= 3:
        first = w * 0.30; rest = (w - first) / (ncols - 1)
        widths = [first] + [rest] * (ncols - 1)
    else:
        widths = [w / ncols] * ncols
    for i, cw in enumerate(widths): t.columns[i].width = Inches(cw)
    for r in range(nrows): t.rows[r].height = Inches(row_h)

    for r in range(nrows):
        head = (r == 0)
        for c in range(ncols):
            cell = t.cell(r, c)
            cell.fill.background()                       # 무배경(paper 노출)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.14)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            if head:
                _set_borders(cell, bottom=("16263B", 19050))      # 네이비 2pt 언더라인
            elif r == nrows - 1:
                _set_borders(cell)                                # 마지막행 무선(격자 제거)
            else:
                _set_borders(cell, bottom=("E4E7EC", 9525))       # 행 사이 헤어라인
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.RIGHT
            run = p.add_run(); run.text = str(rows[r][c])
            if head:
                font(run, size=fsize - 1.5, bold=True, color=SLATE)
            elif c == 0:
                font(run, size=fsize, bold=True, color=NAVY)
            else:
                font(run, size=fsize, color=INK, name=SERIF)     # 숫자 세리프(tabular 느낌)
    y = top + row_h * nrows + 0.12
    if truncated:
        line(slide, l, y, w, 0.3,
             "※ 표가 길어 %d개 행은 생략했습니다 — 전체는 원본 리포트를 참조하십시오." % truncated,
             8.5, SLATE2, italic=True)
        y += 0.28
    return y

# ── 차트(IB: 네이비 라인 · 헤어라인 그리드) ────────────────────
def line_chart(slide, labels, values, l=LEFT, top=BODY_TOP, w=CW, h=4.5):
    if not labels or not values:
        bullets(slide, ["가격 데이터 확인 불가"], top=top, w=w, l=l); return
    cd = CategoryChartData(); cd.categories = labels; cd.add_series("종가", values)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(l), Inches(top),
                                Inches(w), Inches(h), cd)
    ch = gf.chart; ch.has_legend = False; ch.has_title = False
    s = ch.plots[0].series[0]; s.smooth = False
    s.format.line.color.rgb = NAVY; s.format.line.width = Pt(2.4)
    va = ch.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = HAIR
    va.major_gridlines.format.line.width = Pt(0.75)
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(9); va.tick_labels.font.name = SANS
    va.tick_labels.font.color.rgb = SLATE2
    ca = ch.category_axis
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = HAIR
    ca.tick_labels.font.size = Pt(8.5); ca.tick_labels.font.name = SANS
    ca.tick_labels.font.color.rgb = SLATE2

# ── 마크다운 파서 ──────────────────────────────────────────────
def parse_md(path):
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    name = None
    for ln in lines:
        if ln.startswith("# "): name = ln[2:].strip(); break
    m = re.search(r"(작성일|기준일)\s*[:：]?\s*([0-9]{4}[-./][0-9]{1,2}[-./][0-9]{1,2})", text)
    date = m.group(2).replace(".", "-").replace("/", "-") if m else datetime.date.today().isoformat()
    sections, cur = [], None
    for ln in lines:
        if ln.startswith("## "):
            cur = {"h": ln[3:].strip(), "lines": []}; sections.append(cur)
        elif cur is not None:
            cur["lines"].append(ln)
    return name, date, sections, text

def find_section(sections, keys):
    for s in sections:
        if any(k in s["h"] for k in keys): return s
    return None

def md_tables(lines):
    blocks, cur = [], []
    for ln in lines:
        if ln.strip().startswith("|"): cur.append(ln)
        elif cur: blocks.append(cur); cur = []
    if cur: blocks.append(cur)
    out = []
    for b in blocks:
        rows = []
        for r in b:
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") and c for c in cells): continue
            rows.append(cells)
        if rows: out.append(rows)
    return out

def md_bullets(lines):
    return [s.strip()[2:].strip() for s in lines
            if s.strip().startswith(("- ", "* ", "• ", "▪ "))]

def md_sources(lines):
    out = []
    for s in lines:
        t = s.strip()
        if "출처" not in t: continue
        if t.startswith(("- ", "* ", "• ", "▪ ")): continue
        out.append(t)
    return out

def md_paras(lines):
    out = []
    for s in lines:
        t = s.strip()
        if not t or t.startswith(("|", "- ", "* ", "• ", "▪ ", ">", "#", "※")): continue
        if "출처" in t and t.startswith("("): continue
        out.append(t)
    return out

def to_num(s):
    s = re.sub(r"[^0-9.\-]", "", str(s))
    try: return float(s)
    except: return None

def fin_kpi(rows):
    if not rows or len(rows) < 2: return []
    cards = []
    alias = {"매출": "매출액", "영업이익": "영업이익", "순이익": "당기순이익"}
    for key in ["매출", "영업이익", "순이익"]:
        for r in rows[1:]:
            if key in r[0] and "률" not in r[0]:
                nums = [to_num(x) for x in r[1:]]
                nums = [x for x in nums if x is not None]
                if len(nums) >= 1:
                    last = nums[-1]
                    delta = (last / nums[-2] - 1) * 100 if len(nums) >= 2 and nums[-2] else None
                    unit = "조" if "조" in r[0] else ""
                    val = ("%.1f" % last).rstrip("0").rstrip(".") + unit
                    cards.append((alias[key], val, delta))
                break
    return cards

# ── 메인 ───────────────────────────────────────────────────────
def main():
    if len(sys.argv) < 2:
        print("사용법: py build_pptx.py \"<종목명 또는 reports/종목명.md 경로>\""); sys.exit(1)
    arg = sys.argv[1]; root = os.getcwd()
    if arg.lower().endswith(".md"):
        md_path = arg; name = os.path.splitext(os.path.basename(arg))[0]
    else:
        name = arg; md_path = os.path.join(root, "reports", name + ".md")
    if not os.path.exists(md_path):
        print("[오류] 입력 파일 없음: %s" % md_path); sys.exit(1)

    mdname, date, sections, text = parse_md(md_path)
    name = mdname or name
    banned = [w for w in ["매수", "매도", "목표가", "강력 추천", "적극 매수"] if w in text]
    if banned:
        print("[경고] 가드레일 위반 가능 표현 발견: %s — 원본 .md를 수정하세요." % ", ".join(banned))

    prs = Presentation()
    prs.slide_width = SLIDE_W; prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]
    STK = name + "  ·  학습용"

    # ── 1) 표지 ───────────────────────────────────────────
    s = prs.slides.add_slide(blank); paper_bg(s)
    # 마스트헤드
    line(s, LEFT, 0.55, 8, 0.4, "EQUITY RESEARCH", 15, NAVY, bold=True, name=SERIF, spacing=40)
    line(s, LEFT, 0.62, CW, 0.3, "주식 분석 리포트 · Company Note", 10.5, SLATE2,
         align=PP_ALIGN.RIGHT, spacing=40)
    hrule(s, LEFT, 1.02, CW, HAIR, pt=0.9)
    # 본문 2단
    eyebrow(s, "기업분석 · 가치투자 관점", l=LEFT, t=1.5)
    line(s, LEFT - 0.03, 1.95, 7.6, 1.6, name, 62, INK, bold=True, name=SERIF)
    line(s, LEFT, 3.35, 7.6, 0.4, "주식 분석 리포트", 16, SLATE, spacing=40)
    box(s, LEFT, 3.95, 0.9, 0.035, ACCENT)
    # 좌하단 메타 스탯셀
    meta = [("작성일", date), ("리포트 구성", "5부 · 7슬라이드"), ("분석 관점", "가치투자")]
    mt = 5.4
    hrule(s, LEFT, mt - 0.18, 7.4, HAIR, pt=0.9)
    cw = 7.4 / 3
    for i, (lab, val) in enumerate(meta):
        x = LEFT + i * cw
        line(s, x, mt, cw - 0.2, 0.3, lab, 10, SLATE2)
        line(s, x, mt + 0.3, cw - 0.2, 0.5, val, 21, INK, bold=True, name=SERIF)
    # 우측 네이비 패널 (REPORT CONTENTS — 가드레일 안전)
    px, pw = 8.6, 4.02
    box(s, px, 1.5, pw, 4.7, NAVY)
    line(s, px + 0.45, 1.9, pw - 0.9, 0.3, "REPORT CONTENTS", 11, ACCENT, bold=True, spacing=140)
    conts = ["종목 개요", "재무 요약 (3개년)", "가격 · 추세", "뉴스 · 시장 심리", "리스크 점검", "한 줄 종합"]
    cy = 2.45
    for i, c in enumerate(conts, 1):
        line(s, px + 0.45, cy, 0.7, 0.4, "%02d" % i, 16, ACCENT, bold=True, name=SERIF)
        line(s, px + 1.15, cy + 0.03, pw - 1.5, 0.4, c, 14, WHITE, name=SANS)
        cy += 0.56
    line(s, px + 0.45, 5.75, pw - 0.9, 0.3, "학습용 가상 분석 · 투자 권유가 아닙니다",
         9.5, WHITE6, italic=True)
    # 하단 면책
    line(s, LEFT, 6.95, CW, 0.3, DISCLAIMER, 9, SLATE2)
    line(s, LEFT, 6.93, CW, 0.32, "01", 12, NAVY, bold=True, name=SERIF, align=PP_ALIGN.RIGHT)

    # ── 2) 종목 개요 ──────────────────────────────────────
    sec = find_section(sections, ["개요", "기업", "소개"])
    s = content_slide(prs, "Company Overview · 종목 개요", "종목 개요", STK, 2)
    body = (md_bullets(sec["lines"]) if sec else []) or (md_paras(sec["lines"]) if sec else [])
    bullets(s, body, top=BODY_TOP)

    # ── 3) 재무 요약 (메트릭 콜아웃 + 룰드 테이블) ────────
    sec = find_section(sections, ["재무", "실적"])
    s = content_slide(prs, "Financials · 재무 요약", "재무 요약  최근 3개년", STK, 3)
    tbls = md_tables(sec["lines"]) if sec else []
    if tbls:
        cards = fin_kpi(tbls[0])
        y = BODY_TOP - 0.05
        if cards:
            y = metric_row(s, cards, y) + 0.25
            hrule(s, LEFT, y - 0.12, CW, HAIR, pt=0.9)
        y2 = table(s, tbls[0], top=y + 0.05)
        sources(s, max(y2, BODY_BOT - 0.35), md_sources(sec["lines"]))
    else:
        bullets(s, ["재무 데이터 확인 불가"])

    # ── 4) 가격/추세 (차트 + 코멘트 패널) ─────────────────
    sec = find_section(sections, ["가격", "추세", "차트", "주가"])
    s = content_slide(prs, "Price · 가격 / 추세", "가격 · 추세", STK, 4)
    labels, values = [], []
    if sec:
        for t in md_tables(sec["lines"]):
            if len(t) >= 2 and len(t[0]) >= 2:
                for row in t[1:]:
                    v = to_num(row[1])
                    if v is not None:
                        labels.append(str(row[0])); values.append(v)
                if values: break
    PANEL_H = 5.0
    line_chart(s, labels, values, l=LEFT, top=BODY_TOP, w=7.4, h=PANEL_H)
    px, pw = 8.35, 4.27
    box(s, px, BODY_TOP, pw, PANEL_H, TINT)
    line(s, px + 0.3, BODY_TOP + 0.26, pw - 0.6, 0.3, "추세 코멘트", 13, NAVY, bold=True, name=SERIF)
    box(s, px + 0.3, BODY_TOP + 0.66, 0.8, 0.03, ACCENT)
    # 코멘트의 인라인 (출처)는 떼어 패널 하단에 한 줄로 정리(오버플로 방지)
    raw = md_bullets(sec["lines"]) if sec else []
    cleaned, src = [], None
    for b in raw:
        m = re.search(r"\(출처[:：][^)]*\)", b)
        if m and src is None: src = m.group(0)
        cleaned.append(re.sub(r"\s*\(출처[:：][^)]*\)", "", b).strip())
    bullets(s, cleaned[:3] if cleaned else ["추세 코멘트 확인 불가"],
            top=BODY_TOP + 0.95, l=px + 0.3, w=pw - 0.55, size=11.5, gap=8)
    if src:
        line(s, px + 0.3, BODY_TOP + PANEL_H - 0.34, pw - 0.6, 0.3, src, 8.5, SLATE2, italic=True)
    sources(s, BODY_BOT - 0.02, md_sources(sec["lines"]) if sec else [])

    # ── 5) 뉴스·심리 ──────────────────────────────────────
    sec = find_section(sections, ["뉴스", "심리", "센티", "이슈"])
    s = content_slide(prs, "News & Sentiment · 뉴스 / 심리", "뉴스 · 시장 심리", STK, 5)
    bullets(s, md_bullets(sec["lines"]) if sec else [], top=BODY_TOP, size=12.5, gap=9)
    sources(s, BODY_BOT - 0.02, md_sources(sec["lines"]) if sec else [])

    # ── 6) 리스크 ─────────────────────────────────────────
    sec = find_section(sections, ["리스크", "위험"])
    s = content_slide(prs, "Risk · 리스크 점검", "리스크 점검", STK, 6)
    bullets(s, md_bullets(sec["lines"]) if sec else [], top=BODY_TOP, size=12.5, gap=10)

    # ── 7) 한 줄 종합 (네이비 클로징 패널) ────────────────
    sec = find_section(sections, ["종합", "결론", "의견"])
    s = content_slide(prs, "Summary · 한 줄 종합", "한 줄 종합", STK, 7)
    sline = ""
    if sec:
        b = md_bullets(sec["lines"]); p = md_paras(sec["lines"])
        sline = (b[0] if b else (p[0] if p else ""))
    sline = sline or "종합 의견 확인 불가"
    box(s, LEFT, 2.35, CW, 2.5, NAVY)
    box(s, LEFT, 2.35, 0.1, 2.5, ACCENT)
    line(s, LEFT + 0.55, 2.7, CW - 1.0, 0.3, "ANALYSIS SUMMARY", 11, ACCENT, bold=True, spacing=160)
    tf = tb(s, LEFT + 0.55, 3.15, CW - 1.1, 1.5, anchor=MSO_ANCHOR.TOP)
    p = tf.paragraphs[0]; p.line_spacing = 1.28
    r = p.add_run(); r.text = sline
    font(r, size=21, bold=True, color=WHITE, name=SERIF)
    line(s, LEFT, 5.05, CW, 0.35,
         "※ 본 종합은 판단 근거 제시까지이며, 매수·매도 의견이 아닙니다.", 10, SLATE2, italic=True)
    sources(s, 5.45, md_sources(sec["lines"]) if sec else [])

    out_dir = os.path.join(root, "reports", "pptx")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, name + ".pptx")
    prs.save(out_path)
    print("[완료] 저장: %s  (슬라이드 %d장)" % (out_path, len(prs.slides._sldIdLst)))

if __name__ == "__main__":
    main()
