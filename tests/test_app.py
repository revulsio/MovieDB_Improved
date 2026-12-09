import unittest
from unittest.mock import patch
from movie_app.app import app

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
        self.assertEqual(run.call_args.kwargs['y1'],2000)
        self.assertIn('m.released DESC',run.call_args.args[0])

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

if __name__=='__main__':
    unittest.main()
