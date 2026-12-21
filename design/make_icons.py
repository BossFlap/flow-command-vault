"""Draws the plugin icons. Needs rsvg-convert:  python design/make_icons.py"""

import os
import subprocess

IMAGES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Images")
LINE = 'fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"'

# name: (gradient top, gradient bottom, glyph on a 64x64 grid)
ICONS = {
    "icon": ("#5B9BFF", "#2F5FE0", f'<g {LINE}><circle cx="32" cy="32" r="19" stroke-width="4"/>'
             '<path d="M25 25l7 7-7 7M35 40h6"/></g>'),
    "icon_star": ("#FFC94D", "#F09A1A", '<path fill="#fff" d="M32 14l5.6 11.4 12.5 1.8-9 8.8 2.1 12.5L32 42.6l-11.2 5.9 2.1-12.5-9-8.8 12.5-1.8z"/>'),
    "cisco": ("#38BDF8", "#0B7FC2", f'<g {LINE}><path d="M16 25h30M39 18l7 7-7 7M48 41H18M25 34l-7 7 7 7"/></g>'),
    "linux": ("#4ADE95", "#159A5B", f'<g {LINE}><path d="M18 21l11 11-11 11M34 44h13"/></g>'),
    "proxmox": ("#FFA45C", "#E0661A", f'<g {LINE}><rect x="15" y="16" width="34" height="13" rx="4"/>'
                '<rect x="15" y="35" width="34" height="13" rx="4"/><path d="M23 22.5h.1M23 41.5h.1"/></g>'),
    "ansible": ("#FF7D8E", "#D8344F", f'<g {LINE}><path d="M17 19h30M17 32h11M17 45h11"/></g>'
                '<path fill="#fff" stroke="#fff" stroke-width="4" stroke-linejoin="round" d="M36 31l12 7.500-12 7.500z"/>'),
    "other": ("#A99BFF", "#6D57DB", f'<g {LINE}><path d="M27 17c-7 0-5 6-5 9s-1 6-5 6c4 0 5 3 5 6s-2 9 5 9'
              'M37 17c7 0 5 6 5 9s1 6 5 6c-4 0-5 3-5 6s2 9-5 9"/></g>'),
}


def render(svg, name, size):
    path = os.path.join(IMAGES, *name.split("/")) + ".png"
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", path], input=svg.encode(), check=True)


for name, (top, bottom, glyph) in ICONS.items():
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x2="0" y2="1">'
           f'<stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
           f'<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#g)"/>{glyph}</svg>')
    render(svg, name, 256)
    render(svg, f"ui/{name}", 22)
    render(svg, f"ui/{name}_large", 44)
