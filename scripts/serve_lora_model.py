#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微调模型 API 服务（OpenAI 兼容接口）
启动后可通过 http://localhost:8080/v1/chat/completions 调用

用法:
  python scripts/serve_lora_model.py
  # 然后在 config.json 中添加 "LoRA-Qwen3.5-4B" 指向 localhost:8080
"""
import json
import os
import sys
from pathlib import Path

if "CUDA_LIBS_FIXED" not in os.environ:
    _nvidia_base = "/mnt/samsung_990pro/LLaMA-Factory/venv/lib/python3.12/site-packages/nvidia"
    _paths = []
    for _sub in ["cusparselt/lib", "cudnn/lib", "nccl/lib", "cublas/lib", "cuda_runtime/lib", "cuda_nvrtc/lib", "curand/lib", "cuda_cupti/lib"]:
        _p = os.path.join(_nvidia_base, _sub)
        if os.path.isdir(_p):
            _paths.append(_p)
    if os.path.isdir("/usr/local/lib/ollama/mlx_cuda_v13"):
        _paths.append("/usr/local/lib/ollama/mlx_cuda_v13")
    if _paths:
        _old = os.environ.get("LD_LIBRARY_PATH", "")
        os.environ["LD_LIBRARY_PATH"] = ":".join(_paths) + (":" + _old if _old else "")
    os.environ["CUDA_LIBS_FIXED"] = "1"
    os.environ["DISABLE_VERSION_CHECK"] = "1"
    os.execve(sys.executable, [sys.executable] + sys.argv, os.environ)

import torch
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

app = FastAPI()

MODEL_PATH = "/mnt/samsung_990pro/models/Qwen/Qwen3___5-4B"
ADAPTER_PATH = "/mnt/samsung_990pro/LLaMA-Factory/output/qwen-novel-lora"
PORT = 8090

tokenizer = None
model = None


class ChatRequest(BaseModel):
    model: str = "lora-qwen"
    messages: list = []
    temperature: float = 0.9
    max_tokens: int = 2048
    top_p: float = 0.95
    stream: bool = False


@app.on_event("startup")
def load():
    global tokenizer, model
    os.environ.setdefault("DISABLE_VERSION_CHECK", "1")
    print(f"Loading tokenizer from {MODEL_PATH}...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)
    print(f"Loading model (bf16)...")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_PATH, device_map="auto", dtype=torch.bfloat16, trust_remote_code=True
    )
    if os.path.exists(ADAPTER_PATH):
        print(f"Loading LoRA adapter from {ADAPTER_PATH}...")
        model = PeftModel.from_pretrained(model, ADAPTER_PATH)
    model.eval()
    print(f"Model ready on http://0.0.0.0:{PORT}")


@app.post("/v1/chat/completions")
def chat_completions(req: ChatRequest):
    user_content = ""
    for msg in req.messages:
        if msg.get("role") == "user":
            user_content = msg.get("content", "")
            break
    inputs = tokenizer(user_content, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model.generate(
            **inputs,
            max_new_tokens=req.max_tokens,
            temperature=req.temperature,
            do_sample=req.temperature > 0,
            top_p=req.top_p,
            repetition_penalty=1.1,
        )
    content = tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    return {
        "id": "lora-chat",
        "object": "chat.completion",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "model": req.model,
    }


@app.get("/v1/models")
def list_models():
    return {"data": [{"id": "lora-qwen", "object": "model"}]}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
