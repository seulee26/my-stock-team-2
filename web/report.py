# -*- coding: utf-8 -*-
"""
Claude API(claude-opus-4-8)로 리서치 리포트 마크다운을 생성한다.
- 가격/추세 섹션은 백엔드가 수집한 '실데이터'를 그대로 주입(수치 조작 방지).
- 나머지 섹션(개요·재무·뉴스·리스크·종합)은 Claude가 web_search로 근거를 찾아 작성.
- 산출 형식은 report-pptx 빌더가 파싱하는 ## 섹션 헤더 규약을 따른다.
"""
import anthropic

MODEL = "claude-opus-4-8"

SYSTEM = """당신은 증권사 리서치센터의 애널리스트입니다. 가치투자 관점에서 한국 상장사 리포트를 작성합니다.

[작성 규칙]
- 문체는 "~입니다" 체로 통일하고, 각 섹션은 두괄식(결론 먼저)으로 씁니다.
- 모든 수치 옆에 반드시 (출처: OOO, 기준일 YYYY-MM-DD) 형식으로 출처와 기준일을 적습니다.
- web_search로 확인되지 않는 수치는 적지 말고 "확인 불가" 또는 "근거 부족"으로 명시합니다.
- 매수·매도·목표가·"강력 추천"·"적극 매수" 같은 단정 표현은 절대 쓰지 않습니다. 판단 근거까지만 제시합니다.
- 추정/불확실한 내용은 "근거 부족"으로 솔직히 표기합니다.

[출력 형식 — 정확히 이 마크다운 구조로만 출력하고 다른 말은 붙이지 않습니다]
## 종목 개요
- (사업·시장 위치 등 2~3개 불릿. 시가총액 등 수치엔 출처/기준일)

## 재무 요약
| 항목 | (연도) | (연도) | (연도) |
|---|---|---|---|
| 매출액(조) | … | … | … |
| 영업이익(조) | … | … | … |
| 당기순이익(조) | … | … | … |
(출처: …, 기준일 …)
- (재무 추세 코멘트 1~2줄, 수치엔 출처)

## 뉴스 · 심리
- (최근 핵심 이슈/공시 3~5개, 각 줄 끝에 (출처: 매체/공시, 기준일))
- 시장 심리: (한 줄)

## 리스크
- (핵심 리스크 3가지 + 모니터링 포인트. 사실 기반)

## 종합
- (한 줄 종합 의견. 판단 근거 제시까지만, 매수/매도 단정 금지)

[중요]
- 재무 표는 web_search로 찾은 실제 연간 실적(최근 3개년)을 채우고, 못 찾은 칸은 "확인 불가"로 둡니다.
- 표의 항목명에는 반드시 "매출", "영업이익", "순이익" 글자가 들어가야 합니다.
- '## 가격 / 추세' 섹션은 절대 직접 만들지 마세요. 백엔드가 실데이터로 채웁니다.
"""

USER_TMPL = """다음 종목의 리서치 리포트를 위 형식으로 작성해 주세요.

종목: {name} ({code})

[백엔드가 수집한 시세 사실 — 그대로 신뢰해도 됩니다]
{facts}

위 시세 수치는 가격/추세 섹션에서 백엔드가 직접 사용하니, 당신은 개요·재무·뉴스·리스크·종합 섹션만 작성하면 됩니다.
재무 실적과 최근 뉴스/이슈는 web_search로 직접 찾아 출처와 함께 적어 주세요."""


def _ask_claude(name, code, facts):
    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY 환경변수 사용
    tools = [{"type": "web_search_20260209", "name": "web_search"}]
    messages = [{"role": "user", "content": USER_TMPL.format(name=name, code=code, facts=facts)}]

    for _ in range(8):  # web_search 서버툴이 pause_turn으로 끊길 수 있어 이어 받기
        with client.messages.stream(
            model=MODEL,
            max_tokens=8000,
            system=SYSTEM,
            tools=tools,
            messages=messages,
        ) as stream:
            msg = stream.get_final_message()

        if msg.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": msg.content})
            continue

        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return text.strip()

    raise RuntimeError("Claude 응답을 완료하지 못했습니다(web_search 반복 한도 초과).")


def generate_markdown(info):
    """수집 dict(info) -> report-pptx가 읽는 완성 마크다운 문자열."""
    name, code, asof = info["name"], info["code"], info["asof"]
    body = _ask_claude(name, code, info["facts"])

    # 안전장치: Claude가 실수로 가격/추세 섹션을 넣었으면 제거(백엔드 실데이터로 대체)
    cleaned = []
    skip = False
    for ln in body.splitlines():
        if ln.startswith("## "):
            skip = any(k in ln for k in ("가격", "추세", "차트", "주가"))
        if not skip:
            cleaned.append(ln)
    body = "\n".join(cleaned).strip()

    # 실데이터 가격/추세 섹션 조립
    price_section = "## 가격 / 추세\n" + info["price_table_md"] + "\n"
    for b in info["tech_bullets"]:
        price_section += f"- {b}\n"
    price_section += f"(출처: FinanceDataReader, 기준일 {asof})\n"

    # 본문에서 종합 섹션을 맨 뒤로 보내고 그 앞에 가격 섹션 삽입 (논리적 순서)
    header = f"# {name}\n작성일: {asof}\n\n"
    if "## 종합" in body:
        pre, post = body.split("## 종합", 1)
        md = header + pre.rstrip() + "\n\n" + price_section + "\n## 종합" + post
    else:
        md = header + body + "\n\n" + price_section
    return md
