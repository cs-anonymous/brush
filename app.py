"""Start Brush Studio with `python app.py`."""
import os
from src.studio.server import create_app

app=create_app()

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host=os.getenv("BRUSH_HOST","127.0.0.1"),port=int(os.getenv("PORT","7860")))
