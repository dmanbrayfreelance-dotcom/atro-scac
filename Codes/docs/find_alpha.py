import os
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Final Document', 'ieee_base_paper.txt'), 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('Parametertuning')
if idx != -1:
    print(text[idx:idx+2000])
else:
    print("Not found directly, searching 'tuning'...")
    for m in [m.start() for m in re.finditer('tuning', text, re.IGNORECASE)]:
        print(text[m-50:m+250])
