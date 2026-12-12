"""Local SQLite accounts. Fernet encrypts profile and workout payloads; IDs are scoped."""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid, hashlib, hmac, secrets
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from cryptography.fernet import Fernet
def generate_password_hash(password):
    salt=secrets.token_bytes(16)
    digest=hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=3,maxmem=64*1024*1024,dklen=32)
    return 'scrypt:32768:8:3$'+salt.hex()+'$'+digest.hex()

def check_password_hash(encoded,password):
    try:
        scheme,salt,digest=encoded.split('$')
        if scheme!='scrypt:32768:8:3': return False
        actual=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=64*1024*1024,dklen=32)
        return hmac.compare_digest(actual,bytes.fromhex(digest))
    except (ValueError,TypeError): return False

NAME=re.compile(r'[a-z0-9_.-]{3,32}\Z')

def normalized(name): return str(name).strip().lower()

def valid_credentials(name,password):
    return bool(NAME.fullmatch(normalized(name))) and isinstance(password,str) and 10<=len(password)<=128

def key_fingerprint(key):
    """암호화 키 자체가 아니라 키를 구분하는 짧은 지문. 다른 키로 DB를 여는 실수를 막는 데 쓴다."""
    return hashlib.sha256(key).hexdigest()[:16]

class AccountStore:
    def __init__(self, directory, key=None):
        """key: 환경변수 DATA_KEY로 받은 Fernet 키(bytes). 없으면 data/account_data.key 파일을 쓴다(로컬 PC)."""
        directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
        self.path=directory/'accounts.sqlite3'
        if key is None:
            keyfile=directory/'account_data.key'
            if not keyfile.exists():
                if self.path.exists(): raise RuntimeError('계정 암호화 키가 없어 기존 DB를 열 수 없습니다. 백업 키를 복구하세요.')
                try:
                    fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'wb') as out: out.write(Fernet.generate_key())
                except FileExistsError: pass
            key=keyfile.read_bytes().strip()
        self.cipher=Fernet(key); self.fingerprint=key_fingerprint(key)
        with self.db() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS profiles(owner INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, payload BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS workouts(seq INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, rid TEXT NOT NULL, payload BLOB NOT NULL, UNIQUE(owner,rid));
            CREATE INDEX IF NOT EXISTS workouts_owner ON workouts(owner,seq);
            CREATE TABLE IF NOT EXISTS purchases(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, sku TEXT NOT NULL, price INTEGER NOT NULL CHECK(price>=0), PRIMARY KEY(owner,sku));
            CREATE TABLE IF NOT EXISTS equipment(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, slot TEXT NOT NULL, sku TEXT NOT NULL, PRIMARY KEY(owner,slot), FOREIGN KEY(owner,sku) REFERENCES purchases(owner,sku) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS login_limits(name TEXT PRIMARY KEY, attempts INTEGER NOT NULL, until REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS auth_sessions(token_hash TEXT PRIMARY KEY, owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS challenges(code TEXT PRIMARY KEY, creator INTEGER NOT NULL, opponent INTEGER, exercise TEXT NOT NULL, stake INTEGER NOT NULL CHECK(stake>=0), time_limit INTEGER NOT NULL, created REAL NOT NULL, expires REAL NOT NULL, creator_result TEXT, opponent_result TEXT);
            CREATE INDEX IF NOT EXISTS challenges_creator ON challenges(creator);
            CREATE INDEX IF NOT EXISTS challenges_opponent ON challenges(opponent);
            CREATE TABLE IF NOT EXISTS battles(id TEXT PRIMARY KEY, exercise TEXT NOT NULL, time_limit INTEGER NOT NULL, creator INTEGER NOT NULL, opponent INTEGER NOT NULL, created REAL NOT NULL, creator_ready REAL, opponent_ready REAL, start_at REAL, creator_live TEXT, opponent_live TEXT, creator_result TEXT, opponent_result TEXT, settled INTEGER NOT NULL DEFAULT 0, creator_delta INTEGER, opponent_delta INTEGER);
            CREATE INDEX IF NOT EXISTS battles_creator ON battles(creator);
            CREATE INDEX IF NOT EXISTS battles_opponent ON battles(opponent);
            CREATE TABLE IF NOT EXISTS battle_queue(owner INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, exercise TEXT NOT NULL, joined REAL NOT NULL, seen REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS meta(name TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS habit_checks(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, day TEXT NOT NULL, quest TEXT NOT NULL, PRIMARY KEY(owner,day,quest));
            CREATE TABLE IF NOT EXISTS streak_shields(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, day TEXT NOT NULL, price INTEGER NOT NULL CHECK(price>=0), PRIMARY KEY(owner,day));
            CREATE TABLE IF NOT EXISTS league_xp(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, key TEXT NOT NULL, week TEXT NOT NULL, xp INTEGER NOT NULL CHECK(xp>=0), at REAL NOT NULL, PRIMARY KEY(owner,key));
            CREATE INDEX IF NOT EXISTS league_xp_week ON league_xp(week,owner);
            CREATE TABLE IF NOT EXISTS league_members(week TEXT NOT NULL, owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, tier INTEGER NOT NULL, grp INTEGER NOT NULL, PRIMARY KEY(week,owner));
            CREATE INDEX IF NOT EXISTS league_members_grp ON league_members(week,tier,grp);
            '''+self._RATINGS_SQL)
            row=c.execute("SELECT value FROM meta WHERE name='key_fingerprint'").fetchone()
            if row is None: c.execute("INSERT INTO meta VALUES('key_fingerprint',?)",(self.fingerprint,))
            elif row['value']!=self.fingerprint:
                raise RuntimeError('DB를 만들 때와 다른 암호화 키입니다. DATA_KEY(또는 account_data.key)를 원래 키로 되돌리세요.')
        self._migrate_ratings()
        try: self.path.chmod(0o600)
        except OSError: pass

    # 랭킹 점수는 (사람, 운동)마다 한 줄. 예전 DB(사람마다 한 줄)는 _migrate_ratings가 옮긴다.
    _RATINGS_SQL=('CREATE TABLE IF NOT EXISTS ratings(owner INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, '
                  'exercise TEXT NOT NULL, rating INTEGER NOT NULL, wins INTEGER NOT NULL DEFAULT 0, '
                  'losses INTEGER NOT NULL DEFAULT 0, draws INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner,exercise));')
    def _migrate_ratings(self):
        """예전 ratings 표(운동 구분 없음)를 지우고, 정산된 대결을 다시 계산해 종목별 점수로 채운다."""
        from ..logic import battle as rules
        with self.db(True) as c:
            cols={r['name'] for r in c.execute('PRAGMA table_info(ratings)')}
            if 'exercise' not in cols:
                c.execute('DROP TABLE ratings'); c.execute(self._RATINGS_SQL)
                alive={r['id'] for r in c.execute('SELECT id FROM accounts')}
                for (who,ex),r in rules.replay(self._battles_all(c)).items():
                    if who in alive:
                        c.execute('INSERT INTO ratings(owner,exercise,rating,wins,losses,draws) VALUES(?,?,?,?,?,?)',
                                  (who,ex,r['rating'],r['wins'],r['losses'],r['draws']))
            c.execute('CREATE INDEX IF NOT EXISTS ratings_board ON ratings(exercise,rating DESC)')

    @contextmanager
    def db(self,write=False):
        c=sqlite3.connect(self.path,timeout=10)
        c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA secure_delete=ON')
        try:
            if write: c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()

    def seal(self,value): return self.cipher.encrypt(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode())
    def open(self,value): return json.loads(self.cipher.decrypt(value))

    def register(self,name,password,allow_admin=False,force_admin=False):
        """allow_admin: 첫 계정이면 관리자(로컬 PC 규칙). force_admin: ADMIN_USERNAMES에 있는 아이디(배포 규칙)."""
        name=normalized(name)
        if not valid_credentials(name,password): raise ValueError('아이디 3~32자(영문·숫자·._-), 비밀번호 10~128자')
        hashed=generate_password_hash(password)
        try:
            with self.db(True) as c:
                admin=int(force_admin or (allow_admin and not c.execute('SELECT 1 FROM accounts LIMIT 1').fetchone()))
                return c.execute('INSERT INTO accounts(username,password,admin) VALUES (?,?,?)',(name,hashed,admin)).lastrowid
        except sqlite3.IntegrityError as e: raise ValueError('이미 사용 중인 아이디입니다.') from e

    def account(self,owner):
        with self.db() as c:
            row=c.execute('SELECT id,username,admin FROM accounts WHERE id=?',(owner,)).fetchone()
            return dict(row) if row else None

    def new_session(self,owner):
        token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
        with self.db(True) as c:
            c.execute('DELETE FROM auth_sessions WHERE expires<=?',(time.time(),))
            c.execute('INSERT INTO auth_sessions VALUES(?,?,?)',(digest,owner,time.time()+7*86400))
        return token
    def session_account(self,owner,token):
        if not isinstance(token,str) or len(token)>128: return None
        digest=hashlib.sha256(token.encode()).hexdigest()
        with self.db() as c:
            row=c.execute('SELECT a.id,a.username,a.admin FROM accounts a JOIN auth_sessions s ON s.owner=a.id WHERE a.id=? AND s.token_hash=? AND s.expires>?',(owner,digest,time.time())).fetchone()
            return dict(row) if row else None
    def extend_session(self,owner,token,days):
        """로그인 기한을 오늘부터 days일로 늘린다. 남은 기한이 (days-5)일보다 짧을 때만 써서 요청마다 DB에 쓰지 않는다."""
        if not isinstance(token,str) or len(token)>128: return
        now=time.time(); digest=hashlib.sha256(token.encode()).hexdigest()
        with self.db(True) as c:
            c.execute('UPDATE auth_sessions SET expires=? WHERE owner=? AND token_hash=? AND expires<?',
                      (now+days*86400,owner,digest,now+(days-5)*86400))
    def end_session(self,owner,token):
        if not isinstance(token,str) or len(token)>128: return
        with self.db(True) as c:
            c.execute('DELETE FROM auth_sessions WHERE owner=? AND token_hash=?',(owner,hashlib.sha256(token.encode()).hexdigest()))

    def verify(self,owner,password):
        if not isinstance(password,str) or len(password)>128: return False
        with self.db() as c: row=c.execute('SELECT password FROM accounts WHERE id=?',(owner,)).fetchone()
        return bool(row and check_password_hash(row['password'],password))

    def authenticate(self,name,password):
        name=normalized(name)
        if not valid_credentials(name,password): return None
        now=time.time()
        with self.db(True) as c:
            c.execute('DELETE FROM login_limits WHERE until<=?',(now,))
            limit=c.execute('SELECT attempts FROM login_limits WHERE name=?',(name,)).fetchone()
            if limit and limit['attempts']>=5: return None
            row=c.execute('SELECT id,password FROM accounts WHERE username=?',(name,)).fetchone()
            if row and check_password_hash(row['password'],password):
                c.execute('DELETE FROM login_limits WHERE name=?',(name,)); return row['id']
            # Unknown names do not fill the DB with attacker-controlled strings.
            if row:
                c.execute('INSERT INTO login_limits VALUES(?,1,?) ON CONFLICT(name) DO UPDATE SET attempts=attempts+1',(name,now+60))
            return None

    def hit_limit(self,key,limit,window):
        """속도 제한: window초 안에 limit번까지 허용. 이번 시도가 허용되면 True. key 예: 'ip:1.2.3.4:login'."""
        now=time.time()
        with self.db(True) as c:
            c.execute('DELETE FROM login_limits WHERE until<=?',(now,))
            c.execute('INSERT INTO login_limits VALUES(?,1,?) ON CONFLICT(name) DO UPDATE SET attempts=attempts+1',(key,now+window))
            return c.execute('SELECT attempts FROM login_limits WHERE name=?',(key,)).fetchone()['attempts']<=limit

    def set_admin(self,name,admin=True):
        with self.db(True) as c:
            return c.execute('UPDATE accounts SET admin=? WHERE username=?',(int(admin),normalized(name))).rowcount>0

    def export(self,owner):
        """내 데이터 내보내기(평문 JSON). 계정 화면의 다운로드 버튼이 쓴다."""
        from ..logic.battle import EXERCISES
        with self.db() as c:
            c.execute('BEGIN')
            acc=c.execute('SELECT username FROM accounts WHERE id=?',(owner,)).fetchone()
            p=c.execute('SELECT payload FROM profiles WHERE owner=?',(owner,)).fetchone()
            owned,spent,equipped=self.inventory(c,owner)
            return {'username':acc['username'] if acc else None,'profile':self.open(p['payload']) if p else None,
                    'records':self.records(c,owner),'owned':sorted(owned),'spent':spent,'equipped':equipped,
                    'challenges':self._challenges(c,owner),'battles':self._battles(c,owner),'rating':self._rating(c,owner),
                    'ratings':{ex:self._rating(c,owner,ex) for ex in EXERCISES},
                    'league_xp':[dict(r) for r in c.execute('SELECT key,week,xp,at FROM league_xp WHERE owner=? ORDER BY at',(owner,))],
                    'league_weeks':[dict(r) for r in c.execute('SELECT week,tier,grp FROM league_members WHERE owner=? ORDER BY week',(owner,))],
                    'habit_checks':sorted(self._checks(c,owner)),
                    'streak_shields':sorted(d.isoformat() for d in self._shields(c,owner))}

    # ── 푸시업·스쿼트 내기 ─────────────────────────────────────────
    def _challenge_row(self,row):
        d=dict(row)
        for k in ('creator_result','opponent_result'):
            d[k]=json.loads(d[k]) if d[k] else None
        return d
    def _challenges(self,c,owner):
        return [self._challenge_row(r) for r in c.execute(
            '''SELECT ch.*, a.username AS creator_name, b.username AS opponent_name FROM challenges ch
               LEFT JOIN accounts a ON a.id=ch.creator LEFT JOIN accounts b ON b.id=ch.opponent
               WHERE ch.creator=? OR ch.opponent=? ORDER BY ch.created DESC''',(owner,owner))]
    def challenges(self,owner):
        with self.db() as c: return self._challenges(c,owner)
    def challenge(self,code):
        with self.db() as c:
            row=c.execute('''SELECT ch.*, a.username AS creator_name, b.username AS opponent_name FROM challenges ch
               LEFT JOIN accounts a ON a.id=ch.creator LEFT JOIN accounts b ON b.id=ch.opponent WHERE ch.code=?''',(code,)).fetchone()
            return self._challenge_row(row) if row else None
    def _bets(self,c,owner,now):
        """친구 내기로 늘거나 줄어든 코인(진행 중인 판돈은 빼 둔다). 실시간 대결은 코인을 걸지 않는다."""
        from ..logic import challenge
        return challenge.net(self._challenges(c,owner),owner,now)
    def _coins(self,c,owner,today,parts,now):
        from ..logic.game import quest_state
        _,spent,_=self.inventory(c,owner)
        return quest_state(self.records(c,owner),today,parts,self._checks(c,owner))['earned']-spent+self._bets(c,owner,now)
    def create_challenge(self,owner,exercise,stake,time_limit,today,parts):
        """코인을 걸고 내기를 만든다. 성공하면 (코드, None), 실패하면 (None, 이유)."""
        from ..logic.challenge import EXPIRE_SECONDS
        now=time.time(); code=secrets.token_urlsafe(6)
        with self.db(True) as c:
            if self._coins(c,owner,today,parts,now)<stake: return None,'코인이 부족해요.'
            c.execute('INSERT INTO challenges(code,creator,exercise,stake,time_limit,created,expires) VALUES(?,?,?,?,?,?,?)',
                      (code,owner,exercise,stake,time_limit,now,now+EXPIRE_SECONDS))
        return code,None
    def join_challenge(self,code,owner,today,parts):
        now=time.time()
        with self.db(True) as c:
            row=c.execute('SELECT * FROM challenges WHERE code=?',(code,)).fetchone()
            if not row: return '없는 내기예요.'
            if row['creator']==owner: return '내가 만든 내기에는 참가할 수 없어요.'
            if row['opponent'] is not None: return '이미 다른 사람이 참가했어요.'
            if row['expires']<=now: return '기한이 지난 내기예요.'
            if self._coins(c,owner,today,parts,now)<row['stake']: return '코인이 부족해요.'
            c.execute('UPDATE challenges SET opponent=? WHERE code=? AND opponent IS NULL',(owner,code))
        return None
    def submit_challenge(self,code,owner,result):
        """결과는 사람마다 한 번만. 이미 냈거나 참가자가 아니면 이유를 돌려준다."""
        now=time.time()
        with self.db(True) as c:
            row=c.execute('SELECT * FROM challenges WHERE code=?',(code,)).fetchone()
            if not row: return '없는 내기예요.'
            if row['expires']<=now: return '기한이 지난 내기예요.'
            col='creator_result' if owner==row['creator'] else 'opponent_result' if owner==row['opponent'] else None
            if col is None: return '이 내기의 참가자가 아니에요.'
            if row[col]: return '이미 결과를 냈어요. 내기는 한 번만 도전할 수 있어요.'
            c.execute(f'UPDATE challenges SET {col}=? WHERE code=? AND {col} IS NULL',(json.dumps(result,ensure_ascii=False),code))
            from ..logic import league
            self._league_award(c,owner,f'challenge:{code}',league.challenge_xp(result),now)
        return None

    # ── 실시간 랜덤 대결 (규칙: homefit/logic/battle.py) ─────────────
    _BATTLE_SQL=('SELECT bt.*, a.username AS creator_name, b.username AS opponent_name FROM battles bt '
                 'LEFT JOIN accounts a ON a.id=bt.creator LEFT JOIN accounts b ON b.id=bt.opponent')
    def _battle_row(self,row):
        d=dict(row); d['settled']=bool(d['settled'])
        for k in ('creator_live','opponent_live','creator_result','opponent_result'):
            d[k]=json.loads(d[k]) if d[k] else None
        return d
    def _battles(self,c,owner):
        return [self._battle_row(r) for r in c.execute(
            self._BATTLE_SQL+' WHERE bt.creator=? OR bt.opponent=? ORDER BY bt.created DESC',(owner,owner))]
    def _battles_all(self,c):
        return [self._battle_row(r) for r in c.execute(self._BATTLE_SQL)]
    def _battle(self,c,bid):
        row=c.execute(self._BATTLE_SQL+' WHERE bt.id=?',(bid,)).fetchone()
        return self._battle_row(row) if row else None
    def battles(self,owner):
        with self.db() as c: return self._battles(c,owner)
    def battle(self,bid):
        if not isinstance(bid,str): return None
        with self.db() as c: return self._battle(c,bid)
    def battle_queue(self,owner,exercise,now=None):
        """줄 서기. 기다리는 동안 1~2초마다 다시 부른다.
        (대결 id, None)=짝 지어짐(또는 진행 중인 대결), (None, None)=기다리는 중, (None, 이유)=실패."""
        from ..logic import battle as rules
        now=time.time() if now is None else now
        with self.db(True) as c:
            cur=rules.active(self._battles(c,owner),now)
            if cur:
                c.execute('DELETE FROM battle_queue WHERE owner=?',(owner,)); return cur['id'],None
            c.execute('DELETE FROM battle_queue WHERE seen<?',(now-rules.QUEUE_STALE,))
            waiting=c.execute('SELECT owner FROM battle_queue WHERE exercise=? AND owner<>? ORDER BY joined',
                              (exercise,owner)).fetchall()
            for row in waiting:      # 가장 오래 기다린 사람부터
                other=row['owner']
                if rules.active(self._battles(c,other),now):
                    c.execute('DELETE FROM battle_queue WHERE owner=?',(other,)); continue
                bid=secrets.token_urlsafe(8)
                c.execute('INSERT INTO battles(id,exercise,time_limit,creator,opponent,created) VALUES(?,?,?,?,?,?)',
                          (bid,exercise,rules.TIME_LIMIT,other,owner,now))
                c.execute('DELETE FROM battle_queue WHERE owner IN (?,?)',(owner,other))
                return bid,None
            c.execute('INSERT INTO battle_queue(owner,exercise,joined,seen) VALUES(?,?,?,?) '
                      'ON CONFLICT(owner) DO UPDATE SET seen=excluded.seen, '
                      'joined=CASE WHEN exercise=excluded.exercise THEN joined ELSE excluded.joined END, '
                      'exercise=excluded.exercise',(owner,exercise,now,now))
            return None,None
    def battle_leave(self,owner):
        with self.db(True) as c: c.execute('DELETE FROM battle_queue WHERE owner=?',(owner,))
    def battle_ready(self,bid,owner,now=None):
        """카메라 위치 확인을 통과했다. 둘 다 준비되면 COUNTDOWN초 뒤를 시작 시각으로 정한다."""
        from ..logic import battle as rules
        now=time.time() if now is None else now
        with self.db(True) as c:
            m=self._battle(c,bid); side=rules.side_of(m,owner)
            if side is None: return '이 대결의 참가자가 아니에요.'
            if rules.phase(m,now)!='ready': return None
            c.execute(f'UPDATE battles SET {side}_ready=? WHERE id=? AND {side}_ready IS NULL',(now,bid))
            c.execute('UPDATE battles SET start_at=? WHERE id=? AND start_at IS NULL '
                      'AND creator_ready IS NOT NULL AND opponent_ready IS NOT NULL',(now+rules.COUNTDOWN,bid))
            return None
    def battle_progress(self,bid,owner,data,now=None):
        """대결 중 1초마다 보내는 내 개수."""
        from ..logic import battle as rules
        now=time.time() if now is None else now
        with self.db(True) as c:
            m=self._battle(c,bid); side=rules.side_of(m,owner)
            if side is None: return '이 대결의 참가자가 아니에요.'
            ph=rules.phase(m,now)
            if ph=='countdown' or m[f'{side}_result']: return None
            if ph not in ('live','finishing'): return '지금은 개수를 보낼 수 없어요.'
            prog,err=rules.clean_progress(data,m[f'{side}_live'],min(now-m['start_at'],m['time_limit'])+1,m['exercise'])
            if err: return err
            c.execute(f'UPDATE battles SET {side}_live=? WHERE id=?',(json.dumps(prog),bid))
            return None
    def battle_finish(self,bid,owner,data,now=None):
        """최종 결과(평균 템포 포함). 사람마다 한 번만."""
        from ..logic import battle as rules
        now=time.time() if now is None else now
        with self.db(True) as c:
            m=self._battle(c,bid); side=rules.side_of(m,owner)
            if side is None: return '이 대결의 참가자가 아니에요.'
            if m[f'{side}_result']: return '이미 결과를 냈어요.'
            if rules.phase(m,now) not in ('live','finishing'): return '결과를 낼 수 있는 시간이 아니에요.'
            res,err=rules.finish_ok(m,side,data,now)
            if err: return err
            c.execute(f'UPDATE battles SET {side}_result=? WHERE id=? AND {side}_result IS NULL',(json.dumps(res,ensure_ascii=False),bid))
            return None
    def battle_settle(self,bid,now=None):
        """끝난 대결의 랭킹 점수를 한 번만 반영한다(settled 표시로 중복 방지)."""
        from ..logic import battle as rules
        now=time.time() if now is None else now
        with self.db(True) as c:
            m=self._battle(c,bid)
            if not m or m['settled'] or rules.phase(m,now) not in ('done','cancelled'): return
            ex=m['exercise']
            ra,rb=self._rating(c,m['creator'],ex)['rating'],self._rating(c,m['opponent'],ex)['rating']
            change=rules.rating_change(m,ra,rb,now)
            if change:
                winner=rules.outcome(m,now)['winner']
                for who,d in zip((m['creator'],m['opponent']),change):
                    if not c.execute('SELECT 1 FROM accounts WHERE id=?',(who,)).fetchone(): continue   # 탈퇴한 사람
                    w,l,dr=rules.tally(winner,who)
                    c.execute('INSERT INTO ratings(owner,exercise,rating,wins,losses,draws) VALUES(?,?,?,?,?,?) '
                              'ON CONFLICT(owner,exercise) DO UPDATE SET rating=rating+?,wins=wins+?,losses=losses+?,draws=draws+?',
                              (who,ex,rules.START_RATING+d,w,l,dr,d,w,l,dr))
            c.execute('UPDATE battles SET settled=1,creator_delta=?,opponent_delta=? WHERE id=?',
                      (change[0] if change else None,change[1] if change else None,bid))
            from ..logic import league
            for who in (m['creator'],m['opponent']):
                if c.execute('SELECT 1 FROM accounts WHERE id=?',(who,)).fetchone():
                    self._league_award(c,who,f'battle:{bid}',league.battle_xp(m,who,now),now)
    def _rating_rows(self,c):
        return [dict(r) for r in c.execute(
            'SELECT r.owner,a.username,r.exercise,r.rating,r.wins,r.losses,r.draws FROM ratings r JOIN accounts a ON a.id=r.owner')]
    def _rating(self,c,owner,exercise=None):
        """exercise가 있으면 그 종목 점수, None이면 종합 점수(logic.battle.overall_score). 모양은 같다:
        rating, wins, losses, draws, games, rank(대결 기록이 없으면 None)."""
        from ..logic import battle as rules
        if exercise is None: return rules.standing(rules.overall_board(self._rating_rows(c)),owner)
        row=c.execute('SELECT rating,wins,losses,draws FROM ratings WHERE owner=? AND exercise=?',(owner,exercise)).fetchone()
        d=dict(row) if row else {'rating':rules.START_RATING,'wins':0,'losses':0,'draws':0}
        d['games']=d['wins']+d['losses']+d['draws']
        d['rank']=c.execute('SELECT COUNT(*)+1 AS n FROM ratings WHERE exercise=? AND rating>?',(exercise,d['rating'])).fetchone()['n'] if row else None
        return d
    def rating(self,owner,exercise=None):
        with self.db() as c:
            c.execute('BEGIN')
            return self._rating(c,owner,exercise)
    def leaderboard(self,limit=20,exercise=None):
        """[{owner, username, rating, wins, losses, draws}] 점수 높은 순. exercise=None이면 종합 점수."""
        from ..logic import battle as rules
        with self.db() as c:
            if exercise is None:
                c.execute('BEGIN')
                return rules.overall_board(self._rating_rows(c))[:limit]
            return [dict(r) for r in c.execute(
                'SELECT r.owner,a.username,r.rating,r.wins,r.losses,r.draws FROM ratings r JOIN accounts a ON a.id=r.owner '
                'WHERE r.exercise=? ORDER BY r.rating DESC,r.wins DESC,r.owner LIMIT ?',(exercise,limit))]

    # ── 주간 리그 (규칙: homefit/logic/league.py) ──────────────────
    def _league_award(self,c,owner,key,xp,now,cap=None):
        """XP를 준다. 같은 key는 한 번만(cap이 있으면 key마다 cap까지 더함). 이번 주 리그 방에 없으면 넣는다.
        실제로 더해진 XP를 돌려준다."""
        from ..logic import league
        xp=int(xp)
        if xp<=0: return 0
        week=league.week_key(now)
        row=c.execute('SELECT xp FROM league_xp WHERE owner=? AND key=?',(owner,key)).fetchone()
        if row is None:
            gain=min(xp,cap) if cap else xp
            c.execute('INSERT INTO league_xp VALUES(?,?,?,?,?)',(owner,key,week,gain,now))
        elif cap and row['xp']<cap:
            gain=min(cap-row['xp'],xp)
            c.execute('UPDATE league_xp SET xp=xp+?,at=? WHERE owner=? AND key=?',(gain,now,owner,key))
        else: return 0
        if not c.execute('SELECT 1 FROM league_members WHERE week=? AND owner=?',(week,owner)).fetchone():
            tier=self._league_tier(c,owner,week)['new_tier']
            open_=c.execute('SELECT grp FROM league_members WHERE week=? AND tier=? GROUP BY grp HAVING COUNT(*)<? '
                            'ORDER BY grp DESC LIMIT 1',(week,tier,league.GROUP_SIZE)).fetchone()
            grp=open_['grp'] if open_ else c.execute('SELECT COALESCE(MAX(grp),0)+1 AS g FROM league_members WHERE week=?',(week,)).fetchone()['g']
            c.execute('INSERT INTO league_members VALUES(?,?,?,?)',(week,owner,tier,grp))
        return gain
    def league_award(self,owner,key,xp,now=None,cap=None):
        with self.db(True) as c: return self._league_award(c,owner,key,xp,time.time() if now is None else now,cap)
    def _league_group(self,c,week,grp):
        return [dict(r) for r in c.execute(
            '''SELECT m.owner,a.username,COALESCE(SUM(x.xp),0) AS xp,MAX(x.at) AS last FROM league_members m
               JOIN accounts a ON a.id=m.owner LEFT JOIN league_xp x ON x.owner=m.owner AND x.week=m.week
               WHERE m.week=? AND m.grp=? GROUP BY m.owner''',(week,grp))]
    def _league_tier(self,c,owner,week):
        """week 이전에 마지막으로 참가한 주의 결과. 참가한 적이 없으면 브론즈 유지로 본다."""
        last=c.execute('SELECT week,tier,grp FROM league_members WHERE owner=? AND week<? ORDER BY week DESC LIMIT 1',(owner,week)).fetchone()
        if not last: return {'week':None,'rank':None,'n':0,'tier':0,'new_tier':0,'move':0}
        return dict(self._league_settle(self._league_group(c,last['week'],last['grp']),owner,last['tier']),week=last['week'])
    @staticmethod
    def _league_settle(rows,owner,tier):
        from ..logic import league
        return league.settle(rows,owner,tier) or {'rank':None,'n':0,'tier':tier,'new_tier':tier,'move':0}
    def league(self,owner,now=None):
        """이번 주 리그 화면 데이터: week, tier(지금 티어 번호), joined, xp, rows(방 순위, 아직 안 들어갔으면 []),
        last(지난번 참가한 주의 결과: rank, n, tier, new_tier, move, week)."""
        from ..logic import league
        now=time.time() if now is None else now
        week=league.week_key(now)
        with self.db() as c:
            c.execute('BEGIN')
            last=self._league_tier(c,owner,week)
            me=c.execute('SELECT tier,grp FROM league_members WHERE week=? AND owner=?',(week,owner)).fetchone()
            rows=self._league_group(c,week,me['grp']) if me else []
        tier=me['tier'] if me else last['new_tier']
        mine=next((r for r in rows if r['owner']==owner),None)
        return {'week':week,'tier':tier,'joined':bool(me),'xp':mine['xp'] if mine else 0,'rows':rows,'last':last}

    def user_repo(self,owner): return ProfileRepo(self,owner)
    def record_repo(self,owner): return WorkoutRepo(self,owner)
    def records(self,c,owner):
        return [self.open(r['payload']) for r in c.execute('SELECT payload FROM workouts WHERE owner=? ORDER BY seq',(owner,))]
    def delete(self,owner):
        with self.db(True) as c:
            c.execute('DELETE FROM login_limits WHERE name=(SELECT username FROM accounts WHERE id=?)',(owner,))
            c.execute('DELETE FROM accounts WHERE id=?',(owner,))
    def inventory(self,c,owner):
        rows=list(c.execute('SELECT sku,price FROM purchases WHERE owner=?',(owner,)))
        equipped={r['slot']:r['sku'] for r in c.execute('SELECT slot,sku FROM equipment WHERE owner=?',(owner,))}
        # 쓴 코인 = 아이템 + 연속 기록 보호권
        shield=c.execute('SELECT COALESCE(SUM(price),0) AS s FROM streak_shields WHERE owner=?',(owner,)).fetchone()['s']
        return {r['sku'] for r in rows},sum(r['price'] for r in rows)+shield,equipped
    def _shields(self,c,owner):
        return {date.fromisoformat(r['day']) for r in c.execute('SELECT day FROM streak_shields WHERE owner=?',(owner,))}
    def shields(self,owner):
        with self.db() as c: return self._shields(c,owner)
    def use_shield(self,owner,day,today,parts):
        """연속 기록 보호권 사용(코인 차감). 실패하면 이유, 성공하면 None."""
        from ..logic.game import SHIELD_PRICE, shield_error
        from ..logic.streak import completed_dates
        with self.db(True) as c:
            error=shield_error(day,today,self._shields(c,owner),completed_dates(self.records(c,owner)))
            if error: return error
            if self._coins(c,owner,today,parts,time.time())<SHIELD_PRICE: return '코인이 부족해요.'
            c.execute('INSERT INTO streak_shields VALUES(?,?,?)',(owner,day.isoformat(),SHIELD_PRICE))
            return None
    def _checks(self,c,owner):
        return [(r['day'],r['quest']) for r in c.execute('SELECT day,quest FROM habit_checks WHERE owner=?',(owner,))]
    def check_habit(self,owner,day,quest):
        """생활 퀘스트(식단·러닝) 오늘 완료 체크. 같은 날 두 번 눌러도 한 번만 센다."""
        from ..logic.game import HABITS
        if quest not in HABITS: return False
        with self.db(True) as c:
            c.execute('INSERT OR IGNORE INTO habit_checks VALUES(?,?,?)',(owner,day.isoformat(),quest))
        return True
    def game(self,owner,today,parts):
        from ..logic.game import quest_state, game_view
        with self.db() as c:
            c.execute('BEGIN')
            q=quest_state(self.records(c,owner),today,parts,self._checks(c,owner))
            owned,spent,equipped=self.inventory(c,owner)
            return game_view(q,owned,spent,self._bets(c,owner,time.time()),equipped,self._shields(c,owner))
    def buy(self,owner,sku,today,parts):
        from ..logic.game import ITEMS,quest_state,buy_error,level_of
        with self.db(True) as c:
            owned,spent,_=self.inventory(c,owner)
            q=quest_state(self.records(c,owner),today,parts,self._checks(c,owner))
            coins=q['earned']-spent+self._bets(c,owner,time.time())
            error=buy_error(sku,owned,level_of(q['xp']),coins,q['bosses'])
            if error: return error
            c.execute('INSERT INTO purchases VALUES(?,?,?)',(owner,sku,ITEMS[sku]['price']))
            return None
    def equip(self,owner,sku):
        from ..logic.game import ITEMS
        item=ITEMS.get(sku)
        if not item: return '존재하지 않는 아이템이에요.'
        with self.db(True) as c:
            owned,_,equipped=self.inventory(c,owner)
            if sku not in owned: return '먼저 구매해 주세요.'
            slot=item['slot']
            if equipped.get(slot)==sku: c.execute('DELETE FROM equipment WHERE owner=? AND slot=?',(owner,slot))
            else: c.execute('INSERT INTO equipment VALUES(?,?,?) ON CONFLICT(owner,slot) DO UPDATE SET sku=excluded.sku',(owner,slot,sku))
            return None

class ProfileRepo:
    def __init__(self,store,owner): self.store,self.owner=store,owner
    def get(self):
        with self.store.db() as c: row=c.execute('SELECT payload FROM profiles WHERE owner=?',(self.owner,)).fetchone()
        return self.store.open(row['payload']) if row else None
    def save(self,user):
        with self.store.db(True) as c:
            c.execute('INSERT INTO profiles VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET payload=excluded.payload',(self.owner,self.store.seal(user)))

class WorkoutRepo:
    def __init__(self,store,owner): self.store,self.owner=store,owner
    def all(self):
        with self.store.db() as c: return self.store.records(c,self.owner)
    def get(self,record_id):
        with self.store.db() as c: row=c.execute('SELECT payload FROM workouts WHERE owner=? AND rid=?',(self.owner,record_id)).fetchone()
        return self.store.open(row['payload']) if row else None
    def append(self,record):
        record={'id':uuid.uuid4().hex,**record}
        with self.store.db(True) as c:
            c.execute('INSERT OR IGNORE INTO workouts(owner,rid,payload) VALUES(?,?,?)',(self.owner,record['id'],self.store.seal(record)))
            row=c.execute('SELECT payload FROM workouts WHERE owner=? AND rid=?',(self.owner,record['id'])).fetchone()
            return self.store.open(row['payload'])
    def update(self,record_id,**fields):
        with self.store.db(True) as c:
            row=c.execute('SELECT payload FROM workouts WHERE owner=? AND rid=?',(self.owner,record_id)).fetchone()
            if row:
                r=self.store.open(row['payload']); fields.pop('id',None); r.update(fields)
                c.execute('UPDATE workouts SET payload=? WHERE owner=? AND rid=?',(self.store.seal(r),self.owner,record_id))
