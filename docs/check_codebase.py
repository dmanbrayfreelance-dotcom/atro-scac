import os

backend_files = ['extractor.py', 'graph_builder.py', 'similarity_engine.py', 'storage.py', 'main.py']
for fname in backend_files:
    fpath = os.path.join(r'c:\Users\Welcome\Desktop\Final Projects\Govardhan\Code Files\astro-smart-contract-auditor\backend', fname)
    with open(fpath, 'r', encoding='utf-8') as f:
        code = f.read()
    print(f"File: {fname} | Lines: {len(code.splitlines())} | Size: {len(code)} bytes")
