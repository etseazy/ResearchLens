# ResearchLens Evaluation Framework

A minimal, reproducible benchmarking framework for measuring retrieval and ranking quality.

## Purpose

Evaluate how well ResearchLens retrieves and ranks relevant document chunks for research queries. Use this to:
- Benchmark a version of ResearchLens against your own manually prepared test set
- Compare different versions/configurations
- Track improvements over time

## Metrics

Three standard IR metrics are computed:

### 1. Recall@K
Fraction of relevant chunks appearing in the top K results.

```
Recall@K = |{relevant chunks in top K}| / |{all relevant chunks}|
```

- Range: 0-1
- 1.0 = all relevant chunks retrieved in top K
- 0.0 = no relevant chunks in top K

### 2. MRR (Mean Reciprocal Rank)
Rank of the first relevant chunk (across all results).

```
MRR = 1 / rank_of_first_relevant_chunk
```

- Range: 0-1
- 1.0 = first result is relevant
- 0.0 = no relevant results

### 3. NDCG@K (Normalized Discounted Cumulative Gain)
Ranking quality accounting for position and binary relevance.

```
NDCG@K = DCG@K / IDCG@K
```

Where DCG discounts by log2(rank+1) — relevant items at higher ranks contribute more.

- Range: 0-1
- 1.0 = perfect ranking (all relevant items at top, sorted by relevance)
- 0.0 = no relevant items in top K

## Dataset Format

Provide a JSON file with queries and ground-truth relevant chunks:

```json
[
  {
    "query": "how can we reduce memory cost of model inference",
    "relevant_chunk_ids": ["chunk_abc123", "chunk_def456"]
  },
  {
    "query": "what is sparse attention",
    "relevant_chunk_ids": ["chunk_ghi789", "chunk_jkl012"]
  }
]
```

**Required fields:**
- `query` (string): The research query
- `relevant_chunk_ids` (array of strings): Chunk IDs known to be relevant to this query

**Optional fields:**
- `query_id` (string): Unique ID for the query (auto-generated if omitted)

**Where to get chunk IDs:**
1. Index your papers: `python run_phase2.py build`
2. Query the system: `python run_phase5.py ask "your query"`
3. Look at the returned chunks and note their `chunk_id`
4. Manually verify which chunks are actually relevant
5. Add them to your evaluation dataset

## Running Evaluation

### Basic Usage

```bash
python eval_benchmark.py path/to/eval_dataset.json
```

Example:
```bash
python eval_benchmark.py eval_dataset_example.json
```

### With Output Saving

```bash
python eval_benchmark.py eval_dataset_example.json --output results.json
```

### Advanced Options

```bash
python eval_benchmark.py \
    eval_dataset_example.json \
    --index-dir indexing/output \
    --top-k 20 \
    --k-values 1 5 10 \
    --output results_run_1.json
```

**Options:**
- `--index-dir`: Path to ResearchLens index (default: `indexing/output`)
- `--top-k`: Number of results to retrieve for each query (default: 20)
- `--k-values`: K values for Recall@K and NDCG@K (default: 1 5 10)
- `--output`: Save results to JSON file
- `--quiet`: Suppress verbose output

## Output Format

**Console output:**
```
[1/5] Evaluating: how can we reduce memory cost of model inference...
  → Recall@1=0.500, Recall@5=1.000, MRR=0.500

[2/5] Evaluating: what is sparse attention...
  → Recall@1=1.000, Recall@5=1.000, MRR=1.000

...

======================================================================
AGGREGATE RESULTS
======================================================================
recall@1_mean         : 0.7000 (±0.2236)
recall@5_mean         : 0.9000 (±0.1414)
recall@10_mean        : 0.9500 (±0.0707)
mrr_mean              : 0.8500 (±0.2236)
ndcg@1_mean           : 0.7000 (±0.2236)
ndcg@5_mean           : 0.8500 (±0.2180)
ndcg@10_mean          : 0.8750 (±0.2062)
```

**JSON output** (with `--output results.json`):
```json
{
  "per_query": [
    {
      "query_id": "q1",
      "query_text": "how can we reduce memory cost of model inference",
      "recall@1": 0.5,
      "recall@5": 1.0,
      "recall@10": 1.0,
      "mrr": 0.5,
      "ndcg@1": 0.5,
      "ndcg@5": 1.0,
      "ndcg@10": 1.0
    },
    {
      "query_id": "q2",
      "query_text": "what is sparse attention",
      "recall@1": 1.0,
      "recall@5": 1.0,
      "recall@10": 1.0,
      "mrr": 1.0,
      "ndcg@1": 1.0,
      "ndcg@5": 1.0,
      "ndcg@10": 1.0
    }
  ],
  "aggregate": {
    "recall@1_mean": 0.75,
    "recall@1_std": 0.25,
    "recall@1_count": 2,
    "recall@5_mean": 1.0,
    "recall@5_std": 0.0,
    "recall@5_count": 2,
    ...
  }
}
```

## Comparing Results

To compare two runs:

```bash
# Run 1: baseline
python eval_benchmark.py eval_dataset.json --output results_baseline.json

# Run 2: after some change
python eval_benchmark.py eval_dataset.json --output results_v2.json
```

Then compare the aggregate metrics in the JSON files:

```python
import json

with open("results_baseline.json") as f:
    baseline = json.load(f)

with open("results_v2.json") as f:
    v2 = json.load(f)

# Compare
for metric in ["recall@5_mean", "mrr_mean", "ndcg@5_mean"]:
    b = baseline["aggregate"].get(metric, 0)
    v = v2["aggregate"].get(metric, 0)
    diff = v - b
    pct = 100 * diff / b if b > 0 else 0
    print(f"{metric:20s}: {b:.4f} → {v:.4f} ({diff:+.4f}, {pct:+.1f}%)")
```

## Limitations

1. **Binary relevance only**: Current implementation treats chunks as relevant or not relevant (no partial relevance). If you have relevance scores, you can compute custom metrics using `ndcg_at_k(relevance_scores=...)` in `evaluation/metrics.py`.

2. **No interaction metrics**: Evaluation runs queries independently; doesn't measure multi-turn or context-dependent retrieval.

3. **Offline only**: Evaluation uses pre-prepared queries and ground truth, not real user interactions.

4. **Manual ground truth required**: You must manually label which chunks are relevant for each query. This is intentional — avoiding fabricated labels keeps results honest.

5. **Chunk-level evaluation**: Evaluates chunk retrieval, not full paper retrieval. Modify `evaluator.py` to evaluate by paper instead if needed.

## Extending the Framework

To add custom metrics or modify behavior:

1. **Custom metric**: Add to `evaluation/metrics.py`
2. **Custom scoring**: Modify `Evaluator.evaluate()` to compute additional metrics
3. **Different relevance model**: Pass `relevance_scores` dict to `ndcg_at_k()`
4. **Batch evaluation**: Extend `eval_benchmark.py` to run multiple datasets

## Example: Preparing Your First Evaluation Dataset

1. **Ingest your papers:**
   ```bash
   python run_phase1.py /path/to/my_paper.pdf
   python run_phase1.py /path/to/another_paper.pdf
   ```

2. **Build the index:**
   ```bash
   python run_phase2.py build
   ```

3. **Test queries manually:**
   ```bash
   python run_phase5.py ask "your research question"
   ```

4. **Note the chunk IDs** returned for each query. Look in the output:
   ```
   Evidence:
   [1] (chunk_abc123) - paper title: "..."
   ```

5. **Create eval_my_dataset.json:**
   ```json
   [
     {
       "query": "your research question",
       "relevant_chunk_ids": ["chunk_abc123", ...]
     }
   ]
   ```

6. **Run evaluation:**
   ```bash
   python eval_benchmark.py eval_my_dataset.json --output results.json
   ```

## No Generated Data

This evaluation framework does **not** come with:
- Synthetic queries
- Fabricated ground truth labels
- Generated evaluation data

You must provide your own queries and manually label relevant chunks. This preserves the integrity of your benchmarks.
