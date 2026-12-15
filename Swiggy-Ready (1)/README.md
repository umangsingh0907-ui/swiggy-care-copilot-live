# Swiggy Care Copilot | Live demo

Independent student project using synthetic orders. Please avoid personal data.

[Deploy on Render](https://render.com/deploy?repo=https://github.com/umangsingh0907-ui/swiggy-care-copilot-live)

The free service uses quantized MiniLM and in-memory sessions. Sessions expire on restart or when capacity is reached. Model scores can differ from the full training version.

For local use, run these commands in a fresh Python 3.12 environment from the repository root.

```bash
pip install -r requirements-live.txt
python download_model.py
uvicorn live:app
```

Open http://localhost:8000 and try 'My order ORD000266 was late'. The original training pipeline uses requirements.txt in a separate environment.
