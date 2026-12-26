import re, base64, io
from PIL import Image, ImageDraw, ImageFont
src = open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))),'public','index.html')).read()
FAMS = [('farmer','Farmer'), ('miner','Miner'), ('knight','Knight'),
        ('general','General'), ('igris','Igris, the Blood Knight'),
        ('tank','Tank'), ('boar','Boar')]
POSES = [('f','idle, facing you'), ('fa','attacking, facing you'),
         ('b','idle, facing away'), ('ba','attacking, facing away')]
def grab(key):
    m = re.search(r"%s:\s*'data:image/png;base64,([A-Za-z0-9+/=]+)'" % key, src)
    return Image.open(io.BytesIO(base64.b64decode(m.group(1)))).convert('RGBA') if m else None

# 1. the plain sheet: every frame at its true size, nothing added
SW, SH = 44, 36
raw = Image.new('RGBA', (SW*len(POSES), SH*len(FAMS)), (0,0,0,0))
got = 0
for r, (fam, _) in enumerate(FAMS):
    for c, (pose, _) in enumerate(POSES):
        im = grab(f'{fam}_{pose}')
        if im: raw.alpha_composite(im, (c*SW, r*SH)); got += 1
raw.save('art/conquest-sprites-raw.png')

# 2. the readable one, labelled
S, PADX, PADY, LEFT, TOP = 6, 16, 14, 210, 44
W = LEFT + len(POSES)*(SW*S + PADX) + PADX
H = TOP + len(FAMS)*(SH*S + PADY) + PADY
out = Image.new('RGBA', (W, H), (26, 29, 25, 255))
d = ImageDraw.Draw(out)
def font(sz):
    for p in ('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        try: return ImageFont.truetype(p, sz)
        except Exception: pass
    return ImageFont.load_default()
F, Fs = font(15), font(12)
for c, (_, label) in enumerate(POSES):
    d.text((LEFT + c*(SW*S+PADX), TOP-24), label, font=Fs, fill=(150,146,134,255))
for r, (fam, name) in enumerate(FAMS):
    y = TOP + r*(SH*S+PADY)
    d.text((PADX, y + SH*S//2 - 16), name, font=F, fill=(222,214,196,255))
    d.text((PADX, y + SH*S//2 + 4), f'{SW}x{SH}', font=Fs, fill=(107,103,95,255))
    for c, (pose, _) in enumerate(POSES):
        im = grab(f'{fam}_{pose}')
        x = LEFT + c*(SW*S+PADX)
        d.rectangle([x-1, y-1, x+SW*S, y+SH*S], outline=(52,58,46,255))
        if im: out.alpha_composite(im.resize((SW*S, SH*S), Image.NEAREST), (x, y))
        else:  d.text((x+SW*S//2-18, y+SH*S//2-7), 'none', font=Fs, fill=(80,76,70,255))
out.save('art/conquest-sprites.png')
print(f"  {got} frames, {len(FAMS)} characters x {len(POSES)} poses")
print(f"  conquest-sprites.png      {out.size[0]}x{out.size[1]}  labelled")
print(f"  conquest-sprites-raw.png  {raw.size[0]}x{raw.size[1]}  true size, transparent")
