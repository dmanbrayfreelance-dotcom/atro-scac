import os
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Final Document', 'ieee_base_paper.txt'), 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('ComparativeAnalysisWithOtherAdvancedTools')
if idx != -1:
    print(text[idx:idx+3500])
