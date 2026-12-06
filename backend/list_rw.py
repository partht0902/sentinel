import json
manifest = json.load(open('app/eval/scenarios/manifest.json'))
rw = [m for m in manifest if m.get('split') == 'real_world']
for m in rw:
    print(f"{m['scenario_id']} - {m['category']}")
