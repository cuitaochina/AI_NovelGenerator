#!/bin/bash
set -e

echo "============================================"
echo "  网文 LoRA 微调一键安装+训练脚本"
echo "  GPU: RTX 5000 Ada 15GB"
echo "  模型: Qwen3.5-9B (QLoRA 4-bit)"
echo "============================================"
echo ""

PROJECT_DIR="/mnt/samsung_990pro/AI_NovelGenerator"
TRAIN_DIR="/mnt/samsung_990pro/novel-lora-training"

echo "[1/6] 验证 GPU..."
if ! nvidia-smi; then
    echo "❌ GPU 不可用！请先修复驱动："
    echo "   sudo apt install -y linux-modules-nvidia-595-open-6.17.0-35-generic && sudo reboot"
    exit 1
fi
echo "✓ GPU 可用"
echo ""

echo "[2/6] 创建训练目录和 Python 虚拟环境..."
mkdir -p "$TRAIN_DIR"
cd "$TRAIN_DIR"

if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install --upgrade pip wheel setuptools
echo "✓ 虚拟环境就绪"
echo ""

echo "[3/6] 安装 PyTorch (CUDA 12.4)..."
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
python -c "import torch; print(f'PyTorch: {torch.__version__}, CUDA available: {torch.cuda.is_available()}, GPU: {torch.cuda.get_device_name(0)}')"
echo "✓ PyTorch 安装完成"
echo ""

echo "[4/6] 克隆并安装 LLaMA-Factory..."
if [ ! -d "LLaMA-Factory" ]; then
    git clone https://github.com/hiyouga/LLaMA-Factory.git
fi
cd LLaMA-Factory
pip install -e ".[torch,metrics]"
pip install bitsandbytes accelerate peft
echo "✓ LLaMA-Factory 安装完成"
echo ""

echo "[5/6] 准备训练数据..."
cp "$PROJECT_DIR/training_data.jsonl" data/ 2>/dev/null || true

python3 -c "
import json, os
info_path = 'data/dataset_info.json'
existing = {}
if os.path.exists(info_path):
    with open(info_path) as f:
        existing = json.load(f)
existing['novel_style'] = {
    'file_name': 'training_data.jsonl',
    'columns': {'prompt': 'instruction', 'query': 'input', 'response': 'output'}
}
with open(info_path, 'w') as f:
    json.dump(existing, f, indent=2, ensure_ascii=False)
print('✓ dataset_info.json 已更新')
"

cp "$PROJECT_DIR/train_qwen_novel.yaml" .
echo "✓ 训练数据就绪"
echo ""

TRAIN_SAMPLES=$(wc -l < data/training_data.jsonl)
echo "训练样本数: $TRAIN_SAMPLES"
echo ""

echo "[6/6] 启动 QLoRA 训练..."
echo "基座模型: Qwen/Qwen3.5-9B"
echo "量化: 4-bit NF4"
echo "LoRA rank: 64, alpha: 128"
echo "预计训练时间: 1.5-3 小时"
echo ""
echo "按 Enter 开始训练（或 Ctrl+C 取消）..."
read -r

llamafactory-cli train train_qwen_novel.yaml

echo ""
echo "============================================"
echo "  训练完成！"
echo "============================================"
echo ""
echo "测试微调效果："
echo "  llamafactory-cli chat \\"
echo "    --model_name_or_path Qwen/Qwen3.5-9B \\"
echo "    --adapter_name_or_path ./output/qwen-novel-lora \\"
echo "    --template qwen --finetuning_type lora"
echo ""
echo "导出合并模型："
echo "  llamafactory-cli export \\"
echo "    --model_name_or_path Qwen/Qwen3.5-9B \\"
echo "    --adapter_name_or_path ./output/qwen-novel-lora \\"
echo "    --template qwen --finetuning_type lora \\"
echo "    --export_dir ./output/qwen-novel-merged"
echo ""
echo "启动 API 服务（集成到 AI_NovelGenerator）："
echo "  python -m vllm.entrypoints.openai.api_server \\"
echo "    --model ./output/qwen-novel-merged --port 8000"
