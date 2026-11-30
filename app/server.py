from __future__ import annotations
import io, os, secrets, sys
from pathlib import Path
import fitz
from flask import Flask, jsonify, request, send_file, send_from_directory
from .core import Workspace, GuardError
from .ranker import LocalRanker

BASE=Path(__file__).resolve().parent.parent

def create_app(root=None, testing=False):
    app=Flask(__name__,static_folder='static',static_url_path='/static')
    app.config['MAX_CONTENT_LENGTH']=16*1024*1024
    token=secrets.token_urlsafe(32)
    model_error=None
    try:ranker=LocalRanker(BASE/'models')
    except Exception as exc:ranker=None;model_error=type(exc).__name__
    store=Workspace(root or BASE/'workspace',ranker)
    app.config.update(STORE=store,TESTING=testing)
    @app.before_request
    def local_guard():
        host=request.host.split(':')[0]
        if host not in ('127.0.0.1','localhost','[::1]'):return jsonify(error='This prototype only accepts localhost requests.'),403
        if request.method not in ('GET','HEAD','OPTIONS') and not testing:
            if request.headers.get('X-PacketGuard-Token')!=token:return jsonify(error='Reload this local page before making changes.'),403
        if request.path.startswith('/api/') and request.method=='GET' and request.headers.get('Origin'):
            if request.headers['Origin']!=request.host_url.rstrip('/'):return jsonify(error='Cross-origin access refused.'),403
    @app.after_request
    def security(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Cache-Control']='no-store'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
        return response
    @app.errorhandler(GuardError)
    def guard_error(exc):return jsonify(error=str(exc)),exc.status
    @app.errorhandler(413)
    def too_large(exc):return jsonify(error='Upload exceeds the 15 MB PDF limit.'),413
    @app.errorhandler(400)
    def bad_request(exc):return jsonify(error='The request is incomplete or malformed.'),400
    @app.errorhandler(500)
    def internal_error(exc):return jsonify(error='The local operation failed. Reload to inspect the saved workspace; no success is assumed.'),500
    def body():
        value=request.get_json(silent=True)
        if not isinstance(value,dict):raise GuardError('A JSON object is required.')
        return value
    @app.get('/')
    def index():return send_from_directory(BASE/'app'/'static','index.html')
    @app.get('/api/state')
    def state():
        value=store.view();value['token']=token
        value['model_ready']=ranker is not None
        value['model_error']=model_error
        return jsonify(value)
    @app.post('/api/sources')
    def source_add():
        upload=request.files.get('file')
        if not upload:raise GuardError('Choose a PDF file.')
        return jsonify(store.add_source(upload.filename or 'source.pdf',upload.read()))
    @app.post('/api/sources/<sid>/replace')
    def source_replace(sid):
        upload=request.files.get('file')
        if not upload:raise GuardError('Choose the replacement PDF.')
        store.replace_source(sid,upload.read());return jsonify(ok=True)
    @app.post('/api/sources/<sid>/classify')
    def source_classify(sid):
        data=body();store.update_source(sid,data.get('kind'),data.get('excluded',False),data.get('reason',''));return jsonify(ok=True)
    @app.get('/api/sources/<sid>/pages/<int:page>.png')
    def page_image(sid,page):
        source=store.source(store.load(),sid)
        if not 1<=page<=len(source['pages']):raise GuardError('Page not found.',404)
        if not store.file(sid).exists():raise GuardError('Source file is missing.',404)
        with fitz.open(store.file(sid)) as doc:
            image=doc[page-1].get_pixmap(matrix=fitz.Matrix(1.6,1.6),alpha=False).tobytes('png')
        return send_file(io.BytesIO(image),mimetype='image/png')
    @app.get('/api/clips/<cid>.png')
    def clip_image(cid):
        state=store.load();clip=store.clip(state,cid)
        if not store.file(clip['source_id']).exists():raise GuardError('Source missing.',404)
        with fitz.open(store.file(clip['source_id'])) as doc:
            if clip['page']>len(doc):raise GuardError('Crop page no longer exists. Recreate it.',409)
            image=doc[clip['page']-1].get_pixmap(matrix=fitz.Matrix(1.8,1.8),clip=fitz.Rect(clip['rect']),alpha=False).tobytes('png')
        return send_file(io.BytesIO(image),mimetype='image/png')
    @app.post('/api/units')
    def units():store.set_units(body().get('units'));return jsonify(ok=True)
    @app.post('/api/clips')
    def clips():
        d=body();return jsonify(store.add_clip(d.get('source_id'),d.get('page'),d.get('rect')))
    @app.post('/api/clips/<cid>/rank')
    def rank(cid):return jsonify(store.rank_clip(cid))
    @app.post('/api/clips/<cid>/review')
    def review(cid):
        d=body();store.review_clip(cid,d.get('unit',''),d.get('complete',False),d.get('continuation','unresolved'),d.get('note',''),d.get('excluded',False),d.get('reason',''));return jsonify(ok=True)
    @app.post('/api/approve')
    def approve():store.approve(body().get('fingerprint'));return jsonify(ok=True)
    @app.post('/api/release')
    def release():
        d=body();return jsonify(store.release(d.get('fingerprint'),bool(d.get('simulate_failure',False))))
    @app.post('/api/undo')
    def undo():return jsonify(current=store.undo())
    @app.get('/api/releases/<rid>/<name>')
    def artifact(rid,name):
        state=store.load()
        if rid not in [r['id'] for r in state['releases']] or name not in ('packet.pdf','manifest.json'):raise GuardError('Release artifact not found.',404)
        path=store.root/'releases'/rid/name
        if not path.exists():raise GuardError('Artifact is missing. No download is available.',404)
        return send_file(path,as_attachment=True,download_name=rid+'-'+name)
    @app.get('/api/fixtures/<name>')
    def fixture(name):
        if name not in ('digital-paper.pdf','assignment.pdf','changed-paper.pdf','blank-scan.pdf'):raise GuardError('Fixture not found.',404)
        return send_from_directory(BASE/'fixtures',name,as_attachment=True)
    return app

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='PacketGuard, localhost-only review and release prototype.')
    parser.add_argument('--workspace',default=str(BASE/'workspace'))
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    create_app(args.workspace).run(host='127.0.0.1',port=args.port,debug=False,threaded=True)
