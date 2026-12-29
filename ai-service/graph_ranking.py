import unicodedata

from graph_semantics import (
    _FILLER_BIGRAMS, _VECTOR_NOISE_FLOOR, _cjk_bigrams,
    _canonicalize_text_entities, _idf_map, _meaningful_terms, canonicalize_entity,
    cosine_similarity, semantic_vector,
)

def _score_edges(edges,query):
    q_raw=unicodedata.normalize("NFKC",str(query or "")).strip().lower()
    q_canon=_canonicalize_text_entities(q_raw).lower()
    terms=_meaningful_terms(q_raw)|_meaningful_terms(q_canon)
    q_bigrams=(_cjk_bigrams(q_raw)|_cjk_bigrams(q_canon))-_FILLER_BIGRAMS
    if (not terms and not q_raw and not q_bigrams) or not edges:
        return [(edge,1.0) for edge in edges[:64]]
    q_vec=semantic_vector(q_canon or q_raw)
    edge_data=[]
    for edge in edges:
        raw_src=str(edge.get("source",""))
        raw_rel=str(edge.get("relation",""))
        raw_tgt=str(edge.get("target",""))
        src=unicodedata.normalize("NFKC",raw_src).lower()
        rel=unicodedata.normalize("NFKC",raw_rel).lower()
        tgt=unicodedata.normalize("NFKC",raw_tgt).lower()
        src_c=canonicalize_entity(raw_src).lower()
        tgt_c=canonicalize_entity(raw_tgt).lower()
        combined=f"{src} {src_c} {rel} {tgt} {tgt_c}"
        full_vec=semantic_vector(f"{src_c or src} {rel} {tgt_c or tgt}")
        rel_vec=semantic_vector(rel) if rel else None
        edge_data.append((
            src,src_c,rel,tgt,tgt_c,
            _meaningful_terms(combined),
            _cjk_bigrams(combined)-_FILLER_BIGRAMS,
            full_vec,rel_vec,
        ))
    term_idf=_idf_map([item[5] for item in edge_data])
    bi_idf=_idf_map([item[6] for item in edge_data])
    total_term_w=sum(term_idf.get(t,1.0) for t in terms) or 1.0
    scores=[]
    for idx in range(len(edges)):
        src,src_c,rel,tgt,tgt_c,edge_terms,edge_bi,full_vec,rel_vec=edge_data[idx]
        exact=0.0
        for qv in ({q_raw,q_canon}-{""}):
            if qv in src or qv in tgt or qv in src_c or qv in tgt_c:
                exact=max(exact,2.0)
        if (src and (src in q_raw or src in q_canon)) or (src_c and (src_c in q_raw or src_c in q_canon)):
            exact+=1.5
        if (tgt and (tgt in q_raw or tgt in q_canon)) or (tgt_c and (tgt_c in q_raw or tgt_c in q_canon)):
            exact+=1.5
        if rel and (rel in q_raw or rel in q_canon):
            exact+=0.8
        matched=terms.intersection(edge_terms)
        overlap=len(matched)
        coverage=overlap/max(1,len(terms)) if terms else 0.0
        term_idf_ratio=sum(term_idf.get(t,1.0) for t in matched)/total_term_w if matched else 0.0
        matched_bi=q_bigrams.intersection(edge_bi)
        bi_idf_sum=sum(bi_idf.get(b,1.0) for b in matched_bi)
        bi_coverage=len(matched_bi)/max(1,len(q_bigrams)) if q_bigrams else 0.0
        lexical=exact+coverage*1.5+term_idf_ratio*1.0+0.1*overlap+bi_idf_sum*0.45+bi_coverage*1.2
        full_sim=max(0.0,cosine_similarity(q_vec,full_vec))
        rel_sim=max(0.0,cosine_similarity(q_vec,rel_vec)) if rel_vec else 0.0
        best_sim=max(full_sim,rel_sim)
        if lexical<=1e-9 and best_sim<_VECTOR_NOISE_FLOOR:
            scores.append(0.0)
        else:
            vec_score=full_sim*3.2+rel_sim*1.2 if best_sim>=_VECTOR_NOISE_FLOOR else 0.0
            scores.append(lexical+vec_score)
    ranked=sorted(range(len(edges)),key=lambda i:scores[i],reverse=True)
    return [(edges[i],scores[i]) for i in ranked]

def rank_edges(edges,query):
    if not edges:
        return []
    q=unicodedata.normalize("NFKC",str(query or "")).strip()
    if not q:
        return edges[:64]
    return [edge for edge,_ in _score_edges(edges,query)[:64]]

def rank_communities(groups,query,limit=6):
    q_raw=unicodedata.normalize("NFKC",str(query or "")).strip().lower()
    q_canon=_canonicalize_text_entities(q_raw).lower()
    terms=_meaningful_terms(q_raw)|_meaningful_terms(q_canon)
    q_bigrams=(_cjk_bigrams(q_raw)|_cjk_bigrams(q_canon))-_FILLER_BIGRAMS
    if (not terms and not q_bigrams and not q_raw) or not groups:
        return groups[:limit]
    q_vec=semantic_vector(q_canon or q_raw)
    tokenized=[]
    bigrams=[]
    vecs=[]
    for g in groups:
        raw_sum=str(g.get("summary",""))
        summary=unicodedata.normalize("NFKC",raw_sum).lower()
        summary_c=_canonicalize_text_entities(raw_sum).lower()
        combined=f"{summary} {summary_c}"
        tokenized.append(_meaningful_terms(combined))
        bigrams.append(_cjk_bigrams(combined)-_FILLER_BIGRAMS)
        vecs.append(semantic_vector(summary_c or summary))
    term_idf=_idf_map(tokenized)
    bi_idf=_idf_map(bigrams)
    def score(idx):
        g_terms=tokenized[idx]
        g_bi=bigrams[idx]
        matched=terms.intersection(g_terms)
        matched_bi=q_bigrams.intersection(g_bi)
        term_score=0.0
        if matched:
            idf_sum=sum(term_idf.get(t,1.0) for t in matched)
            jaccard=len(matched)/max(1,len(terms.union(g_terms)))
            coverage=len(matched)/max(1,len(terms))
            term_score=idf_sum*(0.7+0.3*coverage)+jaccard
        bi_score=0.0
        if matched_bi:
            bi_idf_sum=sum(bi_idf.get(b,1.0) for b in matched_bi)
            bi_jaccard=len(matched_bi)/max(1,len(q_bigrams.union(g_bi)))
            bi_coverage=len(matched_bi)/max(1,len(q_bigrams))
            bi_score=bi_idf_sum*(0.7+0.3*bi_coverage)+bi_jaccard
        lexical=term_score+0.8*bi_score
        sim=max(0.0,cosine_similarity(q_vec,vecs[idx]))
        if lexical<=1e-9 and sim<_VECTOR_NOISE_FLOOR:
            return 0.0
        vec_score=sim*3.0 if sim>=_VECTOR_NOISE_FLOOR else 0.0
        return lexical+vec_score
    ranked=sorted(range(len(groups)),key=score,reverse=True)
    return [groups[i] for i in ranked[:limit]]

# Entities are versioned per document. Rejoin their canonical names rather than
# traversing physical Neo4j nodes across documents or tenants. Every frontier
# checks both endpoints, the relationship, and the current version independently.
# Filter before ORDER BY / LIMIT. Otherwise a page of malformed facts can crowd
# all usable seeds out of both the primary and the fallback query.
