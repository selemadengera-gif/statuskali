import os, re, secrets, sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from db import connect, init_db
from payments import create_payment_instruction

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, instance_path=os.path.join(BASE, "instance"))
os.makedirs(app.instance_path, exist_ok=True)
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY", secrets.token_hex(32)),
                  MAX_CONTENT_LENGTH=8*1024*1024, SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE","0")=="1")
DB_PATH = os.getenv("DATABASE_PATH", os.path.join(app.instance_path, "statuskali.sqlite3"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
PAYMENT_PROVIDER = os.getenv("PAYMENT_PROVIDER", "manual")
ALLOWED_EXT = {"png","jpg","jpeg","webp"}

def db():
    return connect(DB_PATH)

def csrf_token():
    if "csrf" not in session: session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]

@app.context_processor
def inject_globals():
    return {"csrf_token": csrf_token, "current_user": get_user(), "now_year": datetime.now().year}

def get_user():
    uid = session.get("uid")
    if not uid: return None
    with db() as c: return c.execute("SELECT id,username,display_name,email FROM users WHERE id=?", (uid,)).fetchone()

def require_user(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not get_user(): flash("Please sign in first.", "error"); return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapped

def require_admin(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not session.get("admin"): return redirect(url_for("admin_login"))
        return fn(*a, **kw)
    return wrapped

@app.before_request
def protect_posts():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            abort(400, "Invalid or expired form token. Reload and try again.")

@app.route("/")
def home():
    return render_template("index.html", provider=PAYMENT_PROVIDER)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username","").strip().lower()
        display = request.form.get("display_name","").strip()[:60]
        email = request.form.get("email","").strip().lower()[:120]
        password = request.form.get("password","")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,23}", username): flash("Username: 3–24 letters, numbers, _ or -.", "error")
        elif len(password) < 10: flash("Use a password with at least 10 characters.", "error")
        elif not display: flash("Enter your display name.", "error")
        else:
            try:
                with db() as c:
                    c.execute("INSERT INTO users(username,display_name,email,password_hash,created_at) VALUES(?,?,?,?,?)",
                              (username,display,email,generate_password_hash(password),datetime.now(timezone.utc).isoformat()))
                flash("Account created. Sign in to continue.", "success"); return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("That username or email is already registered.", "error")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        identity=request.form.get("identity","").strip().lower(); password=request.form.get("password","")
        with db() as c: user=c.execute("SELECT * FROM users WHERE username=? OR email=?", (identity,identity)).fetchone()
        if user and check_password_hash(user["password_hash"],password):
            session.clear(); session["uid"]=user["id"]; session["csrf"]=secrets.token_urlsafe(24)
            return redirect(url_for("dashboard"))
        flash("Incorrect sign-in details.", "error")
    return render_template("auth.html", mode="login")

@app.post("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/dashboard")
@require_user
def dashboard():
    u=get_user()
    with db() as c:
        payments=c.execute("SELECT * FROM payments WHERE user_id=? ORDER BY id DESC LIMIT 10",(u["id"],)).fetchall()
        bio=c.execute("SELECT * FROM bios WHERE user_id=?",(u["id"],)).fetchone()
        links=c.execute("SELECT * FROM bio_links WHERE user_id=? ORDER BY position,id",(u["id"],)).fetchall()
        premium=c.execute("SELECT premium_until FROM users WHERE id=?",(u["id"],)).fetchone()["premium_until"]
    return render_template("dashboard.html",payments=payments,bio=bio,links=links,premium=premium)

@app.post("/payment")
@require_user
def payment_submit():
    kind=request.form.get("kind","")
    prices={"photo_hd":1000,"poster_status":500,"poster_profile":500,"poster_instagram":1000,"bio_premium":2000}
    if kind not in prices: abort(400)
    code=request.form.get("payment_code","").strip()[:80]
    phone=request.form.get("phone","").strip()[:25]
    if len(code)<4 or not re.fullmatch(r"[+0-9 -]{9,20}",phone):
        flash("Enter a valid payment reference and Tanzanian phone number.", "error"); return redirect(url_for("dashboard"))
    instruction=create_payment_instruction(PAYMENT_PROVIDER, kind, prices[kind], phone)
    with db() as c:
        c.execute("INSERT INTO payments(user_id,kind,amount,phone,payment_code,status,provider_note,created_at) VALUES(?,?,?,?,?,'pending',?,?)",
                  (get_user()["id"],kind,prices[kind],phone,code,instruction,datetime.now(timezone.utc).isoformat()))
    flash("Payment submitted for admin verification. Nothing is unlocked until approval.", "success")
    return redirect(url_for("dashboard"))

@app.post("/bio/save")
@require_user
def bio_save():
    u=get_user(); title=request.form.get("bio_name","").strip()[:60]; bio=request.form.get("bio_text","").strip()[:180]
    color=request.form.get("color","#b7ff35")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",color): color="#b7ff35"
    with db() as c:
        c.execute("INSERT INTO bios(user_id,name,bio,color) VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET name=excluded.name,bio=excluded.bio,color=excluded.color",
                  (u["id"],title or u["display_name"],bio,color))
    flash("Bio page updated.", "success"); return redirect(url_for("dashboard"))

@app.post("/bio/link/add")
@require_user
def bio_link_add():
    u=get_user(); label=request.form.get("label","").strip()[:40]; target=request.form.get("url","").strip()[:500]
    if not label or not re.match(r"^https://",target): flash("Add a label and a secure https:// link.", "error")
    else:
        with db() as c:
            user=c.execute("SELECT premium_until FROM users WHERE id=?",(u["id"],)).fetchone()
            premium=bool(user["premium_until"] and user["premium_until"]>datetime.now(timezone.utc).isoformat())
            count=c.execute("SELECT COUNT(*) n FROM bio_links WHERE user_id=?",(u["id"],)).fetchone()["n"]
            if not premium and count>=3: flash("Free pages allow 3 links. Upgrade to Premium for unlimited links.", "error")
            else: c.execute("INSERT INTO bio_links(user_id,label,url,position) VALUES(?,?,?,?)",(u["id"],label,target,count)); flash("Link added.", "success")
    return redirect(url_for("dashboard"))

@app.post("/bio/link/<int:link_id>/delete")
@require_user
def bio_link_delete(link_id):
    with db() as c: c.execute("DELETE FROM bio_links WHERE id=? AND user_id=?",(link_id,get_user()["id"]))
    flash("Link removed.", "success"); return redirect(url_for("dashboard"))

@app.get("/@<username>")
def public_bio(username):
    with db() as c:
        u=c.execute("SELECT id,username,display_name,premium_until FROM users WHERE username=?",(username.lower(),)).fetchone()
        if not u: abort(404)
        bio=c.execute("SELECT * FROM bios WHERE user_id=?",(u["id"],)).fetchone()
        links=c.execute("SELECT * FROM bio_links WHERE user_id=? ORDER BY position,id",(u["id"],)).fetchall()
    premium=bool(u["premium_until"] and u["premium_until"]>datetime.now(timezone.utc).isoformat())
    return render_template("public_bio.html",u=u,bio=bio,links=links,premium=premium)

@app.get("/go/<int:link_id>")
def link_redirect(link_id):
    with db() as c:
        link=c.execute("SELECT url FROM bio_links WHERE id=?",(link_id,)).fetchone()
        if not link: abort(404)
        c.execute("INSERT INTO link_clicks(link_id,clicked_at) VALUES(?,?)",(link_id,datetime.now(timezone.utc).isoformat()))
    return redirect(link["url"], code=302)

@app.route("/admin/login",methods=["GET","POST"])
def admin_login():
    if request.method=="POST":
        with db() as c: admin_row=c.execute("SELECT password_hash FROM admin_config WHERE id=1").fetchone()
        if not admin_row: flash("Set ADMIN_PASSWORD in the hosting environment and restart the app.", "error")
        elif check_password_hash(admin_row["password_hash"],request.form.get("password","")):
            session.clear(); session["admin"]=True; session["csrf"]=secrets.token_urlsafe(24); return redirect(url_for("admin"))
        else: flash("Incorrect admin password.", "error")
    return render_template("admin_login.html")

@app.route("/admin")
@require_admin
def admin():
    with db() as c:
        users=c.execute("SELECT id,username,display_name,email,created_at,premium_until FROM users ORDER BY id DESC").fetchall()
        payments=c.execute("SELECT p.*,u.username FROM payments p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC").fetchall()
        templates=c.execute("SELECT * FROM templates ORDER BY id DESC").fetchall()
    return render_template("admin.html",users=users,payments=payments,templates=templates)

@app.post("/admin/payment/<int:payment_id>/<action>")
@require_admin
def admin_payment(payment_id,action):
    if action not in ("approve","reject"): abort(404)
    with db() as c:
        p=c.execute("SELECT * FROM payments WHERE id=?",(payment_id,)).fetchone()
        if not p: abort(404)
        if p["status"]=="pending":
            c.execute("UPDATE payments SET status=?,reviewed_at=? WHERE id=?",(action+"d" if action=="approve" else "rejected",datetime.now(timezone.utc).isoformat(),payment_id))
            if action=="approve":
                if p["kind"]=="bio_premium":
                    until=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
                    c.execute("UPDATE users SET premium_until=? WHERE id=?",(until,p["user_id"]))
                else:
                    c.execute("INSERT OR IGNORE INTO entitlements(user_id,kind,payment_id,created_at) VALUES(?,?,?,?)",
                              (p["user_id"],p["kind"],p["id"],datetime.now(timezone.utc).isoformat()))
    flash("Payment "+("approved and access granted." if action=="approve" else "rejected."),"success")
    return redirect(url_for("admin"))

@app.post("/admin/template")
@require_admin
def admin_template_add():
    name=request.form.get("name","").strip()[:60]; category=request.form.get("category","Business").strip()[:40]
    if name:
        with db() as c: c.execute("INSERT INTO templates(name,category,created_at) VALUES(?,?,?)",(name,category,datetime.now(timezone.utc).isoformat()))
        flash("Template entry added.","success")
    return redirect(url_for("admin"))

@app.get("/api/entitlement/<kind>")
@require_user
def entitlement(kind):
    with db() as c:
        row=c.execute("SELECT 1 FROM entitlements WHERE user_id=? AND kind=?",(get_user()["id"],kind)).fetchone()
    return jsonify({"unlocked":bool(row)})

@app.get("/health")
def health(): return jsonify({"status":"ok","app":"StatusKali"})

@app.get("/photo")
@require_user
def photo_editor():
    return render_template("editor.html",mode="Cool Photo Maker",choices=["Coding","Artist","Businessperson","Football Player","College Student","Birthday"])
@app.get("/poster")
@require_user
def poster_editor():
    return render_template("editor.html",mode="Status / Poster Maker",choices=["Birthday","Business","New Song","Football","Thank You","Product Offer"])

init_db(DB_PATH)
# Bootstrap/update the stored admin hash from the environment. Plaintext is never written to SQLite.
if ADMIN_PASSWORD:
    with db() as c:
        existing=c.execute("SELECT password_hash FROM admin_config WHERE id=1").fetchone()
        if not existing or not check_password_hash(existing["password_hash"], ADMIN_PASSWORD):
            c.execute("INSERT INTO admin_config(id,password_hash,updated_at) VALUES(1,?,datetime('now')) ON CONFLICT(id) DO UPDATE SET password_hash=excluded.password_hash,updated_at=excluded.updated_at",
                      (generate_password_hash(ADMIN_PASSWORD),))
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.getenv("PORT","5000")),debug=os.getenv("FLASK_DEBUG")=="1")
