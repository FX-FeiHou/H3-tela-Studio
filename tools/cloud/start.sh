#!/usr/bin/env bash
# 小肥猴 H3-tela Studio 云端启动（千里云 / 晨羽云等 Linux 容器）。做镜像时把它设成开机自启。
# 可以用环境变量改：
#   TELA_STUDIO_PORT      网页端口，要和平台映射出去的端口一致（默认 8770）
#   TELA_STUDIO_PASSWORD  访问密码；不设的话，拿到链接的人都能用这台机器
#   TELA_STUDIO_MODELS    模型目录（ComfyUI 的 models 结构）；不设就先找 ComfyUI 的，再用程序自带的 models
cd "$(dirname "$0")/../.."
HOME_DIR=$(pwd)
export TELA_STUDIO_CLOUD=1
if [ -z "${TELA_STUDIO_MODELS:-}" ]; then
  for d in /root/ComfyUI/models /root/comfyui/models /workspace/ComfyUI/models "$HOME_DIR/models"; do
    if [ -d "$d/diffusion_models" ]; then export TELA_STUDIO_MODELS="$d"; break; fi
  done
fi
[ -x bin/tela ] || echo "还没装 tela：先跑 bash tools/cloud/install.sh"
command -v ffmpeg >/dev/null 2>&1 || echo "没有 ffmpeg：先跑 bash tools/cloud/install.sh"
exec "${PYTHON:-python3}" -u webui/server.py --port "${TELA_STUDIO_PORT:-8770}" "$@"
