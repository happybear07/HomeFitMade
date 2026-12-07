"""Local SQLite accounts. Fernet encrypts profile and workout payloads; IDs are scoped."""
from __future__ import annotations
import json, os, re, sqlite3, time, uuid, hashlib, hmac, secrets
from contextlib import contextmanager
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

class AccountStore:
    def __init__(self, directory):
        directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
        self.path=directory/'accounts.sqlite3'; key=directory/'account_data.key'
        if not key.exists():
            if self.path.exists(): raise RuntimeError('계정 암호화 키가 없어 기존 DB를 열 수 없습니다. 백업 키를 복구하세요.')
            try:
                fd=os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'wb') as out: out.write(Fernet.generate_key())
            except FileExistsError: pass
        self.cipher=Fernet(key.read_bytes().strip())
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
            ''')
        try: self.path.chmod(0o600)
        except OSError: pass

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

    def register(self,name,password,allow_admin=False):
        name=normalized(name)
        if not valid_credentials(name,password): raise ValueError('아이디 3~32자(영문·숫자·._-), 비밀번호 10~128자')
        hashed=generate_password_hash(password)
        try:
            with self.db(True) as c:
                admin=int(allow_admin and not c.execute('SELECT 1 FROM accounts LIMIT 1').fetchone())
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
        return {r['sku'] for r in rows},sum(r['price'] for r in rows),equipped
    def game(self,owner,today,parts):
        from ..logic.game import quest_state, growth
        with self.db() as c:
            c.execute('BEGIN')
            q=quest_state(self.records(c,owner),today,parts)
            owned,spent,equipped=self.inventory(c,owner)
        return dict(q,owned=owned,spent=spent,coins=q['earned']-spent,equipped=equipped,
                    growth=growth(q['xp']//200+1))
    def buy(self,owner,sku,today,parts):
        from ..logic.game import ITEMS,quest_state
        item=ITEMS.get(sku)
        if not item: return '존재하지 않는 아이템이에요.'
        with self.db(True) as c:
            owned,spent,_=self.inventory(c,owner)
            q=quest_state(self.records(c,owner),today,parts)
            if sku in owned: return '이미 구매한 아이템이에요.'
            if q['xp']//200+1<item['level']: return '레벨 조건을 먼저 달성해 주세요.'
            if q['earned']-spent<item['price']: return '코인이 부족해요.'
            c.execute('INSERT INTO purchases VALUES(?,?,?)',(owner,sku,item['price']))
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
