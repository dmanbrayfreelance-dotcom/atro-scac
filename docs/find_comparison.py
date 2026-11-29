with open(r'c:\Users\Welcome\Desktop\Final Projects\Govardhan\Code Files\docs\ieee_base_paper.txt', 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('ComparativeAnalysisWithOtherAdvancedTools')
if idx != -1:
    print(text[idx:idx+3500])
