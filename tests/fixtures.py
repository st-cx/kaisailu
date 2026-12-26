"""Explicit historical fixture for offline flow tests. Never loaded by the program."""
from functools import lru_cache
from store import ASSETS, ADAPTERS, TRACKS, load, compact, stamp

@lru_cache(maxsize=1)
def historical():
    return {e['id']:e for e in load((ASSETS/'events.json').read_bytes())}

def seed_snapshots(c):
    for key in ADAPTERS.keys()-TRACKS.keys():
        n=next(x for x in historical()[key]['notices'] if x.get('registration'))
        c.execute('INSERT OR REPLACE INTO verified VALUES(?,?,?)',(key,compact(n),stamp()))
