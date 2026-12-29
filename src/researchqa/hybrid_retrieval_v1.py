"""Combined lexical and semantic passage ranking (proposal method 5).

Reciprocal rank fusion: the two scorers use different scales, so only their
ranks are combined. No weights are tuned.
"""
from researchqa.news_coverage_v1 import make_scorer

K = 60  # usual reciprocal rank fusion constant; a development setting


def make_hybrid_factory(semantic_factory, lexical_factory=make_scorer):
    def factory(rows):
        lexical, semantic = lexical_factory(rows), semantic_factory(rows)
        cache = {}

        def fused(query):
            total = [0.0] * len(rows)
            for scorer, positive_only in ((lexical, True), (semantic, False)):
                values = [scorer(query, i) for i in range(len(rows))]
                order = sorted(range(len(rows)), key=lambda i: (-values[i], i))
                for rank, i in enumerate(order, 1):
                    # A passage sharing no word with the query gets no lexical vote.
                    if not positive_only or values[i] > 0:
                        total[i] += 1 / (K + rank)
            return total

        def score(query, index):
            if query not in cache:
                cache[query] = fused(query)
            return cache[query][index]
        return score
    return factory
