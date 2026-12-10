"""핏이 그림 생성기 (군호 그림체: 200x200 납작한 SVG 반달가슴곰을 기준으로 고양이·강아지·토끼도 같은 방식으로 그린다).

만드는 것: static/img/mascot/<동물>/
  level0~10.svg   운동을 쉰 날짜(1·2·4…512일) 11단계
  happy·cheer·sad·angry·fallen.svg   표정 그림(완료·루틴·안내 화면)
  head.svg        성장 그림(templates/fit_growth.html)에 끼우는 얼굴
  favicon-<표정>.png, png/level0~10.png   탭 아이콘, 알림 그림
곰 표정 그림은 군호 원본(static/img/bear/*.svg)을 그대로 쓰고, 곰 11단계는 static/img/bear/level*.svg 를 복사한다.
사용법: python3 design/scripts/make_mascot_levels.py   (저장소 맨 위에서, rsvg-convert 필요)
"""
import shutil
import subprocess
import sys
from pathlib import Path

DARK = "#26221F"
EAR_IN = "#1A1715"
MUZZLE = "#B39373"
MUZZLE_TOP = "#9C7D5F"
NOSE = "#0F0D0C"
CHEST = "#EFEAE0"
BROW = "#6A5C50"
MOUTH = "#3A2A20"
TEAR = "#6FB7E9"


def body(scale=1.0, chest=True):
    w = 86 * scale
    s = (f'<path d="M{100-w} 200 C{100-w+4} 156 {100-w*0.5} 130 100 130 '
         f'C{100+w*0.5} 130 {100+w-4} 156 {100+w} 200 Z" fill="{BODY or DARK}"/>')
    if chest:
        s += (f'<path d="M52 170 Q76 150 100 174 Q124 150 148 170 Q124 164 100 190 '
              f'Q76 164 52 170 Z" fill="{CHEST}"/>')
    return s


def bear_head(ear_drop=0):
    return f'''
  <g transform="translate(0 {ear_drop})"><circle cx="50" cy="50" r="20" fill="{DARK}"/><circle cx="51" cy="52" r="10" fill="{EAR_IN}"/></g>
  <g transform="translate(0 {ear_drop})"><circle cx="150" cy="50" r="20" fill="{DARK}"/><circle cx="149" cy="52" r="10" fill="{EAR_IN}"/></g>
  <path d="M40 98 L27 107 L40 109 L31 120 L47 117 Z" fill="{DARK}"/>
  <path d="M160 98 L173 107 L160 109 L169 120 L153 117 Z" fill="{DARK}"/>
  <path d="M100 30 C142 30 166 58 164 96 C162 126 138 146 100 148 C62 146 38 126 36 96 C34 58 58 30 100 30 Z" fill="{DARK}"/>
  <ellipse cx="100" cy="58" rx="34" ry="14" fill="#38322D" opacity="0.7"/>
  <path d="M100 84 C118 84 130 98 130 114 C130 132 116 144 100 144 C84 144 70 132 70 114 C70 98 82 84 100 84 Z" fill="{MUZZLE}"/>
  <path d="M90 86 C94 80 106 80 110 86 L108 100 L92 100 Z" fill="{MUZZLE_TOP}"/>
  <path d="M86 104 C86 95 114 95 114 104 C114 112 106 118 100 118 C94 118 86 112 86 104 Z" fill="{NOSE}"/>
  <ellipse cx="94" cy="101" rx="4" ry="2" fill="#FFFFFF" opacity="0.35"/>
  <path d="M100 118 L100 124" stroke="{MOUTH}" stroke-width="2.5" stroke-linecap="round"/>'''


def head_base(ear_drop=0):
    return HEAD(ear_drop)


def eyes(kind):
    if kind == "open":
        return '''
  <circle cx="76" cy="86" r="7" fill="#3B3530"/><circle cx="124" cy="86" r="7" fill="#3B3530"/>
  <circle cx="76" cy="86" r="4.5" fill="#0F0D0C"/><circle cx="124" cy="86" r="4.5" fill="#0F0D0C"/>
  <circle cx="77.6" cy="84.4" r="1.5" fill="#FFF"/><circle cx="125.6" cy="84.4" r="1.5" fill="#FFF"/>'''
    if kind == "look_side":
        return '''
  <circle cx="76" cy="86" r="7" fill="#3B3530"/><circle cx="124" cy="86" r="7" fill="#3B3530"/>
  <circle cx="80" cy="84" r="4.5" fill="#0F0D0C"/><circle cx="128" cy="84" r="4.5" fill="#0F0D0C"/>
  <circle cx="81.4" cy="82.6" r="1.5" fill="#FFF"/><circle cx="129.4" cy="82.6" r="1.5" fill="#FFF"/>'''
    if kind == "happy_closed":
        return f'''
  <path d="M68 89 Q76 79 84 89" fill="none" stroke="{EYE_LINE}" stroke-width="3.5" stroke-linecap="round"/>
  <path d="M116 89 Q124 79 132 89" fill="none" stroke="{EYE_LINE}" stroke-width="3.5" stroke-linecap="round"/>'''
    if kind == "wet":  # big glossy eyes about to cry
        return '''
  <circle cx="76" cy="87" r="8" fill="#3B3530"/><circle cx="124" cy="87" r="8" fill="#3B3530"/>
  <circle cx="76" cy="88" r="5.5" fill="#0F0D0C"/><circle cx="124" cy="88" r="5.5" fill="#0F0D0C"/>
  <circle cx="78" cy="85.5" r="2.2" fill="#FFF"/><circle cx="126" cy="85.5" r="2.2" fill="#FFF"/>
  <circle cx="74" cy="90.5" r="1" fill="#FFF"/><circle cx="122" cy="90.5" r="1" fill="#FFF"/>
  <path d="M69 93 Q76 96 83 93" fill="none" stroke="#9BD0F2" stroke-width="2" stroke-linecap="round"/>
  <path d="M117 93 Q124 96 131 93" fill="none" stroke="#9BD0F2" stroke-width="2" stroke-linecap="round"/>'''
    if kind == "angry":
        return '''
  <circle cx="76" cy="88" r="6.5" fill="#3B3530"/><circle cx="124" cy="88" r="6.5" fill="#3B3530"/>
  <circle cx="77" cy="89" r="4" fill="#0F0D0C"/><circle cx="123" cy="89" r="4" fill="#0F0D0C"/>'''
    if kind == "squeeze":  # > <  crying hard
        return f'''
  <path d="M68 81 L82 87 L68 92" fill="none" stroke="{EYE_LINE}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M132 81 L118 87 L132 92" fill="none" stroke="{EYE_LINE}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'''
    if kind == "sleepy":
        return f'''
  <path d="M68 88 Q76 93 84 88" fill="none" stroke="{EYE_LINE}" stroke-width="3" stroke-linecap="round"/>
  <path d="M116 88 Q124 93 132 88" fill="none" stroke="{EYE_LINE}" stroke-width="3" stroke-linecap="round"/>'''
    if kind == "dull":
        return '''
  <circle cx="76" cy="88" r="3.5" fill="#0F0D0C" stroke="#57504A" stroke-width="2"/>
  <circle cx="124" cy="88" r="3.5" fill="#0F0D0C" stroke="#57504A" stroke-width="2"/>'''
    raise ValueError(kind)


def brows(kind):
    if kind == "sad":
        return f'''
  <path d="M66 76 L84 70" stroke="{BROW}" stroke-width="3.5" stroke-linecap="round"/>
  <path d="M134 76 L116 70" stroke="{BROW}" stroke-width="3.5" stroke-linecap="round"/>'''
    if kind == "very_sad":
        return f'''
  <path d="M65 79 Q74 70 85 67" fill="none" stroke="{BROW}" stroke-width="4" stroke-linecap="round"/>
  <path d="M135 79 Q126 70 115 67" fill="none" stroke="{BROW}" stroke-width="4" stroke-linecap="round"/>'''
    if kind == "angry":
        return '''
  <path d="M64 72 L86 81" stroke="#C0392B" stroke-width="5" stroke-linecap="round"/>
  <path d="M136 72 L114 81" stroke="#C0392B" stroke-width="5" stroke-linecap="round"/>'''
    if kind == "raised":
        return f'''
  <path d="M67 74 Q76 68 85 73" fill="none" stroke="{BROW}" stroke-width="3" stroke-linecap="round"/>
  <path d="M115 71 Q124 64 133 69" fill="none" stroke="{BROW}" stroke-width="3" stroke-linecap="round"/>'''
    return ""


def mouth(kind):
    if kind == "big_smile":
        return '''
  <path d="M84 123 C90 140 110 140 116 123 Z" fill="#3A1F1A"/>
  <ellipse cx="100" cy="132" rx="8" ry="3.6" fill="#C9706A"/>'''
    if kind == "small":
        return f'<path d="M93 130 Q100 133 107 130" fill="none" stroke="{MOUTH}" stroke-width="3" stroke-linecap="round"/>'
    if kind == "frown":
        return f'<path d="M88 134 Q100 125 112 134" fill="none" stroke="{MOUTH}" stroke-width="3" stroke-linecap="round"/>'
    if kind == "wobble":
        return f'<path d="M86 133 Q91 128 95 132 Q100 136 105 132 Q109 128 114 133" fill="none" stroke="{MOUTH}" stroke-width="3" stroke-linecap="round"/>'
    if kind == "growl":
        return '''
  <path d="M84 128 L116 128 L113 138 L87 138 Z" fill="#3A1F1A"/>
  <path d="M86 128 L90 133 L94 128 L98 133 L102 128 L106 133 L110 128 L114 133 L114 128 Z" fill="#FFF"/>'''
    if kind == "wail":
        return '''
  <path d="M88 136 C88 120 112 120 112 136 C112 141 88 141 88 136 Z" fill="#3A1F1A"/>
  <ellipse cx="100" cy="136" rx="7" ry="3" fill="#C9706A"/>'''
    if kind == "yawn":
        return '''
  <ellipse cx="100" cy="132" rx="6" ry="7" fill="#3A1F1A"/>'''
    if kind == "flat":
        return f'<path d="M91 132 L109 132" stroke="{MOUTH}" stroke-width="3" stroke-linecap="round"/>'
    raise ValueError(kind)


def front_bear(eye, brow, mth, tilt=0, dy=0, ear_drop=0, body_scale=1.0, extra_head=""):
    return (body(body_scale)
            + f'<g transform="rotate({tilt} 100 100) translate(0 {dy})">'
            + head_base(ear_drop) + eyes(eye) + brows(brow) + mouth(mth) + extra_head + "</g>")


def svg(label, content, defs="", bg=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 200 200" '
            f'role="img" aria-label="{label}"><defs>{defs}</defs>{bg}{content}</svg>\n')


GRAY = '<filter id="gray"><feColorMatrix type="saturate" values="0.15"/></filter>'
SPARK = lambda x, y, s=1: (f'<path transform="translate({x} {y}) scale({s})" d="M0 -9 L2.5 -2.5 L9 0 L2.5 2.5 L0 9 '
                           f'L-2.5 2.5 L-9 0 L-2.5 -2.5 Z" fill="#F5B83D"/>')


def level0():
    return svg(f"반짝이며 신난 {NAME}",
               front_bear("happy_closed", "", "big_smile", tilt=0, dy=0)
               + SPARK(22, 30) + SPARK(178, 26, 1.2) + SPARK(182, 120, .8) + SPARK(16, 118, .7))


def level1():
    bubble = ('<g><circle cx="170" cy="40" r="20" fill="#FFF" stroke="#D9D2C7" stroke-width="2"/>'
              '<circle cx="150" cy="66" r="5" fill="#FFF" stroke="#D9D2C7" stroke-width="2"/>'
              '<text x="170" y="49" font-size="26" font-weight="700" text-anchor="middle" '
              'font-family="sans-serif" fill="#1C7460">?</text></g>')
    return svg(f"두리번거리며 기다리는 {NAME}", front_bear("look_side", "raised", "small", tilt=6) + bubble)


def level2():
    return svg(f"시무룩한 {NAME}", front_bear("open", "sad", "frown", tilt=-7, dy=4, ear_drop=8))


def level3():
    tear = f'<path d="M127 96 C127 96 121 106 121 110 C121 114 124 116 127 116 C130 116 133 114 133 110 C133 106 127 96 127 96 Z" fill="{TEAR}"/>'
    return svg(f"눈물이 맺힌 {NAME}", front_bear("wet", "very_sad", "wobble", tilt=-9, dy=6, ear_drop=12, extra_head=tear))


def level4():
    steam = ''.join(
        f'<path d="M{x} 44 q-6 -8 0 -14 q6 -6 0 -14" fill="none" stroke="#B9B2A8" stroke-width="4" stroke-linecap="round"/>'
        for x in (28, 172))
    mark = ('<g transform="translate(150 34)" stroke="#C0392B" stroke-width="4" stroke-linecap="round" fill="none">'
            '<path d="M-8 -3 Q-3 -3 -3 -8"/><path d="M3 -8 Q3 -3 8 -3"/><path d="M8 3 Q3 3 3 8"/><path d="M-3 8 Q-3 3 -8 3"/></g>')
    blush = '<ellipse cx="64" cy="104" rx="8" ry="4" fill="#C0392B" opacity=".35"/><ellipse cx="136" cy="104" rx="8" ry="4" fill="#C0392B" opacity=".35"/>'
    return svg(f"김이 날 만큼 화난 {NAME}", steam + front_bear("angry", "angry", "growl", extra_head=blush + mark))


def level5():
    streams = (f'<path d="M72 92 C70 110 66 130 60 150" fill="none" stroke="{TEAR}" stroke-width="7" stroke-linecap="round" opacity=".9"/>'
               f'<path d="M128 92 C130 110 134 130 140 150" fill="none" stroke="{TEAR}" stroke-width="7" stroke-linecap="round" opacity=".9"/>')
    puddle = f'<ellipse cx="100" cy="194" rx="92" ry="9" fill="{TEAR}" opacity=".55"/>'
    drops = ''.join(f'<circle cx="{x}" cy="{y}" r="4" fill="{TEAR}"/>' for x, y in ((40, 70), (162, 66), (30, 100), (172, 98)))
    return svg(f"엉엉 우는 {NAME}", front_bear("squeeze", "very_sad", "wail", tilt=0, dy=2, ear_drop=12, extra_head=streams) + drops + puddle)


def level6():
    zzz = ('<g font-family="sans-serif" font-weight="700" fill="#8C857C">'
           '<text x="146" y="58" font-size="16">z</text><text x="158" y="44" font-size="21">z</text>'
           '<text x="172" y="30" font-size="26">Z</text></g>')
    crumbs = ''.join(f'<circle cx="{x}" cy="{y}" r="2.5" fill="#D9A55B"/>' for x, y in ((70, 176), (118, 182), (132, 170), (86, 188)))
    return svg(f"축 늘어져 조는 {NAME}",
               front_bear("sleepy", "", "yawn", tilt=14, dy=18, ear_drop=14, body_scale=1.12) + crumbs + zzz)


def level7():
    web = ('<g stroke="#CFCAC3" stroke-width="1.5" fill="none">'
           '<path d="M0 0 L46 46"/><path d="M0 0 L58 18"/><path d="M0 0 L18 58"/>'
           '<path d="M14 4 Q12 12 4 14"/><path d="M28 9 Q22 22 9 28"/><path d="M42 13 Q32 32 13 42"/></g>')
    web2 = '<g transform="translate(200 0) scale(-1 1)">' + web + '</g>'
    dust = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#9A948C" opacity=".55"/>'
                   for x, y, r in ((70, 48, 3), (120, 40, 2.5), (98, 64, 2), (60, 160, 3), (140, 168, 2.5), (110, 150, 2), (84, 140, 2)))
    content = ('<g filter="url(#gray)">' + front_bear("dull", "sad", "flat", tilt=-4, dy=8, ear_drop=12) + '</g>'
               + dust + web + web2)
    return svg(f"먼지와 거미줄이 쌓인 {NAME}", content, defs=GRAY)


def level8():
    door = ('<rect x="146" y="70" width="50" height="130" fill="#5B4636"/>'
            '<rect x="150" y="74" width="42" height="126" fill="#2E2520"/>'
            '<path d="M150 74 L176 84 L176 200 L150 200 Z" fill="#8C6B52"/>'
            '<circle cx="171" cy="140" r="2.5" fill="#E8C35A"/>'
            '<rect x="150" y="56" width="42" height="13" rx="2" fill="#2E8B57"/>'
            '<text x="171" y="66" font-size="10" font-weight="700" text-anchor="middle" font-family="sans-serif" fill="#FFF">EXIT</text>')
    suitcase = ('<rect x="10" y="150" width="46" height="40" rx="6" fill="#C0392B"/>'
                '<rect x="24" y="141" width="18" height="11" rx="3" fill="none" stroke="#7E261C" stroke-width="4"/>'
                '<path d="M10 166 L56 166" stroke="#7E261C" stroke-width="3"/>'
                '<rect x="38" y="156" width="12" height="7" rx="1" fill="#F4E7C5"/>')
    bubble = ('<g><path d="M8 18 Q8 6 20 6 L118 6 Q130 6 130 18 L130 40 Q130 52 118 52 L64 52 L52 66 L54 52 L20 52 Q8 52 8 40 Z" '
              'fill="#FFF" stroke="#C0392B" stroke-width="3"/>'
              '<text x="69" y="37" font-size="19" font-weight="800" text-anchor="middle" font-family="sans-serif" fill="#C0392B">나 진짜 간다?</text></g>')
    tear = f'<path d="M128 96 C128 96 123 104 123 108 C123 111 125 113 128 113 C131 113 133 111 133 108 C133 104 128 96 128 96 Z" fill="{TEAR}"/>'
    bear = ('<g transform="translate(-10 30) scale(0.86)" filter="url(#gray)">'
            + front_bear("angry", "very_sad", "frown", tilt=-6, dy=0, ear_drop=8, extra_head=tear) + '</g>')
    return svg(f"캐리어를 들고 문 앞에서 떠나겠다고 하는 {NAME}", door + bear + suitcase + bubble,
               defs='<filter id="gray"><feColorMatrix type="saturate" values="0.4"/></filter>')


def back_bear(x, y, s):
    # small bear seen from behind, walking away with a backpack
    return f'''<g transform="translate({x} {y}) scale({s})" filter="url(#gray)">
  <ellipse cx="0" cy="58" rx="26" ry="5" fill="#000" opacity=".12"/>
  <path d="M-22 56 C-24 20 -14 4 0 4 C14 4 24 20 22 56 Z" fill="{DARK}"/>
  <rect x="-14" y="14" width="28" height="30" rx="7" fill="#8A5A2B"/>
  <rect x="-10" y="20" width="20" height="8" rx="3" fill="#6E4520"/>
  <circle cx="0" cy="-8" r="17" fill="{DARK}"/>
  {BACK_EARS}
  <path d="M-16 56 L-14 66" stroke="{DARK}" stroke-width="8" stroke-linecap="round"/>
  <path d="M12 56 L16 64" stroke="{DARK}" stroke-width="8" stroke-linecap="round"/>
</g>'''


def level9():
    road = '<path d="M60 200 L92 96 L108 96 L140 200 Z" fill="#E3DDD3"/><path d="M100 196 L100 104" stroke="#FFF" stroke-width="3" stroke-dasharray="10 9"/>'
    hills = '<path d="M0 110 Q50 84 100 100 Q150 84 200 110 L200 200 L0 200 Z" fill="#D7D2C9"/>'
    sun = '<circle cx="100" cy="98" r="40" fill="#E8C9A0" opacity=".5"/>'
    return svg(f"뒤돌아 떠나는 {NAME}", sun + hills + road + back_bear(100, 104, .9),
               defs='<filter id="gray"><feColorMatrix type="saturate" values="0.5"/></filter>')


def level10():
    floor = '<ellipse cx="100" cy="178" rx="80" ry="12" fill="#D7D2C9"/>'
    outline = ('<path d="M40 176 C44 140 70 122 100 122 C130 122 156 140 160 176" fill="none" stroke="#B8B1A7" '
               'stroke-width="3" stroke-dasharray="7 7"/>'
               '<circle cx="100" cy="88" r="40" fill="none" stroke="#B8B1A7" stroke-width="3" stroke-dasharray="7 7"/>'
               + OUTLINE_EARS)
    note = ('<g transform="translate(70 140) rotate(-6)">'
            '<rect x="-8" y="0" width="78" height="40" rx="3" fill="#FFFDF7" stroke="#CFC7BA" stroke-width="2"/>'
            '<text x="31" y="17" font-size="11" text-anchor="middle" font-family="sans-serif" fill="#57504A">기다리고 있어</text>'
            '<text x="31" y="32" font-size="11" text-anchor="middle" font-family="sans-serif" fill="#57504A">- 핏이</text></g>')
    paw = lambda x, y, r=0: (f'<g transform="translate({x} {y}) rotate({r})" fill="#A9A298">'
                             '<ellipse cx="0" cy="0" rx="5" ry="6"/><circle cx="-5" cy="-7" r="2"/>'
                             '<circle cx="0" cy="-9" r="2"/><circle cx="5" cy="-7" r="2"/></g>')
    paws = paw(150, 176, 70) + paw(166, 166, 70) + paw(180, 178, 70) + paw(194, 168, 70)
    return svg("쪽지와 발자국만 남은 빈자리", floor + outline + note + paws)



NAME = "곰"
BODY = None
EYE_LINE = CHEST
HEAD = bear_head
BACK_EARS = f'<circle cx="-13" cy="-21" r="7" fill="{DARK}"/><circle cx="13" cy="-21" r="7" fill="{DARK}"/>'
OUTLINE_EARS = ('<circle cx="66" cy="54" r="13" fill="none" stroke="#B8B1A7" stroke-width="3" stroke-dasharray="6 6"/>'
                '<circle cx="134" cy="54" r="13" fill="none" stroke="#B8B1A7" stroke-width="3" stroke-dasharray="6 6"/>')
DASH = 'fill="none" stroke="#B8B1A7" stroke-width="3" stroke-dasharray="6 6"'

HEAD_SHAPE = 'M100 30 C142 30 166 58 164 96 C162 126 138 146 100 148 C62 146 38 126 36 96 C34 58 58 30 100 30 Z'


def cat_head(ear_drop=0):
    r = ear_drop * 1.6   # 슬플수록 귀가 옆으로 눕는다
    def ear(sgn):
        return (f'<g transform="rotate({-sgn*r} {100-sgn*44} 52)">'
                f'<path d="M{100-sgn*60} 70 L{100-sgn*52} 14 L{100-sgn*18} 38 Z" fill="{DARK}"/>'
                f'<path d="M{100-sgn*52} 60 L{100-sgn*49} 26 L{100-sgn*28} 41 Z" fill="{EAR_IN}"/></g>')
    stripes = ''.join(f'<path d="M{x} 34 L{x+dx} 52" stroke="#6E6C78" stroke-width="5" stroke-linecap="round"/>'
                      for x, dx in ((88, 2), (100, 0), (112, -2)))
    whisk = ''.join(f'<path d="M{100+sg*20} {y} L{100+sg*58} {y+dy}" stroke="#4A4850" stroke-width="2" stroke-linecap="round"/>'
                    for sg in (-1, 1) for y, dy in ((114, -6), (120, 0)))
    return (ear(1) + ear(-1)
            + f'<path d="M40 104 L26 112 L41 114 L33 124 L48 120 Z" fill="{DARK}"/>'
            + f'<path d="M160 104 L174 112 L159 114 L167 124 L152 120 Z" fill="{DARK}"/>'
            + f'<path d="{HEAD_SHAPE}" fill="{DARK}"/>' + stripes
            + f'<path d="M100 100 C114 100 122 108 122 118 C122 132 112 140 100 140 C88 140 78 132 78 118 C78 108 86 100 100 100 Z" fill="{MUZZLE}"/>'
            + f'<path d="M93 104 L107 104 L100 112 Z" fill="{NOSE}" stroke="{NOSE}" stroke-width="3" stroke-linejoin="round"/>'
            + f'<path d="M100 112 L100 122" stroke="{MOUTH}" stroke-width="2.5" stroke-linecap="round"/>' + whisk)


def dog_head(ear_drop=0):
    def ear(sgn):
        return (f'<path transform="rotate({sgn*ear_drop*0.8} {100-sgn*50} 42)" '
                f'd="M{100-sgn*44} 38 C{100-sgn*70} 34 {100-sgn*78} 70 {100-sgn*72} 112 '
                f'C{100-sgn*68} 124 {100-sgn*52} 122 {100-sgn*50} 108 C{100-sgn*48} 84 {100-sgn*48} 60 {100-sgn*44} 38 Z" fill="{EAR_IN}"/>')
    return (f'<path d="{HEAD_SHAPE}" fill="{DARK}"/>' + ear(1) + ear(-1)
            + '<ellipse cx="100" cy="52" rx="26" ry="10" fill="#F0C27A" opacity="0.6"/>'
            + f'<path d="M100 90 C120 90 132 104 132 118 C132 134 118 144 100 144 C82 144 68 134 68 118 C68 104 80 90 100 90 Z" fill="{MUZZLE}"/>'
            + f'<path d="M88 104 C88 96 112 96 112 104 C112 111 105 116 100 116 C95 116 88 111 88 104 Z" fill="{NOSE}"/>'
            + '<ellipse cx="95" cy="101" rx="3.5" ry="1.8" fill="#FFFFFF" opacity="0.4"/>'
            + f'<path d="M100 116 L100 123" stroke="{MOUTH}" stroke-width="2.5" stroke-linecap="round"/>')


def rabbit_head(ear_drop=0):
    r = ear_drop * 2.2   # 슬플수록 귀가 축 처진다
    def ear(sgn):
        return (f'<g transform="rotate({-sgn*r} {100-sgn*24} 44)">'
                f'<ellipse cx="{100-sgn*24}" cy="22" rx="14" ry="30" fill="{DARK}" stroke="#DED2C7" stroke-width="2"/>'
                f'<ellipse cx="{100-sgn*24}" cy="25" rx="7" ry="21" fill="{EAR_IN}"/></g>')
    return (ear(1) + ear(-1)
            + f'<path d="{HEAD_SHAPE}" fill="{DARK}" stroke="#DED2C7" stroke-width="2"/>'
            + '<ellipse cx="66" cy="112" rx="11" ry="6" fill="#F2B5B8" opacity="0.55"/>'
            + '<ellipse cx="134" cy="112" rx="11" ry="6" fill="#F2B5B8" opacity="0.55"/>'
            + f'<path d="M100 100 C113 100 120 108 120 118 C120 130 111 138 100 138 C89 138 80 130 80 118 C80 108 87 100 100 100 Z" fill="{MUZZLE}"/>'
            + f'<path d="M94 105 L106 105 L100 112 Z" fill="{NOSE}" stroke="{NOSE}" stroke-width="3" stroke-linejoin="round"/>'
            + f'<path d="M100 112 L100 121" stroke="{MOUTH}" stroke-width="2.5" stroke-linecap="round"/>')


ANIMALS = {
    "cat": dict(NAME="고양이", BODY=None, DARK="#8F8D99", EAR_IN="#F2A7B5", MUZZLE="#F7F4F2", MUZZLE_TOP="#F7F4F2", NOSE="#F08FA4",
                CHEST="#F7F4F2", EYE_LINE="#2E2A33", BROW="#55525E", HEAD=cat_head,
                BACK_EARS='<path d="M-16 -16 L-13 -32 L-4 -22 Z" fill="#8F8D99"/><path d="M16 -16 L13 -32 L4 -22 Z" fill="#8F8D99"/>',
                OUTLINE_EARS=f'<path d="M58 66 L64 30 L86 48" {DASH}/><path d="M142 66 L136 30 L114 48" {DASH}/>'),
    "puppy": dict(NAME="강아지", BODY=None, DARK="#E3A955", EAR_IN="#B9772E", MUZZLE="#F8E6C2", MUZZLE_TOP="#F8E6C2", NOSE="#2B211C",
                  CHEST="#F8E6C2", EYE_LINE="#3A2A20", BROW="#8A5A26", HEAD=dog_head,
                  BACK_EARS='<ellipse cx="-17" cy="-6" rx="6" ry="13" fill="#B9772E"/><ellipse cx="17" cy="-6" rx="6" ry="13" fill="#B9772E"/>',
                  OUTLINE_EARS=f'<path d="M62 62 C48 70 46 96 52 112" {DASH}/><path d="M138 62 C152 70 154 96 148 112" {DASH}/>'),
    "rabbit": dict(NAME="토끼", BODY="#2F2A33", DARK="#F4EEE8", EAR_IN="#F2B5B8", MUZZLE="#FFFFFF", MUZZLE_TOP="#FFFFFF", NOSE="#EE8FA0",
                   CHEST="#FFFFFF", EYE_LINE="#3A2A20", BROW="#8E7F74", HEAD=rabbit_head,
                   BACK_EARS='<ellipse cx="-8" cy="-34" rx="5" ry="15" fill="#F4EEE8"/><ellipse cx="8" cy="-34" rx="5" ry="15" fill="#F4EEE8"/>',
                   OUTLINE_EARS=f'<ellipse cx="84" cy="30" rx="11" ry="24" {DASH}/><ellipse cx="116" cy="30" rx="11" ry="24" {DASH}/>'),
}

LEVELS = [level0, level1, level2, level3, level5, level4, level6, level7, level8, level9, level10]

PAW_PAD = {"cat": "#F2A7B5", "puppy": "#B9772E", "rabbit": "#F2B5B8"}
# 성장 그림에 끼울 얼굴 영역(viewBox). 귀 모양이 달라서 동물마다 조금씩 넓힌다.
HEAD_BOX = {"bear": (25, 20, 150, 135), "cat": (25, 8, 150, 147), "puppy": (18, 20, 164, 135), "rabbit": (25, -10, 150, 165)}


def mood_happy():
    return svg(f"웃는 {NAME}", front_bear("open", "", "big_smile"))


def mood_cheer():
    pad = PAW_PAD.get(ANIMAL, "#6B5A4C")
    arm = (f'<g><ellipse cx="166" cy="128" rx="15" ry="36" fill="{DARK}" transform="rotate(18 166 128)"/>'
           f'<circle cx="178" cy="94" r="16" fill="{DARK}"/><ellipse cx="178" cy="98" rx="7.5" ry="5.5" fill="{pad}"/>'
           f'<circle cx="171" cy="88" r="2.6" fill="{pad}"/><circle cx="178" cy="85.5" r="2.6" fill="{pad}"/>'
           f'<circle cx="185" cy="88" r="2.6" fill="{pad}"/></g>')
    return svg(f"앞발을 들어 응원하는 {NAME}", body() + arm + '<g>' + head_base() + eyes("open") + mouth("big_smile") + '</g>')


def mood_sad():
    return svg(f"시무룩한 {NAME}", front_bear("open", "sad", "frown", tilt=-7, dy=4, ear_drop=8))


def mood_angry():
    return svg(f"화난 {NAME}", front_bear("angry", "angry", "growl"))


def mood_fallen():
    body_c = BODY or DARK
    lying = (f'<line x1="6" y1="176" x2="194" y2="176" stroke="#CFC8BA" stroke-width="2" stroke-linecap="round"/>'
             f'<path d="M72 176 C72 140 106 126 142 128 C174 130 190 150 190 176 Z" fill="{body_c}"/>'
             f'<path d="M96 160 Q108 150 120 162 Q108 157 96 166 Z" fill="{CHEST}"/>'
             f'<ellipse cx="62" cy="171" rx="26" ry="7" fill="{DARK}"/>')
    head = (f'<g transform="translate(14 96) scale(0.5) rotate(-18 100 100)">' + head_base(10) + eyes("sleepy") + mouth("small") + '</g>')
    zz = ('<text x="122" y="108" font-family="sans-serif" font-size="20" font-weight="700" fill="#8C8676">z</text>'
          '<text x="140" y="90" font-family="sans-serif" font-size="14" font-weight="700" fill="#B5AFA2">z</text>')
    return svg(f"엎드려 잠든 {NAME}", lying + head + zz)


def head_only():
    x, y, w, h = HEAD_BOX[ANIMAL]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}">'
            + head_base() + eyes("open") + mouth("big_smile") + '</svg>\n')


def png(svg_path, out, w, h, bg=None):
    cmd = ["rsvg-convert", "-w", str(w), "-h", str(h)] + (["-b", bg] if bg else []) + [str(svg_path), "-o", str(out)]
    subprocess.run(cmd, check=True)


LEVEL_BG = ("#D8F7EE", "#ECE7E6", "#ECE7E6", "#E3F0FA", "#E3F0FA", "#FDECEA",
            "#E6E1E0", "#E6E1E0", "#EFEAE3", "#EFEAE3", "#EFEAE3")


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[2]
    root = repo / "static" / "img" / "mascot"
    ANIMAL = "bear"
    for animal, conf in [("bear", {})] + list(ANIMALS.items()):
        ANIMAL = animal
        if conf:
            globals().update(conf)
        out = root / animal
        (out / "png").mkdir(parents=True, exist_ok=True)
        if animal == "bear":
            # 곰은 군호 원본 표정 그림과 처음 만든 11단계 그림을 그대로 쓴다
            for m in ("happy", "cheer", "sad", "angry", "fallen"):
                shutil.copy(repo / "design" / "bear" / f"{m}.svg", out / f"{m}.svg")
            for i in range(11):
                shutil.copy(repo / "static" / "img" / "bear" / f"level{i}.svg", out / f"level{i}.svg")
        else:
            for i, fn in enumerate(LEVELS):
                (out / f"level{i}.svg").write_text(fn(), encoding="utf-8")
            for m, fn in (("happy", mood_happy), ("cheer", mood_cheer), ("sad", mood_sad), ("angry", mood_angry), ("fallen", mood_fallen)):
                (out / f"{m}.svg").write_text(fn(), encoding="utf-8")
        (out / "head.svg").write_text(head_only(), encoding="utf-8")
        for m in ("happy", "sad", "angry", "fallen"):
            png(out / f"{m}.svg", out / f"favicon-{m}.png", 64, 64)
        for i in range(11):
            png(out / f"level{i}.svg", "/tmp/_lv.png", 360, 360)
            from PIL import Image
            wide = Image.new("RGB", (720, 360), LEVEL_BG[i])
            fg = Image.open("/tmp/_lv.png").convert("RGBA")
            wide.paste(fg, (180, 0), fg)
            wide.save(out / "png" / f"level{i}.png")
        print("wrote", animal)
