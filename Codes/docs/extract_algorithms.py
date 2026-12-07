import os
import re

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Final Document', 'ieee_base_paper.txt'), 'r', encoding='utf-8') as f:
    text = f.read()

# Let's search for "Algorithm" and capture surrounding lines
pos = 0
while True:
    idx = text.find('Algorithm', pos)
    if idx == -1:
        break
    print("="*60)
    print(text[idx:idx+1200])
    pos = idx + 1200
