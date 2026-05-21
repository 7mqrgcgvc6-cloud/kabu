
from flask import Flask, jsonify, request, send_from_directory, session, redirect
from functools import wraps
import os
from stock_engine import *
from auth_db import init_db, create_user, verify_user, get_user, seed_default_user

app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-this-secret")
init_db()
if os.environ.get("DISABLE_DEFAULT_USER") != "1":
    seed_default_user()

def current_user():
    uid = session.get("user_id")
    return get_user(uid) if uid else None

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify({"ok": False, "error": "login_required"}), 401
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/api/me")
def api_me():
    u = current_user()
    return jsonify({"ok": True, "logged_in": bool(u), "user": u})

@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True)
    res = create_user(data.get("username"), data.get("password"))
    if res.get("ok"):
        session["user_id"] = res["user_id"]
    return jsonify(res)

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    u = verify_user(data.get("username"), data.get("password"))
    if not u:
        return jsonify({"ok": False, "error": "ユーザー名またはパスワードが違います"}), 401
    session["user_id"] = u["id"]
    return jsonify({"ok": True, "user": u})

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})

@app.route("/api/dashboard")
@login_required
def api_dashboard():
    return jsonify(get_dashboard_user(current_user()["id"], force=request.args.get("force")=="1"))

@app.route("/api/holdings")
@login_required
def api_holdings():
    return jsonify(get_holdings_analysis_user(current_user()["id"], force=request.args.get("force")=="1"))

@app.route("/api/watchlist")
@login_required
def api_watchlist():
    return jsonify(get_watchlist_analysis_user(current_user()["id"], force=request.args.get("force")=="1"))

@app.route("/api/candidates")
@login_required
def api_candidates():
    return jsonify(get_candidates_user(
        current_user()["id"],
        limit=int(request.args.get("limit", 20)),
        mode=request.args.get("mode", "total"),
        force=request.args.get("force")=="1"
    ))

@app.route("/api/ai-candidates")
@login_required
def api_ai_candidates():
    return api_candidates()

@app.route("/api/prices")
@login_required
def api_prices():
    codes = request.args.get("codes","").split(",")
    uid = current_user()["id"]
    return jsonify([get_price_user(c, uid, force=request.args.get("force")=="1") for c in codes if str(c).strip()])

@app.route("/api/chart/<code>")
@login_required
def api_chart(code):
    return jsonify(get_chart(code, range_=request.args.get("range","3mo"), force=request.args.get("force")=="1"))

@app.route("/api/strategy/<code>")
@login_required
def api_strategy(code):
    ch = get_chart(code, range_=request.args.get("range","3mo"), force=request.args.get("force")=="1")
    return jsonify(ch.get("strategy") if ch.get("ok") else ch)

@app.route("/api/detail/<code>")
@login_required
def api_detail(code):
    return jsonify(analyze_user(code, current_user()["id"], force=request.args.get("force")=="1"))

@app.route("/api/holding/add", methods=["POST"])
@login_required
def api_add_holding():
    data = request.get_json(force=True)
    return jsonify(add_holding_user(current_user()["id"], data.get("query",""), data.get("shares"), data.get("avg_price"), data.get("manual_price")))

@app.route("/api/holding/delete", methods=["POST"])
@login_required
def api_delete_holding():
    data = request.get_json(force=True)
    return jsonify(delete_holding_user(current_user()["id"], data.get("code","")))

@app.route("/api/watchlist/add", methods=["POST"])
@login_required
def api_add_watchlist():
    data = request.get_json(force=True)
    return jsonify(add_watchlist_user(current_user()["id"], data.get("query","")))

@app.route("/api/watchlist/delete", methods=["POST"])
@login_required
def api_delete_watchlist():
    data = request.get_json(force=True)
    return jsonify(delete_watchlist_user(current_user()["id"], data.get("code","")))

@app.route("/api/refresh", methods=["GET","POST"])
@login_required
def api_refresh():
    clear_cache()
    return jsonify({"ok": True, "message": "cache cleared", "dashboard": get_dashboard_user(current_user()["id"], force=True)})

@app.route("/api/reset-cache", methods=["POST"])
@login_required
def api_reset_cache():
    return jsonify(clear_cache())

@app.route("/api/debug/price/<code>")
@login_required
def api_debug_price(code):
    return jsonify(get_price_user(code, current_user()["id"], force=True))

@app.route("/api/debug/chart/<code>")
@login_required
def api_debug_chart(code):
    return jsonify(get_chart(code, range_=request.args.get("range","3mo"), force=True))

@app.route("/api/selftest")
def api_selftest():
    return jsonify({
        "ok": True,
        "auth": "enabled",
        "routes": ["/api/register","/api/login","/api/me","/api/logout","/api/holdings","/api/candidates"],
        "note": "ログイン後に個人別 holdings/watchlist をSQLiteに保存"
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",8501)), debug=False)
