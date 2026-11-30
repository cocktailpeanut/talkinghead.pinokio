const rocmWin =
  "/^gfx(1200|1201|1250|1150|1151)$/.test(gpu_target || '') ? 'device-' + gpu_target" +
  " : /^gfx115[23]$/.test(gpu_target || '') ? 'device-gfx115x'" +
  " : /^gfx110\\d$/.test(gpu_target || '') ? 'device-gfx110x'" +
  " : /^gfx103\\d$/.test(gpu_target || '') ? 'device-gfx1030,device-gfx1031,device-gfx1032,device-gfx1035'" +
  " : /^gfx101\\d$/.test(gpu_target || '') ? 'device-gfx1010,device-gfx1012'" +
  " : ''"

module.exports = {
  run: [
    // Windows AMD ROCm (TheRock — RDNA1-4 / Strix)
    {
      when: `{{platform === 'win32' && (${rocmWin})}}`,
      method: "shell.run",
      params: {
        bluefairy: "off",
        env: { UV_SKIP_WHEEL_FILENAME_CHECK: "1" },
        venv: "{{args && args.venv ? args.venv : null}}",
        path: "{{args && args.path ? args.path : '.'}}",
        message: `uv pip install -U --pre --reinstall-package torch "torch[{{${rocmWin}}}]==2.14.0" --index-url https://nightly.repo.amd.com/rocm/whl-next/`
      },
      next: null
    },
    // Linux AMD ROCm (RDNA2+ / CDNA3+)
    {
      when: "{{platform === 'linux' && /^gfx(9[45]|10[3-9]|11|12)/.test(gpu_target || '')}}",
      method: "shell.run",
      params: {
        bluefairy: "off",
        venv: "{{args && args.venv ? args.venv : null}}",
        path: "{{args && args.path ? args.path : '.'}}",
        message: `uv pip install --reinstall-package torch "torch>=2.1" --index-url https://download.pytorch.org/whl/rocm7.2`
      },
      next: null
    },
    // Unsupported or unidentified AMD -> CPU fallback
    {
      method: "shell.run",
      params: {
        venv: "{{args && args.venv ? args.venv : null}}",
        path: "{{args && args.path ? args.path : '.'}}",
        message: `uv pip install "torch>=2.1" --index-url https://download.pytorch.org/whl/cpu`
      }
    }
  ]
}
