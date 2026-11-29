module.exports = {
  version: "8.0.0",
  title: "Talking Head",
  description: "Turn a photo and typed text or a recording into a lip-synced MP4 on this computer.",
  icon: "icon.gif",
  menu: async (kernel, info) => {
    if (info.running("install.js")) {
      return [{ default: true, text: "Installing", href: "install.js" }]
    }
    if (info.running("update.js")) {
      return [{ default: true, text: "Updating", href: "update.js" }]
    }
    if (info.running("reset.js")) {
      return [{ default: true, text: "Resetting", href: "reset.js" }]
    }
    if (info.running("start.js")) {
      const url = info.local("start.js")?.url
      const terminal = { default: !url, text: "Terminal", href: "start.js" }
      return url ? [{ default: true, text: "Open Web UI", href: url }, terminal] : [terminal]
    }

    const installed = ["bin/", "Scripts/"].some(folder => {
      const extension = folder === "Scripts/" ? ".exe" : ""
      return ["ampixa-talkinghead-web", "sanotts"].every(name =>
        info.exists(`app/env/${folder}${name}${extension}`))
    })
    if (installed) {
      return [
        { default: true, text: "Start", href: "start.js" },
        { text: "Update", href: "update.js" },
        { text: "Reset", href: "reset.js" }
      ]
    }
    return [{ default: true, text: "Install", href: "install.js" }]
  }
}
