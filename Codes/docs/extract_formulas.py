import os
import re

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Final Document', 'ieee_base_paper.txt'), 'r', encoding='utf-8') as f:
    text = f.read()

# Search for equations and parameter alpha
matches = re.finditer(r'(?:Formula|Equation|\(\d+\)|alpha|threshold|Hungarian|bipartite|weight)', text, re.IGNORECASE)
lines = text.split('\n')
for i, l in enumerate(lines):
    if any(k in l.lower() for k in ['hungarian', 'threshold \u03b1', 'threshold alpha', 'sim(', 'sim_orig', 'sim_patch', 'alpha=', '\u03b1 =', 'aggregate']):
        start = max(0, i-2)
        end = min(len(lines), i+3)
        print(f"--- Line {i} ---")
        for j in range(start, end):
            print(lines[j])
