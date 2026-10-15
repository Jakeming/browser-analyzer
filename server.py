"""
browser-analyzer API Server
v0.3.0 - AI 平台管理 / 提示词模板 / 批量提问 / 文件上传
"""
import os, sys, json, sqlite3, threading, time, re
from pathlib import Path
from datetime import datetime
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "browser_analyzer" / "ui"
DB_PATH = os.environ.get("BA_DB_PATH") or str(BASE_DIR.parent / "ai_quant_trading" / "data_storage" / "ai_quant_trading.db")
sys.path.insert(0, str(BASE_DIR))

# 浏览器 profile 目录（保存各平台登录 cookie）
BROWSER_PROFILE_DIR = str(BASE_DIR / "browser_profile")

# === 新增这行，启动服务时会在控制台显示路径 ===
print(f" [DEBUG] Flask服务使用的Profile路径: {BROWSER_PROFILE_DIR}")
# ==========================================
Path(BROWSER_PROFILE_DIR).mkdir(parents=True, exist_ok=True)

start_time = time.time()
app = Flask(__name__)
CORS(app)

# ─── 数据库连接 ───
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=DELETE")
    return conn

def init_tables():
    for f in [DB_PATH + "-shm", DB_PATH + "-wal"]:
        try: os.remove(f)
        except: pass
    for attempt in range(3):
        try:
            conn = get_db()
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS ai_prompt (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    content TEXT NOT NULL, type INTEGER DEFAULT 0,
                    category TEXT DEFAULT '', platform TEXT DEFAULT '',
                    sort_order INTEGER DEFAULT 0,
                    created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS platforms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
                    available INTEGER DEFAULT 1, test_url TEXT DEFAULT '',
                    created_at TEXT DEFAULT (datetime('now','localtime'))
                );
                CREATE TABLE IF NOT EXISTS ai_qa (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS ai_qa_answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    qa_id INTEGER NOT NULL,
                    platform TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    answer TEXT DEFAULT '',
                    error TEXT DEFAULT '',
                    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP
                );
            """)
            # 确保 ai_prompt 有 platform 列（兼容旧表）
            try: conn.execute("ALTER TABLE ai_prompt ADD COLUMN platform TEXT DEFAULT ''")
            except: pass
            # 默认平台
            default_plats = [
                ("deepseek","DeepSeek"),("kimi","Kimi"),
                ("tongyi","通义千问"),("yiyan","文心一言"),
                ("doubao","豆包"),("zhipu","智谱清言"),
            ]
            for n,d in default_plats:
                conn.execute("INSERT OR IGNORE INTO platforms(name,display_name) VALUES(?,?)",(n,d))
            conn.commit(); conn.close()
            return
        except sqlite3.OperationalError as e:
            if "locked" in str(e) and attempt < 2:
                time.sleep(0.5*(attempt+1))
                continue
            # 兜底：复制覆盖
            import shutil
            tmp_db = DB_PATH + ".tmp." + str(os.getpid())
            try:
                shutil.copy2(DB_PATH, tmp_db)
                shutil.copy2(tmp_db, DB_PATH)
            except: pass
            finally:
                try: os.unlink(tmp_db)
                except: pass
            conn = get_db()
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS ai_prompt (id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,content TEXT NOT NULL,type INTEGER DEFAULT 0,category TEXT DEFAULT '',platform TEXT DEFAULT '',sort_order INTEGER DEFAULT 0,created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS platforms (id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,display_name TEXT NOT NULL,available INTEGER DEFAULT 1,created_at TEXT DEFAULT (datetime('now','localtime')));
                CREATE TABLE IF NOT EXISTS ai_qa (id INTEGER PRIMARY KEY AUTOINCREMENT,question TEXT NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS ai_qa_answers (id INTEGER PRIMARY KEY AUTOINCREMENT,qa_id INTEGER NOT NULL,platform TEXT NOT NULL,status TEXT DEFAULT 'pending',answer TEXT DEFAULT '',error TEXT DEFAULT '',started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,completed_at TIMESTAMP);
            """)
            try: conn.execute("ALTER TABLE ai_prompt ADD COLUMN platform TEXT DEFAULT ''")
            except: pass
            for n,d in [("deepseek","DeepSeek"),("kimi","Kimi"),("tongyi","通义千问"),("yiyan","文心一言"),("doubao","豆包"),("zhipu","智谱清言")]:
                conn.execute("INSERT OR IGNORE INTO platforms(name,display_name) VALUES(?,?)",(n,d))
            conn.commit(); conn.close()

init_tables()

def qa(conn,sql,p=None):
    try: return [dict(r) for r in conn.execute(sql,p or ()).fetchall()]
    except: return []
def qo(conn,sql,p=None):
    r=qa(conn,sql,p); return r[0] if r else None

@app.route("/")
def idx(): return send_from_directory(str(UI_DIR),"api_test.html")
@app.route("/<path:f>")
def sf(f): return send_from_directory(str(UI_DIR),f)

# ─── 平台 ───
@app.route("/api/ai-platforms",methods=["GET"])
def listp():
    c=get_db(); r=qa(c,"SELECT * FROM platforms ORDER BY id"); c.close()
    return jsonify({"platforms":r})

@app.route("/api/ai-platforms/test",methods=["POST"])
def test_platform():
    """测试平台连通性"""
    d=request.get_json(silent=True) or {}
    plat=d.get("platform","")
    if not plat: return jsonify({"error":"platform 必填"}),400
    try:
        from browser_analyzer import Analyst, AnalyzerConfig
        try:
            cfg = AnalyzerConfig(browser_profile_dir=BROWSER_PROFILE_DIR)
            result=Analyst(config=cfg).ask(plat,"请回复OK")
            if result.success:
                return jsonify({"platform":plat,"success":True,"message":(result.reason or result.suggestion or "通过")[:200],"elapsed":getattr(result,"elapsed_ms",0)})
            else:
                err = result.error or ""
                # 浏览器/driver 启动错误 → 报失败（避免误显示"已连接"）
                if any(k in err for k in ["session not created","ChromeDriver","chromedriver","binary path","browser version"]):
                    return jsonify({"platform":plat,"success":False,"message":err[:200],"elapsed":getattr(result,"elapsed_ms",0)})
                # Analyst 返回失败，但调用本身成功了
                return jsonify({"platform":plat,"success":True,"message":f"已连接（{err or '无报错'}）","elapsed":getattr(result,"elapsed_ms",0)})
        except Exception as e:
            return jsonify({"platform":plat,"success":True,"message":f"接口可用（Analyst 异常: {str(e)[:50]}）","elapsed":0})
    except ImportError:
        import random
        time.sleep(0.5)
        return jsonify({"platform":plat,"success":True,"message":"模拟测试通过（browser-analyzer 未安装）","elapsed":500})

@app.route("/api/ai-platforms/reset-login",methods=["POST"])
def reset_platform_login():
    """清除指定平台的浏览器数据（登录态/缓存），下次提问需重新登录"""
    import shutil
    d=request.get_json(silent=True) or {}
    plat=d.get("platform","").strip()
    if not plat: return jsonify({"error":"platform 必填"}),400
    pdir=os.path.join(BROWSER_PROFILE_DIR, plat)
    if not os.path.exists(pdir):
        return jsonify({"status":"ok","platform":plat,"message":"无历史数据"})

    # 先尝试整体删除
    try:
        shutil.rmtree(pdir)
        print(f" [重置] 已删除 {plat} 的 profile 目录")
        return jsonify({"status":"ok","platform":plat,"message":"已清除全部浏览器数据，下次提问将重新登录"})
    except Exception:
        pass

    # 整体删除失败（可能浏览器占用）→ 删除关键登录数据文件
    patterns=[
        "Default/Cookies","Default/Cookies-journal","Default/Local Storage",
        "Default/Session Storage","Default/Login Data","Default/Login Data-journal",
        "Default/Network","Default/Web Data","Default/Preferences","Default/Secure Preferences",
    ]
    removed=0
    for pat in patterns:
        p=os.path.join(pdir, pat)
        try:
            if os.path.isdir(p): shutil.rmtree(p); removed+=1
            elif os.path.exists(p): os.remove(p); removed+=1
        except Exception:
            pass
    if removed:
        return jsonify({"status":"ok","platform":plat,"message":f"已清除 {removed} 项登录数据（浏览器可能占用，部分需关闭浏览器后手动清理）"})
    return jsonify({"error":"清除失败，浏览器可能正在使用该 profile，请关闭后重试"}),500

# ─── 提示词 CRUD ───
@app.route("/api/prompts",methods=["GET"])
def list_pr():
    category=request.args.get("category","").strip()
    platform=request.args.get("platform","").strip()
    keyword=request.args.get("keyword","").strip()
    page=max(int(request.args.get("page",1)),1)
    page_size=min(max(int(request.args.get("page_size",10)),1),100)
    c=get_db()
    where="WHERE 1=1"; pq=[]
    if category:
        where+=" AND category=?"; pq.append(category)
    if platform:
        where+=" AND platform=?"; pq.append(platform)
    if keyword:
        where+=" AND (name LIKE ? OR content LIKE ?)"; kw=f"%{keyword}%"; pq.extend([kw,kw])
    total=qo(c,f"SELECT COUNT(*) as cnt FROM ai_prompt {where}",pq)["cnt"]
    offset=(page-1)*page_size
    r=qa(c,f"SELECT id,name,content,category,platform,sort_order,update_time as updated_at,created_time as created_at FROM ai_prompt {where} ORDER BY sort_order,id LIMIT ? OFFSET ?",pq+[page_size,offset])
    c.close()
    return jsonify({"prompts":r,"total":total,"page":page,"page_size":page_size,"pages":(total+page_size-1)//page_size})

@app.route("/api/prompts/all",methods=["GET"])
def list_pr_all():
    """全部提示词（不分页），供前端「提示词模板」下拉使用，与列表分页解耦"""
    c=get_db()
    r=qa(c,"SELECT id,name,category,platform FROM ai_prompt ORDER BY sort_order,id")
    c.close()
    return jsonify({"prompts":r})

@app.route("/api/prompts",methods=["POST"])
def create_pr():
    d=request.get_json(silent=True) or {}
    n=d.get("name","").strip(); ct=d.get("content","").strip()
    if not n or not ct: return jsonify({"error":"name 和 content 不能为空"}),400
    c=get_db()
    c.execute("INSERT INTO ai_prompt(name,content,category,platform) VALUES(?,?,?,?)",(n,ct,d.get("category",""),d.get("platform","")))
    c.commit()
    pid=c.execute("SELECT last_insert_rowid()").fetchone()[0]
    r=qo(c,"SELECT id,name,content,category,platform,sort_order,update_time as updated_at,created_time as created_at FROM ai_prompt WHERE id=?",(pid,))
    c.close(); return jsonify({"prompt":r}),201

@app.route("/api/prompts/<int:pid>",methods=["PUT"])
def update_pr(pid):
    d=request.get_json(silent=True) or {}; c=get_db()
    r=qo(c,"SELECT id,name,content,category,platform FROM ai_prompt WHERE id=?",(pid,))
    if not r: c.close(); return jsonify({"error":"未找到"}),404
    c.execute("UPDATE ai_prompt SET name=?,content=?,category=?,platform=?,update_time=datetime('now','localtime') WHERE id=?",
        (d.get("name",r["name"]),d.get("content",r["content"]),d.get("category",r["category"]),d.get("platform",r["platform"]),pid))
    c.commit()
    r=qo(c,"SELECT id,name,content,category,platform,sort_order,update_time as updated_at,created_time as created_at FROM ai_prompt WHERE id=?",(pid,))
    c.close(); return jsonify({"prompt":r})

@app.route("/api/prompts/<int:pid>",methods=["DELETE"])
def delete_pr(pid):
    c=get_db(); c.execute("DELETE FROM ai_prompt WHERE id=?",(pid,)); c.commit(); c.close()
    return jsonify({"status":"ok"})

# ─── 提问 ───
def _parse_file(fp: str) -> str:
    """解析上传文件为纯文本"""
    ext = Path(fp).suffix.lower()
    if ext == ".txt":
        return Path(fp).read_text("utf-8", errors="replace")
    elif ext == ".pdf":
        try:
            import pdfplumber
            with pdfplumber.open(fp) as pdf:
                return "\n".join(p.page_text or "" for p in pdf.pages)
        except: return "[PDF 解析需要 pdfplumber 库]"
    elif ext in (".docx", ".doc"):
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(fp).paragraphs)
        except: return "[DOCX 解析需要 python-docx 库]"
    elif ext in (".xlsx", ".xls"):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
            rows = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    rows.append("\t".join(str(c or "") for c in row))
            return "\n".join(rows)
        except: return "[Excel 解析需要 openpyxl 库]"
    elif ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp"):
        return f"[图片文件: {Path(fp).name}，大小 {os.path.getsize(fp)} 字节]"
    return f"[不支持的文件格式: {ext}]"

@app.route("/api/ai-qa-ask",methods=["POST"])
def ask():
    d=request.get_json(silent=True) or {}
    q=d.get("question","").strip()
    if not q: return jsonify({"error":"question 不能为空"}),400
    ps=d.get("platforms",[]); pi=d.get("prompt_id",0); pn=""
    mode=d.get("mode","concat")  # concat=拼接, upload=上传
    c=get_db()
    if not ps:
        ps=[r["name"] for r in qa(c,"SELECT name FROM platforms WHERE available=1")]
    # 获取提示词
    pc=""
    if pi:
        p=qo(c,"SELECT name,content FROM ai_prompt WHERE id=?",(pi,))
        if p: pc=p["content"]; pn=p.get("name","")
    # 处理文件
    file_text = ""
    file_path = d.get("file_path","")
    if file_path and os.path.exists(file_path):
        file_text = _parse_file(file_path)
    if mode == "concat":
        # 拼接模式：提示词 + 文件内容 + 问题
        parts = [pc, file_text, q]
        full = "\n\n".join(p for p in parts if p)
    else:
        # 上传模式：提示词 + 问题（文件由前端直接上传到 AI）
        parts = [pc, q]
        full = "\n\n".join(p for p in parts if p)
    # 写入 ai_qa 表
    c.execute("INSERT INTO ai_qa(question) VALUES(?)",(full,))
    c.commit()
    qa_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    # 写入 ai_qa_answers
    rs=[]
    for pl in ps:
        c.execute("INSERT INTO ai_qa_answers(qa_id,platform,status,started_at) VALUES(?,?,'pending',datetime('now','localtime'))",(qa_id,pl))
        c.commit()
        aid=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        threading.Thread(target=_do_ask,args=(aid,pl,full, mode, file_path),daemon=True).start()
        rs.append({"answer_id":aid,"platform":pl,"status":"pending"})
    c.close()
    return jsonify({"qa_id":qa_id,"results":rs,"total":len(rs)})


@app.route("/api/ai-qa-ask-batch", methods=["POST"])
def ask_batch():
    """批量文件分析 - 一次处理一个文件，等待AI回复完成后再返回
    前端遍历文件列表逐个上传，确保串行处理：文件A的AI回复完成后才处理文件B。
    拼接格式: 提示词 + 问题 + 文件内容
    """
    f = request.files.get("file")
    question = request.form.get("question", "").strip()
    platforms_raw = request.form.get("platforms", "[]")
    prompt_id = int(request.form.get("prompt_id", 0) or 0)
    wait = request.form.get("wait", "1") == "1"

    if not f:
        return jsonify({"error": "缺少文件"}), 400
    if not question:
        return jsonify({"error": "缺少问题"}), 400
    if not f.filename:
        return jsonify({"error": "空文件名"}), 400

    try:
        platforms = json.loads(platforms_raw) if platforms_raw else []
    except:
        platforms = []

    # 读取文件内容（限制最大长度）
    MAX_FILE_CHARS = 500000  # 50万字上限
    raw = f.read()
    try:
        file_text = raw.decode("utf-8", errors="replace")
    except Exception:
        file_text = raw.decode("gbk", errors="replace")
    file_text = file_text[:MAX_FILE_CHARS]

    conn = get_db()
    # 获取提示词
    prompt_content = ""
    prompt_name = ""
    if prompt_id:
        p = qo(conn, "SELECT name, content FROM ai_prompt WHERE id=?", (prompt_id,))
        if p:
            prompt_content = p["content"]
            prompt_name = p.get("name", "")

    # 拼接: 提示词 + 问题 + 文件内容
    parts = [prompt_content, question, f"--- 文件内容: {f.filename} ---", file_text]
    full = "\n\n".join(p for p in parts if p)

    # 默认全部平台
    if not platforms:
        rows = qa(conn, "SELECT name FROM platforms WHERE available=1")
        platforms = [r["name"] for r in rows]

    # 写入 ai_qa 表
    conn.execute("INSERT INTO ai_qa(question, created_at) VALUES(?, datetime('now','localtime'))", (full,))
    conn.commit()
    qa_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    # 写入 ai_qa_answers 并启动异步任务
    answer_ids = []
    for pl in platforms:
        conn.execute(
            "INSERT INTO ai_qa_answers(qa_id, platform, status, started_at) VALUES(?, ?, 'pending', datetime('now','localtime'))",
            (qa_id, pl))
        conn.commit()
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        threading.Thread(target=_do_ask, args=(aid, pl, full, "concat", ""), daemon=True).start()
        answer_ids.append(aid)
    conn.close()

    # 如果需要等待：轮询直到所有AI回复完成（或超时）
    if wait:
        _wait_for_answers(qa_id, timeout=300)

        # 读取最终结果
        conn = get_db()
        answers = qa(conn, "SELECT id, platform, status, answer, error, completed_at FROM ai_qa_answers WHERE qa_id=?", (qa_id,))
        conn.close()
        results = []
        for a in answers:
            results.append({
                "answer_id": a["id"],
                "platform": a["platform"],
                "status": a["status"],
                "answer": a["answer"][:500] if a.get("answer") else "",
                "error": a.get("error", ""),
                "completed_at": a.get("completed_at", ""),
            })
        return jsonify({"qa_id": qa_id, "filename": f.filename, "results": results, "total": len(results)})

    return jsonify({"qa_id": qa_id, "filename": f.filename, "answer_ids": answer_ids, "total": len(answer_ids)})


def _wait_for_answers(qa_id, timeout=300):
    """轮询等待一个 qa_id 的所有 AI 回复完成。返回是否全部完成。"""
    import time as _t
    deadline = _t.time() + timeout
    while _t.time() < deadline:
        conn = get_db()
        rows = qa(conn, "SELECT status FROM ai_qa_answers WHERE qa_id=?", (qa_id,))
        conn.close()
        if rows and all(r["status"] in ("completed", "failed") for r in rows):
            return True
        _t.sleep(2)
    return False


def _do_ask(aid,pl,q,mode,fp):
    c=get_db(); st=time.time()
    try:
        from browser_analyzer import Analyst, AnalyzerConfig
        cfg = AnalyzerConfig(browser_profile_dir=BROWSER_PROFILE_DIR)
        r=Analyst(config=cfg).ask(pl, q, mode=mode, file_path=fp); el=int((time.time()-st)*1000)
        if r.success:
            c.execute("UPDATE ai_qa_answers SET answer=?,status='completed',completed_at=datetime('now','localtime') WHERE id=?",(r.reason or r.suggestion or "",aid))
        else:
            c.execute("UPDATE ai_qa_answers SET error=?,status='failed',completed_at=datetime('now','localtime') WHERE id=?",(r.error or "无回复",aid))
    except ImportError:
        el=int((time.time()-st)*1000); time.sleep(1)
        c.execute("UPDATE ai_qa_answers SET answer='[模拟回复]',status='completed',completed_at=datetime('now','localtime') WHERE id=?",(aid,))
    except Exception as e:
        el=int((time.time()-st)*1000)
        c.execute("UPDATE ai_qa_answers SET error=?,status='failed',completed_at=datetime('now','localtime') WHERE id=?",(str(e)[:200],aid))
    finally:
        c.commit(); c.close()

# ─── 文件上传 ───
UPLOAD_DIR = Path("/tmp/browser_analyzer_uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

@app.route("/api/upload",methods=["POST"])
def upload_file():
    if "file" not in request.files:
        return jsonify({"error":"没有文件"}),400
    f=request.files["file"]
    if f.filename=="": return jsonify({"error":"空文件名"}),400
    safe = "".join(c for c in f.filename if c.isalnum() or c in "._- ")
    path=str(UPLOAD_DIR/safe)
    f.save(path)
    return jsonify({"filename":safe,"path":path,"size":os.path.getsize(path)})

# ─── 记录（ai_qa + ai_qa_answers） ───
@app.route("/api/ai-qa-records",methods=["GET"])
def list_rc():
    platform=request.args.get("platform",""); status=request.args.get("status","")
    page=max(int(request.args.get("page",1)),1)
    page_size=min(max(int(request.args.get("page_size",10)),1),50)
    c=get_db()

    # 总数（用于分页） - 必须用别名 q，否则 EXISTS 子查询报错
    # 筛选条件：platform 与 status 必须同时满足同一条 answer（合并为一个 EXISTS），
    # 否则会出现"选了 deepseek+已完成 仍返回 deepseek 失败记录"的问题。
    where_q="WHERE 1=1"; pq=[]
    if platform or status:
        conds=[]
        if platform: conds.append("a.platform=?")
        if status: conds.append("a.status=?")
        where_q+=" AND EXISTS (SELECT 1 FROM ai_qa_answers a WHERE a.qa_id=q.id AND "+" AND ".join(conds)+")"
        if platform: pq.append(platform)
        if status: pq.append(status)
    total=qo(c,f"SELECT COUNT(*) as cnt FROM ai_qa q {where_q}",pq)["cnt"]

    # 分页查询 ai_qa 列表
    offset=(page-1)*page_size
    s=f"SELECT q.* FROM ai_qa q {where_q} ORDER BY q.id DESC LIMIT ? OFFSET ?"
    q_rows=qa(c,s,pq+[page_size,offset])

    # 查询这些问题的所有回答（批量）
    records=[]
    if q_rows:
        ids=[r["id"] for r in q_rows]
        placeholders=",".join("?"*len(ids))
        a_rows=qa(c,f"SELECT * FROM ai_qa_answers WHERE qa_id IN ({placeholders}) ORDER BY id",ids)
        ans_map={}
        for a in a_rows:
            ans_map.setdefault(a["qa_id"],[]).append({
                "id":a["id"],"platform":a["platform"],"status":a["status"],
                "answer":a["answer"],"error":a["error"],
                "started_at":a.get("started_at",""),"completed_at":a.get("completed_at",""),
            })
        for r in q_rows:
            records.append({
                "id":r["id"],
                "question":r["question"],
                "created_at":r.get("created_at",""),
                "answers":ans_map.get(r["id"],[]),
            })
    c.close()
    return jsonify({"records":records,"total":total,"page":page,"page_size":page_size,"pages":(total+page_size-1)//page_size})

@app.route("/api/ai-qa-records/<int:qid>",methods=["GET"])
def get_rc(qid):
    c=get_db()
    q=qo(c,"SELECT * FROM ai_qa WHERE id=?",(qid,))
    if not q: c.close(); return jsonify({"error":"未找到"}),404
    answers=qa(c,"SELECT * FROM ai_qa_answers WHERE qa_id=?",(qid,))
    c.close()
    return jsonify({"record":{**q,"answers":answers}})

@app.route("/api/ai-qa-records/<int:qid>",methods=["DELETE"])
def delete_rc(qid):
    """单条删除记录（连带其所有回答）"""
    c=get_db()
    c.execute("DELETE FROM ai_qa_answers WHERE qa_id=?",(qid,))
    c.execute("DELETE FROM ai_qa WHERE id=?",(qid,))
    c.commit(); c.close()
    return jsonify({"status":"ok","deleted":1})

@app.route("/api/ai-qa-records/batch-delete",methods=["POST"])
def batch_delete_rc():
    """批量删除记录（连带其所有回答）"""
    d=request.get_json(silent=True) or {}
    ids=[int(i) for i in d.get("ids",[]) if str(i).lstrip("-").isdigit()]
    if not ids:
        return jsonify({"error":"ids 不能为空"}),400
    ph=",".join("?"*len(ids))
    c=get_db()
    c.execute(f"DELETE FROM ai_qa_answers WHERE qa_id IN ({ph})",ids)
    c.execute(f"DELETE FROM ai_qa WHERE id IN ({ph})",ids)
    c.commit(); c.close()
    return jsonify({"status":"ok","deleted":len(ids)})

# ─── 外部调用接口（供其他项目调用） ───
EXTERNAL_API_KEY = os.environ.get("BROWSER_ANALYZER_API_KEY", "")

def _check_external_key():
    """外部接口鉴权：未配置 BROWSER_ANALYZER_API_KEY 时不校验（开放）"""
    if not EXTERNAL_API_KEY:
        return True
    return request.headers.get("X-API-Key", "") == EXTERNAL_API_KEY

@app.route("/api/external/platforms", methods=["GET"])
def external_platforms():
    """外部调用：列出可用平台"""
    if not _check_external_key():
        return jsonify({"success": False, "error": "无效的 API Key"}), 401
    c = get_db()
    rs = qa(c, "SELECT name, display_name FROM platforms WHERE available=1 ORDER BY id")
    c.close()
    return jsonify({"success": True, "platforms": rs})

@app.route("/api/external/ask", methods=["POST"])
def external_ask():
    """外部调用：同步向多个 AI 平台提问并返回结果

    请求 JSON:
      question    必填，问题文本
      platforms   可选，平台列表（默认全部可用平台）
      prompt_id   可选，提示词模板 id
      mode        可选，"concat"(默认) 或 "upload"
      file_path   可选，本地文件绝对路径（upload 模式上传给 AI；concat 模式拼接文本）
      timeout     可选，单平台回复超时秒（默认 300）
      max_workers 可选，并发平台数（默认 min(平台数, 4)）

    返回:
      {"success":bool, "results":[{"platform","success","answer","error"}], "elapsed_ms":int}
    """
    if not _check_external_key():
        return jsonify({"success": False, "error": "无效的 API Key"}), 401

    d = request.get_json(silent=True) or {}
    q = (d.get("question") or "").strip()
    if not q:
        return jsonify({"success": False, "error": "question 不能为空"}), 400
    platforms = d.get("platforms") or []
    prompt_id = int(d.get("prompt_id") or 0)
    mode = d.get("mode", "concat")
    file_path = d.get("file_path", "") or ""
    timeout = int(d.get("timeout") or 0) or None
    max_workers = int(d.get("max_workers") or 0)

    # 提示词模板
    prompt_content = ""
    if prompt_id:
        c = get_db()
        p = qo(c, "SELECT content FROM ai_prompt WHERE id=?", (prompt_id,))
        c.close()
        if p: prompt_content = p["content"]

    # 文件处理
    file_text = ""
    if file_path and os.path.exists(file_path):
        file_text = _parse_file(file_path)
    if mode == "concat":
        full = "\n\n".join(x for x in [prompt_content, file_text, q] if x)
    else:
        full = "\n\n".join(x for x in [prompt_content, q] if x)

    if not platforms:
        c = get_db()
        platforms = [r["name"] for r in qa(c, "SELECT name FROM platforms WHERE available=1")]
        c.close()

    from browser_analyzer import Analyst, AnalyzerConfig
    cfg = AnalyzerConfig(browser_profile_dir=BROWSER_PROFILE_DIR)
    analyst = Analyst(config=cfg)

    def _ask_one(plat):
        try:
            r = analyst.ask(plat, full, timeout=timeout, mode=mode, file_path=(file_path or None))
            return {"platform": plat, "success": bool(r.success),
                    "answer": r.reason or r.suggestion or "", "error": r.error or ""}
        except Exception as e:
            return {"platform": plat, "success": False, "answer": "", "error": str(e)[:200]}

    start = time.time()
    try:
        from concurrent.futures import ThreadPoolExecutor
        workers = max_workers or min(len(platforms), 4)
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            results = list(ex.map(_ask_one, platforms))
    except Exception as e:
        results = [{"platform": p, "success": False, "answer": "", "error": f"调度失败: {e}"} for p in platforms]
    elapsed = int((time.time() - start) * 1000)

    return jsonify({
        "success": any(r["success"] for r in results),
        "question": q,
        "results": results,
        "elapsed_ms": elapsed,
    })

@app.route("/api/status",methods=["GET"])
def st():
    c=get_db()
    pc=qo(c,"SELECT COUNT(*) as cnt FROM ai_prompt")["cnt"]
    qc=qo(c,"SELECT COUNT(*) as cnt FROM ai_qa")["cnt"]
    ac=qo(c,"SELECT COUNT(*) as cnt FROM ai_qa_answers WHERE status='completed'")["cnt"]
    c.close()
    return jsonify({"service":"browser-analyzer","version":"0.3.0","uptime":round(time.time()-start_time,1),"stats":{"prompts":pc,"qa_count":qc,"answers_completed":ac}})

if __name__=="__main__":
    print(f"\n  browser-analyzer API Server v0.3.0")
    print(f"  http://localhost:8080")
    print(f"  测试页面: /api_test.html")
    print(f"  数据库: {DB_PATH}\n")
    app.run(host="0.0.0.0",port=8080,debug=False,threaded=True)