from pathlib import Path
import os
ROOT=Path(__file__).resolve().parent
DATABASE=Path(os.environ.get('FASHION_DB',str(ROOT/'data'/'fashion.sqlite3')))
HOST='127.0.0.1'
PORT=int(os.environ.get('FASHION_PORT','8080'))
