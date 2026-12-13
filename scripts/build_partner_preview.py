"""Build a self-contained demo from the live renderer and a fictional example only."""

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from storygraph.engine import analyze
from storygraph.fixtures import event, fact
from storygraph.model import validate_story


def example():
    alice_key = fact('alice', 'has_key')
    jessica_key = fact('jessica', 'has_key')
    beats = [
        event('e1', 1, '拾到银钥匙', ['alice'], 'castle',
              '清晨，Alice 在王城的窗台上捡到一把银钥匙。', effects=[alice_key], important=True),
        event('e2', 2, '秘密交接', ['alice', 'jessica'], 'inn',
              '午后，Alice 在旅店把银钥匙交给 Jessica。“等钟声响了再开门。”',
              requires=[[alice_key]], effects=[fact('alice', 'has_key', False), jessica_key]),
        event('e3', 3, '旧账簿的记录', ['marcus'], 'castle',
              '黄昏，Marcus 在王城翻到一条旧记录，银钥匙曾经属于猫王。'),
        event('e4', 4, '打开密室', ['jessica'], 'castle',
              '午夜，钟声响起。Jessica 用银钥匙打开王城的密室。', requires=[[jessica_key]]),
        event('e5', 5, '窗边的约定', ['alice', 'king'], 'inn',
              '次日清晨，Alice 和猫王在旅店约好，春天一起去看海。'),
    ]
    times = ['清晨', '午后', '黄昏', '午夜', '次日清晨']
    for beat, time in zip(beats, times):
        place = '王城' if beat['location_id'] == 'castle' else '旅店'
        beat['scene_details'] = {
            'time': {'label': time, 'evidence': time},
            'location': {'name': place, 'evidence': place},
            'props': [{'name': '银钥匙', 'evidence': '银钥匙', 'detail': beat['title']}]
            if '银钥匙' in beat['text'] else [],
        }
    story = validate_story({
        'schema_version': 1, 'title': '王城的银钥匙', 'branch_id': 'main',
        'characters': [{'id': k, 'name': v} for k, v in
                       [('alice', 'Alice'), ('jessica', 'Jessica'), ('marcus', 'Marcus'), ('king', '猫王')]],
        'locations': [{'id': 'castle', 'name': '王城'}, {'id': 'inn', 'name': '旅店'}],
        'initial_facts': [], 'events': beats,
    })
    plan = analyze(story, 'e1', {'status': 'cancelled'})
    decisions = {r['event_id']: r['decision'] for r in plan['impacts']}
    expected = {'e1': 'target', 'e2': 'rewrite', 'e3': 'review', 'e4': 'rewrite', 'e5': 'preserve'}
    if decisions != expected:
        raise ValueError(f'Update the demo explanation for these decisions: {decisions}')
    return {'story': story, 'graph': plan['graph_before'], 'impacts': plan['impacts']}


def build():
    web = ROOT / 'web'
    html = (web / 'index.html').read_text(encoding='utf-8')
    html = html.replace('<body>', '<body class="preview">')
    html = re.sub(r'<!--live-->.*?<!--/live-->', '', html, flags=re.DOTALL)
    html = '\n'.join(line.rstrip() for line in html.splitlines() if line.strip()) + '\n'
    html = html.replace('<link rel="stylesheet" href="/style.css">',
                        '<style>\n' + (web / 'style.css').read_text(encoding='utf-8') + '</style>')
    html = html.replace('<!--preview-actions-->', '''<nav class="top-actions">
    <button id="impactDemo" class="primary" aria-pressed="false">试试取消 Beat 1</button>
    <button id="resetDemo">重置</button>
  </nav>''')
    html = html.replace('<!--preview-tools-->', '<span class="counter">离线示例 · 只读</span>')
    html = html.replace('<!--preview-reason-->', '<div id="explanation" aria-live="polite"></div>')
    data = json.dumps(example(), ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    script = (web / 'view.js').read_text(encoding='utf-8') + '\nconst demo=' + data + ';\n'
    script += (web / 'preview.js').read_text(encoding='utf-8')
    return html.replace('<!--preview-script-->', '<script>\n' + script + '</script>')


if __name__ == '__main__':
    dest = ROOT / 'docs' / 'PlayWithOC-Preview.html'
    dest.write_text(build(), encoding='utf-8')
    print(dest)
