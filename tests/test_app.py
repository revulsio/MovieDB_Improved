import unittest
from unittest.mock import patch
from movie_app.app import app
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
        self.assertIn('class="active" href="/people/writers">Зохиолч</a>',writers)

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
        run.return_value = [{'title': 'Dune', 'released': 2021, 'image': None, 'avg': 92.4}]
        response = self.client.get('/api/search?q=dune')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json[0]['rating'], 92.4)
        self.assertIn('/movie/Dune', response.json[0]['url'])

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
