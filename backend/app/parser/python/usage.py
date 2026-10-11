from pathlib import Path

import app.parser.python

from app.parser.python.parser import PythonParser

manager = PythonParser()

symbols = manager.parse(

    Path("main.py")
)

for symbol in symbols:

    print(symbol)