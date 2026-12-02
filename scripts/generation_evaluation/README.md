# Generation Evaluation Scripts

This directory contains the model-call harness and the aggregation script for the generation-quality judgments.

## Files

- `judge_harness.py` runs the input-usage, fabrication, quotation, and lead tasks for GPT-5.4 and Gemini 3.1 Pro generations.
- `module3_aggregate.py` aggregates the per-article judgments of these two generation models and computes inter-rater agreement.

## Scope

The released fabrication judgments cover all six generation models. The input-usage, quotation, and lead judgments cover GPT-5.4 and Gemini 3.1 Pro generations. The six-model fabrication aggregates are supplied in `results/generation_evaluation/aggregates/`. The two-model aggregation command writes its own `aggregate_*.csv` files and replaces `irr_summary.csv` and `irr_summary.md`, so it must be run in a disposable copy of the repository.

The harness requires the human reference article texts and access to model APIs. These calls are not part of the offline analysis commands.

## Prompts and results

The prompts are in `prompts/generation_evaluation/`. The released judgments, aggregates, and call records are in `results/generation_evaluation/`.
