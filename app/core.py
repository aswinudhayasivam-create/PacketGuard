from __future__ import annotations
import hashlib, json, os, shutil, tempfile, threading, uuid
from datetime import datetime, timezone
from pathlib import Path
import fitz

class GuardError(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()
def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
def stamp():
    return datetime.now(timezone.utc).isoformat()
def atomic_json(path, value):
    temp = path.with_suffix('.tmp')
    with open(temp, 'wb') as stream:
        stream.write(canonical(value)); stream.flush(); os.fsync(stream.fileno())
    os.replace(temp, path)

class Workspace:
    def __init__(self, root, ranker=None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ('sources', 'releases'):
            (self.root / name).mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.ranker = ranker
        self.path = self.root / 'state.json'
        if not self.path.exists():
            atomic_json(self.path, {'schema': 1, 'revision': 0, 'units': [], 'sources': [], 'clips': [], 'approval': None, 'releases': [], 'current': None, 'audit': []})
    def load(self):
        return json.loads(self.path.read_text())
    def save(self, state, action, detail):
        state['revision'] += 1
        state['audit'].append({'at': stamp(), 'action': action, 'detail': detail})
        atomic_json(self.path, state)
    def source(self, state, sid):
        for source in state['sources']:
            if source['id'] == sid: return source
        raise GuardError('Source not found.', 404)
    def clip(self, state, cid):
        for clip in state['clips']:
            if clip['id'] == cid: return clip
        raise GuardError('Clip not found.', 404)
    def file(self, sid):
        if not sid or any(c not in 'abcdef0123456789' for c in sid): raise GuardError('Invalid source identifier.')
        return self.root / 'sources' / (sid + '.pdf')
    def validate_pdf(self, data):
        if len(data) > 15 * 1024 * 1024: raise GuardError('PDF exceeds the 15 MB limit.')
        try:
            doc = fitz.open(stream=data, filetype='pdf')
            if doc.is_encrypted: raise GuardError('Encrypted PDFs are not supported. Use an unlocked permitted copy.')
            if not 1 <= len(doc) <= 40: raise GuardError('Use a PDF with 1 to 40 pages.')
            sizes = [[round(p.rect.width, 2), round(p.rect.height, 2)] for p in doc]
            doc.close(); return sizes
        except GuardError: raise
        except Exception: raise GuardError('This file could not be opened as a PDF.')
    def add_source(self, name, data):
        sizes = self.validate_pdf(data)
        with self.lock:
            state = self.load()
            if len(state['sources']) >= 12: raise GuardError('This prototype supports up to 12 sources per workspace.')
            sid = uuid.uuid4().hex
            self.file(sid).write_bytes(data)
            source = {'id': sid, 'name': Path(name).name[:120], 'hash': digest(data), 'pages': sizes, 'kind': 'unknown', 'excluded': False, 'exclusion_reason': ''}
            state['sources'].append(source); state['approval'] = None
            self.save(state, 'source_imported', {'source': sid, 'name': source['name'], 'pages': len(sizes)})
            return source
    def replace_source(self, sid, data):
        sizes = self.validate_pdf(data)
        with self.lock:
            state = self.load(); source = self.source(state, sid)
            temp = self.file(sid).with_suffix('.incoming'); temp.write_bytes(data); os.replace(temp, self.file(sid))
            source['hash'] = digest(data); source['pages'] = sizes
            for clip in state['clips']:
                if clip['source_id'] == sid: clip['reviewed'] = False
            state['approval'] = None
            self.save(state, 'source_replaced', {'source': sid, 'review_invalidated': True})
    def update_source(self, sid, kind, excluded=False, reason=''):
        if kind not in ('unknown', 'question-paper', 'assignment'): raise GuardError('Choose a source type.')
        reason = str(reason).strip()[:500]
        if excluded and not reason: raise GuardError('Explain why this source is excluded.')
        with self.lock:
            state = self.load(); source = self.source(state, sid)
            source.update(kind=kind, excluded=bool(excluded), exclusion_reason=reason if excluded else '')
            state['approval'] = None
            self.save(state, 'source_classified', {'source': sid, 'kind': kind, 'excluded': bool(excluded)})
    def set_units(self, units):
        if not isinstance(units, list) or not 2 <= len(units) <= 10: raise GuardError('Provide 2 to 10 distinct syllabus units for meaningful ranking.')
        cleaned=[]
        for u in units:
            if not isinstance(u, dict): raise GuardError('Invalid syllabus unit.')
            name=str(u.get('name','')).strip()[:120]; text=str(u.get('text','')).strip()[:1500]
            if not name or not text: raise GuardError('Each unit needs a name and topic description.')
            cleaned.append({'name':name, 'text':text})
        if len({u['name'] for u in cleaned})!=len(cleaned):raise GuardError('Unit names must be distinct.')
        with self.lock:
            state=self.load(); state['units']=cleaned; state['approval']=None
            for c in state['clips']: c['reviewed']=False; c['ranking']=None
            self.save(state,'syllabus_saved',{'units':[u['name'] for u in cleaned]})
    def add_clip(self, sid, page, rect):
        try: page=int(page); rect=[float(x) for x in rect]
        except (ValueError,TypeError): raise GuardError('Enter a page number and four numeric crop coordinates.')
        with self.lock:
            state=self.load(); source=self.source(state,sid)
            if not 1<=page<=len(source['pages']): raise GuardError('Page is outside this source.')
            if len(rect)!=4 or not all(__import__('math').isfinite(x) for x in rect):raise GuardError('Invalid crop coordinates.')
            w,h=source['pages'][page-1]; x0,y0,x1,y1=rect
            if not(0<=x0<x1<=w and 0<=y0<y1<=h and x1-x0>=20 and y1-y0>=15):raise GuardError('Crop must be inside the page and at least 20 by 15 PDF points.')
            if len(state['clips'])>=60:raise GuardError('This prototype supports up to 60 clips.')
            path=self.file(sid)
            if not path.exists() or digest(path.read_bytes())!=source['hash']:raise GuardError('Source bytes changed or are missing. Replace the source and review it again.')
            with fitz.open(path) as doc:text=doc[page-1].get_textbox(fitz.Rect(rect))[:6000]
            clip={'id':uuid.uuid4().hex,'source_id':sid,'source_hash':source['hash'],'page':page,'rect':rect,'text':text,'ranking':None,'unit':'','reviewed':False,'complete':False,'continuation':'unresolved','note':'','excluded':False,'exclusion_reason':''}
            state['clips'].append(clip);state['approval']=None
            self.save(state,'clip_added',{'clip':clip['id'],'source':sid,'page':page})
            return clip
    def rank_clip(self,cid):
        with self.lock:
            state=self.load();clip=self.clip(state,cid)
            if not state['units']:raise GuardError('Add the syllabus before ranking.')
            if not clip['text'].strip():raise GuardError('No digital text in this crop. This prototype has no OCR. Use a digital PDF or review it manually without a model suggestion.')
            if not self.ranker:raise GuardError('Local embedding model is unavailable. No model result was produced.',503)
            ranking=self.ranker(clip['text'],state['units'])
            clip['ranking']=ranking;clip['reviewed']=False;state['approval']=None
            self.save(state,'model_ranked',{'clip':cid,'decision':ranking['decision'],'model':ranking['model']})
            return ranking
    def review_clip(self,cid,unit,complete,continuation,note='',excluded=False,reason=''):
        if continuation not in ('unresolved','none','included'):raise GuardError('Check continuation status.')
        with self.lock:
            state=self.load();clip=self.clip(state,cid);source=self.source(state,clip['source_id'])
            if not excluded and unit not in [u['name'] for u in state['units']]:raise GuardError('Choose a syllabus unit.')
            if excluded and not str(reason).strip():raise GuardError('Explain the clip exclusion.')
            if not excluded and (not complete or continuation=='unresolved'):raise GuardError('Review symbols, diagrams and every question part before marking complete.')
            if continuation=='included' and not str(note).strip():raise GuardError('Record the clip/page holding the continuation. This is a human assertion, not an automatic cross-page check.')
            path=self.file(source['id'])
            if not path.exists() or digest(path.read_bytes())!=source['hash']:raise GuardError('Source changed outside the app. Replace it and review again.')
            clip.update(unit=unit,complete=bool(complete),continuation=continuation,note=str(note)[:1000],excluded=bool(excluded),exclusion_reason=str(reason)[:500] if excluded else '',reviewed=not excluded,source_hash=source['hash'])
            state['approval']=None
            self.save(state,'human_reviewed',{'clip':cid,'unit':unit,'excluded':bool(excluded)})
    def fingerprint(self,state):
        return digest(canonical({'units':state['units'],'sources':state['sources'],'clips':state['clips']}))
    def blockers(self,state):
        result=[]; active=[]
        for source in state['sources']:
            if source['excluded']:continue
            if source['kind']!='question-paper':result.append({'code':'SOURCE_TYPE','source':source['id'],'message':source['name']+': confirm question-paper type or explicitly exclude it.'})
            path=self.file(source['id'])
            if not path.exists() or digest(path.read_bytes())!=source['hash']:result.append({'code':'SOURCE_CHANGED','source':source['id'],'message':source['name']+': bytes are missing or changed. Replace and re-review.'})
        for clip in state['clips']:
            source=self.source(state,clip['source_id'])
            if source['excluded'] or clip['excluded']:continue
            active.append(clip)
            if not clip['reviewed'] or not clip['complete'] or clip['continuation']=='unresolved':result.append({'code':'CLIP_REVIEW','clip':clip['id'],'message':source['name']+' p.'+str(clip['page'])+': crop needs completeness and unit review.'})
            if clip['source_hash']!=source['hash']:result.append({'code':'STALE_CLIP','clip':clip['id'],'message':'This crop was made from another source version. Recreate or re-review it.'})
            if clip['unit'] not in [u['name'] for u in state['units']]:result.append({'code':'UNIT_MISSING','clip':clip['id'],'message':'Confirm a current syllabus unit.'})
        if not active:result.append({'code':'EMPTY','message':'At least one reviewed, included question clip is required.'})
        return result,active
    def view(self):
        with self.lock:
            state=self.load();blocks,_=self.blockers(state)
            state['blockers']=blocks;state['fingerprint']=self.fingerprint(state)
            state['approval_current']=bool(state['approval'] and state['approval']['fingerprint']==state['fingerprint'])
            return state
    def approve(self,fingerprint):
        with self.lock:
            state=self.load(); blocks,_=self.blockers(state)
            if fingerprint!=self.fingerprint(state):raise GuardError('Workspace changed. Review the current release summary first.',409)
            if blocks:raise GuardError('Release approval blocked: '+blocks[0]['message'],409)
            state['approval']={'fingerprint':fingerprint,'at':stamp()}
            self.save(state,'release_approved',{'fingerprint':fingerprint})
    def release(self,fingerprint,simulate_failure=False):
        with self.lock:
            state=self.load(); blocks,clips=self.blockers(state)
            if blocks:raise GuardError('Release blocked: '+blocks[0]['message'],409)
            if fingerprint!=self.fingerprint(state) or not state['approval'] or state['approval']['fingerprint']!=fingerprint:raise GuardError('Approval is missing or stale. Review and approve this exact workspace.',409)
            for old in state['releases']:
                if not simulate_failure and old['fingerprint']==fingerprint and (self.root/'releases'/old['id']/'packet.pdf').exists():return {'release':old,'idempotent':True}
            rid='v'+str(len(state['releases'])+1).zfill(3)+'-'+fingerprint[:8]
            temp=Path(tempfile.mkdtemp(prefix='.release-',dir=self.root/'releases'))
            try:
                packet=fitz.open(); index=[]
                for i,clip in enumerate(clips):
                    source=self.source(state,clip['source_id']);r=fitz.Rect(clip['rect'])
                    page=packet.new_page(width=595,height=max(260, min(842,r.height+135)))
                    page.insert_text((36,30),'PacketGuard | Question '+str(i+1),fontsize=13)
                    page.insert_text((36,50),(clip['unit']+' | '+source['name']+' | p.'+str(clip['page']))[:95],fontsize=9)
                    box=fitz.Rect(36,75,559,page.rect.height-48)
                    with fitz.open(self.file(source['id'])) as original:page.show_pdf_page(box,original,clip['page']-1,clip=r,keep_proportion=True)
                    page.insert_text((36,page.rect.height-26),'Source clip, not generated text. Human reviewed. Version '+rid,fontsize=8)
                    index.append({'question':i+1,**clip,'source_name':source['name']})
                packet.save(temp/'packet.pdf');packet.close()
                manifest={'schema':1,'version':rid,'created_at':stamp(),'fingerprint':fingerprint,'approval':state['approval'],'sources':state['sources'],'questions':index,'exclusions':[{'source':s['name'],'reason':s['exclusion_reason']} for s in state['sources'] if s['excluded']]+[{'clip':c['id'],'reason':c['exclusion_reason']} for c in state['clips'] if c['excluded']],'limits':['Completeness is confirmed by a person, not proven by the model.','Undo changes current version only; exported copies cannot be recalled.','This PDF preserves chosen source clips, not OCR text.']}
                (temp/'manifest.json').write_bytes(canonical(manifest))
                if simulate_failure:raise OSError('Simulated write failure before commit (demo only)')
                os.replace(temp,self.root/'releases'/rid)
                release={'id':rid,'at':manifest['created_at'],'fingerprint':fingerprint,'questions':len(clips)}
                state['releases'].append(release);state['current']=rid
                self.save(state,'packet_released',{'version':rid,'questions':len(clips)})
                return {'release':release,'idempotent':False}
            except Exception as exc:
                shutil.rmtree(temp,ignore_errors=True)
                # Prior pointer and release files are left intact. A commit may leave an orphan
                # directory if state.json itself fails; it is never declared current.
                if isinstance(exc,GuardError):raise
                raise GuardError('Export failed before it became current. Previous packet preserved. '+str(exc),503)
    def undo(self):
        with self.lock:
            state=self.load()
            if not state['current']:raise GuardError('There is no current version to undo.')
            ids=[r['id'] for r in state['releases']];pos=ids.index(state['current']);previous=ids[pos-1] if pos else None
            old=state['current'];state['current']=previous
            self.save(state,'current_version_restored',{'from':old,'to':previous,'copies_recalled':False})
            return previous
