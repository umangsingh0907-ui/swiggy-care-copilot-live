from huggingface_hub import hf_hub_download

for filename in ['tokenizer.json','onnx/model_quint8_avx2.onnx']:
    hf_hub_download('sentence-transformers/all-MiniLM-L6-v2', filename, local_dir='runtime_model',revision='1110a243fdf4706b3f48f1d95db1a4f5529b4d41')
