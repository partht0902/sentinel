import json, sys

def format_split(res, split_name):
    scored = [r for r in res['results'] if 'pipeline_error' not in r and r['split'] == split_name]
    if not scored: return "No scenarios scored."
    
    cats = ["FLAKY", "REGRESSION", "STALE_TEST", "ENVIRONMENT", "UNCERTAIN"]
    out = [f"================ Split: {split_name} ({len(scored)} scenarios) ================\n"]
    
    for mode in ["rules_only", "llm_only", "rules_llm"]:
        cm = {c: {c2: 0 for c2 in cats} for c in cats}
        for r in scored:
            gt = r[mode]["ground_truth"]
            pred = r[mode]["predicted"]
            if gt in cm and pred in cm:
                cm[gt][pred] += 1
                
        out.append(f"=== Confusion Matrix: {mode} ===")
        out.append("                " + "    ".join(f"{c:<10}" for c in cats))
        for r in cats:
            row = f"{r:<15} "
            for c in cats:
                row += f"{cm[r][c]:<14}"
            out.append(row)
            
        out.append(f"\n=== Precision & Recall: {mode} ===")
        out.append(f"{'Category':<15} {'Precision':<11} {'Recall'}")
        out.append("-" * 40)
        
        correct = 0
        for c in cats:
            tp = cm[c][c]
            fp = sum(cm[r][c] for r in cats if r != c)
            fn = sum(cm[c][p] for p in cats if p != c)
            correct += tp
            
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0
            out.append(f"{c:<15} {prec*100:<10.1f}% {rec*100:.1f}%")
            
        acc = correct / len(scored) if len(scored) > 0 else 0
        out.append(f"Accuracy ({mode}): {correct}/{len(scored)} = {acc*100:.1f}%\n")
        
    return "\n".join(out)

res = json.load(open('app/eval/eval_results.json'))
print(format_split(res, 'real_world'))
