#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微调模型推理测试脚本
用法: python scripts/test_lora_inference.py [--no-lora] [--prompt "自定义提示词"]
"""
import argparse
import sys
import os

def main():
    parser = argparse.ArgumentParser(description="LoRA 微调模型推理测试")
    parser.add_argument("--no-lora", action="store_true", help="不加载 LoRA（对比基座模型）")
    parser.add_argument("--prompt", default=None, help="自定义提示词")
    args = parser.parse_args()

    venv_python = "/mnt/samsung_990pro/LLaMA-Factory/venv/bin/python"
    if os.path.exists(venv_python) and sys.executable != venv_python:
        print(f"请用 venv python 运行: {venv_python} {sys.argv[0]}")
        sys.exit(1)

    if "CUDA_LIBS_FIXED" not in os.environ:
        _nvidia_base = "/mnt/samsung_990pro/LLaMA-Factory/venv/lib/python3.12/site-packages/nvidia"
        _paths = []
        for _sub in ["cusparselt/lib", "cudnn/lib", "nccl/lib", "cublas/lib", "cuda_runtime/lib"]:
            _p = os.path.join(_nvidia_base, _sub)
            if os.path.isdir(_p):
                _paths.append(_p)
        for _lib in ["/usr/local/lib/ollama/mlx_cuda_v13", os.path.expanduser("~/.local/lib")]:
            if os.path.isdir(_lib):
                _paths.append(_lib)
        if _paths:
            _old = os.environ.get("LD_LIBRARY_PATH", "")
            os.environ["LD_LIBRARY_PATH"] = ":".join(_paths) + (":" + _old if _old else "")
        os.environ["CUDA_LIBS_FIXED"] = "1"
        os.environ["DISABLE_VERSION_CHECK"] = "1"
        os.execve(sys.executable, [sys.executable] + sys.argv, os.environ)

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel

    model_path = "/mnt/samsung_990pro/models/Qwen/Qwen3___5-4B"
    adapter_path = "/mnt/samsung_990pro/LLaMA-Factory/output/qwen-novel-lora"

    cuda_libs = [
        "/usr/local/lib/ollama/mlx_cuda_v13",
        os.path.expanduser("~/.local/lib"),
    ]
    existing = os.environ.get("LD_LIBRARY_PATH", "")
    for lib in cuda_libs:
        if os.path.isdir(lib) and lib not in existing:
            existing = f"{lib}:{existing}"
    os.environ["LD_LIBRARY_PATH"] = existing
    os.environ["DISABLE_VERSION_CHECK"] = "1"

    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        model_path, device_map="auto", dtype=torch.bfloat16, trust_remote_code=True
    )

    if not args.no_lora and os.path.exists(adapter_path):
        model = PeftModel.from_pretrained(model, adapter_path)
        print("✓ LoRA 适配器已加载")
    elif not args.no_lora:
        print("⚠ LoRA 适配器未找到，使用基座模型")
    else:
        print("→ 仅使用基座模型（对比模式）")

    model.eval()

    default_prompt = "秦昭野低垂着头，掩盖眼底翻涌的戾气。他缓缓弯腰，从碎石堆中拣起一枚暗红的灵石碎片——"
    prompt = args.prompt or default_prompt

    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=300,
            temperature=0.9,
            do_sample=True,
            top_p=0.95,
            repetition_penalty=1.1,
        )
    result = tokenizer.decode(outputs[0], skip_special_tokens=True)
    print("\n" + "=" * 60)
    print(f"{'[LoRA微调]' if not args.no_lora else '[基座模型]'} 生成结果：")
    print("=" * 60)
    print(result)
    print("=" * 60)

if __name__ == "__main__":
    main()
