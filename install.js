const nvidia = "gpu === 'nvidia' && (platform === 'win32' || platform === 'linux')"
const amd = "gpu === 'amd' && (platform === 'win32' || platform === 'linux')"

module.exports = {
  run: [{
    when: `{{${nvidia}}}`,
    method: "shell.run",
    params: {
      path: "app",
      venv: "env",
      message: [
        `uv pip install --reinstall-package torch "torch>=2.1" --index-url https://download.pytorch.org/whl/{{Number.parseFloat(gpu_driver || '0') >= 580 && typeof gpu_target === 'string' && Number(gpu_target.slice(3)) >= 75 ? 'cu130' : 'cu128'}}`
      ]
    }
  }, {
    when: `{{${amd}}}`,
    method: "script.start",
    params: {
      uri: "torch_amd.js",
      params: {
        path: "app",
        venv: "env"
      }
    }
  }, {
    when: `{{!(${nvidia}) && !(${amd}) && (platform !== 'darwin' || arch !== 'arm64')}}`,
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
