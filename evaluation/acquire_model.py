"""Acquire a specific resolved public model revision; no credential required."""
import hashlib,json,os,shutil,sys
from pathlib import Path
from huggingface_hub import HfApi,hf_hub_download
repo="Qwen/Qwen2.5-0.5B-Instruct-GGUF"
name="qwen2.5-0.5b-instruct-q4_k_m.gguf"
info=HfApi().model_info(repo,token=False)
if not info.sha: raise RuntimeError("model revision unavailable")
src=hf_hub_download(repo_id=repo,filename=name,revision=info.sha,token=False)
dest=Path(sys.argv[1])/"model.gguf"
shutil.copyfile(src,dest)
with dest.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
print(json.dumps({"model":repo,"revision":info.sha,"filename":name,"sha256":digest,"bytes":dest.stat().st_size}))
