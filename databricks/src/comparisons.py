"""Pure comparisons over schema snapshots and bounded column summaries."""
import json
import math


def schema_changes(previous, current):
    events = []

    def emit(kind, path, old, new, breaking):
        events.append(dict(change_kind=kind, column_path=json.dumps(path, ensure_ascii=False),
                           previous_type=json.dumps(old) if old is not None else None,
                           current_type=json.dumps(new) if new is not None else None,
                           details_json="{}", breaking=breaking))

    def walk(old, new, path):
        if old == new:
            return
        a = old.get("type") if isinstance(old, dict) else old
        b = new.get("type") if isinstance(new, dict) else new
        if a != b or not isinstance(old, dict) or not isinstance(new, dict):
            emit("type_changed", path, old, new, True)
        elif a == "struct":
            left = {f["name"]: f for f in old["fields"]}
            right = {f["name"]: f for f in new["fields"]}
            removed, added = left.keys()-right.keys(), right.keys()-left.keys()
            for name in sorted(removed):
                emit("removed", path+[name], left[name]["type"], None, True)
            for name in sorted(added):
                emit("added", path+[name], None, right[name]["type"], not right[name]["nullable"])
            for name in sorted(removed):
                matches = [n for n in added if right[n]["type"] == left[name]["type"]]
                if len(matches)==1 and sum(left[n]["type"]==left[name]["type"] for n in removed)==1:
                    emit("rename_candidate",path+[name],name,matches[0],False)
            for name in sorted(left.keys() & right.keys()):
                before, after = left[name], right[name]
                if before["nullable"] != after["nullable"]:
                    emit("nullability_changed",path+[name],before["nullable"],after["nullable"],not after["nullable"])
                walk(before["type"], after["type"], path+[name])
        elif a in ("array","map"):
            flag = "containsNull" if a=="array" else "valueContainsNull"
            if old[flag] != new[flag]:
                emit("nullability_changed",path,old[flag],new[flag],not new[flag])
            keys = ["elementType"] if a=="array" else ["keyType","valueType"]
            for key in keys:
                walk(old[key],new[key],path+[key])
        else:
            emit("structure_changed",path,old,new,True)

    walk(previous,current,[])
    return events


def projected_counts(histogram, cuts):
    """Project occupied equal-width bins onto common boundaries, including both tails."""
    result = [0.0]*(len(cuts)+1)
    bounds = [-math.inf,*cuts,math.inf]
    for entry in histogram:
        lo,hi,count = entry["lower"],entry["upper"],entry["count"]
        if hi==lo:
            result[sum(lo>=edge for edge in cuts)] += count
        else:
            for i,(a,b) in enumerate(zip(bounds,bounds[1:])):
                result[i] += count*max(0,min(hi,b)-max(lo,a))/(hi-lo)
    return result


def histogram_psi(old,new):
    if not old or not new:
        return None
    if any(not math.isfinite(h[key]) for h in (*old,*new) for key in ("lower","upper")):
        return None
    cuts = sorted({v for h in old for v in (h["lower"],h["upper"])})
    a,b = projected_counts(old,cuts),projected_counts(new,cuts)
    totals = sum(a)+0.5*len(a),sum(b)+0.5*len(b)
    shares = [((x+0.5)/totals[0],(y+0.5)/totals[1]) for x,y in zip(a,b)]
    return sum((q-p)*math.log(q/p) for p,q in shares)


def compare_profiles(previous,current,previous_count,current_count,policy):
    rows = []
    def check(metric,column,a,b,delta,threshold,sample,eligible=True):
        finite = delta is not None and math.isfinite(delta)
        outcome = "insufficient" if not eligible or not finite else "drift" if delta>threshold else "stable"
        rows.append(dict(metric=metric,column_name=column,previous_value=a,current_value=b,
                         threshold=float(threshold),sample_size=sample,outcome=outcome,
                         details_json=json.dumps({"change":delta if finite else None})))

    sample = min(previous_count,current_count)
    check("row_count",None,float(previous_count),float(current_count),
          abs(current_count-previous_count)/max(1,previous_count),policy["relative_change"],sample)
    for name in sorted(previous.keys() & current.keys()):
        a,b=previous[name],current[name]
        if a["data_type"]!=b["data_type"]:
            continue
        if a["null_pct"] is not None and b["null_pct"] is not None:
            check("null_percentage",name,a["null_pct"],b["null_pct"],b["null_pct"]-a["null_pct"],
                  policy["percentage_points"],sample,sample>=policy["min_sample"])
        n=min(previous_count-a["null_count"],current_count-b["null_count"])
        for k in ("mean","stddev"):
            if a[k] is not None and b[k] is not None:
                check(k,name,a[k],b[k],abs(b[k]-a[k])/max(abs(a[k]),1e-9),
                      policy["relative_change"],n,n>=policy["min_sample"])
        if a["distribution"] or b["distribution"]:
            psi=histogram_psi(a["distribution"],b["distribution"])
            check("histogram_psi",name,None,psi,psi,policy["psi"],n,n>=policy["min_sample"])
        elif a["data_type"]=="string":
            # Bound frequencies of omitted categories by the smallest retained frequency.
            def frequencies(profile,total):
                counts={v["value"]:100*v["count"]/max(1,total) for v in profile["frequent_values"]}
                return counts,min(counts.values()) if len(counts)==10 else 0
            x,xmax=frequencies(a,previous_count)
            y,ymax=frequencies(b,current_count)
            gaps=[abs(x[v]-y[v]) if v in x and v in y else max(0,x[v]-ymax) if v in x else max(0,y[v]-xmax)
                  for v in x.keys()|y.keys()]
            delta=max(gaps,default=0.0)
            check("category_share_change",name,None,delta,delta,policy["percentage_points"],n,n>=policy["min_sample"])
    return rows
