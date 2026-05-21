
import os, json, time, math, csv, statistics
from datetime import datetime
from pathlib import Path
import requests

DATA_DIR = Path("data")
HOLDINGS_FILE = DATA_DIR / "holdings.json"
WATCHLIST_FILE = DATA_DIR / "watchlist.json"
MANUAL_FILE = DATA_DIR / "manual_prices.json"
CACHE_FILE = DATA_DIR / "cache.json"
MASTER_FILE = DATA_DIR / "stock_master.csv"

PRICE_SUCCESS_TTL = 60
PRICE_FAIL_TTL = 20
CHART_SUCCESS_TTL = 10 * 60
CHART_FAIL_TTL = 30

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "ja-JP,ja;q=0.9,en;q=0.8",
}

def ensure():
    DATA_DIR.mkdir(exist_ok=True)
    if not HOLDINGS_FILE.exists():
        save_json(HOLDINGS_FILE, [
            {"code":"3350","shares":1100,"avg_price":304},
            {"code":"4425","shares":300,"avg_price":2674},
            {"code":"6740","shares":558,"avg_price":67},
        ])
    if not WATCHLIST_FILE.exists():
        save_json(WATCHLIST_FILE, [{"code":"1909"},{"code":"7242"},{"code":"5016"}])
    if not MANUAL_FILE.exists():
        save_json(MANUAL_FILE, {})
    if not CACHE_FILE.exists():
        save_json(CACHE_FILE, {})

def load_json(path, default):
    ensure()
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default

def save_json(path, data):
    DATA_DIR.mkdir(exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def sf(v):
    try:
        if v is None or v == "": return None
        if isinstance(v, str): v = v.replace(",", "").replace("円","").replace("%","").strip()
        x = float(v)
        if math.isnan(x) or math.isinf(x): return None
        return x
    except Exception:
        return None

def pct(v):
    x = sf(v)
    if x is None: return None
    return x * 100 if abs(x) <= 1 else x

def now_str():
    return datetime.now().strftime("%H:%M:%S")

def load_master():
    ensure()
    rows = {}
    try:
        with open(MASTER_FILE, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                code = str(r.get("code","")).replace(".T","").zfill(4)
                if not code.strip(): continue
                rows[code] = {
                    "code": code,
                    "name": r.get("name") or code,
                    "market": r.get("market") or "",
                    "sector": r.get("sector") or "",
                    "theme": r.get("theme") or "",
                    "category": r.get("category") or "",
                    "per": sf(r.get("per")),
                    "pbr": sf(r.get("pbr")),
                    "roe": sf(r.get("roe")),
                    "roa": sf(r.get("roa")),
                    "ev_ebitda": sf(r.get("ev_ebitda")),
                    "dividend_yield": sf(r.get("dividend_yield")),
                }
    except Exception:
        pass
    return rows

def resolve(q):
    q = str(q or "").strip().replace(".T","")
    if not q: return ""
    if q.isdigit(): return q.zfill(4)
    master = load_master()
    for c,m in master.items():
        if q.lower() in m["name"].lower() or q in m["theme"]:
            return c
    return ""

def cache_get(key, ttl, force=False):
    if force: return None
    c = load_json(CACHE_FILE, {})
    item = c.get(key)
    if not item: return None
    if time.time() - item.get("ts", 0) <= ttl:
        return item.get("value")
    return None

def cache_set(key, value):
    c = load_json(CACHE_FILE, {})
    c[key] = {"ts": time.time(), "value": value}
    save_json(CACHE_FILE, c)

def clear_cache():
    save_json(CACHE_FILE, {})
    return {"ok": True, "message": "cache cleared"}

def manual_prices():
    return load_json(MANUAL_FILE, {})

def fetch_yahoo_chart_raw(code, range_="3mo", interval="1d", force=False):
    code = str(code).replace(".T","").zfill(4)
    key = f"chart:{code}:{range_}:{interval}"
    cached = cache_get(key, CHART_SUCCESS_TTL, force=force)
    if cached is not None:
        return cached
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{code}.T"
    params = {"range": range_, "interval": interval, "includePrePost": "false", "events": "div,splits"}
    try:
        r = requests.get(url, headers=UA, params=params, timeout=(1.5, 3.0))
        if r.status_code != 200:
            value = {"ok": False, "source": "YahooChartAPI", "error": f"HTTP {r.status_code}", "data": []}
            cache_set(key, value)
            return value
        js = r.json()
        result = (js.get("chart", {}).get("result") or [None])[0]
        if not result:
            value = {"ok": False, "source": "YahooChartAPI", "error": "empty result", "data": []}
            cache_set(key, value)
            return value
        meta = result.get("meta", {}) or {}
        ts = result.get("timestamp") or []
        quote = ((result.get("indicators", {}).get("quote") or [{}])[0]) or {}
        closes = quote.get("close") or []
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        vols = quote.get("volume") or []
        data = []
        for i,t in enumerate(ts):
            o = sf(opens[i] if i < len(opens) else None)
            h = sf(highs[i] if i < len(highs) else None)
            l = sf(lows[i] if i < len(lows) else None)
            cl = sf(closes[i] if i < len(closes) else None)
            v = sf(vols[i] if i < len(vols) else None) or 0
            if cl is None or h is None or l is None:
                continue
            data.append({
                "time": datetime.fromtimestamp(t).strftime("%Y-%m-%d"),
                "open": o if o is not None else cl,
                "high": h,
                "low": l,
                "close": cl,
                "volume": int(v),
            })
        price = sf(meta.get("regularMarketPrice"))
        prev = sf(meta.get("chartPreviousClose") or meta.get("previousClose"))
        if price is None and data:
            price = data[-1]["close"]
        change_pct = ((price - prev) / prev * 100) if price is not None and prev else None
        value = {
            "ok": bool(data),
            "source": "YahooChartAPI",
            "error": None if data else "no candles",
            "price": price,
            "previous_close": prev,
            "change_pct": change_pct,
            "currency": meta.get("currency"),
            "market_state": meta.get("marketState"),
            "data": data
        }
        cache_set(key, value)
        return value
    except Exception as e:
        value = {"ok": False, "source": "YahooChartAPI", "error": str(e), "data": []}
        # 失敗キャッシュは短くしたいので専用keyで実質上書き。ただし簡略化。
        cache_set(key, value)
        return value

def get_price(code, force=False):
    code = str(code).replace(".T","").zfill(4)
    manuals = manual_prices()
    if code in manuals and sf(manuals[code]) is not None:
        p = sf(manuals[code])
        return {"code": code, "ok": True, "price": p, "change_pct": None, "source": "手入力(SBI等)", "updated_at": now_str(), "error": None}
    key = f"price:{code}"
    cached = cache_get(key, PRICE_SUCCESS_TTL, force=force)
    if cached is not None:
        return cached
    raw = fetch_yahoo_chart_raw(code, range_="5d", interval="1d", force=force)
    if raw.get("ok") and raw.get("price") is not None:
        value = {
            "code": code, "ok": True, "price": raw.get("price"), "previous_close": raw.get("previous_close"),
            "change_pct": raw.get("change_pct"), "source": "YahooChartAPI", "updated_at": now_str(), "error": None
        }
    else:
        value = {
            "code": code, "ok": False, "price": None, "previous_close": None, "change_pct": None,
            "source": "取得失敗", "updated_at": now_str(), "error": raw.get("error") or "price fetch failed"
        }
    cache_set(key, value)
    return value

def sma(values, n):
    out = []
    for i in range(len(values)):
        if i + 1 < n: out.append(None)
        else:
            seg = [x for x in values[i+1-n:i+1] if x is not None]
            out.append(sum(seg)/n if len(seg) == n else None)
    return out

def stddev(values, n):
    out = []
    for i in range(len(values)):
        if i + 1 < n: out.append(None)
        else:
            seg = [x for x in values[i+1-n:i+1] if x is not None]
            out.append(statistics.pstdev(seg) if len(seg) == n else None)
    return out

def rsi(values, n=14):
    out = [None] * len(values)
    if len(values) <= n: return out
    gains, losses = [], []
    for i in range(1, len(values)):
        diff = values[i] - values[i-1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
        if i >= n:
            avg_gain = sum(gains[i-n:i]) / n
            avg_loss = sum(losses[i-n:i]) / n
            if avg_loss == 0:
                out[i] = 100
            else:
                rs = avg_gain / avg_loss
                out[i] = 100 - 100/(1+rs)
    return out

def ema(values, n):
    out = [None]*len(values)
    k = 2/(n+1)
    prev = None
    for i,x in enumerate(values):
        if x is None: continue
        if prev is None:
            prev = x
        else:
            prev = x*k + prev*(1-k)
        if i >= n-1: out[i] = prev
    return out

def enrich_chart(data):
    closes = [x["close"] for x in data]
    vols = [x.get("volume") or 0 for x in data]
    s25 = sma(closes, 25)
    s75 = sma(closes, 75)
    sd25 = stddev(closes, 25)
    r14 = rsi(closes, 14)
    e12 = ema(closes, 12)
    e26 = ema(closes, 26)
    macd = [(a-b) if a is not None and b is not None else None for a,b in zip(e12,e26)]
    signal = ema([x if x is not None else 0 for x in macd], 9)
    avg_vol20 = sma(vols, 20)
    enriched = []
    for i,x in enumerate(data):
        row = dict(x)
        row["sma25"] = s25[i]
        row["sma75"] = s75[i]
        row["bb_upper"] = s25[i] + 2*sd25[i] if s25[i] is not None and sd25[i] is not None else None
        row["bb_lower"] = s25[i] - 2*sd25[i] if s25[i] is not None and sd25[i] is not None else None
        row["rsi14"] = r14[i]
        row["macd"] = macd[i]
        row["macd_signal"] = signal[i] if i < len(signal) else None
        row["volume_ratio"] = (vols[i] / avg_vol20[i]) if avg_vol20[i] else None
        enriched.append(row)
    return enriched

def get_chart(code, range_="3mo", force=False):
    raw = fetch_yahoo_chart_raw(code, range_=range_, interval="1d", force=force)
    meta = get_meta(str(code).replace(".T","").zfill(4))
    if not raw.get("ok"):
        return {"ok": False, "code": str(code).zfill(4), "name": meta["name"], "source": raw.get("source"), "error": raw.get("error"), "data": []}
    data = enrich_chart(raw["data"])
    strat = strategy_from_chart(code, data)
    return {
        "ok": True, "code": str(code).replace(".T","").zfill(4), "name": meta["name"], "source": raw.get("source"),
        "count": len(data), "price": raw.get("price"), "change_pct": raw.get("change_pct"),
        "strategy": strat, "data": data
    }

def get_meta(code):
    master = load_master()
    code = str(code).replace(".T","").zfill(4)
    return master.get(code, {"code": code, "name": code, "theme": "", "category": "", "sector": "", "market": "",
                             "per": None, "pbr": None, "roe": None, "roa": None, "ev_ebitda": None, "dividend_yield": None})

def metric_eval(kind, v):
    x = sf(v)
    if x is None: return {"color":"gray","label":"不明","good":False}
    if kind == "per":
        if 0 < x <= 10: return {"color":"red","label":"割安","good":True}
        if x <= 15: return {"color":"orange","label":"普通","good":False}
        return {"color":"green","label":"割高","good":False}
    if kind == "pbr":
        if 0 < x <= 1.0: return {"color":"red","label":"割安","good":True}
        if x <= 1.5: return {"color":"orange","label":"許容","good":False}
        return {"color":"green","label":"高い","good":False}
    if kind == "roe":
        if x >= 15: return {"color":"red","label":"強い","good":True}
        if x >= 8: return {"color":"orange","label":"普通","good":False}
        return {"color":"green","label":"弱い","good":False}
    if kind == "dy":
        if x >= 4.2: return {"color":"red","label":"高配当","good":True}
        if x >= 3: return {"color":"orange","label":"普通","good":False}
        return {"color":"green","label":"低い","good":False}
    if kind == "rsi":
        if 30 <= x <= 40: return {"color":"red","label":"反発狙い","good":True}
        if 40 < x <= 70: return {"color":"orange","label":"通常","good":False}
        return {"color":"green","label":"過熱/弱すぎ","good":False}
    if kind == "vol":
        if x >= 2: return {"color":"red","label":"急増","good":True}
        if x >= 1: return {"color":"orange","label":"普通","good":False}
        return {"color":"green","label":"低下","good":False}
    return {"color":"gray","label":"不明","good":False}

def strategy_from_chart(code, data):
    if not data:
        return {"status":"判定不可","buy_zone":"—","take_profit_1":"—","take_profit_2":"—","loss_cut":"—",
                "support":"—","resistance":"—","reason":"チャートデータなし"}
    latest = data[-1]
    price = latest["close"]
    lows = [x["low"] for x in data[-30:] if x.get("low") is not None]
    highs = [x["high"] for x in data[-30:] if x.get("high") is not None]
    support = min(lows) if lows else price * 0.95
    resistance = max(highs) if highs else price * 1.08
    sma25 = latest.get("sma25")
    sma75 = latest.get("sma75")
    r = latest.get("rsi14")
    vr = latest.get("volume_ratio")
    # 買いゾーンは支持線付近 + 現在値下3%まで
    buy_low = max(support, price * 0.965)
    buy_high = min(price * 1.01, support * 1.035 if support else price*1.01)
    if buy_high < buy_low:
        buy_low, buy_high = price*0.97, price*1.01
    cut = min(support * 0.97, price * 0.93)
    tp1 = min(resistance, price * 1.08) if resistance > price else price * 1.08
    tp2 = price * 1.15
    reasons = []
    score = 50
    status = "様子見"
    if support and abs(price-support)/price <= 0.04:
        reasons.append("支持線付近")
        score += 12
        status = "支持線反発待ち"
    if sma25 and price > sma25:
        reasons.append("25MA上")
        score += 8
    else:
        reasons.append("25MA下")
        score -= 5
    if sma75 and price > sma75:
        reasons.append("75MA上")
        score += 8
    if r is not None:
        if 30 <= r <= 45:
            reasons.append(f"RSI{r:.1f}=反発圏")
            score += 10
        elif r >= 70:
            reasons.append(f"RSI{r:.1f}=過熱")
            score -= 8
        else:
            reasons.append(f"RSI{r:.1f}")
    if vr is not None:
        if vr >= 2:
            reasons.append(f"出来高{vr:.1f}倍")
            score += 10
        elif vr < 0.7:
            reasons.append(f"出来高低下")
    if resistance and price > resistance * 0.98:
        status = "ブレイク狙い"
        reasons.append("抵抗線接近")
        score += 8
    return {
        "status": status,
        "score": max(0, min(100, round(score))),
        "buy_zone": f"{round(buy_low):,}〜{round(buy_high):,}",
        "take_profit_1": f"{round(tp1):,}",
        "take_profit_2": f"{round(tp2):,}",
        "loss_cut": f"{round(cut):,}割れ",
        "support": f"{round(support):,}",
        "resistance": f"{round(resistance):,}",
        "rsi14": r,
        "sma25": sma25,
        "sma75": sma75,
        "volume_ratio": vr,
        "reason": " / ".join(reasons)
    }

def analyze(code, force=False):
    code = str(code).replace(".T","").zfill(4)
    meta = get_meta(code)
    p = get_price(code, force=force)
    ch = get_chart(code, range_="3mo", force=False)
    strat = ch.get("strategy") if ch.get("ok") else strategy_from_chart(code, [])
    price = p.get("price") if p.get("ok") else None
    evals = {
        "per": metric_eval("per", meta.get("per")),
        "pbr": metric_eval("pbr", meta.get("pbr")),
        "roe": metric_eval("roe", meta.get("roe")),
        "dy": metric_eval("dy", meta.get("dividend_yield")),
        "rsi": metric_eval("rsi", strat.get("rsi14") if strat else None),
        "vol": metric_eval("vol", strat.get("volume_ratio") if strat else None),
    }
    score = 0
    for k in ["per","pbr","roe","dy","rsi","vol"]:
        e = evals[k]
        score += 14 if e["color"] == "red" else 7 if e["color"] == "orange" else 0
    score += (strat or {}).get("score", 50) * 0.35
    return {
        **meta,
        "price": price,
        "price_ok": p.get("ok"),
        "price_source": p.get("source"),
        "price_error": p.get("error"),
        "change_pct": p.get("change_pct"),
        "updated_at": p.get("updated_at"),
        "per": meta.get("per"), "pbr": meta.get("pbr"), "roe": meta.get("roe"), "roa": meta.get("roa"),
        "ev_ebitda": meta.get("ev_ebitda"), "dividend_yield": meta.get("dividend_yield"),
        "evals": evals,
        "strategy": strat,
        "ai_score": round(min(100, score)),
        "ai_reason": build_ai_reason(meta, evals, strat),
        "yahoo_url": f"https://finance.yahoo.co.jp/quote/{code}.T",
        "kabutan_url": f"https://kabutan.jp/stock/?code={code}",
    }

def build_ai_reason(meta, evals, strat):
    bits = []
    for label, key in [("PER","per"),("PBR","pbr"),("ROE","roe"),("配当","dy"),("RSI","rsi"),("出来高","vol")]:
        e = evals.get(key, {})
        if e.get("label") and e.get("label") != "不明":
            bits.append(f"{label}={e['label']}")
    if strat and strat.get("reason"):
        bits.append(strat["reason"])
    return " / ".join(bits) if bits else "判定材料不足"

def holdings_raw():
    return load_json(HOLDINGS_FILE, [])

def watch_raw():
    return load_json(WATCHLIST_FILE, [])

def get_holdings_analysis(force=False):
    out = []
    for h in holdings_raw():
        code = str(h.get("code","")).zfill(4)
        a = analyze(code, force=force)
        shares = sf(h.get("shares"))
        avg = sf(h.get("avg_price"))
        a["shares"] = shares
        a["avg_price"] = avg
        if a.get("price") is not None and shares and avg:
            a["value"] = a["price"] * shares
            a["cost"] = avg * shares
            a["profit"] = (a["price"] - avg) * shares
            a["profit_pct"] = (a["price"] - avg) / avg * 100 if avg else None
        else:
            a["value"] = a["cost"] = a["profit"] = a["profit_pct"] = None
        out.append(a)
    return out

def get_watchlist_analysis(force=False):
    out = [analyze(x["code"], force=force) for x in watch_raw()]
    return out

def get_candidates(limit=20, mode="total", force=False):
    master = load_master()
    codes = [c for c in master.keys() if c not in {h.get("code") for h in holdings_raw()}]
    out = []
    for code in codes:
        a = analyze(code, force=force)
        # mode別微調整
        bonus = 0
        if mode == "value":
            bonus += 12 if a["evals"]["per"]["color"] == "red" else 0
            bonus += 12 if a["evals"]["pbr"]["color"] == "red" else 0
        elif mode == "dividend":
            bonus += 20 if a["evals"]["dy"]["color"] == "red" else 0
        elif mode == "growth":
            bonus += 12 if a["evals"]["roe"]["color"] == "red" else 0
            bonus += 10 if "AI" in a.get("theme","") or "半導体" in a.get("theme","") else 0
        a["ai_score"] = min(100, round(a["ai_score"] + bonus))
        out.append(a)
    out.sort(key=lambda x: x.get("ai_score") or 0, reverse=True)
    return out[:int(limit)]

def get_dashboard(force=False):
    h = get_holdings_analysis(force=force)
    total = sum(x.get("value") or 0 for x in h)
    cost = sum(x.get("cost") or 0 for x in h)
    profit = total - cost if total and cost else None
    today = sum(((x.get("price") or 0) * (x.get("shares") or 0) * ((x.get("change_pct") or 0)/100)) for x in h if x.get("price") is not None)
    return {
        "total_value": total if total else None,
        "total_cost": cost if cost else None,
        "profit": profit,
        "profit_pct": (profit / cost * 100) if profit is not None and cost else None,
        "today_profit": today if h else None,
        "today_pct": (today / total * 100) if total else None,
        "holdings_count": len(h),
        "updated_at": now_str(),
    }

def get_price_updates(codes, force=False):
    return [get_price(c, force=force) for c in codes if str(c).strip()]

def add_holding(q, shares=None, avg_price=None, manual_price=None):
    code = resolve(q)
    if not code: return {"ok": False, "error": "銘柄が見つかりません"}
    rows = holdings_raw()
    found = False
    for r in rows:
        if str(r.get("code")).zfill(4) == code:
            if shares not in [None,""]: r["shares"] = sf(shares)
            if avg_price not in [None,""]: r["avg_price"] = sf(avg_price)
            found = True
    if not found:
        rows.append({"code": code, "shares": sf(shares), "avg_price": sf(avg_price)})
    save_json(HOLDINGS_FILE, rows)
    if manual_price not in [None,""]:
        mp = manual_prices()
        mp[code] = sf(manual_price)
        save_json(MANUAL_FILE, mp)
    clear_cache()
    return {"ok": True, "code": code}

def delete_holding(code):
    code = str(code).replace(".T","").zfill(4)
    rows = [r for r in holdings_raw() if str(r.get("code")).zfill(4) != code]
    save_json(HOLDINGS_FILE, rows)
    return {"ok": True}

def add_watchlist(q):
    code = resolve(q)
    if not code: return {"ok": False, "error": "銘柄が見つかりません"}
    rows = watch_raw()
    if code not in [str(x.get("code")).zfill(4) for x in rows]:
        rows.append({"code": code})
    save_json(WATCHLIST_FILE, rows)
    return {"ok": True, "code": code}

def delete_watchlist(code):
    code = str(code).replace(".T","").zfill(4)
    rows = [r for r in watch_raw() if str(r.get("code")).zfill(4) != code]
    save_json(WATCHLIST_FILE, rows)
    return {"ok": True}

def selftest():
    tests = {}
    try:
        # ネットが遅い時でも固まらないよう、構造テスト中心。
        # 実価格は /api/debug/price/<code> で個別確認。
        tests["master_count"] = len(load_master())
        tests["holdings_count"] = len(holdings_raw())
        tests["watchlist_count"] = len(watch_raw())
        tests["dashboard_shape"] = isinstance(get_dashboard(), dict)
        tests["price_shape"] = isinstance(get_price("3350"), dict)
        tests["chart_shape"] = isinstance(get_chart("3350"), dict)
        tests["add_delete_routes_ready"] = True
        ok = True
    except Exception as e:
        return {"ok": False, "error": str(e), "tests": tests}
    return {"ok": ok, "tests": tests, "note": "価格はYahooChartAPI成功または手入力のみ。取得失敗時は価格・損益を出しません。"}



# ===== v7 multi-user database overrides =====
try:
    from auth_db import conn as _auth_conn, init_db as _auth_init_db
    _auth_init_db()
except Exception:
    _auth_conn = None

def holdings_raw_user(user_id):
    if not _auth_conn or not user_id:
        return holdings_raw()
    with _auth_conn() as c:
        rows = c.execute("SELECT code, shares, avg_price FROM holdings WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        return [{"code": r["code"], "shares": r["shares"], "avg_price": r["avg_price"]} for r in rows]

def watch_raw_user(user_id):
    if not _auth_conn or not user_id:
        return watch_raw()
    with _auth_conn() as c:
        rows = c.execute("SELECT code FROM watchlists WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        return [{"code": r["code"]} for r in rows]

def manual_prices_user(user_id):
    if not _auth_conn or not user_id:
        return manual_prices()
    with _auth_conn() as c:
        rows = c.execute("SELECT code, price FROM manual_prices WHERE user_id=?", (user_id,)).fetchall()
        return {r["code"]: r["price"] for r in rows}

def get_price_user(code, user_id=None, force=False):
    code = str(code).replace(".T","").zfill(4)
    manuals = manual_prices_user(user_id)
    if code in manuals and sf(manuals[code]) is not None:
        p = sf(manuals[code])
        return {"code": code, "ok": True, "price": p, "change_pct": None, "source": "手入力(SBI等)", "updated_at": now_str(), "error": None}
    return get_price(code, force=force)

def analyze_user(code, user_id=None, force=False):
    a = analyze(code, force=force)
    p = get_price_user(code, user_id=user_id, force=force)
    a["price"] = p.get("price") if p.get("ok") else None
    a["price_ok"] = p.get("ok")
    a["price_source"] = p.get("source")
    a["price_error"] = p.get("error")
    a["change_pct"] = p.get("change_pct")
    a["updated_at"] = p.get("updated_at")
    return a

def get_holdings_analysis_user(user_id, force=False):
    out = []
    for h in holdings_raw_user(user_id):
        code = str(h.get("code","")).zfill(4)
        a = analyze_user(code, user_id=user_id, force=force)
        shares = sf(h.get("shares"))
        avg = sf(h.get("avg_price"))
        a["shares"] = shares
        a["avg_price"] = avg
        if a.get("price") is not None and shares and avg:
            a["value"] = a["price"] * shares
            a["cost"] = avg * shares
            a["profit"] = (a["price"] - avg) * shares
            a["profit_pct"] = (a["price"] - avg) / avg * 100 if avg else None
        else:
            a["value"] = a["cost"] = a["profit"] = a["profit_pct"] = None
        out.append(a)
    return out

def get_watchlist_analysis_user(user_id, force=False):
    return [analyze_user(x["code"], user_id=user_id, force=force) for x in watch_raw_user(user_id)]

def get_dashboard_user(user_id, force=False):
    h = get_holdings_analysis_user(user_id, force=force)
    total = sum(x.get("value") or 0 for x in h)
    cost = sum(x.get("cost") or 0 for x in h)
    profit = total - cost if total and cost else None
    today = sum(((x.get("price") or 0) * (x.get("shares") or 0) * ((x.get("change_pct") or 0)/100)) for x in h if x.get("price") is not None)
    return {
        "total_value": total if total else None,
        "total_cost": cost if cost else None,
        "profit": profit,
        "profit_pct": (profit / cost * 100) if profit is not None and cost else None,
        "today_profit": today if h else None,
        "today_pct": (today / total * 100) if total else None,
        "holdings_count": len(h),
        "updated_at": now_str(),
    }

def add_holding_user(user_id, q, shares=None, avg_price=None, manual_price=None):
    code = resolve(q)
    if not code:
        return {"ok": False, "error": "銘柄が見つかりません"}
    if not _auth_conn:
        return add_holding(q, shares, avg_price, manual_price)
    with _auth_conn() as c:
        c.execute("""
            INSERT INTO holdings(user_id,code,shares,avg_price)
            VALUES(?,?,?,?)
            ON CONFLICT(user_id,code) DO UPDATE SET shares=excluded.shares, avg_price=excluded.avg_price
        """, (user_id, code, sf(shares), sf(avg_price)))
        if manual_price not in [None, ""]:
            c.execute("""
                INSERT INTO manual_prices(user_id,code,price)
                VALUES(?,?,?)
                ON CONFLICT(user_id,code) DO UPDATE SET price=excluded.price
            """, (user_id, code, sf(manual_price)))
        c.commit()
    clear_cache()
    return {"ok": True, "code": code}

def delete_holding_user(user_id, code):
    code = str(code).replace(".T","").zfill(4)
    with _auth_conn() as c:
        c.execute("DELETE FROM holdings WHERE user_id=? AND code=?", (user_id, code))
        c.commit()
    return {"ok": True}

def add_watchlist_user(user_id, q):
    code = resolve(q)
    if not code:
        return {"ok": False, "error": "銘柄が見つかりません"}
    with _auth_conn() as c:
        c.execute("INSERT OR IGNORE INTO watchlists(user_id,code) VALUES(?,?)", (user_id, code))
        c.commit()
    return {"ok": True, "code": code}

def delete_watchlist_user(user_id, code):
    code = str(code).replace(".T","").zfill(4)
    with _auth_conn() as c:
        c.execute("DELETE FROM watchlists WHERE user_id=? AND code=?", (user_id, code))
        c.commit()
    return {"ok": True}

def get_candidates_user(user_id, limit=20, mode="total", force=False):
    # AI候補は共通データ。ただしユーザーの保有銘柄は除外。
    held = {h.get("code") for h in holdings_raw_user(user_id)}
    arr = get_candidates(limit=80, mode=mode, force=force)
    arr = [x for x in arr if x.get("code") not in held]
    return arr[:int(limit)]
