"""Import one baseline episode/branch without pretending to infer semantic edges."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from storygraph.fixtures import event
from storygraph.model import validate_story


def load(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def convert(episode_dir, branch_id='main'):
    episode=Path(episode_dir)
    setup=load(episode/'init/director.json',{})
    rows=[]
    for folder in (episode/'subepisodes').iterdir():
        if not folder.is_dir():continue
        meta=load(folder/'init/director.json',{})
        if (meta.get('branch_id') or 'main')!=branch_id:continue
        # Never import an unaccepted candidate as accepted text.
        choices=[folder/'final/story.txt',folder/'draft/story.txt']
        text=next((p.read_text(encoding='utf-8') for p in choices if p.exists()),'')
        if text:rows.append((meta,folder.name,text))
    rows.sort(key=lambda r:(int(r[0].get('beat_index') or 0),r[0].get('created_at',''),r[1]))
    names=sorted({n for meta,_,_ in rows for n in meta.get('characters',[])})
    char_ids={name:'c_'+hashlib.sha256(name.encode()).hexdigest()[:12] for name in names}
    location=setup.get('chapter_place') or '地点未标注'
    story={'schema_version':1,'title':setup.get('episode_title') or episode.name,'branch_id':'main',
           'characters':[{'id':eid,'name':name} for name,eid in char_ids.items()],
           'locations':[{'id':'location_imported','name':location}], 'initial_facts':[], 'events':[],
           'provenance':{'source':'playwithoc-demo','episode':episode.name,'source_branch':branch_id,
                         'annotation_status':'pending','note':'Only text/entities imported. State and reference edges require annotation. Branch ancestor context must be added explicitly.'}}
    for i,(meta,old_id,text) in enumerate(rows,1):
        eid='e_'+hashlib.sha256(old_id.encode()).hexdigest()[:12]
        e=event(eid,i,meta.get('title') or old_id,[char_ids[n] for n in meta.get('characters',[])],
                'location_imported',text)
        e['source_beat_id']=old_id
        story['events'].append(e)
    if not rows:raise ValueError('No accepted/draft beats found for this branch')
    return validate_story(story)


def main():
    p=argparse.ArgumentParser();p.add_argument('episode_dir');p.add_argument('--branch',default='main');p.add_argument('--output',required=True);a=p.parse_args()
    story=convert(a.episode_dir,a.branch)
    output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(story,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Imported {len(story["events"])} events. Semantic graph annotation is still required: {output}')


if __name__=='__main__':main()
