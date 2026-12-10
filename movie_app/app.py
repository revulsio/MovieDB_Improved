import os
import secrets
from functools import wraps
from uuid import uuid4

from flask import (Flask, render_template, request, redirect, url_for, session,
                   flash, abort, jsonify, send_from_directory)
from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError, DriverError
from dotenv import load_dotenv
from PIL import Image
from pathlib import Path
import click
import atexit
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(BASE, 'media')

load_dotenv(Path(BASE).parent / '.env')
app = Flask(__name__)
production = os.getenv('RENDER') == 'true'
app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)
if production and not os.getenv('SECRET_KEY'):
    raise RuntimeError('SECRET_KEY is required on Render')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=production, MAX_CONTENT_LENGTH=5 * 1024 * 1024)

driver = None

def get_driver():
    global driver
    if driver is None:
        password = os.getenv('NEO4J_PASSWORD')
        if not password:
            raise RuntimeError('NEO4J_PASSWORD is not configured')
        driver = GraphDatabase.driver(os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
            auth=(os.getenv('NEO4J_USER') or os.getenv('NEO4J_USERNAME', 'neo4j'), password),
            connection_timeout=10, max_transaction_retry_time=5)
    return driver

@atexit.register
def close_driver():
    if driver is not None:
        driver.close()

PER_PAGE_MOVIES = 12
PER_PAGE_PEOPLE = 24
SUMMARY_MAX = 1000

# ---- Үүрэг (холбоосын төрөл) -> Монгол нэр ----
ROLE_MN = {'ACTED_IN': 'Жүжигчин', 'DIRECTED': 'Найруулагч', 'WROTE': 'Зохиолч', 'PRODUCED': 'Продюсер'}
ROLE_PL = {'ACTED_IN': 'Жүжигчид', 'DIRECTED': 'Найруулагч', 'WROTE': 'Зохиолч', 'PRODUCED': 'Продюсер'}
SECTIONS = {'actors': ('ACTED_IN', 'Жүжигчид'), 'directors': ('DIRECTED', 'Найруулагч'),
            'writers': ('WROTE', 'Зохиолч'), 'producers': ('PRODUCED', 'Продюсер'),
            'critics': ('REVIEWED', 'Шүүмжлэгч')}
DONE = {'ACTED_IN': 'Тоглосон кинонууд', 'DIRECTED': 'Найруулсан кинонууд',
        'WROTE': 'Зохиол бичсэн кинонууд', 'PRODUCED': 'Продюсер хийсэн кинонууд',
        'REVIEWED': 'Шүүмжилсэн кинонууд'}
PLACEHOLDER = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='300'>"
               "<rect width='100%25' height='100%25' fill='%23dee2e6'/><text x='50%25' y='50%25' "
               "text-anchor='middle' fill='%23868e96' font-size='16'>No image</text></svg>")
ERR_MN = {400: 'Хүсэлт буруу эсвэл хуудасны хугацаа дууссан байна. Хуудсаа дахин ачаалаад оролдоно уу.',
          401: 'Нэвтэрч орно уу', 403: 'Танд энэ үйлдлийг хийх эрх байхгүй',
          404: 'Хуудас олдсонгүй', 405: 'Энэ хүсэлтийн төрөл дэмжигдэхгүй',
          413: 'Файл хэт том байна (дээд тал нь 5MB)'}


def run(cypher, **kw):
    with get_driver().session(database=os.getenv('NEO4J_DATABASE', 'neo4j')) as s:
        return s.run(cypher, **kw).data()


def num(s):
    s = str(s if s is not None else '').strip()
    try:
        return int(s) if len(s) <= 10 else None
    except ValueError:
        return None


def save_img(file, folder):
    """Зургийг server-т хадгалж, DB-д хадгалах замыг буцаана."""
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit('.', 1)[-1].lower()
    if ext not in {'jpg', 'jpeg', 'png', 'webp', 'gif'}:
        abort(400)
    try:
        with Image.open(file.stream) as image:
            if image.format not in {'JPEG', 'PNG', 'WEBP', 'GIF'} or image.width * image.height > 20_000_000:
                abort(400)
            image.verify()
        file.stream.seek(0)
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(400)
    name = f'{uuid4().hex}.{ext}'
    d = os.path.join(MEDIA, 'images', folder)
    os.makedirs(d, exist_ok=True)
    file.save(os.path.join(d, name))
    return f'images/{folder}/{name}'


def img_url(path):
    if not path or not isinstance(path, str):
        return PLACEHOLDER
    if path.startswith(('https://', 'http://')):
        return path
    candidate = (Path(MEDIA) / path).resolve()
    return url_for('media', f=path) if candidate.is_relative_to(Path(MEDIA).resolve()) and candidate.is_file() else PLACEHOLDER


# ================= Туслах: JSON/форм, CSRF, эрх =================
def wants_json():
    return (request.is_json or request.headers.get('X-Requested-With') == 'fetch'
            or request.accept_mimetypes.best == 'application/json')


def body():
    """JSON body байвал тэр, үгүй бол form + query параметрүүд."""
    j = request.get_json(silent=True)
    return j if isinstance(j, dict) else request.values


def field(name):
    v = body().get(name, '')
    return str(v if v is not None else '').strip()


def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_urlsafe(32)
    return session['_csrf']


@app.before_request
def csrf_protect():
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        return
    # JSON болон X-Requested-With толгойтой хүсэлтийг өөр сайтаас браузер preflight (CORS)
    # шаардалгүйгээр илгээж чадахгүй тул (манайд CORS нээгээгүй) CSRF-ээс чөлөөлнө.
    if request.is_json or request.headers.get('X-Requested-With') == 'fetch':
        return
    sent = (request.headers.get('X-CSRF-Token') or request.form.get('csrf_token', '')).encode()
    if not sent or not secrets.compare_digest(sent, session.get('_csrf', '').encode()):
        abort(400)


def need(role=None):
    def deco(fn):
        @wraps(fn)
        def w(*a, **k):
            u = session.get('user')
            if not u:
                if wants_json():
                    return jsonify(ok=False, error=ERR_MN[401]), 401
                return redirect(url_for('login', next=request.path) if request.method == 'GET'
                                else url_for('login'))
            if role and u['role'] != role:
                abort(403)
            return fn(*a, **k)
        return w
    return deco


@app.errorhandler(HTTPException)
def http_error(e):
    msg = ERR_MN.get(e.code, e.name)
    if wants_json():
        return jsonify(ok=False, error=msg), e.code
    return render_template('error.html', code=e.code, msg=msg), e.code


@app.context_processor
def ctx():
    return dict(user=session.get('user'), ROLE_MN=ROLE_MN, ROLE_PL=ROLE_PL,
                SECTIONS=SECTIONS, DONE=DONE, img_url=img_url, csrf_token=csrf_token)


def paginate(total, per):
    """(одоогийн хуудас, SKIP, pager) буцаана."""
    pages = max(1, -(-total // per))
    page = min(max(1, num(request.args.get('page')) or 1), pages)
    args = request.args.to_dict()

    def link(p):
        args['page'] = p
        return url_for(request.endpoint, **(request.view_args or {}), **args)

    pager = None
    if pages > 1:
        pager = dict(page=page, pages=pages,
                     prev=link(page - 1) if page > 1 else None,
                     next=link(page + 1) if page < pages else None,
                     nums=[(p, link(p)) for p in range(max(1, page - 3), min(pages, page + 3) + 1)])
    return page, (page - 1) * per, pager


@app.route('/media/<path:f>')
def media(f):
    return send_from_directory(MEDIA, f)


# ================= Нэвтрэх / Бүртгүүлэх =================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        j = request.get_json(silent=True)
        d = j if isinstance(j, dict) else request.form
        name, pw = str(d.get('username', '')).strip(), str(d.get('password', ''))
        r = run("MATCH (u:User {username:$n}) RETURN u.password AS pw, u.role AS role", n=name)
        if r and check_password_hash(r[0]['pw'], pw):
            session.clear()
            session['user'] = {'username': name, 'role': r[0]['role']}
            if wants_json():
                return jsonify(ok=True, user=session['user'])
            nxt = request.args.get('next', '')
            return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') and '\\' not in nxt else url_for('movies'))
        if wants_json():
            return jsonify(ok=False, error='Нэр эсвэл нууц үг буруу байна'), 401
        flash('Нэр эсвэл нууц үг буруу байна', 'danger')
    return render_template('auth.html', mode='login')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        j = request.get_json(silent=True)
        d = j if isinstance(j, dict) else request.form
        n, pw = str(d.get('username', '')).strip(), str(d.get('password', ''))
        err = None
        if not n or len(n) > 30:
            err = 'Хэрэглэгчийн нэр 1-30 тэмдэгттэй байна'
        elif len(pw) < 6:
            err = 'Нууц үг 6-аас дээш тэмдэгттэй байна'
        elif run("MATCH (u:User {username:$n}) RETURN u", n=n):
            err = 'Энэ нэр бүртгэлтэй байна'
        if err:
            if wants_json():
                return jsonify(ok=False, error=err), 400
            flash(err, 'danger')
        else:
            run("CREATE (:User {username:$n, password:$h, role:'user'})", n=n, h=generate_password_hash(pw))
            if wants_json():
                return jsonify(ok=True), 201
            flash('Амжилттай бүртгэгдлээ. Нэвтэрнэ үү.', 'success')
            return redirect(url_for('login'))
    return render_template('auth.html', mode='register')


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('login'))


# ================= Кино =================
@app.route('/')
def index():
    featured = run("""MATCH (m:Movie)
        OPTIONAL MATCH (:User)-[r:REVIEWED]->(m)
        WITH m, avg(r.rating) AS avg, count(r) AS votes,
             max(coalesce(r.updated, r.created)) AS activity
        WHERE coalesce(m.backdrop, m.image) IS NOT NULL
        ORDER BY activity DESC, votes DESC, m.released DESC
        RETURN m{.*} AS m, avg, votes LIMIT 5""")
    trending_rows = run("""MATCH (m:Movie)<-[r:REVIEWED]-(:User)
        WITH m, avg(r.rating) AS avg, count(r) AS votes,
             max(coalesce(r.updated, r.created)) AS activity
        RETURN m{.*} AS m, avg, votes, activity
        ORDER BY activity DESC LIMIT 8""")
    weekly_rows = run("""MATCH (m:Movie)<-[r:REVIEWED]-(:User)
        WHERE r.rating IS NOT NULL
          AND datetime(coalesce(r.updated, r.created)) >= datetime() - duration({days: 7})
        WITH m, avg(r.rating) AS avg, count(r) AS votes
        RETURN m{.*} AS m, avg, votes
        ORDER BY votes DESC, avg DESC LIMIT 8""")
    popular_rows = run("""MATCH (m:Movie)<-[r:REVIEWED]-(:User)
        WITH m, avg(r.rating) AS avg, count(r) AS votes
        RETURN m{.*} AS m, avg, votes
        ORDER BY votes DESC, avg DESC LIMIT 8""")
    rated_rows = run("""MATCH (m:Movie)<-[r:REVIEWED]-(:User)
        WITH m, avg(r.rating) AS avg, count(r) AS votes
        RETURN m{.*} AS m, avg, votes
        ORDER BY avg DESC, votes DESC LIMIT 8""")
    recent_rows = run("""MATCH (m:Movie)
        RETURN m{.*} AS m
        ORDER BY coalesce(m.created_at, '') DESC, m.released DESC LIMIT 8""")
    actor_rows = run("""MATCH (p:Person)-[:ACTED_IN]->(:Movie)
        RETURN p{.*} AS p, count(*) AS credits
        ORDER BY credits DESC, p.name LIMIT 6""")
    review_rows = run("""MATCH (u:User)-[r:REVIEWED]->(m:Movie)
        RETURN coalesce(u.username, u.name) AS author, r.rating AS rating,
               r.summary AS summary, coalesce(toString(r.updated), '') AS updated,
               m.title AS title, m.image AS image
        ORDER BY updated DESC LIMIT 5""")

    def card(row):
        movie = row['m']
        average = row.get('avg')
        votes = row.get('votes', 0)
        return dict(name=movie['title'], sub=str(movie.get('released') or 'Он тодорхойгүй'),
                    img=movie.get('image'), backdrop=movie.get('backdrop'),
                    url=url_for('movie', t=movie['title']),
                    rating=round(average) if average is not None else None, votes=votes)

    return render_template(
        'home.html',
        featured=[card(row) for row in featured],
        trending=[card(row) for row in trending_rows],
        popular_this_week=[card(row) for row in weekly_rows],
        popular=[card(row) for row in popular_rows],
        top_rated=[card(row) for row in rated_rows],
        recently_added=[card({'m': row['m']}) for row in recent_rows],
        actors=[dict(name=row['p']['name'], img=row['p'].get('image'),
                     url=url_for('person', n=row['p']['name']), credits=row['credits'])
                for row in actor_rows],
        latest_reviews=review_rows,
    )


MOVIE_FILTER = """WHERE (toLower(coalesce(m.title,'')) CONTAINS toLower($t)
          OR toString(coalesce(m.released,'')) CONTAINS toLower($t)
          OR EXISTS { MATCH (p:Person)-[]->(m) WHERE toLower(p.name) CONTAINS toLower($t) })
          AND ($y1 IS NULL OR m.released >= $y1) AND ($y2 IS NULL OR m.released <= $y2)"""


@app.route('/movies')
def movies():
    kw = dict(t=request.args.get('q', '').strip(), y1=num(request.args.get('y1')), y2=num(request.args.get('y2')))
    if kw['y1'] is not None and kw['y2'] is not None and kw['y1'] > kw['y2']:
        flash('Эхлэх он дуусах оноос их байж болохгүй.', 'warning')
        return redirect(url_for('movies', q=kw['t']))
    sort = {'title': 'm.title ASC', 'newest': 'm.released DESC, m.title ASC',
            'oldest': 'm.released ASC, m.title ASC', 'rating': 'avg DESC, m.title ASC',
            'popular': 'n DESC, avg DESC, m.title ASC'}.get(request.args.get('sort'), 'm.title ASC')
    total = run("MATCH (m:Movie) %s RETURN count(m) AS n" % MOVIE_FILTER, **kw)[0]['n']
    page, skip, pager = paginate(total, PER_PAGE_MOVIES)
    rows = run("""MATCH (m:Movie) %s
        OPTIONAL MATCH (:User)-[r:REVIEWED]->(m)
        WITH m, avg(r.rating) AS avg, count(r) AS n
        RETURN m{.*} AS m, avg, n ORDER BY %s SKIP $skip LIMIT $lim""" % (MOVIE_FILTER, sort),
               skip=skip, lim=PER_PAGE_MOVIES, **kw)
    items = [dict(name=r['m']['title'], sub=f"огноо: {r['m'].get('released', '-')}",
                  img=r['m'].get('image'), rating=round(r['avg']) if r['avg'] is not None else None,
                  votes=r['n'], url=url_for('movie', t=r['m']['title'])) for r in rows]
    return render_template('list.html', title='Кинонууд', items=items, total=total, pager=pager,
                           lq='Киноны нэрээр хайх', ly='Кино нээлт хийсэн он', ph='Киноны нэр',
                           found='кино олдлоо', add=url_for('movie_form'), movie_list=True)


@app.route('/movie/<path:t>')
def movie(t):
    rows = run("""MATCH (m:Movie {title:$t})
        OPTIONAL MATCH (p:Person)-[r]->(m) WHERE type(r) IN ['ACTED_IN','DIRECTED','WROTE','PRODUCED']
        RETURN m{.*} AS m, collect({name:p.name, image:p.image, rel:type(r), roles:r.roles}) AS crew""", t=t)
    if not rows:
        abort(404)
    crew = {k: [] for k in ROLE_PL}
    for c in rows[0]['crew']:
        if c['name']:
            crew[c['rel']].append(c)
    reviews = run("""MATCH (n)-[r:REVIEWED]->(:Movie {title:$t})
        RETURN coalesce(n.username, n.name) AS who, 'User' IN labels(n) AS isuser,
               r.rating AS rating, r.summary AS summary, coalesce(toString(r.updated), '') AS updated
        ORDER BY isuser DESC, updated DESC""", t=t)
    stat = run("MATCH (:User)-[r:REVIEWED]->(:Movie {title:$t}) RETURN avg(r.rating) AS avg, count(r) AS n", t=t)[0]
    distribution = run("""MATCH (:User)-[r:REVIEWED]->(:Movie {title:$t})
        WITH CASE WHEN r.rating = 100 THEN 90 ELSE toInteger(r.rating / 10) * 10 END AS bucket,
             count(*) AS n
        RETURN bucket, n ORDER BY bucket""", t=t)
    buckets = {bucket: 0 for bucket in range(0, 100, 10)}
    for row in distribution:
        buckets[row['bucket']] = row['n']
    max_bucket = max(buckets.values(), default=0)
    rating_bars = [dict(label=f'{bucket}–{bucket + 9 if bucket < 90 else 100}',
                        count=count, width=round(count * 100 / max_bucket) if max_bucket else 0)
                   for bucket, count in buckets.items()]
    u = session.get('user')
    mine = next((r for r in reviews if u and r['isuser'] and r['who'] == u['username']), None)
    collection = set()
    if u:
        flags = run("""MATCH (u:User {username:$u}), (m:Movie {title:$t})
            OPTIONAL MATCH (u)-[r:WATCHLIST|LIKED]->(m)
            RETURN collect(type(r)) AS kinds""", u=u['username'], t=t)
        if flags:
            collection = set(flags[0]['kinds'])
    director = crew['DIRECTED'][0]['name'] if crew['DIRECTED'] else None
    return render_template('movie.html', m=rows[0]['m'], crew=crew, reviews=reviews,
                           stat=stat, mine=mine, rating_bars=rating_bars,
                           director=director, collection=collection)


@app.route('/admin/movie/new', methods=['GET', 'POST'])
@app.route('/admin/movie/edit/<path:t>', methods=['GET', 'POST'])
@need('admin')
def movie_form(t=None):
    old = {}
    if t:
        r = run("MATCH (m:Movie {title:$t}) RETURN m{.*} AS m", t=t)
        if not r:
            abort(404)
        old = r[0]['m']
    if request.method == 'POST':
        f = request.form
        title = f.get('title', '').strip()
        year = num(f.get('released'))
        tag = f.get('tagline', '').strip()
        if not title or len(title) > 200 or year is None or not 1880 <= year <= 2100 or len(tag) > 1000:
            flash('Киноны нэр, 1880–2100 хоорондох он, тайлбараа шалгана уу.', 'danger')
            return render_template('form.html', title='Кино бүртгэх', fields=[('title','Киноны нэр','text',title),('released','Нээлт хийсэн он','number',f.get('released','')),('tagline','Уриа үг','text',tag),('image','Постер зураг','file','')]), 400
        if title != t and run('MATCH (m:Movie {title:$title}) RETURN m LIMIT 1', title=title):
            flash('Энэ нэртэй кино бүртгэлтэй байна.', 'warning')
            return redirect(request.path)
        img = save_img(request.files.get('image'), 'movies')
        args = dict(title=title, rel=year, tag=tag, img=img)
        if t:
            run("""MATCH (m:Movie {title:$t}) SET m.title=$title, m.released=$rel, m.tagline=$tag,
                   m.image=coalesce($img, m.image)""", t=t, **args)
        else:
            run("""CREATE (m:Movie {title:$title}) SET m.released=$rel, m.tagline=$tag,
                   m.created_at=toString(datetime()), m.image=coalesce($img, m.image)""", **args)
        flash('Хадгаллаа', 'success')
        return redirect(url_for('movie', t=title))
    fields = [('title', 'Киноны нэр', 'text', old.get('title', '')),
              ('released', 'Нээлт хийсэн он', 'number', old.get('released', '')),
              ('tagline', 'Уриа үг', 'text', old.get('tagline', '')),
              ('image', 'Постер зураг', 'file', '')]
    return render_template('form.html', title='Кино засах' if t else 'Кино нэмэх', fields=fields)


@app.route('/admin/movie/delete/<path:t>', methods=['POST'])
@need('admin')
def movie_delete(t):
    run("MATCH (m:Movie {title:$t}) DETACH DELETE m", t=t)
    flash('Кино устгагдлаа', 'success')
    return redirect(url_for('movies'))


@app.route('/movies/collection', methods=['POST'])
@need()
def movie_collection():
    title = field('title')
    action = field('action')
    relationships = {'watchlist': 'WATCHLIST', 'like': 'LIKED'}
    if not title or action not in relationships:
        abort(400)
    relationship = relationships[action]
    username = session['user']['username']
    current = run("""MATCH (u:User {username:$u}), (m:Movie {title:$t})
        OPTIONAL MATCH (u)-[r]->(m) WHERE type(r) = $relationship
        RETURN m.title AS title, count(r) AS n""",
        u=username, t=title, relationship=relationship)
    if not current:
        abort(404)
    active = current[0]['n'] > 0
    if active:
        run("""MATCH (u:User {username:$u})-[r]->(m:Movie {title:$t})
            WHERE type(r) = $relationship DELETE r""",
            u=username, t=title, relationship=relationship)
        message = 'Жагсаалтаас хаслаа' if action == 'watchlist' else 'Таалагдсан тэмдэглэгээг арилгалаа'
        active = False
    else:
        run(f"""MATCH (u:User {{username:$u}}), (m:Movie {{title:$t}})
            MERGE (u)-[:{relationship}]->(m)""", u=username, t=title)
        message = 'Үзэх жагсаалтад нэмлээ' if action == 'watchlist' else 'Таалагдсанд тэмдэглэлээ'
        active = True
    if wants_json():
        return jsonify(ok=True, active=active, action=action, message=message)
    flash(message, 'success')
    return redirect(url_for('movie', t=title))


# ================= Үнэлгээ / Сэтгэгдэл =================
def _review_done(title, msg, code=200, ok=True):
    """JSON клиентэд JSON, браузерт flash + redirect буцаана."""
    if ok:
        flash(msg, 'success')
    if wants_json():
        return (jsonify(ok=ok, message=msg) if ok else jsonify(ok=False, error=msg)), code
    if not ok:
        flash(msg, 'danger')
    return redirect(url_for('movie', t=title) if title else url_for('movies'))


@app.route('/movies/review', methods=['POST', 'DELETE'])
@need()
def movie_review():
    """
    POST   /movies/review  {title, rating(0-100), summary}  -> (User)-[:REVIEWED {rating, summary}]->(Movie)
    DELETE /movies/review?title=..[&author=..]            -> өөрийн сэтгэгдлийг устгана;
                                                             ADMIN `author`-оор дурын хүнийхийг устгана.
    (HTML form нь DELETE илгээж чадахгүй тул POST + _method=DELETE-ийг мөн дэмжинэ.)
    """
    u = session['user']
    method = request.method
    if method == 'POST' and field('_method').upper() == 'DELETE':
        method = 'DELETE'
    title = field('title')
    if not title:
        return _review_done(None, 'Киноны нэр (title) шаардлагатай', 400, ok=False)

    if method == 'POST':
        rating = num(field('rating'))
        summary = field('summary')
        if rating is None or not 0 <= rating <= 100:
            return _review_done(title, 'Үнэлгээ 0–100 хооронд байна.', 400, ok=False)
        if not summary:
            return _review_done(title, 'Сэтгэгдлээ бичнэ үү', 400, ok=False)
        if len(summary) > SUMMARY_MAX:
            return _review_done(title, f'Сэтгэгдэл {SUMMARY_MAX} тэмдэгтээс хэтрэхгүй байх ёстой', 400, ok=False)
        r = run("""MATCH (u:User {username:$u}), (m:Movie {title:$t})
            OPTIONAL MATCH (u)-[old:REVIEWED]->(m)
            WITH u, m, old IS NULL AS isnew
            MERGE (u)-[r:REVIEWED]->(m)
            ON CREATE SET r.created = toString(datetime())
            SET r.rating = $rating, r.summary = $s, r.updated = toString(datetime())
            RETURN isnew""", u=u['username'], t=title, rating=rating, s=summary)
        if not r:
            return _review_done(None, 'Кино олдсонгүй', 404, ok=False)
        msg = 'Сэтгэгдэл нэмэгдлээ' if r[0]['isnew'] else 'Сэтгэгдэл шинэчлэгдлээ'
        flash(msg, 'success')
        if wants_json():
            return jsonify(ok=True, message=msg, review=dict(user=u['username'], title=title,
                                                           rating=rating, summary=summary)), (201 if r[0]['isnew'] else 200)
        return redirect(url_for('movie', t=title))

    # ---- DELETE ----
    is_admin = u['role'] == 'admin'
    author = field('author') or u['username']
    if author != u['username'] and not is_admin:
        abort(403)                      # энгийн хэрэглэгч бусдын сэтгэгдэлд хүрэхгүй
    r = run("""MATCH (n)-[r:REVIEWED]->(:Movie {title:$t})
        WHERE coalesce(n.username, n.name) = $a AND ($adm OR n:User)
        DELETE r RETURN count(*) AS n""", t=title, a=author, adm=is_admin)
    if not r or not r[0]['n']:
        return _review_done(title, 'Устгах сэтгэгдэл олдсонгүй', 404, ok=False)
    if author != u['username']:
        app.logger.info('ADMIN %s deleted review of %s on "%s"', u['username'], author, title)
    return _review_done(title, 'Сэтгэгдэл устгагдлаа')


# ================= Хүмүүс =================
PEOPLE_FILTER = """MATCH (p:Person)-[:%s]->(:Movie)
        WHERE toLower(p.name) CONTAINS toLower($q)
          AND ($y1 IS NULL OR p.born >= $y1) AND ($y2 IS NULL OR p.born <= $y2)
        WITH DISTINCT p"""


@app.route('/people/<sec>')
def people(sec):
    if sec not in SECTIONS:
        abort(404)
    rel, title = SECTIONS[sec]
    kw = dict(q=request.args.get('q', '').strip(), y1=num(request.args.get('y1')), y2=num(request.args.get('y2')))
    flt = PEOPLE_FILTER % rel
    total = run(flt + " RETURN count(p) AS n", **kw)[0]['n']
    page, skip, pager = paginate(total, PER_PAGE_PEOPLE)
    rows = run(flt + " RETURN p{.*} AS p ORDER BY p.name SKIP $skip LIMIT $lim", skip=skip, lim=PER_PAGE_PEOPLE, **kw)
    items = [dict(name=r['p']['name'], sub=f"төрсөн он: {r['p'].get('born', '-')}", img=r['p'].get('image'),
                  url=url_for('person', n=r['p']['name'])) for r in rows]
    return render_template('list.html', title=title, items=items, total=total, pager=pager,
                           lq='Хүний нэрээр хайх', ly='Төрсөн он', ph='Хүний нэр', found='хүн олдлоо',
                           add=url_for('person_form'))


@app.route('/person/<path:n>')
def person(n):
    rows = run("MATCH (p:Person {name:$n}) RETURN p{.*} AS p", n=n)
    if not rows:
        abort(404)
    films = run("""MATCH (:Person {name:$n})-[r]->(m:Movie)
        RETURN type(r) AS rel, m.title AS title, m.released AS year, r.roles AS roles
        ORDER BY m.released""", n=n)
    groups = {k: [f for f in films if f['rel'] == k] for k in DONE}
    return render_template('person.html', p=rows[0]['p'], groups=groups)


@app.route('/admin/person/new', methods=['GET', 'POST'])
@app.route('/admin/person/edit/<path:n>', methods=['GET', 'POST'])
@need('admin')
def person_form(n=None):
    old = {}
    if n:
        r = run("MATCH (p:Person {name:$n}) RETURN p{.*} AS p", n=n)
        if not r:
            abort(404)
        old = r[0]['p']
    if request.method == 'POST':
        f = request.form
        name = f.get('name', '').strip()
        if not name or len(name) > 200:
            abort(400)
        if not n and run('MATCH (p:Person) WHERE toLower(p.name)=toLower($name) RETURN p LIMIT 1', name=name):
            flash('Ижил нэртэй хүн бүртгэлтэй байна.', 'warning')
            return redirect(url_for('person', n=name))
        if n and name != n and run('MATCH (p:Person) WHERE toLower(p.name)=toLower($name) RETURN p LIMIT 1', name=name):
            flash('Ижил нэртэй хүн бүртгэлтэй байна.', 'warning')
            return redirect(url_for('person', n=n))
        img = save_img(request.files.get('image'), 'people')
        args = dict(name=name, born=num(f.get('born')), img=img)
        if n:
            run("MATCH (p:Person {name:$n}) SET p.name=$name, p.born=$born, p.image=coalesce($img, p.image)", n=n, **args)
        else:
            run("MERGE (p:Person {name:$name}) SET p.born=$born, p.image=coalesce($img, p.image)", **args)
        flash('Хадгаллаа', 'success')
        return redirect(url_for('person', n=name))
    fields = [('name', 'Нэр', 'text', old.get('name', '')),
              ('born', 'Төрсөн он', 'number', old.get('born', '')),
              ('image', 'Зураг', 'file', '')]
    return render_template('form.html', title='Хүн засах' if n else 'Хүн нэмэх', fields=fields)


@app.route('/admin/person/delete/<path:n>', methods=['POST'])
@need('admin')
def person_delete(n):
    run("MATCH (p:Person {name:$n}) DETACH DELETE p", n=n)
    flash('Хүн устгагдлаа', 'success')
    return redirect(url_for('people', sec='actors'))


# ================= Кинонд гишүүн бүртгэх (Admin) =================
@app.route('/admin/crew', methods=['GET', 'POST'])
@need('admin')
def crew():
    if request.method == 'POST':
        f = request.form
        m, p, role = f.get('movie', '').strip(), f.get('person', '').strip(), f.get('role', '')
        if role not in ROLE_MN:
            abort(400)
        roles = [x.strip() for x in f.get('roles', '').split(',') if x.strip()] if role == 'ACTED_IN' else None
        if not m or not p or not run('MATCH (m:Movie {title:$m}) RETURN m', m=m):
            flash('Кино сонгогдоогүй эсвэл олдсонгүй.', 'danger')
            return render_template('crew.html')
        # Admin may create a new Person inline. MERGE plus the case-insensitive
        # duplicate check above keeps the graph free from accidental duplicates.
        if f.get('create_person') == '1':
            if run('MATCH (p:Person) WHERE toLower(p.name)=toLower($p) RETURN p', p=p):
                flash('Энэ хүн өмнө нь бүртгэлтэй байна. Жагсаалтаас сонгоно уу.', 'warning')
                return redirect(url_for('crew', movie=m))
            run('MERGE (p:Person {name:$p}) SET p.born=$born', p=p, born=num(f.get('born')))
        r = run("""MATCH (p:Person {name:$p}), (m:Movie {title:$m})
            MERGE (p)-[r:%s]->(m) SET r.roles=$roles RETURN count(r) AS n""" % role, p=p, m=m, roles=roles)
        if r and r[0]['n']:
            flash(f'{p} - {ROLE_MN[role]} болгон бүртгэгдлээ', 'success')
            return redirect(url_for('movie', t=m))
        flash('Кино эсвэл хүн олдсонгүй. Жагсаалтаас сонгоно уу.', 'danger')
    return render_template('crew.html')


@app.route('/admin/crew/edit', methods=['POST'])
@need('admin')
def crew_edit():
    f = request.form
    rel = f.get('rel', '')
    if rel not in ROLE_MN:
        abort(400)
    roles = [x.strip() for x in f.get('roles', '').split(',') if x.strip()] if rel == 'ACTED_IN' else None
    run("""MATCH (p:Person {name:$person})-[r:%s]->(m:Movie {title:$movie})
          SET r.roles=$roles""" % rel, person=f.get('person', '').strip(), movie=f.get('movie', '').strip(), roles=roles)
    return redirect(url_for('movie', t=f.get('movie', '')))


@app.route('/admin/crew/remove', methods=['POST'])
@need('admin')
def crew_remove():
    f = request.form
    if f['rel'] not in ROLE_MN:
        abort(400)
    run("MATCH (:Person {name:$p})-[r:%s]->(:Movie {title:$m}) DELETE r" % f['rel'], p=f['person'], m=f['movie'])
    return redirect(url_for('movie', t=f['movie']))


# ================= Autocomplete API =================
@app.route('/api/movies')
def api_movies():
    r = run("MATCH (m:Movie) WHERE toLower(m.title) CONTAINS toLower($q) RETURN m.title AS x ORDER BY x LIMIT 10",
            q=request.args.get('q', ''))
    return jsonify([i['x'] for i in r])


@app.route('/api/people')
def api_people():
    r = run("MATCH (p:Person) WHERE toLower(p.name) CONTAINS toLower($q) RETURN p.name AS x ORDER BY x LIMIT 10",
            q=request.args.get('q', ''))
    return jsonify([i['x'] for i in r])


@app.route('/api/search')
def api_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    rows = run("""MATCH (m:Movie)
        OPTIONAL MATCH (:User)-[r:REVIEWED]->(m)
        WITH m, avg(r.rating) AS avg
        WHERE toLower(coalesce(m.title,'')) CONTAINS toLower($q)
           OR toString(coalesce(m.released,'')) CONTAINS $q
           OR EXISTS { MATCH (p:Person)-[]->(m) WHERE toLower(p.name) CONTAINS toLower($q) }
        RETURN m.title AS title, m.released AS released, m.image AS image, avg
        ORDER BY coalesce(avg, 0) DESC, title LIMIT 6""", q=q)
    people_rows = run("""MATCH (p:Person)
        WHERE toLower(coalesce(p.name, '')) CONTAINS toLower($q)
        RETURN p.name AS name, p.image AS image, p.born AS born
        ORDER BY p.name LIMIT 6""", q=q)
    results = [dict(title=r['title'], released=r['released'], image=img_url(r['image']),
                    kind='Кино', rating=round(r['avg'], 1) if r['avg'] is not None else None,
                    url=url_for('movie', t=r['title'])) for r in rows]
    results.extend(dict(title=r['name'], released=r['born'], image=img_url(r['image']), kind='Хүн',
                        rating=None, url=url_for('person', n=r['name'])) for r in people_rows)
    return jsonify(results[:10])


@app.route('/admin/dashboard')
@need('admin')
def dashboard():
    counts = run("""CALL { MATCH (m:Movie) RETURN count(m) AS movies }
        CALL { MATCH (p:Person) RETURN count(p) AS people }
        CALL { MATCH (u:User) RETURN count(u) AS users }
        CALL { MATCH ()-[r:REVIEWED]->() RETURN count(r) AS reviews }
        RETURN movies, people, users, reviews""")[0]
    top = run("""MATCH (m:Movie)<-[r:REVIEWED]-(:User)
        WITH m, avg(r.rating) AS avg, count(r) AS votes
        RETURN m{.*} AS m, avg, votes ORDER BY avg DESC LIMIT 5""")
    latest = run("MATCH (m:Movie) RETURN m{.*} AS m ORDER BY coalesce(m.created_at,'') DESC, m.released DESC LIMIT 5")
    return render_template('dashboard.html', counts=counts, top=top, latest=latest)


@app.errorhandler(Neo4jError)
@app.errorhandler(DriverError)
def db_error(error):
    app.logger.error('Database request failed: %s', type(error).__name__)
    msg = 'Өгөгдлийн сантай холбогдоход алдаа гарлаа. Түр хүлээгээд дахин оролдоно уу.'
    return (jsonify(ok=False, error=msg), 503) if wants_json() else (render_template('error.html', code=503, msg=msg), 503)

@app.route('/health')
def health():
    return jsonify(status='ok')

@app.route('/health/db')
def db_health():
    try:
        run('RETURN 1 AS ok')
    except (Neo4jError, DriverError, RuntimeError):
        return jsonify(status='unavailable'), 503
    return jsonify(status='ok')

@app.cli.command('init-db')
def init_db():
    init()
    click.echo('Database initialized.')

def init():
    run('CREATE CONSTRAINT user_username IF NOT EXISTS FOR (u:User) REQUIRE u.username IS UNIQUE')
    run('CREATE CONSTRAINT person_name IF NOT EXISTS FOR (p:Person) REQUIRE p.name IS UNIQUE')
    # Existing 1–5 reviews are converted once to the new 0–100 scale.
    run("MATCH ()-[r:REVIEWED]->() WHERE r.rating IS NOT NULL AND r.rating <= 5 SET r.rating = r.rating * 20")
    password = os.getenv('ADMIN_PASSWORD')
    if not password or len(password) < 12:
        raise RuntimeError('ADMIN_PASSWORD must contain at least 12 characters')
    run("MERGE (u:User {username:'admin'}) ON CREATE SET u.password=$h, u.role='admin'",
        h=generate_password_hash(password))

if __name__ == '__main__':
    init()
    app.run(host='127.0.0.1', port=int(os.getenv('PORT', '5000')), debug=os.getenv('FLASK_DEBUG') == '1')
