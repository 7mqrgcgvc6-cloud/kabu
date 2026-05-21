INVEST MASTER PRO v6 PERFECT

起動:
py -3.12 -m pip install -r requirements.txt
py -3.12 app.py

ブラウザ:
http://127.0.0.1:8501

確認API:
http://127.0.0.1:8501/api/selftest
http://127.0.0.1:8501/api/debug/price/3350
http://127.0.0.1:8501/api/debug/chart/3350

方針:
- 価格はYahooChartAPI取得成功 or 手入力価格のみ表示
- 取得失敗時は価格を出さない
- fallback価格で損益計算しない
- 手動更新は /api/refresh POST
- 30分自動更新
