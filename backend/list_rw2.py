import json

# Read eval_results
res = json.load(open('app/eval/eval_results.json'))
manifest = json.load(open('app/eval/scenarios/manifest.json'))

rw = [m for m in manifest if m.get('split') == 'real_world']

for m in rw:
    scenario_id = m['scenario_id']
    category = m['category']
    
    # Check if in results
    result = next((r for r in res['results'] if r['scenario_id'] == scenario_id), None)
    if result:
        if 'pipeline_error' in result:
            err = result['pipeline_error']
            if '429' in err:
                status = "RATE_LIMITED"
            elif 'MALFORMED' in err:
                status = "PIPELINE_ERROR (Malformed)"
            else:
                status = "PIPELINE_ERROR (Evidence)"
        else:
            status = "SCORED"
    else:
        status = "UNKNOWN"
        
    print(f"{scenario_id:<35} | {category:<12} | {status}")
