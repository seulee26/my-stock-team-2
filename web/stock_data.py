# -*- coding: utf-8 -*-
"""
실시간 가격 데이터 수집 (FinanceDataReader + pykrx, 둘 다 무키).
종목명/코드 -> 시세 요약 + 차트용 가격표(날짜·종가) + 기술적 코멘트 + 시가총액.
환경: Windows + py 런처. python/python3 스텁 금지.
"""
import datetime
import FinanceDataReader as fdr

_LISTING = None  # KRX 종목목록 캐시 (느린 호출이라 1회만)

# 자주 쓰는 종목은 목록 조회 없이 바로 매핑 (속도)
_KNOWN = {
    "삼성전자": "005930", "sk하이닉스": "000660", "SK하이닉스": "000660",
    "lg에너지솔루션": "373220", "LG에너지솔루션": "373220",
    "현대차": "005380", "naver": "035420", "NAVER": "035420",
    "네이버": "035420", "카카오": "035720", "기아": "000270",
    "셀트리온": "068270", "삼성바이오로직스": "207940", "포스코홀딩스": "005490",
}


def _listing():
    global _LISTING
    if _LISTING is None:
        _LISTING = fdr.StockListing("KRX")
    return _LISTING


def resolve(name_or_code):
    """종목명 또는 6자리 코드 -> (code, name). 못 찾으면 (None, None)."""
    q = (name_or_code or "").strip()
    if q.isdigit() and len(q) == 6:
        # 코드로 들어온 경우 이름 역조회 시도
        try:
            df = _listing()
            namecol = "Name" if "Name" in df.columns else df.columns[1]
            codecol = "Code" if "Code" in df.columns else df.columns[0]
            hit = df[df[codecol] == q]
            nm = hit.iloc[0][namecol] if len(hit) else q
            return q, str(nm)
        except Exception:
            return q, q
    if q in _KNOWN:
        return _KNOWN[q], q
    # 종목명으로 목록 검색
    try:
        df = _listing()
        namecol = "Name" if "Name" in df.columns else df.columns[1]
        codecol = "Code" if "Code" in df.columns else df.columns[0]
        exact = df[df[namecol] == q]
        if len(exact):
            r = exact.iloc[0]
            return str(r[codecol]), str(r[namecol])
        part = df[df[namecol].astype(str).str.contains(q, na=False)]
        if len(part):
            r = part.iloc[0]
            return str(r[codecol]), str(r[namecol])
    except Exception:
        pass
    return None, None


def _market_cap_jo(code, today):
    """pykrx로 시가총액(조원) 조회. 실패하면 None."""
    try:
        from pykrx import stock
        frm = (today - datetime.timedelta(days=10)).strftime("%Y%m%d")
        to = today.strftime("%Y%m%d")
        cap = stock.get_market_cap_by_date(frm, to, code)
        if cap is not None and len(cap):
            won = float(cap["시가총액"].iloc[-1])
            return round(won / 1e12, 1)  # 조원
    except Exception:
        pass
    return None


def collect(name_or_code):
    """
    종목 데이터 수집. 반환 dict:
      ok, code, name, asof(기준일), price_table_md, tech_bullets(list), market_cap_jo, facts(텍스트)
    데이터가 없으면 ok=False, error 메시지.
    """
    code, name = resolve(name_or_code)
    if not code:
        return {"ok": False, "error": f"'{name_or_code}' 종목을 찾지 못했습니다. 정확한 종목명이나 6자리 코드를 입력해 주세요."}

    today = datetime.date.today()
    start = today - datetime.timedelta(days=400)
    try:
        df = fdr.DataReader(code, start.isoformat(), today.isoformat())
    except Exception as e:
        return {"ok": False, "error": f"가격 데이터 조회 실패: {e}"}
    if df is None or len(df) < 20:
        return {"ok": False, "error": "가격 데이터가 부족합니다(상장 직후이거나 코드 오류일 수 있습니다)."}

    df = df.copy()
    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA60"] = df["Close"].rolling(60).mean()
    last = df.iloc[-1]
    asof = df.index[-1].date().isoformat()
    close = float(last["Close"])
    ma20 = float(last["MA20"]) if last["MA20"] == last["MA20"] else None
    ma60 = float(last["MA60"]) if last["MA60"] == last["MA60"] else None
    hi52, lo52 = float(df["Close"].max()), float(df["Close"].min())
    pos52 = (close - lo52) / (hi52 - lo52) * 100 if hi52 > lo52 else 0.0

    def chg(days):
        if len(df) > days:
            p = float(df["Close"].iloc[-1 - days])
            if p:
                return (close / p - 1) * 100
        return None

    chg1m, chg3m, chg6m = chg(20), chg(60), chg(120)
    vol6m = float(df["Volume"].tail(120).mean())

    # 차트용 가격표 (약 6개월, 7포인트 균등 샘플) — 실데이터
    tail = df.tail(126)
    n = len(tail)
    idxs = sorted(set(int(round(i * (n - 1) / 6)) for i in range(7)))
    rows = ["| 날짜 | 종가 |", "|---|---|"]
    for i in idxs:
        d = tail.index[i].date().isoformat()
        c = int(round(float(tail["Close"].iloc[i])))
        rows.append(f"| {d} | {c} |")
    price_table_md = "\n".join(rows)

    arrange = None
    if ma20 and ma60:
        arrange = "정배열(20일선 > 60일선)" if ma20 > ma60 else "역배열(20일선 < 60일선)"

    tech_bullets = []
    if arrange:
        gap20 = (close / ma20 - 1) * 100 if ma20 else None
        tech_bullets.append(
            f"종가 {close:,.0f}원으로 20일선 {ma20:,.0f}원·60일선 {ma60:,.0f}원 대비 {arrange} 상태입니다."
            + (f" (20일선 괴리 {gap20:+.1f}%)" if gap20 is not None else "")
        )
    tech_bullets.append(
        f"52주 고가 {hi52:,.0f}원·저가 {lo52:,.0f}원 범위에서 현재가는 {pos52:.0f}% 지점에 위치합니다."
    )
    chgs = []
    if chg1m is not None: chgs.append(f"1개월 {chg1m:+.1f}%")
    if chg3m is not None: chgs.append(f"3개월 {chg3m:+.1f}%")
    if chg6m is not None: chgs.append(f"6개월 {chg6m:+.1f}%")
    if chgs:
        tech_bullets.append("기간별 변동률은 " + " · ".join(chgs) + f", 6개월 일평균 거래량은 약 {vol6m:,.0f}주입니다.")

    cap = _market_cap_jo(code, today)

    # Claude에게 줄 사실 요약(수치 출처: FinanceDataReader/pykrx, 기준일 asof)
    facts = [f"종목명: {name} ({code})", f"기준일: {asof}", f"종가: {close:,.0f}원"]
    if ma20: facts.append(f"20일선: {ma20:,.0f}원")
    if ma60: facts.append(f"60일선: {ma60:,.0f}원")
    if arrange: facts.append(f"이동평균 배열: {arrange}")
    facts.append(f"52주 고/저: {hi52:,.0f} / {lo52:,.0f}원 (현재 위치 {pos52:.0f}%)")
    if chg6m is not None: facts.append(f"6개월 변동률: {chg6m:+.1f}%")
    if cap is not None: facts.append(f"시가총액: 약 {cap:,.1f}조원 (출처: pykrx)")

    return {
        "ok": True,
        "code": code,
        "name": name,
        "asof": asof,
        "price_table_md": price_table_md,
        "tech_bullets": tech_bullets,
        "market_cap_jo": cap,
        "facts": "\n".join(facts),
    }
