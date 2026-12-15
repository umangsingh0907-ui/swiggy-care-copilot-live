# Care Copilot demo

Upload the entire ordersapp folder to the live project. Keep the original assignment separate.

## Render

- Root Directory should be ordersapp
- Build Command should be pip install -r requirements-live.txt && python download_model.py
- Start Command should be uvicorn live:app --host 0.0.0.0 --port $PORT
- Health check path is /health
- Set PYTHON_VERSION to 3.12.10 and both OPENBLAS_NUM_THREADS and OMP_NUM_THREADS to 1.
- Set ADMIN_KEY to a unique random 32-character secret in Render only. Never commit this value. Admin is disabled without a key of at least 16 characters.
- Optional DATABASE_URL should be the private PostgreSQL connection string with SSL. Check /db-status after deploying. The 4000 synthetic orders are separate from new demo_orders. Without PostgreSQL, order data uses temporary local SQLite and chat uses memory. Restarting or redeploying may erase these. IDs can restart on a fresh database.

## Try it

Place an order. Save the ID. Use Admin to dispatch it, then mark delivered with total minutes equal to the promised time plus 60. Switch to My orders and open Support. Expect 100 INR demo credit. Try a ticket and enter its resolution in Admin. Random orders simulate completed deliveries. No checkout, real food, tracking GPS or money transfers occur.

Use fake data only. Access depends on the browser cookie, not a customer account. Losing the cookie loses access. Order data including ticket text is retained until database cleanup. Only one active ticket per order is supported. Keep admin access private. This classroom demo lacks production controls like rate limits and user accounts.

## Local verification

Use Python 3.12 and the build command above. Install httpx==0.27.0 for tests. Run python verify_orders.py. Run uvicorn live:app locally on localhost. The verification script uses a temporary SQLite file.
