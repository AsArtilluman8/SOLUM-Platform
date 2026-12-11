#!/usr/bin/env python3
"""Deterministic, Qt-SVG-safe interpretation of the accepted three-style sheet.

No raster/filter/font/external dependency. currentColor is the folder metadata
color; graphite shells never inherit it. Run only when editing this asset family.
"""
from pathlib import Path

OUT = Path(__file__).parent / 'original'
BACK = 'M12 29 20 20H48L60 31H106L116 41V91Q116 99 108 99H20Q12 99 12 91Z'
FRONT = 'M12 46Q12 39 19 39H107L116 47V91Q116 99 108 99H20Q12 99 12 91Z'
OPEN = 'M31 68 39 62H118Q123 62 121 67L106 95Q104 99 99 99H18L15 95Z'
INSERT = 'M32 46H109V75L91 93H24Q19 93 19 88V63L29 48Q30 46 32 46Z'
OPEN_INSERT = 'M41 67H115L101 93H25Z'
LAYER = 'M17 46 24 40H110L117 47V79H95L75 97H23L17 92Z'

DEFS = '''<defs>
<linearGradient id="shell" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="#555c68"/><stop offset=".22" stop-color="#414853"/><stop offset=".6" stop-color="#323b46"/><stop offset="1" stop-color="#222b34"/></linearGradient>
<linearGradient id="front" x1="0" y1="0" x2=".7" y2="1"><stop stop-color="#525c68"/><stop offset=".25" stop-color="#414b57"/><stop offset=".75" stop-color="#323d48"/><stop offset="1" stop-color="#27323c"/></linearGradient>
<linearGradient id="edge" x1="0" y1="0" x2=".6" y2="1"><stop stop-color="#c0cad4"/><stop offset=".28" stop-color="#8c9ba8"/><stop offset=".65" stop-color="#475867"/><stop offset="1" stop-color="#1b2932"/></linearGradient>
<linearGradient id="colorLight" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="#e1ffff" stop-opacity=".16"/><stop offset=".36" stop-color="#e1ffff" stop-opacity=".02"/><stop offset="1" stop-color="#001520" stop-opacity=".4"/></linearGradient>
<linearGradient id="recess" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#080e15"/><stop offset="1" stop-color="#253641"/></linearGradient>
<linearGradient id="paper" x1="0" y1="0" x2=".2" y2="1"><stop stop-color="#d0dfe6"/><stop offset=".4" stop-color="#a6bcc8"/><stop offset="1" stop-color="#718b9c"/></linearGradient>
<radialGradient id="shadow"><stop stop-color="#00080d" stop-opacity=".65"/><stop offset="1" stop-color="#00080d" stop-opacity="0"/></radialGradient>
<pattern id="grain" width="2.7" height="2.7" patternUnits="userSpaceOnUse"><path d="M.3 .5h.25M1.8 1.6h.3M.6 2.2h.15" stroke="#dcebf0" stroke-width=".22" stroke-opacity=".16"/><path d="M.8 1h.2M2.2 2.4h.3" stroke="#06121b" stroke-width=".3" stroke-opacity=".18"/></pattern>
</defs>'''


def path(d, fill, stroke=None, width=.65, opacity=1):
    edge = f' stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"' if stroke else ''
    return f'<path d="{d}" fill="{fill}"{edge} opacity="{opacity}"/>'


def colored(d):
    return (path(d, 'currentColor') + path(d, 'url(#colorLight)')
            + path(d, 'url(#grain)') + path(d, 'none', 'url(#edge)', .55, .65))


def folder(style, state):
    opened = state == 'open'
    framed = style == 'premium'
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="128" height="112" viewBox="0 0 128 112" color="#247581">', DEFS,
             '<ellipse cx="66" cy="101" rx="59" ry="9" fill="url(#shadow)"/>']
    parts += [path(BACK, 'url(#shell)', 'url(#edge)', .8) if framed else colored(BACK)]
    parts += [path('M14 29 21 22H47L59 33H105L113 41', 'none', '#e0ecf4', .45, .45),
              path('M15 31 22 24H46L58 35H104L112 42', 'none', '#06101a', .55, .65)]
    if opened:
        parts += [path('M17 48 24 41H106L111 47V90H17Z', 'url(#recess)', '#1d303d', .7),
                  path('M20 48 25 44H104L108 48V89', 'none', '#576875', .45, .5)]
    if state == 'contents':
        parts += [path('M38 35 103 27 104 66H38Z', 'url(#paper)', '#d0e2e8', .45),
                  path('M32 39 101 33 102 69H32Z', 'url(#paper)', '#d0e2e8', .45),
                  path('M27 37H99V70H27Z', 'url(#paper)', '#c8dae1', .45)]
    if framed:
        front = OPEN if opened else FRONT
        inset = OPEN_INSERT if opened else INSERT
        parts += [path(front, 'url(#front)', 'url(#edge)', .8), path(front, 'url(#grain)'),
                  path(inset, '#0a1a24', '#0b1822', 1.6), colored(inset),
                  path(front, 'none', '#b4c9d3', .4, .35)]
        if opened:
            parts += [path('M32 68 40 64H117', 'none', '#d5e5ec', .65, .75)]
        else:
            parts += [path('M14 46Q14 41 20 41H106L114 48', 'none', '#d5e5ec', .5, .65),
                      path('M22 62 32 47H108', 'none', '#88c6ce', .35, .45)]
    elif style == 'faceted':
        front = OPEN if opened else FRONT
        parts += [f'<defs><clipPath id="faceClip"><path d="{front}"/></clipPath></defs><g clip-path="url(#faceClip)">']
        parts += [colored(front)]
        facet = 'M18 96 120 72 106 95Q104 99 99 99H18Z' if opened else 'M14 96 116 59V91Q116 99 108 99H21Z'
        parts += [path(facet, '#001820', opacity=.24),
                  path('M18 96 120 72M48 99 68 84' if opened else 'M14 96 116 59M46 99 63 78', 'none', '#09252e', .55),
                  path('M18 95.4 120 71.4' if opened else 'M14 95.4 116 58.4', 'none', '#b4e8e9', .35, .5),
                  path('M32 68 40 64H117' if opened else 'M14 46Q14 41 20 41H106L114 48', 'none', '#a9ebed', .6, .7), '</g>']
    else:
        front = OPEN if opened else LAYER
        if not opened:
            parts += [path('M17 59H116V91Q116 99 108 99H23Z', 'url(#shell)', '#1b3542', .65)]
        parts += [path(front, 'url(#front)', 'url(#edge)', .75), path(front, 'url(#grain)'),
                  path('M32 68 40 64H117' if opened else 'M19 46 25 42H109L115 48', 'none', '#d1e0e8', .55, .7)]
    parts += ['</svg>\n']
    return '\n'.join(parts)


if __name__ == '__main__':
    for style in ('premium', 'faceted', 'layered'):
        for state in ('empty', 'contents', 'open'):
            (OUT / f'folder-{style}-{state}.svg').write_text(folder(style, state), encoding='utf-8')
    print('FOLDER_VECTOR_ASSETS=9; NO_RASTER; DEFAULT_TEAL=#247581')
