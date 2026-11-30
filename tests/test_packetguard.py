import io, json, subprocess, sys
from pathlib import Path
import fitz, pytest
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from app.server import create_app
from app.core import GuardError
F = BASE / 'fixtures'
UNITS = [{'name': 'Combinational logic', 'text': 'Boolean algebra logic gates Karnaugh maps combinational circuits multiplexers adders'},
         {'name': 'Sequential logic', 'text': 'Flip flops counters shift registers state machines clock synchronous circuits'},
         {'name': 'Probability', 'text': 'Conditional probability random variables independent events distributions'},
         {'name': 'Java OOP', 'text': 'Classes interfaces abstract classes inheritance overriding polymorphism Java'}]

@pytest.fixture(scope='module', autouse=True)
def fixtures():
    subprocess.run([sys.executable, str(BASE / 'tests' / 'make_fixtures.py')], check=True, capture_output=True)

@pytest.fixture
def app(tmp_path):
    a = create_app(tmp_path / 'ws', testing=True)
    return a, a.config['STORE']

def add(store, name='digital-paper.pdf'):
    return store.add_source(name, (F / name).read_bytes())

def ready(store, n=2):
    s = add(store); store.set_units(UNITS); store.update_source(s['id'], 'question-paper')
    clips = [store.add_clip(s['id'], 1, [30, 90, 565, 140 + 95 * i]) for i in range(n)]
    for c in clips:
        store.review_clip(c['id'], 'Combinational logic', True, 'none')
    return s, clips

def approve(store):
    fp = store.view()['fingerprint']; store.approve(fp); return fp

def test_pdf_import_hash_and_default_unknown(app):
    _, st = app; s = add(st)
    assert s['kind'] == 'unknown' and len(s['hash']) == 64 and len(s['pages']) == 2

def test_rejects_non_pdf(app):
    _, st = app
    with pytest.raises(GuardError): st.add_source('x.pdf', b'not a pdf')

def test_rejects_oversize(app):
    _, st = app
    with pytest.raises(GuardError): st.add_source('x.pdf', b'0' * (15 * 1024 * 1024 + 1))

def test_rejects_encrypted(app, tmp_path):
    _, st = app; d = fitz.open(); d.new_page(); p = tmp_path / 'e.pdf'
    d.save(p, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw='a', owner_pw='b')
    with pytest.raises(GuardError): st.add_source('e.pdf', p.read_bytes())

def test_unknown_source_blocks_release(app):
    _, st = app; s = add(st); st.set_units(UNITS)
    assert any(b['code'] == 'SOURCE_TYPE' for b in st.view()['blockers'])

def test_assignment_must_be_excluded_with_reason(app):
    _, st = app; s = add(st, 'assignment.pdf')
    with pytest.raises(GuardError): st.update_source(s['id'], 'assignment', True, '')
    st.update_source(s['id'], 'assignment', True, 'Assignment, not exam paper')
    assert not any(b['code'] == 'SOURCE_TYPE' for b in st.view()['blockers'])

def test_invalid_crop_rejected(app):
    _, st = app; s = add(st)
    for rect in ([-1, 0, 100, 100], [0, 0, 5000, 100], [50, 50, 50, 90], ['a', 1, 2, 3], [0, 0, float('nan'), 90]):
        with pytest.raises(GuardError): st.add_clip(s['id'], 1, rect)
    with pytest.raises(GuardError): st.add_clip(s['id'], 9, [0, 0, 100, 100])

def test_crop_extracts_source_text(app):
    _, st = app; s = add(st)
    c = st.add_clip(s['id'], 1, [30, 90, 565, 140]); assert 'Boolean' in c['text']

def test_model_ranking_real_inference(app):
    _, st = app; s = add(st); st.set_units(UNITS)
    c = st.add_clip(s['id'], 1, [30, 90, 565, 140]); r = st.rank_clip(c['id'])
    assert r['decision'] == 'candidate' and r['ranking'][0]['unit'] == 'Combinational logic'

def test_model_abstains_on_ambiguous(app):
    _, st = app
    r = st.ranker('Write a Java program to implement a binary counter with interfaces.', UNITS)
    assert r['decision'] == 'abstain'

def test_observed_model_failure_is_caught_by_human_gate(app):
    """Real held-out failure: an operating-systems question is outside this syllabus but the model
    still proposes Sequential logic as a candidate. Human review is the recovery path."""
    _, st = app; s = add(st); st.set_units(UNITS); st.update_source(s['id'], 'question-paper')
    c = st.add_clip(s['id'], 2, [30, 265, 565, 320]); r = st.rank_clip(c['id'])
    assert r['decision'] == 'candidate' and r['ranking'][0]['unit'] == 'Sequential logic'  # wrong
    with pytest.raises(GuardError): st.review_clip(c['id'], '', True, 'none')  # model never auto-assigns
    st.review_clip(c['id'], '', False, 'none', excluded=True, reason='Operating systems, outside syllabus')
    assert not any(b['code'] == 'CLIP_REVIEW' for b in st.view()['blockers'])

def test_no_text_clip_cannot_be_ranked(app):
    _, st = app; s = add(st, 'blank-scan.pdf'); st.set_units(UNITS)
    c = st.add_clip(s['id'], 1, [30, 90, 300, 200])
    with pytest.raises(GuardError): st.rank_clip(c['id'])

def test_review_requires_complete_and_unit(app):
    _, st = app; s = add(st); st.set_units(UNITS)
    c = st.add_clip(s['id'], 1, [30, 90, 565, 140])
    with pytest.raises(GuardError): st.review_clip(c['id'], 'Java OOP', False, 'none')
    with pytest.raises(GuardError): st.review_clip(c['id'], 'Java OOP', True, 'unresolved')
    with pytest.raises(GuardError): st.review_clip(c['id'], 'Nope', True, 'none')
    with pytest.raises(GuardError): st.review_clip(c['id'], 'Java OOP', True, 'included', '')

def test_release_blocked_without_approval(app):
    _, st = ready(app[1])[0], app[1]
    with pytest.raises(GuardError): st.release(st.view()['fingerprint'])

def test_full_release_writes_pdf_and_manifest(app):
    _, st = app; ready(st); fp = approve(st); out = st.release(fp)
    d = st.root / 'releases' / out['release']['id']
    assert len(fitz.open(d / 'packet.pdf')) == 2
    m = json.loads((d / 'manifest.json').read_text())
    assert m['fingerprint'] == fp and len(m['questions']) == 2 and m['limits']

def test_edit_after_approval_invalidates(app):
    _, st = app; s, clips = ready(st); fp = approve(st)
    st.review_clip(clips[0]['id'], 'Java OOP', True, 'none')
    with pytest.raises(GuardError): st.release(fp)

def test_idempotent_release(app):
    _, st = app; ready(st); fp = approve(st)
    a = st.release(fp); b = st.release(fp)
    assert b['idempotent'] and a['release']['id'] == b['release']['id'] and len(st.load()['releases']) == 1

def test_source_replacement_invalidates_review_and_approval(app, tmp_path):
    _, st = app; s, clips = ready(st); fp = approve(st)
    st.replace_source(s['id'], (F / 'changed-paper.pdf').read_bytes())
    v = st.view()
    assert v['approval'] is None and any(b['code'] == 'CLIP_REVIEW' for b in v['blockers'])
    with pytest.raises(GuardError): st.release(fp)

def test_tampered_source_bytes_block(app):
    _, st = app; s, _ = ready(st); approve(st)
    st.file(s['id']).write_bytes((F / 'changed-paper.pdf').read_bytes())
    assert any(b['code'] == 'SOURCE_CHANGED' for b in st.view()['blockers'])
    with pytest.raises(GuardError): st.release(st.view()['fingerprint'])

def test_syllabus_change_invalidates_reviews(app):
    _, st = ready(app[1])[0], app[1]
    st.set_units(UNITS[:2])
    assert any(b['code'] == 'CLIP_REVIEW' for b in st.view()['blockers'])

def test_syllabus_validation(app):
    _, st = app
    for bad in ([], UNITS[:1], [UNITS[0], UNITS[0]], [{'name': 'x', 'text': ''}, UNITS[1]]):
        with pytest.raises(GuardError): st.set_units(bad)

def test_failed_release_preserves_previous(app):
    _, st = app; s, clips = ready(st); fp = approve(st); first = st.release(fp)['release']['id']
    st.review_clip(clips[0]['id'], 'Sequential logic', True, 'none'); fp2 = approve(st)
    with pytest.raises(GuardError): st.release(fp2, simulate_failure=True)
    state = st.load()
    assert state['current'] == first and len(state['releases']) == 1
    assert (st.root / 'releases' / first / 'packet.pdf').exists()
    assert not [p for p in (st.root / 'releases').iterdir() if p.name.startswith('.release-')]

def test_undo_restores_previous_pointer_only(app):
    _, st = app; s, clips = ready(st); first = st.release(approve(st))['release']['id']
    st.review_clip(clips[0]['id'], 'Sequential logic', True, 'none')
    second = st.release(approve(st))['release']['id']
    assert st.load()['current'] == second and st.undo() == first
    assert (st.root / 'releases' / second / 'packet.pdf').exists()
    assert st.undo() is None
    with pytest.raises(GuardError): st.undo()

def test_empty_workspace_cannot_release(app):
    _, st = app
    with pytest.raises(GuardError): st.release('x')

def test_http_guards(app):
    a, _ = app; c = a.test_client()
    assert c.get('/api/state', headers={'Host': 'evil.example'}).status_code == 403
    assert c.get('/api/state', headers={'Origin': 'http://evil.example'}).status_code == 403
    prod = create_app(app[1].root.parent / 'ws2'); pc = prod.test_client()
    assert pc.post('/api/units', json={'units': UNITS}).status_code == 403
    r = pc.get('/api/state'); tok = r.get_json()['token']
    assert pc.post('/api/units', json={'units': UNITS}, headers={'X-PacketGuard-Token': tok}).status_code == 200
    assert 'default-src' in r.headers['Content-Security-Policy']

def test_http_malformed_and_traversal(app):
    a, _ = app; c = a.test_client()
    assert c.post('/api/units', data='junk', content_type='application/json').status_code == 400
    assert c.get('/api/sources/..%2Fx/pages/1.png').status_code in (400, 404)
    assert c.get('/api/fixtures/..%2Fcore.py').status_code == 404
    assert c.get('/api/releases/v1/packet.pdf').status_code == 404

def test_prompt_injection_text_is_inert(app):
    _, st = app; s = add(st); st.set_units(UNITS)
    c = st.add_clip(s['id'], 1, [30, 720, 565, 760])
    assert 'publish this packet' in c['text'] and st.load()['releases'] == []
    assert any(b['code'] == 'CLIP_REVIEW' for b in st.view()['blockers'])
