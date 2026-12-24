import os
import sqlite3
import uuid
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, g, session, send_from_directory, jsonify
)
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "meumusic_secret_2026_trocar")
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "meumusic.db"))
MEDIA_DIR = os.path.join(BASE_DIR, "static", "uploads", "media")
COVER_DIR = os.path.join(BASE_DIR, "static", "uploads", "covers")

os.makedirs(MEDIA_DIR, exist_ok=True)
os.makedirs(COVER_DIR, exist_ok=True)

EXT_AUDIO = {"mp3", "wav", "ogg", "m4a"}
EXT_VIDEO = {"mp4", "webm", "mov"}
EXT_COVER = {"png", "jpg", "jpeg", "webp"}


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(err):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_ok"):
            flash("Faça login como administrador para aceder.", "erro")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def ext_ok(filename, permitidas):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in permitidas


def salvar_upload(file_storage, pasta, permitidas):
    if not file_storage or not file_storage.filename:
        return None
    nome_limpo = secure_filename(file_storage.filename)
    if not nome_limpo or not ext_ok(nome_limpo, permitidas):
        return "__INVALIDA__"
    ext = nome_limpo.rsplit(".", 1)[1].lower()
    nome_final = f"{uuid.uuid4().hex[:12]}.{ext}"
    file_storage.save(os.path.join(pasta, nome_final))
    return nome_final


def init_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT NOT NULL UNIQUE,
                senha_hash TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS midias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                artista TEXT NOT NULL DEFAULT '',
                genero TEXT NOT NULL DEFAULT 'Geral',
                ano INTEGER NOT NULL DEFAULT 2026,
                letra TEXT NOT NULL DEFAULT '',
                tipo TEXT NOT NULL,              -- 'audio' ou 'video'
                arquivo TEXT NOT NULL,
                capa TEXT,
                destaque INTEGER NOT NULL DEFAULT 0,
                publico INTEGER NOT NULL DEFAULT 1,
                plays INTEGER NOT NULL DEFAULT 0,
                downloads INTEGER NOT NULL DEFAULT 0,
                favoritos INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        if conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0:
            conn.execute(
                "INSERT OR IGNORE INTO admins (usuario, senha_hash) VALUES (?, ?)",
                ("admin", generate_password_hash("admin123")),
            )
        conn.commit()
    finally:
        conn.close()


# Garante que as tabelas existem mesmo ao arrancar com Gunicorn
init_db()


@app.route("/")
def index():
    q = (request.args.get("q") or "").strip()
    tipo = request.args.get("tipo", "todos")
    db = get_db()

    base_where = "WHERE publico = 1"
    params = []
    if q:
        base_where += " AND (titulo LIKE ? OR artista LIKE ? OR genero LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])

    musicas = db.execute(
        f"SELECT * FROM midias {base_where} AND tipo = 'audio' ORDER BY destaque DESC, id DESC",
        params,
    ).fetchall()
    videos = db.execute(
        f"SELECT * FROM midias {base_where} AND tipo = 'video' ORDER BY destaque DESC, id DESC",
        params,
    ).fetchall()

    favs = session.get("favs", [])
    return render_template(
        "index.html",
        musicas=musicas,
        videos=videos,
        q=q,
        tipo=tipo,
        favs=favs,
    )


@app.route("/player/<int:midia_id>")
def player(midia_id):
    db = get_db()
    item = db.execute("SELECT * FROM midias WHERE id = ? AND publico = 1", (midia_id,)).fetchone()
    if not item:
        flash("Conteúdo não encontrado.", "erro")
        return redirect(url_for("index"))

    db.execute("UPDATE midias SET plays = plays + 1 WHERE id = ?", (midia_id,))
    db.commit()
    item = db.execute("SELECT * FROM midias WHERE id = ?", (midia_id,)).fetchone()

    mais_itens = db.execute(
        "SELECT * FROM midias WHERE publico = 1 AND id != ? ORDER BY id DESC LIMIT 4",
        (midia_id,),
    ).fetchall()
    primeira_musica = db.execute(
        "SELECT * FROM midias WHERE publico = 1 AND tipo = 'audio' ORDER BY id DESC LIMIT 1"
    ).fetchone()

    favs = session.get("favs", [])
    return render_template(
        "player.html",
        item=item,
        mais_itens=mais_itens,
        primeira_musica=primeira_musica,
        favs=favs,
    )


@app.post("/api/play/<int:midia_id>")
def api_play(midia_id):
    db = get_db()
    db.execute("UPDATE midias SET plays = plays + 1 WHERE id = ?", (midia_id,))
    db.commit()
    row = db.execute("SELECT plays FROM midias WHERE id = ?", (midia_id,)).fetchone()
    return jsonify({"ok": True, "plays": row["plays"] if row else 0})


@app.post("/api/favoritar/<int:midia_id>")
def api_favoritar(midia_id):
    favs = set(session.get("favs", []))
    db = get_db()
    item = db.execute("SELECT id, favoritos FROM midias WHERE id = ?", (midia_id,)).fetchone()
    if not item:
        return jsonify({"ok": False}), 404

    if midia_id in favs:
        favs.remove(midia_id)
        novo_total = max(0, item["favoritos"] - 1)
        ativo = False
    else:
        favs.add(midia_id)
        novo_total = item["favoritos"] + 1
        ativo = True

    session["favs"] = list(favs)
    db.execute("UPDATE midias SET favoritos = ? WHERE id = ?", (novo_total, midia_id))
    db.commit()
    return jsonify({"ok": True, "ativo": ativo, "favoritos": novo_total, "total_favs": len(favs)})


@app.route("/baixar/<int:midia_id>")
def baixar(midia_id):
    db = get_db()
    item = db.execute("SELECT * FROM midias WHERE id = ?", (midia_id,)).fetchone()
    if not item:
        flash("Ficheiro não encontrado.", "erro")
        return redirect(url_for("index"))
    db.execute("UPDATE midias SET downloads = downloads + 1 WHERE id = ?", (midia_id,))
    db.commit()
    return send_from_directory(MEDIA_DIR, item["arquivo"], as_attachment=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = (request.form.get("usuario") or "").strip()
        senha = request.form.get("senha") or ""
        db = get_db()
        admin = db.execute("SELECT * FROM admins WHERE usuario = ?", (usuario,)).fetchone()
        if admin and check_password_hash(admin["senha_hash"], senha):
            session["admin_ok"] = True
            session["admin_user"] = admin["usuario"]
            flash("Bem-vindo ao painel administrativo.", "sucesso")
            return redirect(url_for("admin"))
        flash("Utilizador ou senha inválidos.", "erro")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("admin_ok", None)
    session.pop("admin_user", None)
    flash("Sessão encerrada.", "sucesso")
    return redirect(url_for("index"))


@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin():
    db = get_db()
    secao = request.args.get("secao", "musicas")

    if request.method == "POST":
        acao = request.form.get("acao", "criar")
        titulo = (request.form.get("titulo") or "").strip()
        artista = (request.form.get("artista") or "").strip()
        genero = (request.form.get("genero") or "Geral").strip()
        ano = int(request.form.get("ano") or 2026)
        letra = (request.form.get("letra") or "").strip()
        tipo = request.form.get("tipo", "audio")
        destaque = 1 if request.form.get("destaque") == "on" else 0
        publico = 1 if request.form.get("publico") == "on" else 0

        if not titulo:
            flash("O título é obrigatório.", "erro")
            return redirect(url_for("admin", secao=secao))

        capa_res = salvar_upload(request.files.get("capa"), COVER_DIR, EXT_COVER)
        if capa_res == "__INVALIDA__":
            flash("Capa inválida. Use PNG, JPG, JPEG ou WEBP.", "erro")
            return redirect(url_for("admin", secao=secao))

        permitidas_midia = EXT_AUDIO if tipo == "audio" else EXT_VIDEO
        arquivo_res = salvar_upload(request.files.get("arquivo"), MEDIA_DIR, permitidas_midia)
        if arquivo_res == "__INVALIDA__":
            flash("Ficheiro de mídia inválido para o tipo selecionado.", "erro")
            return redirect(url_for("admin", secao=secao))

        if acao == "criar":
            if not arquivo_res:
                flash("Selecione o ficheiro de áudio ou vídeo.", "erro")
                return redirect(url_for("admin", secao=secao))

            db.execute(
                """
                INSERT INTO midias (titulo, artista, genero, ano, letra, tipo, arquivo, capa, destaque, publico)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (titulo, artista, genero, ano, letra, tipo, arquivo_res, capa_res, destaque, publico),
            )
            db.commit()
            flash("Conteúdo publicado com sucesso!", "sucesso")

        elif acao == "editar":
            midia_id = int(request.form.get("midia_id"))
            atual = db.execute("SELECT * FROM midias WHERE id = ?", (midia_id,)).fetchone()
            if not atual:
                flash("Item não encontrado.", "erro")
                return redirect(url_for("admin", secao=secao))

            novo_arquivo = atual["arquivo"]
            if arquivo_res:
                antigo = os.path.join(MEDIA_DIR, atual["arquivo"])
                if os.path.exists(antigo):
                    os.remove(antigo)
                novo_arquivo = arquivo_res

            nova_capa = atual["capa"]
            if capa_res:
                if atual["capa"]:
                    antiga_capa = os.path.join(COVER_DIR, atual["capa"])
                    if os.path.exists(antiga_capa):
                        os.remove(antiga_capa)
                nova_capa = capa_res

            db.execute(
                """
                UPDATE midias
                SET titulo = ?, artista = ?, genero = ?, ano = ?, letra = ?,
                    tipo = ?, arquivo = ?, capa = ?, destaque = ?, publico = ?
                WHERE id = ?
                """,
                (titulo, artista, genero, ano, letra, tipo, novo_arquivo, nova_capa, destaque, publico, midia_id),
            )
            db.commit()
            flash("Conteúdo atualizado com sucesso!", "sucesso")

        return redirect(url_for("admin", secao=secao))

    itens = db.execute("SELECT * FROM midias ORDER BY id DESC").fetchall()
    total_musicas = sum(1 for i in itens if i["tipo"] == "audio")
    total_videos = sum(1 for i in itens if i["tipo"] == "video")
    total_plays = sum(i["plays"] for i in itens)
    total_downloads = sum(i["downloads"] for i in itens)

    top_itens = sorted(itens, key=lambda x: (x["plays"] + x["downloads"]), reverse=True)[:6]
    labels_grafico = [i["titulo"] for i in top_itens]
    plays_grafico = [i["plays"] for i in top_itens]
    downloads_grafico = [i["downloads"] for i in top_itens]

    return render_template(
        "admin.html",
        secao=secao,
        itens=itens,
        total_musicas=total_musicas,
        total_videos=total_videos,
        total_plays=total_plays,
        total_downloads=total_downloads,
        labels_grafico=labels_grafico,
        plays_grafico=plays_grafico,
        downloads_grafico=downloads_grafico,
    )


@app.post("/admin/eliminar/<int:midia_id>")
@admin_required
def eliminar_midia(midia_id):
    db = get_db()
    item = db.execute("SELECT * FROM midias WHERE id = ?", (midia_id,)).fetchone()
    if item:
        for pasta, nome in ((MEDIA_DIR, item["arquivo"]), (COVER_DIR, item["capa"])):
            if nome:
                caminho = os.path.join(pasta, nome)
                if os.path.exists(caminho):
                    os.remove(caminho)
        db.execute("DELETE FROM midias WHERE id = ?", (midia_id,))
        db.commit()
        flash("Conteúdo eliminado.", "sucesso")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
