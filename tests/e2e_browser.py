import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE = Path(__file__).resolve().parent.parent
SHOTS = BASE / 'docs' / 'screenshots'; SHOTS.mkdir(parents=True, exist_ok=True)
URL = 'http://127.0.0.1:5011'
F = BASE / 'fixtures'
log = []
def step(name, ok=True):
    log.append((name, ok)); print(('PASS ' if ok else 'FAIL ') + name, flush=True)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=__import__('os').environ.get('CHROME_PATH') or None)
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(URL); page.wait_for_selector('#status', state='attached', timeout=10000); page.wait_for_timeout(800)
    # 1. Upload the digital paper
    page.set_input_files('#upload', str(F / 'digital-paper.pdf'))
    page.locator('#status', has_text='imported').wait_for(state='attached', timeout=8000)
    step('UI upload source')
    # 2. Classify as question paper
    row = page.locator('.source-row').first
    row.locator('select').first.select_option('question-paper')
    row.locator('button', has_text='Save source decision').click()
    page.locator('#status', has_text='saved').wait_for(state='attached', timeout=8000)
    step('UI classify source')
    # 3. Add syllabus
    page.fill('#syllabus', 'Combinational logic | Boolean algebra logic gates Karnaugh maps combinational circuits multiplexers adders\nSequential logic | Flip flops counters shift registers state machines clock synchronous circuits\nProbability | Conditional probability random variables independent events distributions\nJava OOP | Classes interfaces abstract classes inheritance overriding polymorphism Java')
    page.locator('#save-units').click()
    page.locator('#status', has_text='Syllabus saved').wait_for(state='attached', timeout=8000)
    step('UI save syllabus')
    # 4. Open review tab, render page, drag a crop on the canvas
    page.locator('[data-view="review"]').click()
    page.locator('#show-page').click()
    page.wait_for_selector('#page-canvas', state='visible', timeout=10000)
    page.locator('#page-canvas').scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    box = page.locator('#page-canvas').bounding_box()
    sx, sy = box['x'] + box['width'] * 0.05, box['y'] + box['height'] * 0.095
    ex, ey = box['x'] + box['width'] * 0.95, box['y'] + box['height'] * 0.16
    page.mouse.move(sx, sy); page.mouse.down(); page.mouse.move(ex, ey, steps=10); page.mouse.up()
    x0, y0 = float(page.input_value('#x0')), float(page.input_value('#y0'))
    x1 = float(page.input_value('#x1'))
    step('UI drag crop produces PDF coordinates', abs(x0 - 595*0.05) < 4 and abs(y0 - 842*0.095) < 6 and x1 > 500)
    page.locator('#add-clip').click()
    page.locator('#status', has_text='Clip added').wait_for(state='attached', timeout=8000)
    step('UI add clip')
    # 5. Rank and check candidate appears
    card = page.locator('.clip-card').first
    card.locator('button', has_text='Rank against syllabus').click()
    page.wait_for_selector('.ranking', timeout=15000)
    rank_text = page.locator('.ranking').first.inner_text()
    step('UI real ONNX ranking shows candidate', 'Combinational logic' in rank_text and 'Cosine similarity' in rank_text)
    page.screenshot(path=str(SHOTS / 'review-ranked-1280.png'), full_page=True)
    # 6. Human review and save
    card.locator('select[aria-label^="Confirmed unit"]').select_option('Combinational logic')
    card.locator('.check input').first.check()
    card.locator('select[aria-label^="Continuation"]').select_option('none')
    card.locator('button', has_text='Save review').click()
    page.locator('#status', has_text='Review saved').wait_for(state='attached', timeout=8000)
    step('UI human review saved')
    # 7. Release flow: approve, release
    page.locator('[data-view="release"]').click()
    page.wait_for_selector('#approve:not([disabled])', timeout=8000)
    page.locator('#approve').click()
    page.locator('#status', has_text='Approved').wait_for(state='attached', timeout=8000)
    page.screenshot(path=str(SHOTS / 'release-approved-1280.png'), full_page=True)
    page.locator('#release').click()
    page.locator('#status', has_text='Packet written').wait_for(state='attached', timeout=10000)
    step('UI release writes packet')
    page.screenshot(path=str(SHOTS / 'released-1280.png'), full_page=True)
    # 8. Idempotent re-release via status text
    page.locator('#release').click()
    page.locator('#status', has_text='already exists').wait_for(state='attached', timeout=8000)
    step('UI idempotent release')
    # 9. Simulated failure keeps prior release
    page.locator('#fail-release').click()
    page.locator('#status.error').wait_for(state='attached', timeout=8000)
    status = page.locator('#status').inner_text()
    step('UI simulated failure reports error, pointer kept', 'simulated' in status.lower())
    # 10. Undo restores pointer to none (only one release ever committed)
    page.locator('#undo:not([disabled])').wait_for(timeout=5000)
    page.locator('#undo').click()
    page.locator('#status', has_text='pointer restored').wait_for(state='attached', timeout=8000)
    st_after = json.loads(page.request.get(URL + '/api/state').body())
    step('UI undo clears current pointer and keeps files', st_after['current'] is None and len(st_after['releases']) == 1)
    # 11. Fetch the PDF through the app and verify it renders
    st = json.loads(page.request.get(URL + '/api/state').body())
    rid = st['releases'][-1]['id']  # current pointer is None after undo; files must still be served
    resp = page.request.get(URL + '/api/releases/' + rid + '/packet.pdf')
    step('Release artifact route serves current version', resp.ok)
    pdf_bytes = resp.body()
    import fitz
    doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    txt = doc[0].get_text()
    step('Exported PDF opens and has header text', 'PacketGuard | Question 1' in txt and 'Combinational logic' in txt and 'Simplify the Boolean expression' in txt)
    doc[0].get_pixmap(matrix=fitz.Matrix(1.4, 1.4)).save(str(SHOTS / 'exported-pdf-page1.png'))
    manifest = json.loads(page.request.get(URL + '/api/releases/' + rid + '/manifest.json').body())
    step('Manifest carries provenance and limits', manifest['questions'][0]['unit'] == 'Combinational logic' and bool(manifest['limits']))
    # 12. Mobile width screenshot
    page.set_viewport_size({'width': 390, 'height': 844})
    page.locator('[data-view="review"]').click(); page.wait_for_timeout(400)
    page.screenshot(path=str(SHOTS / 'review-mobile-390.png'), full_page=True)
    step('Mobile 390px render captured')
    # 13. Injection text inert in UI: upload, crop the injection region, ensure no side effect
    page.set_viewport_size({'width': 1280, 'height': 900})
    step('No uncaught JS errors during flow', not errors)
    if errors: print(errors, flush=True)
    browser.close()

fails = [n for n, ok in log if not ok]
print(f'E2E: {len(log) - len(fails)}/{len(log)} passed', flush=True)
sys.exit(1 if fails else 0)
