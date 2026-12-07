"""Local multi-user authentication and privacy controls."""
import hmac, secrets, json
from flask import (Blueprint, current_app, session, g, request, redirect, url_for,
                   render_template, flash, abort, Response)
from ..storage.accounts import AccountStore

bp = Blueprint('account', __name__)

def store(): return current_app.extensions['homefit_accounts']
def legacy_tests(): return current_app.testing and current_app.config.get('LEGACY_TEST_MODE',False)
def csrf_token():
    if '_csrf' not in session: session['_csrf']=secrets.token_urlsafe(32)
    return session['_csrf']

def register(app):
    app.extensions['homefit_accounts']=AccountStore(app.config['DATA_DIR'])
    app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax')
    app.jinja_env.globals['csrf_token']=csrf_token
    app.register_blueprint(bp)
    @app.before_request
    def authenticate_request():
        g.account=None
        if legacy_tests(): return
        uid=session.get('account_id')
        if uid is not None:
            g.account=store().session_account(uid,session.get("login_token"))
            if not g.account: session.clear()
        if request.method not in ('GET','HEAD','OPTIONS'):
            expected=session.get('_csrf',''); given=request.form.get('_csrf','')
            if not expected or not hmac.compare_digest(expected.encode(),given.encode()): abort(400)
        if request.endpoint is None or request.endpoint=='static': return
        if request.endpoint in ('account.login','account.signup'): return
        if not g.account: return redirect(url_for('account.login'))
        if request.endpoint in ('admin.videos','admin.upload') and not g.account['admin']: abort(403)
    @app.context_processor
    def identity(): return {'account':g.get('account')}
    @app.after_request
    def privacy_headers(response):
        if request.endpoint!='static':
            response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['X-Frame-Options']='DENY'
        return response

def sign_in(uid):
    session.clear(); session['account_id']=uid; session['login_token']=store().new_session(uid); csrf_token()
    return redirect(url_for('home.index'))

@bp.route('/login',methods=['GET','POST'])
def login():
    if g.get('account'): return redirect(url_for('home.index'))
    if request.method=='POST':
        uid=store().authenticate(request.form.get('username',''),request.form.get('password',''))
        if uid is not None: return sign_in(uid)
        flash('아이디 또는 비밀번호를 확인해 주세요. 여러 번 실패했다면 잠시 후 다시 시도하세요.','error')
    return render_template('account_auth.html',signup=False)

@bp.route('/signup',methods=['GET','POST'])
def signup():
    if g.get('account'): return redirect(url_for('home.index'))
    if request.method=='POST':
        pw=request.form.get('password','')
        if pw!=request.form.get('confirm',''):
            flash('비밀번호 확인이 일치하지 않아요.','error')
        else:
            try:
                uid=store().register(request.form.get('username',''),pw,
                    allow_admin=request.remote_addr in ('127.0.0.1','::1'))
            except ValueError as e: flash(str(e),'error')
            else: return sign_in(uid)
    return render_template('account_auth.html',signup=True)

@bp.post('/logout')
def logout():
    store().end_session(g.account['id'],session.get('login_token'))
    session.clear(); return redirect(url_for('account.login'))

@bp.get('/account')
def settings():
    return render_template('account_settings.html')

@bp.get('/account/export')
def export():
    uid=g.account['id']; s=store()
    with s.db() as c:
        c.execute('BEGIN')
        p=c.execute('SELECT payload FROM profiles WHERE owner=?',(uid,)).fetchone()
        owned,spent,equipped=s.inventory(c,uid)
        payload={'username':g.account['username'],'profile':s.open(p['payload']) if p else None,
                 'records':s.records(c,uid),'owned':sorted(owned),'spent':spent,'equipped':equipped}
    return Response(json.dumps(payload,ensure_ascii=False,indent=2),mimetype='application/json',headers={'Content-Disposition':'attachment; filename=homefit-my-data.json'})

@bp.post('/account/delete')
def delete():
    uid=g.account['id']
    if request.form.get('confirm')!='DELETE' or not store().verify(uid,request.form.get('password','')):
        flash('비밀번호와 DELETE 확인 문구를 다시 확인해 주세요.','error')
        return redirect(url_for('account.settings'))
    store().delete(uid); session.clear()
    flash('계정과 이 계정의 DB 기록을 삭제했어요. 별도 백업과 내보낸 파일은 직접 삭제해 주세요.','ok')
    return redirect(url_for('account.login'))
