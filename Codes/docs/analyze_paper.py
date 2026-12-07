import re
import os

paper_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Final Document', 'ieee_base_paper.txt')
with open(paper_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Search for Table captions
print("=== TABLES IN BASE PAPER ===")
table_matches = re.finditer(r'(TABLE\s+[IVXLCDM]+[\s\S]*?)(?=\n\s*\n|\n[A-Z\s]{4,})', text)
for m in table_matches:
    header = m.group(1).strip().replace('\n', ' ')
    if len(header) < 200:
        print(" -", header)

# 2. Search for Algorithms
print("\n=== ALGORITHMS IN BASE PAPER ===")
algo_matches = re.finditer(r'(Algorithm\s+\d+[\s\S]*?)(?=\n\s*\n\s*\n|\n[A-Z\s]{4,})', text)
for m in algo_matches:
    header = m.group(1)[:150].strip().replace('\n', ' ')
    print(" -", header)

# 3. Look for Evaluation Numbers / Performance Results
print("\n=== EVALUATION RESULTS IN BASE PAPER ===")
eval_keywords = ['78.33%', 'AChecker', 'SpCon', 'CVE', 'dataset', 'recall', 'precision', 'F1', 'RQ1', 'RQ2', 'RQ3', 'RQ4', 'RQ5']
for kw in eval_keywords:
    matches = [m.start() for m in re.finditer(re.escape(kw), text, re.IGNORECASE)]
    print(f"Keyword '{kw}': {len(matches)} occurrences")
    for idx in matches[:2]:
        start = max(0, idx - 100)
        end = min(len(text), idx + 150)
        snippet = text[start:end].replace('\n', ' ')
        print(f"   Snippet: ...{snippet}...")

# 4. Search for Sections
print("\n=== SECTIONS ===")
section_pattern = re.compile(r'\n([I|V|X]+\.\s+[A-Z\s]{3,})\n')
for s in section_pattern.findall(text):
    print(" -", s.strip())
