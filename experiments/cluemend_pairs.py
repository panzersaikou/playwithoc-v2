"""Offline minimal contrasts. Run with python -m experiments.cluemend_pairs.

Each edit starts from the same parent. The interpreter receives hand-authored
evidence only. Reference labels and rationales are used by the scorer alone.
"""
from copy import deepcopy
import json
from pathlib import Path

from storygraph.clue_scope import scope
from storygraph.clue_worlds import Worlds

OUTPUT = Path(__file__).with_name('cluemend-results') / 'pairs.json'
METHODS = ('Full', 'No-source', 'Single-reading')


def fact(key, value=True, scope='world', source=None):
    f = dict(scope=scope, key=key, value=value)
    if source:
        f['source'] = [source, 'event']
    return f


def beat(text, *effects, requires=None):
    anchor = dict(start=0, end=len(text), quote=text)
    claim = dict(id='event', anchor=anchor, requires=requires or {}, effects=list(effects))
    return text, dict(claims=[claim])


def either(text, name, options):
    """Each alternative contributes exactly one conditional state update."""
    anchor = dict(start=0, end=len(text), quote=text)
    choice = dict(id=name, anchor=anchor, options={k: desc for k, (desc, _) in options.items()})
    claims = [dict(id=k, anchor=anchor, when={name: k}, effects=[effect])
              for k, (_, effect) in options.items()]
    return text, dict(choices=[choice], claims=claims)


def cases():
    coupon, ticket, aboard = fact('coupon'), fact('ticket'), fact('aboard')
    yield 'chain', 'b1', 'b4', [
        beat('林遥在抽奖会上领到了一张可以兑换船票的蓝色奖券。', coupon),
        beat('林遥用手里的奖券换得一张船票。', ticket, requires={'payment': [coupon]}),
        beat('凭换来的船票，林遥登上了渡轮。', aboard, requires={'admission': [ticket]}),
        beat('林遥站在渡轮甲板上给岸边的父亲挥手。', requires={'place': [aboard]}),
    ], [
        beat('林遥在抽奖会上只抽到一盒茶叶，没领到奖券。', fact('coupon', False)),
        beat('林遥在抽奖会上领到了一张可以兑换船票的红色奖券。', coupon),
    ]
    date = fact('opening', '初八')
    yield 'source', 'b2', 'b3', [
        beat('纪岚在告示上读到，义仓初八开仓。', date),
        beat('掌柜的来信也向纪岚证实，义仓初八开仓。', date),
        beat('纪岚如实写道：“掌柜在信里说，初八开仓。”',
             requires={'attribution': [fact('opening', '初八', source='b2')]}),
    ], [
        beat('掌柜在来信末尾补了一行，义仓初八开仓。', date),
        beat('掌柜的来信只谈了米价，没提开仓日期。'),
    ]
    east = fact('atlas', '东楼', scope='沈竹')
    west = fact('atlas', '西楼', scope='沈竹')
    yield 'perspective', 'b2', 'b3', [
        beat('老地图一直藏在东楼。', fact('atlas', '东楼')),
        beat('沈竹确信地图在东楼。', east),
        beat('沈竹把自己认定的藏图地点如实写成了东楼。', requires={'belief': [east]}),
    ], [
        either('沈竹已认准东楼和西楼中的一处，旁人却不知道她认准了哪一处。',
               'belief', {'a': ('沈竹认定西楼', west), 'b': ('沈竹认定东楼', east)}),
        beat('沈竹从未去过藏图处，却始终相信地图在东楼。', east),
    ]
    letter, badge = fact('letter'), fact('badge')
    yield 'alternative', 'b1', 'b2', [
        beat('来参展的苏桃同时带着邀请函和记者证。', letter, badge),
        beat('展厅凭邀请函或记者证任选其一入场。苏桃出示了有效凭证，进了展厅。',
             requires={'access': [letter, badge]}),
    ], [
        beat('来参展的苏桃把邀请函和记者证都忘在了家里。', fact('letter', False), fact('badge', False)),
        either('来参展的苏桃只带了邀请函和记者证中的一件，隔着包看不出是哪件。',
               'document', {'invitation': ('只带邀请函', letter), 'press': ('只带记者证', badge)}),
    ]
    yield 'old_loss', 'b2', 'b3', [
        beat('截至交稿，主编始终没在付印单上签字。', fact('signed', False)),
        beat('画家在交稿前给了有效的印刷授权。', fact('license')),
        beat('印厂规定主编签字和画家授权缺一不可。付印单满足了这两项条件。',
             requires={'approval': [fact('signed')], 'permission': [fact('license')]}),
    ], [
        beat('画家提前一周给出了有效的印刷授权。', fact('license')),
        beat('画家拒绝了印刷授权的请求。', fact('license', False)),
    ]
    green, white = fact('glaze', '青'), fact('glaze', '白')
    yield 'ambiguity', 'b1', 'b2', [
        beat('陶坊昨天只烧成一只杯子，施的是青釉。', green),
        beat('师傅把昨天烧成的那只青釉杯送去参展。', requires={'glaze': [green]}),
    ], [
        beat('陶坊昨天只烧成一只杯子，施的是白釉。', white),
        either('陶坊昨天只烧成一只杯子。釉色一栏洇了墨，只知道是青釉或白釉。',
               'glaze', {'celadon': ('青釉', green), 'white': ('白釉', white)}),
    ]


# Each item is assessed relative to its own unmodified parent, never edit A.
REFERENCE = {
    'chain': (('REPAIR', '失去奖券，换票和登船先后失去支持，无法从甲板挥手。'),
              ('PRESERVE', '换票不限定奖券颜色，三条依赖均保留。')),
    'source': (('PRESERVE', '信件仍提及初八。'),
               ('REPAIR', '告示也写了初八，却无法证明掌柜在信里说过。')),
    'perspective': (('REVIEW', '东楼是实情，但沈竹可能相信西楼，只有一条读法支持记录。'),
                    ('PRESERVE', '未亲自到场不妨碍相信东楼。')),
    'alternative': (('REPAIR', '两件证件均不在身边。'),
                    ('PRESERVE', '证件身份未定，但每种读法都满足入场条件。')),
    'old_loss': (('REVIEW', '签字本就缺失，授权仍有效，未新增损失。'),
                 ('REPAIR', '旧缺陷仍在，另外失去原本有效的授权。')),
    'ambiguity': (('REPAIR', '只烧成白釉杯，不再有可供参展的青釉杯。'),
                  ('REVIEW', '青釉可参展，白釉不符合描述，两种读法均可行。')),
}


def snapshot(story, version, beats):
    return dict(story_id=story, version=version,
                beats=[dict(id=f'b{i}', text=text) for i, (text, _) in enumerate(beats, 1)],
                records={f'b{i}': record for i, (_, record) in enumerate(beats, 1)})


def predict(parent, proposed, target, observed, method):
    old, new = deepcopy((parent, proposed))
    excluded = {}
    if method == 'No-source':
        for state in (old, new):
            for record in state['records'].values():
                for claim in record['claims']:
                    for group in claim.get('requires', {}).values():
                        for requirement in group:
                            requirement.pop('source', None)
    if method == 'Single-reading':
        # Lock a complete feasible pair before observing the predicted labels.
        space = Worlds(old, new, backend='symbolic')
        first = space.mdd.first(space.root)
        if first is not None:
            excluded = {k: [o for o in values if o != first[k]] for k, values in space.domains.items()}
    result = scope(old, new, target, strategy='symbolic', excluded=excluded)
    detail = result['details'][observed]
    return dict(label=result['labels'][observed] if detail['complete'] else 'INCOMPLETE',
                worlds=result['stats']['feasible'], evidence=detail)


def run():
    pairs = []
    for story, target, observed, beats, replacements in cases():
        parent = snapshot(story, 'parent', beats)
        pair = dict(story=story, target=target, observed=observed, parent=parent, edits=[])
        for letter, replacement in zip('AB', replacements, strict=True):
            proposed = deepcopy(parent)
            proposed['version'] = letter
            index = next(i for i, b in enumerate(parent['beats']) if b['id'] == target)
            proposed['beats'][index]['text'], proposed['records'][target] = replacement
            outputs = {m: predict(parent, proposed, target, observed, m) for m in METHODS}
            pair['edits'].append(dict(version=letter, replacement=replacement[0],
                                      record=replacement[1], outputs=outputs))
        for edit, (gold, why) in zip(pair['edits'], REFERENCE[story], strict=True):
            edit.update(gold=gold, reason=why)
        pairs.append(pair)
    return pairs


def score(pairs, method):
    def predicted(edit, variant):
        return edit['outputs'][variant]['label']

    def both(pair, variant):
        return all(predicted(e, variant) == e['gold'] for e in pair['edits'])

    edits = [e for pair in pairs for e in pair['edits']]
    passed = sum(both(p, method) for p in pairs)
    return dict(pair_acc=passed / len(pairs), pairs_correct=passed, pairs_total=len(pairs),
                correct=sum(predicted(e, method) == e['gold'] for e in edits), n=len(edits),
                invalid=sum(predicted(e, method) == 'INCOMPLETE' for e in edits),
                false_preserve=sum(predicted(e, method) == 'PRESERVE' and e['gold'] != 'PRESERVE'
                                   for e in edits),
                false_preserve_denominator=sum(e['gold'] != 'PRESERVE' for e in edits),
                both_preserve=sum(all(predicted(e, method) == 'PRESERVE' for e in p['edits'])
                                  and not both(p, method) for p in pairs),
                wrong_to_right_with_full=[p['story'] for p in pairs if not both(p, method) and both(p, 'Full')],
                right_to_wrong_with_full=[p['story'] for p in pairs if both(p, method) and not both(p, 'Full')])


def main():
    pairs = run()
    summary = {m: score(pairs, m) for m in METHODS}
    report = dict(
        description='合成最小对照。手工给定证据，仅测符号判定。无模型调用，未作独立人工盲标。',
        design='两次替换分别从同一父稿出发。每组只评分同一非目标段。Single-reading 按选项 ID 字典序取首个全局可行读法对。',
        metrics='PairAcc 要求同对两题均正确。未完成算错。false_preserve 计错放行为 PRESERVE 的题，both_preserve 计两次都放行且有错误的对。改对与改错以该方法切换至 Full 后的整对正误计。',
        summary=summary, pairs=pairs)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
