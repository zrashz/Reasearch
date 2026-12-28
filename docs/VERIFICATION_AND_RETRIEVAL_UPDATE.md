# Verification and retrieval update

## Anchor policy (`--anchor-policy`)
- `all` (default, unchanged): every cited prose record needs a matching sentence that entails the claim.
- `any`: at least one cited record supports the claim and none contradicts it. Records that do not support it are listed as `unsupporting_ids`. A record without a lexically matching sentence is not checked for contradiction.

`any` is a candidate. Compare both on development cases only, check the newly accepted claims by hand, discuss with the supervisor, then freeze one before testing. More accepted claims is not by itself an improvement.

`replay_anchor_policy.py` shows, from a saved run, how many decisions failed because only some citations lacked a matching sentence.

## Sentence-embedding retrieval (`--retriever sentence-t5`)
Proposal method 5 (Sentence-T5), on CPU, with the same full-article segmentation. Development candidate; compare with `lexical` before freezing.

## GPU memory
Each stage event records peak allocated and reserved GPU bytes, including loaded weights. CPU memory is not recorded.

## Not solved
General numerical and scope verification is still unavailable. Those claims are withheld.
