"""Development sentence selection. Scores are uncalibrated, never scientific approval."""
import re

STOP = set("the a an of in on for and or to is are was were with by as that this it its at from we our has have been be after show shows conclude potential based".split())
CAUTION = re.compile(r"\b(however|although|except|limited|limitation|uncertain|not|cannot|may|might|could|suggest|preliminary|but|whereas|rather than)\b", re.I)

def background(text):
    return bool(re.search(r"\b(play|plays) an? (important|essential|key) role\b", text, re.I))

def terms(text):
    return set(re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", text.lower())) - STOP


def relevant_cautions(claim, spans, selected_index):
    """Narrow lexical context screen, not complete semantic scope checking."""
    query = terms(claim)
    found = []
    for index, span in enumerate(spans):
        text = span["text"]
        has_caution = bool(CAUTION.search(text)) or bool(
            re.search(r"\bonly\b", text, re.I)
        )
        if not has_caution:
            continue

        overlap = len(query & terms(text)) / max(1, len(query))
        refers_back = (
            index == selected_index + 1
            and bool(re.match(
                r"\s*(?:However[,]?\s+|But\s+|Nevertheless[,]?\s+)?"
                r"(?:this|these|it|such)\b",
                text, re.I
            ))
        )

        if index == selected_index or overlap >= .35 or refers_back:
            found.append(dict(span))
    return found


def stem(word):
    """Very small suffix stripper so 'increases' and 'increased' match."""
    for suffix in ('ing', 'ed', 'es', 's'):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[:-len(suffix)]
            break
    return word[:-1] if word.endswith('e') and len(word) > 4 else word


def select_span(claim, paragraph, selection_policy='strict'):
    """'strict': one sentence, exact words (original rule).
    'two-sentence': word forms matched and a second sentence may be added.
    Both need 60% claim coverage and never use an NLI score to select."""
    if selection_policy not in ('strict','two-sentence'):raise ValueError('Unknown selection policy')
    words=terms if selection_policy=='strict' else (lambda text:{stem(w) for w in terms(text)})
    # Source offsets are exact. No NLI score participates in selection.
    bounds=[0]+[m.end() for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z])", paragraph)]+[len(paragraph)]
    spans=[]
    for start,end in zip(bounds,bounds[1:]):
        raw=paragraph[start:end]; left=len(raw)-len(raw.lstrip()); right=len(raw.rstrip())
        if raw.strip():spans.append({'start':start+left,'end':start+right,'text':raw.strip()})
    if not spans:return None
    query=words(claim)
    if not query:return None
    ranked=sorted(enumerate(spans),key=lambda p:(-len(query & words(p[1]['text']))/len(query),p[0]))
    i,chosen=ranked[0]; found=query & words(chosen['text']); coverage=len(found)/len(query)
    picked=[i]
    # Add a second sentence only if one is not enough and it brings two or more new claim words.
    if selection_policy=='two-sentence' and coverage < .60 and len(spans)>1:
        j=max((k for k in range(len(spans)) if k!=i),key=lambda k:(len((query-found) & words(spans[k]['text'])),-k))
        extra=(query-found) & words(spans[j]['text'])
        if len(extra)>=2:
            picked=sorted([i,j]); coverage=len(found|extra)/len(query)
    # Conservative lexical prerequisite, not semantic scope validation.
    if coverage < .60:return None
    neighbors=spans[max(0,picked[0]-1):min(len(spans),picked[-1]+2)]
    cautions=[]
    for k in picked:
        cautions+=[c for c in relevant_cautions(claim, spans, k) if c not in cautions]
    if len(picked)>1:
        chosen={'start':spans[picked[0]]['start'],'end':spans[picked[-1]]['end'],
                'text':' '.join(spans[k]['text'] for k in picked),'parts':[spans[k] for k in picked]}
    return {**chosen,'lexical_coverage':coverage,'context_start':neighbors[0]['start'],
            'context_end':neighbors[-1]['end'],'context':paragraph[neighbors[0]['start']:neighbors[-1]['end']],
            'context_caution':bool(cautions),
            'caution_spans':cautions,
            'selection_policy':selection_policy,
            'selection_method':'maximum lexical claim coverage, source-order tie break; before NLI'}

def check_text(claim, cited, score, anchor_policy='all', selection_policy='strict'):
    """anchor_policy 'all': every cited source must support (original rule).
    'any': one cited source must support and no cited source may contradict."""
    if anchor_policy not in ('all','any'):raise ValueError('Unknown anchor policy')
    records=[]
    if background(claim):
        return {'label':'Insufficient Evidence','reason':'Background-only wording; finding selection unavailable',
                'scores':records,'scientific_approval':False,'scope_verified':False}
    for eid,entry in cited.items():
        paragraph=entry['text']; selected=select_span(claim,paragraph,selection_policy)
        if selected is None:
            if anchor_policy=='any':
                records.append({'evidence_id':eid,'supported':False,'withheld_reason':'No adequate lexical source sentence'})
                continue
            return {'label':'Insufficient Evidence','reason':'No adequate lexical source sentence; scope unresolved',
                    'scores':records,'scientific_approval':False,'scope_verified':False}
        sentence_score=score(selected['text'],claim)
        context_score=score(selected['context'],claim)
        full_score=score(paragraph,claim)
        record={'evidence_id':eid,'source_span':selected,'uncalibrated_scores':sentence_score,
                'context_scores':context_score,'paragraph_scores':full_score}
        records.append(record)
        if any(x is None for x in (sentence_score,context_score,full_score)):
            record['supported']=False;record['unchecked']=True;record['withheld_reason']='Context exceeds 512 tokens; no silent truncation'
            continue
        contradicted=any(s.get('contradiction',0)>=.9 for s in (sentence_score,context_score,full_score))
        # When qualifiers occur anywhere in the source paragraph require full-context entailment too.
        caution_pass=not selected['context_caution'] or (context_score.get('entailment',0)>=.9 and full_score.get('entailment',0)>=.9)
        record['contradicted']=contradicted
        record['supported']=sentence_score.get('entailment',0)>=.9 and not contradicted and caution_pass
        record['withheld_reason']=None if record['supported'] else 'Support, contradiction, or contextual-qualifier checks unresolved'
    if anchor_policy=='all':
        supported=bool(records) and all(r.get('supported',False) for r in records)
    else:
        supported=(any(r.get('supported',False) for r in records)
                   and not any(r.get('contradicted',False) or r.get('unchecked',False) for r in records))
    scored=any('uncalibrated_scores' in r for r in records)
    return {'label':'Supported' if supported else 'Insufficient Evidence',
            'reason':'Development sentence entailment with context checks; uncalibrated, not scientific approval'
                     if scored else 'No adequate lexical source sentence; scope unresolved',
            'anchor_policy':anchor_policy,
            'supporting_ids':[r['evidence_id'] for r in records if r.get('supported')],
            'unsupporting_ids':[r['evidence_id'] for r in records if not r.get('supported')],
            'scores':records,'scientific_approval':False,'scope_verified':False,'independently_verified':False}
