# Handling long news articles

## Committee comment
A lengthy news article must not be represented only by its top and bottom parts.

## Position before this change
The GPU development runner used only the news **title** for relevance. The article body was not used.

## Method
1. Split the whole article into ordered chunks of at most 150 words (sentence boundaries where possible). Every word belongs to one chunk.
2. Group the chunks into at most six contiguous segments, matching the six prose records allowed.
3. Rank paper prose records for each segment with a BM25-style lexical score (title as a small bonus, results sections break ties).
4. Select records round-robin, so each segment gets one before any segment gets a second.
5. Keep the existing budgets: 6 whole records, 12,000 characters. Log which segment selected which record.

The news article guides retrieval only. It is not evidence and is not added to the generation prompt.

## Validation
Retrieval policies compared on the same cases: `title_only`, `head_tail` (first and last 150 words) and `full_news`.

1. **Diagnostic (no annotation):** share of start, middle and end chunks whose best-matching paper passage was retrieved. It uses the retrieval scorer, so it favours `full_news` by construction. Report it only as a check that the mechanism works.
2. **Evaluation (needs annotation):** important numerical finding coverage K/N against the independent inventory, reported separately for short and long articles. Also record where in the article each finding is mentioned (start, middle, end).
3. Choose the "long article" word limit from the development/validation length distribution and fix it before testing. The default of 600 words is a placeholder.

## Limitations
- Lexical matching misses paraphrases; the proposal's sentence-embedding retriever is not yet implemented.
- With six evidence slots, a very long article has several chunks per segment, and not every detail can be represented.
- The summary still holds at most four candidate claims in 80-120 words.
- No claim of improved summary quality is made until evaluation 2 is complete.
