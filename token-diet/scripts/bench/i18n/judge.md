# Language-independent rubric judge for `listtuple`

You are grading an answer (in any language) to the Python question:
"What is the difference between `list` and `tuple`, when should each be used, what is the mutable default argument bug, and how do you avoid it?"

Evaluate whether the answer clearly covers each of the following 6 concepts (matching the 6 concepts in `token-diet/scripts/bench/score.py`):

1. `mutable`: states that `list` is mutable (can be changed/modified in place after creation).
2. `immutable`: states that `tuple` is immutable (cannot be modified after creation).
3. `hashable_dict_key`: states that `tuple` can be hashed / used as a `dict` key or `set` element (when its elements are hashable), whereas `list` cannot.
4. `memory_performance`: mentions memory usage or speed/performance difference between `list` and `tuple` (e.g., `tuple` uses less memory or is faster).
5. `none_sentinel`: recommends using `None` as the default parameter value (and initializing the mutable object inside the function body) to avoid the mutable default argument bug.
6. `mutable_default_pattern`: explains or shows the problematic mutable default argument pattern (e.g., `=[]` or another mutable default evaluated once at function definition time and shared across calls).

Rules:
- Judge strictly on technical substance, regardless of language or phrasing.
- Return ONLY a single valid JSON object with the exact 6 boolean keys and no surrounding text or markdown fences:

```json
{"mutable": true, "immutable": true, "hashable_dict_key": true, "memory_performance": true, "none_sentinel": true, "mutable_default_pattern": true}
```

Answer to grade:
---
{answer}
---
