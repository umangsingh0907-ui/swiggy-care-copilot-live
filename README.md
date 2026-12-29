# Swiggy Care Copilot · Web app

**[Open live demo · UGP3ICE ↗](https://swiggy-care-copilot-live-1.onrender.com)** · [Run locally](#run-locally)

**Food delivery support simulator** · FastAPI · PostgreSQL · ONNX Runtime · JavaScript

Render may take about a minute to wake up. The hosted demo opens on the **UGP3ICE** sign-in page. New visitors can choose **New here? Create account**. Use a unique demo password because the app has no password recovery.

Place a simulated order, track its progress and ask for help in the same browser. The app uses [TF-IDF and logistic regression](ordersapp/live_text.py) for ticket routing and a policy handbook to answer support questions.

[Order interface](ordersapp/index.html) · [API routes](ordersapp/app.py) · [Training and evaluation](https://github.com/umangsingh0907-ui/swiggy-care-copilot)

[![UGP3ICE menu, order tracking and support chat](https://raw.githubusercontent.com/umangsingh0907-ui/umangsingh0907-ui/main/inside.svg)](https://swiggy-care-copilot-live-1.onrender.com/)

<details>
<summary>Hosted demo screenshots · Sign in and create an account</summary>

![UGP3ICE sign-in and registration screens](https://raw.githubusercontent.com/umangsingh0907-ui/umangsingh0907-ui/main/demo.svg)

</details>

## Database design

I designed and implemented the PostgreSQL database for Swiggy Care Copilot. The order app keeps the original dataset separate from orders that visitors place, so a demo session leaves the training examples intact.

| Table | Purpose | Implementation |
| --- | --- | --- |
| `care_orders` | Load 4,000 synthetic orders and look up an order by ID | [Bulk import and row count check](ordersapp/care_db.py) |
| `demo_orders` | Track new orders, delivery state, issues and ratings | [Index on owner and creation time](ordersapp/orders.py) |
| `demo_counter` | Allocate IDs for new demo orders | [Order creation](ordersapp/orders.py) |
| `care_chats` | Save the latest 12 history entries per session as JSONB | [Conversation storage](ordersapp/care_db.py) |

When a conversation opens, the app removes chats inactive for more than 24 hours. A transaction lock keeps simultaneous updates to the same conversation in sequence.

## Try the order flow locally

1. Start the order app using the commands below and open [the local storefront](http://127.0.0.1:8000/).
2. Choose a dish under **Menu**, click **Place demo order** and copy its order ID.
3. Open **Support** and ask about that order. Try *“What should I do if an item is missing?”*
4. Open [the API explorer](http://127.0.0.1:8000/docs) to inspect the order, chat and ticket routes.

Use fictional details. This is an independent student simulation with no real purchases.

## Run locally

From the repository root, activate a Python 3.12 virtual environment and run these commands. The model download needs internet access.

```bash
cd ordersapp
python -m pip install -r requirements-live.txt
python download_model.py
python -m uvicorn live:app --host 127.0.0.1 --port 8000
```

By default, [demo orders](ordersapp/orders.py) use a local SQLite file. For PostgreSQL storage, set `DATABASE_URL` in the environment before startup. Check [database status](http://127.0.0.1:8000/db-status) to see whether the [database integration](ordersapp/care_db.py) is enabled.

## Which folder should I use?

| Starting directory | Entry point | What it serves |
| --- | --- | --- |
| [ordersapp/](ordersapp/) | [live:app](ordersapp/live.py) | Storefront, order tracking, chat history and support tools |
| Repository root | [live:app](live.py) | Standalone support interface and prediction tools |
| Repository root | [app:app](app.py) | API only |

The root [Render configuration](render.yaml) starts the standalone interface. To serve the storefront, set the service root to `ordersapp` and run the install, model download and start commands there. On Render, bind Uvicorn to `0.0.0.0` and use `--port $PORT`.

## Training reference

The following notes document the original training environment and its results. The web app uses a quantized model. For the full training workflow, see the [model repository](https://github.com/umangsingh0907-ui/swiggy-care-copilot).

## Versions used
- Python: `3.10.4`
- pandas: `2.2.3`
- NumPy: `1.26.4`
- scikit-learn: `1.4.2`
- XGBoost: `2.0.3`
- PyTorch: `2.2.2+cpu`
- FastAPI: `0.111.0`
- Uvicorn: `0.29.0`
- joblib: `1.4.2`

## Results summary
| Component | Metric | Result |
| --- | --- | --- |
| Part B Champion (XGBoost (Tuned)) | Test ROC AUC / F1 (threshold 0.5) | 0.7728 / 0.3462 |
| Part B Cost-Optimal Threshold | `RISK_THRESHOLD` / Test Cost | 0.2 / INR 6660 |
| Part C Classifier 1 (TF-IDF + LR) | Test Macro-F1 | 0.9500 |
| Part C Classifier 2 (MiniLM + MLP) | Test Macro-F1 | 0.9779 |
| Part D Section Chunker (Semantic) | Hit@1 / Hit@3 | 10/12 / 11/12 |
| Part D Fixed-Size 200-char | Hit@1 / Hit@3 | 10/12 / 11/12 |
| Part D Keyword Baseline | Hit@1 / Hit@3 | 5/12 / 8/12 |

## Model card
- **Intended use:** Proactive flagging of food-delivery orders likely to result in a refund request, automated ticket queue routing, and policy-grounded care assistance.
- **Data:** Synthetic dataset generated deterministically by `src/generate_data.py` (`SEED = 2604`); 4,000 unique orders (10.675% refund rate), 900 tickets across 6 categories, and 12 care policies. No real customer data is used.
- **Metrics:** Test ROC AUC = `0.7728`, Precision = `0.9474`, Recall = `0.2118`, F1 = `0.3462`; cost-optimal `RISK_THRESHOLD = 0.2`.
- **Fairness findings:** Evaluated across `city_tier` (`Metro`: n=634, pos=67, recall=0.4179; `Tier-2`: n=166, pos=18, recall=0.5556). Gaps are indicative only due to small Tier-2 positive count.
- **Known limitations:** Synthetic data generation; Part A imputation/IQR and Part B segmentation are computed on all rows by design; `RISK_THRESHOLD` was selected on the test-set cost table; `mock_llm` is deterministic and rule-bounded.
- **Human oversight rule:** Per Policy P12, any order flagged as high refund risk (`risk_probability >= 0.2`) must be reviewed by a human care executive before any automatic rejection.

## Monitoring and retraining
1. **Refund rate drift:** Monitor weekly actual `refund_requested` rate; trigger retraining if it shifts by more than ±2.5 percentage points from the 10.675% baseline.
2. **Delivery delay distribution:** Monitor median and 95th-percentile `delay_min`; trigger retraining if p95 delay shifts by >15 minutes or seasonal weather patterns change.
3. **Ticket category mix:** Monitor weekly proportions across the 6 ticket categories; trigger classifier retraining if any category share shifts by >10% or low-confidence (`<0.55`) predictions exceed 15%.

## Versioning
- **Git-tracked:** Source code (`src/`, `app.py`), `requirements.txt`, `prompts/`, `docs/`, `README.md`, and `models/model_registry.md`.
- **DVC / data-model version control:** Large/binary data and serialized artifacts (`data/raw/`, `data/processed/`, `models/*.pkl`, `models/*.pt`).
- **Why code alone is insufficient:** A trained model depends on the exact training data snapshot, preprocessing statistics, and library versions; without versioning the dataset and artifacts together, re-running code on updated data produces a different model.

## Responsible AI checklist
1. **Data representativeness:** Met (`docs/data_audit.md` and `docs/eda_findings.md` document all cities, tiers, and synthetic distributions).
2. **Missing data and outliers handled:** Met (`src/data.py` and `docs/data_audit.md` impute missing values with median and flag IQR outliers).
3. **Bias evaluated on all groups:** Met (`docs/modelling_report.md` Section 8 evaluates demographic parity, recall, and precision across `Metro` and `Tier-2`).
4. **Stability under cross-validation:** Met (`docs/modelling_report.md` Section 4 reports 5-fold stratified CV mean and std).
5. **Explainability:** Met (`docs/modelling_report.md` Section 7 reports L1/L2 sparsity, RF impurity, and permutation importance).
6. **Privacy:** Met (100% synthetic data from `src/generate_data.py`; zero real PII or hard-coded secrets).
7. **Human oversight for high-risk decisions:** Met (Model card above and Policy P12 mandate human review before automatic rejection).
8. **Continuous monitoring:** Met (Monitoring and retraining triggers defined in `README.md` above).
