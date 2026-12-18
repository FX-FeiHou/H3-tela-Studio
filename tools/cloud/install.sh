#!/usr/bin/env bash
# 小肥猴 H3-tela Studio 云端安装：在千里云 / 晨羽云这类 Linux GPU 容器里做镜像时跑一次。
# 装 Linux 版 tela（按显卡驱动选 cu134 / cu128）、ffmpeg、人脸白模要用的 numpy + onnxruntime-gpu。
# 用法：bash tools/cloud/install.sh            （在 Studio 程序文件夹里跑）
#       TELA_VERSION=v0.5.24 bash tools/cloud/install.sh   （指定 tela 版本）
set -euo pipefail
cd "$(dirname "$0")/../.."
HOME_DIR=$(pwd)
VER=${TELA_VERSION:-v0.5.24}

# CUDA 13 版要 R580 以上的驱动，旧驱动用 CUDA 12.8 版
DRV=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | head -1 | cut -d. -f1 || true)
if [ -n "${TELA_CUDA:-}" ]; then CU=$TELA_CUDA
elif [ -n "$DRV" ] && [ "$DRV" -ge 580 ]; then CU=cu134
else CU=cu128; fi
echo "显卡驱动 ${DRV:-未知}，装 tela $VER ($CU)"

TAR="tela-linux-x86_64-$CU.tar.gz"
URL=${TELA_URL:-https://github.com/sfumato-ai/tela/releases/download/$VER/$TAR}
mkdir -p _download
if [ ! -s "_download/$TAR" ]; then
  curl -fL --retry 3 -o "_download/$TAR.part" "$URL"
  mv "_download/$TAR.part" "_download/$TAR"
fi
# 压缩包里是 bin/ lib/ …，解到程序文件夹：得到 bin/tela，和 Windows 版的 bin/tela.exe 同一个位置
tar -xzf "_download/$TAR" -C "$HOME_DIR"
chmod +x bin/tela
./bin/tela --version || true

if ! command -v ffmpeg >/dev/null 2>&1; then
  (apt-get update && apt-get install -y ffmpeg) || conda install -y -c conda-forge ffmpeg
fi

PY=${PYTHON:-python3}
"$PY" -m pip install --quiet "numpy<2" || echo "numpy 没装上：人脸白模、脸部模糊用不了，其余照常"
# 人脸白模用显卡算：onnxruntime-gpu（CUDA 12 版），[cuda,cudnn] 让 pip 把 CUDA 运行库和 cuDNN 9 一起装上，不依赖镜像里的 CUDA。
# 它和 CPU 版 onnxruntime 不能同时装，先卸掉旧的。GPU 版装不上就装 CPU 版（白模照样能用，只是慢）。
# 两个包共用 onnxruntime/ 目录：已经装着 GPU 版时卸 CPU 版会把这个目录删空，所以装完要检查，空了就强制重装 GPU 版。
if "$PY" -m pip show -q onnxruntime >/dev/null 2>&1; then
  "$PY" -m pip uninstall -y -q onnxruntime >/dev/null 2>&1 || true
fi
ORT_CHECK="import onnxruntime as o; o.preload_dlls(); print('onnxruntime', o.__version__, o.get_available_providers())"
if "$PY" -m pip install --quiet "onnxruntime-gpu[cuda,cudnn]==1.23.2"; then
  "$PY" -c "$ORT_CHECK" 2>/dev/null || {
    "$PY" -m pip install --quiet --force-reinstall --no-deps "onnxruntime-gpu==1.23.2"
    "$PY" -c "$ORT_CHECK" || true
  }
else
  "$PY" -m pip install --quiet "onnxruntime==1.23.2" || echo "onnxruntime 没装上：人脸白模、脸部模糊用不了，其余照常"
fi

echo
./bin/tela doctor || true
echo
echo "装好了。启动：bash tools/cloud/start.sh"
