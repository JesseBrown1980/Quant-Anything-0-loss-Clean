#!/usr/bin/env python3
"""Dependency-closed playback catalog compaction, without mutating canonical IDs.
All selections use the designated learning slice. Old archives keep old banks.
"""
from transfer_learning import require,sha,measure
from variable_external_learning import expand,bank

def compact(g,levels,roots):
    old=expand(g,levels)
    nodes={};i=1024
    for layer in levels:
        for pair in layer:nodes[i]=pair;i+=1
    keep=set(roots)
    require(keep<=nodes.keys())
    todo=list(keep)
    while todo:
        x=todo.pop()
        for a in nodes[x]:
            if a>=1024 and a not in keep:keep.add(a);todo.append(a)
    mapping={i:i for i in range(1024)};layers=[];i=1024
    for layer in levels:
        row=[]
        for a,b in layer:
            if i in keep:
                require(a in mapping and b in mapping)
                mapping[i]=len(mapping)
                row.append((mapping[a],mapping[b]))
            i+=1
        if row:layers.append(row)
    new=expand(g,layers)
    require(len(new)==len(mapping) and all(old[i]==new[j] for i,j in mapping.items()))
    return layers,[[i,mapping[i]] for i in sorted(keep)],sorted(nodes.keys()-keep)

def evaluate(root,g,levels,initial,learn,hold):
    require(levels[:len(initial)]==initial)
    before=bank(g,levels)
    count=sum(map(len,levels));old_count=sum(map(len,initial))
    ids=set(range(1024,1024+count))
    # Keep newly learned roots and their complete inherited dependency closure.
    # Other candidates remove leaves individually; no descendant can be orphaned.
    used={x for layer in levels for pair in layer for x in pair if x>=1024}
    leaves=sorted(ids-used)
    proposals=[("new_roots",set(range(1024+old_count,1024+count)))]
    proposals.extend((f"drop_leaf_{i}",ids-{i}) for i in leaves[:4])
    fixed,_=measure(root,before,learn);exact=1
    trials=[];seen={sha(before)};best=(fixed,"full",before,[[i,i] for i in sorted(ids)],[])
    for label,roots in proposals:
        layers,mapping,removed=compact(g,levels,roots);b=bank(g,layers);h=sha(b)
        if h in seen:continue
        seen.add(h)
        cost,archive=measure(root,b,learn);exact+=1
        trials.append({"policy":label,"cost":cost,"gain":fixed-cost,"bank_bytes":len(b),
          "bank_sha256":h,"archive_sha256":archive,"removed_ids":removed})
        if cost<best[0]:best=(cost,label,b,mapping,removed)
    cost,label,b,mapping,removed=best
    held,archive=measure(root,b,hold);exact+=1
    require(bank(g,levels)==before)
    return b,{"policy":label,"training_gain":fixed-cost,"original_bank_bytes":len(before),
        "compact_bank_bytes":len(b),"bank_sha256":sha(b),"source_bank_sha256":sha(before),
        "retained_id_translation":mapping,"removed_canonical_ids":removed,
        "holdout_cost":held,"holdout_archive_sha256":archive,"trials":trials,
        "exact_codec_replays":exact,"original_catalog_retained":True,
        "old_archives_require_original_bank":True,"translation_decoder_required":False}
