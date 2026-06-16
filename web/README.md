# 🖥️ 웹앱 — 종목명 → PPTX 리포트

종목명을 입력하면 **실시간 시세 수집 → Claude 분석(웹검색 포함) → 7슬라이드 PPTX**를 자동으로 만들어
다운로드해 주는 간단한 Flask 웹앱입니다.

## 동작 흐름
```
종목명 입력
  → ① FinanceDataReader·pykrx 로 실시간 시세 수집 (무키)
  → ② Claude(claude-opus-4-8)가 재무·뉴스·리스크·종합 작성 (web_search 근거 포함)
  → ③ report-pptx 스킬로 7슬라이드 PPTX 빌드
  → ⬇ 다운로드
```
> 가격/추세 차트는 **백엔드가 수집한 실데이터**를 그대로 넣어 수치 조작을 막습니다.
> 나머지 분석은 Claude가 작성하며, 모든 수치에 출처·기준일을 답니다. (학습용 · 매수/매도 의견 아님)

## 준비 (1회)
1. 라이브러리 설치
   ```bash
   py -m pip install -r web/requirements.txt
   ```
2. Claude API 키를 프로젝트 루트 `.env`에 추가
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```
   > `.env`는 `.gitignore`로 보호되어 GitHub에 올라가지 않습니다.

## 실행
프로젝트 루트에서:
```bash
py web/app.py
```
브라우저로 **http://127.0.0.1:5000** 접속 → 종목명 입력 → 1~2분 후 PPTX 다운로드.

## 파일
| 파일 | 역할 |
|---|---|
| `app.py` | Flask 서버 (`/` 입력화면 · `/generate` 생성 · `/download/<종목>` 다운로드) |
| `stock_data.py` | 실시간 시세 수집(가격표·이동평균·52주·변동률·시가총액) |
| `report.py` | Claude API로 분석 마크다운 생성 + 실데이터 주입 |
| `templates/index.html` | 입력 화면 (웜 크림 + 네이비 단일 액센트) |

## 참고
- 파이썬은 반드시 **`py` 런처**로 실행하세요(`python`/`python3`는 Windows 스토어 스텁이라 죽습니다).
- 시가총액(pykrx)은 최신 버전이 KRX 로그인을 요구하면 자동으로 생략됩니다(나머지는 정상 동작).
- 완성된 리포트는 `reports/{종목}.md` 와 `reports/pptx/{종목}.pptx` 에 저장됩니다.
