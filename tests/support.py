from __future__ import annotations
import copy
from datetime import datetime,timedelta,date
import json
from pathlib import Path
import os
import secrets
import sqlite3
import sys
import unittest
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
from store import *
from fixtures import seed_snapshots, historical
from board import Board,Projection,profile_from
from actions import dispatch,Conflict
from core.studio_decision import *
from core.studio_plan import export_calendar,alerts
from core.studio_rules import *
from intake import *
from local_rules import *
from service import one_article
from portfolio import *
from supervisor import *
from platform_win import *
import actions
import intelligence
import transport
import worker

NOW=datetime(2026,12,26,12,0,tzinfo=CHINA)
def profile(**kwargs):
    return dict({**DEFAULTS['profile'],'school':'wyu','school_name':'五邑大学','level':'本科','hours':9,
              'major':'计算机科学与技术','grade':2,'skill':2},**kwargs)
def calldecision(key='guide-14',data=None,ts=NOW,**kwargs):
    return decision(historical()[key] if key in historical() and key not in TRACKS else catalogue()[key],data or profile(),ts,**kwargs)

class Storage(unittest.TestCase):
    def setUp(self):
        self.root=ROOT/'var'/'tests'/('local-'+secrets.token_hex(10))
        self.s=Store(self.root).initialize()
        with self.s.db(True) as c:
            put(c,'profile',profile())
            # Simulate an explicit local opt-in for analysis queue tests.
            put(c,'ai',dict(DEFAULTS['ai'],enabled=True))
            seed_snapshots(c)
        self.fake_clock=patch('board.clock',lambda ts=None:NOW if ts is None else clock(ts))
        self.fake_clock.start()
        self.fake_now=patch('actions.stamp',lambda:int(NOW.timestamp()))
        self.fake_now.start()
    def tearDown(self):
        self.fake_now.stop()
        self.fake_clock.stop()
        assert self.root.resolve().parent==(ROOT/'var/tests').resolve() and self.root.name.startswith('local-')
        for file in self.root.glob('kaisailu.sqlite3*'):
            if file.is_file():file.unlink(missing_ok=True)
        for file in (self.root/'备份').glob('*.sqlite3'):file.unlink()
        if (self.root/'备份').exists() and not list((self.root/'备份').iterdir()):(self.root/'备份').rmdir()
        if not list(self.root.iterdir()):self.root.rmdir()
    def op(self,action,**data):return dispatch(self.s,action,data)
    def board(self):
        with self.s.db() as c:return Board(c,NOW)
    def details(self,key='guide-14'):return self.board().detail(key)
    def plan(self,op='start',event='guide-14',**data):
        prior=self.board().plan_map.get(event)
        args={'version':prior['plan']['version'] if prior else 0}
        return self.op('plan',op=op,event=event,**{**args,**data})
    def attach(self,body,event='guide-14',title='校内选拔补充通知',replace=None):
        kw=dict(replace=replace['id'],digest=replace['digest']) if replace else {}
        out=self.op('article',op='import',event=event,title=title,content=body,**kw)
        return self.article(out['id'])
    def article(self,ident):
        with self.s.db() as c:return one_article(c,ident)
    def confirm(self,r,**updates):
        return self.op('article',op='personal_rule',id=r['id'],digest=r['digest'],
                       **{**r['rules']['suggestion'],'confirmed':True,**updates})
    def agree(self,key='guide-14',flag=None):
        q=self.details(key)['decision']['check']
        self.op('check',event=key,token=q['token'],answers={r['key']:'no' if r['key']==flag else 'yes' for r in q['rows']})
