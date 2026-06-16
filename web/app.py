# -*- coding: utf-8 -*-
"""
간단한 웹앱: 종목명 입력 -> 애널리스트 팀(Claude API) 분석 -> PPTX 리포트 다운로드.
실행:  py web/app.py   (프로젝트 루트에서)  ->  http://127.0.0.1:5000
필요:  ANTHROPIC_API_KEY (.env 또는 환경변수), python-pptx / FinanceDataReader / pykrx / flask / anthropic
"""
import os
import sys
import subprocess

from flask import Flask, request, jsonify, send_file, render_template

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)            # 프로젝트 루트 (reports/ 가 여기 생김)
REPORTS = os.path.join(ROOT, "reports")
PPTX_DIR = os.path.join(REPORTS, "pptx")
BUILD = os.path.join(ROOT, ".claude", "skills", "report-pptx", "build_pptx.py")


def _load_env():
    """프로젝트 루트 .env 를 환경변수로 로드(있으면). 형식: KEY=VALUE"""
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()
import stock_data  # noqa: E402  (sys.path 에 web/ 포함됨 — 아래 main에서 보장)
import report      # noqa: E402

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or request.form
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify(ok=False, error="종목명을 입력해 주세요."), 400
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify(ok=False, error="ANTHROPIC_API_KEY가 설정되지 않았습니다. .env에 추가해 주세요."), 400

    # 1) 실데이터 수집
    info = stock_data.collect(query)
    if not info.get("ok"):
        return jsonify(ok=False, error=info.get("error", "데이터 수집 실패")), 400

    name = info["name"]
    try:
        # 2) Claude 분석 -> 마크다운
        md = report.generate_markdown(info)
        os.makedirs(REPORTS, exist_ok=True)
        md_path = os.path.join(REPORTS, name + ".md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md)

        # 3) PPTX 빌드 (py 런처, cwd=루트)
        proc = subprocess.run(
            ["py", BUILD, name],
            cwd=ROOT, capture_output=True, text=True, timeout=120,
        )
        out_path = os.path.join(PPTX_DIR, name + ".pptx")
        if not os.path.exists(out_path):
            return jsonify(ok=False,
                           error="PPTX 생성 실패: " + (proc.stderr or proc.stdout or "원인 불명")), 500
    except Exception as e:
        return jsonify(ok=False, error=f"리포트 생성 중 오류: {e}"), 500

    return jsonify(ok=True, name=name, code=info["code"], asof=info["asof"],
                   download=f"/download/{name}", build_log=(proc.stdout or "").strip())


@app.route("/download/<name>")
def download(name):
    path = os.path.join(PPTX_DIR, name + ".pptx")
    if not os.path.exists(path):
        return "파일을 찾을 수 없습니다.", 404
    return send_file(path, as_attachment=True, download_name=f"{name}_리포트.pptx")


if __name__ == "__main__":
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    app.run(host="127.0.0.1", port=5000, debug=False)
