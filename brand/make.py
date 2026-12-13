"""Build the mbyt brand set: SVG (text converted to paths) + PNG via rsvg-convert."""
import os, subprocess
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

BLUE, INK, CREAM, MINT, TEAL, GREY = "#2456C8", "#12324A", "#F6F1E4", "#99D5CC", "#1E9E8A", "#6d6a60"
ADF = "/usr/share/fonts/truetype/adf/"
FONTS = {
    "bold": TTFont(ADF + "GilliusADFNo2-Bold.otf"),
    "reg": TTFont(ADF + "GilliusADFNo2-Regular.otf"),
    "mono": TTFont("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
}
OUT = "out"
os.makedirs(OUT, exist_ok=True)


def text_path(txt, font, size, x, y, fill, anchor="start", tracking=0.0):
    """Return (svg <path>, width) with the text as paths."""
    f = FONTS[font]
    gs, cmap = f.getGlyphSet(), f.getBestCmap()
    upm = f["head"].unitsPerEm
    s = size / upm
    names = [cmap.get(ord(c), "space") for c in txt]
    adv = [gs[n].width * s + tracking * size for n in names]
    width = sum(adv) - (tracking * size if names else 0)
    if anchor == "middle":
        x -= width / 2
    elif anchor == "end":
        x -= width
    pen = SVGPathPen(gs)
    cx = x
    for n, a in zip(names, adv):
        gs[n].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        cx += a
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>', width


def mark(x, y, size, line):
    """The mark (idea 1) in a size×size square with origin x,y."""
    u = size / 160
    def r(a, b, w, h, c):
        return f'<rect x="{x+a*u:.2f}" y="{y+b*u:.2f}" width="{w*u:.2f}" height="{h*u:.2f}" rx="{2*u:.2f}" fill="{c}"/>'
    sw = max(6 * u, 1.2)
    dash = f"{16*u:.2f} {10*u:.2f}" if size >= 48 else f"{max(16*u,2.2):.2f} {max(10*u,1.4):.2f}"
    return (r(46, 24, 30, 112, BLUE) + r(84, 96, 30, 40, MINT) +
            f'<line x1="{x+20*u:.2f}" y1="{y+70*u:.2f}" x2="{x+140*u:.2f}" y2="{y+70*u:.2f}" '
            f'stroke="{line}" stroke-width="{sw:.2f}" stroke-dasharray="{dash}"/>')


def svg(w, h, body, bg=None, rx=0):
    b = f'<rect width="{w}" height="{h}" rx="{rx}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{b}{body}</svg>\n'


def save(name, content, png_w=None):
    p = f"{OUT}/{name}.svg"
    open(p, "w").write(content)
    if png_w:
        subprocess.run(["rsvg-convert", "-w", str(png_w), p, "-o", f"{OUT}/{name}.png"], check=True)


# 1. mark
save("mbyt-mark-light", svg(160, 160, mark(0, 0, 160, INK)), 512)
save("mbyt-mark-dark", svg(160, 160, mark(0, 0, 160, CREAM)), 512)
# 2. avatar / app icon (solid background, rounded corners)
save("mbyt-avatar-cream", svg(512, 512, mark(56, 56, 400, INK), CREAM, 96), 512)
save("mbyt-avatar-ink", svg(512, 512, mark(56, 56, 400, CREAM), INK, 96), 512)
save("mbyt-avatar-cream-square", svg(512, 512, mark(56, 56, 400, INK), CREAM), 512)  # for GitHub (it crops the circle itself)
# 3. favicon
save("favicon", svg(32, 32, mark(1, 1, 30, INK), CREAM, 6), 32)
subprocess.run(["rsvg-convert", "-w", "180", f"{OUT}/favicon.svg", "-o", f"{OUT}/apple-touch-icon.png"], check=True)


# 4. horizontal logo: mark + mbyt + subtitle
def lockup(fg, line, sub):
    m = mark(0, 0, 160, line)
    t, tw = text_path("mbyt", "bold", 112, 178, 112, fg)
    st, sw = text_path("MEASURE BEFORE YOU TRAIN", "bold", 17, 182, 146, sub, tracking=0.16)
    return m + t + st, 178 + max(tw, sw + 4) + 8


body, w = lockup(INK, INK, GREY)
save("mbyt-logo-light", svg(round(w), 160, body), 1200)
body, w = lockup(CREAM, CREAM, MINT)
save("mbyt-logo-dark", svg(round(w), 160, body), 1200)
body, w = lockup(INK, INK, GREY)
save("mbyt-logo-light-onbg", svg(round(w) + 80, 240, f'<g transform="translate(40,40)">{body}</g>', CREAM), 1200)
body, w = lockup(CREAM, CREAM, MINT)
save("mbyt-logo-dark-onbg", svg(round(w) + 80, 240, f'<g transform="translate(40,40)">{body}</g>', INK), 1200)

# 5. GitHub social preview 1280×640
W, H = 1280, 640
p = [mark(96, 96, 200, CREAM)]
p.append(text_path("Measure Before You Train", "bold", 76, 96, 400, CREAM)[0])
p.append(text_path("Does your agent beat a baseline that never reads the input?", "reg", 34, 96, 462, MINT)[0])
p.append(text_path("Protocol + CLI · no-input baselines · grouped bootstrap intervals · judge checks", "reg", 25, 96, 512, "#c9d4dc")[0])
p.append(f'<rect x="96" y="560" width="1088" height="2" fill="{BLUE}"/>')
p.append(text_path("github.com/federicolucca/measure-before-you-train", "mono", 22, 96, 600, CREAM)[0])
p.append(text_path("mbyt", "bold", 30, 1184, 600, MINT, anchor="end")[0])
save("github-social-preview", svg(W, H, "".join(p), INK), 1280)

# 6. result card 1200×630 (template with placeholders; mbyt report fills the bracketed texts)
W, H = 1200, 630
q = [f'<rect width="{W}" height="{H}" fill="{CREAM}"/>', f'<rect width="{W}" height="14" fill="{BLUE}"/>']
q.append(mark(64, 56, 64, INK))
q.append(text_path("mbyt", "bold", 40, 140, 104, INK)[0])
q.append(text_path("RESULT CARD", "bold", 16, 1136, 96, GREY, anchor="end", tracking=0.16)[0])
q.append(text_path("[run name / dataset]", "reg", 30, 64, 178, INK)[0])
# decision pill
q.append(f'<rect x="64" y="206" width="330" height="64" rx="32" fill="{INK}"/>')
q.append(text_path("[SHOWN / NOT SHOWN]", "bold", 24, 229, 247, CREAM, anchor="middle", tracking=0.06)[0])
# bars: model vs baseline, with interval
bx, by, bw = 64, 330, 700
q.append(text_path("AGENT", "bold", 16, bx, by - 10, GREY, tracking=0.14)[0])
q.append(f'<rect x="{bx}" y="{by}" width="{bw*0.60:.0f}" height="44" rx="3" fill="{BLUE}"/>')
q.append(f'<line x1="{bx+bw*0.55:.0f}" y1="{by+22}" x2="{bx+bw*0.65:.0f}" y2="{by+22}" stroke="{INK}" stroke-width="4"/>')
q.append(text_path("[xx.x%]  [lo – hi]", "bold", 26, bx + bw + 20, by + 32, INK)[0])
by2 = by + 110
q.append(text_path("NO-INPUT BASELINE", "bold", 16, bx, by2 - 10, GREY, tracking=0.14)[0])
q.append(f'<rect x="{bx}" y="{by2}" width="{bw*0.52:.0f}" height="44" rx="3" fill="{MINT}"/>')
q.append(text_path("[xx.x%]", "bold", 26, bx + bw + 20, by2 + 32, INK)[0])
q.append(f'<line x1="{bx+bw*0.52:.0f}" y1="{by-30}" x2="{bx+bw*0.52:.0f}" y2="{by2+64}" stroke="{INK}" stroke-width="3" stroke-dasharray="10 7"/>')
q.append(f'<rect x="64" y="548" width="1072" height="1.5" fill="#b9b3a3"/>')
q.append(text_path("[costly errors: n]   ·   [judge agreement: x]   ·   [date]", "reg", 22, 64, 590, GREY)[0])
q.append(text_path("measure-before-you-train", "mono", 18, 1136, 590, BLUE, anchor="end")[0])
save("result-card-template", svg(W, H, "".join(q)), 1200)
print("ok")
