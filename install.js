const nvidia = "gpu === 'nvidia' && (platform === 'win32' || platform === 'linux')"

module.exports = {
  run: [{
    when: `{{${nvidia}}}`,
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      message: [
        `uv pip install --reinstall-package torch "torch>=2.1" --index-url https://download.pytorch.org/whl/{{Number.parseFloat(gpu_driver || '0') >= 580 && typeof gpu_target === 'string' && Number(gpu_target.slice(3)) >= 75 ? 'cu130' : 'cu128'}}`,
        `python -c "import torch; assert torch.version.cuda and torch.cuda.is_available(), 'CUDA unavailable. Check the NVIDIA driver and PyTorch wheel.'; assert torch.ones(1, device='cuda').item() == 1; print('CUDA ready:', torch.cuda.get_device_name(0), torch.__version__)"`
      ]
    }
  }, {
    when: `{{!(${nvidia}) && (platform !== 'darwin' || arch !== 'arm64')}}`,
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      message: `uv pip install "torch>=2.1"{{platform === 'darwin' ? '' : ' --index-url https://download.pytorch.org/whl/cpu'}}`
    }
  }, {
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      message: "uv pip install -r requirements.txt"
    }
  }]
}
