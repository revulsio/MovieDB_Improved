# MovieDB — Flask + Neo4j AuraDB

Flask, Jinja2, Neo4j ашигласан кино нээх платформ. Кино, жүжигчин, найруулагч, зохиолч, продюсерын каталогоос гадна гишүүний үнэлгээ, сэтгэгдэл, үзэх жагсаалт, таалагдсан тэмдэглэгээтэй.

## 1. AuraDB тохируулах

1. https://console.neo4j.io/ дээр өөрийн эрхээр нэвтэрч AuraDB Free instance үүсгэнэ.
2. Connection URI (`neo4j+s://...`), username, password-аа хадгална. Нууц үгээ GitHub-д нийтлэхгүй.
3. Хэрэв багшийн өгсөн Movie DB `.dump` эсвэл `.backup` файл байвал Aura console-ийн Restore from file (эсвэл тохирох Import database) үйлдлээр **шинэ, хоосон туршилтын instance** руу оруулна. Restore нь одоо байгаа өгөгдлийг солих боломжтой тул эхлээд backup авна. Файлын формат, хувилбарын нийцлийг шалгана.
4. Query дээр `MATCH (m:Movie) RETURN count(m) AS movies` ажиллуулж тоог шалгана.

Анхаар: ирсэн ZIP дотор Movie DB backup байгаагүй. `scripts/seed_movies.py` нь 15 кино, 15 холбоос бүхий нэмэлт жишээ өгөгдөл үүсгэнэ. Энэ нь эх Movie DB-ийн restore биш. Хэрэв жинхэнэ backup байгаа бол seed шаардлагагүй.

Албан ёсны заавар: https://neo4j.com/docs/aura/managing-instances/backup-restore-export/

## 2. Windows дээр ажиллуулах (PowerShell)

ZIP задлаад `requirements.txt` байгаа үндсэн хавтсанд терминал нээнэ.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

`.env` файлыг нээгээд `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`-аа бөглөнө. Дээр үүсгэсэн утгыг `SECRET_KEY`-д, өөрийн сонгосон 12 ба түүнээс олон тэмдэгттэй нууц үгийг `ADMIN_PASSWORD`-д бичнэ. TMDB зураг татах бол `TMDB_ACCESS_TOKEN`-д TMDB API read access token-оо нэмнэ. `.env` файлыг хэзээ ч GitHub-д commit хийж болохгүй.

```powershell
.\.venv\Scripts\python.exe -m flask --app movie_app.app init-db
# Зөвхөн backup байхгүй, хоосон туршилтын DB ашиглаж байгаа бол:
.\.venv\Scripts\python.exe -m scripts.seed_movies
.\.venv\Scripts\python.exe -m flask --app movie_app.app run
```

`http://127.0.0.1:5000` хаягаар нээнэ. Нүүр хуудас бодит сэтгэгдэл/үнэлгээ, шинэ бичлэг болон киноны багийн тоон мэдээлэлд тулгуурлан хэсгүүдээ харуулна; долоо хоногийн ангилал зөвхөн сүүлийн 7 хоногт үнэлсэн кинонуудыг авна. Каталог `/movies`, DB холбоо `/health/db` дээр байна. Admin хэрэглэгчийн нэр `admin`, нууц үг нь `ADMIN_PASSWORD`. Энэ нь зөвхөн анх үүсэхэд үйлчилнэ; restore хийсэн сан дахь өмнөх admin нууц үгийг автоматаар өөрчлөхгүй.

## 3. GitHub болон Render

Үндсэн хавтсыг шинэ GitHub repository-д оруулна. `.env` файл gitignore-д орсон ч commit хийхээс өмнө шалгана.

```sh
git init
git add .
git commit -m "Improve MovieDB Aura and Render deployment"
git branch -M main
git remote add origin YOUR_REPOSITORY_URL
git push -u origin main
```

Render (https://render.com/) → New Web Service → GitHub repo сонгоно. Runtime: Python; Root Directory: хоосон (repo үндэс); Build Command:

```sh
pip install -r requirements.txt
```

Start Command:

```sh
flask --app movie_app.app init-db && gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 movie_app.app:app
```

Environment Variables: `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `SECRET_KEY`, `ADMIN_PASSWORD`; зураг татах скрипт ашиглах бол `TMDB_ACCESS_TOKEN` нэмнэ. Health Check Path: `/health`. Plan: Free (боломжтой бол). Эсвэл бэлэн `render.yaml`-аар Blueprint үүсгэж болно. Render-ийн URL гарсны дараа `/health/db`-г шалгана.

Render Free дээр локал файл тогтвортой хадгалагдахгүй. Шинээр upload хийсэн зураг restart/deploy дараа устаж болох тул бодит хэрэглээнд байнгын object storage хэрэгтэй. DB-д хадгалсан кино болон сэтгэгдэл AuraDB-д үлдэнэ. Байхгүй зурагт placeholder гарна.

Албан ёсны заавар: https://render.com/docs/deploy-flask

## 4. Лабын туршилт

- Admin эрхээр нэвтэрч **Кино → Нэмэх** дарна. Жишээ нэр: `Lab Test Movie`, он: `2026`, тайлбар: `Flask AuraDB test`. Хадгалсны дараа дэлгэрэнгүй хуудас гарна.
- Киноны жагсаалтаас `Lab Test` гэж хайж, 2026–2026 он сонгож, шинэ кино эхэнд эрэмбэлнэ. Хайлтыг цэвэрлэхэд бүх кино гарна.
- Neo4j Query дээр `MATCH (m:Movie {title:'Lab Test Movie'}) RETURN m` ажиллуулж хадгалсан эсэхийг шалгана.
- Энгийн хэрэглэгчээр бүртгүүлж нэвтрэн, үнэлгээ болон сэтгэгдэл нэмэх/засах/устгах боломжийг шалгана. Admin-аас өөр хүн кино нэмж болохгүй.
- Restore болсон өгөгдөл, Render URL, шинээр нэмсэн кино, шүүлтийн үр дүнгийн screenshot-уудыг багшид үзүүлнэ.

### Зураггүй бичлэгүүд болон туршилтын кино

`.env` файлдаа `TMDB_ACCESS_TOKEN` болон Neo4j холболтоо тохируулсны дараа зураггүй кино, хүмүүсийн зураг, киноны backdrop-ийг тус тус ажиллуулж нөхөж болно:

```powershell
.\.venv\Scripts\python.exe -m scripts.add_posters
.\.venv\Scripts\python.exe -m scripts.add_people_images
.\.venv\Scripts\python.exe -m scripts.add_backdrops
```

Скриптүүд яг таарсан TMDB үр дүнгийн HTTPS зургийн холбоосыг DB-д хадгална; постер, profile image, backdrop-ийг давхар татаж одоо байгааг нь дарж бичихгүй. Таарахгүй бичлэгийг алгасаж тайлагнана; бүх бичлэгт зураг олдох баталгаа байхгүй. Аппын footer TMDB attribution харуулна. TMDB зураг/лого ашиглалтын нөхцөлийг мөн дагана.

README-ийн лабын жишээнд нэмсэн `Lab Test Movie`-г арилгахдаа:

```powershell
.\.venv\Scripts\python.exe -m scripts.remove_lab_test_movie
```

Энэ скрипт яг ижил нэртэй олдсон бичлэгүүдийг харуулж, `DELETE Lab Test Movie` гэж яг бичсэн тохиолдолд л тэдгээрийг холбоосуудын хамт устгана. Бусад кинонд хүрэхгүй. Скрипт DB-д холбогддог тул хэрэглэхээсээ өмнө `.env` дахь DB зөв эсэхийг шалгана.

## 5. Автомат тест

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Тестүүд Neo4j-г mock хийж нүүр хуудасны бодит өгөгдлийн render, ангиллын navigation, киноны хайлт/үнэлгээ, үзэх жагсаалт болон кино CRUD/CSRF зэргийг шалгана. Тест ажиллуулахдаа:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q movie_app scripts tests
```

Автомат тест нь бодит AuraDB болон TMDB дуудлага хийхгүй. Энэ өөрчлөлтөөр Render deployment эсвэл production DB-ийн мэдээлэл өөрчлөөгүй.

## Төслийн бүтэц

```
movie_app/app.py          Flask маршрутууд, Neo4j холболт
movie_app/templates/     Jinja2 хуудас, reusable components
movie_app/static/css/     Загварын токен, компонент, responsive дүрэм
movie_app/static/js/      Navigation, хайлт, харилцан үйлдэл
movie_app/media/         Зураг
scripts/seed_movies.py   Жишээ өгөгдөл
scripts/add_backdrops.py TMDB backdrop нөхөх
render.yaml              Render Blueprint
.env.example             Орчны хувьсагчдын загвар
requirements.txt         Python сангууд
tests/test_app.py         Flask тестүүд
```
