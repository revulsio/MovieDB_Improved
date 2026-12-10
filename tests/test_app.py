import unittest
from unittest.mock import patch
from movie_app.app import app
from scripts.add_backdrops import search_movie
from scripts.remove_lab_test_movie import TITLE, main as remove_lab_test_movie

class MovieAppTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, SECRET_KEY='test-key', SESSION_COOKIE_SECURE=False)
        self.client=app.test_client()

    def admin(self):
        with self.client.session_transaction() as session:
            session['user']={'username':'admin','role':'admin'}
            session['_csrf']='token'

    def test_health(self):
        self.assertEqual(self.client.get('/health').json, {'status':'ok'})

    def test_auth_pages_render_consistently(self):
        for path, heading in (('/login', 'Тавтай морил'), ('/register', 'Бүртгэл үүсгэх')):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn(heading, response.get_data(as_text=True))
            self.assertIn('data-password-toggle', response.get_data(as_text=True))

    @patch('movie_app.app.run')
    def test_person_detail_renders_filmography(self, run):
        run.side_effect = [
            [{'p': {'name':'Denis Villeneuve','born':1967,'image':None}}],
            [{'rel':'DIRECTED','title':'Dune','year':2021,'roles':None}],
        ]
        response = self.client.get('/person/Denis%20Villeneuve')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Dune', response.get_data(as_text=True))

    @patch('movie_app.app.run')
    def test_admin_dashboard_and_tools_render(self, run):
        self.admin()
        run.side_effect = [
            [{'movies': 4, 'people': 3, 'users': 2, 'reviews': 1}],
            [],
            [],
        ]
        dashboard = self.client.get('/admin/dashboard')
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn('Удирдлагын самбар', dashboard.get_data(as_text=True))
        self.assertEqual(self.client.get('/admin/movie/new').status_code, 200)
        self.assertEqual(self.client.get('/admin/person/new').status_code, 200)
        self.assertEqual(self.client.get('/admin/crew').status_code, 200)

    @patch('movie_app.app.run')
    def test_homepage_uses_real_catalog_data(self, run):
        movie = {'title':'Dune','released':2021,'image':'dune.jpg','backdrop':'dune-wide.jpg','tagline':'Arrakis'}
        run.side_effect = [
            [{'m':movie,'avg':88,'votes':4}],
            [{'m':movie,'avg':88,'votes':4,'activity':'2026-01-01'}],
            [{'m':movie,'avg':88,'votes':4}],
            [{'m':movie,'avg':88,'votes':4}],
            [{'m':movie,'avg':88,'votes':4}],
            [{'m':movie}],
            [{'p':{'name':'Denis Villeneuve','image':'denis.jpg'},'credits':2}],
            [{'author':'member','rating':90,'summary':'Great','updated':'2026-01-01','title':'Dune','image':'dune.jpg'}],
        ]

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('Кино ертөнцийг нээ.', html)
        self.assertIn('Энэ долоо хоногт алдартай', html)
        self.assertIn('Өндөр үнэлгээтэй', html)
        self.assertIn('Сүүлийн сэтгэгдэл', html)
        self.assertIn('Denis Villeneuve', html)
        self.assertEqual(run.call_count, 8)

    @patch('scripts.add_backdrops.api_get')
    def test_backdrop_lookup_requires_exact_movie_and_year(self, api_get):
        api_get.return_value = {'results': [{
            'title':'Dune', 'original_title':'Dune', 'release_date':'2021-10-22',
            'backdrop_path':'/dune.jpg'
        }]}
        result = search_movie('Dune', 2021)
        self.assertEqual(result['backdrop_path'], '/dune.jpg')

        api_get.return_value = {'results': [{
            'title':'Dune', 'original_title':'Dune', 'release_date':'1984-12-14',
            'backdrop_path':'/old-dune.jpg'
        }]}
        self.assertIsNone(search_movie('Dune', 2021))

    @patch('movie_app.app.run')
    def test_filter(self, run):
        run.side_effect=[[{'n':1}],[{'m':{'title':'Inception','released':2010},'avg':None,'n':0}]]
        response=self.client.get('/movies?q=Inception&y1=2000&y2=2020&sort=newest')
        self.assertEqual(response.status_code,200)
        self.assertIn('Inception', response.get_data(as_text=True))
        self.assertIn('<option value="newest" selected>', response.get_data(as_text=True))
        self.assertEqual(run.call_args.kwargs['y1'],2000)
        self.assertIn('m.released DESC',run.call_args.args[0])

    @patch('movie_app.app.run')
    def test_role_categories_are_navigable_and_active(self, run):
        run.side_effect=[[{'n':0}],[]]
        movies=self.client.get('/movies').get_data(as_text=True)
        self.assertIn('href="/people/actors">Жүжигчид</a>',movies)
        self.assertIn('href="/people/directors">Найруулагч</a>',movies)
        self.assertIn('href="/people/writers">Зохиолч</a>',movies)
        self.assertIn('href="/people/producers">Продюсер</a>',movies)

        run.side_effect=[[{'n':0}],[]]
        writers=self.client.get('/people/writers').get_data(as_text=True)
        self.assertIn('class="nav-link active" href="/people/writers">Зохиолч</a>',writers)

    def test_reversed_years(self):
        self.assertEqual(self.client.get('/movies?y1=2020&y2=2000').status_code,302)

    def test_guest_cannot_add(self):
        self.assertEqual(self.client.get('/admin/movie/new').status_code,302)

    @patch('movie_app.app.run')
    def test_add(self,run):
        self.admin()
        run.side_effect=[[],[]]
        response=self.client.post('/admin/movie/new',data={'csrf_token':'token','title':'Test movie','released':'2026','tagline':'Test'})
        self.assertEqual(response.status_code,302)
        self.assertIn('CREATE (m:Movie',run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs['rel'],2026)

    def test_invalid_year(self):
        self.admin()
        response=self.client.post('/admin/movie/new',data={'csrf_token':'token','title':'Test','released':'0'})
        self.assertEqual(response.status_code,400)

    def test_csrf(self):
        self.admin()
        self.assertEqual(self.client.post('/admin/movie/new',data={'title':'Test'}).status_code,400)

    @patch('movie_app.app.run')
    def test_rating_is_percent(self, run):
        self.admin()
        run.return_value = [{'isnew': True}]
        response = self.client.post('/movies/review', data={
            'csrf_token': 'token', 'title': 'Test movie', 'rating': '87', 'summary': 'Great'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(run.call_args.kwargs['rating'], 87)

    @patch('movie_app.app.run')
    def test_rating_rejects_old_five_star_range(self, run):
        self.admin()
        response = self.client.post('/movies/review', json={
            'title': 'Test movie', 'rating': '101', 'summary': 'Too high'
        })
        self.assertEqual(response.status_code, 400)
        run.assert_not_called()

    @patch('movie_app.app.run')
    def test_search_api_returns_cards(self, run):
        run.side_effect = [
            [{'title': 'Dune', 'released': 2021, 'image': 'images/movies/514a638b5f0343d587f2d371d6fd487f.jpg', 'avg': 92.4}],
            [{'name': 'Denis Villeneuve', 'born': 1967, 'image': 'images/movies/514a638b5f0343d587f2d371d6fd487f.jpg'}],
        ]
        response = self.client.get('/api/search?q=dune')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json[0]['rating'], 92.4)
        self.assertTrue(response.json[0]['image'].startswith('/media/'))
        self.assertIn('/movie/Dune', response.json[0]['url'])
        self.assertEqual(response.json[1]['kind'], 'Хүн')
        self.assertTrue(response.json[1]['image'].startswith('/media/'))
        self.assertIn('/person/Denis%20Villeneuve', response.json[1]['url'])

    @patch('movie_app.app.run')
    def test_movie_without_ratings_does_not_show_zero_average(self, run):
        run.side_effect = [
            [{'m': {'title':'Dune','released':2021,'image':None}, 'crew':[]}],
            [],
            [{'avg':None,'n':0}],
            [],
        ]
        response = self.client.get('/movie/Dune')
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Үнэлгээ хараахан алга', html)
        self.assertNotIn('<span class="rating-score">0%</span>', html)

    @patch('movie_app.app.run')
    def test_movie_collection_adds_and_removes_user_relationships(self, run):
        self.admin()
        run.side_effect = [[{'title':'Dune','n':0}], []]
        response = self.client.post('/movies/collection', data={
            'csrf_token':'token', 'title':'Dune', 'action':'watchlist'
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('MERGE (u)-[:WATCHLIST]', run.call_args.args[0])

        run.side_effect = [[{'title':'Dune','n':1}], []]
        response = self.client.post('/movies/collection', data={
            'csrf_token':'token', 'title':'Dune', 'action':'watchlist'
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('DELETE r', run.call_args.args[0])

    @patch('builtins.input', return_value='no')
    @patch('scripts.remove_lab_test_movie.run')
    def test_sample_movie_cleanup_requires_exact_confirmation(self, run, _input):
        run.return_value = [{'id': 'movie-1', 'year': 2026}]

        remove_lab_test_movie()

        self.assertEqual(run.call_args.kwargs['title'], TITLE)
        self.assertEqual(run.call_count, 1)

    @patch('builtins.input', return_value='DELETE Lab Test Movie')
    @patch('scripts.remove_lab_test_movie.run')
    def test_sample_movie_cleanup_deletes_only_confirmed_matches(self, run, _input):
        run.side_effect = [
            [{'id': 'movie-1', 'year': 2026}, {'id': 'movie-2', 'year': 2026}],
            [],
        ]

        remove_lab_test_movie()

        self.assertIn('DETACH DELETE', run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs['ids'], ['movie-1', 'movie-2'])

if __name__=='__main__':
    unittest.main()
