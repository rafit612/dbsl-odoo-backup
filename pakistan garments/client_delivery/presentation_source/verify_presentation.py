from pathlib import Path
import json,re
import pymupdf as fitz
from PIL import Image,ImageOps,ImageDraw
from pptx import Presentation
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
slides=json.loads((ROOT/'presentation_source/slides.json').read_text())
report={};prs=Presentation(ROOT/'Garments_Detailed_Reference.pptx')
report['pptx_slides']=len(prs.slides)
report['all_slides_have_notes']=all(s.notes_slide.notes_text_frame.text.strip() for s in prs.slides)
report['off_slide_shapes']=[]
for n,s in enumerate(prs.slides,1):
 for sh in s.shapes:
  if sh.left<0 or sh.top<0 or sh.left+sh.width>prs.slide_width+1000 or sh.top+sh.height>prs.slide_height+1000:report['off_slide_shapes'].append([n,sh.name])
pdf=fitz.open(ROOT/'Garments_Detailed_Reference.pdf')
report['audience_pdf_pages']=len(pdf)
report['pdf_empty_pages']=[i+1 for i,p in enumerate(pdf) if not p.get_text().strip()]
report['pdf_title_missing']=[]
for i,p in enumerate(pdf):
 norm=lambda s:re.sub(r'\W','',s).lower()
 title=slides[i]['title']
 if i==0:title='From a blank database to a finished order.'
 if norm(title) not in norm(p.get_text()):report['pdf_title_missing'].append(i+1)
report['pdf_text_outside_page']=[]
for i,p in enumerate(pdf):
 for b in p.get_text('blocks'):
  if b[0]<-1 or b[1]<-1 or b[2]>p.rect.width+1 or b[3]>p.rect.height+1:report['pdf_text_outside_page'].append(i+1)
script=fitz.open(ROOT/'Garments_Presenter_Script.pdf')
report['script_pdf_pages']=len(script)
script_text='\n'.join(p.get_text() for p in script)
report['script_all_scene_headings_present']=all(f'SLIDE {i:02d} / {len(slides):02d}' in script_text for i in range(1,len(slides)+1))
report['script_blank_pages']=[i+1 for i,p in enumerate(script) if len(p.get_text().strip())<100]
pre=ROOT/'presentation_source/preview'
selected=[0,1,4,11,14,23,28,31,38,43,47,57,62,90]
thumbs=[]
for i in selected:
 pix=pdf[i].get_pixmap(matrix=fitz.Matrix(1,1));img=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
 img.thumbnail((640,360));panel=Image.new('RGB',(660,392),'#dfe6e3');panel.paste(img,((660-img.width)//2,8));ImageDraw.Draw(panel).text((12,374),f'Slide {i+1}',fill='#142e3d');thumbs.append(panel)
contact=Image.new('RGB',(660*2,392*((len(thumbs)+1)//2)),'white')
for i,img in enumerate(thumbs):contact.paste(img,((i%2)*660,(i//2)*392))
contact.save(pre/'slide_contact_sheet.jpg')
for i in [14,63,82]:
 pdf[i].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(pre/f'slide_{i+1:02d}.png')
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto((ROOT/'Recording_Companion.html').as_uri());page.wait_for_selector('#title')
 assert page.locator('#title').inner_text()==slides[0]['title']
 page.locator('#next').click();assert page.locator('#title').inner_text()==slides[1]['title']
 page.keyboard.press('ArrowLeft');assert page.locator('#title').inner_text()==slides[0]['title']
 assert page.locator('#route option').count()==2
 page.select_option('#sceneSelect','12');assert 'Create attributes' in page.locator('#title').inner_text()
 assert 'FS Cotton' in page.locator('#actions').inner_text()
 page.select_option('#sceneSelect','48');assert page.locator('#title').inner_text()==slides[47]['title']
 page.locator('#larger').click();assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--speech').trim()")=='27px'
 page.locator('#scroll').click();page.wait_for_timeout(150);page.locator('#next').click();assert page.locator('#scroll').inner_text()=='Auto-scroll: off'
 page.select_option('#route','all');assert page.locator('#sceneSelect option').count()==len(slides)
 page.select_option('#sceneSelect','58');assert page.locator('#reference table').count()==1
 assert 'FS Buyer' in page.locator('#reference').inner_text()
 assert not any(s['kind']=='image' for s in slides)
 main_text=json.dumps(slides[:57],ensure_ascii=False)
 assert not any(x in main_text for x in ['GP/2026/0009','S00009','Tokyo Street','prepared unfinished','completed tour order','nine stage examples'])
 report['from_blank_manual_entry_and_no_seeded_records']='passed'
 page.select_option('#route','full');page.select_option('#sceneSelect','39')
 page.screenshot(path=str(pre/'recording_companion.png'),full_page=True)
 report['companion_desktop_no_horizontal_overflow']=page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 page.set_viewport_size({'width':390,'height':844})
 report['companion_mobile_no_horizontal_overflow']=page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 report['companion_javascript_errors']=errors
 report['companion_navigation_route_tables_font_scroll']='passed'
 browser.close()
(ROOT/'presentation_source/verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
assert len(pdf)==len(prs.slides)==len(slides)
assert not report['off_slide_shapes'] and not report['pdf_title_missing'] and not report['pdf_text_outside_page'] and not report['companion_javascript_errors']
