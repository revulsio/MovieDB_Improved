"""Optional sample dataset; does not restore or delete any original database."""
from movie_app.app import run, init

MOVIES = [
    ('The Matrix', 1999, 'Science fiction'),
    ('The Matrix Reloaded', 2003, 'Science fiction'),
    ('The Matrix Revolutions', 2003, 'Science fiction'),
    ('Inception', 2010, 'Science fiction'),
    ('Interstellar', 2014, 'Science fiction'),
    ('The Dark Knight', 2008, 'Action'),
    ('Forrest Gump', 1994, 'Drama'),
    ('The Green Mile', 1999, 'Drama'),
    ('The Shawshank Redemption', 1994, 'Drama'),
    ('The Prestige', 2006, 'Mystery'),
    ('Arrival', 2016, 'Science fiction'),
    ('Dune', 2021, 'Science fiction'),
    ('Dune: Part Two', 2024, 'Science fiction'),
    ('Oppenheimer', 2023, 'Drama'),
    ('Spirited Away', 2001, 'Animation'),
]
CREW = [
    ('Keanu Reeves', 1964, 'The Matrix', 'ACTED_IN', ['Neo']),
    ('Carrie-Anne Moss', 1967, 'The Matrix', 'ACTED_IN', ['Trinity']),
    ('Laurence Fishburne', 1961, 'The Matrix', 'ACTED_IN', ['Morpheus']),
    ('Lana Wachowski', 1965, 'The Matrix', 'DIRECTED', []),
    ('Lilly Wachowski', 1967, 'The Matrix', 'DIRECTED', []),
    ('Christopher Nolan', 1970, 'Inception', 'DIRECTED', []),
    ('Christopher Nolan', 1970, 'Interstellar', 'DIRECTED', []),
    ('Christopher Nolan', 1970, 'The Dark Knight', 'DIRECTED', []),
    ('Christopher Nolan', 1970, 'Oppenheimer', 'DIRECTED', []),
    ('Leonardo DiCaprio', 1974, 'Inception', 'ACTED_IN', ['Cobb']),
    ('Tom Hanks', 1956, 'Forrest Gump', 'ACTED_IN', ['Forrest Gump']),
    ('Tom Hanks', 1956, 'The Green Mile', 'ACTED_IN', ['Paul Edgecomb']),
    ('Denis Villeneuve', 1967, 'Arrival', 'DIRECTED', []),
    ('Denis Villeneuve', 1967, 'Dune', 'DIRECTED', []),
    ('Hayao Miyazaki', 1941, 'Spirited Away', 'DIRECTED', []),
]

def seed():
    init()
    run('''UNWIND $rows AS row MERGE (m:Movie {title:row.title})
        ON CREATE SET m.released=row.year, m.tagline=row.genre''',
        rows=[dict(title=t,year=y,genre=g) for t,y,g in MOVIES])
    for name, born, title, role, roles in CREW:
        assert role in {'ACTED_IN','DIRECTED','WROTE','PRODUCED'}
        run(f'''MERGE (p:Person {{name:$name}}) ON CREATE SET p.born=$born
            WITH p MATCH (m:Movie {{title:$title}})
            MERGE (p)-[r:{role}]->(m) ON CREATE SET r.roles=$roles''',
            name=name,born=born,title=title,roles=roles if role=='ACTED_IN' else None)
    print('Sample seed finished. Movie count:', run('MATCH (m:Movie) RETURN count(m) AS n')[0]['n'])

if __name__ == '__main__':
    seed()
