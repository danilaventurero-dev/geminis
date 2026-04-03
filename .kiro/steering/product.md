# Product Overview

Value Betting system for football sports betting.

## Purpose

Automated system that identifies value betting opportunities using predictive models based on Expected Goals (xG) and statistical analysis.

The system does not aim to predict exact outcomes, but to detect situations where the model probability exceeds the implied probability of the market (positive expected value).

---

## Core Pipeline (Critical Contract)

The system follows a strict and ordered pipeline:

1. Data ingestion
2. xG estimation
3. Probability simulation (Poisson)
4. Calibration
5. Market comparison
6. Pick selection
7. Persistence & reporting

### Rules

- Each stage has a single responsibility.
- Responsibilities must not be mixed across stages.
- Calibration must never be skipped or implicitly embedded.
- Pick selection must always use calibrated probabilities.
- Any change must explicitly declare which stage it affects.

Breaking this pipeline is considered a critical design error.

---

## Target Users

- System operator who runs synchronization, generates picks, and evaluates performance.
- Technical analyst who reviews, validates, or improves the model and pipeline.

---

## Key Features

1. **Automated Data Synchronization**
   - Integration with football APIs
   - Fixtures, results, and odds updates

2. **xG Predictive Model**
   - Expected Goals calculation per team
   - Match simulation using Poisson distribution

3. **Calibration Layer**
   - Probability adjustment (e.g. Platt scaling)
   - Validation using metrics such as Brier Score
   - Correction of model probability inflation

4. **Value Bet Detection**
   - Multiple goal line analysis
   - Edge and expected value calculation
   - Best pick selection per match based on defined rules

5. **Backtesting System**
   - Historical validation of the model
   - Performance metrics (ROI, hit rate, etc.)
   - Comparison between model versions

6. **Unified CLI**
   - Single entry point (`cli.py`)
   - Commands: sync, predict, performance, backtest

---

## Product Principles

- Explainability over unnecessary complexity  
- Reproducibility over ad-hoc decisions  
- Measurable improvement over intuition  
- Versioned evolution over silent behavioral drift  
- Controlled risk over uncontrolled pick volume  

---

## System Risks

The system is sensitive to:

- Small sample sizes
- Inflated probabilities without calibration
- False edge due to incorrect market interpretation
- Incomplete or outdated odds data
- Overfitting to historical data
- Hidden coupling between pipeline stages

### Risk Handling Rules

- Never trust probabilities without calibration review
- Always consider sample size before validating changes
- Edge must not be interpreted in isolation
- Data quality issues must be explicitly acknowledged

---

## Change Discipline

Any change affecting:

- probability generation  
- calibration  
- edge / expected value  
- pick selection  

must define:

1. What is changing
2. Why the change is necessary
3. Expected impact on outputs
4. How the change will be validated
5. Whether model versioning is required
6. Rollback strategy if performance degrades

Silent behavioral changes are not allowed.

---

## Non-Goals

This system does not aim to:

- be a live betting platform  
- replace statistical validation with intuition  
- maximize pick volume without quality control  
- operate as a black-box system  
- introduce untracked or undocumented changes  

---

## Daily Workflow

```bash
# 1. Update results
py cli.py sync --update-results

# 2. Generate picks
py cli.py predict --high-confidence

# 3. Evaluate performance
py cli.py performance