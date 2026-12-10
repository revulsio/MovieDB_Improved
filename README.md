# MovieDB — Flask + Neo4j AuraDB

Лабын PDF-д заасан кино бүртгэлийн аппын сайжруулсан хувилбар. Эх төслийн кино, хүмүүс, холбоос, хэрэглэгч, үнэлгээ, сэтгэгдлийн боломжуудыг хадгалсан.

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

`.env` файлыг нээгээд `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`-аа бөглөнө. Дээр үүсгэсэн утгыг `SECRET_KEY`-д, өөрийн сонгосон 12 ба түүнээс олон тэмдэгттэй нууц үгийг `ADMIN_PASSWORD`-д бичнэ.

```powershell
.\.venv\Scripts\python.exe -m flask --app movie_app.app init-db
# Зөвхөн backup байхгүй, хоосон туршилтын DB ашиглаж байгаа бол:
.\.venv\Scripts\python.exe -m scripts.seed_movies
.\.venv\Scripts\python.exe -m flask --app movie_app.app run
```

`http://127.0.0.1:5000` хаягаар нээнэ. `http://127.0.0.1:5000/health/db` нь DB холбоог шалгана. Admin хэрэглэгчийн нэр `admin`, нууц үг нь `ADMIN_PASSWORD`. Энэ нь зөвхөн анх үүсэхэд үйлчилнэ; restore хийсэн сан дахь өмнөх admin нууц үгийг автоматаар өөрчлөхгүй.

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

Environment Variables: `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `SECRET_KEY`, `ADMIN_PASSWORD`. Health Check Path: `/health`. Plan: Free (боломжтой бол). Эсвэл бэлэн `render.yaml`-аар Blueprint үүсгэж болно. Render-ийн URL гарсны дараа `/health/db`-г шалгана.

Render Free дээр локал файл тогтвортой хадгалагдахгүй. Шинээр upload хийсэн зураг restart/deploy дараа устаж болох тул бодит хэрэглээнд байнгын object storage хэрэгтэй. DB-д хадгалсан кино болон сэтгэгдэл AuraDB-д үлдэнэ. Байхгүй зурагт placeholder гарна.

Албан ёсны заавар: https://render.com/docs/deploy-flask

## 4. Лабын туршилт

- Admin эрхээр нэвтэрч **Кино → Нэмэх** дарна. Жишээ нэр: `Lab Test Movie`, он: `2026`, тайлбар: `Flask AuraDB test`. Хадгалсны дараа дэлгэрэнгүй хуудас гарна.
- Киноны жагсаалтаас `Lab Test` гэж хайж, 2026–2026 он сонгож, шинэ кино эхэнд эрэмбэлнэ. Хайлтыг цэвэрлэхэд бүх кино гарна.
- Neo4j Query дээр `MATCH (m:Movie {title:'Lab Test Movie'}) RETURN m` ажиллуулж хадгалсан эсэхийг шалгана.
- Энгийн хэрэглэгчээр бүртгүүлж нэвтрэн, үнэлгээ болон сэтгэгдэл нэмэх/засах/устгах боломжийг шалгана. Admin-аас өөр хүн кино нэмж болохгүй.
- Restore болсон өгөгдөл, Render URL, шинээр нэмсэн кино, шүүлтийн үр дүнгийн screenshot-уудыг багшид үзүүлнэ.

### Зураггүй бичлэгүүд болон туршилтын кино

`.env` файлдаа Neo4j холболтоо тохируулсны дараа зураггүй кино, хүмүүсийн зураг хайхдаа TMDB Access Token-оо асуухад оруулж эдгээрийг тус тус ажиллуулна:

```powershell
.\.venv\Scripts\python.exe -m scripts.add_posters
.\.venv\Scripts\python.exe -m scripts.add_people_images
```

Скриптүүд таарсан TMDB үр дүнгийн HTTPS зургийн холбоосыг DB-д хадгална. Таарахгүй бичлэгийг алгасаж тайлагнана; бүх бичлэгт зураг олдох баталгаа байхгүй.

README-ийн лабын жишээнд нэмсэн `Lab Test Movie`-г арилгахдаа:

```powershell
.\.venv\Scripts\python.exe -m scripts.remove_lab_test_movie
```

Энэ скрипт яг ижил нэртэй олдсон бичлэгүүдийг харуулж, `DELETE Lab Test Movie` гэж яг бичсэн тохиолдолд л тэдгээрийг холбоосуудын хамт устгана. Бусад кинонд хүрэхгүй. Скрипт DB-д холбогддог тул хэрэглэхээсээ өмнө `.env` дахь DB зөв эсэхийг шалгана.

## 5. Автомат тест

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Тестүүд нь Neo4j холболтыг mock хийж HTTP маршрут, киноны хайлт, эрэмбэлэлт, admin хамгаалалт, кино нэмэх болон CSRF-г шалгана. Бодит AuraDB тест биш. Энэхүү ZIP-ийг бэлтгэсэн орчинд Flask/Neo4j сан суулгах боломжгүй тул автомат тестийг энд ажиллуулаагүй; Python syntax шалгалт хийсэн. Бодит restore, Render deployment хийгдээгүй.

## Төслийн бүтэц

```
movie_app/app.py          Flask маршрутууд, Neo4j холболт
movie_app/templates/     HTML интерфэйс
movie_app/media/         Зураг
scripts/seed_movies.py   Жишээ өгөгдөл
render.yaml              Render Blueprint
.env.example             Орчны хувьсагчдын загвар
requirements.txt         Python сангууд
tests/test_app.py         Flask тестүүд
```
