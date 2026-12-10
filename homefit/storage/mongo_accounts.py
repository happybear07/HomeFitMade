"""MongoDB(Atlas) 계정 저장소. SQLite용 AccountStore와 함수 이름·반환 모양이 같아서 routes는 둘을 구분하지 않는다.

- 신체정보와 운동 기록은 지금처럼 앱에서 Fernet으로 암호화한 뒤 저장한다(DB 관리자도 내용을 못 읽음).
- SQLite의 외래키 연쇄 삭제가 없으므로 계정 삭제는 컬렉션마다 직접 지운다.
- 로그인 세션과 시도 제한은 TTL 인덱스로 시간이 지나면 MongoDB가 자동으로 지운다.
- 여러 문서를 묶는 트랜잭션 대신, 유일 인덱스와 조건부 갱신으로 중복 구매·중복 참가를 막는다.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from datetime import date, datetime, timezone

from cryptography.fernet import Fernet
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from .accounts import check_password_hash, generate_password_hash, key_fingerprint, normalized, valid_credentials


def _utc(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _ts(value) -> float:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).timestamp()
    return float(value)


class MongoAccountStore:
    def __init__(self, db, key: bytes):
        """db: pymongo Database. key: Fernet 키(환경변수 DATA_KEY)."""
        self.db_ = db
        self.cipher = Fernet(key)
        self.fingerprint = key_fingerprint(key)
        d = db
        d.accounts.create_index("username", unique=True)
        d.workouts.create_index([("owner", ASCENDING), ("rid", ASCENDING)], unique=True)
        d.workouts.create_index([("owner", ASCENDING), ("seq", ASCENDING)])
        d.purchases.create_index([("owner", ASCENDING), ("sku", ASCENDING)], unique=True)
        d.equipment.create_index([("owner", ASCENDING), ("slot", ASCENDING)], unique=True)
        d.habit_checks.create_index([("owner", ASCENDING), ("day", ASCENDING), ("quest", ASCENDING)], unique=True)
        d.streak_shields.create_index([("owner", ASCENDING), ("day", ASCENDING)], unique=True)
        d.auth_sessions.create_index("expires", expireAfterSeconds=0)
        d.auth_sessions.create_index("owner")
        d.login_limits.create_index("until", expireAfterSeconds=0)
        d.challenges.create_index("creator")
        d.challenges.create_index("opponent")
        d.battles.create_index("creator")
        d.battles.create_index("opponent")
        d.battle_queue.create_index([("exercise", ASCENDING), ("joined", ASCENDING)])
        # 주간 리그: XP 한 건마다 {owner, key, week, xp, at}, 주마다 참가 {week, owner, tier, grp}
        d.league_xp.create_index([("owner", ASCENDING), ("key", ASCENDING)], unique=True)
        d.league_xp.create_index([("week", ASCENDING), ("owner", ASCENDING)])
        d.league_members.create_index([("week", ASCENDING), ("owner", ASCENDING)], unique=True)
        d.league_members.create_index([("week", ASCENDING), ("tier", ASCENDING), ("grp", ASCENDING)])
        meta = d.meta.find_one({"_id": "key_fingerprint"})
        if meta is None:
            d.meta.insert_one({"_id": "key_fingerprint", "value": self.fingerprint})
        elif meta["value"] != self.fingerprint:
            raise RuntimeError("DB를 만들 때와 다른 암호화 키입니다. DATA_KEY를 원래 키로 되돌리세요.")
        self._migrate_ratings()
        # 랭킹 점수는 (사람, 운동)마다 문서 하나: {owner, exercise, delta, wins, losses, draws}
        d.ratings.create_index([("owner", ASCENDING), ("exercise", ASCENDING)], unique=True)
        d.ratings.create_index([("exercise", ASCENDING), ("delta", DESCENDING), ("wins", DESCENDING)])

    def _migrate_ratings(self):
        """예전 ratings 문서(_id=사람, 운동 구분 없음)를 지우고 정산된 대결을 다시 계산해 종목별로 채운다.
        작업자가 여러 개여도 meta 표시를 먼저 넣은 한 곳만 옮긴다(두 번 더해지지 않게)."""
        from ..logic import battle as rules
        if not self.db_.ratings.find_one({"exercise": {"$exists": False}}, {"_id": 1}):
            return
        try:
            self.db_.meta.insert_one({"_id": "ratings_by_exercise", "at": _utc(time.time())})
        except DuplicateKeyError:
            return
        self.db_.ratings.delete_many({"exercise": {"$exists": False}})
        docs = list(self.db_.battles.find())
        alive = {a["_id"] for a in self.db_.accounts.find({}, {"_id": 1})}
        for (who, ex), r in rules.replay(self._battle_shape(docs)).items():
            if who in alive:
                self.db_.ratings.insert_one({"owner": who, "exercise": ex, "delta": r["rating"] - rules.START_RATING,
                                             "wins": r["wins"], "losses": r["losses"], "draws": r["draws"]})

    # ── 암호화 ─────────────────────────────────────────────
    def seal(self, value) -> bytes:
        return self.cipher.encrypt(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode())

    def open(self, value):
        return json.loads(self.cipher.decrypt(bytes(value)))

    # ── 계정 ───────────────────────────────────────────────
    def _next_id(self) -> int:
        doc = self.db_.counters.find_one_and_update({"_id": "accounts"}, {"$inc": {"seq": 1}},
                                                    upsert=True, return_document=ReturnDocument.AFTER)
        return int(doc["seq"])

    def register(self, name, password, allow_admin=False, force_admin=False):
        name = normalized(name)
        if not valid_credentials(name, password):
            raise ValueError("아이디 3~32자(영문·숫자·._-), 비밀번호 10~128자")
        if self.db_.accounts.find_one({"username": name}, {"_id": 1}):
            raise ValueError("이미 사용 중인 아이디입니다.")
        admin = bool(force_admin or (allow_admin and self.db_.accounts.estimated_document_count() == 0))
        uid = self._next_id()
        try:
            self.db_.accounts.insert_one({"_id": uid, "username": name, "password": generate_password_hash(password),
                                          "admin": admin, "created": _utc(time.time())})
        except DuplicateKeyError as e:
            raise ValueError("이미 사용 중인 아이디입니다.") from e
        return uid

    def account(self, owner):
        doc = self.db_.accounts.find_one({"_id": owner}, {"username": 1, "admin": 1})
        return {"id": doc["_id"], "username": doc["username"], "admin": int(doc["admin"])} if doc else None

    def set_admin(self, name, admin=True):
        return self.db_.accounts.update_one({"username": normalized(name)}, {"$set": {"admin": bool(admin)}}).matched_count > 0

    def new_session(self, owner):
        token = secrets.token_urlsafe(32)
        self.db_.auth_sessions.insert_one({"_id": hashlib.sha256(token.encode()).hexdigest(), "owner": owner,
                                           "expires": _utc(time.time() + 7 * 86400)})
        return token

    def session_account(self, owner, token):
        if not isinstance(token, str) or len(token) > 128:
            return None
        s = self.db_.auth_sessions.find_one({"_id": hashlib.sha256(token.encode()).hexdigest(), "owner": owner})
        if not s or _ts(s["expires"]) <= time.time():
            return None
        return self.account(owner)

    def extend_session(self, owner, token, days):
        """로그인 기한을 오늘부터 days일로 늘린다. 남은 기한이 (days-5)일보다 짧을 때만 쓴다(SQLite 저장소와 같은 규칙)."""
        if not isinstance(token, str) or len(token) > 128:
            return
        now, digest = time.time(), hashlib.sha256(token.encode()).hexdigest()
        s = self.db_.auth_sessions.find_one({"_id": digest, "owner": owner})
        if s and _ts(s["expires"]) < now + (days - 5) * 86400:
            self.db_.auth_sessions.update_one({"_id": digest}, {"$set": {"expires": _utc(now + days * 86400)}})

    def end_session(self, owner, token):
        if isinstance(token, str) and len(token) <= 128:
            self.db_.auth_sessions.delete_one({"_id": hashlib.sha256(token.encode()).hexdigest(), "owner": owner})

    def verify(self, owner, password):
        if not isinstance(password, str) or len(password) > 128:
            return False
        doc = self.db_.accounts.find_one({"_id": owner}, {"password": 1})
        return bool(doc and check_password_hash(doc["password"], password))

    def authenticate(self, name, password):
        name = normalized(name)
        if not valid_credentials(name, password):
            return None
        now = time.time()
        limit = self.db_.login_limits.find_one({"_id": name})
        if limit and _ts(limit["until"]) > now and limit["attempts"] >= 5:
            return None
        doc = self.db_.accounts.find_one({"username": name}, {"password": 1})
        if doc and check_password_hash(doc["password"], password):
            self.db_.login_limits.delete_one({"_id": name})
            return doc["_id"]
        if doc:   # 없는 아이디는 기록하지 않는다(SQLite 버전과 같음)
            if limit and _ts(limit["until"]) > now:
                self.db_.login_limits.update_one({"_id": name}, {"$inc": {"attempts": 1}})
            else:
                self.db_.login_limits.replace_one({"_id": name}, {"attempts": 1, "until": _utc(now + 60)}, upsert=True)
        return None

    def hit_limit(self, key, limit, window):
        now = time.time()
        doc = self.db_.login_limits.find_one({"_id": key})
        if doc and _ts(doc["until"]) > now:
            doc = self.db_.login_limits.find_one_and_update({"_id": key}, {"$inc": {"attempts": 1}},
                                                            return_document=ReturnDocument.AFTER)
            return doc["attempts"] <= limit
        self.db_.login_limits.replace_one({"_id": key}, {"attempts": 1, "until": _utc(now + window)}, upsert=True)
        return 1 <= limit

    def delete(self, owner):
        doc = self.db_.accounts.find_one({"_id": owner}, {"username": 1})
        for name in ("profiles", "battle_queue"):
            self.db_[name].delete_many({"_id": owner})
        for name in ("workouts", "purchases", "equipment", "auth_sessions", "ratings", "league_xp", "league_members", "habit_checks", "streak_shields"):
            self.db_[name].delete_many({"owner": owner})
        if doc:
            self.db_.login_limits.delete_one({"_id": doc["username"]})
        self.db_.accounts.delete_one({"_id": owner})

    # ── 기록·상점 ───────────────────────────────────────────
    def user_repo(self, owner):
        return MongoProfileRepo(self, owner)

    def record_repo(self, owner):
        return MongoWorkoutRepo(self, owner)

    def records_of(self, owner):
        return [self.open(d["payload"]) for d in self.db_.workouts.find({"owner": owner}).sort("seq", ASCENDING)]

    def checks_of(self, owner):
        return [(d["day"], d["quest"]) for d in self.db_.habit_checks.find({"owner": owner})]

    def check_habit(self, owner, day, quest):
        """생활 퀘스트(식단·러닝) 오늘 완료 체크. 같은 날 두 번 눌러도 한 번만 센다."""
        from ..logic.game import HABITS
        if quest not in HABITS:
            return False
        self.db_.habit_checks.update_one({"owner": owner, "day": day.isoformat(), "quest": quest},
                                         {"$setOnInsert": {"owner": owner, "day": day.isoformat(), "quest": quest}}, upsert=True)
        return True

    def inventory_of(self, owner):
        rows = list(self.db_.purchases.find({"owner": owner}))
        equipped = {d["slot"]: d["sku"] for d in self.db_.equipment.find({"owner": owner})}
        shield = sum(int(d["price"]) for d in self.db_.streak_shields.find({"owner": owner}))   # 연속 기록 보호권
        return {r["sku"] for r in rows}, sum(int(r["price"]) for r in rows) + shield, equipped

    def shields(self, owner):
        return {date.fromisoformat(d["day"]) for d in self.db_.streak_shields.find({"owner": owner})}

    def use_shield(self, owner, day, today, parts):
        """연속 기록 보호권 사용(코인 차감). 실패하면 이유, 성공하면 None."""
        from ..logic.game import SHIELD_PRICE, shield_error
        from ..logic.streak import completed_dates
        error = shield_error(day, today, self.shields(owner), completed_dates(self.records_of(owner)))
        if error:
            return error
        if self._coins(owner, today, parts, time.time()) < SHIELD_PRICE:
            return "코인이 부족해요."
        try:
            self.db_.streak_shields.insert_one({"owner": owner, "day": day.isoformat(), "price": SHIELD_PRICE})
        except DuplicateKeyError:
            return "이미 보호권을 쓴 날이에요."
        return None

    def _bets(self, owner, now):
        """친구 내기로 늘거나 줄어든 코인(진행 중인 판돈은 빼 둔다). 실시간 대결은 코인을 걸지 않는다."""
        from ..logic import challenge
        return challenge.net(self.challenges(owner), owner, now)

    def _coins(self, owner, today, parts, now):
        from ..logic.game import quest_state
        _, spent, _ = self.inventory_of(owner)
        return quest_state(self.records_of(owner), today, parts, self.checks_of(owner))["earned"] - spent + self._bets(owner, now)

    def game(self, owner, today, parts):
        from ..logic.game import game_view, quest_state
        q = quest_state(self.records_of(owner), today, parts, self.checks_of(owner))
        owned, spent, equipped = self.inventory_of(owner)
        return game_view(q, owned, spent, self._bets(owner, time.time()), equipped, self.shields(owner))

    def buy(self, owner, sku, today, parts):
        from ..logic.game import ITEMS, buy_error, level_of, quest_state
        owned, spent, _ = self.inventory_of(owner)
        q = quest_state(self.records_of(owner), today, parts, self.checks_of(owner))
        coins = q["earned"] - spent + self._bets(owner, time.time())
        error = buy_error(sku, owned, level_of(q["xp"]), coins, q["bosses"])
        if error:
            return error
        try:
            self.db_.purchases.insert_one({"owner": owner, "sku": sku, "price": int(ITEMS[sku]["price"])})
        except DuplicateKeyError:
            return "이미 구매한 아이템이에요."
        return None

    def equip(self, owner, sku):
        from ..logic.game import ITEMS
        item = ITEMS.get(sku)
        if not item:
            return "존재하지 않는 아이템이에요."
        owned, _, equipped = self.inventory_of(owner)
        if sku not in owned:
            return "먼저 구매해 주세요."
        slot = item["slot"]
        if equipped.get(slot) == sku:
            self.db_.equipment.delete_one({"owner": owner, "slot": slot})
        else:
            self.db_.equipment.replace_one({"owner": owner, "slot": slot}, {"owner": owner, "slot": slot, "sku": sku}, upsert=True)
        return None

    def export(self, owner):
        from ..logic.battle import EXERCISES
        acc = self.account(owner)
        p = self.db_.profiles.find_one({"_id": owner})
        owned, spent, equipped = self.inventory_of(owner)
        return {"username": acc["username"] if acc else None, "profile": self.open(p["payload"]) if p else None,
                "records": self.records_of(owner), "owned": sorted(owned), "spent": spent, "equipped": equipped,
                "challenges": self.challenges(owner), "battles": self.battles(owner), "rating": self.rating(owner),
                "ratings": {ex: self.rating(owner, ex) for ex in EXERCISES},
                "league_xp": [{k: (_ts(d[k]) if k == "at" else d[k]) for k in ("key", "week", "xp", "at")}
                              for d in self.db_.league_xp.find({"owner": owner}).sort("at", ASCENDING)],
                "league_weeks": [{k: d[k] for k in ("week", "tier", "grp")}
                                 for d in self.db_.league_members.find({"owner": owner}).sort("week", ASCENDING)],
                "habit_checks": sorted(self.checks_of(owner)),
                "streak_shields": sorted(d.isoformat() for d in self.shields(owner))}

    # ── 내기 ───────────────────────────────────────────────
    def _names(self, ids):
        ids = [i for i in ids if i is not None]
        return {d["_id"]: d["username"] for d in self.db_.accounts.find({"_id": {"$in": ids}}, {"username": 1})}

    def _shape(self, docs):
        names = self._names({x for d in docs for x in (d["creator"], d.get("opponent"))})
        out = []
        for d in docs:
            ch = {k: d.get(k) for k in ("creator", "opponent", "exercise", "stake", "time_limit",
                                       "creator_result", "opponent_result")}
            ch.update(code=d["_id"], created=_ts(d["created"]), expires=_ts(d["expires"]),
                      creator_name=names.get(d["creator"]), opponent_name=names.get(d.get("opponent")))
            out.append(ch)
        return out

    def challenges(self, owner):
        docs = list(self.db_.challenges.find({"$or": [{"creator": owner}, {"opponent": owner}]}).sort("created", DESCENDING))
        return self._shape(docs)

    def challenge(self, code):
        if not isinstance(code, str):
            return None
        doc = self.db_.challenges.find_one({"_id": code})
        return self._shape([doc])[0] if doc else None

    def create_challenge(self, owner, exercise, stake, time_limit, today, parts):
        from ..logic.challenge import EXPIRE_SECONDS
        now = time.time()
        if self._coins(owner, today, parts, now) < stake:
            return None, "코인이 부족해요."
        code = secrets.token_urlsafe(6)
        self.db_.challenges.insert_one({"_id": code, "creator": owner, "opponent": None, "exercise": exercise,
                                        "stake": int(stake), "time_limit": int(time_limit), "created": _utc(now),
                                        "expires": _utc(now + EXPIRE_SECONDS), "creator_result": None,
                                        "opponent_result": None})
        return code, None

    def join_challenge(self, code, owner, today, parts):
        ch = self.challenge(code)
        now = time.time()
        if not ch:
            return "없는 내기예요."
        if ch["creator"] == owner:
            return "내가 만든 내기에는 참가할 수 없어요."
        if ch["opponent"] is not None:
            return "이미 다른 사람이 참가했어요."
        if ch["expires"] <= now:
            return "기한이 지난 내기예요."
        if self._coins(owner, today, parts, now) < ch["stake"]:
            return "코인이 부족해요."
        res = self.db_.challenges.update_one({"_id": code, "opponent": None}, {"$set": {"opponent": owner}})
        return None if res.modified_count else "이미 다른 사람이 참가했어요."

    def submit_challenge(self, code, owner, result):
        ch = self.challenge(code)
        if not ch:
            return "없는 내기예요."
        if ch["expires"] <= time.time():
            return "기한이 지난 내기예요."
        field = "creator_result" if owner == ch["creator"] else "opponent_result" if owner == ch["opponent"] else None
        if field is None:
            return "이 내기의 참가자가 아니에요."
        res = self.db_.challenges.update_one({"_id": code, field: None}, {"$set": {field: result}})
        if not res.modified_count:
            return "이미 결과를 냈어요. 내기는 한 번만 도전할 수 있어요."
        from ..logic import league
        self.league_award(owner, f"challenge:{code}", league.challenge_xp(result))
        return None


    # ── 실시간 랜덤 대결 (규칙: homefit/logic/battle.py) ───────────
    _BATTLE_KEYS = ("creator", "opponent", "exercise", "time_limit", "created", "creator_ready",
                    "opponent_ready", "start_at", "creator_live", "opponent_live", "creator_result",
                    "opponent_result", "creator_delta", "opponent_delta")

    def _battle_shape(self, docs):
        names = self._names({x for d in docs for x in (d["creator"], d["opponent"])})
        out = []
        for d in docs:
            m = {k: d.get(k) for k in self._BATTLE_KEYS}
            m.update(id=d["_id"], settled=bool(d.get("settled")), creator_name=names.get(d["creator"]),
                     opponent_name=names.get(d["opponent"]))
            out.append(m)
        return out

    def battles(self, owner):
        docs = list(self.db_.battles.find({"$or": [{"creator": owner}, {"opponent": owner}]}).sort("created", DESCENDING))
        return self._battle_shape(docs)

    def battle(self, bid):
        if not isinstance(bid, str):
            return None
        doc = self.db_.battles.find_one({"_id": bid})
        return self._battle_shape([doc])[0] if doc else None

    def battle_queue(self, owner, exercise, now=None):
        """줄 서기. 기다리는 동안 1~2초마다 다시 부른다. 반환 모양은 SQLite와 같다.
        가장 오래 기다린 사람을 find_one_and_delete로 '한 사람만' 데려가서 두 사람이 같은 상대를 잡는 일을 막는다."""
        from ..logic import battle as rules
        now = time.time() if now is None else now
        q = self.db_.battle_queue
        cur = rules.active(self.battles(owner), now)
        if cur:
            q.delete_one({"_id": owner})
            return cur["id"], None
        q.delete_many({"seen": {"$lt": now - rules.QUEUE_STALE}})
        for _ in range(5):
            other = q.find_one_and_delete({"exercise": exercise, "_id": {"$ne": owner}},
                                          sort=[("joined", ASCENDING)])
            if not other:
                break
            o = other["_id"]
            if rules.active(self.battles(o), now):
                continue
            bid = secrets.token_urlsafe(8)
            self.db_.battles.insert_one({"_id": bid, "exercise": exercise,
                                         "time_limit": rules.TIME_LIMIT, "creator": o, "opponent": owner,
                                         "created": now, "creator_ready": None, "opponent_ready": None,
                                         "start_at": None, "creator_live": None, "opponent_live": None,
                                         "creator_result": None, "opponent_result": None, "settled": False,
                                         "creator_delta": None, "opponent_delta": None})
            q.delete_one({"_id": owner})
            return bid, None
        mine = q.find_one({"_id": owner})
        same = mine and mine["exercise"] == exercise
        q.replace_one({"_id": owner}, {"exercise": exercise,
                                       "joined": mine["joined"] if same else now, "seen": now}, upsert=True)
        return None, None

    def battle_leave(self, owner):
        self.db_.battle_queue.delete_one({"_id": owner})

    def battle_ready(self, bid, owner, now=None):
        from ..logic import battle as rules
        now = time.time() if now is None else now
        m = self.battle(bid)
        side = rules.side_of(m, owner)
        if side is None:
            return "이 대결의 참가자가 아니에요."
        if rules.phase(m, now) != "ready":
            return None
        self.db_.battles.update_one({"_id": bid, f"{side}_ready": None}, {"$set": {f"{side}_ready": now}})
        self.db_.battles.update_one({"_id": bid, "start_at": None, "creator_ready": {"$ne": None},
                                     "opponent_ready": {"$ne": None}},
                                    {"$set": {"start_at": now + rules.COUNTDOWN}})
        return None

    def battle_progress(self, bid, owner, data, now=None):
        from ..logic import battle as rules
        now = time.time() if now is None else now
        m = self.battle(bid)
        side = rules.side_of(m, owner)
        if side is None:
            return "이 대결의 참가자가 아니에요."
        ph = rules.phase(m, now)
        if ph == "countdown" or m[f"{side}_result"]:
            return None
        if ph not in ("live", "finishing"):
            return "지금은 개수를 보낼 수 없어요."
        prog, err = rules.clean_progress(data, m[f"{side}_live"], min(now - m["start_at"], m["time_limit"]) + 1,
                                         m["exercise"])
        if err:
            return err
        self.db_.battles.update_one({"_id": bid}, {"$set": {f"{side}_live": prog}})
        return None

    def battle_finish(self, bid, owner, data, now=None):
        from ..logic import battle as rules
        now = time.time() if now is None else now
        m = self.battle(bid)
        side = rules.side_of(m, owner)
        if side is None:
            return "이 대결의 참가자가 아니에요."
        if m[f"{side}_result"]:
            return "이미 결과를 냈어요."
        if rules.phase(m, now) not in ("live", "finishing"):
            return "결과를 낼 수 있는 시간이 아니에요."
        res, err = rules.finish_ok(m, side, data, now)
        if err:
            return err
        done = self.db_.battles.update_one({"_id": bid, f"{side}_result": None}, {"$set": {f"{side}_result": res}})
        return None if done.modified_count else "이미 결과를 냈어요."

    def battle_settle(self, bid, now=None):
        """settled가 False인 문서를 True로 바꾼 쪽만 랭킹을 반영한다(두 번 반영되지 않음)."""
        from ..logic import battle as rules
        now = time.time() if now is None else now
        m = self.battle(bid)
        if not m or m["settled"] or rules.phase(m, now) not in ("done", "cancelled"):
            return
        ex = m["exercise"]
        change = rules.rating_change(m, self.rating(m["creator"], ex)["rating"],
                                     self.rating(m["opponent"], ex)["rating"], now)
        res = self.db_.battles.update_one({"_id": bid, "settled": False}, {"$set": {
            "settled": True, "creator_delta": change[0] if change else None,
            "opponent_delta": change[1] if change else None}})
        if not res.modified_count:
            return
        from ..logic import league
        for who in (m["creator"], m["opponent"]):
            if self.db_.accounts.find_one({"_id": who}, {"_id": 1}):
                self.league_award(who, f"battle:{bid}", league.battle_xp(m, who, now), now)
        if not change:
            return
        winner = rules.outcome(m, now)["winner"]
        for who, d in zip((m["creator"], m["opponent"]), change):
            if not self.db_.accounts.find_one({"_id": who}, {"_id": 1}):
                continue
            w, l, dr = rules.tally(winner, who)
            self.db_.ratings.update_one({"owner": who, "exercise": ex},
                                        {"$inc": {"delta": d, "wins": w, "losses": l, "draws": dr}}, upsert=True)

    # ── 주간 리그 (규칙: homefit/logic/league.py) ───────────────
    def league_award(self, owner, key, xp, now=None, cap=None):
        """XP를 준다. 같은 key는 한 번만(cap이 있으면 key마다 cap까지 더함). 이번 주 리그 방에 없으면 넣는다."""
        from ..logic import league
        now = time.time() if now is None else now
        xp = int(xp)
        if xp <= 0:
            return 0
        week = league.week_key(now)
        try:
            gain = min(xp, cap) if cap else xp
            self.db_.league_xp.insert_one({"owner": owner, "key": key, "week": week, "xp": gain, "at": _utc(now)})
        except DuplicateKeyError:
            doc = self.db_.league_xp.find_one({"owner": owner, "key": key})
            if not cap or doc["xp"] >= cap:
                return 0
            gain = min(cap - doc["xp"], xp)
            # 조건부 갱신: 그 사이 다른 요청이 더했으면 이번 것은 버린다(cap을 넘지 않게)
            if not self.db_.league_xp.update_one({"_id": doc["_id"], "xp": doc["xp"]},
                                                 {"$inc": {"xp": gain}, "$set": {"at": _utc(now)}}).modified_count:
                return 0
        if not self.db_.league_members.find_one({"week": week, "owner": owner}, {"_id": 1}):
            tier = self._league_tier(owner, week)["new_tier"]
            counts = {}
            for m in self.db_.league_members.find({"week": week, "tier": tier}, {"grp": 1}):
                counts[m["grp"]] = counts.get(m["grp"], 0) + 1
            open_ = [g for g, n in counts.items() if n < league.GROUP_SIZE]
            if open_:
                grp = max(open_)
            else:
                top = self.db_.league_members.find_one({"week": week}, {"grp": 1}, sort=[("grp", DESCENDING)])
                grp = (top["grp"] if top else 0) + 1
            try:
                self.db_.league_members.insert_one({"week": week, "owner": owner, "tier": tier, "grp": grp})
            except DuplicateKeyError:
                pass
        return gain

    def _league_group(self, week, grp):
        members = list(self.db_.league_members.find({"week": week, "grp": grp}))
        names = self._names({m["owner"] for m in members})
        xp = {}
        for d in self.db_.league_xp.find({"week": week, "owner": {"$in": [m["owner"] for m in members]}}):
            total, last = xp.get(d["owner"], (0, None))
            at = _ts(d["at"])
            xp[d["owner"]] = (total + d["xp"], at if last is None else max(last, at))
        return [{"owner": m["owner"], "username": names.get(m["owner"]), "xp": xp.get(m["owner"], (0, None))[0],
                 "last": xp.get(m["owner"], (0, None))[1]} for m in members if m["owner"] in names]

    def _league_tier(self, owner, week):
        from ..logic import league
        last = self.db_.league_members.find_one({"owner": owner, "week": {"$lt": week}}, sort=[("week", DESCENDING)])
        if not last:
            return {"week": None, "rank": None, "n": 0, "tier": 0, "new_tier": 0, "move": 0}
        res = league.settle(self._league_group(last["week"], last["grp"]), owner, last["tier"])
        res = res or {"rank": None, "n": 0, "tier": last["tier"], "new_tier": last["tier"], "move": 0}
        return dict(res, week=last["week"])

    def league(self, owner, now=None):
        from ..logic import league
        now = time.time() if now is None else now
        week = league.week_key(now)
        last = self._league_tier(owner, week)
        me = self.db_.league_members.find_one({"week": week, "owner": owner})
        rows = self._league_group(week, me["grp"]) if me else []
        mine = next((r for r in rows if r["owner"] == owner), None)
        return {"week": week, "tier": me["tier"] if me else last["new_tier"], "joined": bool(me),
                "xp": mine["xp"] if mine else 0, "rows": rows, "last": last}

    @staticmethod
    def _rating_row(doc) -> dict:
        from ..logic.battle import START_RATING
        return {"rating": START_RATING + int(doc["delta"]), "wins": int(doc["wins"]),
                "losses": int(doc["losses"]), "draws": int(doc["draws"])}

    def _rating_rows(self):
        docs = list(self.db_.ratings.find())
        names = self._names({d["owner"] for d in docs})
        return [dict(self._rating_row(d), owner=d["owner"], username=names[d["owner"]], exercise=d["exercise"])
                for d in docs if d["owner"] in names]

    def rating(self, owner, exercise=None):
        """SQLite와 같은 모양. exercise가 있으면 그 종목 점수, None이면 종합 점수.
        종목 점수는 START_RATING + delta로 저장한다($inc 한 번으로 갱신하려고)."""
        from ..logic import battle as rules
        if exercise is None:
            return rules.standing(rules.overall_board(self._rating_rows()), owner)
        doc = self.db_.ratings.find_one({"owner": owner, "exercise": exercise})
        d = self._rating_row(doc) if doc else {"rating": rules.START_RATING, "wins": 0, "losses": 0, "draws": 0}
        d["games"] = d["wins"] + d["losses"] + d["draws"]
        d["rank"] = self.db_.ratings.count_documents(
            {"exercise": exercise, "delta": {"$gt": int(doc["delta"])}}) + 1 if doc else None
        return d

    def leaderboard(self, limit=20, exercise=None):
        from ..logic import battle as rules
        if exercise is None:
            return rules.overall_board(self._rating_rows())[:limit]
        docs = list(self.db_.ratings.find({"exercise": exercise})
                    .sort([("delta", DESCENDING), ("wins", DESCENDING), ("owner", ASCENDING)]).limit(limit))
        names = self._names([d["owner"] for d in docs])
        return [dict(owner=d["owner"], username=names[d["owner"]], **self._rating_row(d))
                for d in docs if d["owner"] in names]


class MongoProfileRepo:
    def __init__(self, store, owner):
        self.store, self.owner = store, owner

    def get(self):
        doc = self.store.db_.profiles.find_one({"_id": self.owner})
        return self.store.open(doc["payload"]) if doc else None

    def save(self, user):
        self.store.db_.profiles.replace_one({"_id": self.owner}, {"_id": self.owner, "payload": self.store.seal(user)},
                                            upsert=True)


class MongoWorkoutRepo:
    def __init__(self, store, owner):
        self.store, self.owner = store, owner

    def all(self):
        return self.store.records_of(self.owner)

    def get(self, record_id):
        doc = self.store.db_.workouts.find_one({"owner": self.owner, "rid": record_id})
        return self.store.open(doc["payload"]) if doc else None

    def append(self, record):
        record = {"id": uuid.uuid4().hex, **record}
        try:
            self.store.db_.workouts.insert_one({"owner": self.owner, "rid": record["id"], "seq": time.time_ns(),
                                                "payload": self.store.seal(record)})
        except DuplicateKeyError:
            pass
        return self.get(record["id"])

    def update(self, record_id, **fields):
        doc = self.store.db_.workouts.find_one({"owner": self.owner, "rid": record_id})
        if doc:
            r = self.store.open(doc["payload"])
            fields.pop("id", None)
            r.update(fields)
            self.store.db_.workouts.update_one({"_id": doc["_id"]}, {"$set": {"payload": self.store.seal(r)}})
